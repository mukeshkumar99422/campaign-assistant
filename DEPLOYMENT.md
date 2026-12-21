# Deployment guide: Render (backend + email worker) and Vercel (frontend)

No Docker. Everything is deployed from one GitHub repository (`campaign-assistant/` with `frontend/`, `backend/`, `emailworker/`).

```
Browser ──► Vercel (frontend, same site)
              │  /api/*  is rewritten (proxied) to the backend, so the login cookie is first-party
              ▼
         Render web service: backend  ──► Render Postgres ◄── Render web service: emailworker
              │  publishes one message per recipient                  ▲
              ▼                                                       │ HTTPS POST /internal/email/send (signed)
          Upstash QStash ─────────────────────────────────────────────┘
              backend ──► AWS Bedrock (Amazon Nova 2 Lite)
```

**Order of work** (each step needs something from the one before):
1. Collect credentials (section 2)  →  2. Push to GitHub (3)  →  3. Prepare the database, init and seed (4)
→ 4. Deploy the worker (5)  →  5. Deploy the backend (6)  →  6. Deploy the frontend (7)  →  7. Finish the loop: set CORS (7.4) and smoke test (8)

All local commands run in **Git Bash**. Python uses `uv`, JavaScript uses `npm`.

---

## 1. Accounts and tools

| Need | Notes |
|---|---|
| GitHub account + `git` | Render and Vercel deploy from the repo |
| Render account | Hosts Postgres, backend, worker |
| Vercel account | Hosts the frontend |
| Upstash account | QStash (the queue) |
| AWS account | Bedrock access to Amazon Nova 2 Lite |
| `uv` (`uv --version`), Python 3.12 (`uv python install 3.12`), Node LTS, `psql` (optional) | Local seeding and checks |

---

## 2. Collect credentials

Keep a scratch file (outside the repo) with these values. Never commit them.

### 2.1 PostgreSQL (Render Postgres)
1. Render Dashboard → **New → PostgreSQL**. Pick a name (`campaign-db`) and a **region** (use the same region for the backend and the worker). Free databases are time-limited, so check Render's current plan limits and use a paid plan for anything you keep.
2. When it is ready, open it and copy the **External Database URL** (for your laptop) and the **Internal Database URL** (for Render services in the same region).
3. **Check the role.** Row Level Security is useless if the role bypasses it, and both services refuse to start in that case:
   ```bash
   psql "<External Database URL>" -c "SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;"
   ```
   If both values are `f`, use that user. If either is `t`, create a dedicated role (run this as the admin user from the same URL):
   ```sql
   CREATE ROLE campaign_app LOGIN PASSWORD 'CHOOSE-A-LONG-RANDOM-PASSWORD'
     NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE;
   GRANT USAGE, CREATE ON SCHEMA public TO campaign_app;
   ```
   Use `campaign_app` in every URL below. It will own the tables, and `FORCE ROW LEVEL SECURITY` (already in `init.sql`) applies to owners too.
4. Build `DATABASE_URL` in the SQLAlchemy form. Take the host, port, database from Render, the role and password from step 3:
   ```
   postgresql+psycopg://USER:PASSWORD@HOST:5432/DBNAME?sslmode=require
   ```
   Render gives `postgres://...` or `postgresql://...`: replace the prefix with `postgresql+psycopg://`. The **external** host name is longer (ends in `.render.com`); the **internal** one is short. Use the external one locally and the internal one on Render. URL-encode special characters in the password (`@` → `%40`).

### 2.2 `JWT_SECRET`
```bash
cd backend && uv run python -c "import secrets; print(secrets.token_urlsafe(48))"
```

### 2.3 AWS Bedrock
1. Pick a region where Amazon Nova 2 Lite is available (default `us-east-1`) → `AWS_REGION`.
2. Bedrock console → **Model access** (or the model catalog): make sure Nova 2 Lite is enabled for your account in that region.
3. Model ID → `BEDROCK_MODEL_ID` (default `us.amazon.nova-2-lite-v1:0`, a US inference profile; the `us.` prefix must match a US region).
4. IAM → **Users → Create user** (no console access) → attach this inline policy (narrow `Resource` later if you want):
   ```json
   { "Version": "2012-10-17",
     "Statement": [{ "Effect": "Allow",
       "Action": ["bedrock:InvokeModel", "bedrock:InvokeModelWithResponseStream"],
       "Resource": "*" }] }
   ```
5. User → **Security credentials → Create access key** → `AWS_ACCESS_KEY_ID` and `AWS_SECRET_ACCESS_KEY`.
6. Test from your laptop (after `cd backend && uv sync`):
   ```bash
   export AWS_ACCESS_KEY_ID=... AWS_SECRET_ACCESS_KEY=...
   uv run python -c "import boto3; c = boto3.client('bedrock-runtime', region_name='us-east-1'); r = c.converse(modelId='us.amazon.nova-2-lite-v1:0', messages=[{'role': 'user', 'content': [{'text': 'Say hi'}]}]); print(r['output']['message']['content'][0]['text'])"
   ```
   Use your own region and model ID. A reply means Bedrock works.

### 2.4 Upstash QStash
Upstash console → **QStash**. Copy `QSTASH_TOKEN`, `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY`. If the console shows a **regional URL** (not the default), copy it into `QSTASH_URL`; otherwise leave `QSTASH_URL` empty.

### 2.5 Other values
- `VITE_GITHUB_URL`: your repository URL (navbar icon).
- `EMAIL_FROM`: `mukeshkumar@gmail.com` (a label only, nothing is sent).
- `WORKER_PUBLIC_URL`: the worker's Render URL. You get it in section 5.

### 2.6 Where each value goes

| Value | Backend (Render) | Worker (Render) | Frontend (Vercel) |
|---|:-:|:-:|:-:|
| `DATABASE_URL` | ✔ | ✔ | |
| `JWT_SECRET`, `COOKIE_SECURE`, `CORS_ORIGINS`, `APP_TIMEZONE` | ✔ | | |
| `AWS_REGION`, `BEDROCK_MODEL_ID`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` | ✔ | | |
| `QSTASH_TOKEN`, `QSTASH_URL` (optional) | ✔ | | |
| `QSTASH_CURRENT_SIGNING_KEY`, `QSTASH_NEXT_SIGNING_KEY`, `EMAIL_FROM` | | ✔ | |
| `WORKER_PUBLIC_URL` (identical, no trailing slash) | ✔ | ✔ | |
| `VITE_API_BASE_URL`, `VITE_GITHUB_URL`, `VITE_APP_NAME` | | | ✔ |

---

## 3. Push the code to GitHub
```bash
cd campaign-assistant
git init && git add . && git commit -m "Campaign Assistant"
git branch -M main
git remote add origin https://github.com/YOUR-USER/campaign-assistant.git
git push -u origin main
```
Before pushing, check:
- `git status` shows no `.env` file (only `.env.example`).
- `backend/uv.lock` and `emailworker/uv.lock` are committed. Render only installs with uv when `uv.lock` is in the service's root directory.
- You edited `frontend/vercel.json` later (section 7.1), or you will do it before the first Vercel deploy.

---

## 4. Initialise and seed the database (from your laptop)

```bash
cd backend && uv sync
cp .env.example .env
```
Edit `backend/.env`: set `DATABASE_URL` (the **external** URL from 2.1) and `JWT_SECRET`. The other values are not needed for these two commands.

1. **Re-date the seed if needed.** `backend/seed/base_data.yaml` has absolute dates (webinars on 2026-12-11 and 2026-12-10). "Last week" is the previous Monday to Sunday in `APP_TIMEZONE`, so on demo day the webinar must fall in that range. Shift all dates with `--shift-days N` (for example `--shift-days 7`), or edit the file.
2. **Change the demo passwords** in the seed file (`ChangeMe123!`) if the site will be public.
3. Run:
   ```bash
   uv run python -m app.scripts.init_db
   uv run python -m app.scripts.seed            # add --shift-days N if needed
   ```
   `init_db` fails loudly if the role is a superuser or has BYPASSRLS. The seed prints, per brand, how many participants are in each group (expected for scenario 1: 7 recipients per brand).
4. Both commands are safe to re-run (an existing brand is skipped).

---

## 5. Deploy the email worker on Render

Dashboard → **New → Web Service** → connect the GitHub repo.

| Field | Value |
|---|---|
| Name | `campaign-worker` (the URL becomes `https://campaign-worker.onrender.com`, unless the name is taken: read the real URL from the service page) |
| Language / Runtime | Python 3 |
| Branch | `main` |
| **Root Directory** | `emailworker` |
| **Build Command** | `uv sync --frozen --no-dev` |
| **Start Command** | `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Region | same as the database |
| Health Check Path | `/health` |
| Instance type | Free works for a demo. See the note in 6.3 |

**Environment variables:**

| Key | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.8` (any released 3.12.x; a fully qualified version is required for this variable) |
| `DATABASE_URL` | internal URL in `postgresql+psycopg://...?sslmode=require` form |
| `QSTASH_CURRENT_SIGNING_KEY` | from 2.4 |
| `QSTASH_NEXT_SIGNING_KEY` | from 2.4 |
| `EMAIL_FROM` | `mukeshkumar@gmail.com` |
| `WORKER_PUBLIC_URL` | the service's own URL, no trailing slash. If you do not know it yet, put a placeholder, create the service, then edit this value and let it redeploy |

The worker verifies every QStash signature against `WORKER_PUBLIC_URL + /internal/email/send`, so the value must match exactly what QStash will call.

**Verify:**
```bash
curl https://campaign-worker.onrender.com/health
# {"status":"ok"}
curl -i -X POST https://campaign-worker.onrender.com/internal/email/send -d '{}'
# 401 {"detail":"invalid_signature"}   <- correct: unsigned requests are rejected
```
In the Render logs you should see no `BYPASSRLS` error at startup.

---

## 6. Deploy the backend on Render

Dashboard → **New → Web Service** → same repo.

### 6.1 Settings

| Field | Value |
|---|---|
| Name | `campaign-api` |
| Runtime | Python 3 |
| **Root Directory** | `backend` |
| **Build Command** | `uv sync --frozen --no-dev` |
| **Start Command** | `uv run uvicorn app.main:app --host 0.0.0.0 --port $PORT` |
| Region | same as the database |
| Health Check Path | `/health` |

### 6.2 Environment variables

| Key | Value |
|---|---|
| `PYTHON_VERSION` | `3.12.8` |
| `DATABASE_URL` | internal URL, `postgresql+psycopg://...?sslmode=require` |
| `APP_TIMEZONE` | `Asia/Kolkata` |
| `JWT_SECRET` | from 2.2 |
| `JWT_EXPIRE_MINUTES` | `480` |
| `COOKIE_SECURE` | `true` |
| `CORS_ORIGINS` | your Vercel URL (set after section 7; use a placeholder for now) |
| `AWS_REGION` | e.g. `us-east-1` |
| `BEDROCK_MODEL_ID` | `us.amazon.nova-2-lite-v1:0` |
| `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` | from 2.3 |
| `QSTASH_TOKEN` | from 2.4 |
| `QSTASH_URL` | only if Upstash gave a regional URL |
| `WORKER_PUBLIC_URL` | the worker's URL from section 5 (identical, no trailing slash) |
| `MAX_RECIPIENTS` `HISTORY_WINDOW` `AGENT_MAX_STEPS` `RECONCILE_INTERVAL_SECONDS` | optional, defaults are 500 / 10 / 6 / 300 |

### 6.3 Notes
- **Reconciler:** it runs as a background task inside the backend. A service that Render spins down (free tier after inactivity) does not run it. For a real deployment use an always-on paid instance for the backend. A free worker is fine for a demo: QStash retries a delivery that failed while the worker was waking up, but a paid instance is more reliable.
- Startup runs the role check. If the logs say the role bypasses RLS, fix the role (2.1) and redeploy.

### 6.4 Verify
```bash
curl https://campaign-api.onrender.com/health          # {"status":"ok"}
curl -i https://campaign-api.onrender.com/auth/me       # 401 UNAUTHENTICATED (correct, not logged in)
```

---

## 7. Deploy the frontend on Vercel

### 7.1 Point the rewrite at your backend
Edit `frontend/vercel.json` and replace the placeholder with your backend URL, then commit and push:
```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "rewrites": [
    { "source": "/api/:path*", "destination": "https://campaign-api.onrender.com/:path*" },
    { "source": "/(.*)", "destination": "/index.html" }
  ]
}
```
- The first rule proxies `/api/...` to the backend and strips the `/api` prefix (the API routes have none). The browser only ever talks to your Vercel domain, so the login cookie is **first-party**: `SameSite=Lax; Secure; HttpOnly` works, and you do not need `SameSite=None`.
- The second rule makes React Router URLs such as `/chat` work on refresh. Order matters: the first matching rule wins.

### 7.2 Create the project
Vercel → **Add New → Project** → import the repo.

| Field | Value |
|---|---|
| **Root Directory** | `frontend` |
| Framework Preset | Vite |
| Build Command | `npm run build` |
| Output Directory | `dist` |
| Install Command | `npm install` |

### 7.3 Environment variables (Production, and Preview if you use it)

| Key | Value |
|---|---|
| `VITE_API_BASE_URL` | `/api` |
| `VITE_GITHUB_URL` | your repo URL |
| `VITE_APP_NAME` | `Campaign Assistant` |

`VITE_*` values are baked in at build time: after changing one, redeploy.

Click **Deploy**. Copy the production URL (for example `https://campaign-assistant.vercel.app`).

### 7.4 Close the loop
Render → backend service → Environment → set `CORS_ORIGINS` to the exact Vercel URL (`https://campaign-assistant.vercel.app`, no trailing slash; several origins can be comma-separated). Save, and let the service redeploy. (With the rewrite, browser requests are same-origin, so CORS is a safety net, but keep it correct.)

If you add a custom domain on Vercel, add it to `CORS_ORIGINS` too.

---

## 8. Smoke test (production)

1. Open the Vercel URL. You land on `/login`.
2. Log in with `admin_a` / your seed password. You land on Home, then open **Chat**.
3. Send: *Invite everyone who attended last week's webinar but hasn't left a review.* A draft card appears with 7 recipients (if the seed is dated correctly).
4. **Edit** the subject inline and save. **Approve** and confirm. The card shows *approved*.
5. Upstash console → QStash → Logs: deliveries to `/internal/email/send` show status 200. Click **Refresh** on the card to see the delivered count.
6. Check the database (RLS hides rows until a brand is set, so use one session):
   ```bash
   psql "<External Database URL>" -c "SELECT set_config('app.brand_id','1',false); SELECT count(*) FROM emails;"
   ```
   Use `psql` interactively or `-c` once with both statements as shown; the count should equal the recipient count.
7. Ask *Show participants' emails*: you get the blocked-data error.
8. Log out, log in as `admin_b`: you must not see brand A's campaign or data.
9. Approve the same card twice (second tab): the second attempt shows the "changed or already processed" message.

---

## 9. Day-to-day

- **Deploys:** pushing to `main` redeploys Render and Vercel automatically.
- **Changing `WORKER_PUBLIC_URL`** (new service name or custom domain): update it in **both** Render services and restart both.
- **Rotating QStash signing keys:** set the new key as `QSTASH_NEXT_SIGNING_KEY` first (the worker accepts current and next), deploy, then promote it to current.
- **Database changes** are owned by `backend/db/init.sql` (idempotent). Re-run `init_db` from your laptop after editing it.
- **Logs:** Render → service → Logs (API, reconciler, worker). Audit rows are in the `tool_calls` table.

---

## 10. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Build fails: `uv` / lock error | `uv.lock` missing from the service root directory, or Root Directory not set | Commit `uv.lock`; set Root Directory to `backend` or `emailworker` |
| Service crashes at start: role bypasses RLS | DB user is superuser or has BYPASSRLS | Create `campaign_app` (2.1), update `DATABASE_URL`, redeploy |
| `could not translate host name` / connection refused | Wrong host (internal vs external), or the service is in a different region | Internal URL on Render, external URL on your laptop; same region |
| `SSL` connection errors | Missing TLS | Add `?sslmode=require` |
| Every query returns no rows | `app.brand_id` not set in that session (RLS fails closed) | Use `set_config` in psql; the app always sets it |
| Login works, then calls return 401 | Cookie not sent | Use `VITE_API_BASE_URL=/api` with the Vercel rewrite, keep `COOKIE_SECURE=true` on https. Do not call the Render URL directly from the browser |
| `/chat` page refresh gives 404 on Vercel | SPA fallback rule missing | Keep the second rewrite in `vercel.json` |
| API calls through `/api` return 404/502 | Wrong destination in `vercel.json`, or backend asleep | Check the URL, redeploy the frontend, open the backend URL once to wake it |
| Slow or failing chat (timeouts) | Free instance waking up, or slow model response | Use an always-on instance; retry; check Bedrock latency in the Render logs |
| Chat says "The assistant is unavailable" | Bedrock error: access not enabled, wrong region or model ID prefix, missing IAM permission | Re-run the test in 2.3; align `AWS_REGION` and `BEDROCK_MODEL_ID` |
| Worker returns 401 to QStash | Wrong signing keys, or `WORKER_PUBLIC_URL` differs from the URL QStash called | Recopy the keys, fix the URL (no trailing slash, https), restart |
| QStash shows failed deliveries | Worker asleep/down, or wrong `WORKER_PUBLIC_URL` in the **backend** | Check `/health`; fix the backend value and restart |
| Approve works but no email rows | Messages not published or worker failing | Check QStash logs and worker logs; the reconciler republishes unqueued recipients every few minutes while the backend is awake |
| Approve returns 409 | Stale version or already approved | Reload the card, this is expected |
| Scenario 1 returns no recipients | Seed dates are not in "last week" | Re-seed a fresh database with `--shift-days N`, or edit the YAML |
| `ZoneInfoNotFoundError` | No time zone data | `tzdata` is a dependency: run `uv sync` |

---

## 11. Security checklist before sharing the URL
- [ ] Demo passwords changed in the seed file before seeding.
- [ ] No `.env` committed; secrets only in Render / Vercel environment settings.
- [ ] `COOKIE_SECURE=true`, `CORS_ORIGINS` is only your frontend origin.
- [ ] Database role is not a superuser and has no BYPASSRLS (both services check this at startup).
- [ ] If your database offers IP access rules, restrict it to your own IP (for seeding) plus Render's services.
- [ ] AWS IAM user limited to Bedrock invoke permissions.
