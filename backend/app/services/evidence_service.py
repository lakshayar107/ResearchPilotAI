"""Evidence assessment: decide whether retrieved passages are strong enough to answer.

Status is a *heuristic retrieval judgement*, not a statement about scientific truth:

* strong        top retrieval relevance >= strong threshold
* possible      top relevance between the two thresholds -> "verify"
* insufficient  top relevance below the lower threshold, or the question's
                salient terms (e.g. "Tamil") do not occur in the paper at all

The lexical grounding check: if a named-entity-like term from the question
never appears in the searched papers, the papers cannot contain evidence about
it, whatever the embedding similarity says.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from app.models.database import Database
from app.services.query_analysis import build_vocabulary, missing_terms, salient_terms
from app.services.retrieval_service import RetrievalResult

STATUS_LABELS = {
    "strong": "Strong Evidence",
    "possible": "Possible Evidence — Verify",
    "insufficient": "Insufficient Evidence",
}
_ORDER = ["insufficient", "possible", "strong"]


@dataclass
class EvidenceAssessment:
    status: str
    explanation: str
    top_relevance: float
    supporting_count: int
    missing_terms: list[str] = field(default_factory=list)
    thresholds: dict = field(default_factory=dict)

    @property
    def label(self) -> str:
        return STATUS_LABELS[self.status]

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "label": self.label,
            "explanation": self.explanation,
            "top_relevance": round(self.top_relevance, 3),
            "supporting_count": self.supporting_count,
            "missing_terms": self.missing_terms,
            "thresholds": self.thresholds,
        }


class EvidenceService:
    def __init__(self, db: Database, strong_threshold: float, possible_threshold: float):
        self.db = db
        self.strong = strong_threshold
        self.possible = possible_threshold
        self._vocab: dict[str, set[str]] = {}
        self._lock = threading.Lock()

    def vocabulary(self, doc_ids: list[str]) -> set[str]:
        vocab: set[str] = set()
        for doc_id in doc_ids:
            with self._lock:
                if doc_id not in self._vocab:
                    self._vocab[doc_id] = build_vocabulary([c["text"] for c in self.db.get_chunks(doc_id)])
                vocab |= self._vocab[doc_id]
        return vocab

    def forget(self, doc_id: str) -> None:
        with self._lock:
            self._vocab.pop(doc_id, None)

    def classify_score(self, score: float) -> str:
        if score >= self.strong:
            return "strong"
        if score >= self.possible:
            return "possible"
        return "insufficient"

    def assess(self, result: RetrievalResult) -> EvidenceAssessment:
        thresholds = {"strong": self.strong, "possible": self.possible}
        if not result.passages:
            return EvidenceAssessment(
                "insufficient", "No indexed passages were available to search in the selected papers.", 0.0, 0, [], thresholds
            )

        top = result.top_relevance
        supporting = sum(1 for p in result.passages if p.relevance >= self.possible)
        status = self.classify_score(top)
        if status == "strong":
            explanation = f"Retrieved {supporting} relevant passage{'s' if supporting != 1 else ''}; top retrieval relevance {top:.2f} ≥ {self.strong:.2f}."
        elif status == "possible":
            explanation = f"Top retrieval relevance {top:.2f} is between {self.possible:.2f} and {self.strong:.2f}. The passages may be related — verify against the source."
        else:
            explanation = f"No sufficiently relevant passage was retrieved (top retrieval relevance {top:.2f} < {self.possible:.2f})."

        terms = salient_terms(result.question)
        missing = missing_terms(terms, self.vocabulary(result.searched_document_ids)) if terms else []
        if missing:
            names = ", ".join(f"“{t.term}”" for t in missing)
            decisive = any(t.proper for t in missing) or (len(missing) == len(terms) and len(terms) >= 2)
            if decisive:
                status = "insufficient"
                explanation = (
                    f"The term{'s' if len(missing) > 1 else ''} {names} from your question "
                    f"do{'es' if len(missing) == 1 else ''} not appear anywhere in the selected paper(s), "
                    "so they cannot provide evidence about it. The closest passages are shown for transparency."
                )
            else:
                status = _ORDER[max(0, _ORDER.index(status) - 1)]
                explanation += f" Note: {names} does not appear in the paper(s); evidence status lowered by one level."

        return EvidenceAssessment(status, explanation, top, supporting, [t.term for t in missing], thresholds)
