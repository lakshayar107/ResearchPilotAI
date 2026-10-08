"""Multi-paper comparison built on per-paper facet overviews.

Each table cell is the facet summary of one paper with its source pages.
The service never ranks papers: if datasets/metrics differ between papers,
it warns that direct numerical comparison may not be valid.
"""

from __future__ import annotations

import json
import logging

from app.models.database import Database
from app.providers.llm_base import LLMError, LLMProvider
from app.services.overview_service import OverviewService
from app.services.query_analysis import detect_facets
from app.utils.errors import ResearchPilotError

log = logging.getLogger(__name__)

ROWS = [
    ("problem", "Research Problem"),
    ("methodology", "Methodology"),
    ("dataset", "Dataset"),
    ("evaluation", "Evaluation Metrics"),
    ("findings", "Key Findings"),
    ("limitations", "Limitations"),
]

CAVEAT = "Direct numerical comparison may not be valid because the evaluation settings differ."

SYNTHESIS_PROMPT = """You are ResearchPilot AI, an evidence-grounded research assistant.
You are given structured, evidence-based summaries of several research papers.
Write a short comparative analysis (3-6 sentences) addressing the user's request, using ONLY the supplied summaries.
Rules: do not declare any paper superior; do not compare numbers obtained on different datasets or protocols as if comparable;
state explicitly when information for a paper was not identified; do not invent facts, citations or page numbers.
Return JSON: {"synthesis": "..."}"""


class ComparisonService:
    def __init__(self, db: Database, overview: OverviewService, llm: LLMProvider):
        self.db = db
        self.overview = overview
        self.llm = llm

    def compare(self, document_ids: list[str], question: str | None = None) -> dict:
        if len(document_ids) < 2:
            raise ResearchPilotError("need_two_papers", "Select at least two indexed papers to compare.")
        papers = []
        for doc_id in document_ids:
            doc = self.db.get_document(doc_id)
            if doc is None or doc["status"] != "ready":
                raise ResearchPilotError("not_ready", f"Paper {doc_id} is not indexed yet.")
            ov = self.overview.overview(doc_id)
            papers.append({
                "document_id": doc_id,
                "title": doc["title"] or doc["filename"],
                "facets": {f["key"]: f for f in ov["facets"]},
                "datasets": [d["name"] for d in doc["metadata"].get("datasets", [])],
                "metrics": [m["name"] for m in doc["metadata"].get("metrics", [])],
                "mode": ov["mode"],
            })

        focus = [f.key for f in detect_facets(question or "")]
        rows = []
        for key, label in ROWS:
            rows.append({
                "key": key,
                "label": label,
                "focus": key in focus,
                "cells": [
                    {
                        "document_id": p["document_id"],
                        "status": p["facets"][key]["status"],
                        "found": p["facets"][key]["found"],
                        "summary": p["facets"][key]["summary"],
                        "sentences": p["facets"][key]["sentences"],
                        "sources": p["facets"][key]["sources"][:2],
                    }
                    for p in papers
                ],
            })

        caveats = []
        dataset_sets = [set(p["datasets"]) for p in papers]
        metric_sets = [set(p["metrics"]) for p in papers]
        if any(not s for s in dataset_sets) or len({frozenset(s) for s in dataset_sets}) > 1:
            caveats.append(CAVEAT)
        elif len({frozenset(s) for s in metric_sets}) > 1:
            caveats.append("The papers report different evaluation metrics; compare results with care.")
        caveats.append("ResearchPilot does not rank papers. Higher reported numbers do not imply a better paper when datasets, metrics or protocols differ.")

        synthesis, synthesis_mode, notice = None, "none", None
        if self.llm.available:
            try:
                raw = self.llm.complete(SYNTHESIS_PROMPT, self._synthesis_input(papers, question))
                synthesis = json.loads(raw[raw.find("{"): raw.rfind("}") + 1]).get("synthesis")
                synthesis_mode = "llm" if synthesis else "none"
            except (LLMError, ValueError) as exc:
                notice = f"LLM synthesis failed ({exc}). The evidence table below is still valid."
        else:
            notice = "LLM generation is unavailable. The table shows evidence quoted from each paper."

        return {
            "question": question,
            "papers": [{"document_id": p["document_id"], "title": p["title"], "datasets": p["datasets"], "metrics": p["metrics"], "mode": p["mode"]} for p in papers],
            "rows": rows,
            "focus": focus,
            "caveats": caveats,
            "synthesis": synthesis,
            "synthesis_mode": synthesis_mode,
            "notice": notice,
        }

    @staticmethod
    def _synthesis_input(papers: list[dict], question: str | None) -> str:
        parts = [f"User request: {question or 'Compare these papers.'}"]
        for i, p in enumerate(papers, start=1):
            parts.append(f"\n## Paper {i}: {p['title']}")
            for key, label in ROWS:
                f = p["facets"][key]
                text = f["summary"] if f["found"] and f["summary"] else (" ".join(s["sentence"] for s in f["sentences"]) or "Not identified from the uploaded paper.")
                parts.append(f"- {label}: {text}")
        return "\n".join(parts)
