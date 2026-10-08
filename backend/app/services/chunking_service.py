"""Page-aware, section-aware, sentence-based chunking.

Design decisions:
* A chunk never crosses a page boundary, so every chunk has exactly one true
  page number (we never have to guess or interpolate citations).
* A chunk never crosses a section boundary, so each chunk has one section label.
* Chunks are built from whole sentences up to ~``target_words`` words, with a
  one-sentence overlap between consecutive chunks of the same page/section to
  preserve context across chunk edges.
* Section headings are not chunks themselves but are prepended to the text we
  embed (contextual embedding), which helps queries such as "limitations".
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.services.pdf_service import ExtractedDocument
from app.services.preprocessing_service import (
    detect_heading,
    normalize_text,
    split_leading_heading,
    split_sentences,
    word_count,
)

FRONT_MATTER = "Front matter"


@dataclass
class Chunk:
    chunk_id: str
    document_id: str
    position: int
    page_number: int
    section: str
    section_category: str
    text: str
    bboxes: list[tuple[float, float, float, float]] = field(default_factory=list)

    @property
    def word_count(self) -> int:
        return word_count(self.text)

    @property
    def is_reference(self) -> bool:
        return self.section_category == "references"

    @property
    def embedding_text(self) -> str:
        if self.section == FRONT_MATTER:
            return self.text
        return f"{self.section}. {self.text}"

    def to_record(self) -> dict:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "position": self.position,
            "page_number": self.page_number,
            "section": self.section,
            "section_category": self.section_category,
            "text": self.text,
            "word_count": self.word_count,
            "bboxes": [list(b) for b in self.bboxes],
            "is_reference": self.is_reference,
        }


@dataclass
class _Paragraph:
    page_number: int
    section: str
    category: str
    text: str
    bbox: tuple[float, float, float, float]


@dataclass
class ChunkingResult:
    chunks: list[Chunk]
    sections: list[dict]  # [{"title", "category", "page_number"}]
    paragraph_count: int
    sentence_count: int


def segment_paragraphs(doc: ExtractedDocument) -> tuple[list[_Paragraph], list[dict]]:
    """Walk the blocks in reading order, tracking the current section."""
    section, category, top_category = FRONT_MATTER, "front_matter", "front_matter"
    sections: list[dict] = []
    paragraphs: list[_Paragraph] = []
    title_norm = " ".join((doc.title or "").split()).lower()
    title_words = {w.strip(":,.").lower() for w in (doc.title or "").split() if len(w.strip(":,.")) >= 3}

    for page in doc.pages:
        for block in page.blocks:
            flat = " ".join(block.text.split())
            if page.page_number == 1 and title_norm and len(flat) > 3 and flat.lower() in title_norm:
                continue  # the paper title (possibly split over blocks) is metadata, not a heading
            heading = detect_heading(block, doc.body_font_size)
            body = block.text
            if heading is None:
                heading, body = split_leading_heading(block, doc.body_font_size)
                if heading is None:
                    body = block.text
            if heading is not None:
                if heading.level == 1:
                    top_category = heading.category or _title_named_section(heading.title, title_words) or "other"
                    category = top_category
                elif top_category in {"related_work", "references", "appendix", "acknowledgements", "methodology"}:
                    # e.g. "2.1 ... Approaches" under Related Work is not our method; "3.1 Pre-training BERT" under
                    # the method section is still method.
                    category = top_category if not (top_category == "methodology" and heading.category == "data") else "data"
                else:
                    category = heading.category or top_category
                section = heading.title
                sections.append({"title": section, "category": category, "page_number": page.page_number})
                if body is block.text:
                    continue
            text = normalize_text(body)
            if word_count(text) < 3:
                continue
            paragraphs.append(_Paragraph(page.page_number, section, category, text, block.bbox))
    return paragraphs, sections


def chunk_document(
    doc: ExtractedDocument,
    document_id: str,
    target_words: int = 120,
    max_words: int = 170,
    overlap_sentences: int = 1,
) -> ChunkingResult:
    paragraphs, sections = segment_paragraphs(doc)
    chunks: list[Chunk] = []
    sentence_total = 0

    buffer: list[str] = []
    buffer_boxes: list[tuple] = []
    current_key: tuple[int, str] | None = None
    current_category = "front_matter"

    def emit(carry_overlap: bool) -> None:
        nonlocal buffer, buffer_boxes
        if not buffer or current_key is None:
            return
        text = " ".join(buffer).strip()
        if word_count(text) >= 3:
            position = len(chunks)
            chunks.append(
                Chunk(
                    chunk_id=f"{document_id}:{position:04d}",
                    document_id=document_id,
                    position=position,
                    page_number=current_key[0],
                    section=current_key[1],
                    section_category=current_category,
                    text=text,
                    bboxes=list(dict.fromkeys(buffer_boxes)),
                )
            )
        if carry_overlap and overlap_sentences > 0:
            buffer = buffer[-overlap_sentences:]
            buffer_boxes = buffer_boxes[-1:]
        else:
            buffer, buffer_boxes = [], []

    for para in paragraphs:
        key = (para.page_number, para.section)
        if key != current_key:
            emit(carry_overlap=False)
            current_key, current_category = key, para.category
        sentences = split_sentences(para.text)
        sentence_total += len(sentences)
        for sentence in sentences:
            for piece in _split_long(sentence, max_words):
                if buffer and word_count(" ".join(buffer)) + word_count(piece) > max_words:
                    emit(carry_overlap=True)
                buffer.append(piece)
                buffer_boxes.append(para.bbox)
                if word_count(" ".join(buffer)) >= target_words:
                    emit(carry_overlap=True)
        if buffer_boxes and buffer_boxes[-1] != para.bbox:
            buffer_boxes.append(para.bbox)
    emit(carry_overlap=False)

    # An overlap-only tail duplicates the previous chunk; drop exact suffix duplicates.
    deduped: list[Chunk] = []
    for chunk in chunks:
        if deduped and deduped[-1].page_number == chunk.page_number and chunk.text in deduped[-1].text:
            continue
        chunk.position = len(deduped)
        chunk.chunk_id = f"{document_id}:{chunk.position:04d}"
        deduped.append(chunk)

    return ChunkingResult(deduped, sections, len(paragraphs), sentence_total)


def _title_named_section(heading: str, title_words: set[str]) -> str | None:
    """A top-level section named after the paper's system (e.g. "3 BERT" in the BERT paper) describes the method."""
    words = {w.lower() for w in re.sub(r"^[\dIVX.]+\s*", "", heading).split() if len(w) >= 3}
    return "methodology" if words and words <= title_words else None


def _split_long(sentence: str, max_words: int) -> list[str]:
    words = sentence.split()
    if len(words) <= max_words:
        return [sentence]
    return [" ".join(words[i:i + max_words]) for i in range(0, len(words), max_words)]
