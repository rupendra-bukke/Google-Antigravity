"""
What the weekly Tools Radar checks against: the free tools this app runs on,
the areas to look in, and the search queries for GitHub and news.

Edit this file to change what the radar looks for.

This repo is public. Keep this file to tools and skills only: no names, emails,
employer names, internal project names, tokens or personal amounts.
"""

from __future__ import annotations

# Areas used for filters on the page. Keep ids short and stable.
AREAS: dict[str, str] = {
    "BUILD": "Build & Deploy",
    "DATA": "Data & BI",
    "AUTOMATION": "Automation",
    "AI": "AI",
    "LEARNING": "Learning",
}

# Free tools the app runs on today. "free_rule" is what this app relies on,
# copied from SERVICES_AND_MAINTENANCE.md (checked 2026-12-13).
IN_USE_TOOLS: list[dict] = [
    {
        "id": "github",
        "name": "GitHub + Actions",
        "use": "Code, the dev/main flow and the timed jobs that wake the backend",
        "free_rule": "Timed jobs in a public repo switch off after 60 days with no commits. The monthly Heartbeat job prevents this.",
        "pricing_url": "https://github.com/pricing",
        "docs_url": "https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows",
        "keywords": ["github actions", "github free", "github copilot free", "github pricing"],
        "news_query": '("GitHub Actions" OR "GitHub free plan" OR "Copilot Free") (pricing OR free OR limit OR minutes)',
    },
    {
        "id": "vercel",
        "name": "Vercel",
        "use": "Hosts the website (dev preview link and the live link)",
        "free_rule": "Hobby plan: 100 deployments a day, 1 million function calls and 100 GB data a month. Personal, non-commercial use.",
        "pricing_url": "https://vercel.com/pricing",
        "docs_url": "https://vercel.com/docs/plans/hobby",
        "keywords": ["vercel"],
        "news_query": 'Vercel (Hobby OR pricing OR "free tier" OR "free plan")',
    },
    {
        "id": "render",
        "name": "Render",
        "use": "Runs the Python backend (prod and dev)",
        "free_rule": "Sleeps after 15 minutes idle, wakes in about a minute. 750 free hours a month for the whole account.",
        "pricing_url": "https://render.com/pricing",
        "docs_url": "https://render.com/docs/free",
        "keywords": ["render.com", "render free", "render pricing"],
        "news_query": '"Render.com" OR ("Render" hosting (pricing OR "free tier" OR "free plan"))',
    },
    {
        "id": "supabase",
        "name": "Supabase",
        "use": "Login for the app",
        "free_rule": "A free project pauses after about 7 days of low activity. The keepalive job prevents this.",
        "pricing_url": "https://supabase.com/pricing",
        "docs_url": "https://supabase.com/docs/guides/platform/free-project-pausing",
        "keywords": ["supabase"],
        "news_query": 'Supabase (pricing OR "free tier" OR "free plan" OR pause)',
    },
    {
        "id": "upstash",
        "name": "Upstash Redis",
        "use": "Saved snapshots, AI cache, reports and the Finance PIN",
        "free_rule": "1 free database, 250 MB, 500,000 commands a month. Deleted after about 30 days with no requests.",
        "pricing_url": "https://upstash.com/pricing/redis",
        "docs_url": "https://upstash.com/docs/redis/help/faq",
        "keywords": ["upstash"],
        "news_query": 'Upstash (pricing OR "free tier" OR "free plan" OR Redis)',
    },
    {
        "id": "gemini",
        "name": "Gemini API",
        "use": "Writes the AI analysis, Data & AI Pulse and this radar",
        "free_rule": "Free tier with per-minute and per-day limits per Google Cloud project. Daily limits reset around 13:30 IST.",
        "pricing_url": "https://ai.google.dev/gemini-api/docs/pricing",
        "docs_url": "https://ai.google.dev/gemini-api/docs/rate-limits",
        "keywords": ["gemini api", "ai studio", "gemini free tier"],
        "news_query": '"Gemini API" ("free tier" OR "rate limit" OR pricing OR quota)',
    },
]

# What the person wants tools for, in plain words, for the ranking prompt.
INTERESTS = [
    "Free hosting, databases, schedulers and dev tools for small personal web apps (Next.js, FastAPI)",
    "Data engineering and BI: Databricks (incl. Free Edition), PySpark, Delta Lake, Power BI, DAX, Microsoft Fabric",
    "Curated 'awesome' lists for Power BI, Databricks, Spark, data engineering, n8n and MCP servers",
    "Real-time analytics: Grafana, Azure Data Explorer, KQL",
    "Automation and workflows: n8n and similar, scheduled jobs, alerts",
    "AI: LLM APIs with a free tier, AI agents, MCP servers, RAG, AI coding helpers",
    "Learning: free courses, practice datasets, sandboxes and learning repos for SQL, Python and PySpark",
]

# GitHub repository searches. {d45}/{d60}/{d90} are filled with dates.
# "new" = created recently (fresh projects); "learn" = active, well-starred repos;
# "list" = curated "awesome" lists (link collections, often the best place to learn).
# Without a token GitHub allows 10 searches a minute, so each extra search adds
# about 6.5 seconds to the daily scan.
GITHUB_QUERIES: list[dict] = [
    {"q": "topic:mcp created:>{d45} stars:>80", "area": "AI", "kind": "new"},
    {"q": "topic:ai-agents created:>{d45} stars:>80", "area": "AI", "kind": "new"},
    {"q": "topic:llm created:>{d45} stars:>150", "area": "AI", "kind": "new"},
    {"q": "topic:self-hosted created:>{d45} stars:>60", "area": "BUILD", "kind": "new"},
    {"q": "topic:n8n pushed:>{d60} stars:>40", "area": "AUTOMATION", "kind": "learn"},
    {"q": "topic:databricks pushed:>{d60} stars:>30", "area": "DATA", "kind": "learn"},
    {"q": "topic:pyspark pushed:>{d60} stars:>60", "area": "DATA", "kind": "learn"},
    {"q": "\"power bi\" in:name,description pushed:>{d60} stars:>60", "area": "DATA", "kind": "learn"},
    {"q": "kql OR \"kusto query\" in:name,description pushed:>{d60} stars:>25", "area": "DATA", "kind": "learn"},
    {"q": "topic:grafana pushed:>{d60} stars:>200", "area": "DATA", "kind": "learn"},
    {"q": "topic:data-engineering pushed:>{d60} stars:>400", "area": "LEARNING", "kind": "learn"},
    {"q": "\"microsoft fabric\" in:name,description pushed:>{d60} stars:>40", "area": "DATA", "kind": "learn"},
    {"q": "\"azure data explorer\" in:name,description pushed:>{d90} stars:>15", "area": "DATA", "kind": "learn"},
    {"q": "topic:kusto pushed:>{d60} stars:>20", "area": "DATA", "kind": "learn"},
    {"q": "awesome-power-bi in:name stars:>50", "area": "LEARNING", "kind": "list"},
    {"q": "awesome-databricks in:name stars:>30", "area": "LEARNING", "kind": "list"},
    {"q": "awesome-spark in:name stars:>100", "area": "LEARNING", "kind": "list"},
    {"q": "awesome in:name topic:data-engineering stars:>300", "area": "LEARNING", "kind": "list"},
    {"q": "awesome in:name n8n stars:>100", "area": "AUTOMATION", "kind": "list"},
    {"q": "awesome in:name topic:mcp stars:>500", "area": "AI", "kind": "list"},
]

# free-for.dev sections worth sampling for "worth knowing" picks.
CATALOG_SECTIONS = [
    "APIs, Data, and ML",
    "CI and CD",
    "Code Generation",
    "Monitoring",
    "Generative AI",
    "PaaS",
    "BaaS",
    "Low-code Platform",
    "Web Hosting",
    "Managed Data Services",
    "Analytics, Events and Statistics",
    "IDE and Code Editing",
    "Education and Career Development",
    "Log Management",
    "Messaging and Streaming",
]

# Words that make a Show HN post worth a look for this stack.
RELEVANT_WORDS = [
    "ai", "llm", "agent", "mcp", "gpt", "claude", "gemini", "rag", "vector",
    "data", "sql", "postgres", "database", "spark", "python", "notebook",
    "dashboard", "analytics", "bi", "chart", "grafana", "metrics", "kql",
    "etl", "pipeline", "workflow", "automation", "cron", "scheduler", "n8n",
    "deploy", "hosting", "serverless", "self-host", "open source", "open-source",
    "free", "api", "redis", "cli", "devtool", "github", "next.js", "fastapi",
]


def in_use_block() -> str:
    return "\n".join(
        f"- {t['id']}: {t['name']}, used for: {t['use']}. Free rule we rely on: {t['free_rule']}"
        for t in IN_USE_TOOLS
    )


def interests_block() -> str:
    return "\n".join(f"- {i}" for i in INTERESTS)
