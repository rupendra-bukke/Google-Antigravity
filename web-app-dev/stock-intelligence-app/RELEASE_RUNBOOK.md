# Trade-Craft Release Runbook

This document captures the DEV -> PROD release flow for `stock-intelligence-app`.

## 1. Pre-Prod Checklist

0. Documentation/version update (mandatory before prod push)
- Update `CHANGELOG.md`:
  - Add current release notes under `## Unreleased` during dev testing.
  - At prod release, move to a version section (format: `vYYYY.MM.DD-NN`).
- Create a release note file from template:
  - `releases/RELEASE_NOTE_TEMPLATE.md`
  - Save as `releases/vYYYY.MM.DD-NN.md`
- Update version envs:
  - Frontend (Vercel Preview + Production): `NEXT_PUBLIC_APP_VERSION=vYYYY.MM.DD-NN`
  - Frontend channel env:
    - Preview: `NEXT_PUBLIC_APP_CHANNEL=dev`
    - Production: `NEXT_PUBLIC_APP_CHANNEL=prod`
  - Backend (Render dev + prod): `APP_VERSION=vYYYY.MM.DD-NN`
  - Optional backend channel override: `APP_CHANNEL=dev|prod`

0.1 Free-tier safety check (mandatory before prod push)
- Confirm new/updated feature does not exceed free-tier budgets across all active providers:
  - Vercel (frontend/serverless usage)
  - Render (RAM/CPU/request load)
  - Upstash Redis (request volume)
  - AI/external APIs (request quotas/cost)
- Enforce efficiency patterns before release:
  - cache where data is not tick-critical
  - batch API calls when possible
  - increase polling interval if real-time is not required
  - add fallback path if provider API fails/rate-limits

1. Clean `dev` branch
- `git checkout dev`
- `git pull origin dev`
- `git status -sb`
- Ensure no unintended untracked files.

2. Backend local validation
- `cd backend`
- `pip install -r requirements.txt`
- `uvicorn main:app --reload --port 8000`
- Test:
  - `/health`
  - `/api/v1/analyze?symbol=^NSEI`
  - `/api/v1/advanced-analyze?symbol=^NSEI`
  - `/api/v1/ai-decision?symbol=^NSEI`
  - `/api/v1/checkpoints?symbol=^NSEI`
  - `/api/v1/checkpoints/diag`

3. Frontend local validation
- `cd frontend`
- `npm install`
- `npm run dev`
- Validate:
  - Index switching
  - Price/header refresh
  - AI section refresh
  - Checkpoint board load/catch-up
  - Market open/closed banner behavior

4. Critical checks
- Manual checkpoint trigger (needs the `X-Checkpoint-Cron-Secret` header):
  - `POST /api/v1/checkpoints/trigger?checkpoint_id=0915&symbol=^NSEI`
- If unattended timeline capture is enabled, also validate the secure cron endpoints locally or on the dev backend:
  - `GET /api/v1/checkpoints/cron-capture?checkpoint_id=0915&historical=true`
  - `GET /api/v1/checkpoints/cron-reconcile`
  - Header required: `X-Checkpoint-Cron-Secret: <CHECKPOINT_CRON_SECRET>`
- Confirm Redis save/read via `/api/v1/checkpoints/diag`.
- Confirm AI fallback behavior when data/API is unavailable.

5. Environment checks
- Backend envs:
  - `GEMINI_API_KEY`
  - `UPSTASH_REDIS_REST_URL`
  - `UPSTASH_REDIS_REST_TOKEN`
  - `APP_VERSION`
  - `APP_CHANNEL` (optional)
  - `CHECKPOINT_CRON_SECRET`
- Frontend env:
  - `BACKEND_URL`
  - `NEXT_PUBLIC_APP_VERSION`
  - `NEXT_PUBLIC_APP_CHANNEL`
- GitHub Actions repo secrets for repo-root workflows `.github/workflows/stock-intelligence-checkpoint-capture.yml` and `.github/workflows/stock-intelligence-keepalive.yml`:
  - `CHECKPOINT_CRON_DEV_BASE_URL` = dev backend root URL
  - `CHECKPOINT_CRON_DEV_SECRET` = same value as dev backend `CHECKPOINT_CRON_SECRET`
  - `CHECKPOINT_CRON_PROD_BASE_URL` = prod backend root URL
  - `CHECKPOINT_CRON_PROD_SECRET` = same value as prod backend `CHECKPOINT_CRON_SECRET`
- Note: GitHub scheduled workflows run from the default branch, so the unattended intraday schedule becomes active after the workflow reaches `main`. Use `workflow_dispatch` to test against `dev` before prod promotion.

5.1 Current unattended checkpoint automation reference
- Workflow file: repo-root `.github/workflows/stock-intelligence-checkpoint-capture.yml`
- Keepalive workflow: repo-root `.github/workflows/stock-intelligence-keepalive.yml`
  - Schedule: Mon/Wed/Fri 04:15 UTC
  - Endpoint: `GET /health/keepalive` with header `X-Checkpoint-Cron-Secret`
  - Reuses the same four `CHECKPOINT_CRON_*` repository secrets (no extra setup)
  - Manual test: GitHub Actions → **Stock Intelligence Keepalive** → **Run workflow**
- GitHub Actions secrets must be added under `Repository secrets`, not `Environment secrets`.
- Current Render env naming stays the same in both services:
  - `stock-intelligence-api-dev` -> `CHECKPOINT_CRON_SECRET`
  - `stock-intelligence-api` -> `CHECKPOINT_CRON_SECRET`
- Current GitHub repository secrets:
  - `CHECKPOINT_CRON_DEV_BASE_URL`
  - `CHECKPOINT_CRON_DEV_SECRET`
  - `CHECKPOINT_CRON_PROD_BASE_URL`
  - `CHECKPOINT_CRON_PROD_SECRET`
- Base URL values must be backend root URLs only:
  - example dev: `https://stock-intelligence-api-dev.onrender.com`
  - example prod: `https://stock-intelligence-api.onrender.com`
  - do not append `/health` or `/api/v1/...`
- Manual validation values used successfully for prod:
  - branch: `main`
  - `target_env=prod`
  - `mode=capture`
  - `checkpoint_id=0915`
  - `date=2026-03-19`
  - `historical=true`
  - `force=true`
- If a secret value is ever exposed in chat or screenshots, rotate only the secret value later. Do not rename:
  - Render key `CHECKPOINT_CRON_SECRET`
  - GitHub keys `CHECKPOINT_CRON_DEV_SECRET` and `CHECKPOINT_CRON_PROD_SECRET`
6. Regression checks to verify before prod
- Confirm `frontend/src/app/components/CheckpointBoard.tsx` follows the currently selected symbol.

7. Release promotion
- Push tested changes to `origin/dev`.
- Merge `dev` -> `main`.
- Push `origin/main`.

8. Post-deploy smoke test
- Verify prod endpoints and UI quickly.

## 2. Copy-Paste Command Script (Windows)

```powershell
# =========================
# TRADE-CRAFT RELEASE SCRIPT
# =========================

# 0) Go to project
cd /d d:\GitHub\Google-Antigravity\web-app-dev\stock-intelligence-app

# 1) Sync and clean check on DEV
git checkout dev
git pull origin dev
git status -sb

# 2) Backend setup + run (Terminal 1)
cd backend
pip install -r requirements.txt
uvicorn main:app --reload --port 8000

# 3) Backend API smoke tests (Terminal 2)
cd /d d:\GitHub\Google-Antigravity\web-app-dev\stock-intelligence-app

curl http://localhost:8000/health
curl "http://localhost:8000/api/v1/analyze?symbol=^NSEI"
curl "http://localhost:8000/api/v1/advanced-analyze?symbol=^NSEI"
curl "http://localhost:8000/api/v1/ai-decision?symbol=^NSEI"
curl "http://localhost:8000/api/v1/checkpoints?symbol=^NSEI"
curl "http://localhost:8000/api/v1/checkpoints/diag"

# Optional manual checkpoint trigger
curl -X POST -H "X-Checkpoint-Cron-Secret: %CHECKPOINT_CRON_SECRET%" "http://localhost:8000/api/v1/checkpoints/trigger?checkpoint_id=0915&symbol=^NSEI"

# 4) Frontend setup + run (Terminal 3)
cd /d d:\GitHub\Google-Antigravity\web-app-dev\stock-intelligence-app\frontend
npm install
npm run dev

# 5) After UI testing, commit on DEV
cd /d d:\GitHub\Google-Antigravity\web-app-dev\stock-intelligence-app
git add .
git commit -m "Pre-prod validated: backend/frontend checks passed"
git push origin dev

# 6) Promote DEV -> MAIN
git checkout main
git pull origin main
git merge dev
git push origin main

# 7) Final prod quick checks (replace with your real backend URL)
# curl "https://<your-render-backend>/health"
# curl "https://<your-render-backend>/api/v1/checkpoints/diag"
```
