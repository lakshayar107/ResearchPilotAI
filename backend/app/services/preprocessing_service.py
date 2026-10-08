"""Text normalisation, header/footer removal, sentence segmentation and section detection.

These are classic NLP preprocessing steps applied to the raw PDF text before
chunking and embedding:

* Unicode NFKC normalisation (fixes ligatures such as "ﬁ" -> "fi")
* De-hyphenation of words split across line breaks
* Removal of running headers/footers and bare page numbers
* Rule-based sentence segmentation that is aware of academic abbreviations
* Heading detection (numbering patterns, known section names, font statistics)
  and mapping of each heading to a canonical rhetorical category
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass

from app.services.pdf_service import ExtractedDocument, TextBlock

# ----------------------------------------------------------------------------- normalisation

_CONTROL = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f­​-‍﻿]")
_LINEBREAK_HYPHEN = re.compile(r"(\w)-\n(\w)")
_WS = re.compile(r"[ \t ]+")


def normalize_text(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = _CONTROL.sub("", text)
    text = _LINEBREAK_HYPHEN.sub(lambda m: m.group(1) + m.group(2) if m.group(2).islower() else m.group(0).replace("\n", ""), text)
    text = text.replace("\n", " ")
    text = _WS.sub(" ", text)
    return text.strip()


WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9'\-]*|\d+(?:\.\d+)?")


def tokenize(text: str) -> list[str]:
    return WORD_RE.findall(text)


def word_count(text: str) -> int:
    return len(text.split())


# ----------------------------------------------------------------------------- sentence segmentation

_ABBREVIATIONS = {
    "e.g", "i.e", "et al", "etc", "fig", "figs", "eq", "eqs", "tab", "sec", "secs", "vs", "cf", "approx",
    "no", "vol", "pp", "dr", "prof", "mr", "ms", "al", "resp", "ref", "refs", "ch", "app", "jan", "feb",
    "mar", "apr", "jun", "jul", "aug", "sep", "sept", "oct", "nov", "dec", "inc", "ltd", "corp",
}
_SENTENCE_CANDIDATE = re.compile(r"([.!?])([\"')\]]*)\s+(?=[\"'(\[]?[A-Z0-9])")


def split_sentences(text: str) -> list[str]:
    """Split text into sentences, protecting common academic abbreviations and decimals."""
    sentences: list[str] = []
    start = 0
    for match in _SENTENCE_CANDIDATE.finditer(text):
        end = match.end(2)
        preceding = text[start:match.start(1)]
        last_token = preceding.rsplit(" ", 1)[-1].lower().strip("([")
        if last_token in _ABBREVIATIONS or (len(last_token) == 1 and last_token.isalpha()):
            continue  # "et al." / "Fig." / initials like "A."
        if last_token.endswith("et al") or re.fullmatch(r"(e\.g|i\.e)", last_token):
            continue
        sentence = text[start:end].strip()
        if sentence:
            sentences.append(sentence)
        start = match.end()
    tail = text[start:].strip()
    if tail:
        sentences.append(tail)
    return sentences


# ----------------------------------------------------------------------------- headers / footers

def _signature(text: str) -> str:
    return re.sub(r"\d+", "#", " ".join(text.lower().split()))


def remove_running_headers(doc: ExtractedDocument) -> int:
    """Drop blocks that repeat on many pages (journal headers, footers) and bare page numbers."""
    removed = 0
    if doc.page_count >= 3:
        counts = Counter(
            _signature(b.text) for p in doc.pages for b in {_signature(x.text): x for x in p.blocks}.values()
            if len(b.text) < 120
        )
        threshold = max(3, int(doc.page_count * 0.5))
        repeated = {sig for sig, n in counts.items() if n >= threshold}
    else:
        repeated = set()
    for page in doc.pages:
        kept: list[TextBlock] = []
        for block in page.blocks:
            stripped = block.text.strip()
            if _signature(stripped) in repeated or re.fullmatch(r"(page\s*)?\d{1,4}(\s*(of|/)\s*\d+)?", stripped, re.I):
                removed += 1
                continue
            kept.append(block)
        page.blocks = kept
    return removed


# ----------------------------------------------------------------------------- section detection

SECTION_CATEGORIES: list[tuple[str, tuple[str, ...]]] = [
    ("abstract", ("abstract",)),
    ("references", ("references", "bibliography", "works cited", "literature cited")),
    ("acknowledgements", ("acknowledgement", "acknowledgment", "acknowledgements", "acknowledgments", "funding")),
    ("appendix", ("appendix", "appendices", "supplementary")),
    ("limitations", ("limitation", "threats to validity", "weakness", "ethical consideration", "ethics statement", "broader impact")),
    ("conclusion", ("conclusion", "concluding", "summary", "future work", "outlook")),
    ("introduction", ("introduction", "motivation", "overview")),
    ("related_work", ("related work", "prior work", "background", "literature review", "previous work")),
    ("data", ("dataset", "data set", "data collection", "corpus", "corpora", "data")),
    ("results", ("result", "findings", "analysis", "ablation", "performance", "comparison")),
    ("evaluation", ("evaluation", "metric", "benchmark")),
    ("experiments", ("experiment", "setup", "training", "implementation", "hyperparameter")),
    ("discussion", ("discussion",)),
    ("methodology", ("method", "approach", "model", "architecture", "framework", "proposed", "algorithm", "system design", "technique", "pipeline")),
]

KNOWN_HEADINGS = {kw for _, kws in SECTION_CATEGORIES for kw in kws}
_NUMBERED = re.compile(r"^(?P<num>(\d{1,2}(\.\d{1,2}){0,3})|[IVX]{1,5}|[A-H])[.)]?\s+(?P<title>[A-Z][^\n]{1,90})$")
_CAPTION = re.compile(r"^(fig(ure)?|table|tab|algorithm|eq(uation)?)\.?\s*\d", re.I)


def canonical_category(heading: str) -> str | None:
    title = _NUMBERED.match(heading)
    text = (title.group("title") if title else heading).lower()
    for category, keywords in SECTION_CATEGORIES:
        if any(re.search(rf"\b{re.escape(kw)}", text) for kw in keywords):
            return category
    return None


@dataclass
class HeadingInfo:
    title: str
    level: int  # 1 = top-level section, 2+ = subsection
    category: str | None


def detect_heading(block: TextBlock, body_font_size: float) -> HeadingInfo | None:
    """Return heading info if this text block looks like a section heading."""
    text = " ".join(block.text.split())
    if not text or len(text) > 100 or block.line_count > 2 or _CAPTION.match(text):
        return None
    words = text.split()
    if len(words) > 12:
        return None
    stands_out = block.is_bold or block.font_size >= body_font_size * 1.08

    bare = re.sub(r"^[\d.IVX]+\s*", "", text).rstrip(":").strip().lower()
    if bare in KNOWN_HEADINGS or bare in {k + "s" for k in KNOWN_HEADINGS}:
        level = 2 if re.match(r"^\d+\.\d+", text) else 1
        return HeadingInfo(text.rstrip(":"), level, canonical_category(text))

    numbered = _NUMBERED.match(text)
    if numbered and stands_out and not text.endswith(".") and sum(c.isalpha() for c in text) >= 4:
        num = numbered.group("num")
        level = num.count(".") + 1 if num[0].isdigit() else 1
        return HeadingInfo(text, level, canonical_category(text))

    if stands_out and block.font_size >= body_font_size * 1.2 and len(words) <= 8 and text[0].isupper() and not text.endswith("."):
        return HeadingInfo(text, 1, canonical_category(text))
    return None


def split_leading_heading(block: TextBlock, body_font_size: float) -> tuple[HeadingInfo | None, str]:
    """Handle blocks such as "Abstract\\nThe dominant sequence ..." where the heading shares a block with body text."""
    first, _, rest = block.text.partition("\n")
    first_clean = " ".join(first.split())
    bare = re.sub(r"^[\d.IVX]+\s*", "", first_clean).rstrip(":.").strip().lower()
    if rest and (bare in KNOWN_HEADINGS or bare in {k + "s" for k in KNOWN_HEADINGS}):
        return HeadingInfo(first_clean.rstrip(":."), 1, canonical_category(first_clean)), rest
    return None, block.text
