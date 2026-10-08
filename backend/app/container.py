"""Service container: wires settings, storage, NLP services and the LLM provider together."""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.models.database import Database
from app.providers.llm_base import LLMProvider, NullLLMProvider
from app.providers.llm_openai import OpenAICompatibleProvider
from app.services.comparison_service import ComparisonService
from app.services.directions_service import DirectionsService
from app.services.document_service import DocumentService
from app.services.embedding_service import EmbeddingService
from app.services.evaluation_service import EvaluationService
from app.services.evidence_service import EvidenceService
from app.services.notebook_service import NotebookService
from app.services.overview_service import OverviewService
from app.services.rag_service import RAGService
from app.services.retrieval_service import RetrievalService
from app.services.source_service import SourceService
from app.services.vector_store import VectorStore


@dataclass
class Services:
    settings: Settings
    db: Database
    embedder: EmbeddingService
    store: VectorStore
    llm: LLMProvider
    evidence: EvidenceService
    documents: DocumentService
    retrieval: RetrievalService
    rag: RAGService
    overview: OverviewService
    comparison: ComparisonService
    directions: DirectionsService
    notebook: NotebookService
    evaluation: EvaluationService
    sources: SourceService


def build_llm(settings: Settings) -> LLMProvider:
    if not settings.llm_enabled:
        return NullLLMProvider()
    return OpenAICompatibleProvider(
        settings.llm_api_key, settings.llm_base_url, settings.llm_model,
        timeout=settings.llm_timeout_seconds, temperature=settings.llm_temperature,
    )


def build_services(settings: Settings, llm: LLMProvider | None = None, embedder: EmbeddingService | None = None) -> Services:
    settings.ensure_dirs()
    db = Database(settings.db_path)
    embedder = embedder or EmbeddingService(settings.embedding_model, settings.models_dir, settings.embedding_batch_size)
    store = VectorStore(settings.indexes_dir)
    llm = llm or build_llm(settings)
    evidence = EvidenceService(db, settings.strong_threshold, settings.possible_threshold)
    documents = DocumentService(db, embedder, store, evidence, settings)
    retrieval = RetrievalService(db, embedder, store, settings.candidate_pool, settings.mmr_lambda)
    rag = RAGService(retrieval, evidence, embedder, llm, bibliography=documents.bibliography)
    overview = OverviewService(db, retrieval, evidence, rag, llm)
    return Services(
        settings=settings, db=db, embedder=embedder, store=store, llm=llm, evidence=evidence,
        documents=documents, retrieval=retrieval, rag=rag, overview=overview,
        comparison=ComparisonService(db, overview, llm),
        directions=DirectionsService(overview, llm),
        notebook=NotebookService(db),
        evaluation=EvaluationService(db, rag, documents.ready_ids),
        sources=SourceService(db),
    )
