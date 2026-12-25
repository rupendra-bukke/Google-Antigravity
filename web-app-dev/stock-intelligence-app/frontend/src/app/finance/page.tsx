"use client";

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { authedFetch } from "@/lib/authedFetch";
import { fetchFinanceAccess, type FinanceAccess } from "@/lib/financeAccess";
import { useAuth } from "../context/AuthContext";
import {
    calcLine, computeFinance, serialToIso,
    type FinanceData, type FinanceSummary, type GoldCalcLine, type GoldScheme, type LedgerEntry,
} from "@/lib/financeCompute";
import PageHeader from "../components/PageHeader";

// Owner-only page. The backend checks the login email AND a PIN unlock before
// sending any data, and the data is read live from a private Google Sheet.
// Nothing is stored in the browser: the unlock token and the data live only in
// memory and are dropped when the page locks.

/** Lock again after this long with no taps, clicks, keys or scrolling. */
const IDLE_LOCK_MS = 5 * 60 * 1000;

const TABS = [
    { id: "overview", label: "Overview" },
    { id: "emi", label: "EMI & Loans" },
    { id: "chits", label: "Chits" },
    { id: "school", label: "School" },
    { id: "people", label: "People" },
    { id: "gold", label: "Gold" },
    { id: "check", label: "To Check" },
] as const;
type TabId = (typeof TABS)[number]["id"];

const INR = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
const money = (n: number) => INR.format(Math.round(n || 0));
function fmtDate(iso: string): string {
    if (!iso) return "No date";
    return new Date(iso + "T00:00:00Z").toLocaleDateString("en-IN", {
        day: "2-digit", month: "short", year: "numeric", timeZone: "UTC",
    });
}

type Tone = "good" | "bad" | "warn" | undefined;
const toneText = (t: Tone) => (t === "good" ? "text-bb-green" : t === "bad" ? "text-bb-red" : t === "warn" ? "text-bb-amber" : "text-terminal-text");
const toneChip = (t: Tone) =>
    t === "good" ? "bg-bb-green/15 text-bb-green" : t === "bad" ? "bg-bb-red/15 text-bb-red" : t === "warn" ? "bg-bb-amber/15 text-bb-amber" : "bg-terminal-bg text-terminal-muted";

function Kpi({ label, value, hint, tone }: { label: string; value: string; hint?: string; tone?: Tone }) {
    return (
        <div className="glass-card p-3">
            <p className="section-label">{label}</p>
            <p className={`mt-1.5 text-lg font-semibold tabular-nums ${toneText(tone)}`}>{value}</p>
            {hint && <p className="mt-0.5 text-[11px] text-terminal-muted">{hint}</p>}
        </div>
    );
}

function Card({ title, children }: { title?: string; children: ReactNode }) {
    return (
        <section className="glass-card p-4">
            {title && <h2 className="section-label mb-2">{title}</h2>}
            {children}
        </section>
    );
}

function Row({ title, sub, right, tone }: { title: ReactNode; sub?: ReactNode; right?: ReactNode; tone?: Tone }) {
    return (
        <div className="flex items-start justify-between gap-3 border-b border-terminal-border py-2 last:border-b-0">
            <div className="min-w-0">
                <p className="text-sm font-medium text-terminal-text">{title}</p>
                {sub && <p className="mt-0.5 text-xs text-terminal-muted">{sub}</p>}
            </div>
            <div className={`shrink-0 text-right text-sm tabular-nums ${toneText(tone)}`}>{right}</div>
        </div>
    );
}

function Chip({ children, tone }: { children: ReactNode; tone?: Tone }) {
    return <span className={`mr-1 mt-1 inline-block rounded-full px-2 py-0.5 text-[11px] ${toneChip(tone)}`}>{children}</span>;
}

function Flag({ on }: { on: boolean }) {
    return on ? <span className="ml-1 text-[11px] text-bb-amber">needs check</span> : null;
}

function Empty({ text }: { text: string }) {
    return <p className="py-1.5 text-xs text-terminal-muted">{text}</p>;
}

function Bar({ pct }: { pct: number }) {
    return (
        <div className="my-2 h-2 overflow-hidden rounded-full bg-terminal-bg">
            <div className="h-full rounded-full bg-bb-orange" style={{ width: `${Math.max(0, Math.min(100, pct))}%` }} />
        </div>
    );
}

/** "2027-01" as "Jan 2027". */
function fmtMonth(ym: string): string {
    return new Date(ym + "-01T00:00:00Z").toLocaleDateString("en-IN", { month: "short", year: "numeric", timeZone: "UTC" });
}

/** Friend ledger balance in plain words. Negative means you paid more than you owed. */
function ledgerHint(net: number): string {
    if (net < 0) return "You paid this much more than you owed";
    if (net > 0) return "You still owe this";
    return "Settled";
}

function BalanceLine({ points }: { points: LedgerEntry[] }) {
    // Rows with no date sit after the row above them (sortDate), so the line matches the Sheet's balance.
    const dated = points.filter((p) => p.sortDate);
    if (dated.length < 2) return <Empty text="Not enough dated entries for a chart." />;
    const w = 600, h = 140, pad = 8;
    const vals = dated.map((p) => p.balance);
    const min = Math.min(0, ...vals), max = Math.max(0, ...vals);
    const span = max - min || 1;
    const x = (i: number) => pad + (i / (dated.length - 1)) * (w - pad * 2);
    const y = (v: number) => pad + (1 - (v - min) / span) * (h - pad * 2);
    const path = dated.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p.balance).toFixed(1)}`).join(" ");
    return (
        <div>
            <svg viewBox={`0 0 ${w} ${h}`} className="h-36 w-full" preserveAspectRatio="none" role="img" aria-label="Friend ledger balance over time">
                <line x1={pad} x2={w - pad} y1={y(0)} y2={y(0)} stroke="#2a2e39" strokeDasharray="4 4" />
                <path d={path} fill="none" stroke="#2962ff" strokeWidth={2} vectorEffect="non-scaling-stroke" />
            </svg>
            <div className="flex justify-between text-[11px] text-terminal-muted">
                <span>{fmtDate(dated[0].sortDate)}</span>
                <span>{fmtDate(dated[dated.length - 1].sortDate)}</span>
            </div>
        </div>
    );
}

function Overview({ R }: { R: FinanceSummary }) {
    const parts = [
        { label: "EMIs", value: R.emiMonthly, color: "bg-bb-orange" },
        { label: "Insurance", value: R.insuranceMonthly, color: "bg-bb-green" },
        { label: "Chits", value: R.chitMonthly, color: "bg-bb-amber" },
        { label: "Loan interest", value: R.loanInterestMonthly, color: "bg-bb-red" },
    ];
    const total = R.monthlyOutflow || 1;
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <Kpi label="Monthly outflow" value={money(R.monthlyOutflow)} hint="EMIs, insurance, chits, loan interest" />
                <Kpi label="Still to pay" value={money(R.stillToPay)} hint="Chits, loan, school fees" />
                <Kpi label="Overdue" value={money(R.overdueAmount)} hint={`${R.overdue.length} item(s)`} tone={R.overdue.length ? "bad" : "good"} />
                <Kpi label="Friend ledger" value={money(Math.abs(R.friendNet))} hint={ledgerHint(R.friendNet)} />
                <Kpi label="Loan outstanding" value={money(R.loanOutstanding)} hint={`${money(R.loanInterestMonthly)} interest a month`} />
                <Kpi label="School fees due" value={money(R.schoolStillToPay)}
                    hint={R.schoolUnsplit > 0 ? `${money(R.schoolUnsplit)} paid, not yet split by school` : R.schoolUndated ? `${R.schoolUndated} fee(s) have no due date` : undefined} />
                <Kpi label="Chits paid" value={money(R.chitPaid)} hint={`${money(R.chitRemaining)} left`} />
                <Kpi label="To check" value={String(R.checksOpen)} hint="Open questions in the Sheet" tone={R.checksOpen ? "warn" : "good"} />
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
                <Card title="Overdue">
                    {R.overdue.length ? R.overdue.map((x) => (
                        <Row key={x.kind + x.what} title={x.what} sub={`${x.kind} · due ${fmtDate(x.date)}`} right={money(x.amount)} tone="bad" />
                    )) : <Empty text="Nothing overdue." />}
                </Card>
                <Card title="Due in the next 30 days">
                    {R.dueSoon.length ? R.dueSoon.map((x) => (
                        <Row key={x.kind + x.what} title={x.what} sub={`${x.kind} · ${fmtDate(x.date)}`} right={money(x.amount)} />
                    )) : <Empty text="Nothing with a date in the next 30 days." />}
                </Card>
            </div>
            <Card title="Where the monthly money goes">
                <div className="mb-3 flex h-3 overflow-hidden rounded-full bg-terminal-bg">
                    {parts.map((p) => (
                        <div key={p.label} className={p.color} style={{ width: `${(p.value / total) * 100}%` }} title={p.label} />
                    ))}
                </div>
                {parts.map((p) => (
                    <Row key={p.label} title={<span><span className={`mr-2 inline-block h-2 w-2 rounded-full ${p.color}`} />{p.label}</span>}
                        sub={p.label === "EMIs" ? `${R.emiActiveCount} active` : undefined} right={money(p.value)} />
                ))}
            </Card>
        </div>
    );
}

function EmiLoans({ R }: { R: FinanceSummary }) {
    const active = R.emis.filter((e) => e.status.toLowerCase() !== "closed");
    const closed = R.emis.filter((e) => e.status.toLowerCase() === "closed");
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
                <Kpi label="EMIs a month" value={money(R.emiMonthly)} hint={`${R.emiActiveCount} active`} />
                <Kpi label="Insurance a month" value={money(R.insuranceMonthly)} />
            </div>
            <Card title="Active EMIs and insurance">
                {active.length ? active.map((e) => (
                    <Row key={e.id || e.name} title={e.name}
                        sub={<>{e.type}{e.account && ` · from ${e.account}`}{e.total ? ` · loan ${money(e.total)}` : ""}{e.lastDate ? ` · ends ${fmtDate(e.lastDate)}` : " · end date missing"}<Flag on={e.flag} /></>}
                        right={money(e.monthly)} />
                )) : <Empty text="No active EMIs." />}
            </Card>
            {closed.length > 0 && (
                <Card title="Closed">
                    {closed.map((e) => <Row key={e.id || e.name} title={e.name} sub={<Flag on={e.flag} />} right="Closed" />)}
                </Card>
            )}
            {R.loans.length ? R.loans.map((l) => (
                <Card key={l.id} title={`Loan · ${l.name || l.id}`}>
                    <Row title={l.lender || "Lender"} sub={<>{l.type}{l.start && ` · from ${fmtDate(l.start)}`}<Flag on={l.flag} /></>} right={l.status} />
                    <Row title="Outstanding" sub={`of ${money(l.principal)}`} right={money(l.outstanding)} tone={l.outstanding ? "bad" : "good"} />
                    <Row title="Interest now" sub={`${(l.rate * 100).toFixed(1)}% a month`} right={`${money(l.monthlyInterest)} / month`} />
                    <Row title="Paid so far" sub={`Principal ${money(l.repaid)}`} right={`Interest ${money(l.interestPaid)}`} />
                    {l.payments.length > 0 && (
                        <div className="mt-1">{l.payments.map((p, i) => <Chip key={i}>{`${fmtDate(p.date)} ${p.type} ${money(p.amount)}`}</Chip>)}</div>
                    )}
                </Card>
            )) : <Card title="Loans"><Empty text="No loans." /></Card>}
        </div>
    );
}

function Chits({ R }: { R: FinanceSummary }) {
    const pct = R.chitCommitment ? Math.round((R.chitPaid / R.chitCommitment) * 100) : 0;
    const active = R.chits.filter((c) => !c.closed).length;
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <Kpi label="Paid" value={money(R.chitPaid)} hint={`of ${money(R.chitCommitment)} (${pct}%)`} />
                <Kpi label="Remaining" value={money(R.chitRemaining)} />
                <Kpi label="Monthly now" value={money(R.chitMonthly)} hint={`${active} active set(s)`} />
                <Kpi label="Sets" value={`${active} active · ${R.chits.length - active} closed`} />
            </div>
            <Card title="Still to pay, by month">
                {R.chitSchedule.length ? R.chitSchedule.map((run) => (
                    <Row key={run.from}
                        title={run.months > 1 ? `${fmtMonth(run.from)} to ${fmtMonth(run.to)}` : fmtMonth(run.from)}
                        sub={`${run.months} month(s) · ${money(run.amount * run.months)} in total`}
                        right={`${money(run.amount)} / month`} />
                )) : <Empty text="Nothing left to pay on chits." />}
            </Card>
            {R.chits.length ? R.chits.map((s) => {
                const setPct = s.commitment ? Math.round((s.paid / s.commitment) * 100) : 0;
                return (
                    <Card key={s.id}>
                        <div className="flex items-start justify-between gap-2">
                            <p className="text-sm font-semibold text-terminal-text">{s.name}<Flag on={s.flag} /></p>
                            <Chip tone={s.closed ? "good" : undefined}>{s.closed ? "Closed" : "Active"}</Chip>
                        </div>
                        <p className="text-xs text-terminal-muted">
                            {money(s.monthly)} a month · {s.paidCount} of {s.count} paid
                            {s.closed ? (s.lastDate && ` · finished ${fmtDate(s.lastDate)}`) : (s.nextDue && ` · next ${fmtDate(s.nextDue)}`)}
                            {!s.closed && s.lastDate && ` · last ${fmtDate(s.lastDate)}`}{s.prize && ` · prize: ${s.prize}`}
                        </p>
                        <Bar pct={setPct} />
                        <p className="text-xs text-terminal-muted">{money(s.paid)} paid · {money(s.remaining)} left ({setPct}%)</p>
                        <div className="mt-2">
                            {s.inst.map((p) => (
                                <Chip key={p.id || p.no} tone={p.state === "Paid" ? "good" : p.state === "Overdue" ? "bad" : p.state === "Partial" ? "warn" : undefined}>
                                    {`#${p.no} ${p.due ? fmtDate(p.due) : ""} ${p.state}`}
                                </Chip>
                            ))}
                        </div>
                    </Card>
                );
            }) : <Card><Empty text="No chit sets." /></Card>}
        </div>
    );
}

function School({ R }: { R: FinanceSummary }) {
    const hasPayments = R.schoolPayments.length > 0;
    const pct = R.schoolDue ? Math.round((R.schoolSplit / R.schoolDue) * 100) : 0;
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <Kpi label="Total fees" value={money(R.schoolDue)} hint={`${R.children.length} child(ren)`} />
                <Kpi label="Paid" value={money(hasPayments ? R.schoolPaidToSchool : R.schoolSplit)}
                    hint={hasPayments ? `${R.schoolPayments.length} payment(s) to school` : undefined} tone="good" />
                <Kpi label="Still to pay" value={money(R.schoolStillToPay)} tone={R.schoolStillToPay ? "bad" : "good"}
                    hint={R.schoolUndated ? `${R.schoolUndated} fee(s) have no due date` : undefined} />
                {hasPayments && (
                    <Kpi label="Not yet split" value={money(R.schoolUnsplit)}
                        hint={R.schoolUnsplit < 0 ? "School split more than the payments listed" : "Paid, school has not split it yet"}
                        tone={R.schoolUnsplit === 0 ? "good" : "warn"} />
                )}
            </div>
            <Card title="Paid so far">
                <Bar pct={pct} />
                <p className="text-xs text-terminal-muted">{money(R.schoolSplit)} split onto fees of {money(R.schoolDue)} ({pct}%)</p>
            </Card>
            {R.children.length ? (
                <div className="grid gap-3 lg:grid-cols-2">
                    {R.children.map((c) => (
                        <Card key={c.name} title={`${c.name}${c.grade ? ` · ${c.grade}` : ""}`}>
                            <Row title="Remaining" sub={`${money(c.paid)} paid of ${money(c.due)}`} right={money(c.balance)} tone={c.balance ? "bad" : "good"} />
                            {c.fees.map((f) => (
                                <Row key={f.id || f.type} title={f.type}
                                    sub={<>{f.year && `${f.year} · `}{f.dueDate ? `Due ${fmtDate(f.dueDate)}` : "No due date"} · {money(f.due)}{f.paid > 0 && f.balance > 0 ? ` · ${money(f.paid)} paid` : ""}<Flag on={f.flag} /></>}
                                    right={f.status === "Paid" ? <Chip tone="good">Paid</Chip> : <Chip tone={f.status === "Partial" ? "warn" : "bad"}>{`${f.status} ${money(f.balance)}`}</Chip>} />
                            ))}
                        </Card>
                    ))}
                </div>
            ) : <Card><Empty text="No school fees." /></Card>}
            <Card title="Payments to school">
                {hasPayments ? (
                    <>
                        {R.schoolYears.map((y) => (
                            <Row key={y.year || "none"} title={y.year || "No academic year"}
                                sub={`${y.count} payment(s) · ${money(y.split)} split by school`}
                                right={<>{money(y.paidToSchool)}{y.unsplit !== 0 && <div className="text-xs text-bb-amber">{money(y.unsplit)} not split</div>}</>} />
                        ))}
                        <div className="mt-2">
                            {R.schoolPayments.map((p) => (
                                <Row key={p.id || p.date} title={money(p.amount)}
                                    sub={<>{fmtDate(p.date)}{p.method && ` · ${p.method}`}{p.splitNote && ` · ${p.splitNote}`}<Flag on={p.flag} /></>}
                                    right={p.year} />
                            ))}
                        </div>
                    </>
                ) : <Empty text="No lump sums yet. Add them on the School Payments tab of the Sheet." />}
            </Card>
        </div>
    );
}

function People({ R }: { R: FinanceSummary }) {
    const latest = R.ledger.slice().reverse().slice(0, 15);
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-3 gap-2">
                <Kpi label="Credit" value={money(R.friendCredit)} hint="Spent for you or received" />
                <Kpi label="Debit" value={money(R.friendDebit)} hint="Paid back, given or adjusted" />
                <Kpi label={R.friendNet < 0 ? "Paid more than owed" : "Balance"} value={money(Math.abs(R.friendNet))}
                    hint={ledgerHint(R.friendNet)} tone={R.friendNet < 0 ? "good" : R.friendNet > 0 ? "bad" : undefined} />
            </div>
            <Card title="Friend ledger balance over time"><BalanceLine points={R.ledger} /></Card>
            <div className="grid gap-3 lg:grid-cols-2">
                <Card title="By person">
                    {R.people.length ? R.people.map((p) => (
                        <Row key={p.name} title={p.name} sub={`${p.count} entries · credit ${money(p.credit)} · debit ${money(p.debit)}`} right={money(p.credit - p.debit)} />
                    )) : <Empty text="No entries." />}
                </Card>
                <Card title="Latest entries">
                    {latest.length ? latest.map((t) => (
                        <Row key={t.id || t.i} title={t.desc || t.type}
                            sub={<>{fmtDate(t.date)}{t.approx && " (approx)"} · {t.person}<Flag on={t.flag} /></>}
                            right={<>{t.credit > 0 && <div className="text-bb-green">+{money(t.credit)}</div>}{t.debit > 0 && <div className="text-bb-red">-{money(t.debit)}</div>}</>} />
                    )) : <Empty text="No entries." />}
                </Card>
            </div>
            <Card title="Family">
                <Row title="Remaining to receive" sub={`${money(R.familyReceived)} received of ${money(R.familyDue)}`} right={money(R.familyRemaining)}
                    tone={R.familyRemaining > 0 ? "bad" : "good"} />
                <Bar pct={R.familyDue ? (R.familyReceived / R.familyDue) * 100 : 0} />
                {(["owed", "received", "other"] as const).map((kind) => {
                    const rows = R.family.filter((x) => x.kind === kind);
                    if (!rows.length) return null;
                    return (
                        <div key={kind} className="mt-2">
                            <p className="section-label">{kind === "owed" ? "Owed to you" : kind === "received" ? "Received" : "Kept separate (not counted)"}</p>
                            {rows.map((x) => (
                                <Row key={x.id || x.what} title={x.what}
                                    sub={<>{x.date ? fmtDate(x.date) : "No date"}{kind === "other" && x.notes && ` · ${x.notes}`}<Flag on={x.flag} /></>}
                                    right={kind === "owed" ? money(x.due) : kind === "received" ? <span className="text-bb-green">{money(x.received)}</span> : "-"} />
                            ))}
                        </div>
                    );
                })}
            </Card>
            <Card title="Debt settlements">
                {R.debts.length ? R.debts.map((d) => (
                    <Row key={d.id} title={`${d.lender}${d.type ? ` · ${d.type}` : ""}`}
                        sub={<>{d.date && `${fmtDate(d.date)} · `}Payment: {d.payStatus} · Closure: {d.closure} · No-dues: {d.noDues}<Flag on={d.flag} /></>}
                        right={d.settlement ? money(d.settlement) : "-"} />
                )) : <Empty text="None." />}
            </Card>
        </div>
    );
}


const grams = (n: number) => `${(n || 0).toFixed(3)} g`;

/** Format a Gold Calculator value from the unit in its label: (₹), (%), (g), or a date. */
function calcValue(line: GoldCalcLine | undefined): string {
    if (!line) return "-";
    const v = line.value;
    const label = line.label.toLowerCase();
    if (typeof v === "number") {
        // Units first: "22K rate on purchase date (₹/g)" is money, not a date.
        if (label.includes("₹")) return money(v);
        if (label.includes("(%)")) return `${(Math.abs(v) <= 1 ? v * 100 : v).toFixed(1)}%`;
        if (/\(g\)/.test(label)) return grams(v);
        if (/\bdate\b/.test(label)) return fmtDate(serialToIso(v));
        if (/\bschemes\b/.test(label)) return String(v);
        return String(Math.round(v * 1000) / 1000);
    }
    const t = String(v ?? "").trim();
    return t || "-";
}

/** Labels used for the calculator summary. Each is looked up by name, so the rows can move. */
const CALC = {
    purchaseDate: "Purchase date",
    purchaseRate: "22K rate on purchase date (₹/g)",
    todayRate: "Today's 22K rate (₹/g)",
    perGram: "Chain cost per gram (₹)",
    budget: "Extra cash budget (₹)",
    sameDayRule: "Schemes allowed in one purchase?",
    perSchemeRule: "Separate weight/amount choice per scheme?",
    bestOption: "Best eligible option",
    bestValue: "Best eligible value (₹)",
    goldGrams: "Gold weight available (g)",
    maxChain: "Max chain weight within budget (g)",
    chainWeight: "Chain weight (g)",
    totalCost: "Total chain cost (₹)",
    extraCash: "Extra cash needed (₹)",
    withinBudget: "Within budget?",
    recommendation: "Recommendation",
};

/** Both ways of redeeming the included schemes together, from the calculator. */
const CALC_WAYS = [
    { name: "All by weight", value: "All by weight: value (₹)", chain: "All by weight: chain (g)" },
    { name: "All by amount", value: "All by amount: value (₹)", chain: "All by amount: chain (g)" },
    { name: "Best per scheme", value: "Best per scheme: value (₹)", chain: "Best per scheme: chain (g)" },
    { name: "Your chosen options", value: "Your chosen options: value (₹)", chain: "Your chosen options: chain (g)" },
];

function OptionBox({ title, value, chain, extra, best, chosen }: {
    title: string; value: number; chain: number; extra?: ReactNode; best: boolean; chosen: boolean;
}) {
    return (
        <div className={`rounded-md border p-3 ${best ? "border-bb-green/60 bg-bb-green/5" : "border-terminal-border"}`}>
            <div className="flex items-center justify-between gap-2">
                <p className="section-label">{title}</p>
                <div>{best && <Chip tone="good">Better</Chip>}{chosen && <Chip>Chosen</Chip>}</div>
            </div>
            <p className="mt-1 text-lg font-semibold tabular-nums text-terminal-text">{money(value)}</p>
            <p className="text-xs text-terminal-muted">Covers a chain of <span className="text-terminal-text">{grams(chain)}</span></p>
            {extra && <p className="mt-1 text-xs text-terminal-muted">{extra}</p>}
        </div>
    );
}

function GoldSchemeCard({ g }: { g: GoldScheme }) {
    const pct = g.tenure ? Math.round((g.paidCount / g.tenure) * 100) : 0;
    const chosenW = /^w/i.test(g.chosen);
    const chosenA = /^a/i.test(g.chosen);
    const tone: Tone = g.redeemed ? "good" : g.active ? undefined : "warn";
    return (
        <Card>
            <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                    <p className="text-sm font-semibold text-terminal-text">{g.name}<Flag on={g.flag} /></p>
                    <p className="text-xs text-terminal-muted">
                        {[g.id, g.jeweller, g.purpose].filter(Boolean).join(" · ")}
                    </p>
                </div>
                <Chip tone={tone}>{g.status}</Chip>
            </div>
            <p className="mt-1 text-xs text-terminal-muted">
                {money(g.monthly)} a month · {g.paidCount} of {g.tenure} paid
                {g.joined && ` · joined ${fmtDate(g.joined)}`}{g.matures && ` · matures ${fmtDate(g.matures)}`}
                {g.redeemedOn && ` · redeemed ${fmtDate(g.redeemedOn)}`}
            </p>
            <Bar pct={pct} />
            <div className="grid grid-cols-2 gap-x-3 sm:grid-cols-4">
                <Row title="Paid" sub={`of ${money(g.planned)}`} right={money(g.paid)} />
                <Row title="Left" sub={`${g.left} instalment(s)`} right={money(g.remaining)} tone={g.remaining ? "warn" : "good"} />
                <Row title="Gold so far" sub={g.avgRate ? `avg ${money(g.avgRate)}/g` : undefined} right={grams(g.weight)} />
                <Row title="Est. at maturity" sub={g.estWeight !== g.weight ? "estimate" : undefined} right={grams(g.estWeight)} />
            </div>

            <p className="section-label mt-3">Redeem by weight or by amount</p>
            <div className="mt-1 grid gap-2 sm:grid-cols-2">
                <OptionBox title="Weight option" value={g.byWeight.value} chain={g.byWeight.chain}
                    best={g.better === "Weight"} chosen={chosenW}
                    extra={g.byWeight.extraForSameWeight > 0
                        ? <>A {grams(g.estWeight)} chain needs about {money(g.byWeight.extraForSameWeight)} extra cash</>
                        : undefined} />
                <OptionBox title="Amount option" value={g.byAmount.value} chain={g.byAmount.chain}
                    best={g.better === "Amount"} chosen={chosenA} />
            </div>
            <p className="mt-2 text-xs text-terminal-muted">
                {g.better ? <>Better now: <span className="text-bb-green">{g.better.toLowerCase()} option</span>, worth {money(g.betterValue)}. </> : null}
                {g.breakEven > 0 && <>The weight option wins when the 22K rate is above {money(g.breakEven)}/g; below that the amount option wins.</>}
            </p>
            {(g.chosen || g.chosenValue > 0) && (
                <p className="mt-1 text-xs text-terminal-muted">
                    Counted in the purchase as: {g.chosen || "the better option"} · {money(g.chosenValue)}{!g.include && " (not included in the purchase)"}
                </p>
            )}
            {(g.settleWeight > 0 || g.settleAmount > 0) && (
                <p className="mt-1 text-xs text-terminal-muted">Settled: {g.settleWeight > 0 && grams(g.settleWeight)} {g.settleAmount > 0 && money(g.settleAmount)}</p>
            )}

            <p className="section-label mt-3">Payments</p>
            {g.payments.length ? g.payments.map((p) => (
                <Row key={p.id || p.no}
                    title={`#${p.no}${p.covered > 1 ? ` (${p.covered} instalments)` : ""}`}
                    sub={<>{p.date ? fmtDate(p.date) : p.paid ? "No date" : "Not paid yet"}{p.rate > 0 && ` · ${money(p.rate)}/g`}{p.weight > 0 && ` · ${grams(p.weight)}`}<Flag on={p.flag} /></>}
                    right={<>{money(p.amount)}<div><Chip tone={p.paid ? "good" : undefined}>{p.status}</Chip></div></>} />
            )) : <Empty text="No payments for this scheme on the Gold Scheme Payments tab." />}
            {g.payments.length > 0 && (
                <p className="mt-1 text-xs text-terminal-muted">
                    Payments tab: {money(g.paymentsPaid)} paid, {grams(g.paymentsWeight)}{g.upcoming > 0 && `, ${g.upcoming} instalment(s) to come`}
                    {Math.round(g.paymentsPaid) !== Math.round(g.paid) && <span className="text-bb-amber"> · differs from Paid To Date on the scheme row</span>}
                </p>
            )}
            {g.notes && <p className="mt-2 text-xs text-terminal-muted">{g.notes}</p>}
            {g.flag && g.checkNote && <p className="mt-1 text-xs text-bb-amber">To check: {g.checkNote}</p>}
        </Card>
    );
}

function GoldCalc({ lines }: { lines: GoldCalcLine[] }) {
    const [showAll, setShowAll] = useState(false);
    const L = (label: string) => calcLine(lines, label);
    const V = (label: string) => calcValue(L(label));
    const rec = L(CALC.recommendation);
    const within = V(CALC.withinBudget);
    const sections = useMemo(() => Array.from(new Set(lines.map((l) => l.section))), [lines]);
    if (!lines.length) return <Card title="Gold calculator"><Empty text="No Gold Calculator tab in the Sheet." /></Card>;
    return (
        <Card title="Gold calculator">
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <Kpi label="Best option" value={V(CALC.bestOption)} hint={`${V(CALC.bestValue)} · ${V(CALC.goldGrams)} of 22K`} />
                <Kpi label="Heaviest chain in budget" value={V(CALC.maxChain)} hint={`at ${V(CALC.perGram)} per gram`} />
                <Kpi label="Chain cost" value={V(CALC.totalCost)} hint={`for a ${V(CALC.chainWeight)} chain`} />
                <Kpi label="Extra cash" value={V(CALC.extraCash)} hint={`budget ${V(CALC.budget)} · within: ${within}`}
                    tone={/^y/i.test(within) ? "good" : /^n/i.test(within) ? "bad" : undefined} />
            </div>
            <p className="section-label mt-3">All schemes together</p>
            {CALC_WAYS.filter((w) => L(w.value)).map((w) => (
                <Row key={w.name} title={w.name} sub={`Covers a chain of ${V(w.chain)}`} right={V(w.value)} />
            ))}
            <p className="section-label mt-3">Rates and rules used</p>
            <Row title="Purchase date" right={V(CALC.purchaseDate)} />
            <Row title="22K rate: purchase day / today" right={`${V(CALC.purchaseRate)} / ${V(CALC.todayRate)}`} />
            <Row title="One purchase for all schemes?" right={V(CALC.sameDayRule)} tone={/confirm/i.test(V(CALC.sameDayRule)) ? "warn" : undefined} />
            <Row title="Weight or amount per scheme?" right={V(CALC.perSchemeRule)} tone={/confirm/i.test(V(CALC.perSchemeRule)) ? "warn" : undefined} />
            {rec && <p className="mt-3 rounded-md bg-terminal-bg p-3 text-xs text-terminal-text">{calcValue(rec)}</p>}
            <button type="button" className="btn-ghost mt-3 w-full" onClick={() => setShowAll((x) => !x)}>
                {showAll ? "Hide all calculator rows" : "Show all calculator rows"}
            </button>
            {showAll && sections.map((sec) => (
                <div key={sec || "top"} className="mt-2">
                    {sec && <p className="section-label">{sec}</p>}
                    {lines.filter((l) => l.section === sec).map((l) => (
                        <Row key={l.label} title={l.label} sub={l.note || undefined} right={calcValue(l)} />
                    ))}
                </div>
            ))}
        </Card>
    );
}

function Gold({ R }: { R: FinanceSummary }) {
    const open = R.gold.filter((g) => !g.redeemed);
    const redeemed = R.gold.filter((g) => g.redeemed);
    const active = R.gold.filter((g) => g.active).length;
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2 lg:grid-cols-4">
                <Kpi label="Schemes" value={`${active} active · ${open.length - active} matured`} hint={redeemed.length ? `${redeemed.length} redeemed` : undefined} />
                <Kpi label="Paid in" value={money(R.goldPaid)} hint={`${money(R.goldRemaining)} left to pay`} />
                <Kpi label="Gold so far" value={grams(R.goldWeight)} hint={`about ${grams(R.goldEstWeight)} at maturity`} />
                <Kpi label="Monthly now" value={money(R.goldMonthly)} hint="Active schemes with instalments left" />
            </div>
            <GoldCalc lines={R.goldCalc} />
            {open.length ? (
                <div className="grid gap-3 xl:grid-cols-2">
                    {open.map((g) => <GoldSchemeCard key={g.id || g.name} g={g} />)}
                </div>
            ) : <Card><Empty text="No gold schemes. Add one row per scheme on the Gold Schemes tab." /></Card>}
            {redeemed.length > 0 && (
                <>
                    <p className="section-label">Redeemed</p>
                    <div className="grid gap-3 xl:grid-cols-2">
                        {redeemed.map((g) => <GoldSchemeCard key={g.id || g.name} g={g} />)}
                    </div>
                </>
            )}
        </div>
    );
}

function ToCheck({ R }: { R: FinanceSummary }) {
    const [sheet, setSheet] = useState("");
    const sheets = useMemo(() => Array.from(new Set(R.checks.map((c) => c.sheet))).filter(Boolean), [R.checks]);
    const items = R.checks.filter((c) => !sheet || c.sheet === sheet);
    return (
        <div className="space-y-3">
            <div className="grid grid-cols-2 gap-2">
                <Kpi label="Open questions" value={String(R.checksOpen)} hint="Answer them in the To Check tab" tone={R.checksOpen ? "warn" : "good"} />
                <Kpi label="Rows flagged" value={String(R.flagTotal)} hint="Needs Check = Yes" />
            </div>
            <select value={sheet} onChange={(e) => setSheet(e.target.value)}
                className="w-full rounded-md border border-terminal-border bg-terminal-panel px-3 py-2 text-sm text-terminal-text">
                <option value="">All tabs</option>
                {sheets.map((s) => <option key={s} value={s}>{s}</option>)}
            </select>
            <Card>
                {items.length ? items.map((c) => (
                    <Row key={c.id} title={`${c.sheet} · ${c.row} · ${c.field}`}
                        sub={<>{c.question}{c.value && <><br />Now: {c.value}</>}{c.answer && <><br />Your answer: {c.answer}</>}</>}
                        right={<Chip tone={/^open/i.test(c.status) ? "warn" : "good"}>{c.status}</Chip>} />
                )) : <Empty text="Nothing to check." />}
            </Card>
        </div>
    );
}

function PinInput({ value, onChange, label, autoFocus }: { value: string; onChange: (v: string) => void; label: string; autoFocus?: boolean }) {
    return (
        <label className="mt-3 block text-left">
            <span className="text-[11px] text-terminal-muted">{label}</span>
            <input
                type="password"
                inputMode="numeric"
                pattern="[0-9]*"
                autoComplete="off"
                autoFocus={autoFocus}
                maxLength={8}
                value={value}
                onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 8))}
                aria-label={label}
                className="mt-1 w-full rounded-md border border-terminal-border bg-terminal-bg px-3 py-3 text-center text-xl tracking-[0.5em] text-terminal-text outline-none focus:border-bb-orange"
            />
        </label>
    );
}

function LockIcon() {
    return (
        <svg className="mx-auto h-8 w-8 text-bb-orange" fill="none" stroke="currentColor" viewBox="0 0 24 24" aria-hidden="true">
            <rect x="5" y="11" width="14" height="10" rx="2" strokeWidth={1.8} />
            <path d="M8 11V8a4 4 0 0 1 8 0v3" strokeWidth={1.8} strokeLinecap="round" />
        </svg>
    );
}

type PinMode = "unlock" | "set" | "change";

/** One form for the three PIN screens. The PINs live only in this form's state and are cleared on submit. */
function PinForm({ mode, onSubmit, onCancel, busy, message, note }: {
    mode: PinMode;
    onSubmit: (pins: { pin: string; current?: string }) => void;
    onCancel?: () => void;
    busy: boolean;
    message: string | null;
    note: string | null;
}) {
    const [current, setCurrent] = useState("");
    const [pin, setPin] = useState("");
    const [again, setAgain] = useState("");
    const [localError, setLocalError] = useState<string | null>(null);
    const needsAgain = mode !== "unlock";
    const title = mode === "unlock" ? "Finance is locked" : mode === "set" ? "Set your Finance PIN" : "Change your PIN";
    const intro =
        mode === "unlock"
            ? "Enter your PIN to see your amounts."
            : mode === "set"
              ? "Choose a PIN of 4 to 8 digits. You'll enter it each time you open Finance. Only a scrambled version is saved."
              : "Enter your current PIN, then the new one twice.";
    const ready = pin.length >= 4 && (!needsAgain || again.length >= 4) && (mode !== "change" || current.length >= 4);

    return (
        <form
            className="glass-card mx-auto w-full max-w-xs p-5 text-center"
            onSubmit={(e) => {
                e.preventDefault();
                if (!ready || busy) return;
                if (needsAgain && pin !== again) {
                    setLocalError("The two new PINs don't match.");
                    setPin("");
                    setAgain("");
                    return;
                }
                setLocalError(null);
                onSubmit({ pin, current: mode === "change" ? current : undefined });
                setCurrent("");
                setPin("");
                setAgain("");
            }}
        >
            <LockIcon />
            <h2 className="mt-2 text-base font-semibold text-terminal-text">{title}</h2>
            <p className="mt-1 text-xs text-terminal-muted">{intro}</p>
            {note && <p className="mt-2 text-xs text-terminal-muted">{note}</p>}
            {mode === "change" && <PinInput label="Current PIN" value={current} onChange={setCurrent} autoFocus />}
            <PinInput label={mode === "unlock" ? "PIN" : "New PIN"} value={pin} onChange={setPin} autoFocus={mode !== "change"} />
            {needsAgain && <PinInput label="New PIN again" value={again} onChange={setAgain} />}
            {(localError || message) && <p className="mt-2 text-xs text-bb-red" role="alert">{localError || message}</p>}
            <button type="submit" className="btn-primary mt-4 w-full" disabled={busy || !ready}>
                {busy ? "Checking..." : mode === "unlock" ? "Unlock" : mode === "set" ? "Save PIN and open" : "Change PIN"}
            </button>
            {onCancel && (
                <button type="button" className="btn-ghost mt-2 w-full" onClick={onCancel} disabled={busy}>
                    Cancel
                </button>
            )}
        </form>
    );
}

export default function FinancePage() {
    const { user } = useAuth();
    const [access, setAccess] = useState<FinanceAccess | null>(null);
    const [tab, setTab] = useState<TabId>("overview");
    const [raw, setRaw] = useState<FinanceData | null>(null);
    const [error, setError] = useState<string | null>(null);
    const [loading, setLoading] = useState(false);
    const [unlocked, setUnlocked] = useState(false);
    const [busy, setBusy] = useState(false);
    const [pinError, setPinError] = useState<string | null>(null);
    const [lockNote, setLockNote] = useState<string | null>(null);
    const [changing, setChanging] = useState(false);
    const [changeNote, setChangeNote] = useState<string | null>(null);
    // Unlock token: memory only, never localStorage or cookies.
    const tokenRef = useRef<string | null>(null);

    // Fresh check every time the page opens, so a PIN set or reset elsewhere shows up.
    useEffect(() => {
        let alive = true;
        setAccess(null);
        if (!user?.id) return;
        fetchFinanceAccess(user.id, true).then((a) => {
            if (alive) setAccess(a);
        });
        return () => {
            alive = false;
        };
    }, [user?.id]);

    /** Drop the data and the token, and tell the server to end the unlock. */
    const lock = useCallback((note: string | null = null) => {
        const hadToken = tokenRef.current !== null;
        tokenRef.current = null;
        setRaw(null);
        setUnlocked(false);
        setChanging(false);
        setChangeNote(null);
        setError(null);
        setLockNote(note);
        if (hadToken) {
            authedFetch("/api/v1/finance/lock", { method: "POST", keepalive: true }).catch(() => undefined);
        }
    }, []);

    const load = useCallback(async (refresh = false) => {
        const token = tokenRef.current;
        if (!token) return;
        setLoading(true);
        setError(null);
        try {
            const res = await authedFetch(`/api/v1/finance/data${refresh ? "?refresh=true" : ""}`, {
                cache: "no-store",
                headers: { "X-Finance-Unlock": token },
            });
            if (res.status === 423) {
                lock("Your unlock ran out. Enter your PIN again.");
                return;
            }
            if (res.status === 403) throw new Error("This page is not available for this account.");
            if (!res.ok) {
                const body = await res.json().catch(() => null);
                throw new Error(body?.detail || `Could not load finance data (${res.status}).`);
            }
            const data = (await res.json()) as FinanceData;
            if (tokenRef.current === token) setRaw(data); // ignore if it locked meanwhile
        } catch (e) {
            setError(e instanceof Error ? e.message : "Could not load finance data.");
        } finally {
            setLoading(false);
        }
    }, [lock]);

    /** POST a PIN action; on success keep the new token. Returns true if it worked. */
    const pinCall = useCallback(async (path: string, body: object, withToken = false): Promise<boolean> => {
        setBusy(true);
        setPinError(null);
        try {
            const headers: Record<string, string> = { "Content-Type": "application/json" };
            if (withToken && tokenRef.current) headers["X-Finance-Unlock"] = tokenRef.current;
            const res = await authedFetch(`/api/v1/finance/${path}`, {
                method: "POST",
                cache: "no-store",
                headers,
                body: JSON.stringify(body),
            });
            const data = await res.json().catch(() => null);
            if (res.status === 423) {
                lock("Your unlock ran out. Enter your PIN again.");
                return false;
            }
            if (res.status === 409 && path !== "change-pin") {
                // PIN state changed elsewhere (set / not set): re-read it.
                if (user?.id) setAccess(await fetchFinanceAccess(user.id, true));
            }
            if (!res.ok || !data?.token) {
                setPinError(data?.detail || `Could not do that (${res.status}).`);
                return false;
            }
            tokenRef.current = data.token as string;
            return true;
        } catch (e) {
            setPinError(e instanceof Error ? e.message : "Could not reach the server. Check your connection.");
            return false;
        } finally {
            setBusy(false);
        }
    }, [lock, user?.id]);

    const unlockWith = useCallback(async (pin: string) => {
        if (await pinCall("unlock", { pin })) {
            setLockNote(null);
            setUnlocked(true);
            await load();
        }
    }, [pinCall, load]);

    const setFirstPin = useCallback(async (pin: string) => {
        if (await pinCall("set-pin", { pin })) {
            setAccess((a) => (a ? { ...a, pinState: "set", pinSource: "app" } : a));
            setLockNote(null);
            setUnlocked(true);
            await load();
        }
    }, [pinCall, load]);

    const changePinTo = useCallback(async (current: string, pin: string) => {
        if (await pinCall("change-pin", { current_pin: current, new_pin: pin }, true)) {
            setChanging(false);
            setChangeNote("PIN changed. Use the new PIN from now on.");
        }
    }, [pinCall]);

    // Auto-lock: after IDLE_LOCK_MS without use, and as soon as the page is hidden
    // (another browser tab, another app, phone screen off).
    useEffect(() => {
        if (!unlocked) return;
        let timer = window.setTimeout(() => lock("Locked after 5 minutes without use."), IDLE_LOCK_MS);
        const bump = () => {
            window.clearTimeout(timer);
            timer = window.setTimeout(() => lock("Locked after 5 minutes without use."), IDLE_LOCK_MS);
        };
        const onHide = () => {
            if (document.hidden) lock("Locked when you left the page.");
        };
        const onPageHide = () => lock();
        const events = ["pointerdown", "keydown", "touchstart", "wheel"] as const;
        events.forEach((ev) => window.addEventListener(ev, bump, { passive: true }));
        window.addEventListener("scroll", bump, { passive: true, capture: true });
        document.addEventListener("visibilitychange", onHide);
        window.addEventListener("pagehide", onPageHide);
        return () => {
            window.clearTimeout(timer);
            events.forEach((ev) => window.removeEventListener(ev, bump));
            window.removeEventListener("scroll", bump, { capture: true });
            document.removeEventListener("visibilitychange", onHide);
            window.removeEventListener("pagehide", onPageHide);
        };
    }, [unlocked, lock]);

    // Leaving the Finance page locks it too.
    useEffect(() => () => lock(), [lock]);

    const R = useMemo(() => (raw ? computeFinance(raw) : null), [raw]);

    if (access === null) {
        return (
            <div className="page-shell">
                <div className="glass-card p-6 text-center text-sm text-terminal-muted">Checking access... The server may take up to a minute to wake up.</div>
            </div>
        );
    }
    if (!access.allowed) {
        return (
            <div className="page-shell">
                <div className="glass-card p-6 text-center text-sm text-terminal-muted">This page is not available for this account.</div>
            </div>
        );
    }

    const canChangePin = access.pinSource !== "render";

    return (
        <div className="page-shell">
            <PageHeader
                module="Finance"
                title="Personal finance"
                description={
                    !unlocked
                        ? "Locked"
                        : raw?.updatedAt
                          ? `Live from your Google Sheet · updated ${raw.updatedAt}`
                          : "Live from your Google Sheet"
                }
                actions={
                    unlocked ? (
                        <div className="flex flex-wrap justify-end gap-2">
                            <button type="button" className="btn-ghost" onClick={() => load(true)} disabled={loading}>
                                {loading ? "Loading..." : "Refresh"}
                            </button>
                            {canChangePin && (
                                <button type="button" className="btn-ghost" onClick={() => { setPinError(null); setChangeNote(null); setChanging(true); }}>
                                    Change PIN
                                </button>
                            )}
                            <button type="button" className="btn-ghost" onClick={() => lock("Locked.")}>
                                Lock
                            </button>
                        </div>
                    ) : undefined
                }
            />

            {!unlocked && access.pinState === "unavailable" && (
                <div className="glass-card mx-auto max-w-md p-5 text-center text-sm text-bb-amber">
                    {access.pinMessage || "The PIN check isn't available on this server right now, so Finance stays locked."}
                </div>
            )}
            {!unlocked && access.pinState === "not_set" && (
                <div className="flex min-h-[55vh] items-center justify-center px-2">
                    <PinForm mode="set" onSubmit={({ pin }) => setFirstPin(pin)} busy={busy} message={pinError} note={null} />
                </div>
            )}
            {!unlocked && access.pinState === "set" && (
                <div className="flex min-h-[55vh] items-center justify-center px-2">
                    <PinForm mode="unlock" onSubmit={({ pin }) => unlockWith(pin)} busy={busy} message={pinError} note={lockNote} />
                </div>
            )}

            {unlocked && changing && (
                <PinForm
                    mode="change"
                    onSubmit={({ pin, current }) => changePinTo(current || "", pin)}
                    onCancel={() => { setChanging(false); setPinError(null); }}
                    busy={busy}
                    message={pinError}
                    note={null}
                />
            )}
            {unlocked && changeNote && <div className="glass-card border-bb-green/50 p-3 text-xs text-bb-green">{changeNote}</div>}

            {unlocked && (
                <>
                    <div className="flex gap-1 overflow-x-auto pb-1">
                        {TABS.map((t) => (
                            <button key={t.id} type="button" onClick={() => setTab(t.id)}
                                className={`shrink-0 rounded-md px-3 py-1.5 text-xs font-semibold ${tab === t.id ? "bg-bb-orange/15 text-bb-orange" : "text-terminal-muted hover:text-terminal-text"}`}>
                                {t.label}
                            </button>
                        ))}
                    </div>

                    {raw?.missingTabs && raw.missingTabs.length > 0 && (
                        <div className="glass-card border-bb-amber/50 p-3 text-xs text-bb-amber">Missing tabs in the Sheet: {raw.missingTabs.join(", ")}</div>
                    )}
                    {error && <div className="glass-card border-bb-red/50 p-4 text-sm text-bb-red">{error}</div>}
                    {!R && loading && !error && (
                        <div className="glass-card p-6 text-center text-sm text-terminal-muted">Loading your finance data...</div>
                    )}

                    {R && tab === "overview" && <Overview R={R} />}
                    {R && tab === "emi" && <EmiLoans R={R} />}
                    {R && tab === "chits" && <Chits R={R} />}
                    {R && tab === "school" && <School R={R} />}
                    {R && tab === "people" && <People R={R} />}
                    {R && tab === "gold" && <Gold R={R} />}
                    {R && tab === "check" && <ToCheck R={R} />}
                </>
            )}
        </div>
    );
}
