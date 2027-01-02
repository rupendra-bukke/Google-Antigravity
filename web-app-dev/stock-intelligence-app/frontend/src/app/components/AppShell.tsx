"use client";

import { useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";
import Sidebar from "./Sidebar";
import BrandWatermark from "./BrandWatermark";
import { useAuth } from "../context/AuthContext";

function FullScreenState({ message }: { message: string }) {
    return (
        <main className="min-h-screen flex items-center justify-center px-4 bg-terminal-bg">
            <div className="border border-terminal-border border-t-2 border-t-bb-orange bg-terminal-panel px-6 py-4 max-w-md text-center">
                <img
                    src="/brand/tc-logo-160.png"
                    srcSet="/brand/tc-logo-160.png 1x, /brand/tc-logo-320.png 2x"
                    alt="Trade-Craft logo"
                    width={104}
                    height={72}
                    className="mx-auto mb-3 h-[72px] w-[104px] object-contain"
                />
                <p className="text-[10px] font-mono font-bold text-bb-orange uppercase tracking-widest">Trade-Craft</p>
                <p className="text-sm text-terminal-text mt-2 font-mono">{message}</p>
            </div>
        </main>
    );
}

// Pages anyone can open without signing in (the About page doubles as a portfolio page).
const PUBLIC_PATHS = ["/about"];

function PublicShell({ children }: { children: React.ReactNode }) {
    const router = useRouter();
    return (
        <>
            <BrandWatermark opacity={0.05} />
            <header className="sticky top-0 z-30 border-b border-terminal-border bg-terminal-panel/95 backdrop-blur">
                <div className="mx-auto flex max-w-[1280px] items-center justify-between px-3 py-2.5 md:px-6">
                    <div className="flex items-center gap-2">
                        <img src="/brand/tc-logo-160.png" alt="Trade-Craft logo" width={40} height={28} className="h-7 w-10 object-contain" />
                        <span className="text-sm font-semibold tracking-wide text-terminal-text">Trade-Craft</span>
                    </div>
                    <button type="button" onClick={() => router.push("/login")} className="btn-ghost">Sign in</button>
                </div>
            </header>
            <main className="min-h-screen">{children}</main>
        </>
    );
}

export default function AppShell({ children }: { children: React.ReactNode }) {
    const pathname = usePathname();
    const router = useRouter();
    const { session, loading, configError } = useAuth();

    const isLoginPage = pathname === "/login";
    const isPublicPage = PUBLIC_PATHS.includes(pathname);
    const needsLogin = !loading && !session && !isLoginPage && !isPublicPage;
    const shouldGoHome = !loading && !!session && isLoginPage;

    useEffect(() => {
        if (needsLogin) router.replace("/login");
        else if (shouldGoHome) router.replace("/");
    }, [needsLogin, shouldGoHome, router]);

    if (loading) return <FullScreenState message="Checking session..." />;
    if (configError) return <FullScreenState message={configError} />;
    if (needsLogin || shouldGoHome) return <FullScreenState message="Redirecting..." />;
    if (isPublicPage && !session) return <PublicShell>{children}</PublicShell>;
    if (isLoginPage)
        return (
            <main className="min-h-screen">
                <BrandWatermark opacity={0.07} />
                {children}
            </main>
        );

    return (
        <>
            <BrandWatermark withSidebar />
            <Sidebar />
            <main className="min-h-screen md:pl-60">{children}</main>
        </>
    );
}
