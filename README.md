# Campaign Assistant

Admins chat with an AI agent (Amazon Nova 2 Lite on Bedrock) that looks up participants and campaigns and creates
**campaign drafts**. The admin edits, approves or rejects each draft in the UI. Approving queues one email per recipient
through Upstash QStash; a separate worker receives each message and logs it in the `emails` table (no real email is sent).

Three independent services: `frontend/` (React), `backend/` (FastAPI + agent + reconciler), `emailworker/` (QStash receiver).
They share only the DB schema (`backend/db/init.sql`) and the `EmailJob` payload.

## Setup (Git Bash, uv for Python, npm for JS)
Prerequisites: git, uv (`uv python install 3.12`), Node LTS, a tunnel (ngrok or cloudflared), a Postgres database whose role
is **not** a superuser and has **no BYPASSRLS** (check: `SELECT rolsuper, rolbypassrls FROM pg_roles WHERE rolname = current_user;`).
Credentials: Postgres URL (`postgresql+psycopg://USER:PASS@HOST:5432/DB`), AWS keys with Bedrock access to Nova 2 Lite in
`AWS_REGION`, Upstash QStash token and both signing keys, `JWT_SECRET`
(`uv run python -c "import secrets; print(secrets.token_urlsafe(48))"`).

```bash
cp backend/.env.example backend/.env && cp emailworker/.env.example emailworker/.env && cp frontend/.env.example frontend/.env
# fill the values. WORKER_PUBLIC_URL: no trailing slash, identical in backend and emailworker.

# backend
cd backend && uv sync
uv run python -m app.scripts.init_db
uv run python -m app.scripts.seed            # optional: --shift-days N to re-date the seed
uv run uvicorn app.main:app --reload --port 8000

# email worker (new terminal), then expose it
cd emailworker && uv sync && uv run uvicorn app.main:app --reload --port 8001
ngrok http 8001      # put the HTTPS URL in WORKER_PUBLIC_URL of both .env files, restart both services

# frontend (new terminal)
cd frontend && npm install && npm run dev    # http://localhost:5173
```
The seed prints per-brand group sizes. Demo logins (demo only): `admin_a` / `admin_b`, password `ChangeMe123!`.
**Re-date the seed:** the webinar must fall in "last week" (previous Monday to Sunday, app timezone) on demo day. Use
`--shift-days N` or edit `backend/seed/base_data.yaml`. Expected for scenario 1: 7 recipients per brand.

## Smoke test
Log in, ask "Invite everyone who attended last week's webinar but hasn't left a review.", edit the subject, approve,
check QStash logs show 200, then in SQL: `SELECT set_config('app.brand_id','1',false); SELECT count(*) FROM emails;`
Ask for "participants' emails" to see the blocked-data error.

## Deployment
See `DEPLOYMENT.md` for the full guide: credentials, Render (backend + worker), Vercel (frontend), smoke test and troubleshooting.

## Tests
Use a **dedicated empty database** (the tests create drafts and append-only rows):
```bash
export TEST_DATABASE_URL=postgresql+psycopg://USER:PASS@HOST:5432/campaign_test
cd backend && uv run pytest        # 23 tests, fake LLM and fake queue, creates schema + seed itself
cd ../emailworker && uv run pytest # 7 tests with signed QStash requests (run after the backend tests)
```

## Notes
- API responses: PATCH and reject return the campaign card; approve returns the card plus `queued_count`.
- Real LLM and real QStash calls could not be exercised during the build (no credentials). Everything else was run against Postgres.
- Production: serve frontend and API on one site (`/api` reverse proxy), set `COOKIE_SECURE=true`.
