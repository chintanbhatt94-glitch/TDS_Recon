"""SQLAlchemy ORM models — mirror schema in alembic/001_init_schema.sql"""
import uuid
from datetime import datetime, date
from sqlalchemy import (
    Column, String, Boolean, DateTime, Date, Integer, BigInteger, Numeric,
    ForeignKey, Text, CHAR, Enum as SAEnum, UniqueConstraint, CheckConstraint
)
from sqlalchemy.dialects.postgresql import UUID, JSONB, CITEXT, INET
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.db import Base


def uid():
    return uuid.uuid4()


# ---------------- Firm & User ----------------
class Firm(Base):
    __tablename__ = "firm"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    name = Column(Text, nullable=False)
    firm_pan = Column(CHAR(10))
    subscription = Column(Text, nullable=False, default="trial")
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    users = relationship("AppUser", back_populates="firm", cascade="all, delete-orphan")
    clients = relationship("Client", back_populates="firm", cascade="all, delete-orphan")


class AppUser(Base):
    __tablename__ = "app_user"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    email = Column(CITEXT, nullable=False, unique=True)
    password_hash = Column(Text, nullable=False)
    full_name = Column(Text, nullable=False)
    role = Column(SAEnum("firm_admin", "manager", "staff", "client_viewer", name="user_role"),
                  nullable=False, default="staff")
    is_active = Column(Boolean, nullable=False, default=True)
    last_login_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())

    firm = relationship("Firm", back_populates="users")


# ---------------- Client ----------------
class Client(Base):
    __tablename__ = "client"
    __table_args__ = (
        UniqueConstraint("firm_id", "tan", name="uq_firm_tan"),
        CheckConstraint("tan ~ '^[A-Z]{4}[0-9]{5}[A-Z]$'", name="chk_tan_format"),
        CheckConstraint("pan ~ '^[A-Z]{5}[0-9]{4}[A-Z]$'", name="chk_pan_format"),
    )
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    name = Column(Text, nullable=False)
    tan = Column(CHAR(10), nullable=False)
    pan = Column(CHAR(10), nullable=False)
    gstin = Column(String(15))
    deductor_type = Column(SAEnum(
        "company", "firm", "individual_huf", "aop_boi",
        "govt_central", "govt_state", "local_authority", "trust",
        name="deductor_type"
    ), nullable=False)
    contact_person = Column(Text)
    email = Column(CITEXT)
    phone = Column(String(15))
    address = Column(Text)
    filing_frequency = Column(SAEnum("quarterly", "monthly", name="filing_frequency"),
                              nullable=False, default="quarterly")
    assigned_staff_id = Column(UUID(as_uuid=True), ForeignKey("app_user.id", ondelete="SET NULL"))
    is_active = Column(Boolean, nullable=False, default=True)
    onboarded_at = Column(Date, nullable=False, server_default=func.current_date())
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    firm = relationship("Firm", back_populates="clients")
    assigned_staff = relationship("AppUser", foreign_keys=[assigned_staff_id])


# ---------------- Section Rule ----------------
class TdsSectionRule(Base):
    __tablename__ = "tds_section_rule"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    fy = Column(String(7), nullable=False)
    section_code = Column(String(10), nullable=False)
    description = Column(Text, nullable=False)
    nature_of_payment = Column(Text, nullable=False)
    rate_with_pan = Column(Numeric(5, 2), nullable=False)
    rate_without_pan = Column(Numeric(5, 2), nullable=False)
    threshold_single = Column(Numeric(15, 2))
    threshold_aggregate = Column(Numeric(15, 2))
    applies_to_individual = Column(Boolean, nullable=False, default=True)
    form_type = Column(String(4), nullable=False)
    effective_from = Column(Date, nullable=False)
    effective_to = Column(Date)
    notes = Column(Text)


# ---------------- Import Batch ----------------
class ImportBatch(Base):
    __tablename__ = "import_batch"
    __table_args__ = (UniqueConstraint("client_id", "file_hash", name="uq_import_file_hash"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    fy = Column(String(7), nullable=False)
    quarter = Column(String(2))
    source = Column(SAEnum("tally_xml", "tally_excel", "tally_csv", "manual", name="import_source"),
                    nullable=False)
    source_filename = Column(Text, nullable=False)
    file_hash = Column(CHAR(64), nullable=False)
    file_size_bytes = Column(BigInteger, nullable=False)
    status = Column(SAEnum("pending", "parsing", "parsed", "failed", "committed", name="import_status"),
                    nullable=False, default="pending")
    rows_total = Column(Integer, default=0)
    rows_imported = Column(Integer, default=0)
    rows_failed = Column(Integer, default=0)
    error_log = Column(JSONB)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("app_user.id"), nullable=False)
    uploaded_at = Column(DateTime(timezone=True), server_default=func.now())
    committed_at = Column(DateTime(timezone=True))


# ---------------- Vendor ----------------
class Vendor(Base):
    __tablename__ = "vendor"
    __table_args__ = (UniqueConstraint("client_id", "tally_ledger_name", name="uq_vendor_ledger"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    tally_ledger_name = Column(Text, nullable=False)
    legal_name = Column(Text)
    pan = Column(CHAR(10))
    pan_status = Column(String(20))
    is_company = Column(Boolean)
    is_resident = Column(Boolean, nullable=False, default=True)
    address = Column(Text)
    email = Column(CITEXT)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- TDS Entry ----------------
class TdsEntry(Base):
    __tablename__ = "tds_entry"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    import_batch_id = Column(UUID(as_uuid=True), ForeignKey("import_batch.id", ondelete="SET NULL"))
    vendor_id = Column(UUID(as_uuid=True), ForeignKey("vendor.id", ondelete="SET NULL"))
    fy = Column(String(7), nullable=False)
    quarter = Column(String(2), nullable=False)

    voucher_type = Column(Text)
    voucher_no = Column(Text)
    voucher_date = Column(Date, nullable=False)
    narration = Column(Text)

    section_code = Column(String(10), nullable=False)
    nature_of_payment = Column(Text)
    gross_amount = Column(Numeric(15, 2), nullable=False)
    deductible_amount = Column(Numeric(15, 2), nullable=False)
    rate_applied = Column(Numeric(5, 2), nullable=False)
    tds_deducted = Column(Numeric(15, 2), nullable=False)
    deduction_date = Column(Date, nullable=False)
    payment_date = Column(Date)
    challan_id = Column(UUID(as_uuid=True), ForeignKey("challan.id", ondelete="SET NULL"))

    vendor_pan_snapshot = Column(CHAR(10))
    vendor_name_snapshot = Column(Text)

    is_corrected = Column(Boolean, nullable=False, default=False)
    parent_entry_id = Column(UUID(as_uuid=True), ForeignKey("tds_entry.id"))
    return_id = Column(UUID(as_uuid=True), ForeignKey("tds_return.id", ondelete="SET NULL"))

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())

    vendor = relationship("Vendor", foreign_keys=[vendor_id])
    challan = relationship("Challan", foreign_keys=[challan_id])


# ---------------- Challan ----------------
class Challan(Base):
    __tablename__ = "challan"
    __table_args__ = (UniqueConstraint("client_id", "bsr_code", "challan_date",
                                       "challan_serial_no", name="uq_challan_cin"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    fy = Column(String(7), nullable=False)
    bsr_code = Column(CHAR(7), nullable=False)
    challan_date = Column(Date, nullable=False)
    challan_serial_no = Column(String(20), nullable=False)
    cin = Column(String(30))
    section_code = Column(String(10))
    tds_amount = Column(Numeric(15, 2), nullable=False, default=0)
    surcharge = Column(Numeric(15, 2), nullable=False, default=0)
    cess = Column(Numeric(15, 2), nullable=False, default=0)
    interest_amount = Column(Numeric(15, 2), nullable=False, default=0)
    late_fee_234e = Column(Numeric(15, 2), nullable=False, default=0)
    penalty = Column(Numeric(15, 2), nullable=False, default=0)
    total_amount = Column(Numeric(15, 2), nullable=False)
    oltas_verified = Column(Boolean, nullable=False, default=False)
    oltas_verified_at = Column(DateTime(timezone=True))
    assessment_year = Column(String(7), nullable=False)
    minor_head = Column(String(10))
    remarks = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- TDS Return ----------------
class TdsReturn(Base):
    __tablename__ = "tds_return"
    __table_args__ = (UniqueConstraint("client_id", "fy", "quarter", "form_type",
                                       name="uq_return_unique"),)
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    fy = Column(String(7), nullable=False)
    quarter = Column(String(2), nullable=False)
    form_type = Column(SAEnum("24Q", "26Q", "27Q", "27EQ", name="form_type"), nullable=False)
    status = Column(SAEnum("not_started", "in_progress", "fvu_error", "filed",
                           "accepted", "correction_pending", "demand_notice",
                           name="return_status"), nullable=False, default="not_started")
    due_date = Column(Date, nullable=False)
    filed_date = Column(Date)
    token_number = Column(String(30))
    acknowledgement_no = Column(String(30))
    fvu_version = Column(String(10))
    fvu_validated_at = Column(DateTime(timezone=True))
    fvu_errors = Column(JSONB)
    correction_count = Column(Integer, nullable=False, default=0)
    last_correction_at = Column(DateTime(timezone=True))
    demand_amount = Column(Numeric(15, 2))
    notice_ref = Column(Text)
    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())


# ---------------- Recon ----------------
class ReconRun(Base):
    __tablename__ = "recon_run"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    firm_id = Column(UUID(as_uuid=True), ForeignKey("firm.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    fy = Column(String(7), nullable=False)
    quarter = Column(String(2))
    triggered_by = Column(UUID(as_uuid=True), ForeignKey("app_user.id"))
    started_at = Column(DateTime(timezone=True), server_default=func.now())
    completed_at = Column(DateTime(timezone=True))
    entries_checked = Column(Integer, default=0)
    findings_count = Column(Integer, default=0)
    summary = Column(JSONB)


class ReconFinding(Base):
    __tablename__ = "recon_finding"
    id = Column(UUID(as_uuid=True), primary_key=True, default=uid)
    recon_run_id = Column(UUID(as_uuid=True), ForeignKey("recon_run.id", ondelete="CASCADE"), nullable=False)
    client_id = Column(UUID(as_uuid=True), ForeignKey("client.id", ondelete="CASCADE"), nullable=False)
    tds_entry_id = Column(UUID(as_uuid=True), ForeignKey("tds_entry.id", ondelete="CASCADE"))
    challan_id = Column(UUID(as_uuid=True), ForeignKey("challan.id", ondelete="SET NULL"))
    finding_code = Column(String(40), nullable=False)
    severity = Column(SAEnum("info", "warning", "error", "critical", name="recon_severity"),
                      nullable=False)
    title = Column(Text, nullable=False)
    detail = Column(Text)
    suggested_fix = Column(Text)
    metadata_json = Column("metadata", JSONB)
    is_resolved = Column(Boolean, nullable=False, default=False)
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("app_user.id"))
    resolved_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now())


class AuditLog(Base):
    __tablename__ = "audit_log"
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    firm_id = Column(UUID(as_uuid=True))
    user_id = Column(UUID(as_uuid=True), ForeignKey("app_user.id"))
    entity_type = Column(String(40), nullable=False)
    entity_id = Column(UUID(as_uuid=True))
    action = Column(String(20), nullable=False)
    before_state = Column(JSONB)
    after_state = Column(JSONB)
    ip_address = Column(INET)
    user_agent = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
