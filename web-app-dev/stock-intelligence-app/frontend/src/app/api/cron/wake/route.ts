/**
 * Wake-up call for the free Render backends, run by Vercel Cron (see vercel.json).
 *
 * GitHub's scheduled jobs can start hours late, and Render's free plan sleeps
 * after about 15 minutes without traffic, so the 10:00 and 14:30 IST AI
 * snapshots were missed. Vercel calls this route once in the morning and once
 * before 14:30 IST on weekdays. Once awake, the backend keeps itself up until
 * 15:45 IST (backend/services/market_keepalive.py), so its own 14:30 job runs.
 *
 * Vercel runs cron jobs only on the production deployment. On the Hobby plan a
 * job starts at some point within the hour it is set for.
 *
 * Optional Vercel settings:
 * - WAKE_BACKEND_URLS: comma-separated backend root URLs to wake. Defaults to
 *   the prod and dev Render APIs listed in KEEP_SERVICES_RUNNING.md.
 * - CRON_SECRET: when set, Vercel sends it and this route rejects other callers.
 */

export const dynamic = "force-dynamic";
export const maxDuration = 60;

const DEFAULT_WAKE_URLS = [
    "https://stock-intelligence-api.onrender.com",
    "https://stock-intelligence-api-dev.onrender.com",
];

type WakeResult = { url: string; ok: boolean; status?: number; ms: number; error?: string };

async function wake(baseUrl: string): Promise<WakeResult> {
    const started = Date.now();
    const url = `${baseUrl.replace(/\/+$/, "")}/health`;
    try {
        const res = await fetch(url, {
            cache: "no-store",
            headers: { "User-Agent": "trade-craft-vercel-cron" },
            signal: AbortSignal.timeout(55_000),
        });
        return { url: baseUrl, ok: res.ok, status: res.status, ms: Date.now() - started };
    } catch (err) {
        // A timeout still counts as a wake: Render starts the server as soon as the
        // request arrives, even if it takes longer than we wait.
        return { url: baseUrl, ok: false, ms: Date.now() - started, error: String(err).slice(0, 200) };
    }
}

export async function GET(request: Request) {
    const secret = process.env.CRON_SECRET;
    if (secret && request.headers.get("authorization") !== `Bearer ${secret}`) {
        return Response.json({ ok: false, error: "unauthorized" }, { status: 401 });
    }

    const configured = (process.env.WAKE_BACKEND_URLS || "")
        .split(",")
        .map((u) => u.trim())
        .filter((u) => u.startsWith("https://"));
    const targets = configured.length > 0 ? configured : DEFAULT_WAKE_URLS;

    const results = await Promise.all(targets.map(wake));
    console.log(`[cron/wake] ${JSON.stringify(results)}`);
    return Response.json({ ok: results.every((r) => r.ok), results }, { headers: { "Cache-Control": "no-store" } });
}
