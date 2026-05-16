# TDS Quarterly Return Reconciliation & Compliance Management System

A multi-tenant SaaS platform for Chartered Accountant firms to manage TDS compliance across multiple clients for **FY 2025-26** and beyond.

This repository contains **Phase 1 (MVP)**. Roadmap for Phases 2-6 is at the bottom.

---

## What Phase 1 delivers

| Module | Status | Notes |
|---|---|---|
| 1. Client Master | ✅ | TAN/PAN validation, deductor type, soft delete, RBAC scoping |
| 2. Tally Import Engine | ✅ | Tally Prime XML, Excel (`.xlsx`/`.xls`), CSV |
| 3. TDS Reconciliation Engine | ✅ | Section/rate/threshold/PAN/206AA/challan/interest checks |
| 4. Quarterly Return Tracker | 🟡 | Schema + APIs ready, UI in Phase 2 |
| 5. Challan Management | 🟡 | Schema + recon checks ready, UI in Phase 2 |
| 6. Error Detection | ✅ | 14+ checks; smart suggestions in Phase 3 |
| 7. Dashboard | ✅ | KPI cards + per-client quarter heatmap |
| 8. Automation | ⏳ | Celery wired, jobs in Phase 4 |
| 9. Database Design | ✅ | PostgreSQL with multi-tenant `firm_id` + RLS-ready |
| 10. Security | ✅ | JWT, bcrypt, role-based access, audit log table |

---

## Architecture

```
┌──────────────────────┐         ┌──────────────────────┐
│  React + Vite + TW   │  HTTPS  │   FastAPI (Python)   │
│  AG Grid / Recharts  │ ──────► │   JWT auth, REST     │
└──────────────────────┘         └──────────┬───────────┘
                                            │
                          ┌─────────────────┼──────────────────┐
                          ▼                 ▼                  ▼
                  ┌──────────────┐  ┌──────────────┐   ┌──────────────┐
                  │ PostgreSQL15 │  │  Redis (cache│   │ Celery worker│
                  │ multi-tenant │  │  + broker)   │   │ (Phase 4+)   │
                  └──────────────┘  └──────────────┘   └──────────────┘
```

Detailed design in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

---

## Quick start (Docker)

```bash
cd docker
docker compose up --build
```

This boots:
- **PostgreSQL** at `localhost:5432` (auto-loads schema + FY 2025-26 section rules)
- **Redis** at `localhost:6379`
- **API** at `http://localhost:8000` (docs at `/docs`)

Then run the frontend separately:

```bash
cd frontend
npm install
npm run dev   # http://localhost:5173
```

---

## First-run walkthrough

1. Open `http://localhost:5173` → redirected to `/login`.
2. Register your firm via API (one-time):
   ```bash
   curl -X POST http://localhost:8000/api/v1/auth/register-firm \
     -H "Content-Type: application/json" \
     -d '{
       "firm_name": "ABC & Associates",
       "admin_email": "admin@abcca.in",
       "admin_password": "Strong@Pass123",
       "admin_name": "CA Rakesh Shah"
     }'
   ```
3. Log in with those credentials.
4. **Clients** → **+ New client** → fill TAN/PAN/deductor type.
5. Click into the client → **Import Tally export** (`.xml`/`.xlsx`/`.csv`).
6. Pick FY/quarter → **Run reconciliation** → review findings.
7. **Dashboard** shows quarter heatmap and firm-wide KPIs.

---

## Folder structure

```
tds_recon/
├── backend/
│   ├── alembic/
│   │   ├── 001_init_schema.sql        # Full Postgres schema
│   │   └── 002_seed_section_rules.sql # FY 2025-26 TDS rates
│   ├── app/
│   │   ├── api/        # Auth, clients, imports, dashboard
│   │   ├── core/       # Config, DB, security
│   │   ├── models/     # SQLAlchemy ORM
│   │   ├── parsers/    # Tally XML / Excel / CSV
│   │   ├── schemas/    # Pydantic v2
│   │   ├── services/   # Recon engine, FY utils, PAN validator
│   │   └── main.py
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── pages/      # Login, Dashboard, Clients, ClientDetail
│   │   ├── services/   # Axios API client
│   │   ├── App.jsx
│   │   └── main.jsx
│   └── package.json
├── docker/
│   ├── docker-compose.yml
│   └── Dockerfile.api
└── docs/
    └── ARCHITECTURE.md
```

---

## TDS rules currently encoded (FY 2025-26)

Driven by the `tds_section_rule` table — **no rates are hardcoded in Python**. Phase 1 ships:

| Section | Nature | Rate (with PAN) | Threshold | Form |
|---|---|---|---|---|
| 192 | Salary | Slab | — | 24Q |
| 194 | Dividend | 10% | ₹5,000 | 26Q |
| 194A | Interest (non-securities) | 10% | ₹40,000 / ₹50,000 (sr.) | 26Q |
| 194B | Lottery / winnings | 30% | ₹10,000 | 26Q |
| 194C | Contractors | 1% indiv / 2% others | ₹30,000 single / ₹1,00,000 aggregate | 26Q |
| 194D | Insurance commission | 2% | ₹15,000 | 26Q |
| 194H | Commission / brokerage | **2%** (cut from 5% w.e.f. 01-Oct-2024) | ₹15,000 | 26Q |
| 194I | Rent — plant & machinery | 2% | ₹2,40,000 | 26Q |
| 194I | Rent — land/building | 10% | ₹2,40,000 | 26Q |
| 194IB | Rent by individual/HUF | **2%** (cut from 5% w.e.f. 01-Oct-2024) | ₹50,000/month | 26Q |
| 194J | Professional fees | 10% | ₹30,000 | 26Q |
| 194J | Technical services | 2% | ₹30,000 | 26Q |
| 194N | Cash withdrawal | 2% | ₹1 crore | 26Q |
| 194Q | Purchase of goods | 0.1% | ₹50 lakh | 26Q |
| 195 | Payments to non-residents | 20%+ | — | 27Q |

**Sec 206AA** (no PAN) → 20% rate applied automatically.
**Sec 201(1A)** interest: 1%/month (late deduction) + 1.5%/month (late payment).
**Sec 234E** late filing fee: ₹200/day (Phase 2).

---

## Reconciliation findings produced

| Code | Severity | What it catches |
|---|---|---|
| `PAN_MISSING` | critical | Triggers 206AA at 20% |
| `PAN_INVALID_FORMAT` | error | Bad PAN structure |
| `SECTION_MISSING` / `SECTION_UNKNOWN` | error / warning | Cannot apply rate logic |
| `SHORT_DEDUCTION` | error | Deducted < statutory |
| `EXCESS_DEDUCTION` | warning | Deducted > statutory |
| `THRESHOLD_BELOW_LIMIT` | info | Possible TDS not required |
| `TDS_NOT_PAID` | critical | Deducted but no challan link |
| `LATE_PAYMENT_INTEREST` | error | 1.5%/month u/s 201(1A)(ii) |
| `LATE_DEDUCTION_INTEREST` | warning | 1%/month u/s 201(1A)(i) |
| `CHALLAN_OVER_UTILISED` | critical | Utilization > deposit |
| `CHALLAN_UNUTILISED` | info | Free balance available |
| `CHALLAN_WRONG_AY` | error | FY 2025-26 → AY 2026-27 mismatch |
| `DUPLICATE_ENTRY` | warning | Same party/date/amount/section |

---

## Security model

- **JWT** access tokens (8h) + refresh tokens (14d), HS256
- **bcrypt** password hashing (`passlib`)
- **Multi-tenancy**: every business row carries `firm_id`; APIs filter by `current_user.firm_id`
- **RBAC**: `firm_admin` / `manager` / `staff` / `client_viewer`
- Staff role auto-scoped to clients in `client.assigned_user_id`
- Schema has `audit_log` table — populated in Phase 2 via DB triggers
- File uploads capped at 50 MB; SHA-256 hashed for idempotency

For production:
- Replace `SECRET_KEY` env var with a 64-byte random string
- Enable PostgreSQL Row-Level Security (RLS policies already implied by `firm_id` column on every table)
- Front API behind nginx/Caddy with HTTPS
- Move uploads to S3/Azure Blob

---

## Future phases roadmap

| Phase | Scope |
|---|---|
| **2** | Quarterly return tracker UI (24Q/26Q/27Q/27EQ), challan ledger, FVU error import, working papers PDF |
| **3** | Smart correction suggestions, TRACES default file parser, exception reports, bulk Excel export |
| **4** | Celery reminder emails + WhatsApp (via Gupshup/Twilio), staff productivity tracker, bulk recon |
| **5** | AI anomaly detection (vendor pattern, off-rate clusters), correction return workflow, 26AS reconciliation |
| **6** | SaaS hardening: billing (Razorpay), white-label firm subdomains, SSO, mobile app, client portal |

---

## License & disclaimer

Internal project scaffold. Section rates encoded as of **Apr 2025** and reflect the Finance (No. 2) Act, 2024 changes effective 1-Oct-2024 (194H, 194-IB cut from 5% to 2%). **Verify rates with the Income Tax Department before any filing.** This software is not a substitute for professional judgement.
