/**
 * Personal finance summary logic for the owner-only Finance page.
 *
 * Input: rows from the private Google Sheet, as {header: value} objects
 * (sent by GET /api/v1/finance/data). Columns are found by header name, so
 * the Sheet can gain or reorder columns. Dates arrive as yyyy-mm-dd text.
 *
 * No finance data lives in this file or anywhere in the repo.
 */

export type FinanceRow = Record<string, unknown>;

export interface FinanceData {
    asOf: string;
    updatedAt?: string;
    missingTabs?: string[];
    friend?: FinanceRow[];
    school?: FinanceRow[];
    schoolPayments?: FinanceRow[];
    chitSets?: FinanceRow[];
    chitPayments?: FinanceRow[];
    emi?: FinanceRow[];
    loans?: FinanceRow[];
    loanPayments?: FinanceRow[];
    debts?: FinanceRow[];
    family?: FinanceRow[];
    toCheck?: FinanceRow[];
    goldSchemes?: FinanceRow[];
    goldPayments?: FinanceRow[];
    goldCalc?: FinanceRow[];
}

export interface DueItem { kind: "Chit" | "School"; what: string; date: string; amount: number }
export interface Emi {
    id: string; name: string; purpose: string; type: string; account: string;
    monthly: number; total: number; lastDate: string; left: string; status: string; flag: boolean;
}
export interface LoanPayment { date: string; type: string; amount: number }
export interface Loan {
    id: string; name: string; lender: string; type: string; start: string; principal: number;
    repaid: number; interestPaid: number; rate: number; outstanding: number; monthlyInterest: number;
    status: string; flag: boolean; payments: LoanPayment[];
}
export interface ChitInstalment {
    id: string; no: number; due: string; expected: number; paid: number;
    state: "Paid" | "Overdue" | "Partial" | "Upcoming";
}
export interface ChitSet {
    id: string; name: string; monthly: number; commitment: number; paid: number; remaining: number;
    count: number; paidCount: number; lastDate: string; prize: string; flag: boolean; inst: ChitInstalment[];
    closed: boolean; nextDue: string;
}
/** A run of months with the same chit payment, e.g. Jan 2027 to Aug 2027 at one amount. */
export interface ChitRun { from: string; to: string; amount: number; months: number }
export interface Fee {
    id: string; child: string; grade: string; year: string; type: string; dueDate: string; due: number; paid: number;
    balance: number; status: "Paid" | "Partial" | "Due"; flag: boolean;
}
/** One lump sum paid to the school (School Payments tab). */
export interface SchoolPayment {
    id: string; date: string; year: string; amount: number; method: string; splitNote: string; flag: boolean;
}
/** Money paid to the school vs. what the school has split onto fee rows, per academic year. */
export interface SchoolYear { year: string; paidToSchool: number; split: number; unsplit: number; count: number }
export interface Child { name: string; grade: string; due: number; paid: number; balance: number; fees: Fee[] }
export interface LedgerEntry {
    i: number; id: string; date: string; approx: boolean; person: string; type: string; desc: string;
    credit: number; debit: number; flag: boolean; balance: number;
    /** Date used for ordering and the chart: own date, or the previous row's date when blank. */
    sortDate: string;
}
export interface Person { name: string; credit: number; debit: number; count: number }
export interface FamilyEntry {
    id: string; date: string; what: string; due: number; received: number; notes: string; flag: boolean;
    kind: "owed" | "received" | "other";
}
export interface Debt {
    id: string; lender: string; type: string; settlement: number; paid: number; date: string;
    payStatus: string; closure: string; noDues: string; flag: boolean;
}
export interface CheckItem {
    id: string; sheet: string; row: string; field: string; value: string; question: string; answer: string; status: string;
}


/** One instalment row (or a combined row) on the Gold Scheme Payments tab. */
export interface GoldPayment {
    id: string; schemeId: string; no: string; covered: number; date: string; rate: number; amount: number;
    weight: number; status: string; paid: boolean; notes: string; flag: boolean; checkNote: string;
}
/** One way to redeem a scheme: how much chain it covers and what it is worth. */
export interface GoldOption { chain: number; value: number }
/** One gold scheme (Gold Schemes tab), with both redemption options side by side. */
export interface GoldScheme {
    id: string; name: string; start: string; matures: string; monthly: number; months: number;
    paid: number; gold: number; status: string; active: boolean; redeemed: boolean;
    finalAmount: number; finalGold: number;
    /** Grams the final amount buys at the day's 22K rate (Sheet formula). 0 when the column is missing. */
    amountBuys: number;
    byWeight: GoldOption; byAmount: GoldOption;
    better: "Weight" | "Amount" | ""; breakEven: number;
    use: boolean; chosen: string; redeemedOn: string; notes: string;
    payments: GoldPayment[]; upcoming: number; paymentFlags: number;
}
/** One label/value line of the Gold Calculator tab (columns A and B), in Sheet order. */
export interface GoldCalcLine { section: string; label: string; value: unknown }

export interface FinanceSummary {
    today: string;
    overdue: DueItem[];
    dueSoon: DueItem[];
    needsCheck: Record<string, number>;
    emis: Emi[]; emiMonthly: number; insuranceMonthly: number; emiActiveCount: number;
    loans: Loan[]; loanOutstanding: number; loanInterestMonthly: number;
    chits: ChitSet[]; chitPaid: number; chitRemaining: number; chitCommitment: number; chitMonthly: number;
    chitSchedule: ChitRun[];
    fees: Fee[]; children: Child[]; schoolOutstanding: number; schoolUndated: number;
    schoolDue: number; schoolSplit: number;
    schoolPayments: SchoolPayment[]; schoolYears: SchoolYear[];
    schoolPaidToSchool: number; schoolUnsplit: number; schoolStillToPay: number;
    ledger: LedgerEntry[]; friendCredit: number; friendDebit: number; friendNet: number; people: Person[];
    family: FamilyEntry[]; familyDue: number; familyReceived: number; familyRemaining: number;
    debts: Debt[]; debtsOpen: number;
    checks: CheckItem[]; checksOpen: number;
    gold: GoldScheme[]; goldCalc: GoldCalcLine[];
    monthlyOutflow: number; stillToPay: number; overdueAmount: number; flagTotal: number;
}

function norm(s: unknown): string {
    return String(s ?? "").toLowerCase().replace(/\(₹\)|₹/g, "").replace(/[^a-z0-9]/g, "");
}

/** Value of the column whose header matches name, ignoring case, spaces and ₹. */
export function get(row: FinanceRow, name: string): unknown {
    const n = norm(name);
    for (const k of Object.keys(row)) {
        if (norm(k) === n) return row[k] ?? "";
    }
    return "";
}

export function num(v: unknown): number {
    if (typeof v === "number") return Number.isFinite(v) ? v : 0;
    const x = parseFloat(String(v ?? "").replace(/[₹,\s]/g, ""));
    return Number.isFinite(x) ? x : 0;
}

const str = (v: unknown): string => String(v ?? "").trim();
const low = (v: unknown): string => str(v).toLowerCase();
const yes = (v: unknown): boolean => /^y/.test(low(v));
function isoDate(v: unknown): string {
    const s = str(v);
    return /^\d{4}-\d{2}-\d{2}$/.test(s) ? s : "";
}
function addDays(iso: string, n: number): string {
    const d = new Date(iso + "T00:00:00Z");
    d.setUTCDate(d.getUTCDate() + n);
    return d.toISOString().slice(0, 10);
}
/** "2027-01" plus n months, as "yyyy-mm". */
function addMonths(ym: string, n: number): string {
    const [y, m] = ym.split("-").map(Number);
    const d = new Date(Date.UTC(y, m - 1 + n, 1));
    return d.toISOString().slice(0, 7);
}
const sum = <T,>(items: T[], pick: (x: T) => number): number => items.reduce((a, x) => a + pick(x), 0);

export function computeFinance(data: FinanceData): FinanceSummary {
    const today = data.asOf;
    const soon = addDays(today, 30);
    const overdue: DueItem[] = [];
    const dueSoon: DueItem[] = [];
    const needsCheck: Record<string, number> = {};
    const countFlags = (key: string, rows: FinanceRow[]) => {
        needsCheck[key] = rows.filter((r) => yes(get(r, "Needs Check"))).length;
    };

    // EMI and insurance
    const emiRows = data.emi ?? [];
    countFlags("EMI", emiRows);
    const emis: Emi[] = emiRows.map((r) => ({
        id: str(get(r, "EMI ID")), name: str(get(r, "EMI / Lender")), purpose: str(get(r, "Purpose")),
        type: str(get(r, "Type")) || "EMI", account: str(get(r, "Paid From Account")),
        monthly: num(get(r, "Monthly Amount")), total: num(get(r, "Total Loan Amount")),
        lastDate: isoDate(get(r, "Last EMI Date")), left: str(get(r, "EMIs Left")),
        status: str(get(r, "Status")) || "Active", flag: yes(get(r, "Needs Check")),
    }));
    const activeEmi = emis.filter((e) => low(e.status) !== "closed");
    const isInsurance = (e: Emi) => low(e.type) === "insurance";
    const emiMonthly = sum(activeEmi.filter((e) => !isInsurance(e)), (e) => e.monthly);
    const insuranceMonthly = sum(activeEmi.filter(isInsurance), (e) => e.monthly);
    const emiActiveCount = activeEmi.filter((e) => !isInsurance(e)).length;

    // Loans: repayments come from Loan Payments when that tab has rows for the loan
    const lp = data.loanPayments ?? [];
    const loanRows = data.loans ?? [];
    countFlags("Loans", loanRows);
    const loans: Loan[] = loanRows.map((r) => {
        const id = str(get(r, "Loan ID"));
        const pays = lp.filter((p) => str(get(p, "Loan ID")) === id);
        const principal = num(get(r, "Original Principal"));
        let repaid = num(get(r, "Principal Repaid"));
        let interestPaid = num(get(r, "Interest Paid"));
        if (pays.length) {
            repaid = sum(pays.filter((p) => /principal/.test(low(get(p, "Type")))), (p) => num(get(p, "Amount")));
            interestPaid = sum(pays.filter((p) => /interest/.test(low(get(p, "Type")))), (p) => num(get(p, "Amount")));
        }
        let rate = num(get(r, "Interest Rate (per month)"));
        if (rate > 1) rate = rate / 100;
        const status = str(get(r, "Status")) || "Active";
        const outstanding = Math.max(principal - repaid, 0);
        const closed = low(status) === "closed" || outstanding === 0;
        return {
            id, name: str(get(r, "Loan Name")), lender: str(get(r, "Lender")), type: str(get(r, "Loan Type")),
            start: isoDate(get(r, "Start Date")), principal, repaid, interestPaid, rate, outstanding,
            monthlyInterest: closed ? 0 : Math.round(outstanding * rate), status, flag: yes(get(r, "Needs Check")),
            payments: pays.map((p) => ({ date: isoDate(get(p, "Date")), type: str(get(p, "Type")), amount: num(get(p, "Amount")) })),
        };
    });
    const loanOutstanding = sum(loans, (l) => l.outstanding);
    const loanInterestMonthly = sum(loans, (l) => l.monthlyInterest);

    // Chits: paid amounts come from Chit Payments
    const cp = data.chitPayments ?? [];
    countFlags("Chit Sets", data.chitSets ?? []);
    countFlags("Chit Payments", cp);
    const chits: ChitSet[] = (data.chitSets ?? []).map((r) => {
        const id = str(get(r, "Chit Set ID"));
        const monthly = num(get(r, "Monthly Payment"));
        const commitment = num(get(r, "Total Commitment")) || monthly * num(get(r, "Tenure (Months)"));
        const inst: ChitInstalment[] = cp
            .filter((p) => str(get(p, "Chit Set ID")) === id)
            .map((p) => {
                const expected = num(get(p, "Expected Amount")) || monthly;
                const paid = num(get(p, "Paid Amount"));
                const due = isoDate(get(p, "Due Date"));
                let state: ChitInstalment["state"] = "Upcoming";
                if (expected > 0 && paid >= expected) state = "Paid";
                else if (due && due < today) state = "Overdue";
                else if (paid > 0) state = "Partial";
                return { id: str(get(p, "Payment ID")), no: num(get(p, "Instalment No")), due, expected, paid, state };
            })
            .sort((a, b) => a.no - b.no);
        const paidTotal = sum(inst, (p) => p.paid);
        const set: ChitSet = {
            id, name: str(get(r, "Chit Set")), monthly, commitment, paid: paidTotal,
            remaining: Math.max(commitment - paidTotal, 0), count: inst.length,
            paidCount: inst.filter((p) => p.state === "Paid").length, lastDate: isoDate(get(r, "Last Instalment Date")),
            prize: str(get(r, "Prize Taken")), flag: yes(get(r, "Needs Check")), inst,
            closed: inst.length > 0 && Math.max(commitment - paidTotal, 0) === 0,
            nextDue: inst.find((p) => p.state !== "Paid")?.due ?? "",
        };
        for (const p of inst) {
            const left = Math.max(p.expected - p.paid, 0);
            const what = `${set.name} #${p.no}`;
            if (p.state === "Overdue") overdue.push({ kind: "Chit", what, date: p.due, amount: left });
            else if (p.state !== "Paid" && p.due && p.due <= soon) dueSoon.push({ kind: "Chit", what, date: p.due, amount: left });
        }
        return set;
    });
    const chitPaid = sum(chits, (c) => c.paid);
    const chitRemaining = sum(chits, (c) => c.remaining);
    const chitCommitment = sum(chits, (c) => c.commitment);
    const chitMonthly = sum(chits.filter((c) => c.remaining > 0), (c) => c.monthly);

    // What is still to pay on chits, month by month, joined into runs of the same amount.
    const byMonth = new Map<string, number>();
    for (const c of chits) {
        for (const p of c.inst) {
            if (p.state === "Paid" || !p.due) continue;
            const m = p.due.slice(0, 7);
            byMonth.set(m, (byMonth.get(m) ?? 0) + Math.max(p.expected - p.paid, 0));
        }
    }
    const chitSchedule: ChitRun[] = [];
    for (const m of Array.from(byMonth.keys()).sort()) {
        const amount = byMonth.get(m) ?? 0;
        const last = chitSchedule[chitSchedule.length - 1];
        if (last && last.amount === amount && addMonths(last.to, 1) === m) {
            last.to = m; last.months++;
        } else {
            chitSchedule.push({ from: m, to: m, amount, months: 1 });
        }
    }

    // School fees
    const sf = data.school ?? [];
    countFlags("School Fees", sf);
    const fees: Fee[] = sf.map((r) => {
        const due = num(get(r, "Amount Due"));
        const paid = num(get(r, "Paid Amount"));
        const balance = Math.max(due - paid, 0);
        const dueDate = isoDate(get(r, "Due Date"));
        const f: Fee = {
            id: str(get(r, "Fee ID")), child: str(get(r, "Child")) || "Child", grade: str(get(r, "Grade")),
            year: str(get(r, "Academic Year")),
            type: str(get(r, "Fee Type")), dueDate, due, paid, balance,
            status: balance === 0 ? "Paid" : paid > 0 ? "Partial" : "Due", flag: yes(get(r, "Needs Check")),
        };
        const what = `${f.child} ${f.type}`;
        if (balance > 0 && dueDate && dueDate < today) overdue.push({ kind: "School", what, date: dueDate, amount: balance });
        else if (balance > 0 && dueDate && dueDate <= soon) dueSoon.push({ kind: "School", what, date: dueDate, amount: balance });
        return f;
    });
    const children: Child[] = [];
    for (const f of fees) {
        let c = children.find((x) => x.name === f.child);
        if (!c) {
            c = { name: f.child, grade: f.grade, due: 0, paid: 0, balance: 0, fees: [] };
            children.push(c);
        }
        c.due += f.due; c.paid += f.paid; c.balance += f.balance; c.fees.push(f);
    }
    const schoolOutstanding = sum(fees, (f) => f.balance);
    const schoolUndated = fees.filter((f) => f.balance > 0 && !f.dueDate).length;
    const schoolDue = sum(fees, (f) => f.due);
    const schoolSplit = sum(fees, (f) => f.paid);

    // School payments: lump sums the school later splits between the children.
    // Not yet split = paid to the school minus what the school has put on fee
    // rows, per academic year. Years with no payment rows are left out, so fee
    // rows from before this tab existed do not count as negative.
    const spRows = data.schoolPayments ?? [];
    countFlags("School Payments", spRows);
    const schoolPayments: SchoolPayment[] = spRows
        .map((r) => ({
            id: str(get(r, "Payment ID")), date: isoDate(get(r, "Date")), year: str(get(r, "Academic Year")),
            amount: num(get(r, "Amount")), method: str(get(r, "Payment Method")), splitNote: str(get(r, "Split Note")),
            flag: yes(get(r, "Needs Check")),
        }))
        .sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999"));
    const schoolYears: SchoolYear[] = [];
    for (const p of schoolPayments) {
        let y = schoolYears.find((x) => x.year === p.year);
        if (!y) {
            y = { year: p.year, paidToSchool: 0, split: 0, unsplit: 0, count: 0 };
            schoolYears.push(y);
        }
        y.paidToSchool += p.amount; y.count++;
    }
    for (const y of schoolYears) {
        y.split = sum(fees.filter((f) => f.year === y.year), (f) => f.paid);
        y.unsplit = y.paidToSchool - y.split;
    }
    schoolYears.sort((a, b) => b.year.localeCompare(a.year));
    const schoolPaidToSchool = sum(schoolPayments, (p) => p.amount);
    const schoolUnsplit = sum(schoolYears, (y) => y.unsplit);
    // Money already paid but not yet split still reduces what is left to pay.
    const schoolStillToPay = Math.max(schoolOutstanding - Math.max(schoolUnsplit, 0), 0);

    // Friend ledger: running balance = credit - debit, in date order
    const fl = data.friend ?? [];
    countFlags("Friend Ledger", fl);
    let running = 0;
    let prevDate = "";
    const ledger: LedgerEntry[] = fl
        .map((r, i) => {
            const date = isoDate(get(r, "Date"));
            // A row with no date stays right after the row above it in the Sheet.
            if (date) prevDate = date;
            return {
                i, id: str(get(r, "Transaction ID")), date, approx: yes(get(r, "Date Is Approx")),
                person: str(get(r, "Person")), type: str(get(r, "Type")), desc: str(get(r, "Description")),
                credit: num(get(r, "Credit")), debit: num(get(r, "Debit")), flag: yes(get(r, "Needs Check")), balance: 0,
                sortDate: date || prevDate,
            };
        })
        .sort((a, b) => (a.sortDate || "0000").localeCompare(b.sortDate || "0000") || a.i - b.i)
        .map((t) => {
            running += t.credit - t.debit;
            return { ...t, balance: running };
        });
    const friendCredit = sum(ledger, (t) => t.credit);
    const friendDebit = sum(ledger, (t) => t.debit);
    const people: Person[] = [];
    for (const t of ledger) {
        const name = t.person || "Unknown";
        let p = people.find((x) => x.name === name);
        if (!p) {
            p = { name, credit: 0, debit: 0, count: 0 };
            people.push(p);
        }
        p.credit += t.credit; p.debit += t.debit; p.count++;
    }

    // Family (Phupa tab)
    const fam = data.family ?? [];
    countFlags("Phupa", fam);
    const family: FamilyEntry[] = fam.map((r) => {
        const due = num(get(r, "Amount Due"));
        const received = num(get(r, "Amount Received"));
        return {
            id: str(get(r, "Entry ID")), date: isoDate(get(r, "Date")), what: str(get(r, "Description / Category")),
            due, received, notes: str(get(r, "Notes")), flag: yes(get(r, "Needs Check")),
            kind: due > 0 ? "owed" : received > 0 ? "received" : "other",
        };
    });
    const familyDue = sum(family, (x) => x.due);
    const familyReceived = sum(family, (x) => x.received);

    // Debt settlements
    const ds = data.debts ?? [];
    countFlags("Debt Settlements", ds);
    const debts: Debt[] = ds.map((r) => ({
        id: str(get(r, "Debt ID")), lender: str(get(r, "Bank / Lender")), type: str(get(r, "Liability Type")),
        settlement: num(get(r, "Settlement Amount")), paid: num(get(r, "Paid Amount")), date: isoDate(get(r, "Settlement Date")),
        payStatus: str(get(r, "Payment Status")), closure: str(get(r, "Closure Status")),
        noDues: str(get(r, "No-Dues Status")), flag: yes(get(r, "Needs Check")),
    }));
    const debtsOpen = debts.filter((d) => !/^(closed|confirmed|received|yes)/.test(low(d.noDues))).length;

    // To Check list
    const checks: CheckItem[] = (data.toCheck ?? []).map((r) => ({
        id: str(get(r, "Check ID")), sheet: str(get(r, "Sheet")), row: str(get(r, "Row ID")), field: str(get(r, "Field")),
        value: str(get(r, "Value Now (best guess)")), question: str(get(r, "Question")),
        answer: str(get(r, "Your Answer")), status: str(get(r, "Status")) || "Open",
    }));
    const checksOpen = checks.filter((c) => !/^(done|closed|resolved|fixed)/.test(low(c.status))).length;


    // Gold schemes: one row per scheme, any number. Both redemption options
    // come from the Sheet's formulas; if a cell is empty we work it out.
    const gp = data.goldPayments ?? [];
    countFlags("Gold Schemes", data.goldSchemes ?? []);
    countFlags("Gold Scheme Payments", gp);
    const goldPayments: GoldPayment[] = gp.map((r) => {
        const status = str(get(r, "Status")) || "Paid";
        return {
            id: str(get(r, "Payment ID")), schemeId: str(get(r, "Scheme ID")), no: str(get(r, "Instalment No")),
            covered: num(get(r, "Instalments Covered")) || 1, date: isoDate(get(r, "Paid Date")),
            rate: num(get(r, "Gold Rate (₹/g)")), amount: num(get(r, "Amount")), weight: num(get(r, "Weight (g)")),
            status, paid: /^paid/.test(low(status)), notes: str(get(r, "Notes")),
            flag: yes(get(r, "Needs Check")), checkNote: str(get(r, "Check Note")),
        };
    });
    const gold: GoldScheme[] = (data.goldSchemes ?? []).map((r) => {
        const id = str(get(r, "Scheme ID"));
        const pays = goldPayments.filter((p) => p.schemeId === id);
        const monthly = num(get(r, "Monthly"));
        const months = num(get(r, "Months"));
        const goldSoFar = num(get(r, "Gold So Far (g)"));
        const finalAmount = num(get(r, "Final Amount")) || monthly * months;
        const finalGold = num(get(r, "Final Gold (g)")) || goldSoFar;
        const status = str(get(r, "Status")) || "Active";
        const byWeight = { chain: num(get(r, "By Weight: Chain (g)")), value: num(get(r, "By Weight: Value")) };
        const byAmount = { chain: num(get(r, "By Amount: Chain (g)")), value: num(get(r, "By Amount: Value")) || finalAmount };
        const betterText = low(get(r, "Better Option"));
        const better: GoldScheme["better"] = betterText.startsWith("w") ? "Weight" : betterText.startsWith("a") ? "Amount"
            : byWeight.value || byAmount.value ? (byWeight.value > byAmount.value ? "Weight" : "Amount") : "";
        return {
            id, name: str(get(r, "Scheme")) || id, start: isoDate(get(r, "Start Date")), matures: isoDate(get(r, "Maturity Date")),
            monthly, months, paid: num(get(r, "Paid So Far")), gold: goldSoFar, status,
            active: low(status) === "active", redeemed: low(status) === "redeemed",
            finalAmount, finalGold, amountBuys: num(get(r, "Amount Buys (g)")), byWeight, byAmount, better,
            // The weight option is worth more once the 22K rate is above this.
            breakEven: finalGold ? byAmount.value / finalGold : 0,
            use: yes(get(r, "Use In Purchase")), chosen: str(get(r, "Chosen Option")),
            redeemedOn: isoDate(get(r, "Redeemed Date")), notes: str(get(r, "Notes")),
            payments: pays, upcoming: pays.filter((p) => !p.paid).reduce((n, p) => n + p.covered, 0),
            paymentFlags: pays.filter((p) => p.flag).length,
        };
    });
    // Gold Calculator: label in column A, value in column B. A label with no
    // small letters and no number next to it starts a section (INPUTS, ANSWER).
    const goldCalc: GoldCalcLine[] = [];
    let section = "";
    for (const r of data.goldCalc ?? []) {
        const label = str(get(r, "Item"));
        const value = get(r, "Value");
        if (!label) continue;
        if (!/[a-z]/.test(label) && /[A-Z]/.test(label) && typeof value !== "number") {
            section = label;
            continue;
        }
        goldCalc.push({ section, label, value });
    }

    overdue.sort((a, b) => a.date.localeCompare(b.date));
    dueSoon.sort((a, b) => a.date.localeCompare(b.date));

    return {
        today, overdue, dueSoon, needsCheck,
        emis, emiMonthly, insuranceMonthly, emiActiveCount,
        loans, loanOutstanding, loanInterestMonthly,
        chits, chitPaid, chitRemaining, chitCommitment, chitMonthly, chitSchedule,
        fees, children, schoolOutstanding, schoolUndated,
        schoolDue, schoolSplit, schoolPayments, schoolYears, schoolPaidToSchool, schoolUnsplit, schoolStillToPay,
        ledger, friendCredit, friendDebit, friendNet: friendCredit - friendDebit, people,
        family, familyDue, familyReceived, familyRemaining: familyDue - familyReceived,
        debts, debtsOpen,
        checks, checksOpen,
        gold, goldCalc,
        monthlyOutflow: emiMonthly + insuranceMonthly + chitMonthly + loanInterestMonthly,
        stillToPay: chitRemaining + loanOutstanding + schoolStillToPay,
        overdueAmount: sum(overdue, (x) => x.amount),
        flagTotal: Object.values(needsCheck).reduce((a, n) => a + n, 0),
    };
}

/** Find a Gold Calculator line by its label, ignoring case, spaces and ₹. */
export function calcLine(lines: GoldCalcLine[], label: string): GoldCalcLine | undefined {
    const n = norm(label);
    return lines.find((l) => norm(l.label) === n);
}

/** Sheets date serial (days since 1899-12-30) as yyyy-mm-dd. */
export function serialToIso(n: number): string {
    const d = new Date(Date.UTC(1899, 11, 30) + Math.round(n) * 86400000);
    return d.toISOString().slice(0, 10);
}
