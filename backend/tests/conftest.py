"""Shared fixtures.

The real sentence-transformer model is used (loaded once per test session from
data/models), so retrieval tests exercise genuine semantic similarity.
The LLM is always mocked - tests never call an external API.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pymupdf as fitz
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import PROJECT_ROOT, Settings  # noqa: E402
from app.container import build_services  # noqa: E402
from app.providers.llm_base import LLMError, LLMProvider  # noqa: E402
from app.services.demo_service import PAPERS, build_demo_pdf  # noqa: E402
from app.services.embedding_service import EmbeddingService  # noqa: E402


class FakeLLM(LLMProvider):
    """Deterministic stand-in for an OpenAI-compatible model."""

    name = "fake"
    model = "fake-model"

    def __init__(self, reply=None, fail: bool = False):
        super().__init__()
        self.reply = reply
        self.fail = fail
        self.calls: list[tuple[str, str]] = []

    @property
    def available(self) -> bool:
        return True

    def _complete(self, system: str, user: str, json_mode: bool) -> str:
        self.calls.append((system, user))
        if self.fail:
            raise LLMError("simulated provider outage")
        if callable(self.reply):
            return self.reply(system, user)
        if self.reply is not None:
            return self.reply
        return json.dumps({"answer": "The paper reports this [1].", "evidence_sufficient": True, "cited_passages": [1]})


@pytest.fixture(scope="session")
def embedder() -> EmbeddingService:
    service = EmbeddingService("sentence-transformers/all-MiniLM-L6-v2", PROJECT_ROOT / "data" / "models")
    service.load()
    return service


@pytest.fixture(scope="session")
def pdf_dir(tmp_path_factory) -> Path:
    d = tmp_path_factory.mktemp("pdfs")
    for name, spec in PAPERS.items():
        build_demo_pdf(d / name, spec)

    # A small 3-page paper with known content on each page (page-preservation tests).
    doc = fitz.open()
    pages = [
        ("Abstract", "We study page tracking. The first page introduces the problem of locating evidence in papers."),
        ("2 Method", "Our method relies on a quantum walrus estimator that is unique to page two of this document."),
        ("3 Results", "The results on page three show a measurable improvement in citation accuracy for readers."),
    ]
    for heading, body in pages:
        page = doc.new_page()
        page.insert_text((72, 90), heading, fontsize=13, fontname="hebo")
        page.insert_textbox(fitz.Rect(72, 110, 520, 400), body + " " + body, fontsize=10.5, fontname="helv")
    doc.save(d / "three_pages.pdf")
    doc.close()

    # An image-only "scanned" PDF with no text layer.
    doc = fitz.open()
    page = doc.new_page()
    page.draw_rect(fitz.Rect(50, 50, 500, 700), color=(0, 0, 0), fill=(0.8, 0.8, 0.8))
    doc.save(d / "scanned.pdf")
    doc.close()
    return d


def make_services(tmp_path: Path, embedder: EmbeddingService, llm: LLMProvider | None = None):
    settings = Settings(data_dir=tmp_path / "data", llm_api_key="", _env_file=None)
    return build_services(settings, llm=llm, embedder=embedder)


@pytest.fixture
def services(tmp_path, embedder):
    return make_services(tmp_path, embedder)


def ingest(services, path: Path) -> dict:
    doc = services.documents.upload(path.name, path.read_bytes())
    return services.documents.wait_until_processed(doc["id"], timeout=120)
