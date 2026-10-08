"""Research notebook: saved questions, answers and evidence with their pages."""

from __future__ import annotations

import uuid

from app.models.database import Database, utc_now
from app.utils.errors import NotFoundError, ResearchPilotError


class NotebookService:
    def __init__(self, db: Database):
        self.db = db

    def list(self) -> list[dict]:
        return self.db.list_notes()

    def create(self, payload: dict) -> dict:
        sources = payload.get("sources") or []
        if not sources and not (payload.get("answer") or payload.get("note")):
            raise ResearchPilotError("empty_note", "A note needs evidence, an answer or a note text.")
        for s in sources:
            if not s.get("quote") or s.get("page") is None:
                raise ResearchPilotError("invalid_source", "Each saved source needs a quote and a page number.")
        note = {
            "id": uuid.uuid4().hex[:12],
            "question": payload.get("question"),
            "answer": payload.get("answer"),
            "evidence_status": payload.get("evidence_status"),
            "sources": sources,
            "note": payload.get("note"),
            "created_at": utc_now(),
        }
        self.db.insert_note(note)
        return self.db.get_note(note["id"])

    def delete(self, note_id: str) -> None:
        if not self.db.delete_note(note_id):
            raise NotFoundError("not_found", "Note not found.")
