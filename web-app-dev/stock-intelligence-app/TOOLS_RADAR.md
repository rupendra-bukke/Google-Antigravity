# Tools Radar

A page in the app (left menu: **Tools Radar**, route `/tools`) that finds free tools, useful GitHub repos and changes to the free tiers this app runs on.

It is not Data & AI Pulse. Pulse answers "what should I learn next?". Tools Radar answers "what free tools exist right now, and how can I use or learn them?".

## What the page shows

| Tab | What is in it | How often |
|---|---|---|
| Top picks | Up to 5 new tools launched or added to a free list in the last 2 weeks | Weekly edition |
| Worth knowing | 2 to 3 established free tools you may not know yet | Weekly edition |
| GitHub repos | 4 to 6 repos: learning repos, templates and new tools for your stack | Weekly edition |
| Your tools | Free-tier status of GitHub, Vercel, Render, Supabase, Upstash and Gemini | Weekly edition |
| Latest finds | Raw new repos, Show HN launches and free-for.dev list edits, not reviewed | Daily |

Each tool card has: what it does, the free tier, the catch, how it helps you, 2 or 3 steps to start, and a link. Each repo card has stars, language, last update, why it is useful and how to use it.

## Where the data comes from (all free, no keys)

| Source | Used for | Limit |
|---|---|---|
| GitHub Search API | New repos (AI agents, MCP, LLM, self-hosted), active repos for n8n, Databricks, PySpark, Power BI, Microsoft Fabric, KQL / Azure Data Explorer, Grafana, data engineering, and curated "awesome" lists (Power BI, Databricks, Spark, data engineering, n8n, MCP servers) | 10 searches a minute without a token. The scan spaces its 20 searches out (about 2 minutes). Optional Render setting `TOOLS_RADAR_GITHUB_TOKEN` (a read-only token) makes it faster. |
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

## Where it is kept

Upstash Redis keys `tools_radar:v2:*` (edition per ISO week for 21 days, latest edition for 60 days, latest finds for 3 days, shown history for 120 days). Dev and prod share the same Upstash database, so they show the same edition. A few small reads and writes a day, far inside the free 500,000 commands a month.

## Change what it looks for

Edit `backend/services/tools_radar_profile.py`: the tools in use and their free rules, interests, GitHub searches, free-for.dev sections and relevant words. Keep it to tools and skills (public repo).

## Files

- `backend/services/tools_radar.py`: collection, ranking prompt, cache
- `backend/services/tools_radar_profile.py`: what to look for
- `backend/routers/tools_radar.py`: `GET /api/v1/tools-radar`, `POST /api/v1/tools-radar/refresh`
- `backend/main.py`: scheduler job, startup catch-up, cron endpoint
- `frontend/src/app/tools/page.tsx`: the page
