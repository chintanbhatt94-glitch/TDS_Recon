# DEMO Deployment Guide — Vercel + Render (₹0 / Free)

Get your TDS Recon Platform live on a public URL in **~30 minutes**, with zero cost.

## What you'll get

- ✅ Frontend at `https://tds-recon-<yourname>.vercel.app`
- ✅ Backend API at `https://tds-recon-api.onrender.com`
- ✅ PostgreSQL database (1 GB, free tier)
- ✅ Auto-deploys on every Git push

**One trade-off you must know:** Render free-tier API sleeps after 15 min of no traffic. First request after sleep takes ~30 sec to wake. **Before your demo, open the URL 1 min early to wake it.**

---

## Prerequisites (5 min)

You need free accounts on:

1. **GitHub** → https://github.com/signup
2. **Render** → https://render.com (sign up with GitHub)
3. **Vercel** → https://vercel.com (sign up with GitHub)

Plus on your laptop: **Git** installed. Test: open terminal, run `git --version`.

---

## Step 1 — Push code to GitHub (5 min)

1. Unzip `tds_recon_phase1.zip` to a folder, e.g. `~/projects/tds_recon`.

2. Open a terminal in that folder and run:
   ```bash
   git init
   git add .
   git commit -m "Phase 1: TDS Recon platform"
   ```

3. Create a new **public** repo on GitHub (call it `tds-recon`). **Do not** initialize with README — the folder already has one.

4. Copy the "push existing repo" commands GitHub shows you and run them:
   ```bash
   git remote add origin https://github.com/<your-username>/tds-recon.git
   git branch -M main
   git push -u origin main
   ```

You should now see all files on GitHub.

---

## Step 2 — Deploy backend + database to Render (10 min)

1. Go to https://dashboard.render.com → **New** → **Blueprint**.

2. Click **Connect a repository** → pick your `tds-recon` repo.

3. Render auto-detects `render.yaml` and shows:
   - Service: `tds-recon-api` (Web Service, Free)
   - Database: `tds-recon-db` (PostgreSQL, Free)

4. Click **Apply**.

5. Wait ~5 min for build + first deploy. Watch the logs — you should see:
   ```
   Running 2 migration(s) from /opt/render/project/src/backend/alembic
     → 001_init_schema.sql
     → 002_seed_section_rules.sql
   ✅ Migrations complete
   Uvicorn running on http://0.0.0.0:10000
   ```

6. When status turns **Live**, copy the URL — looks like `https://tds-recon-api.onrender.com`.

7. **Verify**: open `https://<your-api-url>/health` in a browser. Should show `{"status":"ok","fy":"2025-26"}`.

8. **Also verify** `https://<your-api-url>/docs` — full FastAPI Swagger UI.

---

## Step 3 — Deploy frontend to Vercel (5 min)

1. Go to https://vercel.com/new → **Import** your `tds-recon` repo.

2. On the configuration screen:
   - **Framework Preset**: Vite (auto-detected)
   - **Root Directory**: click **Edit** → select `frontend`
   - **Build Command**: `npm run build` (auto)
   - **Output Directory**: `dist` (auto)

3. Expand **Environment Variables** and add:
   ```
   Name:  VITE_API_BASE
   Value: https://tds-recon-api.onrender.com/api/v1
   ```
   *(use YOUR Render API URL from Step 2, with `/api/v1` appended)*

4. Click **Deploy**. Wait ~2 min.

5. When done, Vercel gives you a URL like `https://tds-recon-xyz.vercel.app`. **Copy this.**

---

## Step 4 — Tell the API to trust your Vercel domain (2 min)

1. Back on Render dashboard → click `tds-recon-api` → **Environment** tab.

2. Find `CORS_ORIGINS` → **Edit** → set value to your Vercel URL:
   ```
   https://tds-recon-xyz.vercel.app
   ```
   *(no trailing slash, no `/api/v1`)*

3. Click **Save changes**. Render auto-restarts the service (~30 sec).

---

## Step 5 — Create your first user & log in (3 min)

API has no UI for firm registration in Phase 1 — use the FastAPI docs page.

1. Open `https://<your-api-url>/docs`.

2. Find **POST /api/v1/auth/register-firm** → **Try it out**.

3. Paste this request body:
   ```json
   {
     "firm_name": "Demo CA & Associates",
     "admin_email": "demo@tdsrecon.in",
     "admin_password": "Demo@1234",
     "admin_name": "CA Demo User"
   }
   ```

4. Click **Execute**. Status should be `200 OK`.

5. Now open your **Vercel URL** → log in with `demo@tdsrecon.in` / `Demo@1234`.

🎉 **You're live.**

---

## Demo day playbook (5-minute script)

**Before the demo (do this 2 min early):**
1. Open `https://<your-api-url>/health` → wait for `{"status":"ok"}` to confirm Render woke up.
2. Open Vercel URL in a fresh incognito window → log in.

**During the demo:**

| Time | Click | Talk about |
|---|---|---|
| 0:00 | Login screen | "Multi-tenant SaaS for CA firms managing TDS for multiple clients." |
| 0:30 | Dashboard | "KPI cards: total clients, pending returns, critical findings, total TDS deducted. Heatmap shows compliance status per client per quarter." |
| 1:30 | Clients → + New client | Add a sample: TAN `MUMC12345A`, PAN `AABCT1234C`, type Company. |
| 2:30 | Open client → Import Tally | Drop your sample Tally XML/Excel. Watch entries appear in AG Grid. |
| 3:30 | Run reconciliation | Select FY 2025-26 → run. Show findings: PAN missing, short deduction, late payment interest. |
| 4:30 | Wrap | "Phase 1 covers Modules 1, 2, 3, 6, 7. Roadmap covers returns filing, FVU error handling, AI anomaly detection, WhatsApp reminders." |

---

## Troubleshooting

**API URL returns "This service is currently sleeping"**
Free tier behavior. Refresh after 30 sec. To avoid during demo, hit it 1 min before.

**Frontend shows "Network Error" on login**
1. Check Vercel env var `VITE_API_BASE` — must end in `/api/v1`.
2. Check Render env var `CORS_ORIGINS` — must match exact Vercel URL.
3. Open browser DevTools → Network tab → look at the failing request URL.

**Render build fails on `psycopg2-binary`**
Already pinned to `2.9.9` in requirements.txt — should work. If not, check `PYTHON_VERSION` env var is `3.11.9`.

**Migration script fails: "permission denied for schema public"**
Render free Postgres sometimes has this — go to Render → database → **Connect** → run the SQL files manually via `psql` once. After that, deploys work.

**Frontend builds but pages 404 on refresh**
The `vercel.json` SPA rewrite handles this. If it doesn't, redeploy on Vercel.

**Demo data — want a pre-loaded sample?**
Ask in next turn — I can generate a sample Tally XML with 20 transactions covering all section codes (194C, 194J, 194H, etc.) so the recon engine produces a good mix of findings for the demo.

---

## When the demo is over

**Keep it running**: ₹0 cost forever. Just leave it.

**Shut it down**: Render → service → **Suspend**. Vercel → project → **Settings** → **Delete**.

**Wake-up trick** (to avoid the 30-sec cold start permanently): use a free uptime monitor like https://uptimerobot.com (50 monitors free) to ping `/health` every 5 min. Service never sleeps.

---

## What this demo proves to evaluators

✅ Full-stack production architecture (not a prototype)
✅ Real Indian tax compliance domain logic (FY 2025-26 rates, 206AA, 201(1A))
✅ Multi-tenant SaaS with RBAC
✅ Deployed on industry-standard PaaS
✅ Idempotent file ingestion with hash dedup
✅ Reconciliation engine producing actionable findings

For project rubrics that score "scope", "technical depth", and "deployment", this hits all three.
