"""SQLite persistence.

All SQL lives here so the rest of the code talks to a small repository API.
Swapping to PostgreSQL later means re-implementing this module only.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

SCHEMA = """
CREATE TABLE IF NOT EXISTS documents (
    id TEXT PRIMARY KEY,
    filename TEXT NOT NULL,
    title TEXT,
    authors TEXT,
    sha256 TEXT UNIQUE NOT NULL,
    file_path TEXT NOT NULL,
    file_size INTEGER NOT NULL,
    page_count INTEGER DEFAULT 0,
    chunk_count INTEGER DEFAULT 0,
    word_count INTEGER DEFAULT 0,
    status TEXT NOT NULL,
    stage TEXT,
    error TEXT,
    is_demo INTEGER DEFAULT 0,
    metadata_json TEXT,
    overview_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS pages (
    document_id TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    text TEXT NOT NULL,
    width REAL,
    height REAL,
    PRIMARY KEY (document_id, page_number)
);
CREATE TABLE IF NOT EXISTS chunks (
    chunk_id TEXT PRIMARY KEY,
    document_id TEXT NOT NULL,
    position INTEGER NOT NULL,
    page_number INTEGER NOT NULL,
    section TEXT,
    section_category TEXT,
    text TEXT NOT NULL,
    word_count INTEGER NOT NULL,
    bboxes_json TEXT,
    roles_json TEXT,
    is_reference INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_chunks_doc ON chunks(document_id, position);
CREATE TABLE IF NOT EXISTS notebook (
    id TEXT PRIMARY KEY,
    question TEXT,
    answer TEXT,
    evidence_status TEXT,
    sources_json TEXT NOT NULL,
    note TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS evaluation (
    id TEXT PRIMARY KEY,
    question TEXT NOT NULL,
    expected_answer TEXT,
    expected_page INTEGER,
    document_id TEXT,
    expects_answer INTEGER DEFAULT 1,
    system_answer TEXT,
    evidence_status TEXT,
    retrieved_json TEXT,
    answer_correct INTEGER,
    evidence_correct INTEGER,
    created_at TEXT NOT NULL,
    run_at TEXT
);
"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class Database:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = threading.Lock()
        with self.connect() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.path, timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self._write_lock, self.connect() as conn:
            yield conn

    # ------------------------------------------------------------------ documents
    def insert_document(self, doc: dict[str, Any]) -> None:
        now = utc_now()
        with self.write() as conn:
            conn.execute(
                """INSERT INTO documents (id, filename, title, sha256, file_path, file_size,
                   status, stage, is_demo, created_at, updated_at)
                   VALUES (:id, :filename, :title, :sha256, :file_path, :file_size,
                   :status, :stage, :is_demo, :now, :now)""",
                {**doc, "now": now},
            )

    def update_document(self, doc_id: str, **fields: Any) -> None:
        if not fields:
            return
        for key in ("metadata", "overview"):
            if key in fields:
                value = fields.pop(key)
                fields[f"{key}_json"] = None if value is None else json.dumps(value)
        fields["updated_at"] = utc_now()
        assignments = ", ".join(f"{k} = :{k}" for k in fields)
        with self.write() as conn:
            conn.execute(f"UPDATE documents SET {assignments} WHERE id = :_id", {**fields, "_id": doc_id})

    def get_document(self, doc_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
        return _document_row(row) if row else None

    def find_document_by_hash(self, sha256: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        return _document_row(row) if row else None

    def list_documents(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM documents ORDER BY created_at DESC").fetchall()
        return [_document_row(r) for r in rows]

    def delete_document(self, doc_id: str) -> None:
        with self.write() as conn:
            conn.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM pages WHERE document_id = ?", (doc_id,))
            conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))

    # ------------------------------------------------------------------ pages / chunks
    def replace_pages(self, doc_id: str, pages: list[dict[str, Any]]) -> None:
        with self.write() as conn:
            conn.execute("DELETE FROM pages WHERE document_id = ?", (doc_id,))
            conn.executemany(
                "INSERT INTO pages (document_id, page_number, text, width, height) VALUES (?, ?, ?, ?, ?)",
                [(doc_id, p["page_number"], p["text"], p.get("width"), p.get("height")) for p in pages],
            )

    def get_page(self, doc_id: str, page_number: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM pages WHERE document_id = ? AND page_number = ?", (doc_id, page_number)
            ).fetchone()
        return dict(row) if row else None

    def replace_chunks(self, doc_id: str, chunks: list[dict[str, Any]]) -> None:
        with self.write() as conn:
            conn.execute("DELETE FROM chunks WHERE document_id = ?", (doc_id,))
            conn.executemany(
                """INSERT INTO chunks (chunk_id, document_id, position, page_number, section,
                   section_category, text, word_count, bboxes_json, roles_json, is_reference)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                [
                    (
                        c["chunk_id"], doc_id, c["position"], c["page_number"], c["section"],
                        c["section_category"], c["text"], c["word_count"],
                        json.dumps(c.get("bboxes", [])), json.dumps(c.get("roles", {})),
                        int(c.get("is_reference", False)),
                    )
                    for c in chunks
                ],
            )

    def get_chunks(self, doc_id: str) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM chunks WHERE document_id = ? ORDER BY position", (doc_id,)
            ).fetchall()
        return [_chunk_row(r) for r in rows]

    def get_chunks_by_ids(self, chunk_ids: list[str]) -> dict[str, dict[str, Any]]:
        if not chunk_ids:
            return {}
        marks = ",".join("?" * len(chunk_ids))
        with self.connect() as conn:
            rows = conn.execute(f"SELECT * FROM chunks WHERE chunk_id IN ({marks})", chunk_ids).fetchall()
        return {r["chunk_id"]: _chunk_row(r) for r in rows}

    def get_chunk_neighbors(self, doc_id: str, position: int) -> tuple[dict | None, dict | None]:
        with self.connect() as conn:
            prev = conn.execute(
                "SELECT * FROM chunks WHERE document_id = ? AND position = ?", (doc_id, position - 1)
            ).fetchone()
            nxt = conn.execute(
                "SELECT * FROM chunks WHERE document_id = ? AND position = ?", (doc_id, position + 1)
            ).fetchone()
        return (_chunk_row(prev) if prev else None, _chunk_row(nxt) if nxt else None)

    # ------------------------------------------------------------------ notebook
    def insert_note(self, note: dict[str, Any]) -> None:
        with self.write() as conn:
            conn.execute(
                """INSERT INTO notebook (id, question, answer, evidence_status, sources_json, note, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    note["id"], note.get("question"), note.get("answer"), note.get("evidence_status"),
                    json.dumps(note["sources"]), note.get("note"), note["created_at"],
                ),
            )

    def list_notes(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM notebook ORDER BY created_at DESC").fetchall()
        return [_note_row(r) for r in rows]

    def get_note(self, note_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM notebook WHERE id = ?", (note_id,)).fetchone()
        return _note_row(row) if row else None

    def delete_note(self, note_id: str) -> bool:
        with self.write() as conn:
            cur = conn.execute("DELETE FROM notebook WHERE id = ?", (note_id,))
        return cur.rowcount > 0

    # ------------------------------------------------------------------ evaluation
    def insert_eval(self, rec: dict[str, Any]) -> None:
        with self.write() as conn:
            conn.execute(
                """INSERT INTO evaluation (id, question, expected_answer, expected_page, document_id,
                   expects_answer, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    rec["id"], rec["question"], rec.get("expected_answer"), rec.get("expected_page"),
                    rec.get("document_id"), int(rec.get("expects_answer", True)), rec["created_at"],
                ),
            )

    def update_eval(self, rec_id: str, **fields: Any) -> None:
        if "retrieved" in fields:
            fields["retrieved_json"] = json.dumps(fields.pop("retrieved"))
        for key in ("answer_correct", "evidence_correct", "expects_answer"):
            if key in fields and isinstance(fields[key], bool):
                fields[key] = int(fields[key])
        assignments = ", ".join(f"{k} = :{k}" for k in fields)
        with self.write() as conn:
            conn.execute(f"UPDATE evaluation SET {assignments} WHERE id = :_id", {**fields, "_id": rec_id})

    def list_evals(self) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM evaluation ORDER BY created_at ASC, rowid ASC").fetchall()
        return [_eval_row(r) for r in rows]

    def get_eval(self, rec_id: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM evaluation WHERE id = ?", (rec_id,)).fetchone()
        return _eval_row(row) if row else None

    def delete_eval(self, rec_id: str) -> bool:
        with self.write() as conn:
            cur = conn.execute("DELETE FROM evaluation WHERE id = ?", (rec_id,))
        return cur.rowcount > 0


def _document_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["metadata"] = json.loads(d.pop("metadata_json") or "null") or {}
    d["overview"] = json.loads(d.pop("overview_json") or "null")
    d["is_demo"] = bool(d["is_demo"])
    return d


def _chunk_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["bboxes"] = json.loads(d.pop("bboxes_json") or "[]")
    d["roles"] = json.loads(d.pop("roles_json") or "{}")
    d["is_reference"] = bool(d["is_reference"])
    return d


def _note_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["sources"] = json.loads(d.pop("sources_json") or "[]")
    return d


def _bool_or_none(v: Any) -> bool | None:
    return None if v is None else bool(v)


def _eval_row(row: sqlite3.Row) -> dict[str, Any]:
    d = dict(row)
    d["retrieved"] = json.loads(d.pop("retrieved_json") or "[]")
    d["expects_answer"] = bool(d["expects_answer"])
    d["answer_correct"] = _bool_or_none(d["answer_correct"])
    d["evidence_correct"] = _bool_or_none(d["evidence_correct"])
    return d
