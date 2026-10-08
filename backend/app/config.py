"""Application configuration, loaded from environment variables / .env."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(PROJECT_ROOT / ".env", PROJECT_ROOT / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Storage
    data_dir: Path = PROJECT_ROOT / "data"
    max_upload_mb: int = 40
    model_cache_dir: Path = PROJECT_ROOT / "data" / "models"

    # Embeddings
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_batch_size: int = 32

    # Chunking (in words; MiniLM truncates at 256 word-pieces, ~180 words)
    chunk_target_words: int = 120
    chunk_max_words: int = 170
    chunk_overlap_sentences: int = 1

    # Retrieval
    top_k: int = 5
    candidate_pool: int = 30
    mmr_lambda: float = 0.75

    # Evidence thresholds on cosine similarity (heuristic, see docs/evaluation.md)
    strong_threshold: float = 0.60
    possible_threshold: float = 0.42

    # LLM (OpenAI-compatible chat completions API). Empty key => retrieval-only fallback.
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"
    llm_timeout_seconds: float = 45.0
    llm_temperature: float = 0.1

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def uploads_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def indexes_dir(self) -> Path:
        return self.data_dir / "indexes"

    @property
    def models_dir(self) -> Path:
        return self.model_cache_dir

    @property
    def db_path(self) -> Path:
        return self.data_dir / "researchpilot.db"

    @property
    def llm_enabled(self) -> bool:
        return bool(self.llm_api_key.strip())

    def ensure_dirs(self) -> None:
        for d in (self.data_dir, self.uploads_dir, self.indexes_dir, self.models_dir):
            d.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.ensure_dirs()
    return settings
