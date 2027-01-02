// "About this app" page: the written overview (top half of /about).
// This page is public (portfolio), so keep it to how the app is built.
// Never add secrets, emails, Sheet IDs, amounts or private-page contents here.
// Update this file when a big change ships (new page, new service, new job).

export const ABOUT_INTRO = {
    name: "Trade-Craft",
    tagline: "Indian market intelligence desk, built and run on free tiers",
    summary:
        "A personal web app that reads live NIFTY 50, BANK NIFTY and SENSEX data, works out multi-timeframe signals, saves a snapshot of the market seven times a day and adds an AI read of the session. Around it sit learning tools: a weekly Data & AI Pulse report, a Tools Radar for free tools, and this page, which keeps checking whether the app's own stack is still the right one.",
    builtBy:
        "Built by a BI developer as a hands-on project in full-stack, data engineering and applied AI. Every part is written, deployed and maintained from a normal dev -> test -> prod flow.",
};

export const ABOUT_STATS: Array<{ label: string; value: string }> = [
    { label: "Started", value: "Feb 2026" },
    { label: "Pages", value: "8" },
    { label: "Timed jobs", value: "20+" },
    { label: "Running cost", value: "₹0 / month" },
];

export interface AboutPage {
    name: string;
    what: string;
    access?: "public" | "signed-in" | "owner";
}

export const ABOUT_PAGES: AboutPage[] = [
    { name: "Tools Radar", what: "Free tools, AI tools and GitHub repos that fit the owner's stack, a daily official free-plan check of the services the app runs on, and a weekly pick." },
    { name: "Trading Desk", what: "Live index view: indicators (EMA, RSI, VWAP, MACD, Bollinger), a multi-timeframe decision, an AI decision panel, expiry info and the seven-checkpoint timeline for the day." },
    { name: "Watchlist", what: "Search any NSE stock and see the same analysis for it." },
    { name: "History", what: "Saved checkpoints and AI snapshots from past sessions." },
    { name: "Data & AI Pulse", what: "A weekly learning-strategy report: AI and data-platform news checked against a skills roadmap, ending in a clear change or no-change decision." },
    { name: "Private page", what: "An owner-only page, hidden from other accounts and locked with a PIN, that reads one Google Sheet through a read-only service account.", access: "owner" },
    { name: "Settings", what: "Display and refresh preferences." },
    { name: "About this app", what: "This page: how the app is built, and a monthly review of whether each tool is still the right choice.", access: "public" },
];

export interface AboutStackItem {
    layer: string;
    name: string;
    job: string;
}

export const ABOUT_STACK: AboutStackItem[] = [
    { layer: "Frontend", name: "Next.js (App Router), React, TypeScript", job: "All pages; an /api rewrite passes calls to the backend with the login token." },
    { layer: "Frontend", name: "Tailwind CSS, TradingView Lightweight Charts", job: "Dark trading-desk design and candlestick charts." },
    { layer: "Hosting", name: "Vercel (Hobby)", job: "Builds and hosts the website: a dev preview link from the dev branch and the live link from main." },
    { layer: "Backend", name: "Python, FastAPI, Uvicorn", job: "REST API for analysis, checkpoints, reports and jobs." },
    { layer: "Hosting", name: "Render (free web service)", job: "Runs the backend: one service for prod (main) and one for dev (dev)." },
    { layer: "Data", name: "yfinance, pandas, NumPy", job: "Free market candles and the indicator and signal maths." },
    { layer: "Auth", name: "Supabase Auth", job: "Email sign-in; the backend checks each request's token. Sign-ups are off." },
    { layer: "Storage", name: "Upstash Redis (serverless)", job: "Saved checkpoints, AI snapshots, reports and settings, with time limits per key." },
    { layer: "AI", name: "Google Gemini API", job: "AI market reads, the weekly learning report, Tools Radar picks and the monthly stack review." },
    { layer: "Operations", name: "GitHub Actions, APScheduler, Vercel Cron", job: "CI on every push and the timed jobs that wake the free backend and run captures." },
];

export const ABOUT_FLOW: Array<{ step: string; detail: string }> = [
    { step: "Sign in", detail: "The browser signs in with Supabase and gets a short-lived token." },
    { step: "Ask", detail: "Each page calls /api on the same site; Vercel forwards it to the FastAPI backend with the token." },
    { step: "Check", detail: "The backend checks the token with Supabase, then reads Upstash first (cache and saved snapshots)." },
    { step: "Fetch and compute", detail: "On a cache miss it pulls candles from Yahoo Finance, computes indicators with pandas and, where needed, asks Gemini for a short AI read." },
    { step: "Save", detail: "Results go back to Upstash with a time limit, so the next visit and the History page are fast and free." },
    { step: "Run on time", detail: "Timed jobs (in-app scheduler, GitHub Actions, Vercel Cron) wake the backend and capture checkpoints and reports even when nobody has the app open." },
];

export const ABOUT_JOBS: Array<{ group: string; items: string[] }> = [
    {
        group: "In the backend (APScheduler, IST)",
        items: [
            "7 market checkpoints on trading days: 09:15, 09:30, 10:00, 11:30, 13:00, 14:00, 15:00",
            "AI snapshots at 10:00 and 14:30, end-of-day outlook at 15:35",
            "Missing-slot fill at 15:31 and 15:36, missing-data check at 15:42",
            "Self-wake every 10 minutes from 08:30 to 15:45 on trading days (prod)",
            "Daily checks for the weekly Pulse report, Tools Radar and this monthly review",
        ],
    },
    {
        group: "GitHub Actions",
        items: [
            "Checkpoint capture and AI snapshot runs on trading days (backup for the in-app scheduler)",
            "08:00 IST daily run: weekly Pulse report, Tools Radar scan and the monthly stack review",
            "Keepalive three times a week so free services stay active",
            "Monthly heartbeat commit so GitHub keeps the timed jobs switched on",
            "CI on every push: Python tests, TypeScript check and frontend tests",
        ],
    },
    {
        group: "Vercel Cron",
        items: ["Two weekday wake calls to the backend before the market opens and at midday"],
    },
];

export const ABOUT_PRACTICES: string[] = [
    "Two environments: work lands on dev, is tested on the dev app, and goes to prod only by a reviewed pull request.",
    "Secrets live only in Render, Vercel and GitHub settings, never in the public repo.",
    "Exact package versions are pinned; upgrades are tested on dev first.",
    "Automated tests run in CI on every push (Python and frontend).",
    "All times are handled in IST, with the official NSE holiday calendar.",
    "Failure alerts to Telegram are built in and switch on once their settings are added.",
];

export const ABOUT_TIMELINE: Array<{ when: string; what: string }> = [
    { when: "Feb 2026", what: "First version: FastAPI backend with a multi-timeframe decision engine, Next.js frontend, Render + Vercel, and the daily checkpoint board on Upstash and APScheduler." },
    { when: "Aug 2026", what: "Supabase sign-in, first CI pipeline, project docs and the trader journey tracks." },
    { when: "Nov 2026", what: "Terminal-style layout refresh." },
    { when: "Dec 12-13, 2026", what: "Private owner-only page with a PIN lock, services and upkeep guide, monthly heartbeat job." },
    { when: "Dec 16-21, 2026", what: "Gemini retries, end-of-day outlooks only after the close, backend kept awake for the 14:30 snapshot, all jobs moved to IST." },
    { when: "Dec 30, 2026", what: "New logo, Data & AI Pulse weekly learning report, Tools Radar, Trading Desk rename and watchlist stock search." },
    { when: "Dec 31, 2026", what: "Whole-app review: 2027 NSE holiday calendar, locked job endpoints, prod-only jobs, pinned packages, failure alerts and automated tests." },
    { when: "Jan 2027", what: "About this app page with a monthly stack review." },
];
