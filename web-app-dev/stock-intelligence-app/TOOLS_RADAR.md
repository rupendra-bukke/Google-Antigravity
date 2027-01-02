# Tools Radar

A page in the app (first item in the left menu, route `/tools`) for a BI developer becoming an AI-enabled analytics engineer.

It is not Data & AI Pulse. Pulse answers "what should I learn next?". Tools Radar answers "what free tools exist right now, and how can I use or learn them?".

## Requirement

Each week the page answers these questions:

1. **New this week:** is there a new free tool (automation like n8n, data / BI, AI, small web apps) that I could use for Power BI, Databricks / PySpark, Grafana with ADX / KQL, or my own web app? No genuinely useful new free tool should be missed.
2. **Learn:** which established free tools and GitHub repos should I learn from, and what is my first step?
3. **Watch:** is anything I depend on about to stop being free? That covers the tools my app runs on, the free AI APIs, and the free tools I put on my own watch list.
4. **What's new in my tools:** what changed this month in Power BI, Databricks, Grafana and n8n that matters for my work?
5. **Free learning:** which free courses, vouchers, challenges or free editions are open right now for my stack?

The page learns from me: Save, Tried and Not for me on any card shape next week's picks, and "not for me" items never come back.

Each new tool gets a short card: what it is, its free tier and the catch, which part of my stack it fits, how it helps, what to do first, and its links (site, GitHub, discussion).

A good pick has a real free tier or is open source, fits my stack, can be tried in under an hour, isn't hype, and hasn't been shown in the last 8 weeks.

Freshness: a new edition every Monday; latest finds and the official free-plan check every day.

## What the page shows

| Tab | What is in it | How often |
|---|---|---|
| New this week | Up to 5 new free tools, best fit first, each with a fit score (0-100) | Weekly edition |
| Worth knowing | 2 to 3 established free tools you may not know yet | Weekly edition |
| GitHub repos | 4 to 6 repos: learning repos, curated lists, templates and tools for your stack | Weekly edition |
| Tool updates | Up to 3 updates each for Power BI, Databricks, Grafana and n8n, with why they matter | Weekly edition |
| Learning offers | Up to 4 free courses, vouchers, challenges or free editions, with a deadline when stated | Weekly edition |
| AI APIs | This week's free LLM API news, and the daily check of 7 providers' official limit pages | Check daily, summary weekly |
| Your tools | Free-plan status of GitHub, Vercel, Render, Supabase, Upstash and Gemini: official page check, changed lines, and headlines. Below it, your own watch list (up to 10 pages, with quick-add buttons) | Official check daily, summary weekly |
| Saved | Everything you marked Save, Tried or Not for me | When you mark |
| Latest finds | New tools (scored), new repos and free-for.dev list edits, not reviewed | Daily |

## Fit score

Rule based, no AI (`fit_score` in `backend/services/tools_radar.py`). Up to 60 points for matching the stack words in `STACK_TERMS` (Power BI, Databricks, KQL, Grafana, n8n and so on), where broad words like "AI", "agent" or "open source" add at most 14 together. Up to 20 points for attention (GitHub stars or Hacker News points) and up to 20 for freshness, both scaled down when the stack fit is weak. Anything in `BLOCK_TERMS` (captcha bypass, crypto bots, games and similar) scores 0. Gemini sees the score as a hint and picks from the best 40.

## Official free-plan check

`backend/services/tools_radar_freetier.py` reads each tool's own pricing page and free-plan page every day (12 pages), keeps only the lines that state a limit or rule (a number plus words like free, hours, GB, requests, pause), and compares them with the last saved copy. Added or removed lines are saved as an official change for 60 days and shown on the Your tools tab. The first run saves a baseline, so changes show from the second day. Pages built only by scripts, or that block the check, show "Couldn't read". News headlines can only make a tool "Watch"; a confirmed change needs the official page.

## Where the data comes from (all free, no keys)

| Source | Used for | Limit |
|---|---|---|
| GitHub Search API | New repos (AI agents, MCP, LLM, self-hosted), active repos for n8n, Databricks, PySpark, Power BI, Microsoft Fabric, KQL / Azure Data Explorer, Grafana, data engineering, and curated "awesome" lists (Power BI, Databricks, Spark, data engineering, n8n, MCP servers) | 10 searches a minute without a token. The scan spaces its 23 searches out (about 2.5 minutes). Optional Render setting `TOOLS_RADAR_GITHUB_TOKEN` (a read-only token) makes it faster. |
| Google News RSS (launch searches) | Tools launched in the last week for automation, AI, data / BI, and Databricks / Fabric / Power BI / Grafana free offers | No key |
| GitHub releases + news searches | Release notes: GitHub releases for Grafana and n8n; news searches for the monthly Power BI and Databricks posts | About 2 GitHub API calls a run |
| Google News RSS (learning searches) | Free courses, vouchers, challenges and free editions for Fabric, Power BI, Azure, Databricks, PySpark, KQL, Grafana, n8n, AI agents | No key |
| Official AI API limit pages | Gemini, Groq, Mistral, Cloudflare Workers AI, GitHub Models, Hugging Face, OpenRouter | 7 page reads a day |
| Your watch list pages | Pages you add, checked like the rest. Only public https pages are accepted, checked again on every redirect | Up to 30 page reads a day across users |
| Product Hunt feed | New products of the last week (optional; skipped if the feed fails) | No key |
| Official pricing and free-plan pages | The daily free-plan check for the tools the app runs on | 12 page reads a day |
| Hacker News search (Algolia) | Show HN launches from the last 10 days; "free tier" stories from the last 14 days | No key, generous limits |
| free-for.dev list | Catalog of established free tools; its last 14 days of commits show tools added, removed or with a changed free tier | Raw file: no limit. Commits: about 10 GitHub API calls a run (60 an hour without a token) |
| Google News RSS | Pricing and free-tier news for each tool the app runs on | No key |

Gemini (one call per weekly edition) only picks and explains from these candidates. Links, stars and dates come from the sources, not the model. A tool's status only shows "Watch" or "Changed" when a real headline, list edit or HN story backs it.

## When it runs

- **Daily:** the Career Pulse GitHub workflow (08:00 IST) calls `POST /api/v1/tools-radar/cron-generate` after Pulse. It returns at once and the scan runs in the background (about 2 minutes). No AI on most days.
- **Weekly edition:** the first run on or after Monday 08:00 IST builds the edition (one Gemini call).
- **Backup:** the backend scheduler runs the same job at 09:10 IST if the server is awake, and a server restart catches up if today's scan or this week's edition is missing.
- **Refresh now** in the app starts a full scan + new edition, once every 6 hours.

Items shown in an edition are not picked again for 8 weeks, so each week brings new things.

## Save, Tried and Not for me

Each card has three buttons. Marks are kept per user in Upstash (`tools_radar:user:v1:marks:*`). The weekly prompt is told what was saved or tried and what was "not for me", and "not for me" items are dropped from future candidates. The Saved tab lists everything marked.

New routes: `POST /api/v1/tools-radar/mark` (`key`, `name`, `url`, `kind`, `status`: saved, tried, dismissed or clear), `POST /api/v1/tools-radar/watchlist` (`name`, `url`), `POST /api/v1/tools-radar/watchlist/remove` (`url`). `GET /api/v1/tools-radar` now also returns the user's marks and watch list.

## Where it is kept

Upstash Redis keys `tools_radar:v3:*`, official check `tools_radar:freetier:v1:*` (edition per ISO week for 21 days, latest edition for 60 days, latest finds for 3 days, shown history for 120 days). Dev and prod share the same Upstash database, so they show the same edition. A few small reads and writes a day, far inside the free 500,000 commands a month.

## Change what it looks for

Edit `backend/services/tools_radar_profile.py`: the tools in use and their free rules, interests, GitHub searches, free-for.dev sections and relevant words. Keep it to tools and skills (public repo).

## Files

- `backend/services/tools_radar.py`: collection, ranking prompt, cache
- `backend/services/tools_radar_profile.py`: what to look for (stack words, searches, launch news, blocked words)
- `backend/services/tools_radar_freetier.py`: the daily official free-plan page check (app tools, AI APIs, watch lists)
- `backend/services/tools_radar_user.py`: marks and watch lists per user, and the public-https check for watch list pages
- `backend/tests/test_tools_radar.py`: tests for the fit score, page check and status rules
- `backend/routers/tools_radar.py`: `GET /api/v1/tools-radar`, `POST /api/v1/tools-radar/refresh`
- `backend/main.py`: scheduler job, startup catch-up, cron endpoint
- `frontend/src/app/tools/page.tsx`: the page
