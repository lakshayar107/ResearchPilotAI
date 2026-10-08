"""End-to-end tests through the HTTP API:
upload PDF -> extract -> index -> query -> retrieve -> evidence -> response,
plus comparison, notebook, evaluation and error states."""

import time

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from tests.conftest import make_services


@pytest.fixture(scope="module")
def client(tmp_path_factory, embedder):
    services = make_services(tmp_path_factory.mktemp("api"), embedder)
    with TestClient(create_app(services)) as c:
        yield c


def upload_and_wait(client, path):
    r = client.post("/api/documents/upload", files={"file": (path.name, path.read_bytes(), "application/pdf")})
    assert r.status_code == 202, r.text
    doc = r.json()
    deadline = time.time() + 120
    while doc["status"] == "processing" and time.time() < deadline:
        time.sleep(0.2)
        doc = client.get(f"/api/documents/{doc['id']}").json()
    return doc


@pytest.fixture(scope="module")
def docs(client, pdf_dir):
    a = upload_and_wait(client, pdf_dir / "synthetic_demo_paper_a.pdf")
    b = upload_and_wait(client, pdf_dir / "synthetic_demo_paper_b.pdf")
    assert a["status"] == "ready" and b["status"] == "ready"
    return a, b


def test_health(client):
    r = client.get("/api/health").json()
    assert r["backend"] == "ok"
    assert r["llm"]["state"] == "fallback"
    assert "api_key" not in str(r).lower()


def test_end_to_end_upload_query_evidence(client, docs):
    a, _ = docs
    assert a["page_count"] == 3 and a["chunk_count"] > 0
    assert a["metadata"]["sections"]
    r = client.post("/api/chat/query", json={"question": "What limitations did the authors mention?", "document_ids": [a["id"]]})
    assert r.status_code == 200
    body = r.json()
    assert body["evidence_status"] in ("strong", "possible")
    top = body["sources"][0]
    assert top["page"] == 3 and top["document_id"] == a["id"]
    assert set(("document", "page", "quote", "relevance_score")) <= set(top)
    assert body["answer_mode"] == "extractive"


def test_missing_evidence_via_api(client, docs):
    a, _ = docs
    body = client.post("/api/chat/query", json={"question": "Did the authors evaluate the system on Tamil-language data?", "document_ids": [a["id"]]}).json()
    assert body["evidence_status"] == "insufficient"


def test_query_validation(client):
    r = client.post("/api/chat/query", json={"question": "  "})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_invalid_and_duplicate_uploads(client, docs, pdf_dir):
    r = client.post("/api/documents/upload", files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_type"
    r = client.post("/api/documents/upload", files={"file": ("fake.pdf", b"not a pdf", "application/pdf")})
    assert r.status_code == 422 and r.json()["error"]["code"] == "invalid_pdf"
    path = pdf_dir / "synthetic_demo_paper_a.pdf"
    r = client.post("/api/documents/upload", files={"file": (path.name, path.read_bytes(), "application/pdf")})
    assert r.status_code == 409 and r.json()["error"]["details"]["document_id"] == docs[0]["id"]


def test_scanned_pdf_marked_as_error(client, pdf_dir):
    doc = upload_and_wait(client, pdf_dir / "scanned.pdf")
    assert doc["status"] == "error"
    assert "OCR" in doc["error"]
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200


def test_overview_has_all_facets(client, docs):
    a, _ = docs
    ov = client.get(f"/api/documents/{a['id']}/overview").json()
    keys = [f["key"] for f in ov["facets"]]
    assert keys == ["problem", "methodology", "dataset", "evaluation", "findings", "limitations"]
    dataset = next(f for f in ov["facets"] if f["key"] == "dataset")
    assert dataset["found"] and dataset["sources"][0]["page_number"] == 2
    for f in ov["facets"]:
        if not f["found"]:
            assert f["summary"] == "Not identified from the uploaded paper."


def test_source_viewer_endpoints(client, docs):
    a, _ = docs
    body = client.post("/api/chat/query", json={"question": "What dataset was used?", "document_ids": [a["id"]]}).json()
    src = body["sources"][0]
    passage = client.get(f"/api/passages/{src['chunk_id']}").json()
    assert passage["page_number"] == src["page"] and passage["text"] == src["quote"]
    img = client.get(f"/api/documents/{a['id']}/pages/{src['page']}/image", params={"chunk_id": src["chunk_id"]})
    assert img.status_code == 200 and img.content[:8] == b"\x89PNG\r\n\x1a\n"
    assert client.get(f"/api/documents/{a['id']}/pages/99/image").status_code == 404
    assert client.get(f"/api/documents/{a['id']}/file").headers["content-type"] == "application/pdf"


def test_comparison(client, docs):
    a, b = docs
    r = client.post("/api/compare", json={"document_ids": [a["id"], b["id"]], "question": "Compare the methodologies used in these two papers."})
    assert r.status_code == 200
    body = r.json()
    assert [row["label"] for row in body["rows"]] == ["Research Problem", "Methodology", "Dataset", "Evaluation Metrics", "Key Findings", "Limitations"]
    assert body["focus"] == ["methodology"]
    assert "Direct numerical comparison may not be valid because the evaluation settings differ." in body["caveats"]
    assert all(len(row["cells"]) == 2 for row in body["rows"])
    assert client.post("/api/compare", json={"document_ids": [a["id"]]}).status_code == 422


def test_notebook_crud(client, docs):
    a, _ = docs
    note = {"question": "What dataset was used?", "answer": "ShopReviews-50K", "evidence_status": "strong",
            "sources": [{"document": a["title"], "document_id": a["id"], "page": 2, "quote": "We use the fictional ShopReviews-50K dataset"}]}
    created = client.post("/api/notebook", json=note)
    assert created.status_code == 201
    nid = created.json()["id"]
    notes = client.get("/api/notebook").json()["notes"]
    assert any(n["id"] == nid and n["sources"][0]["page"] == 2 for n in notes)
    assert client.delete(f"/api/notebook/{nid}").status_code == 200
    assert client.delete(f"/api/notebook/{nid}").status_code == 404
    assert client.post("/api/notebook", json={"sources": [{"document": "x", "page": 0, "quote": "q"}]}).status_code == 422


def test_evaluation_metrics_only_from_real_judgements(client, docs):
    a, _ = docs
    empty = client.get("/api/evaluation").json()["metrics"]
    assert empty["answer_correctness"]["value"] is None
    r1 = client.post("/api/evaluation", json={"question": "What dataset was used?", "expected_page": 2, "document_id": a["id"]}).json()
    r2 = client.post("/api/evaluation", json={"question": "Did the authors evaluate on Tamil-language data?", "document_id": a["id"], "expects_answer": False}).json()
    run1 = client.post(f"/api/evaluation/{r1['id']}/run").json()
    run2 = client.post(f"/api/evaluation/{r2['id']}/run").json()
    assert run1["page_correct"] is True
    assert run2["missing_handled"] is True
    client.patch(f"/api/evaluation/{r1['id']}", json={"answer_correct": True, "evidence_correct": False})
    m = client.get("/api/evaluation").json()["metrics"]
    assert m["answer_correctness"] == {"correct": 1, "total": 1, "value": 1.0}
    assert m["evidence_correctness"] == {"correct": 0, "total": 1, "value": 0.0}
    assert m["page_accuracy_top1"]["value"] == 1.0
    assert m["missing_evidence_handling"]["value"] == 1.0


def test_delete_document_removes_index(client, pdf_dir):
    doc = upload_and_wait(client, pdf_dir / "three_pages.pdf")
    assert doc["status"] == "ready"
    assert client.delete(f"/api/documents/{doc['id']}").status_code == 200
    assert client.get(f"/api/documents/{doc['id']}").status_code == 404
    r = client.post("/api/chat/query", json={"question": "quantum walrus estimator", "document_ids": [doc["id"]]})
    assert r.status_code == 400 and r.json()["error"]["code"] == "no_documents"
