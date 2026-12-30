"use client";

import { authedFetch } from "@/lib/authedFetch";
import { useEffect, useRef, useState } from "react";

export interface StockSearchItem {
    symbol: string;
    label: string;
    kind: "index" | "stock";
    exchange?: string;
}

interface SearchResponse {
    items: StockSearchItem[];
    source: string;
    query: string;
}

const DEBOUNCE_MS = 350;
const MIN_CHARS = 2;
const SYMBOL_LIKE = /^[A-Za-z0-9&-]{2,20}$/;

export default function StockSearchBox({ onPick }: { onPick: (item: StockSearchItem) => void }) {
    const [query, setQuery] = useState("");
    const [items, setItems] = useState<StockSearchItem[]>([]);
    const [open, setOpen] = useState(false);
    const [searching, setSearching] = useState(false);
    const [error, setError] = useState<string | null>(null);
    const [active, setActive] = useState(0);
    const boxRef = useRef<HTMLDivElement>(null);

    const trimmed = query.trim();
    const directSymbol = SYMBOL_LIKE.test(trimmed) ? `${trimmed.toUpperCase()}.NS` : null;
    const showDirect = !!directSymbol && !searching && !items.some((item) => item.symbol === directSymbol);
    const rows: StockSearchItem[] = showDirect
        ? [...items, { symbol: directSymbol!, label: trimmed.toUpperCase(), kind: "stock", exchange: "NSE" }]
        : items;

    useEffect(() => {
        if (trimmed.length < MIN_CHARS) {
            setItems([]);
            setSearching(false);
            setError(null);
            return;
        }
        const controller = new AbortController();
        setSearching(true);
        const timer = setTimeout(async () => {
            try {
                const res = await authedFetch(
                    `/api/v1/market-focus-search?${new URLSearchParams({ q: trimmed }).toString()}`,
                    { cache: "no-store", signal: controller.signal }
                );
                if (!res.ok) throw new Error(`Search failed (${res.status})`);
                const json = (await res.json()) as SearchResponse;
                setItems(json.items || []);
                setError(null);
                setActive(0);
            } catch (err: unknown) {
                if (controller.signal.aborted) return;
                setItems([]);
                setError(err instanceof Error ? err.message : "Search failed");
            } finally {
                if (!controller.signal.aborted) setSearching(false);
            }
        }, DEBOUNCE_MS);
        return () => {
            controller.abort();
            clearTimeout(timer);
        };
    }, [trimmed]);

    useEffect(() => {
        function onDocClick(event: MouseEvent) {
            if (boxRef.current && !boxRef.current.contains(event.target as Node)) setOpen(false);
        }
        document.addEventListener("mousedown", onDocClick);
        return () => document.removeEventListener("mousedown", onDocClick);
    }, []);

    function pick(item: StockSearchItem) {
        onPick(item);
        setQuery("");
        setItems([]);
        setOpen(false);
    }

    function onKeyDown(event: React.KeyboardEvent<HTMLInputElement>) {
        if (event.key === "Escape") {
            setOpen(false);
            return;
        }
        if (!rows.length) return;
        if (event.key === "ArrowDown") {
            event.preventDefault();
            setOpen(true);
            setActive((idx) => (idx + 1) % rows.length);
        } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActive((idx) => (idx - 1 + rows.length) % rows.length);
        } else if (event.key === "Enter") {
            event.preventDefault();
            const chosen = rows[Math.min(active, rows.length - 1)];
            if (chosen) pick(chosen);
        }
    }

    const showPanel = open && trimmed.length >= MIN_CHARS;

    return (
        <div ref={boxRef} className="relative w-full">
            <input
                type="search"
                inputMode="search"
                autoComplete="off"
                autoCapitalize="characters"
                spellCheck={false}
                value={query}
                onChange={(event) => {
                    setQuery(event.target.value);
                    setOpen(true);
                }}
                onFocus={() => setOpen(true)}
                onKeyDown={onKeyDown}
                placeholder="Search any stock, e.g. Tata Motors or ITC"
                aria-label="Search stock by name or symbol"
                className="w-full rounded-xl border px-3 py-2.5 text-sm text-white outline-none transition-all"
                style={{
                    background: "rgba(15,23,42,0.55)",
                    borderColor: open ? "rgba(99,102,241,0.45)" : "rgba(148,163,184,0.22)",
                }}
            />

            {showPanel && (
                <div
                    className="absolute left-0 right-0 z-30 mt-2 overflow-hidden rounded-xl border"
                    style={{ background: "rgba(15,23,42,0.97)", borderColor: "rgba(148,163,184,0.22)" }}
                >
                    {searching && !items.length && (
                        <p className="px-3 py-3 text-xs text-gray-400">Searching...</p>
                    )}
                    {!searching && error && (
                        <p className="px-3 py-3 text-xs text-rose-300">Search is not available right now. Try again in a minute.</p>
                    )}
                    {!searching && !error && !rows.length && (
                        <p className="px-3 py-3 text-xs text-gray-400">No NSE or BSE stock matches "{trimmed}".</p>
                    )}
                    {rows.map((item, idx) => {
                        const isDirect = showDirect && idx === rows.length - 1;
                        return (
                            <button
                                key={`${item.symbol}-${idx}`}
                                type="button"
                                onMouseDown={(event) => event.preventDefault()}
                                onClick={() => pick(item)}
                                onMouseEnter={() => setActive(idx)}
                                className="flex w-full items-center justify-between gap-3 px-3 py-2.5 text-left"
                                style={{ background: idx === active ? "rgba(99,102,241,0.14)" : "transparent" }}
                            >
                                <span className="min-w-0">
                                    <span className="block truncate text-sm font-bold text-gray-100">
                                        {isDirect ? `Try symbol ${item.symbol}` : item.label}
                                    </span>
                                    {!isDirect && (
                                        <span className="block text-[11px] text-gray-500">{item.symbol}</span>
                                    )}
                                </span>
                                <span className="shrink-0 text-[0.6rem] font-extrabold tracking-[0.12em] text-gray-500">
                                    {item.kind === "index" ? "INDEX" : item.exchange || "NSE"}
                                </span>
                            </button>
                        );
                    })}
                </div>
            )}
        </div>
    );
}
