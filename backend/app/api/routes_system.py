"""Health/status and demo dataset endpoints."""

from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.container import Services
from app.services.demo_service import build_demo_files
from app.utils.errors import DuplicateDocumentError

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health")
def health(svc: Services = Depends(get_services)):
    docs = svc.documents.list()
    return {
        "backend": "ok",
        "embedding_model": {
            "name": svc.embedder.model_name,
            "status": svc.embedder.status,
            "error": svc.embedder.error,
            "load_seconds": svc.embedder.load_seconds,
            "dimension": svc.embedder.dimension,
        },
        "vector_index": {"backend": svc.store.backend, "passages": svc.store.size},
        "documents": {
            "total": len(docs),
            "indexed": sum(1 for d in docs if d["status"] == "ready"),
            "processing": sum(1 for d in docs if d["status"] == "processing"),
            "failed": sum(1 for d in docs if d["status"] == "error"),
        },
        "llm": svc.llm.status(),
        "thresholds": {"strong": svc.settings.strong_threshold, "possible": svc.settings.possible_threshold},
    }


@router.post("/demo/load", status_code=202)
def load_demo(svc: Services = Depends(get_services)):
    """Generate and ingest the two clearly labelled synthetic demo papers."""
    loaded, existing = [], []
    for path in build_demo_files(svc.settings.data_dir / "demo"):
        try:
            loaded.append(svc.documents.upload(path.name, path.read_bytes(), is_demo=True))
        except DuplicateDocumentError as exc:
            existing.append(exc.details.get("document_id"))
    return {"loaded": loaded, "already_present": existing}
