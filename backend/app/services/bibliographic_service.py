"""Bibliographic metadata: extraction at ingestion and direct answers to bibliographic questions.

Bibliographic facts (title, authors, publication date, venue) are not "content"
that semantic retrieval is good at: a question such as "Who is the author?"
has almost no lexical or semantic overlap with a block of names, so its
retrieval score is very low (≈ 0.15) even when the names are on page 1.
We therefore extract them once, deterministically, and store them with the
document record, separately from the passages.

Sources, in order of preference:
1. PDF document metadata (``title``, ``author``) — accepted only if it parses
   as plausible person names (metadata often contains "Microsoft Word - x.doc").
2. Front matter of page 1 — the lines between the title and the abstract /
   first section, parsed by a conservative person-name parser that rejects
   affiliations, e-mail addresses, footnotes and sentences.

Publication date/year comes only from explicit statements on page 1:
"Published …" lines, a short venue line that contains a year
("31st Conference on … (NIPS 2017)"), or a copyright line. Years inside body
paragraphs (citations such as "Peters et al., 2018") are never used, and the
PDF's ``creationDate``/``modDate`` are file metadata, never publication dates.
If nothing reliable is found the field stays ``None``. No LLM is involved.
"""

from __future__ import annotations

import re
import unicodedata

from app.services.pdf_service import ExtractedDocument

# ----------------------------------------------------------------------------- person names

_MARKERS = re.compile(r"[∗*†‡§¶#⋆✝✉♠♣♥♦]|\^\S+")
_SUPERSCRIPT = re.compile(r"(?<=[^\W\d_])\d+(?:,\d+)*\b")  # "Smith1,2" -> "Smith"
_EMAIL = re.compile(r"\S+@\S+|\{[^}]*\}@\S+")
_PARENS = re.compile(r"\([^)]*\)|\[[^\]]*\]")
_SPLIT = re.compile(r"\s*(?:,|;|&|\band\b|·|•|\s{3,})\s*")

PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da", "dos", "du", "la", "le", "bin", "ibn", "al", "el", "y", "ten", "ter"}

# Words that mark a line as an affiliation, heading or other non-name content.
NON_NAME_WORDS = {
    "university", "universität", "université", "universidad", "institute", "institut", "google", "brain", "research",
    "laboratory", "laboratories", "lab", "labs", "department", "dept", "school", "college", "center", "centre",
    "inc", "corp", "corporation", "ltd", "llc", "company", "facebook", "meta", "microsoft", "openai", "deepmind",
    "amazon", "ibm", "nvidia", "apple", "intel", "baidu", "alibaba", "tencent", "huawei", "samsung", "academy",
    "foundation", "hospital", "faculty", "group", "ai", "language", "science", "sciences", "engineering",
    "technology", "technologies", "computer", "computing", "abstract", "introduction", "keywords", "email",
    "conference", "proceedings", "journal", "arxiv", "preprint", "equal", "contribution", "correspondence",
    "corresponding", "affiliation", "national", "state", "systems", "network", "networks",
    "learning", "model", "models", "deep", "neural", "data", "paper", "draft", "submitted", "review", "anonymous",
    "usa", "uk", "china", "india", "germany", "france", "canada", "japan", "korea", "street", "road", "avenue",
}


def _is_initial(tok: str) -> bool:
    return bool(re.fullmatch(r"(?:[A-Z]\.?-?)+", tok)) and len(tok) <= 6


def _is_name_word(tok: str) -> bool:
    if not tok or not tok[0].isupper():
        return False
    core = tok.replace("-", "").replace("'", "").replace("’", "").replace(".", "")
    return core.isalpha() and len(core) >= 2 and not core.isupper()


def parse_person_name(part: str) -> str | None:
    """Return a cleaned person name, or None if ``part`` does not look like one."""
    part = " ".join(part.split()).strip(" .,:;")
    if not part or any(c.isdigit() for c in part) or "@" in part:
        return None
    tokens = part.split()
    if not 2 <= len(tokens) <= 5:
        return None
    words = 0
    for tok in tokens:
        if tok.lower() in NON_NAME_WORDS:
            return None
        if tok.lower() in PARTICLES:
            continue
        if _is_initial(tok):
            continue
        if _is_name_word(tok):
            words += 1
            continue
        return None
    if words == 0 or not (_is_name_word(tokens[-1]) or _is_initial(tokens[-1])):
        return None
    if words == 1 and not any(_is_initial(t) for t in tokens):
        # Single word + particle only ("van Gogh") is too ambiguous; "Ming-Wei Chang" has 2 words.
        return None
    return part


def clean_author_line(line: str) -> str:
    line = unicodedata.normalize("NFKC", line)
    line = _EMAIL.sub(" ", line)
    line = _PARENS.sub(" ", line)
    line = _MARKERS.sub(" ", line)
    line = _SUPERSCRIPT.sub("", line)
    return " ".join(line.split())


def parse_author_line(line: str) -> list[str]:
    """All names in the line, or [] unless *every* part of the line is a plausible name."""
    cleaned = clean_author_line(line)
    if not cleaned or len(cleaned) > 300:
        return []
    parts = [p for p in _SPLIT.split(cleaned) if p and p.strip(" .")]
    names = [parse_person_name(p) for p in parts]
    if not names or any(n is None for n in names):
        return []
    return names  # type: ignore[return-value]


def _dedupe(names: list[str]) -> list[str]:
    seen, out = set(), []
    for n in names:
        key = n.lower()
        if key not in seen:
            seen.add(key)
            out.append(n)
    return out


# ----------------------------------------------------------------------------- publication info

MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"], 1)}
MONTHS.update({m[:3]: i for m, i in list(MONTHS.items())})
MONTHS["sept"] = 9
_MONTH = r"(January|February|March|April|May|June|July|August|September|October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)\.?"
_YEAR = r"((?:19|20)\d{2})"
_DATE_PATTERNS = [
    (re.compile(rf"\b(\d{{1,2}})\s+{_MONTH}\s+{_YEAR}\b", re.I), ("d", "m", "y")),
    (re.compile(rf"\b{_MONTH}\s+(\d{{1,2}}),?\s+{_YEAR}\b", re.I), ("m", "d", "y")),
    (re.compile(rf"\b{_YEAR}-(\d{{2}})-(\d{{2}})\b"), ("y", "m", "d")),
    (re.compile(rf"\b{_MONTH}\s+{_YEAR}\b", re.I), ("m", "y")),
    (re.compile(rf"\b{_YEAR}\b"), ("y",)),
]
_PUBLISHED = re.compile(r"\b(?:published|publication date|date of publication)(?:\s+online)?(?:\s+on)?\s*[:\-–]?\s*(.{0,60})", re.I)
_VENUE = re.compile(
    r"\b(Proceedings of|Conference on|Workshop on|Symposium on|Journal of|Transactions on|Annual Meeting|"
    r"International Conference|Advances in Neural Information Processing|Findings of)\b"
    r"|\b(NeurIPS|NIPS|ICML|ICLR|ACL|EMNLP|NAACL|COLING|EACL|AACL|AAAI|IJCAI|CVPR|ICCV|ECCV|KDD|SIGIR|WWW|CHI|TACL|JMLR|LREC|INTERSPEECH|ICASSP)\s?['’]?\d{2,4}\b"
)
_COPYRIGHT = re.compile(r"(?:©|\(c\)|copyright)\s*(?:©\s*)?((?:19|20)\d{2})\b", re.I)


def parse_date(text: str) -> tuple[str | None, int | None]:
    """Return (ISO date if day+month+year are given, year) from the start of ``text``."""
    for pattern, order in _DATE_PATTERNS:
        m = pattern.search(text)
        if not m:
            continue
        parts = dict(zip(order, m.groups()))
        year = int(parts["y"])
        if "m" in parts and "d" in parts:
            month = parts["m"]
            month = int(month) if month.isdigit() else MONTHS.get(month.lower().rstrip("."))
            day = int(parts["d"])
            if month and 1 <= month <= 12 and 1 <= day <= 31:
                return f"{year:04d}-{month:02d}-{day:02d}", year
        return None, year
    return None, None


def _short_lines(doc: ExtractedDocument, page_index: int = 0):
    """Lines of short, non-body blocks on a page (headers, footers, author block, venue notes)."""
    if page_index >= len(doc.pages):
        return
    for block in doc.pages[page_index].blocks:
        if block.line_count > 4:
            continue  # body paragraphs contain citation years, never use them
        for line in block.text.split("\n"):
            line = " ".join(line.split())
            if line:
                yield line


def extract_publication(doc: ExtractedDocument) -> dict:
    result = {"publication_date": None, "publication_year": None, "publication_source": None, "publication_evidence": None,
              "venue": None, "venue_evidence": None}
    for line in _short_lines(doc):
        if len(line) > 260:
            continue
        pub = _PUBLISHED.search(line)
        if pub and result["publication_year"] is None:
            date, year = parse_date(pub.group(1))
            if year:
                result.update(publication_date=date, publication_year=year, publication_source="front_matter",
                              publication_evidence={"page": 1, "text": line})
        if _VENUE.search(line) and result["venue"] is None:
            _, year = parse_date(line)
            if year:  # a venue line is only trusted for the year if it states one itself
                result["venue"] = line.rstrip(" .")
                result["venue_evidence"] = {"page": 1, "text": line}
                if result["publication_year"] is None:
                    result.update(publication_year=year, publication_source="front_matter",
                                  publication_evidence={"page": 1, "text": line})
        cr = _COPYRIGHT.search(line)
        if cr and result["publication_year"] is None:
            result.update(publication_year=int(cr.group(1)), publication_source="front_matter",
                          publication_evidence={"page": 1, "text": line})
    return result


# ----------------------------------------------------------------------------- authors

def _front_matter_blocks(doc: ExtractedDocument):
    """Page-1 blocks after the title and before the abstract / first numbered section."""
    if not doc.pages:
        return []
    page = doc.pages[0]
    title_norm = " ".join((doc.title or "").split()).lower()
    title_bottom = None
    stop_top = page.height * 0.6
    for b in page.blocks:
        flat = " ".join(b.text.split()).lower()
        if title_norm and len(flat) > 3 and flat in title_norm.replace("[synthetic demo] ", ""):
            title_bottom = max(title_bottom or 0, b.bbox[3])
        first_line = flat.split(" ")[0] if flat else ""
        if re.match(r"^(abstract|introduction|1\.?\s+introduction|keywords)\b", flat) or first_line == "abstract":
            stop_top = min(stop_top, b.bbox[1])
    start = title_bottom if title_bottom is not None else 0
    return [b for b in page.blocks if b.bbox[1] >= start - 1 and b.bbox[1] < stop_top]


def extract_front_matter_authors(doc: ExtractedDocument) -> tuple[list[str], str | None]:
    names: list[str] = []
    evidence: list[str] = []
    for block in _front_matter_blocks(doc):
        for line in block.text.split("\n"):
            found = parse_author_line(line)
            if found:
                names.extend(found)
                evidence.append(" ".join(line.split()))
    names = _dedupe(names)[:40]
    return names, ("; ".join(evidence) if evidence else None)


def parse_metadata_authors(value: str | None) -> list[str]:
    if not value or len(value) > 500:
        return []
    return _dedupe(parse_author_line(value.replace("\n", ", ")))


# ----------------------------------------------------------------------------- public API

def extract_bibliography(doc: ExtractedDocument) -> dict:
    """Bibliographic record for a document. Unknown fields are None / []."""
    meta = doc.metadata or {}
    meta_title = (meta.get("title") or "").strip()
    title_source = None
    if doc.title:
        title_source = "pdf_metadata" if meta_title and doc.title == meta_title else "front_matter"

    authors = parse_metadata_authors(meta.get("author"))
    authors_source = "pdf_metadata" if authors else None
    fm_names, fm_evidence = extract_front_matter_authors(doc)
    if not authors and fm_names:
        authors, authors_source = fm_names, "front_matter"
    # Show page-1 evidence whenever the front matter lists (some of) the same names.
    authors_evidence = None
    if fm_evidence and {n.lower() for n in authors} & {n.lower() for n in fm_names}:
        authors_evidence = {"page": 1, "text": fm_evidence}

    record = {
        "title": doc.title,
        "title_source": title_source,
        "authors": authors,
        "authors_source": authors_source,
        "authors_evidence": authors_evidence,
        **extract_publication(doc),
        # File-level dates are kept for transparency but are NOT publication dates.
        "pdf_file_dates": {"created": meta.get("creationDate"), "modified": meta.get("modDate")},
    }
    return record


# ----------------------------------------------------------------------------- question intent

_INTENTS = [
    ("authors", re.compile(
        r"\bwho\s+(is|are|was|were)\s+(the\s+)?(main\s+|first\s+|lead\s+)?(authors?|writers?)\b"
        r"|\bwho\s+(wrote|authored|created|published|writes)\b"
        r"|\b(authors?'?s?|writers?)'?\s+names?\b|\bnames?\s+of\s+the\s+authors?\b"
        r"|\blist\s+(of\s+)?(all\s+)?(the\s+)?authors\b|\bwho\s+are\s+the\s+researchers\b"
        r"|^\s*(the\s+)?authors?\s*\??\s*$", re.I)),
    ("publication", re.compile(
        r"\bwhen\s+(was|is|were)\s+(this|the|it)\b.*\bpublished\b|\bwhat\s+year\b.*\bpublished\b"
        r"|\bpublication\s+(date|year)\b|\b(date|year)\s+of\s+publication\b|\bpublished\s+(when|in\s+which\s+year)\b"
        r"|\bwhen\s+was\s+it\s+(published|released)\b", re.I)),
    ("venue", re.compile(
        r"\b(which|what)\s+(venue|conference|journal)\b|\bpublished\s+in\s+(which|what)\b"
        r"|\bwhere\s+was\s+(this|the|it)\b.*\bpublished\b|\bpublication\s+venue\b", re.I)),
    ("title", re.compile(
        r"\bwhat\s+(is|'s)\s+the\s+(title|name)\s+of\s+(this|the)\s+(paper|article|work|study)\b"
        r"|\bwhat\s+is\s+(this|the)\s+paper\s+(called|titled)\b|\bwhat('s|\s+is)\s+the\s+(paper'?s?\s+)?title\b"
        r"|\b(paper|article)'?s?\s+title\b", re.I)),
]


def detect_bibliographic_intent(question: str) -> str | None:
    for intent, pattern in _INTENTS:
        if pattern.search(question):
            return intent
    return None


SOURCE_LABELS = {"pdf_metadata": "PDF document metadata", "front_matter": "Front matter"}

UNAVAILABLE = {
    "authors": "author names not available in the paper.",
    "publication": "publication date not available in the paper.",
    "venue": "venue not available in the paper.",
    "title": "title not available in the paper.",
}
UNAVAILABLE_ANSWER = {
    "publication": "Publication date: Not available in the paper.",
    "venue": "Venue: Not available in the paper.",
}


def _join_names(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names)


def bibliographic_item(intent: str, record: dict) -> dict | None:
    """Turn a stored record into an answer item for one paper, or None if the field is unknown."""
    if intent == "authors":
        names = record.get("authors") or []
        if not names:
            return None
        answer = f"The author is {names[0]}." if len(names) == 1 else f"The authors are {_join_names(names)}."
        source, evidence, values, value = record.get("authors_source"), record.get("authors_evidence"), names, _join_names(names)
    elif intent == "publication":
        year = record.get("publication_year")
        if not year:
            return None
        value = record.get("publication_date") or str(year)  # never pad a year into a full date
        answer = f"Published: {value}."
        source, evidence, values = record.get("publication_source"), record.get("publication_evidence"), [value]
    elif intent == "venue":
        value = record.get("venue")
        if not value:
            return None
        answer = f"Venue: {value}."
        source, evidence, values = "front_matter", record.get("venue_evidence"), [value]
    elif intent == "title":
        value = record.get("title")
        if not value:
            return None
        answer = f"The title is “{value}”."
        source, values = record.get("title_source"), [value]
        evidence = {"page": 1, "text": value} if source == "front_matter" else None
    else:
        return None
    return {
        "field": intent,
        "value": value,
        "values": values,
        "answer": answer,
        "source": source,
        "source_label": SOURCE_LABELS.get(source, source),
        "page": (evidence or {}).get("page"),
        "evidence_text": (evidence or {}).get("text"),
    }
