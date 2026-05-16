# TDS Reconciliation & Compliance Platform — Architecture

## System Overview

A multi-tenant SaaS for CA firms to manage TDS quarterly compliance across multiple clients. The system ingests data from Tally Prime (XML/Excel/CSV), reconciles it against challan deposits and return filings, and surfaces exceptions before the quarterly due date.

## High-Level Architecture

```
┌─────────────────┐      ┌──────────────────┐     ┌─────────────────┐
│  React + Vite   │─────▶│  FastAPI (REST)  │────▶│  PostgreSQL 15  │
│  Tailwind +     │  JWT │  + Pydantic v2   │     │  + Audit Trail  │
│  AG Grid        │      │                  │     └─────────────────┘
└─────────────────┘      └────────┬─────────┘
                                  │
                         ┌────────┴─────────┐
                         │  Celery + Redis  │  ← Tally parsing, recon batches,
                         │  Workers         │     email/WhatsApp reminders
                         └──────────────────┘
                                  │
                  ┌───────────────┼────────────────┐
                  ▼               ▼                ▼
          ┌────────────┐  ┌────────────┐  ┌────────────────┐
          │ Tally XML  │  │ Excel/CSV  │  │  TRACES OLTAS  │
          │ Parser     │  │ Importer   │  │  Reconciler    │
          └────────────┘  └────────────┘  └────────────────┘
```

## Multi-Tenant Model

- **Firm** (tenant) → owns **Users** (CA admin, staff) and **Clients**.
- Row-level isolation via `firm_id` foreign key on every business table.
- Postgres RLS policies enforce isolation at the DB layer as defense-in-depth.

## Phased Delivery

| Phase | Scope | Outcome |
|-------|-------|---------|
| **1 (this delivery)** | DB schema, auth, client master, Tally import, basic dashboard, reconciliation core | Working MVP a CA can use to import + view |
| 2 | Quarterly return tracker, challan management, FVU error parsing | Filing lifecycle covered |
| 3 | Error detection engine + smart suggestions, working papers, exception reports | Audit-grade outputs |
| 4 | Reminder automation (email/WhatsApp), staff productivity, compliance score | Firm-wide visibility |
| 5 | AI anomaly detection, TRACES default file parsing, correction return workflow | Defaults automation |
| 6 | SaaS hardening — billing, white-label, SSO, mobile app | Commercial launch |

## Tech Stack (fixed)

- **Backend**: Python 3.11, FastAPI, SQLAlchemy 2.x, Pydantic v2, Alembic, Celery, Pandas, lxml
- **Frontend**: React 18 + Vite, TailwindCSS, AG Grid Community, Recharts, React Query, Zustand
- **Infra**: PostgreSQL 15, Redis 7, Docker Compose (dev) → Kubernetes (prod), S3-compatible storage for source files
- **Auth**: JWT (short-lived) + refresh tokens, bcrypt, optional TOTP 2FA in Phase 6

## Key Design Decisions

1. **Source-of-truth split**: Tally is treated as source for *deductions*, OLTAS/CSI as source for *deposits*, TRACES as source for *consumption*. Recon engine matches across all three.
2. **Append-only entries**: TDS entry rows are immutable once a return is filed; corrections create new rows linked via `parent_entry_id`.
3. **Section rules as data**: TDS sections, rates, thresholds for FY 2025-26 live in a `tds_section_rule` table — not hardcoded — so rate changes don't require deploys.
4. **Idempotent imports**: Every import batch has a hash; re-uploading the same file is a no-op.
