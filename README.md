# ResearchPilot AI

**An NLP-based, evidence-first research paper assistant.** Upload research papers (PDF), ask questions in plain English, and get answers that are tied to the exact passages and page numbers they came from. When the papers do not contain the answer, ResearchPilot says *Insufficient Evidence* instead of guessing.

> University NLP course project. ResearchPilot is designed to *reduce* unsupported answers through evidence grounding; it does not guarantee correctness. Always check the cited source.

---

## What It Does

```
Research paper (PDF)
  → NLP processing (text extraction, cleaning, sections, sentences)
  → semantic retrieval (embeddings + vector search)
  → evidence selection (strong / possible / insufficient)
  → RAG (an LLM answers only from the selected passages)
  → grounded answer + page reference
```

Features: research library, paper overview (problem, method, dataset, evaluation, findings, limitations), Ask Papers with evidence cards, source viewer with the passage highlighted on the real PDF page, paper comparison, research notebook, evaluation page, and a built-in synthetic demo dataset.

## Main NLP Concepts

- **Text preprocessing** — Unicode normalisation, de-hyphenation, header/footer removal
- **Text segmentation** — section detection, sentence splitting, page-aware passages (chunks)
- **Text embeddings** — `sentence-transformers/all-MiniLM-L6-v2` (384-dimensional)
- **Semantic similarity** — cosine similarity between question and passages
- **Research-question / facet understanding** — detects questions about method, dataset, limitations, …, and scores sentences by rhetorical role
- **Retrieval** — vector search (FAISS, NumPy fallback) + MMR diversification
- **Retrieval-Augmented Generation (RAG)** — an OpenAI-compatible LLM answers only from retrieved passages
- **Evidence grounding** — evidence thresholds, a lexical check for terms missing from the paper, and page-level citations

## System Requirements

| Requirement | Version / notes |
|---|---|
| Windows | 10 or 11 |
| Python | **3.11 or newer, 64-bit** (3.12+ recommended; tested on **3.14.7**). With 3.11, `setup.bat` installs compatible versions instead of the exact tested ones. |
| Node.js + npm | **20.19+ or 22.12+** (required by Vite 8). Install the current LTS from https://nodejs.org (npm is included). |
| Git | any recent version |
| Internet | needed during setup (Python packages ≈ 1 GB incl. PyTorch CPU, embedding model ≈ 90 MB). After setup the app runs offline, except for the LLM. |
| LLM API key | **optional**. Any OpenAI-compatible API (OpenAI, OpenRouter, Groq, local Ollama). Without a key the app still works in retrieval-only mode (answers are quoted sentences). |
| Disk space | ≈ 2–3 GB |

No GPU is needed.

## Installation

```bat
git clone https://github.com/<owner>/ResearchPilotAI.git
cd ResearchPilotAI
setup.bat
```

> **PowerShell users** (the default terminal in VS Code): prefix scripts with `.\`, e.g. `.\setup.bat`, `.\start-backend.bat`, `.\start-frontend.bat`. In Command Prompt (cmd) or by double-clicking, the plain names work.

`setup.bat` (safe to run again) will:

1. find Python 3.11+ (64-bit) and check the Node.js version,
2. create `backend\.venv` and install the exact tested Python packages (`backend\requirements-lock.txt`, CPU-only PyTorch); if that is impossible on your Python version it falls back to `backend\requirements.txt`,
3. download the embedding model into `data\models` (so later runs work offline),
4. install the frontend packages (`npm ci`),
5. create `.env` from `.env.example` if it does not exist.

Then configure your LLM (optional):

```bat
copy .env.example .env     (only if setup.bat did not already create it)
notepad .env
```

Set **your own** key, for example for OpenRouter:

```ini
LLM_API_KEY=<your-own-key>
LLM_BASE_URL=https://openrouter.ai/api/v1
LLM_MODEL=openai/gpt-4o-mini
```

## Running the Application

Open two terminals in the project folder:

```bat
REM Terminal 1 — backend API
start-backend.bat

REM Terminal 2 — web app
start-frontend.bat
```

Then open **http://localhost:5173**.

- Backend API: http://127.0.0.1:8000 (interactive API docs: http://127.0.0.1:8000/docs)
- Wait until the **System status** panel (bottom-left) shows **NLP model ● Loaded** (≈ 10–20 s after starting the backend).
- Keep both windows open; stop with `Ctrl+C`.

## Running Tests

```bat
cd backend
.venv\Scripts\python -m pytest -q
```

Expected result on the reference machine: `56 passed, 1 warning` (the warning is a third-party deprecation notice). The tests use a mocked LLM and never call a real API, so they do not need a key.

Frontend type-check + production build:

```bat
cd frontend
npm run build
```

## Project Structure

```
ResearchPilotAI/
├── backend/
│   ├── app/                  FastAPI app
│   │   ├── api/              REST routes
│   │   ├── services/         NLP + RAG pipeline (pdf, preprocessing, chunking, embedding, retrieval, evidence, rag, …)
│   │   ├── providers/        LLM provider (OpenAI-compatible) + fallback
│   │   ├── models/           SQLite storage
│   │   ├── schemas/          request validation
│   │   └── config.py         settings read from .env
│   ├── tests/                pytest suite (56 tests)
│   ├── scripts/              download_model.py
│   ├── requirements.txt      dependency ranges
│   └── requirements-lock.txt exact tested versions
├── frontend/                 React + Vite + TypeScript + Tailwind app
│   └── src/                  pages/, components/, hooks/, services/, types/, utils/
├── data/                     created/filled at runtime (git-ignored, see below)
├── docs/                     architecture.md, api.md, evaluation.md
├── setup.bat
├── start-backend.bat
├── start-frontend.bat
├── .env.example
├── .gitignore
├── CONTRIBUTING.md
└── README.md
```

### Where data is stored

Everything the app generates lives in `data\` and is **not committed**:

| Folder / file | Content |
|---|---|
| `data\uploads\` | PDFs you upload through the web app |
| `data\indexes\` | embedding vectors per paper (`.npz`) |
| `data\models\` | downloaded embedding model |
| `data\demo\` | synthetic demo PDFs, regenerated when you click **Load synthetic demo dataset** |
| `data\researchpilot.db` | SQLite database: library, passages, notebook, evaluation records |

Add your own papers through the web app (**Library → Upload Research Paper**); do not copy files into `data\uploads` by hand. Each teammate has their own local library.

## How ResearchPilot Works

```
Research Paper
↓  PyMuPDF text extraction (page numbers + layout kept)
Preprocessing
↓  cleaning, header/footer removal, section detection
Segmentation
↓  sentences → passages of ~120 words that never cross a page
Embeddings
↓  all-MiniLM-L6-v2, cached per paper
Semantic Retrieval
↓  cosine similarity + facet/rhetorical-role scoring + MMR
Evidence Selection
↓  strong ≥ 0.60 · possible ≥ 0.42 · otherwise insufficient (heuristic thresholds)
RAG
↓  LLM answers only from numbered passages (or extractive quotes without an LLM)
Grounded Answer + Page
```

Details: [docs/architecture.md](docs/architecture.md), API: [docs/api.md](docs/api.md), evaluation method: [docs/evaluation.md](docs/evaluation.md).

## Demo Workflow

1. Start the backend (`start-backend.bat`) and the frontend (`start-frontend.bat`), open http://localhost:5173.
2. Check the System status panel: Backend ● Connected, NLP model ● Loaded, LLM ● Connected/Configured (or Fallback without a key).
3. **Library → Upload Research Paper** and choose a PDF (or click **Load synthetic demo dataset**; those two papers are labelled *DEMO DATASET — SYNTHETIC* and are not real research).
4. Wait for indexing — the card shows the real processing stages.
5. **Open** the paper to see the structured overview.
6. **Ask this paper**, e.g. *What methodology did the authors use?* — inspect the evidence status, evidence cards and page numbers.
7. Click **View Source** to see the highlighted passage on the PDF page.
8. Ask something not in the paper, e.g. *Did the authors evaluate the system on Tamil-language data?* → *Insufficient Evidence*.
9. Upload a second paper and use **Compare**; save evidence with **Save Evidence** and view it in **Research Notebook**; try the **Evaluation** page.

## Environment Variables

- `.env.example` — template with placeholders. **Committed.**
- `.env` — your personal copy with your key. **Never committed** (git-ignored).

| Variable | Default | Meaning |
|---|---|---|
| `LLM_API_KEY` | *(empty)* | Your LLM API key. Empty = retrieval-only fallback mode |
| `LLM_BASE_URL` | `https://api.openai.com/v1` | OpenAI-compatible endpoint (e.g. `https://openrouter.ai/api/v1`) |
| `LLM_MODEL` | `gpt-4o-mini` | Model name at that provider |
| `LLM_TIMEOUT_SECONDS` | `45` | Timeout per LLM request |
| `LLM_TEMPERATURE` | `0.1` | Sampling temperature |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Embedding model (changing it requires re-uploading papers) |
| `TOP_K` | `5` | Passages retrieved per question |
| `STRONG_THRESHOLD` / `POSSIBLE_THRESHOLD` | `0.60` / `0.42` | Heuristic evidence thresholds |
| `MAX_UPLOAD_MB` | `40` | Upload size limit |
| `CORS_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | Allowed browser origins |
| `DATA_DIR` | project `data\` | Optional, absolute path to store data elsewhere |

Restart the backend after editing `.env`.

## Troubleshooting

| Problem | Solution |
|---|---|
| `Python 3.11 or newer, 64-bit, was not found` | Install Python from python.org, tick **Add python.exe to PATH**, open a new terminal and run `setup.bat` again. Typing `python` opening the Microsoft Store means Python is not installed. |
| `Node.js was not found` / `version is too old` | Install the Node.js LTS from nodejs.org, open a **new** terminal, run `setup.bat` again. |
| `backend\.venv not found` / `node_modules not found` | Run `setup.bat` first. |
| `'setup.bat' is not recognized` in PowerShell | PowerShell does not run scripts from the current folder by name — type `.\setup.bat` (same for the start scripts). |
| Dependency installation fails | Check your internet connection and free disk space, then run `setup.bat` again (it reuses what is already installed). To start completely fresh, delete `backend\.venv` and `frontend\node_modules` first. |
| Model download fails | The model comes from huggingface.co. Check internet/firewall and re-run `setup.bat`. A warning about symlinks on Windows is harmless. |
| Port 8000 already in use | Another backend is running. Close its window, or find it with `netstat -ano \| findstr :8000` and stop it with `taskkill /PID <pid> /F`. |
| Port 5173 already in use | Vite automatically uses the next free port (e.g. 5174) — open the URL printed in the terminal. Or stop the other process as above with `:5173`. |
| Red banner **Backend unavailable** in the web app | The backend window is closed or still starting. Run `start-backend.bat` and wait a few seconds. |
| LLM shows **Fallback** | No `LLM_API_KEY` in `.env`. The app still works with extractive answers. Add your key and restart the backend. |
| LLM shows **Error** / *LLM request failed* notice | Wrong key, base URL or model name, no credit at the provider, or no internet. Hover the LLM status to see the error. Answers fall back to extracted quotes. |
| NLP model stays **Loading…** | First start can take ~20 s. If it shows **Error**, re-run `setup.bat` to re-download the model. |
| Upload says *little or no machine-readable text* | The PDF is a scanned image. Only text-based PDFs are supported (no OCR). |
| Vector index shows `numpy exact inner product` instead of FAISS | Windows (Smart App Control) may block FAISS's native library. The app automatically uses an exact NumPy search instead — results are the same. |

## Known Limitations

- Text-based PDFs only (no OCR for scanned papers); tables and equations are read as plain text.
- `all-MiniLM-L6-v2` is a small general-domain model; facts phrased very differently from the question can be missed.
- Evidence thresholds are heuristics chosen on a few papers — retrieval scores are not measures of truth.
- Without an LLM key, answers are extracted quotes rather than written explanations.
- Single-user local prototype (no login).

## Security

- **Never commit `.env`** — it is in `.gitignore`. Check `git status` before every commit.
- **Never commit API keys** anywhere (code, docs, screenshots, issues).
- **Each teammate uses their own API key** in their own `.env`.
- The key is only read by the backend; it is never sent to the browser.
- Keep the GitHub repository **private** unless the team intentionally decides to make it public.
- If a key is ever committed by mistake, revoke it at the provider immediately — deleting the file afterwards is not enough.

## Team Development

```bat
git pull
git checkout -b feature-name
REM ... make changes, run the tests ...
git add .
git commit -m "Short description of the change"
git push -u origin feature-name
```

Then open a pull request on GitHub. See [CONTRIBUTING.md](CONTRIBUTING.md).
