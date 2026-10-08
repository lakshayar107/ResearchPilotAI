import pytest

from app.services.pdf_service import extract_pdf, validate_pdf_bytes
from app.services.preprocessing_service import (
    canonical_category,
    normalize_text,
    remove_running_headers,
    split_sentences,
)
from app.utils.errors import InvalidDocumentError


def test_extraction_preserves_page_numbers(pdf_dir):
    doc = extract_pdf(str(pdf_dir / "three_pages.pdf"))
    assert doc.page_count == 3
    assert [p.page_number for p in doc.pages] == [1, 2, 3]
    assert "quantum walrus" in doc.pages[1].text
    assert "quantum walrus" not in doc.pages[0].text + doc.pages[2].text


def test_extraction_records_layout(pdf_dir):
    doc = extract_pdf(str(pdf_dir / "synthetic_demo_paper_a.pdf"))
    assert doc.title and "Lexicon-Augmented" in doc.title
    block = doc.pages[0].blocks[0]
    assert len(block.bbox) == 4 and block.font_size > 0


def test_invalid_pdf_rejected():
    with pytest.raises(InvalidDocumentError) as exc:
        validate_pdf_bytes(b"hello, I am not a PDF", 10_000)
    assert exc.value.code == "invalid_pdf"


def test_empty_and_oversized_files_rejected():
    with pytest.raises(InvalidDocumentError):
        validate_pdf_bytes(b"", 10_000)
    with pytest.raises(InvalidDocumentError) as exc:
        validate_pdf_bytes(b"%PDF-" + b"x" * 200, 100)
    assert exc.value.code == "file_too_large"


def test_scanned_pdf_reports_no_text(pdf_dir):
    with pytest.raises(InvalidDocumentError) as exc:
        extract_pdf(str(pdf_dir / "scanned.pdf"))
    assert exc.value.code == "no_text"
    assert "OCR" in exc.value.message


def test_corrupt_pdf_rejected():
    with pytest.raises(InvalidDocumentError):
        extract_pdf(b"%PDF-1.7 this is not really a pdf")


def test_running_headers_removed(pdf_dir):
    doc = extract_pdf(str(pdf_dir / "synthetic_demo_paper_a.pdf"))
    assert any("DEMO DATASET" in b.text for b in doc.pages[0].blocks)
    removed = remove_running_headers(doc)
    assert removed >= doc.page_count
    assert not any("DEMO DATASET" in b.text for p in doc.pages for b in p.blocks)


def test_normalize_text_fixes_ligatures_and_hyphenation():
    assert normalize_text("ﬁne-tuning signiﬁcant") == "fine-tuning significant"
    assert normalize_text("trans-\nformer models") == "transformer models"
    assert normalize_text("multi\n  line\ttext") == "multi line text"


def test_sentence_splitter_handles_academic_abbreviations():
    text = "Vaswani et al. proposed it in 2017. See Fig. 2 for details. Accuracy rose to 89.2% on the test set. It works."
    sentences = split_sentences(text)
    assert sentences == [
        "Vaswani et al. proposed it in 2017.",
        "See Fig. 2 for details.",
        "Accuracy rose to 89.2% on the test set.",
        "It works.",
    ]


@pytest.mark.parametrize(
    "heading,expected",
    [
        ("3 Model Architecture", "methodology"),
        ("5.1 Training Data and Batching", "data"),
        ("6 Limitations", "limitations"),
        ("References", "references"),
        ("Abstract", "abstract"),
        ("7 Conclusion", "conclusion"),
    ],
)
def test_canonical_section_categories(heading, expected):
    assert canonical_category(heading) == expected
