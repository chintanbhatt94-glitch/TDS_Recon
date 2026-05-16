"""Import and reconciliation endpoints."""
from typing import List
from uuid import UUID
from fastapi import APIRouter, Depends, File, UploadFile, Form, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.db import get_db
from app.core.config import get_settings
from app.models import AppUser, ImportBatch, TdsEntry, ReconRun, ReconFinding
from app.schemas import ImportBatchOut, TdsEntryOut, ReconRunRequest, ReconRunOut, ReconFindingOut
from app.services.import_service import ImportService, ImportError_
from app.services.recon_engine import ReconciliationEngine

router = APIRouter(tags=["import-recon"])
settings = get_settings()


@router.post("/clients/{client_id}/imports", response_model=ImportBatchOut, status_code=201)
async def upload_tally_file(
    client_id: UUID,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    content = await file.read()
    if len(content) > settings.max_upload_mb * 1024 * 1024:
        raise HTTPException(413, f"File exceeds {settings.max_upload_mb} MB limit")

    svc = ImportService(db, user.firm_id, client_id, user.id)
    try:
        batch = svc.import_file(file.filename, content)
    except ImportError_ as e:
        raise HTTPException(400, str(e))
    return batch


@router.get("/clients/{client_id}/imports", response_model=List[ImportBatchOut])
def list_imports(
    client_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    return (
        db.query(ImportBatch)
        .filter(ImportBatch.client_id == client_id, ImportBatch.firm_id == user.firm_id)
        .order_by(ImportBatch.uploaded_at.desc())
        .limit(50)
        .all()
    )


@router.get("/clients/{client_id}/tds-entries", response_model=List[TdsEntryOut])
def list_tds_entries(
    client_id: UUID,
    fy: str = Query("2025-26"),
    quarter: str | None = Query(None),
    section: str | None = Query(None),
    limit: int = Query(200, le=1000),
    offset: int = 0,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    q = db.query(TdsEntry).filter(
        TdsEntry.client_id == client_id,
        TdsEntry.firm_id == user.firm_id,
        TdsEntry.fy == fy,
    )
    if quarter:
        q = q.filter(TdsEntry.quarter == quarter)
    if section:
        q = q.filter(TdsEntry.section_code == section)
    return q.order_by(TdsEntry.voucher_date.desc()).offset(offset).limit(limit).all()


# ---------- Recon ----------
@router.post("/recon/run", response_model=ReconRunOut)
def run_recon(
    payload: ReconRunRequest,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    engine = ReconciliationEngine(
        db=db, firm_id=user.firm_id, client_id=payload.client_id,
        fy=payload.fy, quarter=payload.quarter, triggered_by=user.id,
    )
    run = engine.run()
    return run


@router.get("/recon/runs/{run_id}", response_model=ReconRunOut)
def get_recon_run(run_id: UUID, db: Session = Depends(get_db),
                  user: AppUser = Depends(get_current_user)):
    run = db.query(ReconRun).filter(ReconRun.id == run_id, ReconRun.firm_id == user.firm_id).first()
    if not run:
        raise HTTPException(404, "Recon run not found")
    return run


@router.get("/recon/runs/{run_id}/findings", response_model=List[ReconFindingOut])
def list_findings(
    run_id: UUID,
    severity: str | None = Query(None),
    only_open: bool = True,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    run = db.query(ReconRun).filter(ReconRun.id == run_id, ReconRun.firm_id == user.firm_id).first()
    if not run:
        raise HTTPException(404, "Recon run not found")

    q = db.query(ReconFinding).filter(ReconFinding.recon_run_id == run_id)
    if severity:
        q = q.filter(ReconFinding.severity == severity)
    if only_open:
        q = q.filter(ReconFinding.is_resolved.is_(False))
    return q.order_by(ReconFinding.severity.desc(), ReconFinding.created_at).all()


@router.post("/recon/findings/{finding_id}/resolve", status_code=204)
def resolve_finding(
    finding_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    from sqlalchemy.sql import func as sqlfunc
    f = db.query(ReconFinding).filter(ReconFinding.id == finding_id,
                                       ReconFinding.client_id.in_(
                                           db.query(ReconFinding.client_id)
                                           .filter(ReconFinding.id == finding_id)
                                       )).first()
    if not f:
        raise HTTPException(404, "Finding not found")
    f.is_resolved = True
    f.resolved_by = user.id
    f.resolved_at = sqlfunc.now()
    db.commit()
