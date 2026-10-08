"""Source viewer: passage + surrounding context + rendered PDF page with the passage highlighted.

The highlight uses the bounding boxes of the PDF text blocks the passage was
built from (recorded at ingestion), so it marks the real location on the real page.
"""

from __future__ import annotations

import pymupdf as fitz

from app.models.database import Database
from app.utils.errors import NotFoundError


class SourceService:
    def __init__(self, db: Database):
        self.db = db

    def passage(self, chunk_id: str) -> dict:
        chunk = self.db.get_chunks_by_ids([chunk_id]).get(chunk_id)
        if chunk is None:
            raise NotFoundError("not_found", "Passage not found.")
        doc = self.db.get_document(chunk["document_id"])
        prev, nxt = self.db.get_chunk_neighbors(chunk["document_id"], chunk["position"])
        return {
            "chunk_id": chunk_id,
            "document_id": chunk["document_id"],
            "document_name": (doc or {}).get("title") or (doc or {}).get("filename"),
            "page_number": chunk["page_number"],
            "page_count": (doc or {}).get("page_count"),
            "section": chunk["section"],
            "text": chunk["text"],
            "previous": _neighbor(prev),
            "next": _neighbor(nxt),
            "has_highlight": bool(chunk["bboxes"]),
        }

    def page_text(self, doc_id: str, page_number: int) -> dict:
        page = self.db.get_page(doc_id, page_number)
        if page is None:
            raise NotFoundError("not_found", f"Page {page_number} not found.")
        return {"document_id": doc_id, "page_number": page_number, "text": page["text"]}

    def render_page(self, doc_id: str, page_number: int, chunk_id: str | None = None, zoom: float = 1.6) -> bytes:
        doc = self.db.get_document(doc_id)
        if doc is None:
            raise NotFoundError("not_found", "Document not found.")
        with fitz.open(doc["file_path"]) as pdf:
            if not 1 <= page_number <= pdf.page_count:
                raise NotFoundError("not_found", f"Page {page_number} does not exist in this document.")
            page = pdf[page_number - 1]
            if chunk_id:
                chunk = self.db.get_chunks_by_ids([chunk_id]).get(chunk_id)
                if chunk and chunk["document_id"] == doc_id and chunk["page_number"] == page_number:
                    for box in chunk["bboxes"]:
                        rect = fitz.Rect(box) + (-3, -2, 3, 2)
                        # Modifies only the in-memory copy; the stored PDF is untouched.
                        page.draw_rect(rect, color=(0.95, 0.65, 0.05), fill=(1.0, 0.85, 0.2), fill_opacity=0.28, width=1.2, overlay=True)
            pix = page.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
            return pix.tobytes("png")


def _neighbor(chunk: dict | None) -> dict | None:
    if chunk is None:
        return None
    return {"chunk_id": chunk["chunk_id"], "page_number": chunk["page_number"], "section": chunk["section"], "text": chunk["text"]}
