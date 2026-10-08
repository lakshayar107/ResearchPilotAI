"""Document-level NLP analytics computed once at ingestion time.

* Keyphrases: TF-IDF over the paper's own passages (1-3 grams); a phrase that
  is frequent in some passages but not in all of them scores highly.
* Evaluation-metric mentions: lexicon + regular expressions, with pages.
* Dataset mentions: lexicon of common benchmarks plus the pattern
  "<Capitalised name> dataset/corpus/benchmark/treebank", with pages.

These are pattern-based detections and are labelled as such in the UI.
"""

from __future__ import annotations

import re
from collections import defaultdict

METRIC_PATTERNS: dict[str, str] = {
    "BLEU": r"\bBLEU\b",
    "ROUGE": r"\bROUGE(-[12L])?\b",
    "METEOR": r"\bMETEOR\b",
    "F1": r"\bF1\b|\bF-?score\b|\bF-measure\b",
    "Accuracy": r"\baccurac(y|ies)\b",
    "Precision": r"\bprecision\b",
    "Recall": r"\brecall\b",
    "Perplexity": r"\bperplexit(y|ies)\b",
    "Exact Match": r"\bexact match\b|\bEM\b",
    "AUC": r"\bAUC\b|\bROC\b",
    "mAP": r"\bmAP\b",
    "WER": r"\bWER\b|\bword error rate\b",
    "MSE/RMSE/MAE": r"\b(R?MSE|MAE)\b|\bmean squared error\b",
    "Correlation": r"\b(Spearman|Pearson)\b",
    "Latency/Throughput": r"\blatency\b|\bthroughput\b",
}

KNOWN_DATASETS = [
    "GLUE", "SuperGLUE", "SQuAD", "MNLI", "MultiNLI", "SNLI", "QNLI", "QQP", "SST-2", "SST", "CoLA", "STS-B", "MRPC",
    "RTE", "SWAG", "ImageNet", "CIFAR-10", "CIFAR-100", "MNIST", "COCO", "MS MARCO", "Natural Questions",
    "TriviaQA", "HotpotQA", "WikiText-103", "WikiText", "Penn Treebank", "BooksCorpus", "Wikipedia", "Common Crawl",
    "IMDB", "Yelp", "Amazon Reviews", "CoNLL-2003", "CoNLL", "OntoNotes", "WMT 2014", "WMT", "PubMed", "MIMIC-III",
    "LibriSpeech", "WSJ", "XNLI", "BoolQ", "HellaSwag", "MMLU", "GSM8K", "HumanEval",
]
_DATASET_PATTERN = re.compile(
    r"\b((?:[A-Z][A-Za-z0-9\-.]*(?:\s(?:[A-Z0-9][A-Za-z0-9\-.]*|of|and))?){1,4})\s(dataset|corpus|benchmark|treebank)s?\b"
)


def _pages_index(chunks: list[dict], pattern: re.Pattern) -> list[int]:
    return sorted({c["page_number"] for c in chunks if pattern.search(c["text"])})


def detect_metrics(chunks: list[dict]) -> list[dict]:
    found = []
    for name, pat in METRIC_PATTERNS.items():
        regex = re.compile(pat, re.I if name not in {"Exact Match", "mAP", "AUC", "WER"} else 0)
        pages = _pages_index(chunks, regex)
        count = sum(len(regex.findall(c["text"])) for c in chunks)
        if pages:
            found.append({"name": name, "count": count, "pages": pages})
    return sorted(found, key=lambda m: -m["count"])


def detect_datasets(chunks: list[dict]) -> list[dict]:
    hits: dict[str, set[int]] = defaultdict(set)
    counts: dict[str, int] = defaultdict(int)
    for c in chunks:
        text = c["text"]
        for name in KNOWN_DATASETS:
            n = len(re.findall(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text))
            if n:
                hits[name].add(c["page_number"])
                counts[name] += n
        for m in _DATASET_PATTERN.finditer(text):
            name = m.group(0).strip()
            if len(name.split()) >= 2 and not name.lower().startswith(("the ", "this ", "our ", "a ", "each ")):
                hits[name].add(c["page_number"])
                counts[name] += 1
    # Drop lexicon entries subsumed by a longer detected name on the same pages ("WMT" vs "WMT 2014").
    names = sorted(hits, key=lambda n: -len(n))
    kept: list[str] = []
    for n in names:
        if not any(n != k and n in k and hits[n] <= hits[k] for k in kept):
            kept.append(n)
    result = [{"name": n, "count": counts[n], "pages": sorted(hits[n])} for n in kept]
    return sorted(result, key=lambda d: -d["count"])[:12]


def extract_keyphrases(chunks: list[dict], top_n: int = 12) -> list[dict]:
    texts = [c["text"] for c in chunks if not c.get("is_reference")]
    if len(texts) < 2:
        return []
    try:
        from sklearn.feature_extraction.text import TfidfVectorizer
    except Exception:  # pragma: no cover - environment dependent
        return []
    vectorizer = TfidfVectorizer(
        ngram_range=(1, 3),
        stop_words="english",
        token_pattern=r"(?u)\b[A-Za-z][A-Za-z\-]{2,}\b",
        sublinear_tf=True,
        max_df=0.6,
        min_df=2,
    )
    try:
        matrix = vectorizer.fit_transform(texts)
    except ValueError:
        return []
    scores = matrix.sum(axis=0).A1
    terms = vectorizer.get_feature_names_out()
    order = scores.argsort()[::-1]
    chosen: list[dict] = []
    for i in order:
        term = terms[i]
        if any(term in c["phrase"] or c["phrase"] in term for c in chosen):
            continue
        chosen.append({"phrase": term, "score": round(float(scores[i]), 3)})
        if len(chosen) >= top_n:
            break
    return chosen
