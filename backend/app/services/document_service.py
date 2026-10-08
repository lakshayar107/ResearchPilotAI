"""Document ingestion pipeline and library management.

upload -> validate -> extract (PyMuPDF) -> preprocess -> chunk -> embed -> index -> ready

Processing runs on a single background worker so uploads return immediately
and the UI can poll real stage/progress information.
"""

from __future__ import annotations

import hashlib
import logging
import re
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

from app.models.database import Database
from app.services import analysis_service
from app.services.bibliographic_service import extract_bibliography
from app.services.chunking_service import chunk_document
from app.services.embedding_service import EmbeddingService
from app.services.evidence_service import EvidenceService
from app.services.pdf_service import extract_pdf, validate_pdf_bytes
from app.services.preprocessing_service import remove_running_headers, word_count
from app.services.rhetorical_service import RhetoricalRoleScorer
from app.services.vector_store import VectorStore
from app.utils.errors import DuplicateDocumentError, InvalidDocumentError, NotFoundError, ResearchPilotError

log = logging.getLogger(__name__)

STAGES = ["uploaded", "extracting", "preprocessing", "chunking", "embedding", "analyzing", "indexing", "ready"]
TERMINAL = {"ready", "error"}


def sanitize_filename(name: str) -> str:
    name = Path(name or "document.pdf").name
    stem = re.sub(r"[^A-Za-z0-9._\- ]+", "_", Path(name).stem).strip(" ._") or "document"
    return f"{stem[:120]}.pdf"


class DocumentService:
    def __init__(self, db: Database, embedder: EmbeddingService, store: VectorStore, evidence: EvidenceService, settings):
        self.db = db
        self.embedder = embedder
        self.store = store
        self.evidence = evidence
        self.settings = settings
        self.roles = RhetoricalRoleScorer(embedder)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ingest")
        self._progress: dict[str, dict] = {}
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ startup
    def restore(self) -> None:
        """Load cached vectors for ready documents; re-queue interrupted ones."""
        for doc in self.db.list_documents():
            if doc["status"] == "ready":
                if not self.store.load(doc["id"]):
                    log.warning("Vectors missing for %s; re-indexing", doc["id"])
                    self._queue(doc["id"])
                elif "bibliography" not in doc["metadata"]:
                    self.bibliography(doc["id"])  # papers indexed before bibliographic extraction existed
            elif doc["status"] not in TERMINAL:
                self._queue(doc["id"])

    def bibliography(self, doc_id: str) -> dict | None:
        """Stored bibliographic record; computed from the PDF (no re-indexing) if missing."""
        doc = self.db.get_document(doc_id)
        if doc is None or doc["status"] != "ready":
            return None
        if "bibliography" in doc["metadata"]:
            return doc["metadata"]["bibliography"]
        try:
            record = extract_bibliography(extract_pdf(doc["file_path"]))
        except Exception as exc:  # unreadable file etc. - leave the paper usable
            log.warning("Bibliographic extraction failed for %s: %s", doc_id, exc)
            return None
        self.db.update_document(
            doc_id, metadata={**doc["metadata"], "bibliography": record},
            authors=", ".join(record["authors"]) or doc["authors"],
        )
        return record

    # ------------------------------------------------------------------ upload
    def upload(self, filename: str, data: bytes, is_demo: bool = False) -> dict:
        validate_pdf_bytes(data, self.settings.max_upload_mb * 1024 * 1024)
        digest = hashlib.sha256(data).hexdigest()
        existing = self.db.find_document_by_hash(digest)
        if existing:
            raise DuplicateDocumentError(
                "duplicate",
                f"This paper is already in your library as “{existing['title'] or existing['filename']}”.",
                {"document_id": existing["id"]},
            )
        doc_id = uuid.uuid4().hex[:12]
        safe = sanitize_filename(filename)
        path = self.settings.uploads_dir / f"{doc_id}_{safe}"
        path.write_bytes(data)
        self.db.insert_document({
            "id": doc_id, "filename": safe, "title": None, "sha256": digest, "file_path": str(path),
            "file_size": len(data), "status": "processing", "stage": "uploaded", "is_demo": int(is_demo),
        })
        self._queue(doc_id)
        return self.get(doc_id)

    def _queue(self, doc_id: str) -> None:
        self._set_progress(doc_id, "uploaded")
        self._executor.submit(self._process, doc_id)

    def _set_progress(self, doc_id: str, stage: str, done: int | None = None, total: int | None = None) -> None:
        with self._lock:
            entry = self._progress.setdefault(doc_id, {"timings_ms": {}, "started": time.perf_counter()})
            now = time.perf_counter()
            if entry.get("stage") and entry["stage"] != stage:
                entry["timings_ms"][entry["stage"]] = round((now - entry.get("stage_started", now)) * 1000)
            if entry.get("stage") != stage:
                entry["stage_started"] = now
            entry.update(stage=stage, done=done, total=total)

    def wait_until_processed(self, doc_id: str, timeout: float = 300) -> dict:
        deadline = time.time() + timeout
        while time.time() < deadline:
            doc = self.db.get_document(doc_id)
            if doc and doc["status"] in TERMINAL:
                return doc
            time.sleep(0.1)
        raise TimeoutError(f"Document {doc_id} not processed within {timeout}s")

    # ------------------------------------------------------------------ pipeline
    def _process(self, doc_id: str) -> None:
        doc = self.db.get_document(doc_id)
        if doc is None:
            return
        try:
            self._stage(doc_id, "extracting")
            extracted = extract_pdf(doc["file_path"])
            # Bibliographic metadata comes from the raw layout (before header removal) and is
            # stored separately from the passages.
            bibliography = extract_bibliography(extracted)

            self._stage(doc_id, "preprocessing")
            removed_blocks = remove_running_headers(extracted)
            self.db.replace_pages(doc_id, [
                {"page_number": p.page_number, "text": p.text, "width": p.width, "height": p.height}
                for p in extracted.pages
            ])

            self._stage(doc_id, "chunking")
            result = chunk_document(
                extracted, doc_id, self.settings.chunk_target_words, self.settings.chunk_max_words,
                self.settings.chunk_overlap_sentences,
            )
            if not result.chunks:
                raise InvalidDocumentError("no_text", "No text passages could be created from this PDF.")
            records = [c.to_record() for c in result.chunks]

            self._stage(doc_id, "embedding")
            texts = [c.embedding_text for c in result.chunks]
            batch = 32
            vectors = []
            for start in range(0, len(texts), batch):
                self._set_progress(doc_id, "embedding", start, len(texts))
                vectors.append(self.embedder.encode(texts[start:start + batch]))
            self._set_progress(doc_id, "embedding", len(texts), len(texts))
            matrix = np.vstack(vectors)

            self._stage(doc_id, "analyzing")
            roles = self.roles.score_passages(
                [r["text"] for r in records], progress=lambda d, t: self._set_progress(doc_id, "analyzing", d, t)
            )
            for record, role in zip(records, roles):
                record["roles"] = role
            self.db.replace_chunks(doc_id, records)

            self._stage(doc_id, "indexing")
            self.store.add(doc_id, [c.chunk_id for c in result.chunks], matrix, [not c.is_reference for c in result.chunks])
            self.evidence.forget(doc_id)

            metadata = {
                "pdf_metadata": {k: v for k, v in extracted.metadata.items() if k in ("author", "subject", "keywords", "creationDate", "producer")},
                "bibliography": bibliography,
                "sections": result.sections,
                "paragraph_count": result.paragraph_count,
                "sentence_count": result.sentence_count,
                "removed_header_blocks": removed_blocks,
                "keyphrases": analysis_service.extract_keyphrases(records),
                "metrics": analysis_service.detect_metrics([r for r in records if not r["is_reference"]]),
                "datasets": analysis_service.detect_datasets([r for r in records if not r["is_reference"]]),
                "embedding_model": self.embedder.model_name,
                "embedding_dimension": int(matrix.shape[1]),
                "index_backend": self.store.backend,
            }
            with self._lock:
                progress = self._progress.get(doc_id, {})
            self._set_progress(doc_id, "ready")
            metadata["processing_ms"] = dict(progress.get("timings_ms", {}))
            metadata["processing_ms"]["total"] = round((time.perf_counter() - progress.get("started", time.perf_counter())) * 1000)
            title = extracted.title or Path(doc["filename"]).stem.replace("_", " ")
            if doc["is_demo"] and not title.startswith("[SYNTHETIC"):
                title = f"[SYNTHETIC DEMO] {title}"
            self.db.update_document(
                doc_id, status="ready", stage="ready", error=None, title=title,
                authors=(", ".join(bibliography["authors"]) or None), page_count=extracted.page_count,
                chunk_count=len(records), word_count=sum(word_count(r["text"]) for r in records),
                metadata=metadata, overview=None,
            )
        except ResearchPilotError as exc:
            log.info("Document %s rejected: %s", doc_id, exc.message)
            self.db.update_document(doc_id, status="error", stage="error", error=exc.message)
            self._set_progress(doc_id, "error")
        except Exception as exc:  # unexpected - keep the app alive and report it
            log.exception("Processing failed for %s", doc_id)
            self.db.update_document(doc_id, status="error", stage="error", error=f"Processing failed: {exc}")
            self._set_progress(doc_id, "error")

    def _stage(self, doc_id: str, stage: str) -> None:
        self._set_progress(doc_id, stage)
        self.db.update_document(doc_id, stage=stage)

    # ------------------------------------------------------------------ queries
    def get(self, doc_id: str) -> dict:
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError("not_found", "Document not found.")
        return self._public(doc)

    def list(self) -> list[dict]:
        return [self._public(d) for d in self.db.list_documents()]

    def ready_ids(self) -> list[str]:
        return [d["id"] for d in self.db.list_documents() if d["status"] == "ready"]

    def _public(self, doc: dict) -> dict:
        with self._lock:
            progress = dict(self._progress.get(doc["id"], {}))
        return {
            "id": doc["id"],
            "filename": doc["filename"],
            "title": doc["title"] or Path(doc["filename"]).stem,
            "authors": doc["authors"],
            "status": doc["status"],
            "stage": doc["stage"],
            "progress": {"done": progress.get("done"), "total": progress.get("total")} if doc["status"] == "processing" else None,
            "error": doc["error"],
            "page_count": doc["page_count"],
            "chunk_count": doc["chunk_count"],
            "word_count": doc["word_count"],
            "file_size": doc["file_size"],
            "is_demo": doc["is_demo"],
            "created_at": doc["created_at"],
            "metadata": doc["metadata"],
        }

    def delete(self, doc_id: str) -> None:
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError("not_found", "Document not found.")
        self.store.remove(doc_id)
        self.evidence.forget(doc_id)
        self.db.delete_document(doc_id)
        try:
            Path(doc["file_path"]).unlink(missing_ok=True)
        except OSError:
            log.warning("Could not delete file %s", doc["file_path"])
        with self._lock:
            self._progress.pop(doc_id, None)

    def file_path(self, doc_id: str) -> Path:
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError("not_found", "Document not found.")
        return Path(doc["file_path"])
