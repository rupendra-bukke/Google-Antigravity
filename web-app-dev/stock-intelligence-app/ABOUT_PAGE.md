# About this app page (`/about`)

A page that explains how Trade-Craft is built (top half) and checks every month
whether the stack is still the right choice (bottom half). It opens **without
signing in**, so it can be shared as a portfolio page. Signed-in users also see
it in the left menu, with a "Check now" button.

## Top half: written overview
- Source: `frontend/src/lib/aboutApp.ts` (pages, stack, data flow, timed jobs,
  practices, history). Plain text, no API call.
- Update it when a big change ships (a new page, service or job).
- Public page rule: no secrets, emails, Sheet IDs, amounts or private-page
  contents. The private page is described only in general terms.

## Bottom half: monthly stack review
- Backend: `backend/services/stack_review.py`, routes in `backend/routers/stack_review.py`.
- Facts gathered without AI, for each part of the stack:
  - package versions in use (backend `requirements.txt`, frontend `package.json`
    from the public repo) vs the newest release on PyPI / npm;
  - the Tools Radar official free-plan page check (read only);
  - Google News headlines from the last 35 days.
- One Gemini call (JSON, no web search) turns the facts into KEEP / UPGRADE /
  REPLACE per part, alternatives, "more professional" steps, top actions and a
  "still worth running?" answer. If Gemini fails, a rules-only review (version
  gaps + free-plan changes) is saved and the AI write-up is retried after 6 hours.
- Saved in Upstash: `stack_review:v1:month:YYYY-MM`, `:latest`, `:history`
  (last 12 months). Dev and prod share Upstash, so both show the same review.

## When it runs
- From the 1st of each month, 08:00 IST. Triggers: the daily 08:00 IST GitHub
  Actions run (`POST /api/v1/stack-review/cron-generate`, cron secret), the
  in-app daily job at 08:25 IST, and a startup check. Each skips once this
  month's AI review exists. Cost: about one Gemini call a month.
- "Check now" (signed-in only): `POST /api/v1/stack-review/refresh`, once per 6 hours.

## Endpoints
| Method | Path | Access |
|---|---|---|
| GET | `/api/v1/stack-review` | public, cache only |
| POST | `/api/v1/stack-review/refresh` | signed-in |
| POST | `/api/v1/stack-review/cron-generate` | cron secret |
