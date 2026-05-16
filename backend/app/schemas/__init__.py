"""Pydantic v2 schemas for request validation + API responses."""
from __future__ import annotations
import re
from datetime import date, datetime
from decimal import Decimal
from typing import Optional, List, Literal
from uuid import UUID
from pydantic import BaseModel, EmailStr, Field, field_validator, ConfigDict


# ---------- Common ----------
TAN_RE = re.compile(r"^[A-Z]{4}[0-9]{5}[A-Z]$")
PAN_RE = re.compile(r"^[A-Z]{5}[0-9]{4}[A-Z]$")


# ---------- Auth ----------
class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=6, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: "UserOut"


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str
    role: Literal["firm_admin", "manager", "staff", "client_viewer"] = "staff"


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: EmailStr
    full_name: str
    role: str
    firm_id: UUID
    is_active: bool


# ---------- Firm ----------
class FirmCreate(BaseModel):
    name: str
    firm_pan: Optional[str] = None
    admin_email: EmailStr
    admin_password: str = Field(min_length=8)
    admin_full_name: str

    @field_validator("firm_pan")
    @classmethod
    def _pan(cls, v):
        if v and not PAN_RE.match(v):
            raise ValueError("Invalid PAN format")
        return v


# ---------- Client ----------
class ClientCreate(BaseModel):
    name: str
    tan: str
    pan: str
    gstin: Optional[str] = None
    deductor_type: Literal[
        "company", "firm", "individual_huf", "aop_boi",
        "govt_central", "govt_state", "local_authority", "trust"
    ]
    contact_person: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    filing_frequency: Literal["quarterly", "monthly"] = "quarterly"
    assigned_staff_id: Optional[UUID] = None

    @field_validator("tan")
    @classmethod
    def _tan(cls, v):
        v = v.strip().upper()
        if not TAN_RE.match(v):
            raise ValueError("TAN must match 4 letters + 5 digits + 1 letter (e.g. DELH12345A)")
        return v

    @field_validator("pan")
    @classmethod
    def _pan(cls, v):
        v = v.strip().upper()
        if not PAN_RE.match(v):
            raise ValueError("Invalid PAN format (AAAAA1234A)")
        return v


class ClientUpdate(BaseModel):
    name: Optional[str] = None
    contact_person: Optional[str] = None
    email: Optional[EmailStr] = None
    phone: Optional[str] = None
    address: Optional[str] = None
    assigned_staff_id: Optional[UUID] = None
    is_active: Optional[bool] = None


class ClientOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    tan: str
    pan: str
    gstin: Optional[str]
    deductor_type: str
    contact_person: Optional[str]
    email: Optional[str]
    phone: Optional[str]
    filing_frequency: str
    assigned_staff_id: Optional[UUID]
    is_active: bool
    onboarded_at: date


class ClientWithStats(ClientOut):
    open_findings: int = 0
    pending_returns: int = 0
    last_recon_at: Optional[datetime] = None
    compliance_score: int = 0   # 0-100


# ---------- Import ----------
class ImportBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    fy: str
    quarter: Optional[str]
    source: str
    source_filename: str
    status: str
    rows_total: int
    rows_imported: int
    rows_failed: int
    uploaded_at: datetime
    committed_at: Optional[datetime]


# ---------- TDS Entry ----------
class TdsEntryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    fy: str
    quarter: str
    voucher_no: Optional[str]
    voucher_date: date
    section_code: str
    nature_of_payment: Optional[str]
    gross_amount: Decimal
    deductible_amount: Decimal
    rate_applied: Decimal
    tds_deducted: Decimal
    deduction_date: date
    payment_date: Optional[date]
    vendor_pan_snapshot: Optional[str]
    vendor_name_snapshot: Optional[str]


# ---------- Recon ----------
class ReconRunRequest(BaseModel):
    client_id: UUID
    fy: str = "2025-26"
    quarter: Optional[Literal["Q1", "Q2", "Q3", "Q4"]] = None


class ReconFindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    finding_code: str
    severity: str
    title: str
    detail: Optional[str]
    suggested_fix: Optional[str]
    is_resolved: bool
    created_at: datetime


class ReconRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    fy: str
    quarter: Optional[str]
    started_at: datetime
    completed_at: Optional[datetime]
    entries_checked: int
    findings_count: int
    summary: Optional[dict]


# ---------- Dashboard ----------
class DashboardKpi(BaseModel):
    total_clients: int
    active_clients: int
    pending_returns_this_quarter: int
    open_critical_findings: int
    total_tds_deducted_fy: Decimal
    total_challans_deposited_fy: Decimal
    unutilized_challan_balance: Decimal


class DashboardClientRow(BaseModel):
    client_id: UUID
    client_name: str
    tan: str
    q1_status: str
    q2_status: str
    q3_status: str
    q4_status: str
    open_findings: int
    compliance_score: int


class DashboardResponse(BaseModel):
    kpi: DashboardKpi
    clients: List[DashboardClientRow]
    generated_at: datetime
