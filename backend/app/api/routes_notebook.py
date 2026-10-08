"""Research notebook."""

from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.container import Services
from app.schemas.api import NoteCreate

router = APIRouter(prefix="/api/notebook", tags=["notebook"])


@router.get("")
def list_notes(svc: Services = Depends(get_services)):
    return {"notes": svc.notebook.list()}


@router.post("", status_code=201)
def create_note(note: NoteCreate, svc: Services = Depends(get_services)):
    return svc.notebook.create(note.model_dump())


@router.delete("/{note_id}")
def delete_note(note_id: str, svc: Services = Depends(get_services)):
    svc.notebook.delete(note_id)
    return {"deleted": note_id}
