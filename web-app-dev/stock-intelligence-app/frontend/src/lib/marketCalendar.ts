"use client";

import { useEffect, useState } from "react";
import { authedFetch } from "@/lib/authedFetch";

/**
 * NSE weekday holidays, read from the backend (GET /api/v1/market-calendar),
 * which keeps the one list in backend/services/market_calendar.py.
 * Cached in localStorage so the market banner still works when the backend
 * is asleep or down.
 */

export type NseHolidays = Record<string, string>; // "yyyy-mm-dd" -> holiday name

const STORAGE_KEY = "trade-craft-nse-holidays";
const MAX_AGE_MS = 24 * 60 * 60 * 1000;

type Cached = { savedAt: number; holidays: NseHolidays };

function readCache(): Cached | null {
    if (typeof window === "undefined") return null;
    try {
        const raw = window.localStorage.getItem(STORAGE_KEY);
        if (!raw) return null;
        const parsed = JSON.parse(raw) as Cached;
        if (!parsed || typeof parsed.holidays !== "object" || parsed.holidays === null) return null;
        return parsed;
    } catch {
        return null;
    }
}

function writeCache(holidays: NseHolidays) {
    if (typeof window === "undefined") return;
    try {
        window.localStorage.setItem(STORAGE_KEY, JSON.stringify({ savedAt: Date.now(), holidays }));
    } catch {
        // Storage full or blocked: the in-memory list still works.
    }
}

export function useNseHolidays(): NseHolidays {
    const [holidays, setHolidays] = useState<NseHolidays>({});

    useEffect(() => {
        let cancelled = false;
        const cached = readCache();
        if (cached) setHolidays(cached.holidays);
        if (cached && Date.now() - cached.savedAt < MAX_AGE_MS) return;

        (async () => {
            try {
                const res = await authedFetch("/api/v1/market-calendar", { cache: "no-store" });
                if (!res.ok) return;
                const data = await res.json();
                const next: NseHolidays = {};
                if (data && typeof data.holidays === "object" && data.holidays !== null) {
                    for (const [day, name] of Object.entries(data.holidays)) {
                        if (/^\d{4}-\d{2}-\d{2}$/.test(day) && typeof name === "string") next[day] = name;
                    }
                }
                if (!cancelled && Object.keys(next).length > 0) {
                    setHolidays(next);
                    writeCache(next);
                }
            } catch {
                // Keep the cached list.
            }
        })();

        return () => {
            cancelled = true;
        };
    }, []);

    return holidays;
}
