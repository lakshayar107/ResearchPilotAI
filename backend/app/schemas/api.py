"""Request schemas (Pydantic) with input validation.

Responses are plain dictionaries assembled by the services; their shape is
documented in docs/api.md.
"""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    document_ids: list[str] | None = Field(default=None, description="Restrict search to these papers; default = all indexed papers")
    top_k: int | None = Field(default=None, ge=1, le=10, description="Default: TOP_K setting (5)")

    @field_validator("question")
    @classmethod
    def strip_question(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 3:
            raise ValueError("Question is too short")
        return v


class CompareRequest(BaseModel):
    document_ids: list[str] = Field(min_length=2, max_length=4)
    question: str | None = Field(default=None, max_length=500)


class NoteSource(BaseModel):
    document: str
    document_id: str | None = None
    page: int = Field(ge=1)
    section: str | None = None
    quote: str = Field(min_length=1, max_length=4000)
    relevance_score: float | None = None
    chunk_id: str | None = None


class NoteCreate(BaseModel):
    question: str | None = Field(default=None, max_length=1000)
    answer: str | None = Field(default=None, max_length=8000)
    evidence_status: str | None = None
    sources: list[NoteSource] = Field(default_factory=list, max_length=10)
    note: str | None = Field(default=None, max_length=4000)


class EvalCreate(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    expected_answer: str | None = Field(default=None, max_length=4000)
    expected_page: int | None = Field(default=None, ge=1)
    document_id: str | None = None
    expects_answer: bool = True


class EvalUpdate(BaseModel):
    answer_correct: bool | None = None
    evidence_correct: bool | None = None
    expected_answer: str | None = None
    expected_page: int | None = Field(default=None, ge=1)
    expects_answer: bool | None = None
