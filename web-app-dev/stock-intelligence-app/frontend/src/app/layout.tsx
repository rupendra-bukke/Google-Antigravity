import type { Metadata } from "next";
import { Inter } from "next/font/google";
import "./globals.css";
import AppShell from "./components/AppShell";
import { AuthProvider } from "./context/AuthContext";
import { SettingsProvider } from "./context/SettingsContext";
import { ExpiryCalendarProvider } from "./context/ExpiryCalendarContext";
import { SymbolProvider } from "./context/SymbolContext";

const inter = Inter({ subsets: ["latin"], variable: "--font-inter" });

export const metadata: Metadata = {
    title: "Trade-Craft",
    description: "Nifty 50 Intraday Intelligence Dashboard — real-time market signals, 7-checkpoint timeline & 10–20 min forecasts.",
    manifest: "/manifest.json",
    appleWebApp: {
        capable: true,
        statusBarStyle: "black-translucent",
        title: "Trade-Craft",
    },
    other: {
        "mobile-web-app-capable": "yes",
        "apple-mobile-web-app-capable": "yes",
        "apple-mobile-web-app-status-bar-style": "black-translucent",
        "theme-color": "#131722",
        "msapplication-TileColor": "#0f172a",
    },
    icons: {
        icon: [
            { url: "/favicon.ico", sizes: "any" },
            { url: "/icons/favicon-32.png", sizes: "32x32", type: "image/png" },
            { url: "/icons/favicon-16.png", sizes: "16x16", type: "image/png" },
            { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
        ],
        apple: { url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
        shortcut: "/favicon.ico",
    },
    viewport: {
        width: "device-width",
        initialScale: 1,
        minimumScale: 1,
    },
};

export default function RootLayout({
    children,
}: {
    children: React.ReactNode;
}) {
    return (
        <html lang="en" className="dark">
            <body className={`${inter.variable} font-sans relative`}>
                <AuthProvider>
                    <SettingsProvider>
                        <ExpiryCalendarProvider>
                            <SymbolProvider>
                                <AppShell>{children}</AppShell>
                            </SymbolProvider>
                        </ExpiryCalendarProvider>
                    </SettingsProvider>
                </AuthProvider>
            </body>
        </html>
    );
}
