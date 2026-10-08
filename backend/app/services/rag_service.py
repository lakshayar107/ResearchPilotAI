"""Retrieval-Augmented Generation with evidence tracking.

question -> retrieval -> evidence assessment -> context builder -> LLM -> grounded answer + sources

Grounding safeguards:
* The LLM only sees numbered passages; it cites passage numbers, never page
  numbers. Page numbers in the response always come from our own chunk
  metadata, so they cannot be hallucinated.
* Citations to non-existent passage numbers are removed.
* If evidence is insufficient, the LLM is not asked to answer at all.
* Without an LLM (no API key or API failure) we return an *extractive* answer:
  the sentences from the retrieved passages most similar to the question,
  quoted verbatim with their page numbers.
"""

from __future__ import annotations

import json
import logging
import re
import time
from typing import Callable

import numpy as np

from app.providers.llm_base import LLMError, LLMProvider
from app.services.embedding_service import EmbeddingService
from app.services.evidence_service import EvidenceAssessment, EvidenceService
from app.services.bibliographic_service import (
    SOURCE_LABELS,
    UNAVAILABLE as _UNAVAILABLE,
    UNAVAILABLE_ANSWER as _UNAVAILABLE_ANSWER,
    bibliographic_item as _bibliographic_item,
    detect_bibliographic_intent,
)
from app.services.query_analysis import Facet, salient_terms, stem
from app.services.rhetorical_service import RhetoricalRoleScorer, passage_sentences
from app.services.retrieval_service import RetrievalResult, RetrievalService, RetrievedPassage

log = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are ResearchPilot AI, an evidence-grounded research assistant.
Answer the user's question ONLY using the supplied research-paper context.
Do not use unsupported external knowledge.
Do not invent facts.
Do not invent citations or page numbers.
If the supplied context does not contain enough information to answer the question, explicitly state that sufficient evidence was not found.
Clearly distinguish information reported by the paper from interpretation.
Return concise, academically appropriate answers.

Output format: a single JSON object with these keys:
  "answer": string. 2-6 sentences. After each claim, cite the supporting passage number(s) in square brackets, e.g. [1] or [2][3]. Only cite passage numbers that exist in the context. Never write page numbers yourself. If you add interpretation that is not directly stated, prefix it with "Interpretation:".
  "evidence_sufficient": boolean. false if the passages do not contain enough information to answer.
  "cited_passages": array of integers - the passage numbers you relied on."""

INSUFFICIENT_ANSWER = "The uploaded paper does not provide enough information to answer this question."
FALLBACK_NOTICE = "LLM generation is unavailable. Showing retrieved evidence."
_CITATION = re.compile(r"\[(\d{1,2})\]")
_META_SENTENCE = re.compile(r"^(fig(ure)?|table|tab|algorithm)\.?\s*\d|^(in )?this section\b|^we now\b|^see (table|fig)", re.I)


def build_context(passages: list[RetrievedPassage]) -> str:
    blocks = []
    for i, p in enumerate(passages, start=1):
        c = p.chunk
        blocks.append(f"[{i}] (Document: {p.document_name} | Section: {c['section']})\n{c['text']}")
    return "\n\n".join(blocks)


def build_user_prompt(question: str, passages: list[RetrievedPassage], evidence: EvidenceAssessment | None = None) -> str:
    caution = ""
    if evidence is not None and evidence.status == "possible":
        caution = "\nNote: retrieval relevance for these passages is only moderate. Answer only what they explicitly support.\n"
    return (
        f"Research question: {question}\n{caution}\n"
        f"Context passages from the uploaded paper(s):\n\n{build_context(passages)}\n\n"
        "Respond with the JSON object described in the instructions."
    )


def parse_llm_json(text: str, n_passages: int) -> dict:
    """Parse the model output robustly and drop citations to passages that do not exist."""
    data: dict | None = None
    try:
        data = json.loads(text)
    except ValueError:
        match = re.search(r"\{.*\}", text, re.S)
        if match:
            try:
                data = json.loads(match.group(0))
            except ValueError:
                data = None
    if not isinstance(data, dict):
        data = {"answer": text.strip(), "evidence_sufficient": True, "cited_passages": []}

    answer = str(data.get("answer") or "").strip()
    answer = _CITATION.sub(lambda m: m.group(0) if 1 <= int(m.group(1)) <= n_passages else "", answer)
    cited = {int(x) for x in data.get("cited_passages") or [] if str(x).isdigit()}
    cited |= {int(x) for x in _CITATION.findall(answer)}
    cited = sorted(i for i in cited if 1 <= i <= n_passages)
    sufficient = data.get("evidence_sufficient")
    sufficient = True if sufficient is None else bool(sufficient) and str(sufficient).lower() != "false"
    return {"answer": answer, "evidence_sufficient": sufficient, "cited_passages": cited}


class RAGService:
    def __init__(
        self, retrieval: RetrievalService, evidence: EvidenceService, embedder: EmbeddingService, llm: LLMProvider,
        bibliography: Callable[[str], dict | None] | None = None,
    ):
        self.retrieval = retrieval
        self.evidence = evidence
        self.embedder = embedder
        self.llm = llm
        self.roles = RhetoricalRoleScorer(embedder)
        self.bibliography = bibliography  # doc_id -> stored bibliographic record

    # ------------------------------------------------------------------ extractive answering
    def extractive_sentences(
        self, question: str, passages: list[RetrievedPassage], facets: list[Facet] | None = None,
        max_sentences: int = 3, min_score: float = 0.25,
    ) -> list[dict]:
        """Pick the sentences (verbatim) that best answer the question from the given passages.

        Sentence score = 0.6 * max(similarity to the question, rhetorical-role score for the asked facet)
                       + 0.4 * retrieval relevance of the passage it comes from
                       + 0.15 * share of the question's salient terms found in the sentence
                       - 0.12 if it is a figure/table caption or a "this section ..." meta-sentence
        """
        candidates: list[tuple[int, str]] = []
        for idx, p in enumerate(passages):
            for s in passage_sentences(p.chunk["text"]):
                candidates.append((idx, s))
        if not candidates:
            return []
        s_vecs = self.embedder.encode([s for _, s in candidates])
        scores = s_vecs @ self.embedder.encode_one(question)
        if facets:
            # Argumentative-zoning style: role scores are penalised when another role dominates the
            # sentence (e.g. a future-work sentence should not answer "what problem does it solve").
            roles = self.roles.dominant_scores(self.roles.score_sentences([s for _, s in candidates], s_vecs))
            scores = np.maximum(scores, np.max([roles[f.key] for f in facets], axis=0))
        terms = [t.term for t in salient_terms(question)]
        combined = np.zeros(len(candidates))
        for j, (idx, sentence) in enumerate(candidates):
            low = sentence.lower()
            overlap = sum(1 for t in terms if t in low or stem(t) in low) / len(terms) if terms else 0.0
            penalty = 0.12 if _META_SENTENCE.match(sentence) else 0.0
            combined[j] = 0.6 * scores[j] + 0.4 * passages[idx].relevance + 0.15 * overlap - penalty
        chosen: list[dict] = []
        best = float(combined.max())
        for j in np.argsort(-combined):
            if len(chosen) >= max_sentences or combined[j] < best - 0.15:
                break  # stop before quoting sentences much weaker than the best one
            if scores[j] < min_score:
                continue
            idx, sentence = candidates[j]
            if any(sentence == c["sentence"] for c in chosen):
                continue
            chosen.append({"sentence": sentence, "passage_index": idx + 1, "score": round(float(scores[j]), 3)})
        return chosen

    # ------------------------------------------------------------------ main entry point
    def answer(self, question: str, document_ids: list[str], top_k: int = 5) -> dict:
        """Bibliographic questions use stored document metadata first; everything else uses retrieval."""
        intent = detect_bibliographic_intent(question) if self.bibliography else None
        if intent:
            return self._answer_bibliographic(question, intent, document_ids, top_k)
        return self._answer_retrieval(question, document_ids, top_k)

    # ------------------------------------------------------------------ bibliographic route
    def _answer_bibliographic(self, question: str, intent: str, document_ids: list[str], top_k: int) -> dict:
        started = time.perf_counter()
        items: list[dict] = []
        missing: list[str] = []
        for doc_id in document_ids:
            doc = self.retrieval.db.get_document(doc_id)
            name = (doc or {}).get("title") or (doc or {}).get("filename") or doc_id
            record = self.bibliography(doc_id) if doc else None
            item = _bibliographic_item(intent, record) if record else None
            if item is None:
                missing.append(name)
                continue
            item.update(document_id=doc_id, document=name)
            item["chunk_id"] = self._front_matter_chunk(doc_id, item) if item["page"] else None
            items.append(item)
        lookup_ms = round((time.perf_counter() - started) * 1000, 1)

        if not items:
            if intent in ("authors", "title"):
                # Nothing structured: fall back to the ordinary evidence-first retrieval pipeline.
                response = self._answer_retrieval(question, document_ids, top_k)
                response["notice"] = (
                    f"No {'author names' if intent == 'authors' else 'title'} could be identified in the PDF metadata "
                    "or front matter, so ordinary passage retrieval was used. " + (response["notice"] or "")
                ).strip()
                response["pipeline"]["route"] = "bibliographic_fallback"
                return response
            return self._bibliographic_unavailable(question, intent, document_ids, top_k, started)

        multi = len(document_ids) > 1
        lines = [(f"{it['document']}: " if multi else "") + it["answer"] for it in items]
        lines += [f"{name}: {_UNAVAILABLE[intent]}" for name in missing]
        sources_used = sorted({SOURCE_LABELS.get(it["source"], it["source"]) for it in items})
        explanation = (
            f"Answered from bibliographic metadata extracted at ingestion ({', '.join(sources_used).lower()}), "
            "not from semantic retrieval scores."
        )
        if missing:
            explanation += f" Not available for: {', '.join(missing)}."
        return {
            "question": question,
            "answer": " ".join(lines) if multi else lines[0],
            "answer_mode": "metadata",
            "notice": None,
            "evidence_status": "strong",
            "evidence": {
                "status": "strong", "label": "Bibliographic Metadata", "explanation": explanation,
                "top_relevance": None, "supporting_count": len(items), "missing_terms": [],
                "thresholds": {"strong": self.evidence.strong, "possible": self.evidence.possible},
            },
            "sources": [],
            "bibliography": items,
            "pipeline": {
                "route": "bibliographic_metadata", "intent": intent, "facets": [], "passages_searched": 0,
                "documents_searched": len(document_ids), "top_k": top_k,
                "timings_ms": {"metadata_lookup": lookup_ms, "total": lookup_ms}, "llm": self.llm.status(),
            },
        }

    def _bibliographic_unavailable(self, question: str, intent: str, document_ids: list[str], top_k: int, started: float) -> dict:
        """Publication date / venue are never inferred from arbitrary passages (a year in the text is not
        a publication year), so the closest passages are shown only for transparency."""
        result = self.retrieval.retrieve(question, document_ids, top_k=top_k)
        explanation = (
            "No explicit publication statement (a “Published …” line, a venue line that states a year, or a "
            "copyright notice) was found on the first page. PDF file creation/modification dates are not "
            "publication dates, and years mentioned elsewhere in the text are not assumed to be the publication year."
        ) if intent == "publication" else (
            "No venue line that states a year (e.g. “Conference on … 2017”) was found on the first page."
        )
        response = {
            "question": question,
            "answer": _UNAVAILABLE_ANSWER[intent],
            "answer_mode": "insufficient",
            "notice": None,
            "evidence_status": "insufficient",
            "evidence": {
                "status": "insufficient", "label": "Insufficient Evidence", "explanation": explanation,
                "top_relevance": result.top_relevance, "supporting_count": 0, "missing_terms": [],
                "thresholds": {"strong": self.evidence.strong, "possible": self.evidence.possible},
            },
            "sources": self._sources(result.passages, set(), supporting=False),
            "pipeline": {
                "route": "bibliographic_metadata", "intent": intent, "facets": [],
                "passages_searched": result.passages_searched, "documents_searched": len(document_ids), "top_k": top_k,
                "timings_ms": {**result.timings_ms, "total": round((time.perf_counter() - started) * 1000, 1)},
                "llm": self.llm.status(),
            },
        }
        return response

    def _front_matter_chunk(self, doc_id: str, item: dict) -> str | None:
        """The page-1 passage that contains the front-matter evidence (for highlighting in the source viewer)."""
        probes = item["values"] if item["field"] == "authors" else [(item["evidence_text"] or "")[:40]]
        probes = [" ".join(p.split()).lower() for p in probes if p and p.strip()]
        chunks = [c for c in self.retrieval.db.get_chunks(doc_id) if c["page_number"] == item["page"]]
        for probe in probes:  # very short blocks (e.g. a lone name line) may not be part of any passage
            for chunk in chunks:
                if probe in " ".join(chunk["text"].split()).lower():
                    return chunk["chunk_id"]
        return None

    def _sources(self, passages: list[RetrievedPassage], cited: set[int], supporting: bool | None = None) -> list[dict]:
        sources = []
        for i, p in enumerate(passages, start=1):
            d = p.to_dict()
            sources.append({
                "index": i,
                "document": p.document_name,
                "page": d["page_number"],
                "quote": d["text"],
                "cited": i in cited,
                "supporting": (p.relevance >= self.evidence.possible) if supporting is None else supporting,
                **d,
            })
        return sources

    # ------------------------------------------------------------------ retrieval route
    def _answer_retrieval(self, question: str, document_ids: list[str], top_k: int = 5) -> dict:
        started = time.perf_counter()
        result = self.retrieval.retrieve(question, document_ids, top_k=top_k)
        assessment = self.evidence.assess(result)
        passages = result.passages
        response: dict = {
            "question": question,
            "answer": "",
            "answer_mode": "none",
            "notice": None,
            "evidence_status": assessment.status,
            "evidence": assessment.to_dict(),
            "sources": [],
            "pipeline": {
                "facets": [f.label for f in result.facets],
                "passages_searched": result.passages_searched,
                "documents_searched": len(document_ids),
                "top_k": top_k,
                "timings_ms": dict(result.timings_ms),
                "llm": self.llm.status(),
            },
        }

        cited: set[int] = set()
        if assessment.status == "insufficient":
            response["answer"] = INSUFFICIENT_ANSWER
            response["answer_mode"] = "insufficient"
        else:
            generated = False
            if self.llm.available:
                t = time.perf_counter()
                try:
                    raw = self.llm.complete(SYSTEM_PROMPT, build_user_prompt(question, passages, assessment))
                    parsed = parse_llm_json(raw, len(passages))
                    if not parsed["evidence_sufficient"] or not parsed["answer"]:
                        response["evidence_status"] = "insufficient"
                        response["evidence"] = {
                            **assessment.to_dict(), "status": "insufficient", "label": "Insufficient Evidence",
                            "explanation": "The language model judged that the retrieved passages do not contain enough information to answer.",
                        }
                        response["answer"] = parsed["answer"] or INSUFFICIENT_ANSWER
                        response["answer_mode"] = "insufficient"
                    else:
                        response["answer"] = parsed["answer"]
                        response["answer_mode"] = "llm"
                        cited = set(parsed["cited_passages"])
                    generated = True
                except LLMError as exc:
                    log.warning("LLM generation failed, falling back to extractive answer: %s", exc)
                    response["notice"] = f"LLM request failed ({exc}). Showing extractive answer from retrieved evidence."
                response["pipeline"]["timings_ms"]["generate"] = round((time.perf_counter() - t) * 1000, 1)
                response["pipeline"]["llm"] = self.llm.status()
            if not generated:
                t = time.perf_counter()
                # Passages are sorted by relevance, so the eligible ones are a prefix and keep their numbering.
                eligible = [p for p in passages if p.relevance >= self.evidence.possible] or passages[:1]
                sentences = self.extractive_sentences(question, eligible, result.facets)
                if sentences:
                    response["answer"] = " ".join(f"“{s['sentence']}” [{s['passage_index']}]" for s in sentences)
                    cited = {s["passage_index"] for s in sentences}
                else:
                    response["answer"] = "No single sentence directly answers the question; see the retrieved passages below."
                response["answer_mode"] = "extractive"
                response["extractive_sentences"] = sentences
                response["notice"] = response["notice"] or FALLBACK_NOTICE
                response["pipeline"]["timings_ms"]["extract"] = round((time.perf_counter() - t) * 1000, 1)

        response["sources"] = self._sources(passages, cited, supporting=False if response["evidence_status"] == "insufficient" else None)
        response["pipeline"]["route"] = "semantic_retrieval"
        response["pipeline"]["timings_ms"]["total"] = round((time.perf_counter() - started) * 1000, 1)
        return response
