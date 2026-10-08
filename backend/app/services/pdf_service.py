"""PDF validation and layout-aware text extraction with PyMuPDF.

We extract text block-by-block (PyMuPDF "dict" mode) rather than as one flat
string so that we keep, for every block: its page number, bounding box and
dominant font size/weight. Page numbers drive evidence citations; font
statistics drive section-heading detection; bounding boxes drive the
highlighted page preview in the source viewer.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass, field

import pymupdf as fitz  # PyMuPDF

from app.utils.errors import InvalidDocumentError

ARXIV_STAMP = re.compile(r"^arXiv:\d{4}\.\d{4,5}", re.IGNORECASE)
MIN_CHARS_PER_PAGE = 80  # below this on average we treat the PDF as scanned/image-only


@dataclass
class TextBlock:
    text: str
    bbox: tuple[float, float, float, float]
    font_size: float
    is_bold: bool
    line_count: int


@dataclass
class PageContent:
    page_number: int  # 1-based, matches the number a reader sees in a PDF viewer
    blocks: list[TextBlock]
    width: float
    height: float

    @property
    def text(self) -> str:
        return "\n\n".join(b.text for b in self.blocks)


@dataclass
class ExtractedDocument:
    pages: list[PageContent]
    metadata: dict = field(default_factory=dict)
    title: str | None = None
    body_font_size: float = 10.0

    @property
    def page_count(self) -> int:
        return len(self.pages)

    @property
    def char_count(self) -> int:
        return sum(len(p.text) for p in self.pages)


def validate_pdf_bytes(data: bytes, max_bytes: int) -> None:
    if not data:
        raise InvalidDocumentError("empty_file", "The uploaded file is empty.")
    if len(data) > max_bytes:
        raise InvalidDocumentError(
            "file_too_large",
            f"The file is {len(data) / 1e6:.1f} MB; the limit is {max_bytes / 1e6:.0f} MB.",
        )
    if not data.lstrip()[:5].startswith(b"%PDF-"):
        raise InvalidDocumentError("invalid_pdf", "This file is not a valid PDF (missing %PDF header).")


def extract_pdf(path_or_bytes: str | bytes) -> ExtractedDocument:
    try:
        doc = fitz.open(stream=path_or_bytes, filetype="pdf") if isinstance(path_or_bytes, bytes) else fitz.open(path_or_bytes)
    except Exception as exc:  # PyMuPDF raises various types for corrupt files
        raise InvalidDocumentError("invalid_pdf", f"The PDF could not be opened: {exc}") from exc

    with doc:
        if doc.needs_pass:
            raise InvalidDocumentError("encrypted_pdf", "This PDF is password-protected and cannot be read.")
        if doc.page_count == 0:
            raise InvalidDocumentError("empty_pdf", "This PDF has no pages.")

        pages: list[PageContent] = []
        for index, page in enumerate(doc):
            pages.append(_extract_page(page, index + 1))
        metadata = {k: v for k, v in (doc.metadata or {}).items() if v}

    extracted = ExtractedDocument(pages=pages, metadata=metadata)
    if extracted.char_count / extracted.page_count < MIN_CHARS_PER_PAGE:
        raise InvalidDocumentError(
            "no_text",
            "This document contains little or no machine-readable text (it may be a scanned PDF). "
            "OCR support can be added in a future version.",
            {"characters_extracted": extracted.char_count, "pages": extracted.page_count},
        )

    sizes = [b.font_size for p in pages for b in p.blocks for _ in range(max(1, len(b.text) // 50))]
    extracted.body_font_size = statistics.median(sizes) if sizes else 10.0
    extracted.title = _detect_title(extracted)
    return extracted


def _extract_page(page: fitz.Page, page_number: int) -> PageContent:
    blocks: list[TextBlock] = []
    data = page.get_text("dict", flags=fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_DEHYPHENATE)
    for block in data.get("blocks", []):
        if block.get("type") != 0:  # 0 = text, 1 = image
            continue
        line_texts: list[str] = []
        sizes: list[tuple[float, int]] = []
        bold_chars = 0
        total_chars = 0
        for line in block.get("lines", []):
            direction = line.get("dir", (1, 0))
            if abs(direction[1]) > 0.1:  # skip rotated text such as the arXiv margin stamp
                continue
            spans_text = "".join(span.get("text", "") for span in line.get("spans", []))
            if not spans_text.strip():
                continue
            line_texts.append(spans_text)
            for span in line.get("spans", []):
                n = len(span.get("text", "").strip())
                if n:
                    sizes.append((round(span.get("size", 0), 1), n))
                    total_chars += n
                    if span.get("flags", 0) & 16 or "bold" in span.get("font", "").lower():
                        bold_chars += n
        text = "\n".join(line_texts).strip()
        if not text or ARXIV_STAMP.match(text):
            continue
        weights: dict[float, int] = {}
        for size, n in sizes:
            weights[size] = weights.get(size, 0) + n
        dominant = max(weights, key=weights.get) if weights else 0.0
        blocks.append(
            TextBlock(
                text=text,
                bbox=tuple(round(v, 1) for v in block["bbox"]),
                font_size=dominant,
                is_bold=total_chars > 0 and bold_chars / total_chars > 0.6,
                line_count=len(line_texts),
            )
        )
    return PageContent(page_number=page_number, blocks=blocks, width=page.rect.width, height=page.rect.height)


def _detect_title(doc: ExtractedDocument) -> str | None:
    meta_title = (doc.metadata.get("title") or "").strip()
    if 8 <= len(meta_title) <= 250 and not re.search(r"\.(pdf|docx?|tex)$|^untitled|^microsoft", meta_title, re.I):
        return meta_title

    if not doc.pages:
        return None
    first = doc.pages[0]
    candidates = [
        b for b in first.blocks
        if b.bbox[1] < first.height * 0.5 and 2 <= len(b.text) <= 250 and b.font_size > doc.body_font_size * 1.15
    ]
    if not candidates:
        return None
    largest = max(b.font_size for b in candidates)
    title_blocks = [b for b in candidates if abs(b.font_size - largest) < 0.6]
    title = " ".join(" ".join(b.text.split()) for b in title_blocks[:2])
    return title or None
