"""Sentence-level rhetorical-role scoring (computed once per paper at ingestion).

Questions such as "What limitations did the authors mention?" have no topic of
their own, so topical similarity between the question and a passage is a weak
signal. What identifies the answer is the *rhetorical role* of a sentence
(stating a problem, describing the method, naming a dataset, reporting a
metric, stating a finding, admitting a limitation). This follows the idea of
Argumentative Zoning (Teufel & Moens, 2002), implemented here with:

* semantic prototypes - every sentence is embedded and compared with a few
  short prototype sentences per role (cosine similarity, max over prototypes);
* cue phrases - a small bonus when the sentence contains a role cue phrase
  ("a limitation of", "we propose", "we evaluate", ...).

For each passage and role we store the best sentence and its score. These
scores feed facet-aware retrieval, the paper overview and the comparison table.
"""

from __future__ import annotations

import re

import numpy as np

from app.services.embedding_service import EmbeddingService
from app.services.preprocessing_service import split_sentences
from app.services.query_analysis import FACETS

CUE_BONUS = 0.05
STRONG_CUE_BONUS = 0.20
# High-precision "formulaic expressions" (Teufel & Moens) that explicitly announce a rhetorical role.
STRONG_CUES = {
    "problem": r"\b(we (address|tackle|study|consider|investigate) the (problem|task|challenge|question)|the (research )?problem (we|of|that|is)|our (goal|aim|objective) is|this (paper|work|study) (addresses|tackles|aims))",
    "methodology": r"\b(we propose|our (method|approach|model|framework|system) (uses|is|consists|encodes|combines|relies|builds)|the proposed (method|model|approach|framework))",
    "dataset": r"\b(we (use|train on|trained on|evaluate on|collect)\b.{0,60}\b(dataset|corpus|corpora|benchmark)|the dataset (contains|consists|is split|comprises)|dataset (of|consisting of) (about )?\d)",
    "evaluation": r"\b(we (evaluate|report|measure)\b|evaluation metrics?\b|(is|are) measured (by|with|using|on))",
    "findings": r"\b(results (show|indicate|demonstrate|suggest)|(key|main|central) finding|we (find|found|observe|show) that|outperforms?)",
    "limitations": r"\b(a (key |major |main )?limitation|limitations? (of|is|are)|has (several |some )?limitations|future work will|we plan to|does not (handle|address|generali[sz]e)|cannot handle|only evaluated)",
}
OFF_ROLE_MARGIN = 0.03  # another role must beat this one by this much to count as dominant
OFF_ROLE_PENALTY = 0.12
MIN_WORDS, MAX_WORDS = 5, 80


def passage_sentences(text: str) -> list[str]:
    return [s for s in split_sentences(text) if MIN_WORDS <= len(s.split()) <= MAX_WORDS]


class RhetoricalRoleScorer:
    def __init__(self, embedder: EmbeddingService):
        self.embedder = embedder
        self._prototype_vectors: dict[str, np.ndarray] | None = None
        self._cues = {key: re.compile(f.cue, re.I) for key, f in FACETS.items()}
        self._strong = {key: re.compile(STRONG_CUES[key], re.I) for key in FACETS}

    def _prototypes(self) -> dict[str, np.ndarray]:
        if self._prototype_vectors is None:
            self._prototype_vectors = {key: self.embedder.encode(list(f.prototypes)) for key, f in FACETS.items()}
        return self._prototype_vectors

    def score_sentences(self, sentences: list[str], vectors: np.ndarray | None = None) -> dict[str, np.ndarray]:
        """Return {role: scores array aligned with sentences}."""
        if not sentences:
            return {key: np.zeros(0) for key in FACETS}
        if vectors is None:
            vectors = self.embedder.encode(sentences)
        out = {}
        for key, protos in self._prototypes().items():
            sim = (vectors @ protos.T).max(axis=1)
            cue = np.array([
                STRONG_CUE_BONUS if self._strong[key].search(s) else CUE_BONUS if self._cues[key].search(s) else 0.0
                for s in sentences
            ])
            out[key] = sim + cue
        return out

    def dominant_scores(self, raw: dict[str, np.ndarray]) -> dict[str, np.ndarray]:
        """Penalise a role score when another role clearly dominates the sentence."""
        adjusted = {}
        for key, scores in raw.items():
            others = np.max([v for k, v in raw.items() if k != key], axis=0)
            adjusted[key] = scores - np.where(others > scores + OFF_ROLE_MARGIN, OFF_ROLE_PENALTY, 0.0)
        return adjusted

    def score_passages(self, texts: list[str], progress=None) -> list[dict]:
        """For each passage: {role: {"score": float, "sentence": str}} using its best sentence."""
        per_passage = [passage_sentences(t) for t in texts]
        flat = [s for sents in per_passage for s in sents]
        vectors = []
        batch = 64
        for start in range(0, len(flat), batch):
            if progress:
                progress(start, len(flat))
            vectors.append(self.embedder.encode(flat[start:start + batch]))
        if progress:
            progress(len(flat), len(flat))
        matrix = np.vstack(vectors) if vectors else np.zeros((0, 384), dtype=np.float32)
        # Passage-level scores stay generous (recall); the dominant-role penalty is applied later,
        # when choosing which sentences to quote.
        scores = self.score_sentences(flat, matrix)

        results: list[dict] = []
        offset = 0
        for sents in per_passage:
            roles = {}
            for key in FACETS:
                if sents:
                    local = scores[key][offset:offset + len(sents)]
                    best = int(np.argmax(local))
                    roles[key] = {"score": round(float(local[best]), 4), "sentence": sents[best]}
                else:
                    roles[key] = {"score": 0.0, "sentence": None}
            results.append(roles)
            offset += len(sents)
        return results
