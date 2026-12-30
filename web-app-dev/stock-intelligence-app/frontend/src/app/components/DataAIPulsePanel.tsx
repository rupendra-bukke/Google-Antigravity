"use client";

import { authedFetch } from "@/lib/authedFetch";
import { onDashboardRefresh } from "@/lib/dashboardRefresh";
import { useCallback, useEffect, useRef, useState, type ReactNode } from "react";

// ── Types (match backend/services/learning_report.py) ──────────────────────

type Decision = "NO_CHANGE" | "MINOR_CHANGE" | "MAJOR_CHANGE" | "STRATEGIC_SHIFT";
type Verdict = "CONTINUE" | "PRIORITIZE" | "ADD" | "DEPRIORITIZE" | "REMOVE";
type DevStatus = "GA" | "PREVIEW" | "ANNOUNCED" | "RESEARCH";
type Level = "HIGH" | "MEDIUM" | "LOW" | "NONE";
type Worth = "YES" | "LATER" | "NO";

interface Development {
    title: string;
    area: string;
    date: string;
    before_period: boolean;
    status: DevStatus;
    what_changed: string;
    why_it_matters: string;
    stack_effect: string;
    project_use: string;
    changes_how_we_work: string;
    essential_skill: Level;
    worth_learning_time: Worth;
    try_it: string;
    hype_check: string;
    source_title: string;
    source_url: string;
}

interface RoadmapRow {
    skill: string;
    verdict: Verdict;
    reason: string;
    on_roadmap: boolean;
}

interface LearningReport {
    week: string;
    period_from: string;
    period_to: string;
    period_note: string;
    final_decision: Decision;
    decision_reason: string;
    executive_summary: string[];
    developments: Development[];
    stack_impact: Array<{ area: string; level: Level; impact: string }>;
    project_impact: string[];
    skills_comparison: Array<{ existing: string; emerging: string; gap: string }>;
    roadmap: RoadmapRow[];
    action_plan: {
        learn_next: string[];
        experiment_with: string[];
        continue: string[];
        can_wait: string[];
        practical_project: string;
        apply_to_project: string;
    };
    closing_answer: string;
    evidence_note: string;
    generated_at: string;
    grounded: boolean;
    evidence_mode?: "web_search" | "headlines";
    search_sources: Array<{ title: string; url: string }>;
    search_entry_point_html: string;
}

interface ReportResponse {
    analysis_type: "LEARNING_REPORT";
    report: LearningReport | null;
    is_current_week?: boolean;
    generating: boolean;
    refresh_available_in_seconds: number;
    next_scheduled_at_ist: string;
    project_label: string;
    closing_question: string;
    last_error?: { at: string; error: string };
}

// ── Display helpers ────────────────────────────────────────────────────────

const DECISION_META: Record<Decision, { label: string; style: string }> = {
    NO_CHANGE: { label: "No change", style: "text-bb-green border-bb-green/50 bg-bb-green/10" },
    MINOR_CHANGE: { label: "Minor change", style: "text-bb-orange border-bb-orange/50 bg-bb-orange/10" },
    MAJOR_CHANGE: { label: "Major change", style: "text-bb-amber border-bb-amber/50 bg-bb-amber/10" },
    STRATEGIC_SHIFT: { label: "Strategic shift", style: "text-bb-red border-bb-red/50 bg-bb-red/10" },
};

const VERDICT_STYLE: Record<Verdict, string> = {
    CONTINUE: "text-terminal-muted border-terminal-border",
    PRIORITIZE: "text-bb-orange border-bb-orange/50 bg-bb-orange/10",
    ADD: "text-bb-green border-bb-green/50 bg-bb-green/10",
    DEPRIORITIZE: "text-bb-amber border-bb-amber/50 bg-bb-amber/10",
    REMOVE: "text-bb-red border-bb-red/50 bg-bb-red/10",
};

const STATUS_STYLE: Record<DevStatus, string> = {
    GA: "text-bb-green border-bb-green/50",
    PREVIEW: "text-bb-orange border-bb-orange/50",
    ANNOUNCED: "text-bb-amber border-bb-amber/50",
    RESEARCH: "text-terminal-muted border-terminal-border",
};

const LEVEL_STYLE: Record<Level, string> = {
    HIGH: "text-bb-red",
    MEDIUM: "text-bb-orange",
    LOW: "text-terminal-muted",
    NONE: "text-terminal-dim",
};

const WORTH_LABEL: Record<Worth, string> = {
    YES: "Learn now",
    LATER: "Later",
    NO: "Skip",
};

const POLL_WHILE_GENERATING_MS = 15000;

function formatIst(iso: string | undefined, withTime = true): string {
    if (!iso) return "—";
    try {
        return new Intl.DateTimeFormat("en-IN", {
            timeZone: "Asia/Kolkata",
            day: "2-digit",
            month: "short",
            ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
        }).format(new Date(iso));
    } catch {
        return iso;
    }
}

function formatDay(day: string): string {
    if (!day) return "Date unknown";
    return formatIst(`${day}T12:00:00+05:30`, false);
}

function formatWait(seconds: number): string {
    const h = Math.floor(seconds / 3600);
    const m = Math.ceil((seconds % 3600) / 60);
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

function SectionTitle({ children }: { children: ReactNode }) {
    return (
        <p className="text-[10px] font-data font-bold uppercase tracking-wider text-bb-orange mb-1.5">
            {children}
        </p>
    );
}

function Bullets({ items }: { items: string[] }) {
    if (!items.length) return <p className="text-[11px] text-terminal-dim">—</p>;
    return (
        <ul className="space-y-1">
            {items.map((item, idx) => (
                <li key={`${idx}-${item.slice(0, 20)}`} className="text-[11px] text-terminal-text leading-snug flex gap-2">
                    <span className="text-bb-orange shrink-0">▸</span>
                    <span>{item}</span>
                </li>
            ))}
        </ul>
    );
}

function Collapsible({ title, children }: { title: string; children: ReactNode }) {
    return (
        <details className="group border border-terminal-border bg-terminal-bg">
            <summary className="cursor-pointer select-none list-none px-2.5 py-2 flex items-center justify-between gap-2">
                <span className="text-[10px] font-data font-bold uppercase tracking-wider text-bb-orange">{title}</span>
                <span className="text-[10px] text-terminal-dim group-open:rotate-90 transition-transform">▶</span>
            </summary>
            <div className="px-2.5 pb-2.5 pt-0.5">{children}</div>
        </details>
    );
}

function DevelopmentCard({ dev, projectLabel }: { dev: Development; projectLabel: string }) {
    const rows: Array<[string, string]> = [
        ["What changed", dev.what_changed],
        ["Why it matters", dev.why_it_matters],
        ["Your stack", dev.stack_effect],
        [projectLabel, dev.project_use],
        ["How work changes", dev.changes_how_we_work],
        ["Try it", dev.try_it],
        ["Hype check", dev.hype_check],
    ];
    return (
        <details className="group border border-terminal-border bg-terminal-bg">
            <summary className="cursor-pointer select-none list-none px-2.5 py-2">
                <div className="flex items-start justify-between gap-2">
                    <p className="text-[12px] font-semibold text-terminal-text leading-snug">{dev.title}</p>
                    <span className="text-[10px] text-terminal-dim shrink-0 group-open:rotate-90 transition-transform mt-0.5">
                        ▶
                    </span>
                </div>
                <div className="flex flex-wrap items-center gap-1.5 mt-1">
                    <span className={`text-[9px] font-mono font-bold uppercase px-1.5 py-0.5 border ${STATUS_STYLE[dev.status]}`}>
                        {dev.status}
                    </span>
                    <span className="text-[9px] font-mono text-terminal-dim">
                        {formatDay(dev.date)}
                        {dev.before_period ? " · older" : ""}
                    </span>
                    {dev.area && <span className="text-[9px] font-mono text-terminal-dim">· {dev.area}</span>}
                    <span className="text-[9px] font-mono text-terminal-muted">· {WORTH_LABEL[dev.worth_learning_time]}</span>
                </div>
            </summary>
            <div className="px-2.5 pb-2.5 space-y-1.5">
                {rows
                    .filter(([, value]) => value)
                    .map(([label, value]) => (
                        <div key={label}>
                            <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim">{label}</p>
                            <p className="text-[11px] text-terminal-text leading-snug">{value}</p>
                        </div>
                    ))}
                <p className="text-[9px] font-mono text-terminal-dim">
                    Likely essential skill: <span className={LEVEL_STYLE[dev.essential_skill]}>{dev.essential_skill}</span>
                </p>
                {dev.source_url ? (
                    <a
                        href={dev.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-block text-[11px] text-bb-orange underline underline-offset-2 break-all"
                    >
                        {dev.source_title || dev.source_url}
                    </a>
                ) : (
                    <p className="text-[10px] text-terminal-dim">
                        {dev.source_title ? `${dev.source_title} (link not verified)` : "No verified source link"}
                    </p>
                )}
            </div>
        </details>
    );
}

// ── Main panel ─────────────────────────────────────────────────────────────

interface DataAIPulsePanelProps {
    /** "card" is the compact panel; "page" is the full Data & AI Pulse page (two columns on wide screens). */
    variant?: "card" | "page";
}

export default function DataAIPulsePanel({ variant = "card" }: DataAIPulsePanelProps) {
    const isPage = variant === "page";
    const [data, setData] = useState<ReportResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
    const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    const fetchReport = useCallback(async (): Promise<ReportResponse | null> => {
        try {
            const res = await authedFetch("/api/v1/learning-report", { cache: "no-store" });
            if (!res.ok) {
                throw new Error(
                    res.status === 404 ? "Learning report API is not deployed on this backend yet." : `HTTP ${res.status}`
                );
            }
            const json = (await res.json()) as ReportResponse;
            setData(json);
            setError(null);
            return json;
        } catch (err) {
            setError(err instanceof Error ? err.message : "Failed to load");
            return null;
        } finally {
            setLoading(false);
        }
    }, []);

    const schedulePoll = useCallback(() => {
        if (pollRef.current) clearTimeout(pollRef.current);
        pollRef.current = setTimeout(async () => {
            const json = await fetchReport();
            if (json?.generating) schedulePoll();
            else setRefreshMsg(null);
        }, POLL_WHILE_GENERATING_MS);
    }, [fetchReport]);

    useEffect(() => {
        fetchReport().then((json) => {
            if (json?.generating) schedulePoll();
        });
        const off = onDashboardRefresh(() => {
            fetchReport();
        });
        return () => {
            off();
            if (pollRef.current) clearTimeout(pollRef.current);
        };
    }, [fetchReport, schedulePoll]);

    const requestRefresh = useCallback(async () => {
        setRefreshMsg("Starting a new report…");
        try {
            const res = await authedFetch("/api/v1/learning-report/refresh", { method: "POST" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const json = (await res.json()) as { status: string; retry_in_seconds?: number; reason?: string };
            if (json.status === "started" || json.status === "running") {
                setRefreshMsg("Researching the web and writing the report. This takes 1 to 3 minutes.");
                setData((prev) => (prev ? { ...prev, generating: true } : prev));
                schedulePoll();
            } else if (json.status === "cooldown") {
                setRefreshMsg(`Refresh is available again in ${formatWait(json.retry_in_seconds ?? 0)}.`);
            } else {
                setRefreshMsg(json.reason || "Could not start a new report.");
            }
        } catch (err) {
            setRefreshMsg(err instanceof Error ? err.message : "Could not start a new report.");
        }
    }, [schedulePoll]);

    const report = data?.report ?? null;
    const projectLabel = data?.project_label || "my work project";
    const projectTitle = projectLabel.charAt(0).toUpperCase() + projectLabel.slice(1);
    const decision = report ? DECISION_META[report.final_decision] ?? DECISION_META.NO_CHANGE : null;
    const roadmapRows = report
        ? [
              ...report.roadmap.filter((r) => r.verdict !== "CONTINUE"),
              ...report.roadmap.filter((r) => r.verdict === "CONTINUE"),
          ]
        : [];
    const cooldown = data?.refresh_available_in_seconds ?? 0;
    const actionGroups: Array<[string, string[]]> = report
        ? [
              ["Learn next", report.action_plan.learn_next],
              ["Experiment with", report.action_plan.experiment_with],
              ["Keep going", report.action_plan.continue],
              ["Can wait", report.action_plan.can_wait],
          ]
        : [];

    return (
        <section className={`glass-card overflow-hidden ${isPage ? "" : "border-t-2 border-t-bb-orange/60"}`}>
            {/* Header */}
            <div className="flex flex-wrap items-start justify-between gap-2 border-b border-terminal-border bg-terminal-bg/60 px-3 py-2">
                <div>
                    {!isPage && (
                        <>
                            <p className="section-label">Data &amp; AI Pulse</p>
                            <h2 className="text-sm font-semibold text-terminal-text mt-0.5">Weekly learning strategy check</h2>
                        </>
                    )}
                    <p className={isPage ? "text-xs text-terminal-muted" : "text-[10px] text-terminal-dim mt-0.5"}>
                        {report
                            ? `${formatDay(report.period_from)} – ${formatDay(report.period_to)} · ${report.week}`
                            : "AI developments checked against your skills and roadmap"}
                    </p>
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                    {report && data?.is_current_week === false && (
                        <span className="text-[9px] font-mono text-bb-amber uppercase border border-bb-amber/30 px-1.5 py-0.5">
                            Last week
                        </span>
                    )}
                    {report && !report.grounded && (
                        <span
                            className="text-[9px] font-mono text-bb-amber uppercase border border-bb-amber/30 px-1.5 py-0.5"
                            title="Gemini's web search was not available, so this report is based on dated news headlines"
                        >
                            {report.evidence_mode === "headlines" ? "Headlines only" : "No web search"}
                        </span>
                    )}
                    {data?.generating && (
                        <span className="text-[9px] font-mono text-bb-orange uppercase border border-bb-orange/40 px-1.5 py-0.5 animate-pulse">
                            Updating
                        </span>
                    )}
                </div>
            </div>

            <div className={isPage ? "px-3 py-4 space-y-4 md:px-4" : "px-3 py-3 space-y-3"}>
                {loading && !data && <p className="text-[11px] text-terminal-dim font-mono animate-pulse">Loading report…</p>}
                {error && (
                    <p className="text-[11px] text-bb-red font-mono border border-bb-red/30 bg-bb-red/5 px-2 py-1">{error}</p>
                )}
                {data?.last_error && !data.generating && (
                    <p className="text-[11px] text-bb-amber border border-bb-amber/30 bg-bb-amber/5 px-2 py-1">
                        The update on {formatIst(data.last_error.at)} IST did not finish: {data.last_error.error}
                    </p>
                )}

                {!report && data && !data.generating && (
                    <p className="text-[11px] text-terminal-muted">
                        No report yet. The next one is made on {formatIst(data.next_scheduled_at_ist)} IST, or tap Refresh
                        below.
                    </p>
                )}

                {report && decision && (
                    <div className={isPage ? "grid gap-4 lg:grid-cols-2 lg:items-start" : "space-y-3"}>
                        <div className="space-y-3">
                        {/* Final decision */}
                        <div className={`border px-3 py-2.5 ${decision.style}`}>
                            <p className="text-[9px] font-mono font-bold uppercase tracking-wider opacity-80">Final decision</p>
                            <p className="text-lg font-bold leading-tight mt-0.5">{decision.label}</p>
                            <p className="text-[12px] text-terminal-text leading-snug mt-1.5">{report.decision_reason}</p>
                        </div>

                        {/* Executive summary */}
                        <div>
                            <SectionTitle>Executive summary</SectionTitle>
                            <Bullets items={report.executive_summary} />
                            {report.period_note && <p className="text-[10px] text-terminal-dim mt-1.5">{report.period_note}</p>}
                        </div>

                        {/* Roadmap verdicts: changes first */}
                        <div>
                            <SectionTitle>Learning roadmap</SectionTitle>
                            <div className="divide-y divide-terminal-border border border-terminal-border bg-terminal-bg">
                                {roadmapRows.map((row) => (
                                    <div key={row.skill} className="px-2.5 py-1.5">
                                        <div className="flex items-center justify-between gap-2">
                                            <p className="text-[12px] text-terminal-text leading-snug">
                                                {row.skill}
                                                {!row.on_roadmap && (
                                                    <span className="text-[9px] font-mono text-bb-green ml-1">NEW</span>
                                                )}
                                            </p>
                                            <span
                                                className={`text-[9px] font-mono font-bold uppercase px-1.5 py-0.5 border shrink-0 ${VERDICT_STYLE[row.verdict]}`}
                                            >
                                                {row.verdict}
                                            </span>
                                        </div>
                                        {row.reason && (
                                            <p className="text-[10px] text-terminal-muted leading-snug mt-0.5">{row.reason}</p>
                                        )}
                                    </div>
                                ))}
                            </div>
                        </div>

                        </div>
                        <div className="space-y-3">
                        {/* Top developments */}
                        <div>
                            <SectionTitle>Top developments ({report.developments.length})</SectionTitle>
                            <div className="space-y-1.5">
                                {report.developments.map((dev, idx) => (
                                    <DevelopmentCard key={`${idx}-${dev.title}`} dev={dev} projectLabel={projectTitle} />
                                ))}
                            </div>
                        </div>

                        {/* Action plan */}
                        <div className="border border-bb-orange/30 bg-bb-orange/5 px-2.5 py-2 space-y-2">
                            <p className="text-[10px] font-data font-bold uppercase tracking-wider text-bb-orange">Next actions</p>
                            {report.action_plan.practical_project && (
                                <div>
                                    <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim">Practical exercise</p>
                                    <p className="text-[12px] text-terminal-text leading-snug">{report.action_plan.practical_project}</p>
                                </div>
                            )}
                            {report.action_plan.apply_to_project && (
                                <div>
                                    <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim">Use in {projectLabel}</p>
                                    <p className="text-[11px] text-terminal-text leading-snug">{report.action_plan.apply_to_project}</p>
                                </div>
                            )}
                            <div className="grid gap-2 sm:grid-cols-2">
                                {actionGroups
                                    .filter(([, items]) => items.length > 0)
                                    .map(([label, items]) => (
                                        <div key={label}>
                                            <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim mb-0.5">{label}</p>
                                            <Bullets items={items} />
                                        </div>
                                    ))}
                            </div>
                        </div>

                        {/* Detail sections */}
                        <div className="space-y-1.5">
                            <Collapsible title="Impact on your stack">
                                <div className="space-y-1.5">
                                    {report.stack_impact.map((row) => (
                                        <div key={row.area}>
                                            <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim">
                                                {row.area} · <span className={LEVEL_STYLE[row.level]}>{row.level}</span>
                                            </p>
                                            <p className="text-[11px] text-terminal-text leading-snug">{row.impact}</p>
                                        </div>
                                    ))}
                                </div>
                            </Collapsible>
                            <Collapsible title={`Impact on ${projectLabel}`}>
                                <Bullets items={report.project_impact} />
                            </Collapsible>
                            <Collapsible title="Existing vs emerging skills">
                                <div className="space-y-1.5">
                                    {report.skills_comparison.map((row) => (
                                        <div key={row.existing}>
                                            <p className="text-[11px] text-terminal-text">
                                                {row.existing} <span className="text-terminal-dim">→</span>{" "}
                                                <span className="text-bb-orange">{row.emerging}</span>
                                            </p>
                                            <p className="text-[10px] text-terminal-muted leading-snug">{row.gap}</p>
                                        </div>
                                    ))}
                                </div>
                            </Collapsible>
                            <Collapsible title="Sources">
                                <div className="space-y-2">
                                    <ul className="space-y-1">
                                        {report.developments
                                            .filter((d) => d.source_url)
                                            .map((d, idx) => (
                                                <li key={`src-${idx}`} className="text-[11px] leading-snug">
                                                    <a
                                                        href={d.source_url}
                                                        target="_blank"
                                                        rel="noopener noreferrer"
                                                        className="text-bb-orange underline underline-offset-2 break-all"
                                                    >
                                                        {d.source_title || d.source_url}
                                                    </a>
                                                    <span className="text-terminal-dim"> · {formatDay(d.date)}</span>
                                                </li>
                                            ))}
                                    </ul>
                                    {report.search_sources.length > 0 && (
                                        <div>
                                            <p className="text-[9px] font-mono font-bold uppercase text-terminal-dim mb-0.5">
                                                Sites the search used
                                            </p>
                                            <p className="text-[10px] leading-relaxed">
                                                {report.search_sources.map((s, idx) => (
                                                    <span key={`${idx}-${s.title}`}>
                                                        {idx > 0 && <span className="text-terminal-dim"> · </span>}
                                                        <a
                                                            href={s.url}
                                                            target="_blank"
                                                            rel="noopener noreferrer"
                                                            className="text-terminal-muted underline underline-offset-2"
                                                        >
                                                            {s.title}
                                                        </a>
                                                    </span>
                                                ))}
                                            </p>
                                        </div>
                                    )}
                                    {report.evidence_note && <p className="text-[10px] text-terminal-dim">{report.evidence_note}</p>}
                                </div>
                            </Collapsible>
                        </div>

                        {/* Closing answer */}
                        <div className="border-l-2 border-bb-orange pl-2.5">
                            <p className="text-[10px] text-terminal-dim italic leading-snug">{data?.closing_question}</p>
                            <p className="text-[12px] text-terminal-text leading-snug mt-1">{report.closing_answer}</p>
                        </div>

                        {/* Google Search Suggestions: Google asks for these to be shown with grounded results */}
                        {report.search_entry_point_html && (
                            <iframe
                                title="Google Search suggestions"
                                className="w-full h-16 border-0 bg-transparent"
                                sandbox="allow-popups allow-popups-to-escape-sandbox"
                                srcDoc={`<base target="_blank">${report.search_entry_point_html}`}
                            />
                        )}
                        </div>
                    </div>
                )}

                {refreshMsg && <p className="text-[11px] text-terminal-muted">{refreshMsg}</p>}

                {/* Footer */}
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1 border-t border-terminal-border">
                    <p className="text-[9px] font-mono text-terminal-dim">
                        {report ? `Made ${formatIst(report.generated_at)} IST · ` : ""}Next {formatIst(data?.next_scheduled_at_ist)} IST
                    </p>
                    <button
                        type="button"
                        onClick={requestRefresh}
                        disabled={Boolean(data?.generating) || cooldown > 0}
                        className="btn-ghost py-0.5 text-[9px] disabled:opacity-40"
                        title={cooldown > 0 ? `Available in ${formatWait(cooldown)}` : "Make a fresh report now"}
                    >
                        {data?.generating ? "Updating…" : cooldown > 0 ? `Refresh in ${formatWait(cooldown)}` : "Refresh"}
                    </button>
                </div>
            </div>
        </section>
    );
}
