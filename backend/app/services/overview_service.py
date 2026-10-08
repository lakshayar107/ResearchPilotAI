"""Structured paper overview: problem, methodology, dataset, evaluation, findings, limitations.

For each research facet we run facet-aware retrieval *within one paper*,
assess the evidence, and then either
* summarise the retrieved passages with the LLM (grounded, citing passages), or
* (no LLM) quote the most relevant sentences verbatim with their pages.
If evidence is insufficient the facet is reported as
"Not identified from the uploaded paper." - nothing is invented.
"""

from __future__ import annotations

import json
import logging
import re

from app.models.database import Database, utc_now
from app.providers.llm_base import LLMError, LLMProvider
from app.services.evidence_service import EvidenceService
from app.services.query_analysis import FACETS
from app.services.rag_service import RAGService, parse_llm_json
from app.services.retrieval_service import RetrievalService
from app.utils.errors import NotFoundError, ResearchPilotError

log = logging.getLogger(__name__)

NOT_IDENTIFIED = "Not identified from the uploaded paper."

OVERVIEW_SYSTEM_PROMPT = """You are ResearchPilot AI, an evidence-grounded research assistant.
You summarise one research paper using ONLY the numbered passages supplied for each facet.
Do not use outside knowledge. Do not invent facts, numbers, datasets, citations or page numbers.
If a facet's passages do not state the requested information, mark it as not found.
Return a single JSON object whose keys are the facet keys. Each value is an object:
  {"summary": "1-3 concise sentences citing passage numbers like [2]", "found": true|false, "cited_passages": [2]}"""


class OverviewService:
    def __init__(self, db: Database, retrieval: RetrievalService, evidence: EvidenceService, rag: RAGService, llm: LLMProvider):
        self.db = db
        self.retrieval = retrieval
        self.evidence = evidence
        self.rag = rag
        self.llm = llm

    def overview(self, doc_id: str, refresh: bool = False) -> dict:
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError("not_found", "Document not found.")
        if doc["status"] != "ready":
            raise ResearchPilotError("not_ready", "This paper is still being processed.")
        cached = doc.get("overview")
        want_llm = self.llm.available
        if cached and not refresh and (cached.get("mode") == "llm" or not want_llm):
            return cached

        facets = self._facet_evidence(doc_id)
        mode = "extractive"
        notice = None
        if want_llm:
            try:
                self._llm_summaries(facets)
                mode = "llm"
            except LLMError as exc:
                notice = f"LLM summarisation failed ({exc}); showing extractive sentences."
        overview = {
            "document_id": doc_id,
            "mode": mode,
            "notice": notice if notice else (None if mode == "llm" else "LLM generation is unavailable. Showing the most relevant sentences quoted from the paper."),
            "generated_at": utc_now(),
            "facets": [self._public_facet(f) for f in facets],
        }
        self.db.update_document(doc_id, overview=overview)
        return overview

    def _facet_evidence(self, doc_id: str) -> list[dict]:
        items = []
        for facet in FACETS.values():
            result = self.retrieval.retrieve(facet.question, [doc_id], top_k=4, facets=[facet])
            status = self.evidence.classify_score(result.top_relevance) if result.passages else "insufficient"
            passages = [p for p in result.passages if p.relevance >= self.evidence.possible]
            sentences = []
            if passages:
                sentences = self.rag.extractive_sentences(facet.question, passages, [facet], max_sentences=2, min_score=0.3)
                for s in sentences:
                    p = passages[s["passage_index"] - 1]
                    s.update(page_number=p.chunk["page_number"], section=p.chunk["section"], chunk_id=p.chunk["chunk_id"])
            if not passages or not sentences:
                status = "insufficient"
            items.append({"facet": facet, "status": status, "passages": passages, "sentences": sentences,
                          "summary": None, "summary_mode": "extractive", "cited": []})
        return items

    def _llm_summaries(self, items: list[dict]) -> None:
        numbered: list = []
        sections = []
        for item in items:
            if item["status"] == "insufficient":
                continue
            lines = []
            for p in item["passages"][:3]:
                numbered.append(p)
                lines.append(f"[{len(numbered)}] (Section: {p.chunk['section']})\n{p.chunk['text']}")
            sections.append(f"### Facet key: {item['facet'].key} — {item['facet'].question}\n" + "\n\n".join(lines))
        if not sections:
            return
        user = "Summarise each facet below.\n\n" + "\n\n".join(sections) + "\n\nReturn the JSON object."
        raw = self.llm.complete(OVERVIEW_SYSTEM_PROMPT, user)
        try:
            data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        except ValueError as exc:
            raise LLMError("LLM returned invalid JSON for the overview") from exc
        for item in items:
            entry = data.get(item["facet"].key)
            if item["status"] == "insufficient" or not isinstance(entry, dict):
                continue
            parsed = parse_llm_json(json.dumps(entry | {"answer": entry.get("summary", ""), "evidence_sufficient": entry.get("found", True)}), len(numbered))
            if not parsed["evidence_sufficient"]:
                item["status"] = "insufficient"
                continue
            item["summary"] = parsed["answer"]
            item["summary_mode"] = "llm"
            item["cited"] = [numbered[i - 1] for i in parsed["cited_passages"]]
            item["global_numbering"] = numbered

    def _public_facet(self, item: dict) -> dict:
        facet = item["facet"]
        found = item["status"] != "insufficient"
        sources = item["cited"] if item["summary_mode"] == "llm" and item["cited"] else item["passages"][:3]
        summary = item["summary"]
        if summary and item.get("global_numbering"):
            # Re-number citations relative to this facet's own source list.
            mapping = {item["global_numbering"].index(p) + 1: i + 1 for i, p in enumerate(sources)}
            summary = re.sub(r"\[(\d+)\]", lambda m: f"[{mapping[int(m.group(1))]}]" if int(m.group(1)) in mapping else "", summary)
        return {
            "key": facet.key,
            "label": facet.label,
            "status": item["status"],
            "found": found,
            "mode": item["summary_mode"] if found else "not_found",
            "summary": (summary or None) if found else NOT_IDENTIFIED,
            "sentences": item["sentences"] if found else [],
            "sources": [
                {"chunk_id": p.chunk["chunk_id"], "document_id": p.chunk["document_id"], "page_number": p.chunk["page_number"],
                 "section": p.chunk["section"], "text": p.chunk["text"], "relevance_score": round(p.relevance, 3)}
                for p in sources
            ] if found else [],
        }
