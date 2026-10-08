# ResearchPilot AI — Architecture

ResearchPilot AI is a two-tier application: a React single-page app and a FastAPI backend that owns all NLP, retrieval, generation and storage. The browser never talks to an LLM provider and never holds an API key.

```mermaid
flowchart LR
  UI[React + Vite UI] -- "/api (proxy)" --> API[FastAPI routes]
  API --> DOC[DocumentService<br/>ingestion pipeline]
  API --> RAG[RAGService]
  API --> OV[Overview / Comparison / Directions]
  API --> NB[Notebook / Evaluation]
  DOC --> PDF[pdf_service<br/>PyMuPDF] --> PRE[preprocessing_service] --> CH[chunking_service]
  CH --> EMB[embedding_service<br/>MiniLM-L6-v2] --> VS[(vector_store<br/>FAISS / NumPy)]
  CH --> RR[rhetorical_service]
  RAG --> RET[retrieval_service] --> VS
  RAG --> EV[evidence_service]
  RAG --> LLM[LLM provider<br/>OpenAI-compatible / none]
  OV --> RET
  DOC & NB & RET --> DB[(SQLite)]
```

## 1. Backend layout

| Module | Responsibility |
|---|---|
| `app/main.py` | App factory, CORS, error handlers (stable error codes), startup: load model in background, restore indexes |
| `app/config.py` | Settings from environment / `.env` (pydantic-settings) |
| `app/container.py` | Builds and wires all services (dependency injection; tests inject a mocked LLM) |
| `app/api/routes_*.py` | REST endpoints (documents, chat, compare, notebook, evaluation, system) |
| `app/schemas/api.py` | Pydantic request validation |
| `app/models/database.py` | All SQL (SQLite). The only module to change for PostgreSQL |
| `app/providers/` | `LLMProvider` abstraction, `OpenAICompatibleProvider`, `NullLLMProvider` |
| `app/services/` | NLP and application logic (below) |

## 2. PDF extraction (`pdf_service.py`)

* Validation: `%PDF-` header, size limit (`MAX_UPLOAD_MB`), password protection, zero pages.
* Extraction uses PyMuPDF's `dict` mode, which returns blocks → lines → spans with fonts, sizes and coordinates. For each text block we keep the text, bounding box, dominant font size, bold ratio and line count.
* Rotated lines (e.g. arXiv's vertical identifier) are dropped.
* Scanned-PDF detection: fewer than 80 extracted characters per page on average → `no_text` error with the OCR message.
* Title: PDF metadata title if plausible, otherwise the largest-font text in the top half of page 1.
* Page numbers are 1-based physical page indices, i.e. the number a PDF viewer shows for that page.

## 3. Preprocessing (`preprocessing_service.py`)

* `normalize_text`: NFKC (ligatures ﬁ/ﬂ), removal of control and soft-hyphen characters, de-hyphenation of words broken across lines, whitespace collapsing.
* `remove_running_headers`: blocks whose digit-normalised text repeats on ≥ 50 % of pages (min. 3 pages) are headers/footers; bare page numbers are removed.
* `split_sentences`: regex splitter that does not split after academic abbreviations (*et al.*, *Fig.*, *Eq.*, *e.g.*, *i.e.*, initials) or inside decimals.
* `detect_heading`: a block is a heading if it is short and (a) matches a known section name, (b) matches a numbering pattern (`3`, `3.1`, `IV.`, `A`) and stands out typographically, or (c) is set in a clearly larger bold font.
* `canonical_category`: maps headings to abstract / introduction / related_work / methodology / data / experiments / evaluation / results / discussion / limitations / conclusion / references / appendix. Subsections inherit the parent's category where appropriate; a top-level section named after the paper's system (e.g. "3 BERT") is treated as the method section.

## 4. Chunking (`chunking_service.py`)

* Paragraph blocks are walked in reading order while tracking the current section.
* Passages are built from whole sentences up to ~120 words (hard max 170, below MiniLM's 256-word-piece limit), with one sentence of overlap between consecutive passages.
* **A passage never crosses a page or section boundary.** This is what makes page citations exact: each passage has one page number taken from the PDF.
* Each passage stores: `chunk_id` (`<doc>:<position>`), `document_id`, `position`, `page_number`, `section`, `section_category`, `text`, `word_count`, source block `bboxes` (for highlighting), rhetorical-role scores, and `is_reference` (bibliography passages are stored but excluded from retrieval).
* Embedded text = `"<section title>. <passage text>"` (contextual embedding); the displayed quote is the original passage text.

## 5. Embeddings (`embedding_service.py`) and vector index (`vector_store.py`)

* `sentence-transformers/all-MiniLM-L6-v2`, 384 dimensions, CPU. Loaded **once** per process (in a background thread at startup; the status panel shows "Loading…" until ready) and saved to `data/models` for offline use.
* Embeddings are L2-normalised, so inner product = cosine similarity.
* Each paper's matrix is stored as `data/indexes/<doc_id>.npz` and reloaded at startup — embeddings are never recomputed for an unchanged paper. Duplicate uploads are detected by SHA-256 and rejected.
* The combined index is rebuilt lazily from cached matrices after an add/delete: FAISS `IndexFlatIP` when the FAISS DLL loads, otherwise exact NumPy `M @ q`. Both are exact search; with a few thousand passages exact search takes milliseconds.

## 6. Rhetorical-role scoring (`rhetorical_service.py`)

Generic questions such as "What limitations did the authors mention?" carry no topic, so topical similarity alone performs poorly (measured cosine ≈ 0.25 between that question and an explicit limitations section of a test paper). Following the idea of Argumentative Zoning (Teufel & Moens, 2002):

* every sentence (5–80 words) is embedded and compared with 4–5 short **prototype sentences** per role (problem, methodology, dataset, evaluation, findings, limitations); the role score is the maximum cosine;
* **cue phrases** add a bonus: +0.05 for weak cues (e.g. "dataset", "outperform"), +0.20 for high-precision formulaic expressions ("we address the problem", "a limitation of", "our key finding is");
* at ingestion the best sentence and score per passage and role are stored;
* when quoting sentences, a sentence whose *dominant* role is another one (e.g. a future-work sentence when the question asks for the research problem) is penalised.

## 7. Retrieval (`query_analysis.py`, `retrieval_service.py`)

1. **Query analysis** — facet detection by keyword rules; salient terms = question tokens minus stop-words and generic research vocabulary; capitalised/acronym terms are flagged as named-entity-like.
2. **Query embedding** — the question plus, for facet questions, a facet pseudo-passage (HyDE-style query expansion).
3. **Candidate generation** — top-30 passages per query formulation from the vector index (restricted to the selected papers, excluding bibliography); for facet questions also the 30 passages with the highest stored role score.
4. **Scoring** — `relevance = clip(max(semantic, role) + structure_adjustment, 0, 1)`, where the structure adjustment is a small bonus when the passage's detected section matches the facet (e.g. +0.12 for a "Limitations" section) and −0.08 for front matter. All three components are returned and shown in the UI.
5. **MMR** (λ = 0.75) selects the final top-k (default 5) to avoid near-duplicate passages, which are then shown in relevance order.

## 8. Evidence assessment (`evidence_service.py`)

* `strong` if top relevance ≥ 0.60, `possible` if ≥ 0.42, otherwise `insufficient` (configurable).
* **Lexical grounding check**: the vocabulary (tokens + light stems) of the selected papers is cached. If a named-entity-like salient term of the question is absent, or all of ≥ 2 salient terms are absent, the status becomes `insufficient` with an explanation; a single absent common word lowers the status by one level.
* The explanation string returned to the UI states exactly which rule fired.

## 9. RAG (`rag_service.py`, `providers/`)

* **Context builder**: numbered passages `[n] (Document | Section)\n text` — no page numbers are given to the model.
* **System prompt**: the required ResearchPilot prompt (answer only from context, no external knowledge, no invented facts/citations/pages, state insufficient evidence, separate reported facts from interpretation, concise) plus a JSON output contract: `answer`, `evidence_sufficient`, `cited_passages`.
* **Post-processing**: robust JSON parsing; citations to passage numbers that do not exist are removed; sources are returned with the page from our metadata and a `cited` flag.
* **Gates**: insufficient evidence → the LLM is not called; LLM reports `evidence_sufficient: false` → status becomes insufficient; LLM error → extractive fallback with a notice.
* **No-LLM fallback**: "LLM generation is unavailable. Showing retrieved evidence." plus an extractive answer: sentences from the retrieved passages ranked by `0.6·max(semantic, role) + 0.4·passage relevance + 0.15·salient-term overlap − penalties`, quoted verbatim with passage number and page.
* **Provider abstraction**: `LLMProvider.complete(system, user)`; `OpenAICompatibleProvider` posts to `{LLM_BASE_URL}/chat/completions` with JSON mode (retried without JSON mode if the server rejects it). The status (`fallback` / `configured` / `connected` / `error`) feeds the status panel.

## 10. Overview, comparison and research directions

* **Overview** (`overview_service.py`): for each of the six facets, facet-aware retrieval inside one paper → evidence status → top sentences (extractive) or a grounded LLM summary of the top passages (one LLM call for all facets). Facets without sufficient evidence show "Not identified from the uploaded paper." Results are cached per paper.
* **Comparison** (`comparison_service.py`): rows = facets, columns = papers, cells = that paper's facet evidence with pages. The asked facet is highlighted. If the papers' detected datasets differ (or are unknown) the caveat "Direct numerical comparison may not be valid because the evaluation settings differ." is shown; the service never ranks papers. With an LLM, a short synthesis is generated from the table only.
* **Research directions** (`directions_service.py`): uses only the limitation passages found for the paper; with an LLM, returns suggestions labelled "AI-generated research direction — not an established finding from the paper".

## 11. Notebook and evaluation

* **Notebook**: entries store question, answer, evidence status, and sources (document, document id, page, section, quote, relevance, chunk id) with a timestamp.
* **Evaluation**: records store the question, expected answer/page, whether the question is answerable, and — after a run through the real RAG pipeline — the system answer, evidence status and retrieved passages. Page correctness (top-1 and top-k) and missing-evidence handling are computed automatically; answer and evidence correctness are human judgements. Metrics include only judged records.

## 12. Frontend ↔ backend

* The Vite dev server proxies `/api/*` to `http://127.0.0.1:8000`; no API URL or secret is compiled into the bundle.
* Uploads use `XMLHttpRequest` to report real byte progress; ingestion progress is polled from `GET /api/documents` (real backend stages and embedding counts).
* Health is polled every 2–8 s for the status panel. When the backend is unreachable a banner with the start command is shown.
* Page images for the source viewer are rendered server-side by PyMuPDF with the passage's source blocks highlighted (the stored PDF is not modified).
* Hash routing (`#/ask`, `#/overview/<id>`, …) keeps the current view on refresh.
