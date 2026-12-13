"use client";

import { useEffect, useState } from "react";
import { authedFetch } from "./authedFetch";

// Asks the backend once per login whether this account may see Finance.
// Other accounts never see the menu item. The backend still refuses them.

export interface FinanceAccess {
    allowed: boolean;
    /** set = ask for the PIN, not_set = show "Set your PIN", unavailable = PIN store down. */
    pinState?: "set" | "not_set" | "unavailable";
    pinSource?: "app" | "render";
    pinMessage?: string;
}

const cache = new Map<string, Promise<FinanceAccess>>();

/** Cached per login unless fresh is true (the Finance page always asks fresh). */
export function fetchFinanceAccess(userId: string, fresh = false): Promise<FinanceAccess> {
    let p = fresh ? undefined : cache.get(userId);
    if (!p) {
        p = authedFetch("/api/v1/finance/access", { cache: "no-store" })
            .then(async (res) => (res.ok ? ((await res.json()) as FinanceAccess) : { allowed: false }))
            .catch(() => {
                cache.delete(userId); // try again next time (server may be waking up)
                return { allowed: false };
            });
        cache.set(userId, p);
    }
    return p;
}

/** null while unknown, then the answer. Hidden until the backend says yes. */
export function useFinanceAccess(userId: string | undefined): FinanceAccess | null {
    const [access, setAccess] = useState<FinanceAccess | null>(null);
    useEffect(() => {
        let alive = true;
        setAccess(null);
        if (!userId) return;
        fetchFinanceAccess(userId).then((a) => {
            if (alive) setAccess(a);
        });
        return () => {
            alive = false;
        };
    }, [userId]);
    return access;
}
