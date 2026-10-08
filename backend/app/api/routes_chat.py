"""Ask Papers: retrieval-augmented question answering with evidence."""

from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.container import Services
from app.schemas.api import QueryRequest
from app.utils.errors import ResearchPilotError, ServiceUnavailableError

router = APIRouter(prefix="/api", tags=["chat"])


@router.post("/chat/query")
def query(req: QueryRequest, svc: Services = Depends(get_services)):
    ready = svc.documents.ready_ids()
    doc_ids = [d for d in (req.document_ids or ready) if d in ready]
    if not doc_ids:
        raise ResearchPilotError("no_documents", "No indexed papers selected. Upload a paper and wait until it is indexed.")
    if svc.embedder.status == "error":
        raise ServiceUnavailableError("embedding_error", f"The embedding model failed to load: {svc.embedder.error}")
    return svc.rag.answer(req.question, doc_ids, req.top_k or svc.settings.top_k)


@router.get("/passages/{chunk_id}")
def get_passage(chunk_id: str, svc: Services = Depends(get_services)):
    return svc.sources.passage(chunk_id)
