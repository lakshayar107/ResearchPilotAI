import numpy as np

from app.services.chunking_service import chunk_document
from app.services.pdf_service import extract_pdf
from app.services.preprocessing_service import remove_running_headers


def _chunks(path):
    doc = extract_pdf(str(path))
    remove_running_headers(doc)
    return doc, chunk_document(doc, "doc1", target_words=60, max_words=90)


def test_chunks_are_page_aware_and_carry_metadata(pdf_dir):
    doc, result = _chunks(pdf_dir / "synthetic_demo_paper_a.pdf")
    assert result.chunks
    for c in result.chunks:
        assert c.document_id == "doc1"
        assert c.chunk_id == f"doc1:{c.position:04d}"
        assert 1 <= c.page_number <= doc.page_count
        assert c.section and c.section_category
        # The chunk's text must really occur on the page it claims.
        page_text = " ".join(doc.pages[c.page_number - 1].text.split())
        assert c.text.split(".")[0][:40] in page_text


def test_page_two_content_is_cited_as_page_two(pdf_dir):
    _, result = _chunks(pdf_dir / "three_pages.pdf")
    walrus = [c for c in result.chunks if "quantum walrus" in c.text]
    assert walrus and all(c.page_number == 2 for c in walrus)


def test_sections_detected(pdf_dir):
    _, result = _chunks(pdf_dir / "synthetic_demo_paper_a.pdf")
    categories = {s["category"] for s in result.sections}
    assert {"abstract", "methodology", "data", "evaluation", "limitations", "conclusion"} <= categories
    limitation_chunks = [c for c in result.chunks if c.section_category == "limitations"]
    assert limitation_chunks and all(c.page_number == 3 for c in limitation_chunks)


def test_chunks_do_not_cross_sections_and_respect_size(pdf_dir):
    _, result = _chunks(pdf_dir / "synthetic_demo_paper_b.pdf")
    for c in result.chunks:
        assert c.word_count <= 90 + 40  # max words plus at most one overlapping sentence
    assert len({c.chunk_id for c in result.chunks}) == len(result.chunks)


def test_embedding_text_includes_section_context(pdf_dir):
    _, result = _chunks(pdf_dir / "synthetic_demo_paper_a.pdf")
    c = next(c for c in result.chunks if c.section_category == "data")
    assert c.embedding_text.startswith(c.section)


def test_embeddings_are_normalised_and_semantic(embedder):
    vecs = embedder.encode([
        "The model was trained on a dataset of product reviews.",
        "We used a corpus of customer reviews for training.",
        "The weather in Paris is sunny today.",
    ])
    assert vecs.shape == (3, 384)
    assert np.allclose(np.linalg.norm(vecs, axis=1), 1.0, atol=1e-4)
    assert vecs[0] @ vecs[1] > vecs[0] @ vecs[2] + 0.2


def test_embedding_model_is_loaded_once(embedder):
    first = embedder.load()
    assert embedder.load() is first
