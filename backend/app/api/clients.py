"""Client master CRUD."""
from typing import List, Optional
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.api.deps import get_current_user, require_role
from app.core.db import get_db
from app.models import AppUser, Client, ReconFinding, TdsReturn
from app.schemas import ClientCreate, ClientUpdate, ClientOut, ClientWithStats

router = APIRouter(prefix="/clients", tags=["clients"])


@router.post("", response_model=ClientOut, status_code=201)
def create_client(
    payload: ClientCreate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role("firm_admin", "manager")),
):
    existing = db.query(Client).filter(
        Client.firm_id == user.firm_id,
        Client.tan == payload.tan,
    ).first()
    if existing:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            f"Client with TAN {payload.tan} already exists in your firm")

    client = Client(firm_id=user.firm_id, **payload.model_dump())
    db.add(client)
    db.commit()
    db.refresh(client)
    return client


@router.get("", response_model=List[ClientWithStats])
def list_clients(
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
    search: Optional[str] = Query(None, description="Search name/TAN/PAN"),
    only_assigned_to_me: bool = False,
    limit: int = Query(100, le=500),
    offset: int = 0,
):
    q = db.query(Client).filter(Client.firm_id == user.firm_id, Client.is_active.is_(True))

    if only_assigned_to_me or user.role == "staff":
        q = q.filter(Client.assigned_staff_id == user.id)

    if search:
        s = f"%{search.upper()}%"
        q = q.filter(
            (func.upper(Client.name).like(s))
            | (Client.tan.like(s))
            | (Client.pan.like(s))
        )

    clients = q.order_by(Client.name).offset(offset).limit(limit).all()

    # Bulk-fetch stats to avoid N+1
    client_ids = [c.id for c in clients]
    findings_map = dict(
        db.query(ReconFinding.client_id, func.count(ReconFinding.id))
        .filter(ReconFinding.client_id.in_(client_ids),
                ReconFinding.is_resolved.is_(False))
        .group_by(ReconFinding.client_id)
        .all()
    )
    pending_returns_map = dict(
        db.query(TdsReturn.client_id, func.count(TdsReturn.id))
        .filter(TdsReturn.client_id.in_(client_ids),
                TdsReturn.status.in_(("not_started", "in_progress", "fvu_error",
                                       "correction_pending")))
        .group_by(TdsReturn.client_id)
        .all()
    )

    result = []
    for c in clients:
        of = findings_map.get(c.id, 0)
        pr = pending_returns_map.get(c.id, 0)
        # Compliance score: 100 minus (10 * pending returns + 5 * open findings), floored at 0
        score = max(0, 100 - (10 * pr) - (5 * min(of, 20)))
        row = ClientWithStats(
            **ClientOut.model_validate(c).model_dump(),
            open_findings=of,
            pending_returns=pr,
            compliance_score=score,
        )
        result.append(row)
    return result


@router.get("/{client_id}", response_model=ClientOut)
def get_client(client_id: UUID, db: Session = Depends(get_db),
               user: AppUser = Depends(get_current_user)):
    c = db.query(Client).filter(Client.id == client_id, Client.firm_id == user.firm_id).first()
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    return c


@router.patch("/{client_id}", response_model=ClientOut)
def update_client(
    client_id: UUID,
    payload: ClientUpdate,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role("firm_admin", "manager")),
):
    c = db.query(Client).filter(Client.id == client_id, Client.firm_id == user.firm_id).first()
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


@router.delete("/{client_id}", status_code=204)
def archive_client(
    client_id: UUID,
    db: Session = Depends(get_db),
    user: AppUser = Depends(require_role("firm_admin")),
):
    """Soft-delete only — TDS records must remain queryable for audit."""
    c = db.query(Client).filter(Client.id == client_id, Client.firm_id == user.firm_id).first()
    if not c:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Client not found")
    c.is_active = False
    db.commit()
