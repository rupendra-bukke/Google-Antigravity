# Services and Upkeep Guide

One page that explains every online service Trade-Craft uses, why it is there, what it costs (all free plans today), and what you must do so nothing gets paused or deleted while you are busy with other work.

Last updated: 2026-12-13

> **Safety rule for this file:** this repo is **public**. Only setting **names** appear here. Real values (keys, tokens, database addresses, Sheet IDs, emails) live only in the Render, Vercel and GitHub settings screens. Never paste them into any file in this repo.

For live app and API links, see [README.md](./README.md). For the short "I've been away" routine, see [KEEP_SERVICES_RUNNING.md](./KEEP_SERVICES_RUNNING.md).

---

## 1. The app in one picture

```mermaid
flowchart LR
    U["You<br/>(browser or phone)"] --> V["Vercel<br/>website (Next.js)"]
    U -- "sign in" --> S["Supabase<br/>login"]
    V -- "/api/* calls<br/>with your login token" --> R["Render<br/>backend API (FastAPI)<br/>prod + dev"]
    R -- "is this token real?" --> S
    R -- "save / read" --> X["Upstash Redis<br/>saved snapshots,<br/>cache, Finance PIN"]
    R -- "AI text" --> G["Gemini API<br/>(Google AI Studio)"]
    R -- "read only" --> SH["Google Sheet<br/>via service account<br/>(Finance page)"]
    R -- "prices, expiry dates,<br/>news (no account)" --> P["Yahoo Finance, NSE, BSE,<br/>Google News RSS"]
    GH["GitHub Actions<br/>timed jobs"] -- "wake up + run jobs" --> R
```

If the diagram does not show, read it as: **you → Vercel (screens) → Render (brain) → Upstash (memory), Supabase (door lock), Gemini (AI writer), Google Sheet (finance data)**. **GitHub Actions** is the alarm clock that wakes Render on a schedule.

---

## 2. How a request flows

**Opening the dashboard**

1. You open the app. **Vercel** sends the web page to your browser.
2. You sign in. The page talks to **Supabase**, which checks your email and password and gives the browser a login token.
3. The page asks for data at `/api/...`. Vercel forwards that to the **Render** backend and adds your token.
4. Render asks **Supabase** "is this token real?". If not, it answers 401 and you see the login page.
5. Render fetches prices from **Yahoo Finance** (through the `yfinance` library) and expiry dates from **NSE/BSE**, then works out the indicators.
6. For the AI panel, Render first looks in **Upstash Redis** for a saved answer. If there is none, it asks **Gemini**, saves the answer in Upstash, and sends it back.
7. If Render was asleep, step 3 waits about a minute while it wakes up.

**Opening the Finance page**

1. Same login as above. Render also checks your email is on the Finance allow list.
2. Render checks the PIN. The PIN's hash (never the PIN itself) is stored in **Upstash** under one key.
3. Render reads your **Google Sheet** using a Google **service account** that has Viewer access only. Nothing is written back to the Sheet.

**When nobody is using the app**

- **GitHub Actions** jobs call Render at set times. That wakes Render and makes it save the checkpoint timeline, AI snapshots and the weekly Data & AI Pulse report into Upstash.
- The **Keepalive** job (Mon/Wed/Fri) also touches Supabase and Upstash so they count as "in use".

---

## 3. All services at a glance

| Service | Its job in one line | Plan | If nobody uses it | What keeps it alive |
|---------|---------------------|------|-------------------|---------------------|
| **Vercel** | Shows the website | Hobby (free) | Nothing. It is not paused for being idle. | Nothing needed |
| **Render** | Runs the backend API (prod + dev) | Free | Sleeps after 15 min. Not deleted. | Any visit or GitHub job wakes it |
| **Supabase** | Login | Free | **Paused after about 7 days** of low activity | Keepalive job + your weekly sign-in |
| **Upstash Redis** | Saved snapshots, AI cache, Finance PIN | Free | **Deleted after about 30 days** with no requests (2 warning emails first) | Keepalive job + daily GitHub jobs |
| **Google Cloud** (service account + Sheets API) | Lets the backend read the finance Sheet | Free | Not paused for being idle | Nothing needed, but keep the key secret |
| **Gemini API** (Google AI Studio) | Writes the AI analysis text | Free tier | Key keeps working; limits reset daily | Nothing needed |
| **GitHub Actions** | Timed jobs that wake Render and keep others active | Free | **Timed jobs switched off after 60 days** with no repo activity | Monthly Heartbeat job makes a small commit |

The free-tier rules above come from each provider's own docs, checked on 2026-12-13 (links in section 10). Providers change these rules, so re-check once a year.

---

## 4. Each service in detail

### 4.1 Vercel (the website)

- **What it is:** hosting for the Next.js frontend in `frontend/`.
- **Why we use it:** free, builds automatically from GitHub, gives a dev preview link for the `dev` branch and the live link for `main`.
- **How we use it:** one project, `trade-craft-app`. Push to `dev` → preview build. Merge to `main` → production build. Vercel forwards every `/api/*` call to Render (see `frontend/next.config.mjs`).
- **Settings it reads (names only):** `BACKEND_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY` (or `NEXT_PUBLIC_SUPABASE_ANON_KEY`), `NEXT_PUBLIC_APP_CHANNEL`, `NEXT_PUBLIC_APP_VERSION`.
- **Dashboard:** https://vercel.com/dashboard
- **Free limits that matter:** 100 deployments a day, 1 million function calls and 100 GB data a month. If a limit is passed, that feature waits about 30 days. Hobby is for personal, non-commercial use.
- **If unused:** nothing happens.
- **Memory trick:** **V for View.** Vercel only shows the screens. It holds no data.

### 4.2 Render (the backend API)

- **What it is:** hosting for the Python FastAPI app in `backend/`.
- **Why we use it:** free plan that runs a real Python server, deploys from GitHub on every push.
- **How we use it:** two web services in Singapore:
  - `stock-intelligence-api` → builds from `main` (production)
  - `stock-intelligence-api-dev` → builds from `dev` (testing)
  The app also runs its own timer (APScheduler) for checkpoints, but only while Render is awake.
- **Settings it reads (names only):** `GEMINI_API_KEY`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `AUTH_REQUIRED`, `CHECKPOINT_CRON_SECRET`, `APP_ENV`, `APP_VERSION`, `APP_CHANNEL`, `FINANCE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `FINANCE_ALLOWED_EMAILS`, `FINANCE_PIN_HASH` (optional), `FINANCE_PIN_RESET` (optional).
- **Dashboard:** https://dashboard.render.com
- **Free limits that matter:**
  - Sleeps after **15 minutes** with no traffic. Waking takes about **1 minute**.
  - **750 free hours per month for the whole account**, shared by both services. Sleeping time does not count.
  - If the 750 hours run out, Render **suspends all free services until the 1st of next month**.
  - Files written on the server disk are lost on every restart. That is why we save things in Upstash.
- **If unused:** it sleeps. It is **not** deleted.
- **Watch out:** never keep both services awake all day with a pinger. Two services × 24 h × 31 days = 1,488 hours, about double the free 750.
- **Memory trick:** **R for Runner.** Render runs the brain, and it naps when nobody talks to it.

### 4.3 Supabase (login)

- **What it is:** the login system (email and password). We only use Supabase **Auth**, not its database tables.
- **Why we use it:** free, safe sign-in without writing our own password code.
- **How we use it:** the browser signs in with Supabase. Render checks each request's token with Supabase. Sign-ups are turned off, so only users you create in the Supabase dashboard can log in.
- **Settings it reads (names only):** Vercel: `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`. Render: `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `AUTH_REQUIRED`.
- **Dashboard:** https://supabase.com/dashboard
- **Free limits that matter:** a free project is **paused after about 7 days of low activity**. A paused project can be restored with **Resume project** for up to 1 year (current Supabase docs), but it is offline until you do.
- **If unused:** paused → login shows "Cannot reach Supabase".
- **Memory trick:** **S for Security guard.** The guard goes home if nobody comes for a week.

### 4.4 Upstash Redis (the app's memory)

- **What it is:** a small online key-value store that we reach over HTTPS (REST).
- **Why we use it:** Render forgets everything on restart. Upstash keeps what must survive: checkpoint timeline, AI answers (cache), Data & AI Pulse, and the Finance PIN hash.
- **How we use it:** one free database, named `stock-app`, region Mumbai (ap-south-1). **Both** Render services use the same database, so dev and prod share data and the same Finance PIN.
- **Settings it reads (names only):** `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`. The "URL" is the database address and the "token" is its password. Both come from the database's **REST API** section in the Upstash console. Both Render services need both values.
- **Dashboard:** https://console.upstash.com
- **Free limits that matter:** 1 free database, 250 MB data, 500,000 commands per month, 10 GB bandwidth.
- **If unused:** Upstash sends a warning email after about 15 days with no requests, another about 7 days later, and **deletes the database at about 30 days**. Upstash keeps a backup you can restore into a new database from the console, but the old address and token stop working.
- **If it gets deleted:** create a new free database, copy the new REST URL and token into **both** Render services, save (Render restarts), then run the Keepalive job once. You will need to set the Finance PIN again in the app.
- **Memory trick:** **U for "Use it or lose it".** 30 days of silence and it is gone.

### 4.5 Google Cloud: service account and Sheets API (Finance data)

- **What it is:** a Google "robot user" (service account) with a JSON key file, plus the Google Sheets API switched on in a Google Cloud project.
- **Why we use it:** the backend can read your private finance Sheet without your personal Google password, and with **Viewer** access only.
- **How we use it:** the Sheet is shared with the service account's email as Viewer. Render loads the JSON key and reads the tabs. Details: [FINANCE_PAGE.md](./FINANCE_PAGE.md).
- **Settings it reads (names only):** `GOOGLE_SERVICE_ACCOUNT_JSON`, `FINANCE_SHEET_ID`, `FINANCE_ALLOWED_EMAILS`.
- **Dashboard:** https://console.cloud.google.com (IAM & Admin → Service Accounts)
- **Free limits that matter:** reading a Sheet costs nothing at this size.
- **If unused:** Google does not switch off a service account or key for being idle.
- **Watch out:** Google can **automatically disable a service account key that it finds leaked in public**, for example in a public GitHub repo (on by default since mid-2024). This repo is public, so the key must only ever be in Render settings. If the Finance page suddenly says it cannot read the Sheet, check in the Cloud console that the key is still enabled.
- **Memory trick:** **G for Guest pass.** The robot can look at the Sheet but never write.

### 4.6 Gemini API (Google AI Studio)

- **What it is:** Google's AI model, called over the internet with an API key.
- **Why we use it:** writes the intraday analysis, end-of-day outlook, AI snapshots and the Data & AI Pulse summary.
- **How we use it:** Render calls Gemini, tries a list of models if one fails, and saves good answers in Upstash so it does not ask twice.
- **Settings it reads (names only):** `GEMINI_API_KEY`.
- **Dashboard:** https://aistudio.google.com (API keys, and the rate limit page)
- **Free limits that matter:** limits per minute and per day, set per Google Cloud project (not per key), and they differ by model. Daily limits reset at midnight Pacific time (about 13:30 IST). When a limit is hit, the AI panel shows a fallback message until the limit resets.
- **If unused:** nothing happens to the key.
- **Memory trick:** **Gemini = the Ghost-writer.** It only writes text; it stores nothing.

### 4.7 GitHub Actions (the alarm clock)

- **What it is:** free timed jobs that run from `.github/workflows/` at the repo root.
- **Why we use it:** Render sleeps, so something outside must wake it at market times and keep Supabase and Upstash "in use".
- **How we use it:**

  | Workflow file | When (IST) | What it does |
  |---------------|-----------|--------------|
  | `stock-intelligence-keepalive.yml` | Mon, Wed, Fri ~09:45 | Wakes prod + dev Render, calls `/health/keepalive`, which pings Supabase and writes a small key in Upstash |
  | `stock-intelligence-checkpoint-capture.yml` | Weekdays, market hours | Wakes Render and saves the checkpoint timeline |
  | `stock-intelligence-ai-snapshot.yml` | Weekdays 10:00, 14:30, 15:30 | Saves AI snapshots |
  | `stock-intelligence-career-pulse.yml` | Daily 08:00 | Makes the weekly Data & AI Pulse learning report (skips once the week has one) |
  | `stock-intelligence-heartbeat.yml` | 1st of each month ~09:00 | Commits today's date to `.github/heartbeat.txt` on `main`, so the repo never goes 60 days without activity |
  | `stock-intelligence-ci.yml` | On push / pull request | Build and test checks |

  GitHub often starts timed jobs late, sometimes by several hours. That is normal on the free plan.
  Because of that, the 10:00 and 14:30 AI snapshots no longer depend on GitHub alone: a Vercel Cron wake-up and a market-hours keepalive inside the backend hold Render awake on trading days. See **What holds the 10:00 and 14:30 AI snapshots in place** in `KEEP_SERVICES_RUNNING.md`.
- **Secrets it reads (names only):** `CHECKPOINT_CRON_PROD_BASE_URL`, `CHECKPOINT_CRON_PROD_SECRET`, `CHECKPOINT_CRON_DEV_BASE_URL`, `CHECKPOINT_CRON_DEV_SECRET` (repo **Settings → Secrets and variables → Actions**). The base URL is the Render root address only, without `/health`.
- **Dashboard:** https://github.com/rupendra-bukke/Google-Antigravity/actions
- **Free limits that matter:** in a **public** repo, timed jobs are **switched off automatically after 60 days with no repo activity** (no commits). They do not turn back on by themselves. The **Heartbeat** job (added 2026-12-13) prevents this by making one small commit a month. It uses the built-in GitHub token, so it needs no secret.
- **To turn one back on:** Actions tab → click the workflow on the left → **Enable workflow**. Then **Run workflow** once to test it.
- **Memory trick:** **GitHub = the alarm clock.** If the clock's battery dies (60 quiet days), nobody wakes the others.

### 4.8 Services with no account

These need no login, key or upkeep. If one is down, part of the data is just missing for a while.

| Source | Used for |
|--------|----------|
| Yahoo Finance (through the `yfinance` Python library) | Prices and candles |
| NSE and BSE websites | Expiry dates |
| Google News RSS and Economic Times feeds | Headlines for the AI analysis (Data & AI Pulse uses Gemini Google Search grounding) |

---

## 5. What went wrong on 2026-12-13 (and the lesson)

- Upstash deleted the old free database because it had no requests for weeks.
- The Keepalive job had been **failing (red) on every scheduled run since August 2026**. The recent runs show why: it could not reach the Upstash database address. Supabase was fine; only the Upstash part failed. Nobody noticed the red runs.
- A new Upstash database (`stock-app`) was created and put on both Render services. The Keepalive job went green again on 2026-12-13.
- The **Checkpoint Capture** workflow has been **switched off by GitHub** since mid-2026 (60 quiet days). It needs to be turned back on by hand (see section 6).

**Lesson:** a red Keepalive run is a warning that something will be paused or deleted soon. Treat a red run, or an Upstash or Supabase warning email, as "fix this week".

---

## 6. Maintenance checklist

### Right now (one time)

- [ ] Actions tab → **Stock Intelligence Checkpoint Capture** → **Enable workflow**.
- [ ] Make sure GitHub emails you when a workflow fails: GitHub **Settings → Notifications → Actions**, tick email for failed workflows.
- [ ] Make sure the email address on your Upstash and Supabase accounts is one you read. Their warning emails go there.

### Every week (2 minutes)

- [ ] Sign in once on the production app. This proves Vercel, Render and Supabase all work together.
- [ ] Supabase dashboard: project says **Active**. If **Paused**, click Resume the same day.

### Every month (2 minutes)

- [ ] Actions tab: latest **Stock Intelligence Keepalive** and **Stock Intelligence Heartbeat** runs are green, and no workflow says "disabled".
- [ ] Upstash console: the database `stock-app` is listed and shows recent commands.
- [ ] Render dashboard: both services are not suspended, and free hours used are well under 750.

### If you will be away for a long time

- [ ] Nothing extra is needed while the **Heartbeat** job is green: it commits once a month so GitHub keeps the timed jobs on.
- [ ] When you come back, run the monthly checks before anything else.
- [ ] Before you release, note that `main` has one heartbeat commit per month that `dev` does not. A normal dev → main pull request still merges fine.

### When something looks broken

| What you see | Most likely cause | First thing to check |
|--------------|-------------------|----------------------|
| "Cannot reach Supabase" on login | Supabase project paused | Supabase dashboard → Resume |
| Page loads but no data for a minute | Render was asleep | Wait 1 minute, refresh |
| Timeline, AI snapshots or Pulse empty | A GitHub job is red or disabled, or Upstash is gone | Actions tab, then Upstash console |
| Keepalive red with "Name or service not known" for Upstash | Upstash database deleted or address wrong | Section 4.4, "If it gets deleted" |
| Finance page cannot read the Sheet | Service account key disabled, or Sheet no longer shared | Google Cloud console, Sheet sharing |
| Finance asks for a new PIN | Upstash database is new or was emptied | Set the PIN again; see FINANCE_PAGE.md |
| AI panel shows a fallback message | Gemini daily limit reached | Wait for the reset (~13:30 IST) |
| All free Render services suspended | 750 free hours used up | Wait for the 1st of the month; stop any extra pingers |

---

## 7. Where each secret lives (names only)

| Place | Setting names |
|-------|---------------|
| **Render** (both services) | `GEMINI_API_KEY`, `UPSTASH_REDIS_REST_URL`, `UPSTASH_REDIS_REST_TOKEN`, `SUPABASE_URL`, `SUPABASE_PUBLISHABLE_KEY`, `AUTH_REQUIRED`, `CHECKPOINT_CRON_SECRET`, `APP_ENV`, `FINANCE_SHEET_ID`, `GOOGLE_SERVICE_ACCOUNT_JSON`, `FINANCE_ALLOWED_EMAILS`, optional `FINANCE_PIN_HASH`, `FINANCE_PIN_RESET` |
| **Vercel** (Production + Preview) | `BACKEND_URL`, `NEXT_PUBLIC_SUPABASE_URL`, `NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY`, `NEXT_PUBLIC_APP_CHANNEL`, `NEXT_PUBLIC_APP_VERSION` |
| **GitHub** (repo Actions secrets) | `CHECKPOINT_CRON_PROD_BASE_URL`, `CHECKPOINT_CRON_PROD_SECRET`, `CHECKPOINT_CRON_DEV_BASE_URL`, `CHECKPOINT_CRON_DEV_SECRET`, optional `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (failure alerts) |
| **Render prod** (optional, failure alerts) | `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` |

The cron secret on each Render service must match the matching GitHub secret.

---

## 8. Keeping things alive without you (ideas for later, not built yet)

These are recommendations only. Ideas 1 and 2 have been built so far.

1. **Alert on failure, loudly.** *Built on 2026-12-31, off until set up:* every scheduled workflow sends a Telegram message when it fails, and the prod server checks at 15:42 IST on trading days that today's 7 checkpoints and 2 AI snapshots exist, sending one message listing anything missing (`backend/services/alerts.py`). To turn it on: create a bot with Telegram's @BotFather, send it any message, get your chat id, then add `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` to the Render prod service and as GitHub Actions secrets. Test with `POST /api/v1/alerts/test` (cron secret header). `/health` shows `alerts: on/off` and the last daily check.
2. **Stop GitHub's 60-day switch-off.** *Built on 2026-12-13:* `stock-intelligence-heartbeat.yml` commits the date to `.github/heartbeat.txt` on the 1st of each month. Trade-off: one extra commit a month in the history.
3. **A second alarm clock outside GitHub.** A free outside scheduler (for example, cron-job.org) can call `/health/keepalive` twice a week with the `X-Checkpoint-Cron-Secret` header. If GitHub ever switches off the jobs, Supabase and Upstash still get their visits. Keep it to a few calls a week so it does not use up Render's free hours.
4. **Check more things in the keepalive.** Extend `/health/keepalive` to also read one cell from the finance Sheet (catches a disabled service account key early). A Gemini check is possible but uses daily quota, so it should stay optional.
5. **Do not keep Render awake all day.** A pinger every 14 minutes on both services would use about 1,488 hours a month and get every free service suspended. Waking only at market times, as today, is the right pattern.
6. **Make the Finance PIN survive a database loss.** Optionally set `FINANCE_PIN_HASH` on Render (made with `backend/scripts/make_pin_hash.py`). It overrides the Upstash copy, so a new Upstash database would not ask for a new PIN. Trade-off: changing the PIN in the app is then turned off.

---

## 9. Memory tricks, all in one place

| Service | Trick | Rule to remember |
|---------|-------|------------------|
| Vercel | **V = View** | Shows screens, never paused |
| Render | **R = Runner** | Naps after 15 min, wakes in 1 min, 750 h/month shared |
| Supabase | **S = Security guard** | Leaves after 7 quiet days |
| Upstash | **U = Use it or lose it** | Deleted after ~30 quiet days |
| Google service account | **G = Guest pass** | Read-only; disabled if leaked |
| Gemini | **Ghost-writer** | Daily limits reset ~13:30 IST |
| GitHub Actions | **Alarm clock** | Switched off after 60 quiet days; the monthly Heartbeat keeps it wound |

---

## 10. Sources (free-tier rules, checked 2026-12-13)

- Render free plan: https://render.com/docs/free
- Supabase project pausing: https://supabase.com/docs/guides/platform/free-project-pausing
- Upstash Redis FAQ (inactive free databases): https://upstash.com/docs/redis/help/faq
- Upstash Redis pricing: https://upstash.com/pricing/redis
- Vercel Hobby plan: https://vercel.com/docs/plans/hobby
- Gemini API rate limits: https://ai.google.dev/gemini-api/docs/rate-limits
- GitHub, disabling and enabling workflows: https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows
- Google Cloud, service account usage: https://docs.cloud.google.com/iam/docs/service-account-recent-usage
