"""Semantic retrieval over indexed passages.

Pipeline:  question -> query embedding(s) -> vector similarity over the local
index -> candidate pool -> structure-aware scoring -> MMR diversification -> top-k.

Every returned passage carries a transparent score breakdown:
    relevance = semantic cosine (best of original / facet-expanded query)
              + section-structure adjustment (reported separately)
The relevance score is a *retrieval* score, not a probability of truth.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

import numpy as np

from app.models.database import Database
from app.services.embedding_service import EmbeddingService
from app.services.query_analysis import Facet, detect_facets
from app.services.vector_store import VectorStore

FRONT_MATTER_PENALTY = -0.08  # affiliations, copyright notices, e-mail addresses


@dataclass
class RetrievedPassage:
    chunk: dict
    document_name: str
    semantic_score: float
    structure_adjustment: float
    matched_query: str  # "question", "facet:<key>" or "role:<key>"
    role_score: float | None = None  # rhetorical-role score for the asked facet (facet questions only)
    role_sentence: str | None = None

    @property
    def base_score(self) -> float:
        return max(self.semantic_score, self.role_score or 0.0)

    @property
    def relevance(self) -> float:
        return float(min(1.0, max(0.0, self.base_score + self.structure_adjustment)))

    def to_dict(self) -> dict:
        c = self.chunk
        return {
            "chunk_id": c["chunk_id"],
            "document_id": c["document_id"],
            "document_name": self.document_name,
            "page_number": c["page_number"],
            "section": c["section"],
            "section_category": c["section_category"],
            "text": c["text"],
            "relevance_score": round(self.relevance, 3),
            "semantic_score": round(self.semantic_score, 3),
            "role_score": None if self.role_score is None else round(self.role_score, 3),
            "structure_adjustment": round(self.structure_adjustment, 3),
            "matched_query": self.matched_query,
        }


@dataclass
class RetrievalResult:
    question: str
    passages: list[RetrievedPassage]
    facets: list[Facet]
    searched_document_ids: list[str]
    passages_searched: int
    timings_ms: dict = field(default_factory=dict)

    @property
    def top_relevance(self) -> float:
        return self.passages[0].relevance if self.passages else 0.0


class RetrievalService:
    def __init__(self, db: Database, embedder: EmbeddingService, store: VectorStore, candidate_pool: int = 30, mmr_lambda: float = 0.75):
        self.db = db
        self.embedder = embedder
        self.store = store
        self.candidate_pool = candidate_pool
        self.mmr_lambda = mmr_lambda

    def retrieve(
        self,
        question: str,
        document_ids: list[str],
        top_k: int = 5,
        facets: list[Facet] | None = None,
        use_mmr: bool = True,
    ) -> RetrievalResult:
        timings: dict[str, float] = {}
        facets = detect_facets(question) if facets is None else facets

        t0 = time.perf_counter()
        formulations = [("question", question)]
        for facet in facets:
            formulations += [(f"facet:{facet.key}", p) for p in facet.pseudo_passages]
        vectors = self.embedder.encode([text for _, text in formulations])
        timings["embed_query"] = (time.perf_counter() - t0) * 1000

        t1 = time.perf_counter()
        # Union of candidates from every query formulation; keep best semantic score per chunk.
        best: dict[str, tuple[float, str, np.ndarray]] = {}
        for (label, _), vec in zip(formulations, vectors):
            for chunk_id, score, emb in self.store.search(vec, self.candidate_pool, document_ids):
                if chunk_id not in best or score > best[chunk_id][0]:
                    best[chunk_id] = (score, label, emb)

        # Facet questions: also add the passages whose sentences best play the asked rhetorical role,
        # scoring them semantically against the stored passage vectors.
        role_info: dict[str, tuple[float, str | None, str]] = {}
        chunks: dict[str, dict] = {}
        if facets:
            for doc_id in document_ids:
                dv = self.store.get_vectors(doc_id)
                if dv is None:
                    continue
                rows = {cid: i for i, cid in enumerate(dv.chunk_ids)}
                doc_chunks = [c for c in self.db.get_chunks(doc_id) if not c["is_reference"]]
                for c in doc_chunks:
                    roles = [(c["roles"].get(f.key, {}).get("score", 0.0), c["roles"].get(f.key, {}).get("sentence"), f.key) for f in facets]
                    role_info[c["chunk_id"]] = max(roles, key=lambda r: r[0])
                    chunks[c["chunk_id"]] = c
                for c in sorted(doc_chunks, key=lambda c: -role_info[c["chunk_id"]][0])[: self.candidate_pool]:
                    cid = c["chunk_id"]
                    if cid not in best and cid in rows:
                        emb = dv.matrix[rows[cid]]
                        best[cid] = (float((vectors @ emb).max()), "question", emb)
        timings["vector_search"] = (time.perf_counter() - t1) * 1000

        t2 = time.perf_counter()
        missing = [cid for cid in best if cid not in chunks]
        chunks.update(self.db.get_chunks_by_ids(missing))
        names = {d["id"]: d["title"] or d["filename"] for d in self.db.list_documents()}
        scored: list[tuple[RetrievedPassage, np.ndarray]] = []
        for chunk_id, (score, label, emb) in best.items():
            chunk = chunks.get(chunk_id)
            if chunk is None:
                continue
            adjustment = _structure_adjustment(chunk, facets)
            role_score, role_sentence = None, None
            if facets:
                role_score, role_sentence, role_key = role_info.get(chunk_id) or _best_role(chunk, facets)
                if role_score > score:
                    label = f"role:{role_key}"
            scored.append((RetrievedPassage(chunk, names.get(chunk["document_id"], "Unknown document"), score, adjustment, label, role_score, role_sentence), emb))
        scored.sort(key=lambda item: item[0].relevance, reverse=True)
        selected = _mmr(scored, top_k, self.mmr_lambda) if use_mmr else [p for p, _ in scored[:top_k]]
        timings["rank"] = (time.perf_counter() - t2) * 1000

        total = sum(len(v.chunk_ids) for d in document_ids if (v := self.store.get_vectors(d)))
        return RetrievalResult(question, selected, facets, document_ids, total, {k: round(v, 1) for k, v in timings.items()})


def _best_role(chunk: dict, facets: list[Facet]) -> tuple[float, str | None, str]:
    return max(
        ((chunk["roles"].get(f.key, {}).get("score", 0.0), chunk["roles"].get(f.key, {}).get("sentence"), f.key) for f in facets),
        key=lambda r: r[0],
    )


def _structure_adjustment(chunk: dict, facets: list[Facet]) -> float:
    if chunk["section_category"] == "front_matter":
        return FRONT_MATTER_PENALTY
    if not facets:
        return 0.0
    return max(f.section_bonus.get(chunk["section_category"], 0.0) for f in facets)


def _mmr(scored: list[tuple[RetrievedPassage, np.ndarray]], k: int, lam: float) -> list[RetrievedPassage]:
    """Maximal Marginal Relevance: trade relevance against redundancy with already-selected passages."""
    if not scored:
        return []
    remaining = list(scored)
    selected: list[tuple[RetrievedPassage, np.ndarray]] = [remaining.pop(0)]
    while remaining and len(selected) < k:
        best_idx, best_val = 0, -1e9
        for i, (passage, emb) in enumerate(remaining):
            redundancy = max(float(emb @ s_emb) for _, s_emb in selected)
            value = lam * passage.relevance - (1 - lam) * redundancy
            if value > best_val:
                best_idx, best_val = i, value
        selected.append(remaining.pop(best_idx))
    # Present in relevance order (MMR only decides *which* passages make the cut).
    return sorted((p for p, _ in selected), key=lambda p: p.relevance, reverse=True)
