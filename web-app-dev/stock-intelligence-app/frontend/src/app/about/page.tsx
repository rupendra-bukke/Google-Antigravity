"use client";

import { useCallback, useEffect, useState } from "react";
import PageHeader from "../components/PageHeader";
import { useAuth } from "../context/AuthContext";
import { authedFetch } from "@/lib/authedFetch";
import {
    ABOUT_FLOW,
    ABOUT_INTRO,
    ABOUT_JOBS,
    ABOUT_PAGES,
    ABOUT_PRACTICES,
    ABOUT_STACK,
    ABOUT_STATS,
    ABOUT_TIMELINE,
} from "@/lib/aboutApp";

// ── Types (match backend/services/stack_review.py) ─────────────────────────

type Verdict = "KEEP" | "UPGRADE" | "REPLACE";
type Overall = "KEEP_AS_IS" | "SMALL_UPGRADES" | "PLAN_CHANGES";
type Gap = "CURRENT" | "PATCH" | "MINOR" | "MAJOR" | "UNKNOWN";

interface ReviewComponent {
    id: string;
    name: string;
    layer: string;
    role: string;
    verdict: Verdict;
    reason: string;
    action: string;
    effort: "SMALL" | "MEDIUM" | "LARGE";
    alternatives: Array<{ name: string; why: string }>;
    packages: Array<{ name: string; registry: string; used: string; latest: string; gap: Gap }>;
    free_plan: string;
    news: Array<{ title: string; date: string; link: string }>;
}

interface StackReview {
    month: string;
    headline: string;
    overall: Overall;
    summary: string[];
    components: ReviewComponent[];
    top_actions: string[];
    professional_polish: Array<{ title: string; why: string; first_step: string }>;
    still_worth_running: string;
    generated_at: string;
    mode: "ai" | "rules";
    counts: Record<Verdict, number>;
    versions_checked: number;
    news_checked: number;
    note?: string;
}

interface ReviewResponse {
    review: StackReview | null;
    is_current_month: boolean;
    history: Array<{ month: string; overall: Overall; counts: Record<Verdict, number>; headline: string; mode: string }>;
    generating: boolean;
    refresh_available_in_seconds: number;
    next_scheduled_at_ist: string;
}

const VERDICT_STYLE: Record<Verdict, string> = {
    KEEP: "text-bb-green border-bb-green/50 bg-bb-green/10",
    UPGRADE: "text-bb-orange border-bb-orange/50 bg-bb-orange/10",
    REPLACE: "text-bb-red border-bb-red/50 bg-bb-red/10",
};

const OVERALL_META: Record<Overall, { label: string; style: string }> = {
    KEEP_AS_IS: { label: "Keep as is", style: VERDICT_STYLE.KEEP },
    SMALL_UPGRADES: { label: "Small upgrades", style: VERDICT_STYLE.UPGRADE },
    PLAN_CHANGES: { label: "Plan changes", style: VERDICT_STYLE.REPLACE },
};

const GAP_STYLE: Record<Gap, string> = {
    CURRENT: "text-bb-green",
    PATCH: "text-terminal-muted",
    MINOR: "text-bb-amber",
    MAJOR: "text-bb-orange",
    UNKNOWN: "text-terminal-dim",
};

const GAP_LABEL: Record<Gap, string> = {
    CURRENT: "Up to date",
    PATCH: "Patch behind",
    MINOR: "Minor behind",
    MAJOR: "Major behind",
    UNKNOWN: "Not checked",
};

function formatMonth(month: string) {
    const [y, m] = month.split("-").map(Number);
    if (!y || !m) return month;
    return new Date(y, m - 1, 1).toLocaleDateString("en-IN", { month: "long", year: "numeric" });
}

function formatDate(iso: string) {
    if (!iso) return "";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "";
    return d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric", timeZone: "Asia/Kolkata" });
}

function Badge({ text, style }: { text: string; style: string }) {
    return <span className={`inline-flex items-center rounded border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider ${style}`}>{text}</span>;
}

function Section({ label, title, children }: { label: string; title: string; children: React.ReactNode }) {
    return (
        <section className="glass-card p-4 md:p-5">
            <p className="section-label">{label}</p>
            <h2 className="mt-1 text-lg font-semibold text-terminal-text">{title}</h2>
            <div className="mt-3">{children}</div>
        </section>
    );
}

// ── Top half: what we built ────────────────────────────────────────────────

function Overview() {
    return (
        <>
            <section className="glass-card border-t-2 border-t-bb-orange/60 p-4 md:p-5">
                <p className="text-sm leading-relaxed text-terminal-text">{ABOUT_INTRO.summary}</p>
                <p className="mt-2 text-sm text-terminal-muted">{ABOUT_INTRO.builtBy}</p>
                <div className="mt-4 grid grid-cols-2 gap-2 md:grid-cols-4">
                    {ABOUT_STATS.map((s) => (
                        <div key={s.label} className="rounded-md border border-terminal-border bg-terminal-bg px-3 py-2.5">
                            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-terminal-dim">{s.label}</p>
                            <p className="mt-1 font-data text-lg font-semibold text-terminal-text">{s.value}</p>
                        </div>
                    ))}
                </div>
            </section>

            <Section label="What we built" title="Pages">
                <div className="grid gap-2 md:grid-cols-2">
                    {ABOUT_PAGES.map((p) => (
                        <div key={p.name} className="rounded-md border border-terminal-border bg-terminal-bg px-3 py-2.5">
                            <div className="flex items-center gap-2">
                                <p className="text-sm font-semibold text-terminal-text">{p.name}</p>
                                {p.access === "owner" && <Badge text="Owner only" style="text-terminal-muted border-terminal-border" />}
                                {p.access === "public" && <Badge text="Public" style="text-bb-green border-bb-green/50" />}
                            </div>
                            <p className="mt-1 text-[13px] text-terminal-muted">{p.what}</p>
                        </div>
                    ))}
                </div>
            </Section>

            <Section label="What we built" title="Tech stack">
                <div className="overflow-x-auto">
                    <table className="data-table">
                        <thead>
                            <tr><th>Layer</th><th>Tools</th><th>What it does</th></tr>
                        </thead>
                        <tbody>
                            {ABOUT_STACK.map((s) => (
                                <tr key={s.name}>
                                    <td className="whitespace-nowrap text-terminal-muted">{s.layer}</td>
                                    <td className="font-medium">{s.name}</td>
                                    <td className="text-terminal-muted">{s.job}</td>
                                </tr>
                            ))}
                        </tbody>
                    </table>
                </div>
            </Section>

            <div className="grid gap-4 lg:grid-cols-2">
                <Section label="What we built" title="How data flows">
                    <ol className="space-y-2">
                        {ABOUT_FLOW.map((f, i) => (
                            <li key={f.step} className="flex gap-3">
                                <span className="font-data flex h-6 w-6 shrink-0 items-center justify-center rounded-full border border-bb-orange/50 text-[11px] text-bb-orange">{i + 1}</span>
                                <p className="text-[13px] text-terminal-muted"><span className="font-semibold text-terminal-text">{f.step}: </span>{f.detail}</p>
                            </li>
                        ))}
                    </ol>
                </Section>
                <Section label="What we built" title="Timed jobs">
                    <div className="space-y-3">
                        {ABOUT_JOBS.map((g) => (
                            <div key={g.group}>
                                <p className="text-[13px] font-semibold text-terminal-text">{g.group}</p>
                                <ul className="mt-1 list-disc space-y-0.5 pl-5 text-[13px] text-terminal-muted">
                                    {g.items.map((it) => <li key={it}>{it}</li>)}
                                </ul>
                            </div>
                        ))}
                    </div>
                </Section>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
                <Section label="What we built" title="How it is run">
                    <ul className="list-disc space-y-1 pl-5 text-[13px] text-terminal-muted">
                        {ABOUT_PRACTICES.map((p) => <li key={p}>{p}</li>)}
                    </ul>
                </Section>
                <Section label="What we built" title="History">
                    <ol className="space-y-2 border-l border-terminal-border pl-4">
                        {ABOUT_TIMELINE.map((t) => (
                            <li key={t.when} className="relative">
                                <span className="absolute -left-[21px] top-1.5 h-2 w-2 rounded-full bg-bb-orange" />
                                <p className="font-data text-[11px] text-bb-orange">{t.when}</p>
                                <p className="text-[13px] text-terminal-muted">{t.what}</p>
                            </li>
                        ))}
                    </ol>
                </Section>
            </div>
        </>
    );
}

// ── Bottom half: is it still the right setup? ─────────────────────────────

function ComponentCard({ c }: { c: ReviewComponent }) {
    return (
        <div className="rounded-md border border-terminal-border bg-terminal-bg p-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                    <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-terminal-dim">{c.layer}</p>
                    <p className="text-sm font-semibold text-terminal-text">{c.name}</p>
                </div>
                <Badge text={c.verdict} style={VERDICT_STYLE[c.verdict]} />
            </div>
            <p className="mt-2 text-[13px] text-terminal-text">{c.reason}</p>
            {c.action && (
                <p className="mt-1.5 text-[13px] text-terminal-muted">
                    <span className="font-semibold text-terminal-text">Next step: </span>{c.action}
                    <span className="text-terminal-dim"> · effort {c.effort.toLowerCase()}</span>
                </p>
            )}
            {c.packages.length > 0 && (
                <div className="mt-2 space-y-0.5">
                    {c.packages.map((p) => (
                        <p key={p.name} className="font-data text-[11px] text-terminal-muted">
                            {p.name} {p.used || "?"} → {p.latest || "?"} <span className={GAP_STYLE[p.gap]}>· {GAP_LABEL[p.gap]}</span>
                        </p>
                    ))}
                </div>
            )}
            {c.free_plan && (
                <p className="mt-1 font-data text-[11px] text-terminal-muted">
                    Official free-plan page: <span className={c.free_plan === "CHANGED" ? "text-bb-orange" : "text-terminal-text"}>{c.free_plan.toLowerCase()}</span>
                </p>
            )}
            {c.alternatives.length > 0 && (
                <div className="mt-2">
                    <p className="text-[11px] font-semibold text-terminal-dim">Worth a look</p>
                    <ul className="mt-0.5 space-y-0.5 text-[12px] text-terminal-muted">
                        {c.alternatives.map((a) => (
                            <li key={a.name}><span className="text-terminal-text">{a.name}</span>{a.why ? `: ${a.why}` : ""}</li>
                        ))}
                    </ul>
                </div>
            )}
            {c.news.length > 0 && (
                <details className="mt-2">
                    <summary className="cursor-pointer text-[11px] font-semibold text-terminal-dim">News checked ({c.news.length})</summary>
                    <ul className="mt-1 space-y-0.5 text-[12px]">
                        {c.news.map((n) => (
                            <li key={n.title} className="text-terminal-muted">
                                {n.date && <span className="font-data text-terminal-dim">{n.date} </span>}
                                {n.link ? (
                                    <a href={n.link} target="_blank" rel="noopener noreferrer" className="hover:text-white hover:underline">{n.title}</a>
                                ) : n.title}
                            </li>
                        ))}
                    </ul>
                </details>
            )}
        </div>
    );
}

function StackReviewPanel({ signedIn }: { signedIn: boolean }) {
    const [data, setData] = useState<ReviewResponse | null>(null);
    const [error, setError] = useState("");
    const [refreshNote, setRefreshNote] = useState("");

    const load = useCallback(async () => {
        try {
            const res = await fetch("/api/v1/stack-review", { cache: "no-store" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            setData(await res.json());
            setError("");
        } catch (e) {
            setError(e instanceof Error ? e.message : "Could not load the review.");
        }
    }, []);

    useEffect(() => {
        load();
    }, [load]);

    useEffect(() => {
        if (!data?.generating) return;
        const t = setInterval(load, 15000);
        return () => clearInterval(t);
    }, [data?.generating, load]);

    const refresh = async () => {
        setRefreshNote("");
        try {
            const res = await authedFetch("/api/v1/stack-review/refresh", { method: "POST" });
            const body = await res.json();
            if (body.status === "cooldown") {
                setRefreshNote(`A fresh review can run again in about ${Math.ceil((body.retry_in_seconds || 0) / 60)} minutes.`);
            } else {
                setRefreshNote("Checking the stack now. This takes a minute or two.");
                setTimeout(load, 3000);
            }
        } catch (e) {
            setRefreshNote(e instanceof Error ? e.message : "Refresh failed.");
        }
    };

    const review = data?.review;
    const components = review?.components ?? [];
    const ordered = [...components].sort((a, b) => {
        const rank: Record<Verdict, number> = { REPLACE: 0, UPGRADE: 1, KEEP: 2 };
        return rank[a.verdict] - rank[b.verdict];
    });

    return (
        <section className="glass-card border-t-2 border-t-bb-orange/60 p-4 md:p-5">
            <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                <div className="min-w-0">
                    <p className="section-label">Monthly stack review</p>
                    <h2 className="mt-1 text-lg font-semibold text-terminal-text">Is this still the right setup?</h2>
                    <p className="mt-1 max-w-3xl text-sm text-terminal-muted">
                        Every month each tool is checked against today&apos;s market: newest versions on npm and PyPI, the official free-plan pages and recent news. Then each part gets a keep, upgrade or replace verdict.
                    </p>
                </div>
                {signedIn && (
                    <button type="button" onClick={refresh} disabled={data?.generating} className="btn-ghost shrink-0">
                        {data?.generating ? "Checking..." : "Check now"}
                    </button>
                )}
            </div>
            {refreshNote && <p className="mt-2 text-[12px] text-terminal-muted">{refreshNote}</p>}
            {error && <p className="mt-3 text-sm text-bb-red">{error}</p>}

            {!review && !error && (
                <p className="mt-4 text-sm text-terminal-muted">
                    {data?.generating ? "The first review is being written now. This page updates by itself." : data ? "No review yet. The first one runs on the next daily check." : "Loading..."}
                </p>
            )}

            {review && (
                <div className="mt-4 space-y-4">
                    <div className="rounded-md border border-terminal-border bg-terminal-bg p-3">
                        <div className="flex flex-wrap items-center gap-2">
                            <Badge text={OVERALL_META[review.overall].label} style={OVERALL_META[review.overall].style} />
                            <span className="font-data text-[11px] text-terminal-dim">
                                {formatMonth(review.month)} · checked {formatDate(review.generated_at)}
                                {data?.next_scheduled_at_ist && ` · next ${formatDate(data.next_scheduled_at_ist)}`}
                            </span>
                        </div>
                        {review.headline && <p className="mt-2 text-[15px] font-semibold text-terminal-text">{review.headline}</p>}
                        <div className="mt-3 grid grid-cols-3 gap-2">
                            {(["KEEP", "UPGRADE", "REPLACE"] as Verdict[]).map((v) => (
                                <div key={v} className={`rounded-md border px-3 py-2 ${VERDICT_STYLE[v]}`}>
                                    <p className="text-[10px] font-semibold uppercase tracking-wider">{v}</p>
                                    <p className="font-data text-xl font-semibold">{review.counts?.[v] ?? 0}</p>
                                </div>
                            ))}
                        </div>
                        {review.note && <p className="mt-2 text-[12px] text-bb-amber">{review.note}</p>}
                        {review.summary.length > 0 && (
                            <ul className="mt-3 list-disc space-y-1 pl-5 text-[13px] text-terminal-muted">
                                {review.summary.map((s) => <li key={s}>{s}</li>)}
                            </ul>
                        )}
                    </div>

                    {review.top_actions.length > 0 && (
                        <div>
                            <p className="text-[13px] font-semibold text-terminal-text">Most valuable next steps</p>
                            <ol className="mt-1 list-decimal space-y-1 pl-5 text-[13px] text-terminal-muted">
                                {review.top_actions.map((a) => <li key={a}>{a}</li>)}
                            </ol>
                        </div>
                    )}

                    <div className="grid gap-2 md:grid-cols-2">
                        {ordered.map((c) => <ComponentCard key={c.id} c={c} />)}
                    </div>

                    {review.professional_polish.length > 0 && (
                        <div>
                            <p className="text-[13px] font-semibold text-terminal-text">To make it more professional</p>
                            <div className="mt-2 grid gap-2 md:grid-cols-2">
                                {review.professional_polish.map((p) => (
                                    <div key={p.title} className="rounded-md border border-terminal-border bg-terminal-bg px-3 py-2.5">
                                        <p className="text-sm font-semibold text-terminal-text">{p.title}</p>
                                        {p.why && <p className="mt-1 text-[12px] text-terminal-muted">{p.why}</p>}
                                        {p.first_step && <p className="mt-1 text-[12px] text-terminal-muted"><span className="text-terminal-text">First step: </span>{p.first_step}</p>}
                                    </div>
                                ))}
                            </div>
                        </div>
                    )}

                    {review.still_worth_running && (
                        <div className="rounded-md border border-bb-orange/40 bg-bb-orange/5 p-3">
                            <p className="text-[13px] font-semibold text-terminal-text">Still worth running this app?</p>
                            <p className="mt-1 text-[13px] text-terminal-muted">{review.still_worth_running}</p>
                        </div>
                    )}

                    {(data?.history?.length ?? 0) > 1 && (
                        <div>
                            <p className="text-[13px] font-semibold text-terminal-text">Past reviews</p>
                            <ul className="mt-1 space-y-1">
                                {data!.history.map((h) => (
                                    <li key={h.month} className="flex flex-wrap items-center gap-2 text-[12px] text-terminal-muted">
                                        <span className="font-data text-terminal-dim">{h.month}</span>
                                        <Badge text={OVERALL_META[h.overall]?.label ?? h.overall} style={OVERALL_META[h.overall]?.style ?? ""} />
                                        <span className="font-data">K {h.counts?.KEEP ?? 0} · U {h.counts?.UPGRADE ?? 0} · R {h.counts?.REPLACE ?? 0}</span>
                                    </li>
                                ))}
                            </ul>
                        </div>
                    )}

                    <p className="text-[11px] text-terminal-dim">
                        {review.mode === "ai" ? "Written by Gemini from the facts checked that day. " : "Automatic check only. "}
                        {review.versions_checked} package versions and {review.news_checked} headlines checked. Alternatives are suggestions to look into, not tested swaps.
                    </p>
                </div>
            )}
        </section>
    );
}

export default function AboutPage() {
    const { session } = useAuth();
    return (
        <div className="page-shell">
            <PageHeader module="About this app" title={ABOUT_INTRO.name} description={ABOUT_INTRO.tagline} />
            <Overview />
            <StackReviewPanel signedIn={!!session} />
        </div>
    );
}
