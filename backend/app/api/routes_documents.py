"""Library, ingestion, overview and source-viewer endpoints."""

from fastapi import APIRouter, Depends, File, Query, UploadFile
from fastapi.responses import FileResponse, Response

from app.api.deps import get_services
from app.container import Services
from app.utils.errors import InvalidDocumentError

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", status_code=202)
async def upload_document(file: UploadFile = File(...), svc: Services = Depends(get_services)):
    name = file.filename or ""
    if not name.lower().endswith(".pdf"):
        raise InvalidDocumentError("invalid_type", "Only PDF files are supported.")
    limit = svc.settings.max_upload_mb * 1024 * 1024
    data = await file.read(limit + 1)
    return svc.documents.upload(name, data)


@router.get("")
def list_documents(svc: Services = Depends(get_services)):
    return {"documents": svc.documents.list()}


@router.get("/{doc_id}")
def get_document(doc_id: str, svc: Services = Depends(get_services)):
    return svc.documents.get(doc_id)


@router.delete("/{doc_id}")
def delete_document(doc_id: str, svc: Services = Depends(get_services)):
    svc.documents.delete(doc_id)
    return {"deleted": doc_id}


@router.get("/{doc_id}/overview")
def get_overview(doc_id: str, refresh: bool = False, svc: Services = Depends(get_services)):
    return svc.overview.overview(doc_id, refresh=refresh)


@router.get("/{doc_id}/directions")
def get_directions(doc_id: str, svc: Services = Depends(get_services)):
    return svc.directions.directions(doc_id)


@router.get("/{doc_id}/file")
def get_file(doc_id: str, svc: Services = Depends(get_services)):
    doc = svc.documents.get(doc_id)
    return FileResponse(
        svc.documents.file_path(doc_id),
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="{doc["filename"]}"'},
    )


@router.get("/{doc_id}/pages/{page_number}")
def get_page_text(doc_id: str, page_number: int, svc: Services = Depends(get_services)):
    return svc.sources.page_text(doc_id, page_number)


@router.get("/{doc_id}/pages/{page_number}/image")
def get_page_image(
    doc_id: str, page_number: int, chunk_id: str | None = Query(default=None), svc: Services = Depends(get_services)
):
    png = svc.sources.render_page(doc_id, page_number, chunk_id)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "max-age=3600"})
