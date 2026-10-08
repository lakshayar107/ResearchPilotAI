"""Local vector index over all indexed passages.

* Per-document embedding matrices are persisted as ``data/indexes/<doc_id>.npz``
  so embeddings are computed once per document and never recomputed on restart.
* At query time a combined inner-product index is used. FAISS ``IndexFlatIP``
  is used when the FAISS native library can be loaded; otherwise an exact NumPy
  matrix product is used. Both compute the same exact cosine scores because the
  vectors are L2-normalised.
* Adding or deleting a paper only touches that paper's matrix; the combined
  index is rebuilt lazily from cached matrices (no re-embedding).
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

try:  # FAISS is optional: some Windows policies block its native DLL.
    import faiss  # type: ignore

    FAISS_AVAILABLE = True
except Exception as exc:  # pragma: no cover - environment dependent
    faiss = None
    FAISS_AVAILABLE = False
    log.info("FAISS unavailable (%s); using exact NumPy inner-product search", exc)


@dataclass
class _DocVectors:
    chunk_ids: list[str]
    matrix: np.ndarray  # (n, d) float32, L2-normalised
    searchable: np.ndarray  # (n,) bool - False for bibliography passages


class VectorStore:
    def __init__(self, index_dir: Path):
        self.index_dir = Path(index_dir)
        self.index_dir.mkdir(parents=True, exist_ok=True)
        self._docs: dict[str, _DocVectors] = {}
        self._lock = threading.RLock()
        self._combined: tuple[np.ndarray, list[str], np.ndarray, np.ndarray, object] | None = None

    @property
    def backend(self) -> str:
        return "faiss.IndexFlatIP" if FAISS_AVAILABLE else "numpy exact inner product"

    @property
    def size(self) -> int:
        return sum(len(d.chunk_ids) for d in self._docs.values())

    def _path(self, doc_id: str) -> Path:
        return self.index_dir / f"{doc_id}.npz"

    def has(self, doc_id: str) -> bool:
        return doc_id in self._docs

    def add(self, doc_id: str, chunk_ids: list[str], matrix: np.ndarray, searchable: list[bool]) -> None:
        matrix = np.ascontiguousarray(matrix, dtype=np.float32)
        if matrix.shape[0] != len(chunk_ids):
            raise ValueError("Embedding matrix rows must match chunk ids")
        np.savez(self._path(doc_id), matrix=matrix, chunk_ids=np.array(chunk_ids), searchable=np.array(searchable, dtype=bool))
        with self._lock:
            self._docs[doc_id] = _DocVectors(list(chunk_ids), matrix, np.array(searchable, dtype=bool))
            self._combined = None

    def load(self, doc_id: str) -> bool:
        path = self._path(doc_id)
        if not path.exists():
            return False
        data = np.load(path, allow_pickle=False)
        with self._lock:
            self._docs[doc_id] = _DocVectors(
                [str(c) for c in data["chunk_ids"]], data["matrix"].astype(np.float32), data["searchable"].astype(bool)
            )
            self._combined = None
        return True

    def remove(self, doc_id: str) -> None:
        with self._lock:
            self._docs.pop(doc_id, None)
            self._combined = None
        self._path(doc_id).unlink(missing_ok=True)

    def get_vectors(self, doc_id: str) -> _DocVectors | None:
        return self._docs.get(doc_id)

    def _build(self):
        with self._lock:
            if self._combined is not None:
                return self._combined
            ids: list[str] = []
            owners: list[str] = []
            mats: list[np.ndarray] = []
            masks: list[np.ndarray] = []
            for doc_id, dv in self._docs.items():
                ids.extend(dv.chunk_ids)
                owners.extend([doc_id] * len(dv.chunk_ids))
                mats.append(dv.matrix)
                masks.append(dv.searchable)
            dim = mats[0].shape[1] if mats else 384
            matrix = np.vstack(mats) if mats else np.zeros((0, dim), dtype=np.float32)
            searchable = np.concatenate(masks) if masks else np.zeros(0, dtype=bool)
            index = None
            if FAISS_AVAILABLE and len(ids):
                index = faiss.IndexFlatIP(dim)
                index.add(matrix)
            self._combined = (matrix, ids, np.array(owners), searchable, index)
            return self._combined

    def search(
        self, query: np.ndarray, k: int, doc_ids: list[str] | None = None, include_references: bool = False
    ) -> list[tuple[str, float, np.ndarray]]:
        """Return up to k (chunk_id, cosine score, vector) tuples, best first."""
        matrix, ids, owners, searchable, index = self._build()
        if not ids:
            return []
        query = np.asarray(query, dtype=np.float32).reshape(1, -1)
        if index is not None:
            scores_sorted, order = index.search(query, len(ids))
            scores = np.empty(len(ids), dtype=np.float32)
            scores[order[0]] = scores_sorted[0]
        else:
            scores = matrix @ query[0]
        allowed = np.ones(len(ids), dtype=bool)
        if doc_ids is not None:
            allowed &= np.isin(owners, doc_ids)
        if not include_references:
            allowed &= searchable
        candidates = np.where(allowed)[0]
        if candidates.size == 0:
            return []
        top = candidates[np.argsort(-scores[candidates])[:k]]
        return [(ids[i], float(scores[i]), matrix[i]) for i in top]
