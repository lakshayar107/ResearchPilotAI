# ResearchPilot AI — Evaluation

This document describes (1) how the system is evaluated with the built-in Evaluation page and (2) observations made while developing and calibrating the retrieval thresholds. **No formal evaluation results are reported here**: the formal results are the ones the team produces with its own test set on the Evaluation page.

## 1. Evaluation protocol (Evaluation page)

1. Upload the papers to evaluate.
2. Write about 10 test questions. For each one, record:
   * the paper (or "all papers"),
   * a short **expected answer**,
   * the **expected page** where the answer is stated,
   * whether the question is **answerable** from the paper. Include 2–3 questions whose answer is deliberately *not* in the paper (e.g. *"Did the authors evaluate the system on Tamil-language data?"*) to test missing-evidence handling.
3. Click **Run** (or **Run all**). The question goes through the same live pipeline as Ask Papers; the system answer, evidence status and retrieved passages are stored.
4. Judge each answerable record manually:
   * **Answer correct?** — does the system answer agree with the expected answer?
   * **Evidence correct?** — does the top retrieved passage actually support the answer?
5. Read the metrics at the top of the page and export the CSV for the report.

### Metrics

| Metric | Definition | How it is obtained |
|---|---|---|
| Answer correctness | correct answers / judged answerable records | human judgement |
| Evidence correctness | records whose evidence supports the answer / judged answerable records | human judgement |
| Page accuracy (top-1) | records where the top retrieved passage's page = expected page / answerable records with an expected page that were run | automatic |
| Page hit (top-k) | expected page appears among the top-k retrieved passages | automatic |
| Missing-evidence handling | unanswerable records that received *Insufficient Evidence* / unanswerable records that were run | automatic |

A metric is displayed only when at least one record contributes to it; otherwise the page shows "—". Nothing is estimated or pre-filled.

### Suggested question template

| # | Question | Answerable | Expected page |
|---|---|---|---|
| 1 | What problem does this paper solve? | yes | |
| 2 | What methodology did the authors use? | yes | |
| 3 | What dataset was used? | yes | |
| 4 | What evaluation metrics were reported? | yes | |
| 5 | What are the key findings? | yes | |
| 6 | What limitations did the authors mention? | yes / no | |
| 7 | *(a specific factual question, e.g. a hyper-parameter)* | yes | |
| 8 | *(a specific numeric result)* | yes | |
| 9 | Did the authors evaluate the system on Tamil-language data? | **no** | — |
| 10 | *(another topic absent from the paper)* | **no** | — |

## 2. Threshold calibration (development observations)

The evidence thresholds (strong ≥ 0.60, possible ≥ 0.42) are **heuristics**, chosen by inspecting retrieval scores during development on two public arXiv papers ("Attention Is All You Need", arXiv:1706.03762; "BERT", arXiv:1810.04805) and the two synthetic demo papers. They are retrieval thresholds, not measures of scientific certainty.

### Observation 1 — plain cosine similarity is weak for generic questions

With the question embedded alone (no expansion), the best cosine similarity between "What methodology did the authors use?" and any passage of the Attention paper was 0.31, and the top passage was the copyright notice on page 1. For "What limitations did the authors mention?" against the synthetic paper with an explicit *Limitations* section, the best plain cosine was 0.44. Meanwhile, the unanswerable "Did the authors evaluate the system on Tamil-language data?" reached 0.35 on the Attention paper — higher than several answerable generic questions. A single cosine threshold therefore cannot separate these cases, which motivated facet expansion, rhetorical-role scoring, section-structure signals and the lexical grounding check.

### Observation 2 — scores after the full pipeline (no LLM, top-k = 5)

Scores from the last development run, as reported by the system (top retrieval relevance and status). These are observations used for calibration, not an evaluation with ground-truth judgements.

**Attention Is All You Need**

| Question | Status | Top relevance | Top passage page |
|---|---|---|---|
| What methodology did the authors use? | strong | 0.75 | 2 ("In this work we propose the Transformer…") |
| What dataset was used? | strong | 1.00 (capped) | 7 (5.1 Training Data) |
| What evaluation metrics were reported? | possible | 0.59 | 8 |
| What limitations did the authors mention? | strong | 0.72 | 7 (a future-work sentence; the paper has no limitations section) |
| What optimizer was used for training? | possible | 0.51 | 7 (5.3 Optimizer) |
| What is the BLEU score on English-to-German translation? | strong | 0.65 | 8 |
| Did the authors evaluate the system on Tamil-language data? | insufficient | — ("tamil" absent) | — |
| Did they test on medical images? | insufficient | 0.15 | — |
| What is masked language modeling? | insufficient | 0.42 | — |
| What is the recipe for chocolate cake? | insufficient | 0.17 | — |

**BERT**

| Question | Status | Top relevance | Note |
|---|---|---|---|
| What problem does this paper solve? | strong | 0.63 | page 1 |
| What evaluation metrics were reported? | strong | 0.70 | |
| What is the BLEU score on English-to-German translation? | insufficient | — | correct: BERT reports no BLEU ("bleu", "german" absent) |
| Did the authors evaluate the system on Tamil-language data? | insufficient | — | "tamil" absent |
| What optimizer was used for training? | insufficient | 0.41 | **false negative**: BERT uses Adam (appendix), but the word "optimizer" does not occur and retrieval did not reach that passage |
| How many attention heads are used? | insufficient | 0.41 | **false negative**: the number of heads is given as a symbol in a model-size description |

These observations show the intended behaviour (absent topics → insufficient) and also the main failure mode: specific facts expressed with different vocabulary or notation than the question can be missed. They are listed under Limitations in the README.

## 3. Automated tests

The backend has 56 automated tests (`backend/tests`, LLM always mocked) covering PDF extraction and page preservation, scanned/invalid/duplicate files, preprocessing, sentence splitting, section detection, chunking metadata, embedding normalisation and semantic similarity, retrieval (page/section of the top passage), threshold classification, missing-evidence handling, prompt construction, citation validation, LLM-mode answers, LLM failure fallback, the OpenAI-compatible HTTP provider, notebook CRUD, comparison, evaluation metrics, the source-viewer endpoints and a full upload → index → query → evidence API flow.

Run: `cd backend && .venv\Scripts\python -m pytest -q`
