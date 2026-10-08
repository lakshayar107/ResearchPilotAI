import json

import pytest

from app.services.query_analysis import build_vocabulary, detect_facets, missing_terms, salient_terms
from app.services.rag_service import FALLBACK_NOTICE, INSUFFICIENT_ANSWER, SYSTEM_PROMPT, build_user_prompt, parse_llm_json
from tests.conftest import FakeLLM, ingest, make_services


@pytest.fixture
def paper_a(services, pdf_dir):
    return ingest(services, pdf_dir / "synthetic_demo_paper_a.pdf")


# ---------------------------------------------------------------- query analysis

def test_facet_detection():
    assert [f.key for f in detect_facets("What limitations did the authors mention?")] == ["limitations"]
    assert "methodology" in [f.key for f in detect_facets("What methodology did the authors use?")]
    assert detect_facets("How many attention heads are used?") == []


def test_salient_terms_and_missing_terms():
    terms = salient_terms("Did the authors evaluate the system on Tamil-language data?")
    assert [t.term for t in terms] == ["tamil", "language"]
    assert terms[0].proper
    vocab = build_vocabulary(["We evaluate on English language reviews."])
    assert [t.term for t in missing_terms(terms, vocab)] == ["tamil"]


# ---------------------------------------------------------------- retrieval

def test_ingestion_creates_indexed_passages(services, paper_a):
    assert paper_a["status"] == "ready", paper_a["error"]
    assert paper_a["chunk_count"] > 0
    assert services.store.has(paper_a["id"])
    chunks = services.db.get_chunks(paper_a["id"])
    assert all(set(c["roles"]) == {"problem", "methodology", "dataset", "evaluation", "findings", "limitations"} for c in chunks)


def test_semantic_retrieval_returns_page_and_section(services, paper_a):
    result = services.retrieval.retrieve("What dataset was used?", [paper_a["id"]], top_k=3)
    top = result.passages[0]
    assert top.chunk["page_number"] == 2
    assert "ShopReviews-50K" in " ".join(p.chunk["text"] for p in result.passages)
    d = top.to_dict()
    for key in ("document_id", "document_name", "page_number", "section", "chunk_id", "text", "relevance_score"):
        assert d[key] not in (None, "")


def test_specific_question_without_facet(services, paper_a):
    result = services.retrieval.retrieve("Which optimizer and learning rate were used to train the network?", [paper_a["id"]], top_k=3)
    assert any("Adam optimizer" in p.chunk["text"] for p in result.passages)


def test_limitations_retrieved_from_limitations_section(services, paper_a):
    result = services.retrieval.retrieve("What limitations did the authors mention?", [paper_a["id"]], top_k=3)
    assert result.passages[0].chunk["section_category"] == "limitations"
    assert result.passages[0].chunk["page_number"] == 3


def test_mmr_returns_distinct_passages(services, paper_a):
    result = services.retrieval.retrieve("sentiment classification", [paper_a["id"]], top_k=4)
    ids = [p.chunk["chunk_id"] for p in result.passages]
    assert len(ids) == len(set(ids))
    scores = [p.relevance for p in result.passages]
    assert scores == sorted(scores, reverse=True)


# ---------------------------------------------------------------- evidence thresholds

def test_threshold_classification(services):
    ev = services.evidence
    assert ev.classify_score(ev.strong + 0.01) == "strong"
    assert ev.classify_score((ev.strong + ev.possible) / 2) == "possible"
    assert ev.classify_score(ev.possible - 0.01) == "insufficient"


def test_missing_evidence_tamil(services, paper_a):
    response = services.rag.answer("Did the authors evaluate the system on Tamil-language data?", [paper_a["id"]])
    assert response["evidence_status"] == "insufficient"
    assert response["answer"] == INSUFFICIENT_ANSWER
    assert "tamil" in response["evidence"]["missing_terms"]


def test_unrelated_question_is_insufficient(services, paper_a):
    response = services.rag.answer("What is the recipe for chocolate cake?", [paper_a["id"]])
    assert response["evidence_status"] == "insufficient"
    assert not any(s["supporting"] for s in response["sources"])


# ---------------------------------------------------------------- RAG

def test_no_llm_fallback_returns_extractive_answer(services, paper_a):
    response = services.rag.answer("What dataset was used?", [paper_a["id"]])
    assert response["answer_mode"] == "extractive"
    assert response["notice"] == FALLBACK_NOTICE
    assert response["evidence_status"] == "strong"
    # Every quoted sentence really occurs in the passage it cites.
    for s in response["extractive_sentences"]:
        assert s["sentence"] in response["sources"][s["passage_index"] - 1]["quote"]


def test_prompt_construction(services, paper_a):
    result = services.retrieval.retrieve("What dataset was used?", [paper_a["id"]], top_k=3)
    prompt = build_user_prompt("What dataset was used?", result.passages)
    assert "Research question: What dataset was used?" in prompt
    assert "[1]" in prompt and "[3]" in prompt
    assert result.passages[0].chunk["text"] in prompt
    assert "ONLY using the supplied research-paper context" in SYSTEM_PROMPT
    assert "Do not invent citations or page numbers" in SYSTEM_PROMPT


def test_parse_llm_json_drops_invented_citations():
    raw = json.dumps({"answer": "Claim [1]. Fake claim [9].", "evidence_sufficient": True, "cited_passages": [1, 9]})
    parsed = parse_llm_json(raw, n_passages=3)
    assert parsed["cited_passages"] == [1]
    assert "[9]" not in parsed["answer"]
    assert parse_llm_json("not json at all", 2)["answer"] == "not json at all"


def test_rag_with_mocked_llm_maps_citations_to_real_pages(tmp_path, embedder, pdf_dir):
    llm = FakeLLM(json.dumps({"answer": "The authors use the ShopReviews-50K dataset [1].", "evidence_sufficient": True, "cited_passages": [1]}))
    svc = make_services(tmp_path, embedder, llm=llm)
    doc = ingest(svc, pdf_dir / "synthetic_demo_paper_a.pdf")
    response = svc.rag.answer("What dataset was used?", [doc["id"]])
    assert response["answer_mode"] == "llm"
    cited = [s for s in response["sources"] if s["cited"]]
    assert len(cited) == 1 and cited[0]["page"] == 2
    system, user = llm.calls[0]
    assert system == SYSTEM_PROMPT and "ShopReviews-50K" in user


def test_llm_not_called_when_evidence_insufficient(tmp_path, embedder, pdf_dir):
    llm = FakeLLM()
    svc = make_services(tmp_path, embedder, llm=llm)
    doc = ingest(svc, pdf_dir / "synthetic_demo_paper_a.pdf")
    response = svc.rag.answer("Did the authors evaluate the system on Tamil-language data?", [doc["id"]])
    assert response["evidence_status"] == "insufficient"
    assert llm.calls == []


def test_llm_judging_context_insufficient(tmp_path, embedder, pdf_dir):
    llm = FakeLLM(json.dumps({"answer": "Sufficient evidence was not found.", "evidence_sufficient": False, "cited_passages": []}))
    svc = make_services(tmp_path, embedder, llm=llm)
    doc = ingest(svc, pdf_dir / "synthetic_demo_paper_a.pdf")
    response = svc.rag.answer("What dataset was used?", [doc["id"]])
    assert response["evidence_status"] == "insufficient"
    assert response["answer_mode"] == "insufficient"


def test_llm_failure_falls_back_to_extractive(tmp_path, embedder, pdf_dir):
    svc = make_services(tmp_path, embedder, llm=FakeLLM(fail=True))
    doc = ingest(svc, pdf_dir / "synthetic_demo_paper_a.pdf")
    response = svc.rag.answer("What dataset was used?", [doc["id"]])
    assert response["answer_mode"] == "extractive"
    assert "LLM request failed" in response["notice"]
    assert response["pipeline"]["llm"]["state"] == "error"
