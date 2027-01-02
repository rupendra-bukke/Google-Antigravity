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
    {"q": "topic:workflow-automation created:>{d45} stars:>40", "area": "AUTOMATION", "kind": "new"},
    {"q": "topic:data-engineering created:>{d45} stars:>40", "area": "DATA", "kind": "new"},
    {"q": "topic:business-intelligence created:>{d60} stars:>25", "area": "DATA", "kind": "new"},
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

# News searches for tools launched in the last week (Google News RSS, no key).
# They catch launches that never reach Hacker News or GitHub search.
LAUNCH_NEWS_QUERIES: list[tuple[str, str]] = [
    ("AUTOMATION", '("workflow automation" OR "open-source automation" OR "n8n alternative" OR "Zapier alternative") (launch OR launches OR released OR "free tier" OR "open source") when:7d'),
    ("AI", '("AI agent" OR "AI assistant" OR MCP OR "LLM") (launches OR released OR "open source" OR "free tier") developer tool when:7d'),
    ("DATA", '("data engineering" OR "data pipeline" OR "analytics" OR "BI tool" OR dashboard) (launches OR released) ("free tier" OR "open source" OR free) when:7d'),
    ("DATA", '(Databricks OR "Microsoft Fabric" OR "Power BI" OR Grafana OR "Azure Data Explorer") (free OR "free edition" OR "free tier" OR preview OR "generally available") when:7d'),
]

# Product Hunt's public feed: new products every day. Optional; skipped if it fails.
PRODUCT_HUNT_FEED = "https://www.producthunt.com/feed"

# How well a candidate fits this stack. Matched in name, description and topics
# (whole words, case ignored). The fit score on each card starts from these.
STACK_TERMS: dict[str, int] = {
    "power bi": 12, "dax": 9, "power query": 8, "microsoft fabric": 10, "fabric": 5,
    "databricks": 12, "pyspark": 10, "spark": 7, "delta lake": 8, "unity catalog": 8,
    "kql": 10, "kusto": 10, "azure data explorer": 10, "grafana": 9, "azure": 4,
    "n8n": 10, "automation": 8, "workflow": 6, "scheduler": 5, "cron": 4, "zapier": 5,
    "sql": 6, "python": 5, "notebook": 5, "etl": 7, "elt": 7, "pipeline": 5, "dbt": 6,
    "dashboard": 6, "analytics": 5, "bi": 5, "semantic layer": 6, "data": 3, "lakehouse": 7,
    "agent": 5, "agents": 5, "mcp": 6, "llm": 4, "rag": 5, "vector": 4, "copilot": 4,
    "fastapi": 4, "next.js": 4, "redis": 4, "postgres": 4, "supabase": 4, "self-hosted": 3,
    "open source": 3, "open-source": 3, "free tier": 4, "free plan": 4, "free": 2,
}

# Broad words that many unrelated projects use. Together they add at most
# GENERIC_CAP points, so a repo tagged "ai, agent, llm, mcp" can't outrank a
# real Power BI or Databricks tool.
GENERIC_TERMS = {
    "agent", "agents", "mcp", "llm", "rag", "vector", "copilot", "data", "free", "free tier",
    "free plan", "open source", "open-source", "self-hosted", "python", "fastapi", "next.js",
    "redis", "postgres", "supabase", "analytics", "dashboard", "pipeline", "notebook", "azure",
}
GENERIC_CAP = 14

# Never pick these, whatever the score.
BLOCK_TERMS = (
    "captcha", "bypass", "undetect", "anti-detect", "stealth scrap", "crypto", "token sale",
    "trading bot", "casino", "betting", "nsfw", "uncensored", "jailbreak", "game", "porn",
    "data broker", "spyware", "keylogger", "ddos",
)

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


# ── What's new in your tools ─────────────────────────────────────────────────
# Release notes for the tools used at work. GitHub releases where the project
# publishes them; news searches for the monthly posts otherwise.
RELEASE_SOURCES: list[dict] = [
    {"id": "powerbi", "name": "Power BI", "kind": "news",
     "query": '"Power BI" ("feature summary" OR "what\'s new" OR update OR release) when:35d',
     "home_url": "https://learn.microsoft.com/en-us/power-bi/fundamentals/desktop-latest-update"},
    {"id": "databricks", "name": "Databricks", "kind": "news",
     "query": 'Databricks ("release notes" OR announces OR "now available" OR "generally available" OR "public preview") when:35d',
     "home_url": "https://docs.databricks.com/aws/en/release-notes/product/"},
    {"id": "grafana", "name": "Grafana", "kind": "github", "repo": "grafana/grafana",
     "home_url": "https://grafana.com/docs/grafana/latest/whatsnew/"},
    {"id": "n8n", "name": "n8n", "kind": "github", "repo": "n8n-io/n8n",
     "home_url": "https://docs.n8n.io/release-notes/"},
]

# ── Free learning offers ─────────────────────────────────────────────────────
LEARNING_NEWS_QUERIES: list[str] = [
    '("Microsoft Learn" OR "Cloud Skills Challenge" OR "free exam voucher" OR "free certification voucher") (Fabric OR "Power BI" OR Azure OR "data engineer" OR AI) when:30d',
    'Databricks ("free training" OR "free certification" OR "Free Edition" OR "learning festival" OR "free voucher") when:30d',
    '("free course" OR "free training" OR "free bootcamp" OR "free workshop") ("data engineering" OR PySpark OR KQL OR Grafana OR n8n OR "AI agents" OR SQL) when:30d',
]

# ── Free AI APIs ─────────────────────────────────────────────────────────────
# Official pages of LLM APIs with a free tier. Checked daily like the tools the
# app runs on; a page that can't be read shows "Couldn't read".
AI_API_PAGES: list[dict] = [
    {"id": "gemini-api", "name": "Google Gemini API", "label": "Rate limits", "url": "https://ai.google.dev/gemini-api/docs/rate-limits"},
    {"id": "groq", "name": "Groq", "label": "Rate limits", "url": "https://console.groq.com/docs/rate-limits"},
    {"id": "mistral", "name": "Mistral AI", "label": "Pricing", "url": "https://mistral.ai/pricing"},
    {"id": "cloudflare-ai", "name": "Cloudflare Workers AI", "label": "Pricing", "url": "https://developers.cloudflare.com/workers-ai/platform/pricing/"},
    {"id": "github-models", "name": "GitHub Models", "label": "Rate limits", "url": "https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models"},
    {"id": "huggingface", "name": "Hugging Face Inference", "label": "Pricing", "url": "https://huggingface.co/docs/inference-providers/pricing"},
    {"id": "openrouter", "name": "OpenRouter (free models)", "label": "FAQ", "url": "https://openrouter.ai/docs/faq"},
]
AI_API_NEWS_QUERY = '("free tier" OR "free API" OR "rate limit" OR "free quota") (LLM OR "AI model" OR Gemini OR Groq OR Mistral OR OpenRouter) API when:14d'

# ── Your own watch list ──────────────────────────────────────────────────────
# Quick-add suggestions on the page. The user can also add any https page.
WATCH_PRESETS: list[dict] = [
    {"name": "Databricks Free Edition", "url": "https://docs.databricks.com/aws/en/getting-started/free-edition"},
    {"name": "Grafana Cloud free tier", "url": "https://grafana.com/pricing/"},
    {"name": "Microsoft Fabric trial", "url": "https://learn.microsoft.com/en-us/fabric/fundamentals/fabric-trial"},
    {"name": "n8n", "url": "https://n8n.io/pricing/"},
    {"name": "Power BI", "url": "https://www.microsoft.com/en-us/power-platform/products/power-bi/pricing"},
]
WATCH_MAX_PER_USER = 10
