"""Multi-paper comparison."""

from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.container import Services
from app.schemas.api import CompareRequest

router = APIRouter(prefix="/api", tags=["compare"])


@router.post("/compare")
def compare(req: CompareRequest, svc: Services = Depends(get_services)):
    return svc.comparison.compare(list(dict.fromkeys(req.document_ids)), req.question)
