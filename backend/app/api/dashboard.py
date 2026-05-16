"""Multi-client dashboard aggregator."""
from datetime import datetime
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from sqlalchemy import func, and_

from app.api.deps import get_current_user
from app.core.db import get_db
from app.core.config import get_settings
from app.models import AppUser, Client, TdsEntry, Challan, TdsReturn, ReconFinding
from app.schemas import DashboardResponse, DashboardKpi, DashboardClientRow

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
settings = get_settings()


@router.get("", response_model=DashboardResponse)
def get_dashboard(
    fy: str = Query(default=None),
    db: Session = Depends(get_db),
    user: AppUser = Depends(get_current_user),
):
    fy = fy or settings.current_fy

    # Restrict to staff's clients if non-admin
    client_q = db.query(Client).filter(Client.firm_id == user.firm_id, Client.is_active.is_(True))
    if user.role == "staff":
        client_q = client_q.filter(Client.assigned_staff_id == user.id)
    clients = client_q.all()
    client_ids = [c.id for c in clients]

    # KPIs ---------------------------------------------------------------
    total_clients = len(clients)
    active_clients = total_clients   # already filtered

    pending_statuses = ("not_started", "in_progress", "fvu_error", "correction_pending")
    pending_returns_this_quarter = (
        db.query(func.count(TdsReturn.id))
        .filter(TdsReturn.client_id.in_(client_ids),
                TdsReturn.fy == fy,
                TdsReturn.status.in_(pending_statuses))
        .scalar() or 0
    )

    open_critical = (
        db.query(func.count(ReconFinding.id))
        .filter(ReconFinding.client_id.in_(client_ids),
                ReconFinding.severity == "critical",
                ReconFinding.is_resolved.is_(False))
        .scalar() or 0
    )

    total_tds_deducted = (
        db.query(func.coalesce(func.sum(TdsEntry.tds_deducted), 0))
        .filter(TdsEntry.client_id.in_(client_ids), TdsEntry.fy == fy)
        .scalar() or Decimal("0")
    )

    total_challan = (
        db.query(func.coalesce(func.sum(Challan.tds_amount), 0))
        .filter(Challan.client_id.in_(client_ids), Challan.fy == fy)
        .scalar() or Decimal("0")
    )

    kpi = DashboardKpi(
        total_clients=total_clients,
        active_clients=active_clients,
        pending_returns_this_quarter=pending_returns_this_quarter,
        open_critical_findings=open_critical,
        total_tds_deducted_fy=Decimal(total_tds_deducted),
        total_challans_deposited_fy=Decimal(total_challan),
        unutilized_challan_balance=Decimal(total_challan) - Decimal(total_tds_deducted),
    )

    # Per-client heatmap row --------------------------------------------
    # Returns indexed by (client_id, quarter)
    return_rows = (
        db.query(TdsReturn.client_id, TdsReturn.quarter, TdsReturn.status)
        .filter(TdsReturn.client_id.in_(client_ids), TdsReturn.fy == fy)
        .all()
    )
    return_map = {}
    for cid, qtr, st in return_rows:
        return_map.setdefault(cid, {})[qtr] = st

    findings_map = dict(
        db.query(ReconFinding.client_id, func.count(ReconFinding.id))
        .filter(ReconFinding.client_id.in_(client_ids),
                ReconFinding.is_resolved.is_(False))
        .group_by(ReconFinding.client_id)
        .all()
    )

    rows = []
    for c in clients:
        statuses = return_map.get(c.id, {})
        of = findings_map.get(c.id, 0)
        pending_for_score = sum(1 for q in ("Q1", "Q2", "Q3", "Q4")
                                if statuses.get(q, "not_started") in pending_statuses)
        score = max(0, 100 - (10 * pending_for_score) - (5 * min(of, 20)))
        rows.append(DashboardClientRow(
            client_id=c.id,
            client_name=c.name,
            tan=c.tan,
            q1_status=statuses.get("Q1", "not_started"),
            q2_status=statuses.get("Q2", "not_started"),
            q3_status=statuses.get("Q3", "not_started"),
            q4_status=statuses.get("Q4", "not_started"),
            open_findings=of,
            compliance_score=score,
        ))

    rows.sort(key=lambda r: (r.compliance_score, -r.open_findings))

    return DashboardResponse(kpi=kpi, clients=rows, generated_at=datetime.utcnow())
