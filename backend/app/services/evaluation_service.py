"""Evaluation harness.

The team defines test questions with an expected answer and expected page.
Running a record executes the real RAG pipeline and stores what the system
retrieved. Page correctness is computed automatically by comparing page
numbers; answer and evidence correctness are judged manually by a human.
Metrics are computed only over records that have actually been run/judged -
nothing is estimated or filled in.
"""

from __future__ import annotations

import uuid

from app.models.database import Database, utc_now
from app.services.rag_service import RAGService
from app.utils.errors import NotFoundError, ResearchPilotError


class EvaluationService:
    def __init__(self, db: Database, rag: RAGService, ready_ids):
        self.db = db
        self.rag = rag
        self._ready_ids = ready_ids

    def list(self) -> dict:
        records = [self._decorate(r) for r in self.db.list_evals()]
        return {"records": records, "metrics": self._metrics(records)}

    def create(self, payload: dict) -> dict:
        if not (payload.get("question") or "").strip():
            raise ResearchPilotError("invalid_question", "The question cannot be empty.")
        rec = {
            "id": uuid.uuid4().hex[:12],
            "question": payload["question"].strip(),
            "expected_answer": payload.get("expected_answer"),
            "expected_page": payload.get("expected_page"),
            "document_id": payload.get("document_id"),
            "expects_answer": payload.get("expects_answer", True),
            "created_at": utc_now(),
        }
        self.db.insert_eval(rec)
        return self._decorate(self.db.get_eval(rec["id"]))

    def run(self, rec_id: str) -> dict:
        rec = self._get(rec_id)
        doc_ids = [rec["document_id"]] if rec["document_id"] else self._ready_ids()
        if not doc_ids:
            raise ResearchPilotError("no_documents", "No indexed papers are available.")
        response = self.rag.answer(rec["question"], doc_ids)
        retrieved = [
            {"page": s["page"], "document": s["document"], "quote": s["quote"][:400], "relevance_score": s["relevance_score"], "cited": s["cited"]}
            for s in response["sources"]
        ]
        if not retrieved:  # bibliographic-metadata answers carry their evidence separately (no retrieval score)
            retrieved = [
                {"page": b["page"], "document": b["document"], "quote": (b["evidence_text"] or b["value"])[:400],
                 "relevance_score": None, "cited": True, "source": b["source_label"]}
                for b in response.get("bibliography", [])
            ]
        self.db.update_eval(rec_id, system_answer=response["answer"], evidence_status=response["evidence_status"], retrieved=retrieved, run_at=utc_now())
        return self._decorate(self.db.get_eval(rec_id))

    def update(self, rec_id: str, payload: dict) -> dict:
        self._get(rec_id)
        allowed = {k: v for k, v in payload.items() if k in {"answer_correct", "evidence_correct", "expected_answer", "expected_page", "expects_answer", "question", "document_id"}}
        if allowed:
            self.db.update_eval(rec_id, **allowed)
        return self._decorate(self.db.get_eval(rec_id))

    def delete(self, rec_id: str) -> None:
        if not self.db.delete_eval(rec_id):
            raise NotFoundError("not_found", "Evaluation record not found.")

    def _get(self, rec_id: str) -> dict:
        rec = self.db.get_eval(rec_id)
        if rec is None:
            raise NotFoundError("not_found", "Evaluation record not found.")
        return rec

    @staticmethod
    def _decorate(rec: dict) -> dict:
        retrieved = rec.get("retrieved") or []
        ran = rec.get("run_at") is not None
        rec["retrieved_page"] = retrieved[0]["page"] if retrieved else None
        rec["page_correct"] = None
        if ran and rec["expects_answer"] and rec.get("expected_page") is not None and retrieved:
            rec["page_correct"] = rec["retrieved_page"] == rec["expected_page"]
            rec["page_in_top_k"] = any(r["page"] == rec["expected_page"] for r in retrieved)
        rec["missing_handled"] = None
        if ran and not rec["expects_answer"]:
            rec["missing_handled"] = rec.get("evidence_status") == "insufficient"
        return rec

    @staticmethod
    def _metrics(records: list[dict]) -> dict:
        def ratio(values: list) -> dict:
            judged = [v for v in values if v is not None]
            return {"correct": sum(1 for v in judged if v), "total": len(judged),
                    "value": round(sum(1 for v in judged if v) / len(judged), 3) if judged else None}

        answerable = [r for r in records if r["expects_answer"]]
        return {
            "records": len(records),
            "run": sum(1 for r in records if r.get("run_at")),
            "answer_correctness": ratio([r["answer_correct"] for r in answerable]),
            "evidence_correctness": ratio([r["evidence_correct"] for r in answerable]),
            "page_accuracy_top1": ratio([r["page_correct"] for r in answerable]),
            "page_hit_top_k": ratio([r.get("page_in_top_k") for r in answerable if r["page_correct"] is not None]),
            "missing_evidence_handling": ratio([r["missing_handled"] for r in records if not r["expects_answer"]]),
        }
