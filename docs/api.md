# ResearchPilot AI — REST API

Base URL: `http://127.0.0.1:8000`. Interactive docs (OpenAPI/Swagger): `http://127.0.0.1:8000/docs`.

All errors use one shape:

```json
{ "error": { "code": "duplicate", "message": "This paper is already in your library as “…”.", "details": { "document_id": "…" } } }
```

Common codes: `invalid_type`, `invalid_pdf`, `empty_file`, `file_too_large`, `encrypted_pdf`, `no_text` (scanned PDF), `duplicate` (409), `not_found` (404), `not_ready`, `no_documents`, `need_two_papers`, `validation_error` (422), `embedding_error` (503), `internal_error` (500).

## System

| Method | Path | Description |
|---|---|---|
| GET | `/api/health` | Backend, embedding model status, vector index backend/size, document counts, LLM state (`fallback`/`configured`/`connected`/`error`), thresholds |
| POST | `/api/demo/load` | Generates and ingests the two **synthetic** demo papers |

## Documents

| Method | Path | Description |
|---|---|---|
| POST | `/api/documents/upload` | `multipart/form-data` field `file` (PDF). Returns `202` with the document (`status: "processing"`); processing continues in the background |
| GET | `/api/documents` | `{ "documents": [ … ] }`, newest first |
| GET | `/api/documents/{id}` | Document with `status`, `stage` (`uploaded`, `extracting`, `preprocessing`, `chunking`, `embedding`, `analyzing`, `indexing`, `ready`, `error`), `progress`, `error`, counts and `metadata` (sections, keyphrases, metrics, datasets, timings) |
| DELETE | `/api/documents/{id}` | Removes the paper, its passages, vectors and file |
| GET | `/api/documents/{id}/overview?refresh=false` | Six facets: `key`, `label`, `status`, `found`, `mode` (`llm`/`extractive`/`not_found`), `summary`, `sentences[]` (sentence, page_number, chunk_id), `sources[]` |
| GET | `/api/documents/{id}/directions` | Stated limitations and (with an LLM) labelled research directions |
| GET | `/api/documents/{id}/file` | The original PDF (append `#page=N` in a browser to jump to a page) |
| GET | `/api/documents/{id}/pages/{n}` | Extracted text of page *n* |
| GET | `/api/documents/{id}/pages/{n}/image?chunk_id=…` | PNG of page *n*; with `chunk_id`, the passage's source paragraphs are highlighted |

## Question answering

### `POST /api/chat/query`

```json
{ "question": "What methodology did the authors use?", "document_ids": ["a1b2c3d4e5f6"], "top_k": 5 }
```

`document_ids` defaults to all indexed papers; `top_k` defaults to the `TOP_K` setting (5).

Response (abridged):

```json
{
  "question": "What methodology did the authors use?",
  "answer": "…",
  "answer_mode": "llm | extractive | insufficient",
  "notice": "LLM generation is unavailable. Showing retrieved evidence.",
  "evidence_status": "strong | possible | insufficient",
  "evidence": {
    "status": "strong", "label": "Strong Evidence",
    "explanation": "Retrieved 5 relevant passages; top retrieval relevance 0.75 ≥ 0.60.",
    "top_relevance": 0.751, "supporting_count": 5, "missing_terms": [],
    "thresholds": { "strong": 0.6, "possible": 0.42 }
  },
  "sources": [
    {
      "index": 1, "document": "Attention Is All You Need", "page": 2, "quote": "…",
      "relevance_score": 0.751, "semantic_score": 0.323, "role_score": 0.751, "structure_adjustment": 0.0,
      "section": "1 Introduction", "section_category": "introduction",
      "chunk_id": "…:0004", "document_id": "…", "cited": true, "supporting": true
    }
  ],
  "extractive_sentences": [ { "sentence": "…", "passage_index": 1, "score": 0.71 } ],
  "pipeline": { "facets": ["Methodology"], "passages_searched": 65, "documents_searched": 1, "top_k": 5,
                "timings_ms": { "embed_query": 12.1, "vector_search": 3.0, "rank": 4.2, "extract": 40.3, "total": 70.5 },
                "llm": { "state": "fallback", "provider": "none", "model": null, "last_error": null } }
}
```

`relevance_score` is a heuristic **retrieval** score, not a probability of correctness. `page` always comes from the indexed passage metadata.

### `GET /api/passages/{chunk_id}`

Passage text, page, section, page count, and the preceding/following passages (surrounding context) for the source viewer.

## Comparison

### `POST /api/compare`

```json
{ "document_ids": ["paperA", "paperB"], "question": "Compare the methodologies used in these two papers." }
```

Returns `papers[]`, `rows[]` (Research Problem, Methodology, Dataset, Evaluation Metrics, Key Findings, Limitations; each with `focus` and per-paper `cells` containing `status`, `summary`, `sentences`, `sources` with pages), `caveats[]`, and `synthesis` (LLM only).

## Notebook

| Method | Path | Body / result |
|---|---|---|
| GET | `/api/notebook` | `{ "notes": [ … ] }` |
| POST | `/api/notebook` | `{ "question", "answer", "evidence_status", "sources": [{ "document", "document_id", "page", "section", "quote", "relevance_score", "chunk_id" }], "note" }` → 201 |
| DELETE | `/api/notebook/{id}` | `{ "deleted": id }` |

## Evaluation

| Method | Path | Description |
|---|---|---|
| GET | `/api/evaluation` | `{ "records": [ … ], "metrics": { answer_correctness, evidence_correctness, page_accuracy_top1, page_hit_top_k, missing_evidence_handling } }` — each metric is `{ correct, total, value }`, `value: null` when nothing is judged |
| POST | `/api/evaluation` | `{ "question", "expected_answer", "expected_page", "document_id", "expects_answer" }` |
| POST | `/api/evaluation/{id}/run` | Runs the question through the live RAG pipeline and stores the result |
| PATCH | `/api/evaluation/{id}` | Manual judgements: `{ "answer_correct": true, "evidence_correct": false }` (`null` clears) |
| DELETE | `/api/evaluation/{id}` | Removes a record |
