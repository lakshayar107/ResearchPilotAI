"""Research-direction assistant.

Builds on limitations *explicitly stated* in the paper (retrieved with the
limitations facet). With an LLM it proposes directions that are clearly
labelled as AI-generated; without one it returns only the stated limitations.
"""

from __future__ import annotations

import json

from app.providers.llm_base import LLMError, LLMProvider
from app.services.overview_service import OverviewService

DIRECTIONS_PROMPT = """You are ResearchPilot AI. Using ONLY the stated limitations quoted below from a research paper,
propose concrete follow-up research directions. Do not claim these are findings of the paper.
Return JSON: {"directions": [{"type": "extension" | "experiment" | "dataset_variation" | "robustness_test",
"suggestion": "one or two sentences", "based_on": <number of the limitation quote it builds on>}]} with at most 4 items."""

LABEL = "AI-generated research direction — not an established finding from the paper."


class DirectionsService:
    def __init__(self, overview: OverviewService, llm: LLMProvider):
        self.overview = overview
        self.llm = llm

    def directions(self, doc_id: str) -> dict:
        ov = self.overview.overview(doc_id)
        limitation = next(f for f in ov["facets"] if f["key"] == "limitations")
        quotes = [{"index": i + 1, "text": s["text"], "page_number": s["page_number"]} for i, s in enumerate(limitation["sources"])]
        base = {"document_id": doc_id, "label": LABEL, "stated_limitations": quotes, "directions": []}
        if not limitation["found"]:
            return base | {"status": "no_limitations", "message": "The paper does not explicitly state limitations that could be identified, so no directions were generated."}
        if not self.llm.available:
            return base | {"status": "llm_unavailable", "message": "LLM generation is unavailable. The explicitly stated limitations below are a starting point for future work."}
        user = "Stated limitations:\n\n" + "\n\n".join(f"[{q['index']}] {q['text']}" for q in quotes)
        try:
            raw = self.llm.complete(DIRECTIONS_PROMPT, user)
            data = json.loads(raw[raw.find("{"): raw.rfind("}") + 1])
        except (LLMError, ValueError) as exc:
            return base | {"status": "error", "message": f"Direction generation failed: {exc}"}
        directions = []
        for d in data.get("directions", [])[:4]:
            based_on = d.get("based_on")
            source = next((q for q in quotes if q["index"] == based_on), None)
            directions.append({"type": d.get("type", "extension"), "suggestion": d.get("suggestion", ""),
                               "based_on_page": source["page_number"] if source else None})
        return base | {"status": "ok", "message": None, "directions": directions}
