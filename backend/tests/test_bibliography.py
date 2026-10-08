"""Bibliographic metadata: extraction at ingestion and routing of bibliographic questions."""

from pathlib import Path

import pymupdf as fitz
import pytest

from app.config import Settings
from app.services.bibliographic_service import detect_bibliographic_intent, extract_bibliography, parse_author_line
from app.services.demo_service import PAPERS, build_demo_pdf
from app.services.pdf_service import extract_pdf
from tests.conftest import ingest, make_services

BODY = (
    "We study evidence grounding for research assistants. Our method retrieves passages with sentence embeddings "
    "and answers only from retrieved evidence. Prior work (Smith et al., 2018; Lee and Park, 2015) relied on keyword "
    "search. We evaluate on a collection of computer science papers and report accuracy and F1 score."
)


def make_paper(path: Path, title: str, front_lines: list[str] = (), footer: str | None = None, metadata: dict | None = None) -> Path:
    doc = fitz.open()
    page = doc.new_page()
    page.insert_textbox(fitz.Rect(72, 60, 540, 110), title, fontsize=17, fontname="hebo")
    y = 120
    for line in front_lines:
        page.insert_text((72, y), line, fontsize=10, fontname="helv")
        y += 14
    page.insert_text((72, y + 20), "Abstract", fontsize=13, fontname="hebo")
    page.insert_textbox(fitz.Rect(72, y + 30, 540, y + 250), BODY + " " + BODY, fontsize=10.5, fontname="helv")
    if footer:
        page.insert_text((72, 760), footer, fontsize=8, fontname="helv")
    page2 = doc.new_page()
    page2.insert_text((72, 80), "2 Method", fontsize=13, fontname="hebo")
    page2.insert_textbox(fitz.Rect(72, 100, 540, 400), BODY + " " + BODY, fontsize=10.5, fontname="helv")
    doc.set_metadata({"title": "", "author": "", **(metadata or {})})
    doc.save(path)
    doc.close()
    return path


def bib(path: Path) -> dict:
    return extract_bibliography(extract_pdf(str(path)))


# ---------------------------------------------------------------- extraction (A–F)

def test_a_author_from_pdf_metadata(tmp_path):
    record = bib(make_paper(tmp_path / "a.pdf", "Grounded Answers for Paper Reading", metadata={"author": "Jane Doe; John Smith"}))
    assert record["authors"] == ["Jane Doe", "John Smith"]
    assert record["authors_source"] == "pdf_metadata"


def test_b_author_from_front_matter_when_metadata_missing(tmp_path):
    record = bib(make_paper(tmp_path / "b.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia and Wei Zhang", "University of Somewhere"]))
    assert record["authors"] == ["Maria Garcia", "Wei Zhang"]
    assert record["authors_source"] == "front_matter"
    assert record["authors_evidence"]["page"] == 1


def test_c_multiple_authors_on_separate_lines_are_all_preserved(tmp_path):
    lines = ["Ashley R. Cole*", "University of Example", "ashley@example.edu", "Bram van der Berg†", "Google Research", "Chen Li1,2"]
    record = bib(make_paper(tmp_path / "c.pdf", "Grounded Answers for Paper Reading", lines))
    assert record["authors"] == ["Ashley R. Cole", "Bram van der Berg", "Chen Li"]


def test_name_parser_rejects_affiliations_and_sentences():
    assert parse_author_line("Google Brain") == []
    assert parse_author_line("University of Toronto") == []
    assert parse_author_line("Provided proper attribution is provided, Google hereby grants permission") == []
    assert parse_author_line("avaswani@google.com") == []
    assert parse_author_line("Jacob Devlin, Ming-Wei Chang, Łukasz Kaiser") == ["Jacob Devlin", "Ming-Wei Chang", "Łukasz Kaiser"]


def test_d_publication_date_and_venue_year(tmp_path):
    record = bib(make_paper(tmp_path / "d1.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"], footer="Published: 14 March 2021"))
    assert record["publication_date"] == "2021-03-14"
    assert record["publication_year"] == 2021
    record = bib(make_paper(tmp_path / "d2.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"],
                            footer="Proceedings of the 60th Annual Meeting of the ACL (ACL 2022), Dublin, Ireland."))
    assert record["publication_year"] == 2022
    assert record["publication_date"] is None  # only the year is stated - never pad it into a full date
    assert "Annual Meeting" in record["venue"]


def test_e_pdf_creation_date_is_not_a_publication_date(tmp_path):
    path = make_paper(tmp_path / "e.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"],
                      metadata={"creationDate": "D:20240410211143Z", "modDate": "D:20240411000000Z"})
    record = bib(path)
    assert record["pdf_file_dates"]["created"] == "D:20240410211143Z"
    assert record["publication_year"] is None and record["publication_date"] is None


def test_f_no_author_information_and_citation_years_ignored(tmp_path):
    record = bib(make_paper(tmp_path / "f.pdf", "Grounded Answers for Paper Reading"))
    assert record["authors"] == []
    assert record["authors_source"] is None
    # "(Smith et al., 2018)" in the body is a citation, not a publication year.
    assert record["publication_year"] is None


def test_demo_paper_authors_from_metadata_and_from_front_matter(tmp_path):
    path = tmp_path / "demo.pdf"
    build_demo_pdf(path, PAPERS["synthetic_demo_paper_a.pdf"])
    assert bib(path)["authors"] == ["Demo Author A", "Demo Author B"]
    # Same paper with its PDF metadata removed: the names must come from the page itself.
    stripped = tmp_path / "demo_no_meta.pdf"
    with fitz.open(path) as doc:
        doc.set_metadata({})
        doc.save(stripped)
    record = bib(stripped)
    assert record["authors"] == ["Demo Author A", "Demo Author B"]
    assert record["authors_source"] == "front_matter"


# ---------------------------------------------------------------- intent detection

@pytest.mark.parametrize("q,intent", [
    ("Who is the author?", "authors"),
    ("Who are the authors?", "authors"),
    ("Who wrote this paper?", "authors"),
    ("What are the authors' names?", "authors"),
    ("When was this paper published?", "publication"),
    ("What year was this paper published?", "publication"),
    ("What is the publication date?", "publication"),
    ("What is the title?", "title"),
    ("What venue was this published in?", "venue"),
    ("What methodology did the authors use?", None),
    ("What limitations did the authors mention?", None),
    ("What dataset was used?", None),
    ("Did the authors evaluate the system on Tamil-language data?", None),
])
def test_bibliographic_intent(q, intent):
    assert detect_bibliographic_intent(q) == intent


# ---------------------------------------------------------------- routing (G–K)

@pytest.fixture
def svc(tmp_path, embedder):
    return make_services(tmp_path, embedder)


def test_g_who_is_the_author_uses_metadata(svc, tmp_path):
    doc = ingest(svc, make_paper(tmp_path / "g.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia and Wei Zhang"]))
    r = svc.rag.answer("Who is the author?", [doc["id"]])
    assert r["pipeline"]["route"] == "bibliographic_metadata"
    assert r["answer_mode"] == "metadata"
    assert r["answer"] == "The authors are Maria Garcia, Wei Zhang."
    item = r["bibliography"][0]
    assert item["source"] == "front_matter" and item["page"] == 1
    assert r["evidence"]["top_relevance"] is None  # no fake retrieval score

    single = ingest(svc, make_paper(tmp_path / "g2.pdf", "A Single Author Study of Grounding", ["Maria Garcia"]))
    assert svc.rag.answer("Who wrote this paper?", [single["id"]])["answer"] == "The author is Maria Garcia."


def test_h_publication_answered_from_reliable_metadata(svc, tmp_path):
    doc = ingest(svc, make_paper(tmp_path / "h.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"], footer="Published: 14 March 2021"))
    r = svc.rag.answer("When was this paper published?", [doc["id"]])
    assert r["answer_mode"] == "metadata"
    assert r["answer"] == "Published: 2021-03-14."
    assert r["bibliography"][0]["evidence_text"] == "Published: 14 March 2021"


def test_e_creation_date_never_reported_as_published(svc, tmp_path):
    path = make_paper(tmp_path / "e2.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"], metadata={"creationDate": "D:20240410211143Z"})
    doc = ingest(svc, path)
    r = svc.rag.answer("When was this paper published?", [doc["id"]])
    assert r["evidence_status"] == "insufficient"
    assert r["answer"] == "Publication date: Not available in the paper."
    assert "2024" not in r["answer"]


def test_i_metadata_unavailable_falls_back_to_retrieval(svc, tmp_path):
    doc = ingest(svc, make_paper(tmp_path / "i.pdf", "Grounded Answers for Paper Reading"))
    r = svc.rag.answer("Who is the author?", [doc["id"]])
    assert r["pipeline"]["route"] == "bibliographic_fallback"
    assert r["answer_mode"] != "metadata"
    assert "ordinary passage retrieval" in r["notice"]
    assert r["sources"]  # the normal pipeline ran and returned passages


def test_j_normal_questions_still_use_semantic_retrieval(svc, pdf_dir):
    doc = ingest(svc, pdf_dir / "synthetic_demo_paper_a.pdf")
    r = svc.rag.answer("What dataset was used?", [doc["id"]])
    assert r["pipeline"]["route"] == "semantic_retrieval"
    assert r["evidence_status"] == "strong" and r["sources"][0]["page"] == 2
    r = svc.rag.answer("What methodology did the authors use?", [doc["id"]])
    assert r["pipeline"]["route"] == "semantic_retrieval"
    assert r["sources"][0]["section_category"] == "methodology"
    assert svc.rag.answer("Who is the author?", [doc["id"]])["answer"] == "The authors are Demo Author A, Demo Author B."


def test_k_evidence_thresholds_unchanged():
    s = Settings(_env_file=None)
    assert (s.strong_threshold, s.possible_threshold) == (0.60, 0.42)


def test_bibliography_stored_with_document_and_backfilled(svc, tmp_path):
    doc = ingest(svc, make_paper(tmp_path / "s.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia and Wei Zhang"]))
    assert doc["metadata"]["bibliography"]["authors"] == ["Maria Garcia", "Wei Zhang"]
    assert doc["authors"] == "Maria Garcia, Wei Zhang"
    # A paper indexed before this feature existed has no record: it is computed on demand, without re-indexing.
    meta = {k: v for k, v in doc["metadata"].items() if k != "bibliography"}
    svc.db.update_document(doc["id"], metadata=meta)
    assert svc.documents.bibliography(doc["id"])["authors"] == ["Maria Garcia", "Wei Zhang"]
    assert "bibliography" in svc.db.get_document(doc["id"])["metadata"]


def test_evaluation_run_records_metadata_evidence(svc, tmp_path):
    doc = ingest(svc, make_paper(tmp_path / "v.pdf", "Grounded Answers for Paper Reading", ["Maria Garcia"]))
    rec = svc.evaluation.create({"question": "Who is the author?", "expected_page": 1, "document_id": doc["id"]})
    run = svc.evaluation.run(rec["id"])
    assert run["retrieved"][0]["page"] == 1 and run["retrieved"][0]["relevance_score"] is None
    assert run["page_correct"] is True
