"""Query understanding: research-facet detection and salient-term extraction.

Small bi-encoders such as MiniLM give low cosine scores to generic
meta-questions ("What methodology did the authors use?") because the question
shares little vocabulary with the passage that answers it. We therefore:

1. Detect the *research facet* a question asks about (methodology, dataset, ...)
   with transparent keyword rules.
2. Expand the query with facet "pseudo-passages" written in academic register
   (HyDE-style query expansion) and use the best-matching formulation.
3. Give a small, explicitly reported bonus to passages whose detected section
   matches the facet (structure-aware retrieval).

We also extract the *salient terms* of the question (content words that are
not stop-words or generic research vocabulary). If those terms never occur in
the paper, the paper cannot contain evidence about them (e.g. "Tamil").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

try:
    from sklearn.feature_extraction.text import ENGLISH_STOP_WORDS as _SK_STOP
except Exception:  # pragma: no cover
    _SK_STOP = frozenset()


@dataclass(frozen=True)
class Facet:
    key: str
    label: str
    question: str
    pattern: str  # detects the facet in a user question
    pseudo_passages: tuple[str, ...]  # passage-level query expansion (HyDE-style)
    prototypes: tuple[str, ...]  # short sentences typical of this rhetorical role
    cue: str  # rhetorical cue phrases (argumentative-zoning style) for this role
    section_bonus: dict


FACETS: dict[str, Facet] = {
    f.key: f
    for f in [
        Facet(
            "problem", "Research Problem", "What problem does this paper address?",
            r"\b(problem|solve[sd]?|address(es|ed)?|motivat\w*|aim|goal|objective|research question|about|purpose|challenge)\b",
            ("In this paper we address the problem that existing approaches suffer from. Our goal is to overcome "
             "this limitation of previous work, and we propose a solution to this challenge.",),
            ("In this paper, we address the problem of this task.",
             "Existing methods fail to handle this challenge, which motivates our work.",
             "The goal of this work is to improve on previous approaches to this task.",
             "Current models are slow and difficult to train, and we aim to solve this problem.",
             "This task remains difficult because existing approaches misinterpret the input."),
            r"\b(problem|challenge|difficult|we address|we tackle|our (goal|aim|objective)|remains? (difficult|challenging|an open)|suffer|fail to|limited by|motivat)",
            {"abstract": 0.12, "introduction": 0.10},
        ),
        Facet(
            "methodology", "Methodology", "What methodology or approach do the authors propose?",
            r"\b(method\w*|approach\w*|technique\w*|architecture|framework|algorithm|how (does|do|did) (it|they|the \w+) work|pipeline|model design|propos\w*)\b",
            ("We propose a new method. Our approach is based on the model architecture described in this section. "
             "The proposed model consists of the following components and is trained as follows.",),
            ("We propose a novel method that combines several components.",
             "Our model architecture consists of an encoder followed by a classifier.",
             "Our method encodes the input with embeddings and passes them through a neural network layer.",
             "The proposed framework works in two stages.",
             "Our approach is based on a technique that transforms the input representation."),
            r"\b(we (propose|introduce|present|use|employ|adopt|apply|design|develop)|our (method|model|approach|architecture|framework|system)|consists? of|composed of|is based on)",
            {"methodology": 0.12, "abstract": 0.05},
        ),
        Facet(
            "dataset", "Dataset", "What datasets or data were used?",
            r"\b(dataset\w*|data ?sets?|data|corpus|corpora|benchmark\w*|training data|samples?)\b",
            ("We train and evaluate on the following dataset. The dataset consists of examples collected from a "
             "corpus, with standard training, development and test splits.",),
            ("We use a dataset containing thousands of labelled examples.",
             "The dataset is split into training, validation and test sets.",
             "We trained on a standard corpus of sentence pairs.",
             "The data was collected from online sources and annotated."),
            r"\b(dataset|data set|corpus|corpora|training data|benchmark|examples|instances|samples|sentence pairs|split into|annotated)",
            {"data": 0.12, "experiments": 0.05, "evaluation": 0.05},
        ),
        Facet(
            "evaluation", "Evaluation", "How was the approach evaluated and which metrics were reported?",
            r"\b(evaluat\w*|metric\w*|measure[ds]?|score[sd]?|accuracy|f1|bleu|rouge|precision|recall|perplexity|baseline\w*)\b",
            ("We evaluate performance using the following evaluation metrics, such as accuracy, F1 score, "
             "precision, recall and BLEU, and report results on the test set compared with baselines.",),
            ("We evaluate the model using accuracy and F1 score.",
             "Performance is measured with the BLEU metric on the test set.",
             "We compare our method against several baselines.",
             "We report precision, recall and F1 on the held-out data."),
            r"\b(evaluat\w*|metric|accuracy|F1|BLEU|ROUGE|precision|recall|perplexity|baseline|measured|we report)",
            {"evaluation": 0.12, "results": 0.08, "experiments": 0.05},
        ),
        Facet(
            "findings", "Key Findings", "What are the key findings and results of the paper?",
            r"\b(finding\w*|results?|conclu\w*|contribution\w*|outcome\w*|achiev\w*|show(s|ed|n)?|discover\w*|takeaway\w*)\b",
            ("Our results show that the proposed model achieves state-of-the-art performance and outperforms "
             "previous approaches. The main findings and contributions of this work are summarised.",),
            ("Our results show that the proposed method outperforms the baseline.",
             "The model achieves state-of-the-art performance on the benchmark.",
             "We find that this technique significantly improves accuracy.",
             "Our key finding is that the approach is both faster and more accurate."),
            r"\b(results? (show|indicate|demonstrate)|we (find|found|show|observe|demonstrate)|outperform|achiev|improv|state[- ]of[- ]the[- ]art|significant|(key|main) finding|our findings)",
            {"results": 0.10, "conclusion": 0.10, "abstract": 0.08},
        ),
        Facet(
            "limitations", "Limitations", "What limitations do the authors acknowledge?",
            r"\b(limitation\w*|weakness\w*|drawback\w*|shortcoming\w*|future work|fail\w*|caveat\w*|constraint\w*|downside\w*)\b",
            ("A limitation of our approach is that it does not handle all cases. The method has drawbacks, and in "
             "future work we plan to address these limitations and shortcomings.",),
            ("A limitation of our work is that it was only evaluated on one language.",
             "Our approach has several limitations and cannot handle every case.",
             "In future work, we plan to address these shortcomings.",
             "The model may fail when the input is noisy or out of domain."),
            r"\b(limitation|shortcoming|drawback|weakness|caveat|does not (handle|address|consider|generali[sz]e)|cannot|only (evaluated|tested|considered)|future work|is unknown|may (fail|not))",
            {"limitations": 0.12, "conclusion": 0.05, "discussion": 0.05},
        ),
    ]
}

# Words that carry no topical content in questions about papers.
GENERIC_TERMS = set(_SK_STOP) | {
    "paper", "papers", "author", "authors", "study", "studies", "work", "works", "research", "article", "use", "used",
    "uses", "using", "method", "methods", "methodology", "methodologies", "approach", "approaches", "technique",
    "techniques", "evaluate", "evaluated", "evaluation", "evaluations", "evaluating", "dataset", "datasets", "data",
    "model", "models", "system", "systems", "result", "results", "propose", "proposed", "proposes", "finding",
    "findings", "key", "main", "limitation", "limitations", "mention", "mentioned", "mentions", "problem",
    "problems", "solve", "solves", "solved", "metric", "metrics", "report", "reported", "reports", "performance",
    "experiment", "experiments", "experimental", "compare", "compared", "comparison", "contribution",
    "contributions", "explain", "describe", "described", "summarize", "summarise", "summary", "overview", "briefly",
    "simple", "simply", "words", "term", "terms", "mean", "means", "meaning", "purpose", "idea", "ideas",
    "concept", "important", "importance", "goal", "goals", "aim", "aims", "objective", "objectives", "did", "does",
    "do", "doing", "done", "tell", "list", "give", "show", "shown", "shows", "according", "discussed", "discuss",
    "discusses", "present", "presented", "presents", "drawback", "drawbacks", "weakness", "weaknesses",
    "shortcoming", "shortcomings", "future", "outcome", "outcomes", "conclusion", "conclusions", "conclude",
    "concluded", "achieve", "achieved", "achieves", "measure", "measured", "test", "tested", "testing", "train",
    "trained", "training", "evaluate", "benchmark", "benchmarks", "framework", "architecture", "algorithm",
    "pipeline", "dataset", "corpus", "way", "ways", "kind", "type", "types", "specific", "specifically", "exactly",
    "really", "actually", "authors'", "paper's", "s", "address", "addressed", "addresses", "motivation", "why",
    "how", "what", "which", "who", "whom", "whose", "where", "when", "challenge", "challenges", "reason", "reasons",
    "detail", "details", "detailed", "information", "info", "regarding", "related", "relevant", "about", "provide",
    "provided", "provides", "write", "written", "mentioned", "talk", "talks", "state", "stated", "states", "say",
    "says", "said", "find", "found", "number", "value", "values", "score", "scores", "set", "sets", "able",
}

_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9]*(?:'[a-z]+)?|\d+(?:\.\d+)?")


def detect_facets(question: str) -> list[Facet]:
    q = question.lower()
    return [f for f in FACETS.values() if re.search(f.pattern, q)]


def stem(word: str) -> str:
    """A tiny suffix-stripping stemmer (enough for vocabulary look-ups)."""
    w = word.lower()
    for suffix in ("ational", "ization", "ations", "ation", "ments", "ment", "ings", "ing", "ies", "ers", "ed", "es", "er", "ly", "s"):
        if w.endswith(suffix) and len(w) - len(suffix) >= 3:
            return w[: -len(suffix)] + ("y" if suffix == "ies" else "")
    return w


@dataclass(frozen=True)
class SalientTerm:
    term: str
    proper: bool  # capitalised mid-sentence or an acronym -> likely a named entity


def salient_terms(question: str) -> list[SalientTerm]:
    terms: list[SalientTerm] = []
    seen: set[str] = set()
    for match in _TOKEN.finditer(question):
        raw = match.group(0)
        low = raw.lower().split("'")[0]
        if low in GENERIC_TERMS or len(low) < 3 or low.isdigit() or low in seen:
            continue
        seen.add(low)
        proper = (raw[0].isupper() and match.start() > 0) or (raw.isupper() and len(raw) >= 2)
        terms.append(SalientTerm(low, proper))
    return terms


def build_vocabulary(texts: list[str]) -> set[str]:
    vocab: set[str] = set()
    for text in texts:
        for tok in _TOKEN.findall(text):
            low = tok.lower().split("'")[0]
            vocab.add(low)
            vocab.add(stem(low))
    return vocab


def missing_terms(terms: list[SalientTerm], vocabulary: set[str]) -> list[SalientTerm]:
    return [t for t in terms if t.term not in vocabulary and stem(t.term) not in vocabulary]
