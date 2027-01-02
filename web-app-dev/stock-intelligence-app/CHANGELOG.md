# Trade-Craft Changelog

This changelog tracks production releases for `stock-intelligence-app`.

Rule (mandatory for every prod push):
- Add one entry in `## Unreleased` while testing in `dev`.
- At release time, move that entry into a versioned section and add a release note file under `releases/`.

Version format:
- `vYYYY.MM.DD-NN` (example: `v2026.03.07-01`)

## Unreleased

### Added
- Tools Radar: 5 more things tracked. **Tool updates** (Power BI, Databricks, Grafana, n8n releases, up to 3 each with why they matter), **Learning offers** (free courses, vouchers, challenges, free editions), **AI APIs** (weekly free LLM API news plus a daily check of 7 providers' official limit pages), **Save / Tried / Not for me** buttons on every card (per user; shape next week's picks; "not for me" never comes back) with a **Saved** tab, and **your own watch list** of free tools (public https pages only, up to 10, quick-add buttons) added to the daily free-plan check. New routes for marks and the watch list. The weekly edition gains a schema number, so this week's edition is rebuilt once. Dev only for now.
- Tools Radar: **New this week** replaces Top picks. Every new-tool candidate gets a rule-based fit score (0-100) for your stack, with broad AI words capped and unwanted tools blocked; Gemini picks from the best 40 and each card shows the fit score, which part of your stack it fits, what to do first and its links. New sources: launch news (Google News RSS) and Product Hunt, plus 3 new GitHub searches (workflow automation, new data engineering and BI repos). **Official free-plan check**: every day the 12 official pricing and free-plan pages of GitHub, Vercel, Render, Supabase, Upstash and Gemini are read and compared with the last copy; changed lines show on Your tools, and headlines alone can only mean Watch. Storage moves to `tools_radar:v3:*` (no-repeat history carried over) and `tools_radar:freetier:v1:*`. Tests in `backend/tests/test_tools_radar.py`. Dev only for now.
- Trading Desk shows "Waking the server. This can take up to a minute after a quiet spell." when the first load takes longer than 6 seconds (Render's free plan sleeps when idle), instead of a page that looks stuck. Frontend only. Dev only for now.
- **Yahoo rate limits.** Price data from yfinance (Trading Desk, checkpoints, AI snapshots, Watchlist) now retries twice on a Yahoo rate limit, pauses yfinance calls for a minute, and serves the last good copy (up to 30 minutes old, kept in memory) instead of an error. The yfinance call also runs in a thread, so one slow download no longer holds up other requests. Tests in `backend/tests/test_yahoo_rate_limit.py`. Dev only for now.
- Removed code no page or job uses: the old daily Career Pulse (`routers/career_pulse.py`, `services/career_pulse.py`, route `GET /api/v1/career-pulse`), replaced by the weekly learning report on Dec 30, and `GET /api/v1/watchlist-snapshot`, replaced by `/market-focus`. The cron route `POST /api/v1/career-pulse/cron-generate` stays (it drives the learning report and Tools Radar). `GET /api/v1/advanced-analyze` and the dev-only Gemini diagnostics stay as debugging tools. Dev only for now.
- **Tests.** Backend: `pytest` tests for the holiday calendar, fallback expiry dates, the cron-secret lock, the dev self-ping default and failure alerts (`backend/tests/`, run with `python -m pytest`). Frontend: Vitest tests for the Finance page math (loans, chits, school fees) with made-up data (`frontend/src/lib/__tests__/`, run with `npm test`). CI now installs the backend packages and runs both test sets on every push to dev and main. CI and `render.yaml` now use Python 3.14 (what Render already runs); `backend/.python-version` pins 3.14.3 so a Render default change can't surprise a deploy. Dev only for now.
- Build badge now shows the build date (IST) instead of a hard-coded release that was weeks old, for example `Main | v2026.12.31 | AE2EB05`. Set at build time in `next.config.mjs`; nothing to bump by hand. Dev only for now.
- **Failure alerts (off until set up).** Each scheduled GitHub workflow (checkpoints, AI snapshots, Pulse/Tools Radar, keepalive, heartbeat) sends a Telegram message when it fails. The prod server runs an end-of-day check at 15:42 IST on trading days and sends one message if any of today's 7 checkpoint slots or 2 AI snapshots are missing for NIFTY, BANK NIFTY or SENSEX. Nothing is sent until `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` are set (Render prod for the daily check, GitHub secrets for workflow failures); the dev server never sends unless `ALERTS_ON_DEV=on`. `/health` now shows `alerts` (on/off) and the last `daily_check`. New routes `POST /api/v1/alerts/test` and `POST /api/v1/alerts/daily-check` (cron secret). Setup steps in `SERVICES_AND_MAINTENANCE.md` section 8. Dev only for now.
- **Pinned packages.** `backend/requirements.txt` now pins exact versions (the ones Render installed on 2026-12-31), so a new release elsewhere can't break a deploy with no code change. Removed `google-generativeai`, which no code imported (Gemini is called over plain HTTP); this also drops grpc and the Google API client from every build. Next.js bumped from 14.2.5 to 14.2.35 (security patches within 14.2). Gemini fallback list trimmed to `gemini-2.5-flash` then Google's `gemini-flash-latest` alias; the retired preview and 1.5 names only returned 404s. Dev only for now.
- **Dev server sleeps when idle.** The market-hours self-ping is now off by default on the dev server (`APP_ENV=development`) and stays on for prod; `MARKET_KEEPALIVE=on/off` still overrides it. The scheduled AI snapshot and Data & AI Pulse / Tools Radar workflows now call prod only (dev shares the same stored data). Dev still wakes when you open the dev app or run a workflow by hand with target `dev`. Saves Render free hours and duplicate Gemini calls. Dev only for now.
- **NSE holiday calendar for 2027**, kept in one place: `backend/services/market_calendar.py` (2026 and 2027 lists from NSE's own trading-holiday circulars). The backend (market open check, checkpoint jobs, AI snapshot jobs, market-hours self-wake, fallback expiry dates) and the Trading Desk market banner now read the same list; the frontend gets it from new route `GET /api/v1/market-calendar` and caches it for a day. The 2026 list is corrected too (it was approximate and missed several holidays, including Christmas). The backend logs a warning when the current year has no list. Add next year's list each December. Dev only for now.

### Fixed
- Checkpoint jobs ignored NSE holidays (`routers/checkpoints.py` only checked Monday to Friday). They now skip holidays like the rest of the backend.
- Fallback expiry dates (used only when the NSE/BSE expiry API fails) move to the previous trading day when the expiry falls on a holiday.

### Security
- `POST /api/v1/checkpoints/trigger` and `POST /api/v1/checkpoints/reconcile` worked without sign-in. Both now need the `X-Checkpoint-Cron-Secret` header (the existing `CHECKPOINT_CRON_SECRET`, same as the cron endpoints). No workflow or page called them, so nothing else changes.
- Tools Radar is now the first item in the left menu (above Trading Desk). The app still opens on Trading Desk after sign-in. Frontend only. Dev only for now.
- Tools Radar: 9 more GitHub searches: Microsoft Fabric, Azure Data Explorer, Kusto, and curated "awesome" lists for Power BI, Databricks, Spark, data engineering, n8n and MCP servers. Each weekly edition now includes one curated list when one fits. The daily scan takes about 2 minutes instead of 70 seconds. Dev only for now.
- **Watchlist stock search**: a search box under the Watchlist selector finds any NSE or BSE stock by name or symbol (e.g. "tata motors", "ITC") and loads the same sections below (today, next day, next week, levels, news) for it. Picked stocks stay as removable "SEARCHED" chips (last 5, saved in this browser only). Search matches locally against the public NSE equity list (downloaded at most once a week, cached in Upstash `stock_search:nse_list:v1`); Yahoo Finance search is used only when that finds nothing (cached per query 24 h, 10 min cooldown after a 429). Typing is debounced (350 ms, 2+ characters). New route `GET /api/v1/market-focus-search?q=`; `GET /api/v1/market-focus` now also accepts any `SYMBOL.NS` / `SYMBOL.BO`. Dev only for now.
- **Data & AI Pulse** moved off the Dashboard to its own page in the left menu (`/pulse`, between History and Tools Radar). Same weekly report and Refresh button; on wide screens the decision, summary and roadmap sit on the left and developments, next actions and details on the right. The Dashboard no longer shows it. Frontend only. Dev only for now.
- The first page (`/`) is renamed from **Dashboard** to **Trading Desk** in the left menu, with the title "NSE Index Trading Desk", to match what it shows: live price, AI trade call, expiry plays, indicators and checkpoint timeline for NIFTY 50, BANK NIFTY and SENSEX. Same address, nothing else changes. Dev only for now.
- New **Tools Radar** page (left menu, `/tools`): free tools, useful GitHub repos and free-tier changes picked for this stack. Tabs: Top picks (up to 5 new tools from the last 2 weeks), Worth knowing (2 to 3 established free tools), GitHub repos (4 to 6), Your tools (free-tier status of GitHub, Vercel, Render, Supabase, Upstash, Gemini with what the app relies on), Latest finds (daily, unreviewed). Area filters (Build & Deploy, Data & BI, Automation, AI, Learning). Sources are free and need no keys: GitHub Search API, Hacker News (Algolia), the free-for.dev list and its recent commits, Google News RSS. One Gemini call per weekly edition picks only from collected candidates; links, stars and dates come from the sources. Items are not repeated for 8 weeks. Cached in Upstash (`tools_radar:v2:*`); page loads never call Gemini. New routes `GET /api/v1/tools-radar`, `POST /api/v1/tools-radar/refresh` (once per 6 hours), `POST /api/v1/tools-radar/cron-generate` (cron secret; called by the daily Career Pulse workflow). Optional Render setting `TOOLS_RADAR_GITHUB_TOKEN`. Guide: `TOOLS_RADAR.md`. Dev only for now.
- **Data & AI Pulse** is now a weekly **learning strategy check** instead of a daily headline digest. Once a week (Monday 08:00 IST, or the first run after it) one Gemini call with Google Search grounding researches recent AI and data-platform news, compares it with the skills, project architecture and roadmap in `backend/services/learning_profile.py`, and gives: a final decision (No change / Minor / Major / Strategic shift), executive summary, a verdict per roadmap skill (Continue / Prioritize / Add / Deprioritize / Remove), 5 to 10 dated developments marked GA / Preview / Announced / Research with a hype check, impact on the stack and work project, existing vs emerging skills, next actions and sources (links checked before saving). Cached per week in Upstash (`learning_report:v1:*`); page loads never call Gemini. In-app Refresh starts a new report in the background (once per 6 hours). New routes `GET /api/v1/learning-report`, `POST /api/v1/learning-report/refresh`; the existing cron endpoint and workflow now drive it (curl wait raised to 300 s). Optional Render setting `LEARNING_PROJECT_NAME` names the work project in the report (kept out of the public repo). If the API key has no quota for Google Search grounding (429), the report falls back to dated Google News headlines across the same research areas and is marked "Headlines only". The old daily pulse is no longer generated. Dev only for now.
- New **TC shield logo** replaces the old candle-and-arrow logo: in the sidebar and on the sign-in page (transparent background, wider box to fit the wings), browser tab icon (new `favicon.ico` plus 16/32 px PNGs, shield only so it stays sharp), iPhone home-screen icon (`icons/apple-touch-icon.png`) and Android / installed-app icons (`icons/icon-192.png`, `icons/icon-512.png`). Old `public/assets/trade-craft-logo*` files removed. Master files and a how-to are in `brand/`. Dev only for now.
- Faint TC logo watermark behind every page (`components/BrandWatermark.tsx`): fixed in the middle of the content area, about 5% opacity (7% on the sign-in page), behind the cards so it never covers numbers or charts, and it ignores clicks. The "Checking session..." screen now shows the logo too. Dev only for now.
- Owner-only **Finance** page in the left menu (Overview, EMI & Loans, Chits, School, People, To Check). Reads a private Google Sheet through a read-only service account; only emails in `FINANCE_ALLOWED_EMAILS` can open it. Merged to `main` on 2026-12-12 (PR #13); give it a version number at the next release. Guide: `FINANCE_PAGE.md`.
- `FINANCE_PAGE.md` documentation.
- Finance page, School tab: lump-sum payments to the school (new optional `School Payments` tab in the Sheet), money paid but not yet split between the children, and still-to-pay per child and in total. Dev only for now.
- Finance page, Chits tab: closed sets are marked, and the remaining instalments are listed month by month. People tab: credit and debit are explained, a negative friend balance reads as "paid more than owed", undated ledger rows keep their Sheet order, and family rows are grouped as owed, received and kept separate. Dev only for now.

- Finance page lock: the **Finance** menu item shows only for accounts in `FINANCE_ALLOWED_EMAILS`, and the page opens locked until you enter your PIN. You set the PIN in the app the first time and can change it later; only a hash is kept, in Upstash Redis (optional `FINANCE_PIN_HASH` override, `FINANCE_PIN_RESET` for a forgotten PIN). The server checks the PIN (5 wrong tries then a 15-minute wait) and won't send data without a fresh unlock. Auto-locks after 5 minutes without use, when you switch tab or app, and when you leave the page. New routes `/api/v1/finance/access`, `/set-pin`, `/unlock`, `/change-pin`, `/lock`. Dev only for now.

- `SERVICES_AND_MAINTENANCE.md`: one plain guide to every online service (what, why, setting names, dashboards, free-tier rules, maintenance checklist, memory tricks, ideas to automate upkeep), with an architecture diagram. `KEEP_SERVICES_RUNNING.md`, `README.md` and `DOCS_INDEX.md` updated to match (Upstash ~30-day deletion rule, Supabase 1-year restore window, red keepalive = act now). Docs only.
- Finance page, new **Gold** tab: gold savings schemes from three new optional Sheet tabs (`Gold Schemes`, `Gold Scheme Payments`, `Gold Calculator`). One card per scheme with by weight and by amount side by side (chain grams and value), which is better, a grams check (its own gold vs what its amount buys at the day's rate) and the break-even rate, with its payments behind a tap. Then the calculator's answer, read by label, and its Open / Done checklist. The Overview tab also gets a short gold summary that links to the Gold tab. New scheme rows show with no code change. A missing optional tab now drops only that tab, not every optional tab. Dev only for now.
- Monthly **Heartbeat** workflow (`.github/workflows/stock-intelligence-heartbeat.yml`): commits the date to `.github/heartbeat.txt` on `main` on the 1st of each month, so GitHub never switches off the scheduled jobs after 60 quiet days. No app code change.
- Removed email addresses from `README.md`, `AUTH_SETUP.md` and `KEEP_SERVICES_RUNNING.md` (public repo). Docs only.

### Fixed
- Finance: an amount column whose header contains "date" (for example `Paid To Date (₹)`) is no longer turned into a date. Dev only for now.
- In-app scheduled jobs ran in UTC, not IST: APScheduler 3 gives a bare `CronTrigger(...)` the server's local time zone (UTC on Render) and ignores the scheduler's `Asia/Kolkata`. So the "14:30" snapshot job ran at 20:00 IST, the 09:15 checkpoint at 14:45 IST, and the market-hours keepalive only from 13:30 IST (seen 2026-12-21: the Vercel wake at 08:50 IST worked but no self-ping came at 09:00, so Render slept at 09:05). Every `CronTrigger` in `main.py` now names `Asia/Kolkata`. `print()` output is now line-buffered so job logs are not lost when Render puts the server to sleep. Dev only for now.
- The 14:30 IST AI snapshot (and often the 10:00 one) was skipped on prod and dev on 2026-12-17 and 2026-12-18. Render's free server went to sleep just before 14:30, so its own job did not run, and GitHub started the backup job about 6.5 hours late, after the snapshot window had closed. Now: (1) on trading days from 08:30 to 15:45 IST the backend calls its own `/health` every 10 minutes while awake, so Render keeps it up (`services/market_keepalive.py`, turn off with `MARKET_KEEPALIVE=off`); (2) Vercel Cron calls new route `/api/cron/wake` on weekdays once between 08:30 and 09:29 IST and once between 13:30 and 14:29 IST, which wakes the prod and dev APIs (production deployment only; optional `WAKE_BACKEND_URLS`, `CRON_SECRET`); (3) the 10:00 and 14:30 snapshot jobs may start up to 10 minutes late if the server is busy at the slot time. The GitHub AI Snapshot job stays as a third backup. Dev only for now.

### Changed
- Gemini calls wait and retry when Gemini is busy: 503/500/504 and timeouts get up to 2 retries (about 3s, then 8s); a per-minute 429 waits the delay Google asks for (up to 20s); a daily-quota 429 is not retried. Total wait per call is capped at about 22s, because startup waits on the EOD backfill.
- A saved basic (rule-based fallback) EOD summary is no longer final. It is tagged with `fallback_attempts`, `retryable` and `retry_after_utc`, and a later wake redoes it with Gemini after 20 minutes, up to 4 tries per index per day. Startup log now shows `retried=`.
- End-of-day outlooks are saved only for a closed session. GitHub's scheduler often starts the EOD job hours late or early (seen at 10:08 and 12:46 IST), which saved "today's" outlook from a half-finished day. `cron-eod`, the 15:30 job and the startup backfill now all target the last closed session (before 15:30 IST that is the previous trading day) and build it from that day's candles only. The in-process EOD job moved to 15:35 IST so the last candle is in.
- A saved EOD outlook made before its session closed is redone once on the next run or wake after 15:30 IST. `captured_at` is now the real time the outlook was made. `cron-eod?force=true` redoes the day on purpose.
- Scheduled 10:00 and 14:30 AI snapshots are captured only inside their own window (10:00 to 14:30, and 14:30 to 15:30). An early or late `cron-generate` call, the in-process job and the startup backfill now skip with `too_early` or `window_passed` instead of labelling another time of day as that snapshot. `cron-generate?force=true` still captures.

### Security
- The Gemini API key is sent in the `x-goog-api-key` header instead of the URL, so it no longer shows in error messages, logs or saved fallback text. Error text that is logged, cached or returned is also passed through `redact_secrets()`.

### Changed
- Dev preview `v2026.11.09-05`: dashboard price card shows the session move as an area chart, recent candles, RSI, band position, and the day range. Not on production yet.
- Dev preview `v2026.11.09-04`: quieter trading-desk colors (slate panels, blue actions, market green and red). Not on production yet.

## [v2026.11.09-03] - 2026-11-09

### Changed
- Visual refresh promoted to production: navy canvas, indigo accent, rounded cards, floating sidebar, and a simpler page header.

## [v2026.11.09-02] - 2026-11-09

### Changed
- Dev preview release so the `dev` branch gets its own Vercel deployment. Same terminal UI as `v2026.11.09-01`.

## [v2026.11.09-01] - 2026-11-09

### Changed
- Dashboard price header, closed-market banner, and load error use the terminal layout (square panels, mono type, orange accent).
- Sidebar journey is its own block with letter, start date, and years aligned.
- Settings choices use the same square controls as the rest of the terminal.
- Expiry tracker cards drop the rounded glow and match the terminal panels.

## [v2026.08.13-03] - 2026-08-13

### Changed
- Trader journey shows each track’s **start date** (DD-MM-YYYY) alongside years in sidebar, Settings, Bank Nifty chip, and expiry card.

## [v2026.08.13-02] - 2026-08-13

### Changed
- Trader journey sidebar abbreviations: **T** (Bank Nifty), **D** (Options), **M** (Trading).

## [v2026.08.13-01] - 2026-08-13

### Added
- **Trader journey** experience tracker: Bank Nifty (from 25 Feb 2022), Options (from 30 Oct 2023), and Trading (from 30 Aug 2024).
- Years auto-calculated to today in IST; shown in sidebar, Settings, Bank Nifty toolbar chip, and BANKNIFTY expiry card.

## [v2026.08.12-01] - 2026-08-12

### Changed
- Build badge shows release tag (`v2026.08.12-01`) plus Vercel commit SHA for easier prod/dev verification.
- Force frontend deploy so Vercel picks up latest after backend-only releases.

### Fixed
- AI snapshot scheduling via GitHub Actions + startup backfill (included from `4a5cfc3`).

## [v2026.08.09-06] - 2026-08-09

### Added
- **Data & AI Pulse** dashboard panel: daily BI/analytics brief (Power BI, Databricks, KQL, Grafana, vehicle data) via scheduled Gemini digest + RSS headlines.
- Backend `GET /api/v1/career-pulse` (cached snapshot) and cron `POST /api/v1/career-pulse/cron-generate`.
- GitHub Actions workflow `stock-intelligence-career-pulse.yml` (daily 08:00 IST).

## [v2026.08.09-05] - 2026-08-09

### Changed
- **Bloomberg-style terminal UI (Option C):** black/orange dense layout, IBM Plex Mono data fonts, flat panels, indicator table grid.
- **Page header** redesigned: split brand zone with Trade-Craft logo, larger trademark title, and page context panel with module label + clock/actions.
- **Logo assets** upgraded: 512/1024px PNG exports, retina `srcSet`, app icons, and scalable SVG master.
- Replaced Terminal Gold (Option A) after user feedback.

### Added
- `IndicatorTable` component for compact technical signal display on dashboard.
- `TradeCraftBrand` / `TradeCraftLogo` shared branding components.
- Docs: Vercel rate-limit troubleshooting when dev preview lags behind GitHub (`BRANCH_DEPLOY_FLOW.md` §4.1).

## [v2026.08.09-04] - 2026-08-09

### Added
- GitHub Actions keepalive workflow (Mon/Wed/Fri) to ping Render, Supabase Auth, and Upstash Redis during long breaks from manual app usage.
- Secure backend endpoint `GET /health/keepalive` (cron secret) for free-tier service warm-up.

## [v2026.08.09-03] - 2026-08-09

### Fixed
- Dashboard **Show chart** toggle now reliably loads and renders candlesticks (removed race that cleared fetched candles; chart container always mounts for lightweight-charts).

## [v2026.08.09-02] - 2026-08-09

### Added
- Shared build badge in sidebar (visible on all authenticated pages).
- Settings: checkpoint timeline refresh intervals, catch-up polling, candlestick chart toggle, and watchlist symbol picker.
- Optional lazy-loaded candlestick chart on dashboard (`Show chart` toggle; candles fetched only when enabled).
- Watchlist pool expanded with RELIANCE, TCS, HDFC Bank, Infosys, and SBI.

### Changed
- Checkpoint board polling now respects user settings instead of hardcoded 120s / 30s.
- Watchlist page filters symbols based on Settings preferences (localStorage, free-tier friendly).

## [v2026.08.09-01] - 2026-08-09

### Added
- FinNIFTY (`^CNXFINSERVICE`) added to dashboard index selector.
- GitHub Actions CI workflow (`stock-intelligence-ci.yml`) for Python compile and TypeScript check.
- `GEMINI_API_KEY` and `CHECKPOINT_CRON_SECRET` documented in `backend/.env.example`.
- `BACKEND_URL` added to `frontend/.env.local.example`.

### Changed
- `README.md` and `ARCHITECTURE.md` updated for Supabase auth, protected routes, and env vars.
- Removed unused frontend components: `CandlestickChart`, `AdvancedDecision`, `DecisionBadge`.

## [v2026.03.30-01] - 2026-03-30

### Added
- Secure checkpoint cron endpoints plus a repo-root GitHub Actions workflow now support unattended intraday timeline capture and end-of-day reconcile, even when no browser is open.
- Strict 3 PM expiry breakout snapshots and expiry zero-to-hero panel.
- Scheduled AI decision snapshots with EOD retention and backfill.
- Supabase email/password login, protected app shell, and bearer auth on all `/api/v1/*` routes.
- Watchlist market focus selector and improved focus refresh flow.

### Fixed
- Checkpoint board now follows the selected dashboard index instead of staying hardcoded to Nifty 50.
- Shared NSE trading-day logic now keeps EOD date selection and checkpoint TTL holiday-aware even when `exchange_calendars` is not installed.
- Checkpoint capture and scheduler paths now skip non-trading days instead of risking stale holiday saves.
- EOD AI fallback stabilized when cache is missing; EOD snapshots retained and backfilled.

### Changed
- Active docs refreshed to match the deployed data-source strategy, live expiry APIs, selected-symbol timeline behavior, and latest production release reference.
- AI panel now shows clearer payload-state cues for live checkpoint, cached EOD, partial AI, and fallback output.
- EOD mode now uses overnight-cues wording, softer fallback copy, and next-market-open refresh messaging.
- Workflow docs now record the live Render/GitHub checkpoint-automation setup, successful prod validation flow, and later secret-rotation guidance.

## [v2026.03.13-01] - 2026-03-13

### Added
- Live expiry calendar API: `GET /api/v1/expiry-calendar` using trusted exchange endpoints:
  - NSE source: `option-chain-contract-info`
  - BSE source: `ddlExpiry_IV`
- Mandatory free-tier guardrail added to core workflow docs:
  - `FLOW_QUICK_REF.md`
  - `BRANCH_DEPLOY_FLOW.md`
  - `RELEASE_RUNBOOK.md`

### Changed
- Expiry banner now uses backend live expiry API instead of local weekday-only logic.
- Expiry zero-to-hero panel now uses the same live expiry calendar to decide active expiry day.
- Fallback expiry rules updated to match current structure more closely if API is unavailable:
  - NIFTY fallback: weekly Tuesday
  - BANKNIFTY fallback: last Tuesday of month
  - FINNIFTY fallback: last Tuesday of month
  - SENSEX fallback: weekly Thursday
- Free-tier optimization:
  - backend expiry cache increased to 6 hours
  - frontend expiry polling reduced to hourly

## [v2026.03.12-01] - 2026-03-12

### Added
- Watchlist MVP page with sidebar navigation entry.
- Batched watchlist backend endpoint: `GET /api/v1/watchlist-snapshot`.
- Separate lightweight analyze cache mode for watchlist cards (no candle payload).

### Changed
- Reduced backend market-data memory footprint:
  - OHLCV numeric downcast optimization
  - per-timeframe bar caps
  - optional 1m fetch in multi-timeframe pipeline (skip 1m for lighter endpoints)
- Analyze pipeline now prefers lighter frames (`5m`/`15m`) for standard card analysis.
- AI generation output cap reduced for lower response size and memory pressure.
- Frontend auto-refresh throttled to reduce Render load:
  - dashboard polling slowed
  - checkpoint polling slowed
  - hidden-tab polling paused for key panels

### Fixed
- Reduced chance of Render free-tier memory overage caused by repeated heavy fetch/refresh cycles.
- Lowered request burst pressure from watchlist by moving to a single batched snapshot call.

## [v2026.03.08-01] - 2026-03-08

### Added
- End-of-day checkpoint reconcile automation to prevent empty timeline slots:
  - scheduled backfill runs at `15:31 IST` and `15:36 IST` on market days
  - manual reconcile endpoint: `POST /api/v1/checkpoints/reconcile?date=YYYY-MM-DD`
- Timeline UI context labels:
  - data date banner in timeline header
  - per-card board date + captured timestamp
- Environment URL references added in workflow docs:
  - `FLOW_QUICK_REF.md`
  - `BRANCH_DEPLOY_FLOW.md`

### Changed
- Checkpoint default-date selection now falls back to the latest NSE trading day on market-closed days.
- Checkpoint TTL now expires at `09:00 IST` on the next actual NSE trading day (holiday-aware).
- Timeline empty-card message for older board dates now shows `Not captured` instead of misleading catch-up text.

### Fixed
- Weekend/holiday timeline now correctly serves last trading-day snapshots instead of empty current-day slots.
- Reduced missed-slot persistence by adding automatic EOD reconciliation and retry.

## [v2026.03.07-02] - 2026-03-07

### Changed
- AI decision panel redesigned for clarity in both live and EOD modes:
  - cleaner section hierarchy
  - clearer labels and readability
  - improved reasoning visibility
- AI prompt strengthened to explicitly consider global macro/geopolitical context.
- Option-action guidance added in AI panel:
  - `BUY CE` for bullish setups
  - `BUY PE` for bearish setups
  - `NO TRADE` for wait setups

### Added
- Suggested option-side guidance tile in trade-plan area (applies to both live and EOD modes).
- Expiry section redesign with stronger dynamic highlighting:
  - explicit `Expiry Today` highlighting
  - urgency-sorted cards
  - clearer status, hint text, and progress visuals

## [v2026.03.07-01] - 2026-03-07

### Added
- Expiry banner moved to production and validated.
- Workflow docs added and improved:
  - `RELEASE_RUNBOOK.md`
  - `BRANCH_DEPLOY_FLOW.md`
  - `FLOW_QUICK_REF.md`
  - `DOCS_INDEX.md`

### Changed
- Dashboard layout updated: indicators strip moved above checkpoint timeline.
- Core docs refreshed (`README.md`, `ARCHITECTURE.md`).
- Legacy docs marked archived with clear warning banners.
