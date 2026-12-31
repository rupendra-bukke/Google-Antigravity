// Tests for the Finance page math. All data here is made up; no real finance
// data belongs in this public repo.
import { describe, expect, it } from "vitest";
import { computeFinance, get, num, type FinanceData } from "../financeCompute";

const base: FinanceData = { asOf: "2027-01-10" };

describe("get and num", () => {
    it("finds a column ignoring case, spaces and the rupee sign", () => {
        expect(get({ "Monthly Amount (₹)": 500 }, "monthly amount")).toBe(500);
        expect(get({ "EMI ID": "E1" }, "emi id")).toBe("E1");
        expect(get({}, "Missing")).toBe("");
    });

    it("reads numbers written with rupee signs and commas", () => {
        expect(num("₹1,234")).toBe(1234);
        expect(num(" 12.5 ")).toBe(12.5);
        expect(num("abc")).toBe(0);
        expect(num(Number.NaN)).toBe(0);
    });
});

describe("loans", () => {
    it("uses Loan Payments when present and reads a percent rate as a fraction", () => {
        const s = computeFinance({
            ...base,
            loans: [
                { "Loan ID": "L1", "Loan Name": "Test", "Original Principal": 1000, "Principal Repaid": 999, "Interest Rate (per month)": 2 },
            ],
            loanPayments: [
                { "Loan ID": "L1", Type: "Principal", Amount: 200 },
                { "Loan ID": "L1", Type: "Interest", Amount: 20 },
            ],
        });
        expect(s.loans[0].repaid).toBe(200);
        expect(s.loans[0].interestPaid).toBe(20);
        expect(s.loans[0].rate).toBeCloseTo(0.02);
        expect(s.loanOutstanding).toBe(800);
        expect(s.loanInterestMonthly).toBe(16);
    });

    it("charges no interest on a closed loan", () => {
        const s = computeFinance({
            ...base,
            loans: [{ "Loan ID": "L2", "Original Principal": 500, "Principal Repaid": 500, "Interest Rate (per month)": 0.01 }],
        });
        expect(s.loans[0].outstanding).toBe(0);
        expect(s.loanInterestMonthly).toBe(0);
    });
});

describe("chits", () => {
    const data: FinanceData = {
        ...base,
        chitSets: [{ "Chit Set ID": "C1", "Chit Set": "Test chit", "Monthly Payment": 100, "Tenure (Months)": 5 }],
        chitPayments: [
            { "Chit Set ID": "C1", "Instalment No": 1, "Due Date": "2026-12-05", "Paid Amount": 100 },
            { "Chit Set ID": "C1", "Instalment No": 2, "Due Date": "2027-01-05", "Paid Amount": 40 },
            { "Chit Set ID": "C1", "Instalment No": 3, "Due Date": "2027-02-05", "Paid Amount": 0 },
            { "Chit Set ID": "C1", "Instalment No": 4, "Due Date": "2027-03-05", "Paid Amount": 0 },
            { "Chit Set ID": "C1", "Instalment No": 5, "Due Date": "2027-04-05", "Paid Amount": 0, "Expected Amount": 150 },
        ],
    };

    it("marks each instalment Paid, Overdue or Upcoming", () => {
        const s = computeFinance(data);
        expect(s.chits[0].inst.map((p) => p.state)).toEqual(["Paid", "Overdue", "Upcoming", "Upcoming", "Upcoming"]);
        expect(s.chits[0].commitment).toBe(500);
        expect(s.chits[0].paid).toBe(140);
        expect(s.chits[0].nextDue).toBe("2027-01-05");
    });

    it("lists overdue and due-in-30-days amounts", () => {
        const s = computeFinance(data);
        expect(s.overdue).toEqual([{ kind: "Chit", what: "Test chit #2", date: "2027-01-05", amount: 60 }]);
        expect(s.dueSoon.map((d) => d.date)).toEqual(["2027-02-05"]);
    });

    it("joins months with the same amount into one run", () => {
        const s = computeFinance(data);
        expect(s.chitSchedule).toEqual([
            { from: "2027-01", to: "2027-01", amount: 60, months: 1 },
            { from: "2027-02", to: "2027-03", amount: 100, months: 2 },
            { from: "2027-04", to: "2027-04", amount: 150, months: 1 },
        ]);
    });
});

describe("school fees", () => {
    it("works out balance and status per fee and per child", () => {
        const s = computeFinance({
            ...base,
            school: [
                { "Fee ID": "F1", Child: "A", "Fee Type": "Term 1", "Amount Due": 300, "Paid Amount": 300, "Due Date": "2026-06-01" },
                { "Fee ID": "F2", Child: "A", "Fee Type": "Term 2", "Amount Due": 300, "Paid Amount": 100, "Due Date": "2027-01-01" },
                { "Fee ID": "F3", Child: "B", "Fee Type": "Bus", "Amount Due": 50, "Paid Amount": 0 },
            ],
        });
        expect(s.fees.map((f) => f.status)).toEqual(["Paid", "Partial", "Due"]);
        expect(s.schoolOutstanding).toBe(250);
        expect(s.schoolUndated).toBe(1);
        expect(s.children.find((c) => c.name === "A")?.balance).toBe(200);
        expect(s.overdue).toEqual([{ kind: "School", what: "A Term 2", date: "2027-01-01", amount: 200 }]);
    });
});
