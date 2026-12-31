// Build date in IST as yyyy.mm.dd, shown on the build badge (lib/buildLabel.ts).
const BUILD_DATE_IST = new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
})
    .format(new Date())
    .replaceAll("-", ".");

/** @type {import('next').NextConfig} */
const nextConfig = {
    env: {
        NEXT_PUBLIC_BUILD_DATE: BUILD_DATE_IST,
    },
    async rewrites() {
        // BACKEND_URL is a server-side env var set in Vercel (not NEXT_PUBLIC_)
        // In dev: set in .env.local as BACKEND_URL=http://localhost:8000
        const backendUrl = process.env.BACKEND_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
        return [
            {
                source: "/api/:path*",
                destination: `${backendUrl}/api/:path*`,
            },
        ];
    },
};

export default nextConfig;
