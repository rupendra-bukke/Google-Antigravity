"use client";

import { authedFetch } from "@/lib/authedFetch";
import PageHeader from "../components/PageHeader";
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

// ── Types (match backend/services/tools_radar.py) ──────────────────────────

type Area = "BUILD" | "DATA" | "AUTOMATION" | "AI" | "LEARNING";
type Fit = "HIGH" | "MEDIUM" | "LOW";
type Kind = "FREE_TIER" | "OPEN_SOURCE" | "FREE_TRIAL" | "PREVIEW" | "UNKNOWN";
type RepoKind = "LEARNING" | "TEMPLATE" | "TOOL" | "AWESOME_LIST";
type ToolStatus = "OK" | "WATCH" | "CHANGED";

interface ToolCard {
    name: string;
    area: Area;
    kind: Kind;
    fit: Fit;
    what_it_does: string;
    free_tier: string;
    catch: string;
    how_it_helps: string;
    how_to_start: string[];
    stack_fit?: string;
    fit_score?: number;
    repo_url?: string;
    url: string;
    discussion_url: string;
    source: string;
    source_date: string;
    hn_points: number | null;
    is_new_release: boolean;
}

interface RepoCard {
    full_name: string;
    url: string;
    description: string;
    stars: number;
    language: string;
    license: string;
    created_at: string;
    pushed_at: string;
    kind: RepoKind;
    area: Area;
    fit: Fit;
    why_useful: string;
    how_to_use: string;
    is_new_release: boolean;
}

interface Evidence {
    title: string;
    url: string;
    date: string;
    kind: string;
    added?: string[];
    removed?: string[];
}

interface ToolStatusRow {
    id: string;
    status: ToolStatus;
    confirmed?: boolean;
    note: string;
    evidence: Evidence[];
}

interface OfficialPage {
    label: string;
    url: string;
    checked_at: string;
    status: "BASELINE" | "UNCHANGED" | "CHANGED" | "UNREADABLE";
    since?: string;
    changed_at?: string;
}

interface OfficialCheck {
    checked_at: string;
    tools: Array<{ id: string; pages: OfficialPage[] }>;
}

interface OfficialChange {
    tool_id: string;
    label: string;
    url: string;
    date: string;
    added: string[];
    removed: string[];
}

interface Edition {
    week: string;
    generated_at: string;
    headline: string;
    top_picks: ToolCard[];
    worth_knowing: ToolCard[];
    repos: RepoCard[];
    your_tools: ToolStatusRow[];
    skipped_note: string;
    previous_week?: string | null;
}

interface Finds {
    date: string;
    collected_at: string;
    repos: Array<{ full_name: string; url: string; description: string; stars: number; language: string; created_at: string; area: Area }>;
    new_tools?: Array<{ name: string; desc: string; url: string; source: string; date: string; fit_score: number; discussion_url: string }>;
    list_changes: Array<{ change: "ADDED" | "CHANGED" | "REMOVED"; name: string; url: string; desc: string; old_desc?: string; date: string }>;
}

interface InUseTool {
    id: string;
    name: string;
    use: string;
    free_rule: string;
    pricing_url: string;
    docs_url: string;
}

interface RadarResponse {
    analysis_type: "TOOLS_RADAR";
    edition: Edition | null;
    is_current_week: boolean;
    finds: Finds | null;
    in_use: InUseTool[];
    official_check?: OfficialCheck | null;
    official_changes?: OfficialChange[];
    areas: Record<Area, string>;
    generating: boolean;
    refresh_available_in_seconds: number;
    next_edition_at_ist: string;
    last_error?: { at: string; error: string };
}

type TabId = "picks" | "worth" | "repos" | "status" | "finds";

// ── Display helpers ────────────────────────────────────────────────────────

const AREA_STYLE: Record<Area, string> = {
    BUILD: "text-sky-300 border-sky-400/40 bg-sky-400/10",
    DATA: "text-bb-orange border-bb-orange/40 bg-bb-orange/10",
    AUTOMATION: "text-violet-300 border-violet-400/40 bg-violet-400/10",
    AI: "text-bb-green border-bb-green/40 bg-bb-green/10",
    LEARNING: "text-bb-amber border-bb-amber/40 bg-bb-amber/10",
};

const DEFAULT_AREAS: Record<Area, string> = {
    BUILD: "Build & Deploy",
    DATA: "Data & BI",
    AUTOMATION: "Automation",
    AI: "AI",
    LEARNING: "Learning",
};

const KIND_LABEL: Record<Kind, string> = {
    FREE_TIER: "Free tier",
    OPEN_SOURCE: "Open source",
    FREE_TRIAL: "Free trial only",
    PREVIEW: "Preview",
    UNKNOWN: "Check pricing",
};

const REPO_KIND_LABEL: Record<RepoKind, string> = {
    LEARNING: "Learning",
    TEMPLATE: "Template",
    TOOL: "Tool",
    AWESOME_LIST: "Curated list",
};

const STATUS_META: Record<ToolStatus, { label: string; style: string }> = {
    OK: { label: "No change", style: "text-bb-green border-bb-green/50 bg-bb-green/10" },
    WATCH: { label: "Watch", style: "text-bb-amber border-bb-amber/50 bg-bb-amber/10" },
    CHANGED: { label: "Changed", style: "text-bb-red border-bb-red/50 bg-bb-red/10" },
};

const POLL_WHILE_GENERATING_MS = 15000;

function formatIst(iso: string | undefined, withTime = true): string {
    if (!iso) return "—";
    try {
        return new Intl.DateTimeFormat("en-IN", {
            timeZone: "Asia/Kolkata",
            weekday: withTime ? "short" : undefined,
            day: "2-digit",
            month: "short",
            ...(withTime ? { hour: "2-digit", minute: "2-digit", hour12: false } : {}),
        }).format(new Date(iso));
    } catch {
        return iso;
    }
}

function formatDay(day: string): string {
    if (!day) return "";
    return formatIst(`${day.slice(0, 10)}T12:00:00+05:30`, false);
}

function formatWait(seconds: number): string {
    const h = Math.floor(seconds / 3600);
    const m = Math.ceil((seconds % 3600) / 60);
    return h > 0 ? `${h}h ${m}m` : `${m}m`;
}

function formatStars(n: number): string {
    if (n >= 1000) return `${(n / 1000).toFixed(n >= 10000 ? 0 : 1)}k`;
    return String(n);
}

function hostOf(url: string): string {
    try {
        return new URL(url).hostname.replace(/^www\./, "");
    } catch {
        return "";
    }
}

function Badge({ children, className = "" }: { children: ReactNode; className?: string }) {
    return (
        <span className={`inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${className}`}>
            {children}
        </span>
    );
}

function ExtLink({ href, children, className = "" }: { href: string; children: ReactNode; className?: string }) {
    if (!href) return <>{children}</>;
    return (
        <a href={href} target="_blank" rel="noopener noreferrer" className={className}>
            {children}
        </a>
    );
}

function Label({ children }: { children: ReactNode }) {
    return <p className="text-[10px] font-semibold uppercase tracking-wider text-terminal-dim">{children}</p>;
}

function Kpi({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: "good" | "warn" | "bad" }) {
    const color = tone === "good" ? "text-bb-green" : tone === "warn" ? "text-bb-amber" : tone === "bad" ? "text-bb-red" : "text-terminal-text";
    return (
        <div className="glass-card p-3">
            <p className="section-label">{label}</p>
            <p className={`mt-1.5 text-lg font-semibold tabular-nums ${color}`}>{value}</p>
            {hint && <p className="mt-0.5 text-[11px] text-terminal-muted">{hint}</p>}
        </div>
    );
}

function Empty({ text }: { text: string }) {
    return <div className="glass-card p-6 text-center text-sm text-terminal-muted">{text}</div>;
}

// ── Cards ──────────────────────────────────────────────────────────────────

function ToolCardView({ tool, areas, established }: { tool: ToolCard; areas: Record<Area, string>; established?: boolean }) {
    return (
        <article className="glass-card-hover flex flex-col gap-3 p-4">
            <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                    <ExtLink href={tool.url} className="text-[15px] font-semibold text-terminal-text hover:text-bb-orange">
                        {tool.name}
                    </ExtLink>
                    {tool.url && <p className="mt-0.5 truncate text-[11px] text-terminal-dim">{hostOf(tool.url)}</p>}
                </div>
                {typeof tool.fit_score === "number" && tool.fit_score > 0 ? (
                    <span
                        className={`shrink-0 rounded-md px-2 py-1 text-center text-[11px] font-semibold tabular-nums ${
                            tool.fit_score >= 60 ? "bg-bb-green/15 text-bb-green" : tool.fit_score >= 40 ? "bg-bb-orange/15 text-bb-orange" : "bg-terminal-bg text-terminal-muted"
                        }`}
                        title="Fit score: how well it matches your stack, plus how new and popular it is"
                    >
                        Fit {tool.fit_score}
                    </span>
                ) : (
                    tool.fit === "HIGH" && <Badge className="shrink-0 border-bb-green/50 text-bb-green">Strong fit</Badge>
                )}
            </div>

            <div className="flex flex-wrap gap-1.5">
                <Badge className={AREA_STYLE[tool.area]}>{areas[tool.area] ?? tool.area}</Badge>
                <Badge className="border-terminal-border text-terminal-muted">{KIND_LABEL[tool.kind]}</Badge>
                {tool.is_new_release && <Badge className="border-bb-orange/60 bg-bb-orange/15 text-bb-orange">New this week</Badge>}
                {established && <Badge className="border-terminal-border text-terminal-muted">Established</Badge>}
            </div>

            {tool.what_it_does && <p className="text-sm leading-relaxed text-terminal-text">{tool.what_it_does}</p>}

            <div className="grid gap-2 sm:grid-cols-2">
                <div className="rounded-md border border-terminal-border bg-terminal-bg px-3 py-2">
                    <Label>Free tier</Label>
                    <p className="mt-1 text-xs leading-snug text-terminal-text">{tool.free_tier}</p>
                </div>
                <div className="rounded-md border border-bb-amber/30 bg-bb-amber/5 px-3 py-2">
                    <Label>The catch</Label>
                    <p className="mt-1 text-xs leading-snug text-bb-amber">{tool.catch || "None noted"}</p>
                </div>
            </div>

            {tool.stack_fit && (
                <p className="text-[11px] text-terminal-muted">
                    <span className="font-semibold uppercase tracking-wider text-terminal-dim">Fits </span>
                    {tool.stack_fit}
                </p>
            )}

            {tool.how_it_helps && (
                <div>
                    <Label>How it helps you</Label>
                    <p className="mt-1 text-xs leading-relaxed text-terminal-text">{tool.how_it_helps}</p>
                </div>
            )}

            {tool.how_to_start.length > 0 && (
                <div>
                    <Label>What to do first</Label>
                    <ol className="mt-1 space-y-1">
                        {tool.how_to_start.map((step, idx) => (
                            <li key={idx} className="flex gap-2 text-xs leading-snug text-terminal-text">
                                <span className="flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-bb-orange/20 text-[10px] font-semibold text-bb-orange">
                                    {idx + 1}
                                </span>
                                <span>{step}</span>
                            </li>
                        ))}
                    </ol>
                </div>
            )}

            <div className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-terminal-border pt-2.5 text-[11px] text-terminal-muted">
                {tool.url && (
                    <ExtLink href={tool.url} className="font-semibold text-bb-orange hover:underline">
                        Open site ↗
                    </ExtLink>
                )}
                {tool.repo_url && tool.repo_url !== tool.url && (
                    <ExtLink href={tool.repo_url} className="hover:text-terminal-text">
                        GitHub
                    </ExtLink>
                )}
                {tool.discussion_url && tool.discussion_url !== tool.url && (
                    <ExtLink href={tool.discussion_url} className="hover:text-terminal-text">
                        Discussion
                    </ExtLink>
                )}
                <span>
                    via {tool.source}
                    {tool.source_date ? ` · ${formatDay(tool.source_date)}` : ""}
                    {tool.hn_points ? ` · ${tool.hn_points} points` : ""}
                </span>
            </div>
        </article>
    );
}

function RepoCardView({ repo, areas }: { repo: RepoCard; areas: Record<Area, string> }) {
    return (
        <article className="glass-card-hover flex flex-col gap-3 p-4">
            <div className="flex items-start justify-between gap-3">
                <ExtLink href={repo.url} className="min-w-0 break-words text-[14px] font-semibold text-terminal-text hover:text-bb-orange">
                    {repo.full_name}
                </ExtLink>
                <span className="shrink-0 text-xs font-semibold tabular-nums text-bb-amber">★ {formatStars(repo.stars)}</span>
            </div>
            <div className="flex flex-wrap gap-1.5">
                <Badge className={AREA_STYLE[repo.area]}>{areas[repo.area] ?? repo.area}</Badge>
                <Badge className="border-terminal-border text-terminal-muted">{REPO_KIND_LABEL[repo.kind]}</Badge>
                {repo.is_new_release && <Badge className="border-bb-orange/60 bg-bb-orange/15 text-bb-orange">New repo</Badge>}
                {repo.fit === "HIGH" && <Badge className="border-bb-green/50 text-bb-green">Strong fit</Badge>}
            </div>
            {repo.description && <p className="text-xs leading-snug text-terminal-muted">{repo.description}</p>}
            {repo.why_useful && (
                <div>
                    <Label>Why it is useful</Label>
                    <p className="mt-1 text-xs leading-relaxed text-terminal-text">{repo.why_useful}</p>
                </div>
            )}
            {repo.how_to_use && (
                <div>
                    <Label>How to use it</Label>
                    <p className="mt-1 text-xs leading-relaxed text-terminal-text">{repo.how_to_use}</p>
                </div>
            )}
            <div className="mt-auto flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-terminal-border pt-2.5 text-[11px] text-terminal-muted">
                <ExtLink href={repo.url} className="font-semibold text-bb-orange hover:underline">
                    Open on GitHub ↗
                </ExtLink>
                {repo.language && <span>{repo.language}</span>}
                {repo.license && repo.license !== "NOASSERTION" && <span>{repo.license}</span>}
                <span>Updated {formatDay(repo.pushed_at)}</span>
            </div>
        </article>
    );
}

const PAGE_STATUS: Record<OfficialPage["status"], { label: string; style: string }> = {
    BASELINE: { label: "First copy saved", style: "text-terminal-muted" },
    UNCHANGED: { label: "No change", style: "text-bb-green" },
    CHANGED: { label: "Changed", style: "text-bb-red" },
    UNREADABLE: { label: "Couldn't read", style: "text-bb-amber" },
};

function ChangeLines({ added, removed }: { added?: string[]; removed?: string[] }) {
    if (!added?.length && !removed?.length) return null;
    return (
        <ul className="mt-1 space-y-0.5 font-data text-[11px] leading-snug">
            {(removed ?? []).map((l, i) => (
                <li key={`r${i}`} className="text-bb-red">− {l}</li>
            ))}
            {(added ?? []).map((l, i) => (
                <li key={`a${i}`} className="text-bb-green">+ {l}</li>
            ))}
        </ul>
    );
}

function YourToolsView({
    inUse,
    rows,
    edition,
    official,
    changes,
}: {
    inUse: InUseTool[];
    rows: ToolStatusRow[];
    edition: Edition | null;
    official: OfficialCheck | null | undefined;
    changes: OfficialChange[];
}) {
    const byId = new Map(rows.map((r) => [r.id, r]));
    const pagesById = new Map((official?.tools ?? []).map((t) => [t.id, t.pages]));
    return (
        <div className="space-y-3">
            <p className="text-xs text-terminal-muted">
                Every day the radar reads each tool&apos;s own pricing and free-plan pages and compares the lines that state a limit with
                the last saved copy. A change there is confirmed. News headlines only count as &quot;watch&quot;.
                {official?.checked_at ? ` Last check ${formatIst(official.checked_at)} IST.` : " The first check runs with the next daily scan."}
            </p>
            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                {inUse.map((tool) => {
                    const row = byId.get(tool.id);
                    const recent = changes.filter((c) => c.tool_id === tool.id);
                    const pages = pagesById.get(tool.id) ?? [];
                    const status: ToolStatus = row?.status ?? (recent.length ? "WATCH" : "OK");
                    const meta = row || recent.length || pages.length ? STATUS_META[status] : null;
                    const headlineOnly = row && row.status !== "OK" && !row.confirmed && !recent.length;
                    return (
                        <article key={tool.id} className="glass-card flex flex-col gap-2.5 p-4">
                            <div className="flex items-start justify-between gap-2">
                                <div>
                                    <p className="text-[15px] font-semibold text-terminal-text">{tool.name}</p>
                                    <p className="mt-0.5 text-[11px] text-terminal-muted">{tool.use}</p>
                                </div>
                                {meta ? (
                                    <Badge className={`shrink-0 ${meta.style}`}>{headlineOnly ? "Watch (headline)" : meta.label}</Badge>
                                ) : (
                                    <Badge className="shrink-0 border-terminal-border text-terminal-dim">Not checked yet</Badge>
                                )}
                            </div>
                            <div className="rounded-md border border-terminal-border bg-terminal-bg px-3 py-2">
                                <Label>What you rely on</Label>
                                <p className="mt-1 text-xs leading-snug text-terminal-text">{tool.free_rule}</p>
                            </div>

                            {recent.length > 0 && (
                                <div className="rounded-md border border-bb-red/40 bg-bb-red/5 px-3 py-2">
                                    <Label>Official page changed</Label>
                                    {recent.slice(0, 2).map((c, idx) => (
                                        <div key={idx} className="mt-1">
                                            <p className="text-[11px] text-terminal-muted">
                                                <ExtLink href={c.url} className="text-bb-orange hover:underline">{c.label}</ExtLink> · {formatDay(c.date)}
                                            </p>
                                            <ChangeLines added={c.added} removed={c.removed} />
                                        </div>
                                    ))}
                                </div>
                            )}

                            {row && (
                                <div>
                                    <Label>This week{edition ? ` (${edition.week})` : ""}</Label>
                                    <p className={`mt-1 text-xs leading-snug ${row.status === "OK" ? "text-terminal-text" : row.status === "WATCH" ? "text-bb-amber" : "text-bb-red"}`}>
                                        {row.note}
                                    </p>
                                    {row.evidence.filter((ev) => ev.kind !== "official").length > 0 && (
                                        <ul className="mt-1.5 space-y-1">
                                            {row.evidence.filter((ev) => ev.kind !== "official").map((ev, idx) => (
                                                <li key={idx} className="text-[11px] leading-snug">
                                                    <span className="text-terminal-dim">Headline: </span>
                                                    <ExtLink href={ev.url} className="text-bb-orange hover:underline">
                                                        {ev.title}
                                                    </ExtLink>
                                                    {ev.date && <span className="text-terminal-dim"> · {formatDay(ev.date)}</span>}
                                                </li>
                                            ))}
                                        </ul>
                                    )}
                                </div>
                            )}

                            {pages.length > 0 && (
                                <ul className="space-y-0.5 text-[11px]">
                                    {pages.map((pg) => (
                                        <li key={pg.url} className="flex justify-between gap-2">
                                            <ExtLink href={pg.url} className="text-terminal-muted hover:text-terminal-text">{pg.label}</ExtLink>
                                            <span className={PAGE_STATUS[pg.status].style}>{PAGE_STATUS[pg.status].label}</span>
                                        </li>
                                    ))}
                                </ul>
                            )}

                            <div className="mt-auto flex gap-3 border-t border-terminal-border pt-2.5 text-[11px]">
                                <ExtLink href={tool.pricing_url} className="font-semibold text-bb-orange hover:underline">
                                    Pricing ↗
                                </ExtLink>
                                <ExtLink href={tool.docs_url} className="text-terminal-muted hover:text-terminal-text">
                                    Free plan rules ↗
                                </ExtLink>
                            </div>
                        </article>
                    );
                })}
            </div>
        </div>
    );
}

function FindsView({ finds }: { finds: Finds | null }) {
    if (!finds) return <Empty text="No finds yet. The daily scan fills this list." />;
    const changeStyle: Record<string, string> = {
        ADDED: "border-bb-green/50 text-bb-green",
        CHANGED: "border-bb-amber/50 text-bb-amber",
        REMOVED: "border-bb-red/50 text-bb-red",
    };
    return (
        <div className="space-y-3">
            <p className="text-xs text-terminal-muted">
                Collected automatically on {formatIst(finds.collected_at)} IST and not reviewed yet. The best of these go into next
                week&apos;s picks.
            </p>
            <div className="grid gap-3 lg:grid-cols-3">
                <section className="glass-card p-4">
                    <h2 className="section-label mb-2">New GitHub repos</h2>
                    {finds.repos.length === 0 && <p className="text-xs text-terminal-dim">None today.</p>}
                    <ul className="space-y-2.5">
                        {finds.repos.map((r) => (
                            <li key={r.full_name} className="text-xs">
                                <div className="flex items-start justify-between gap-2">
                                    <ExtLink href={r.url} className="break-words font-semibold text-terminal-text hover:text-bb-orange">
                                        {r.full_name}
                                    </ExtLink>
                                    <span className="shrink-0 tabular-nums text-bb-amber">★ {formatStars(r.stars)}</span>
                                </div>
                                {r.description && <p className="mt-0.5 line-clamp-2 text-terminal-muted">{r.description}</p>}
                            </li>
                        ))}
                    </ul>
                </section>
                <section className="glass-card p-4">
                    <h2 className="section-label mb-2">New tools, best fit first</h2>
                    {(finds.new_tools ?? []).length === 0 && <p className="text-xs text-terminal-dim">None today.</p>}
                    <ul className="space-y-2.5">
                        {(finds.new_tools ?? []).map((t) => (
                            <li key={t.url} className="text-xs">
                                <div className="flex items-start justify-between gap-2">
                                    <ExtLink href={t.url} className="font-semibold text-terminal-text hover:text-bb-orange">
                                        {t.name.replace(/^Show HN:\s*/i, "")}
                                    </ExtLink>
                                    <span className="shrink-0 tabular-nums text-terminal-muted">Fit {t.fit_score}</span>
                                </div>
                                <p className="mt-0.5 text-terminal-dim">
                                    {t.source}
                                    {t.date ? ` · ${formatDay(t.date)}` : ""}
                                </p>
                            </li>
                        ))}
                    </ul>
                </section>
                <section className="glass-card p-4">
                    <h2 className="section-label mb-2">free-for.dev list changes</h2>
                    {finds.list_changes.length === 0 && <p className="text-xs text-terminal-dim">No changes in the last 2 weeks.</p>}
                    <ul className="space-y-2.5">
                        {finds.list_changes.map((c, idx) => (
                            <li key={`${c.name}-${idx}`} className="text-xs">
                                <div className="flex items-center gap-1.5">
                                    <Badge className={changeStyle[c.change]}>{c.change.toLowerCase()}</Badge>
                                    <ExtLink href={c.url} className="font-semibold text-terminal-text hover:text-bb-orange">
                                        {c.name}
                                    </ExtLink>
                                </div>
                                {c.desc && <p className="mt-0.5 line-clamp-3 text-terminal-muted">{c.desc}</p>}
                                {c.old_desc && <p className="mt-0.5 line-clamp-2 text-terminal-dim line-through">{c.old_desc}</p>}
                            </li>
                        ))}
                    </ul>
                </section>
            </div>
        </div>
    );
}

// ── Page ───────────────────────────────────────────────────────────────────

export default function ToolsRadarPage() {
    const [data, setData] = useState<RadarResponse | null>(null);
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState<string | null>(null);
    const [refreshMsg, setRefreshMsg] = useState<string | null>(null);
    const [tab, setTab] = useState<TabId>("picks");
    const [area, setArea] = useState<Area | "ALL">("ALL");
    const pollRef = useRef<ReturnType<typeof setTimeout> | null>(null);

    const fetchRadar = useCallback(async (): Promise<RadarResponse | null> => {
        try {
            const res = await authedFetch("/api/v1/tools-radar", { cache: "no-store" });
            if (!res.ok) {
                throw new Error(res.status === 404 ? "Tools Radar is not deployed on this backend yet." : `HTTP ${res.status}`);
            }
            const json = (await res.json()) as RadarResponse;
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
            const json = await fetchRadar();
            if (json?.generating) schedulePoll();
            else setRefreshMsg(null);
        }, POLL_WHILE_GENERATING_MS);
    }, [fetchRadar]);

    useEffect(() => {
        fetchRadar().then((json) => {
            if (json?.generating) schedulePoll();
        });
        return () => {
            if (pollRef.current) clearTimeout(pollRef.current);
        };
    }, [fetchRadar, schedulePoll]);

    const requestRefresh = useCallback(async () => {
        setRefreshMsg("Starting a new scan…");
        try {
            const res = await authedFetch("/api/v1/tools-radar/refresh", { method: "POST" });
            if (!res.ok) throw new Error(`HTTP ${res.status}`);
            const json = (await res.json()) as { status: string; retry_in_seconds?: number; reason?: string };
            if (json.status === "started" || json.status === "running") {
                setRefreshMsg("Scanning GitHub, Hacker News and free-tool lists, then picking the best. This takes 2 to 4 minutes.");
                setData((prev) => (prev ? { ...prev, generating: true } : prev));
                schedulePoll();
            } else if (json.status === "cooldown") {
                setRefreshMsg(`A new scan is available in ${formatWait(json.retry_in_seconds ?? 0)}.`);
            } else {
                setRefreshMsg(json.reason || "Could not start a new scan.");
            }
        } catch (err) {
            setRefreshMsg(err instanceof Error ? err.message : "Could not start a new scan.");
        }
    }, [schedulePoll]);

    const edition = data?.edition ?? null;
    const areas = data?.areas ?? DEFAULT_AREAS;
    const statusRows = edition?.your_tools ?? [];
    const watchIds = statusRows.filter((r) => r.status !== "OK").map((r) => r.id).concat((data?.official_changes ?? []).map((c) => c.tool_id));
    const watchCount = watchIds.filter((id, idx) => watchIds.indexOf(id) === idx).length;
    const cooldown = data?.refresh_available_in_seconds ?? 0;

    const filterArea = useCallback(<T extends { area: Area }>(items: T[]) => (area === "ALL" ? items : items.filter((i) => i.area === area)), [area]);
    const picks = useMemo(() => filterArea(edition?.top_picks ?? []), [edition, filterArea]);
    const worth = useMemo(() => filterArea(edition?.worth_knowing ?? []), [edition, filterArea]);
    const repos = useMemo(() => filterArea(edition?.repos ?? []), [edition, filterArea]);

    const tabs: Array<{ id: TabId; label: string; count?: number }> = [
        { id: "picks", label: "New this week", count: edition?.top_picks.length },
        { id: "worth", label: "Worth knowing", count: edition?.worth_knowing.length },
        { id: "repos", label: "GitHub repos", count: edition?.repos.length },
        { id: "status", label: "Your tools", count: data?.in_use.length },
        { id: "finds", label: "Latest finds" },
    ];
    const showAreaFilter = tab === "picks" || tab === "worth" || tab === "repos";

    return (
        <div className="page-shell">
            <PageHeader
                module="Tools Radar"
                title="Free tools radar"
                description="New free tools, useful GitHub repos and changes to the free plans you rely on, picked for your stack. A new edition every Monday; latest finds and free-plan checks every day."
                actions={
                    <div className="flex flex-col items-start gap-1 sm:items-end">
                        <button
                            type="button"
                            className="btn-primary"
                            onClick={requestRefresh}
                            disabled={!data || data.generating || cooldown > 0}
                            title={cooldown > 0 ? `Available in ${formatWait(cooldown)}` : "Run a new scan now"}
                        >
                            {data?.generating ? "Scanning…" : cooldown > 0 ? `Refresh in ${formatWait(cooldown)}` : "Refresh now"}
                        </button>
                        {data && (
                            <p className="text-[11px] text-terminal-dim">Next edition {formatIst(data.next_edition_at_ist)} IST</p>
                        )}
                    </div>
                }
            />

            {refreshMsg && <div className="glass-card border-bb-orange/40 p-3 text-xs text-terminal-text">{refreshMsg}</div>}
            {error && <div className="glass-card border-bb-red/50 p-4 text-sm text-bb-red">{error}</div>}
            {data?.last_error && (
                <div className="glass-card border-bb-amber/50 p-3 text-xs text-bb-amber">
                    The last scan on {formatIst(data.last_error.at)} did not finish: {data.last_error.error}
                </div>
            )}
            {loading && !data && <Empty text="Loading the radar…" />}

            {data && !edition && !data.generating && (
                <Empty text="No edition yet. The first scan runs on its own shortly, or press Refresh now." />
            )}
            {data && !edition && data.generating && (
                <div className="glass-card shimmer p-6 text-center text-sm text-terminal-muted">Scanning for the first edition…</div>
            )}

            {edition && (
                <>
                    <section className="glass-card overflow-hidden">
                        <div className="flex flex-col gap-2 border-l-2 border-bb-orange px-4 py-3 md:flex-row md:items-center md:justify-between">
                            <div className="min-w-0">
                                <p className="section-label">
                                    Edition {edition.week} · {formatIst(edition.generated_at)} IST
                                    {!data?.is_current_week && " · last week's edition"}
                                </p>
                                {edition.headline && <p className="mt-1 text-sm text-terminal-text">{edition.headline}</p>}
                            </div>
                        </div>
                    </section>

                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                        <Kpi label="New this week" value={String(edition.top_picks.length)} hint="Best-fit new free tools" />
                        <Kpi label="Worth knowing" value={String(edition.worth_knowing.length)} hint="Established free tools" />
                        <Kpi label="GitHub repos" value={String(edition.repos.length)} hint="Learning and tools" />
                        <Kpi
                            label="Your free tiers"
                            value={watchCount ? `${watchCount} to check` : "All steady"}
                            hint={`${statusRows.length} tools checked`}
                            tone={watchCount ? "warn" : "good"}
                        />
                    </div>
                </>
            )}

            {data && (
                <>
                    <div className="flex gap-1 overflow-x-auto border-b border-terminal-border pb-1">
                        {tabs.map((t) => (
                            <button
                                key={t.id}
                                type="button"
                                onClick={() => setTab(t.id)}
                                className={`shrink-0 rounded-md px-3 py-1.5 text-xs font-semibold ${
                                    tab === t.id ? "bg-bb-orange/15 text-bb-orange" : "text-terminal-muted hover:text-terminal-text"
                                }`}
                            >
                                {t.label}
                                {typeof t.count === "number" && <span className="ml-1.5 tabular-nums opacity-70">{t.count}</span>}
                            </button>
                        ))}
                    </div>

                    {showAreaFilter && edition && (
                        <div className="flex flex-wrap gap-1.5">
                            {(["ALL", ...Object.keys(areas)] as Array<Area | "ALL">).map((a) => (
                                <button
                                    key={a}
                                    type="button"
                                    onClick={() => setArea(a)}
                                    className={`rounded-full border px-3 py-1 text-[11px] font-semibold ${
                                        area === a ? "border-bb-orange bg-bb-orange/15 text-bb-orange" : "border-terminal-border text-terminal-muted hover:text-terminal-text"
                                    }`}
                                >
                                    {a === "ALL" ? "All areas" : areas[a]}
                                </button>
                            ))}
                        </div>
                    )}

                    {tab === "picks" && edition && (
                        picks.length ? (
                            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                                {picks.map((t) => <ToolCardView key={t.name} tool={t} areas={areas} />)}
                            </div>
                        ) : <Empty text="No picks in this area this week." />
                    )}
                    {tab === "worth" && edition && (
                        worth.length ? (
                            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                                {worth.map((t) => <ToolCardView key={t.name} tool={t} areas={areas} established />)}
                            </div>
                        ) : <Empty text="Nothing in this area this week." />
                    )}
                    {tab === "repos" && edition && (
                        repos.length ? (
                            <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-3">
                                {repos.map((r) => <RepoCardView key={r.full_name} repo={r} areas={areas} />)}
                            </div>
                        ) : <Empty text="No repos in this area this week." />
                    )}
                    {tab === "status" && (
                        <YourToolsView
                            inUse={data.in_use}
                            rows={statusRows}
                            edition={edition}
                            official={data.official_check}
                            changes={data.official_changes ?? []}
                        />
                    )}
                    {tab === "finds" && <FindsView finds={data.finds} />}

                    {edition?.skipped_note && (tab === "picks" || tab === "worth") && (
                        <p className="text-[11px] text-terminal-dim">Skipped this week: {edition.skipped_note}</p>
                    )}
                    <p className="text-[11px] text-terminal-dim">
                        Sources: GitHub search, Hacker News (Show HN), Product Hunt, launch news, the free-for.dev list, and the official pricing
                        pages of the tools you use. The fit score comes from your stack keywords, popularity and freshness. Gemini only picks
                        and explains from what was found; links, stars and dates come from the sources. Free tiers change, so check the pricing
                        page before you rely on one.
                    </p>
                </>
            )}
        </div>
    );
}
