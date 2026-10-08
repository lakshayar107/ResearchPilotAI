"""Sentence-transformer embeddings (default: all-MiniLM-L6-v2, 384 dimensions).

The model is loaded exactly once per process and shared. On first load it is
downloaded from the Hugging Face hub and saved under ``data/models`` so later
runs (e.g. a demo without internet) load it from local disk.
Embeddings are L2-normalised, so inner product == cosine similarity.
"""

from __future__ import annotations

import logging
import threading
import time
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)


class EmbeddingService:
    def __init__(self, model_name: str, models_dir: Path, batch_size: int = 32):
        self.model_name = model_name
        self.local_path = Path(models_dir) / model_name.split("/")[-1]
        self.batch_size = batch_size
        self._model = None
        self._lock = threading.Lock()
        self.status = "not_loaded"  # not_loaded | loading | loaded | error
        self.error: str | None = None
        self.load_seconds: float | None = None
        self.dimension: int | None = None

    def load(self):
        with self._lock:
            if self._model is not None:
                return self._model
            self.status = "loading"
            started = time.perf_counter()
            try:
                from sentence_transformers import SentenceTransformer

                if (self.local_path / "config.json").exists():
                    model = SentenceTransformer(str(self.local_path), device="cpu")
                else:
                    model = SentenceTransformer(self.model_name, device="cpu")
                    try:
                        model.save(str(self.local_path))
                    except Exception as exc:  # caching is best-effort
                        log.warning("Could not cache embedding model locally: %s", exc)
                self._model = model
                self.dimension = int(model.get_embedding_dimension() if hasattr(model, "get_embedding_dimension") else model.get_sentence_embedding_dimension())
                self.status = "loaded"
                self.load_seconds = round(time.perf_counter() - started, 2)
                log.info("Embedding model %s loaded in %.2fs", self.model_name, self.load_seconds)
            except Exception as exc:
                self.status = "error"
                self.error = str(exc)
                log.exception("Embedding model failed to load")
                raise
            return self._model

    def load_in_background(self) -> None:
        threading.Thread(target=self._safe_load, name="embedding-loader", daemon=True).start()

    def _safe_load(self) -> None:
        try:
            self.load()
        except Exception:
            pass

    def encode(self, texts: list[str]) -> np.ndarray:
        model = self.load()
        if not texts:
            return np.zeros((0, self.dimension or 384), dtype=np.float32)
        vectors = model.encode(
            texts,
            batch_size=self.batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return np.asarray(vectors, dtype=np.float32)

    def encode_one(self, text: str) -> np.ndarray:
        return self.encode([text])[0]
