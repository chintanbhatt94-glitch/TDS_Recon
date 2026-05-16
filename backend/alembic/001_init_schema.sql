-- ============================================================================
-- TDS Reconciliation Platform — Core Schema (FY 2025-26)
-- PostgreSQL 15+
-- ============================================================================

CREATE EXTENSION IF NOT EXISTS "pgcrypto";
CREATE EXTENSION IF NOT EXISTS "citext";

-- ---------------------------------------------------------------------------
-- Tenancy & Auth
-- ---------------------------------------------------------------------------
CREATE TABLE firm (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,
    firm_pan        CHAR(10),
    subscription    TEXT NOT NULL DEFAULT 'trial',  -- trial|standard|pro
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TYPE user_role AS ENUM ('firm_admin', 'manager', 'staff', 'client_viewer');

CREATE TABLE app_user (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id         UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    email           CITEXT NOT NULL UNIQUE,
    password_hash   TEXT NOT NULL,
    full_name       TEXT NOT NULL,
    role            user_role NOT NULL DEFAULT 'staff',
    is_active       BOOLEAN NOT NULL DEFAULT true,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_user_firm ON app_user(firm_id);

-- ---------------------------------------------------------------------------
-- Client Master (Module 1)
-- ---------------------------------------------------------------------------
CREATE TYPE deductor_type AS ENUM (
    'company', 'firm', 'individual_huf', 'aop_boi',
    'govt_central', 'govt_state', 'local_authority', 'trust'
);

CREATE TYPE filing_frequency AS ENUM ('quarterly', 'monthly');

CREATE TABLE client (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id             UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    name                TEXT NOT NULL,
    tan                 CHAR(10) NOT NULL,
    pan                 CHAR(10) NOT NULL,
    gstin               VARCHAR(15),
    deductor_type       deductor_type NOT NULL,
    contact_person      TEXT,
    email               CITEXT,
    phone               VARCHAR(15),
    address             TEXT,
    filing_frequency    filing_frequency NOT NULL DEFAULT 'quarterly',
    assigned_staff_id   UUID REFERENCES app_user(id) ON DELETE SET NULL,
    is_active           BOOLEAN NOT NULL DEFAULT true,
    onboarded_at        DATE NOT NULL DEFAULT CURRENT_DATE,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (firm_id, tan)
);
CREATE INDEX idx_client_firm ON client(firm_id) WHERE is_active = true;
CREATE INDEX idx_client_staff ON client(assigned_staff_id);

-- TAN format check: 4 letters + 5 digits + 1 letter
ALTER TABLE client ADD CONSTRAINT chk_tan_format
    CHECK (tan ~ '^[A-Z]{4}[0-9]{5}[A-Z]$');
ALTER TABLE client ADD CONSTRAINT chk_pan_format
    CHECK (pan ~ '^[A-Z]{5}[0-9]{4}[A-Z]$');

-- ---------------------------------------------------------------------------
-- TDS Section Rules (FY 2025-26 — data-driven, not hardcoded)
-- ---------------------------------------------------------------------------
CREATE TABLE tds_section_rule (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    fy                      VARCHAR(7) NOT NULL,         -- '2025-26'
    section_code            VARCHAR(10) NOT NULL,        -- '194C', '194J', '192' etc.
    description             TEXT NOT NULL,
    nature_of_payment       TEXT NOT NULL,
    rate_with_pan           NUMERIC(5,2) NOT NULL,       -- e.g. 1.00, 2.00, 10.00
    rate_without_pan        NUMERIC(5,2) NOT NULL,       -- typically 20%
    threshold_single        NUMERIC(15,2),               -- single payment threshold
    threshold_aggregate     NUMERIC(15,2),               -- aggregate annual threshold
    applies_to_individual   BOOLEAN NOT NULL DEFAULT true,
    form_type               VARCHAR(4) NOT NULL,         -- '24Q','26Q','27Q','27EQ'
    effective_from          DATE NOT NULL,
    effective_to            DATE,
    notes                   TEXT,
    UNIQUE (fy, section_code, effective_from)
);
CREATE INDEX idx_section_rule_fy ON tds_section_rule(fy, section_code);

-- ---------------------------------------------------------------------------
-- Tally Import Batches (Module 2)
-- ---------------------------------------------------------------------------
CREATE TYPE import_source AS ENUM ('tally_xml', 'tally_excel', 'tally_csv', 'manual');
CREATE TYPE import_status AS ENUM ('pending', 'parsing', 'parsed', 'failed', 'committed');

CREATE TABLE import_batch (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id             UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    client_id           UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    fy                  VARCHAR(7) NOT NULL,
    quarter             VARCHAR(2),                -- Q1..Q4 or NULL for full-year
    source              import_source NOT NULL,
    source_filename     TEXT NOT NULL,
    file_hash           CHAR(64) NOT NULL,         -- sha256 for idempotency
    file_size_bytes     BIGINT NOT NULL,
    status              import_status NOT NULL DEFAULT 'pending',
    rows_total          INT DEFAULT 0,
    rows_imported       INT DEFAULT 0,
    rows_failed         INT DEFAULT 0,
    error_log           JSONB,
    uploaded_by         UUID NOT NULL REFERENCES app_user(id),
    uploaded_at         TIMESTAMPTZ NOT NULL DEFAULT now(),
    committed_at        TIMESTAMPTZ,
    UNIQUE (client_id, file_hash)                  -- idempotent uploads
);
CREATE INDEX idx_import_client ON import_batch(client_id, fy, quarter);

-- ---------------------------------------------------------------------------
-- Vendor / Party Ledger (Tally extract, deduplicated per client)
-- ---------------------------------------------------------------------------
CREATE TABLE vendor (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    client_id           UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    tally_ledger_name   TEXT NOT NULL,
    legal_name          TEXT,
    pan                 CHAR(10),
    pan_status          VARCHAR(20),               -- valid|invalid|inoperative|not_provided
    is_company          BOOLEAN,
    is_resident         BOOLEAN NOT NULL DEFAULT true,
    address             TEXT,
    email               CITEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (client_id, tally_ledger_name)
);
CREATE INDEX idx_vendor_client_pan ON vendor(client_id, pan);

-- ---------------------------------------------------------------------------
-- TDS Entry — one row per deduction event
-- ---------------------------------------------------------------------------
CREATE TABLE tds_entry (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id                 UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    client_id               UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    import_batch_id         UUID REFERENCES import_batch(id) ON DELETE SET NULL,
    vendor_id               UUID REFERENCES vendor(id) ON DELETE SET NULL,
    fy                      VARCHAR(7) NOT NULL,
    quarter                 VARCHAR(2) NOT NULL,

    -- Source document
    voucher_type            TEXT,                  -- Journal/Payment/Purchase etc
    voucher_no              TEXT,
    voucher_date            DATE NOT NULL,
    narration               TEXT,

    -- Tax computation
    section_code            VARCHAR(10) NOT NULL,
    nature_of_payment       TEXT,
    gross_amount            NUMERIC(15,2) NOT NULL,
    deductible_amount       NUMERIC(15,2) NOT NULL,
    rate_applied            NUMERIC(5,2) NOT NULL,
    tds_deducted            NUMERIC(15,2) NOT NULL,
    deduction_date          DATE NOT NULL,
    payment_date            DATE,                  -- date TDS paid to govt
    challan_id              UUID,                  -- FK added below after challan table

    -- Vendor snapshot (denormalised, frozen at deduction time)
    vendor_pan_snapshot     CHAR(10),
    vendor_name_snapshot    TEXT,

    -- Lifecycle
    is_corrected            BOOLEAN NOT NULL DEFAULT false,
    parent_entry_id         UUID REFERENCES tds_entry(id),
    return_id               UUID,                  -- FK added below
    created_at              TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at              TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_tds_entry_client_q ON tds_entry(client_id, fy, quarter);
CREATE INDEX idx_tds_entry_section ON tds_entry(section_code);
CREATE INDEX idx_tds_entry_vendor ON tds_entry(vendor_id);
CREATE INDEX idx_tds_entry_challan ON tds_entry(challan_id);

-- ---------------------------------------------------------------------------
-- Challan (Module 5)
-- ---------------------------------------------------------------------------
CREATE TABLE challan (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id             UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    client_id           UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    fy                  VARCHAR(7) NOT NULL,
    bsr_code            CHAR(7) NOT NULL,
    challan_date        DATE NOT NULL,
    challan_serial_no   VARCHAR(20) NOT NULL,
    cin                 VARCHAR(30),               -- BSR + date + serial composite
    section_code        VARCHAR(10),               -- minor head where applicable
    tds_amount          NUMERIC(15,2) NOT NULL DEFAULT 0,
    surcharge           NUMERIC(15,2) NOT NULL DEFAULT 0,
    cess                NUMERIC(15,2) NOT NULL DEFAULT 0,
    interest_amount     NUMERIC(15,2) NOT NULL DEFAULT 0,
    late_fee_234e       NUMERIC(15,2) NOT NULL DEFAULT 0,
    penalty             NUMERIC(15,2) NOT NULL DEFAULT 0,
    total_amount        NUMERIC(15,2) NOT NULL,
    oltas_verified      BOOLEAN NOT NULL DEFAULT false,
    oltas_verified_at   TIMESTAMPTZ,
    assessment_year     VARCHAR(7) NOT NULL,       -- '2026-27' for FY 2025-26
    minor_head          VARCHAR(10),               -- '200' regular, '400' demand
    remarks             TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (client_id, bsr_code, challan_date, challan_serial_no)
);
CREATE INDEX idx_challan_client_fy ON challan(client_id, fy);

ALTER TABLE tds_entry
    ADD CONSTRAINT fk_tds_entry_challan
    FOREIGN KEY (challan_id) REFERENCES challan(id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------------
-- Quarterly Return (Module 4)
-- ---------------------------------------------------------------------------
CREATE TYPE return_status AS ENUM (
    'not_started', 'in_progress', 'fvu_error', 'filed',
    'accepted', 'correction_pending', 'demand_notice'
);

CREATE TYPE form_type AS ENUM ('24Q', '26Q', '27Q', '27EQ');

CREATE TABLE tds_return (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id             UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    client_id           UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    fy                  VARCHAR(7) NOT NULL,
    quarter             VARCHAR(2) NOT NULL,
    form_type           form_type NOT NULL,
    status              return_status NOT NULL DEFAULT 'not_started',
    due_date            DATE NOT NULL,
    filed_date          DATE,
    token_number        VARCHAR(30),
    acknowledgement_no  VARCHAR(30),
    fvu_version         VARCHAR(10),
    fvu_validated_at    TIMESTAMPTZ,
    fvu_errors          JSONB,
    correction_count    INT NOT NULL DEFAULT 0,
    last_correction_at  TIMESTAMPTZ,
    demand_amount       NUMERIC(15,2),
    notice_ref          TEXT,
    notes               TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (client_id, fy, quarter, form_type)
);
CREATE INDEX idx_return_status ON tds_return(status, due_date);

ALTER TABLE tds_entry
    ADD CONSTRAINT fk_tds_entry_return
    FOREIGN KEY (return_id) REFERENCES tds_return(id) ON DELETE SET NULL;

-- ---------------------------------------------------------------------------
-- Reconciliation Run + Findings (Module 3 + 6)
-- ---------------------------------------------------------------------------
CREATE TYPE recon_severity AS ENUM ('info', 'warning', 'error', 'critical');

CREATE TABLE recon_run (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    firm_id         UUID NOT NULL REFERENCES firm(id) ON DELETE CASCADE,
    client_id       UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    fy              VARCHAR(7) NOT NULL,
    quarter         VARCHAR(2),
    triggered_by    UUID REFERENCES app_user(id),
    started_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at    TIMESTAMPTZ,
    entries_checked INT DEFAULT 0,
    findings_count  INT DEFAULT 0,
    summary         JSONB
);
CREATE INDEX idx_recon_client ON recon_run(client_id, started_at DESC);

CREATE TABLE recon_finding (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    recon_run_id    UUID NOT NULL REFERENCES recon_run(id) ON DELETE CASCADE,
    client_id       UUID NOT NULL REFERENCES client(id) ON DELETE CASCADE,
    tds_entry_id    UUID REFERENCES tds_entry(id) ON DELETE CASCADE,
    challan_id      UUID REFERENCES challan(id) ON DELETE SET NULL,
    finding_code    VARCHAR(40) NOT NULL,          -- e.g. PAN_INVALID, SHORT_DEDUCTION
    severity        recon_severity NOT NULL,
    title           TEXT NOT NULL,
    detail          TEXT,
    suggested_fix   TEXT,
    metadata        JSONB,
    is_resolved     BOOLEAN NOT NULL DEFAULT false,
    resolved_by     UUID REFERENCES app_user(id),
    resolved_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_finding_code ON recon_finding(finding_code, is_resolved);
CREATE INDEX idx_finding_severity ON recon_finding(severity) WHERE is_resolved = false;

-- ---------------------------------------------------------------------------
-- Audit Trail (Module 10)
-- ---------------------------------------------------------------------------
CREATE TABLE audit_log (
    id              BIGSERIAL PRIMARY KEY,
    firm_id         UUID,
    user_id         UUID REFERENCES app_user(id),
    entity_type     VARCHAR(40) NOT NULL,
    entity_id       UUID,
    action          VARCHAR(20) NOT NULL,         -- create|update|delete|login|export
    before_state    JSONB,
    after_state     JSONB,
    ip_address      INET,
    user_agent      TEXT,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX idx_audit_entity ON audit_log(entity_type, entity_id);
CREATE INDEX idx_audit_user_time ON audit_log(user_id, created_at DESC);

-- ---------------------------------------------------------------------------
-- Trigger to keep updated_at fresh
-- ---------------------------------------------------------------------------
CREATE OR REPLACE FUNCTION touch_updated_at()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = now();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER trg_client_updated BEFORE UPDATE ON client
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_tds_entry_updated BEFORE UPDATE ON tds_entry
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
CREATE TRIGGER trg_return_updated BEFORE UPDATE ON tds_return
    FOR EACH ROW EXECUTE FUNCTION touch_updated_at();
