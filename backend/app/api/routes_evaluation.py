"""Evaluation records, runs, manual judgements and computed metrics."""

from fastapi import APIRouter, Depends

from app.api.deps import get_services
from app.container import Services
from app.schemas.api import EvalCreate, EvalUpdate

router = APIRouter(prefix="/api/evaluation", tags=["evaluation"])


@router.get("")
def list_evaluation(svc: Services = Depends(get_services)):
    return svc.evaluation.list()


@router.post("", status_code=201)
def create_record(rec: EvalCreate, svc: Services = Depends(get_services)):
    return svc.evaluation.create(rec.model_dump())


@router.post("/{rec_id}/run")
def run_record(rec_id: str, svc: Services = Depends(get_services)):
    return svc.evaluation.run(rec_id)


@router.patch("/{rec_id}")
def update_record(rec_id: str, update: EvalUpdate, svc: Services = Depends(get_services)):
    return svc.evaluation.update(rec_id, update.model_dump(exclude_unset=True))


@router.delete("/{rec_id}")
def delete_record(rec_id: str, svc: Services = Depends(get_services)):
    svc.evaluation.delete(rec_id)
    return {"deleted": rec_id}
