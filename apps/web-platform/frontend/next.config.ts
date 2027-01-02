import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  reactStrictMode: true,
  // Package as standalone for portable / Render node server; Vercel handles its own output
  output: process.env.VERCEL ? undefined : "standalone",
  env: {
    // API base URL — override via NEXT_PUBLIC_API_BASE_URL env var in Vercel/Render dashboard
    NEXT_PUBLIC_API_BASE_URL: process.env.NEXT_PUBLIC_API_BASE_URL ?? "https://narrativ-forge.onrender.com/api/v1",
    // Supabase — MUST be set in Vercel/Render env dashboard; no hardcoded fallback in production
    NEXT_PUBLIC_SUPABASE_URL: process.env.NEXT_PUBLIC_SUPABASE_URL ?? "",
    NEXT_PUBLIC_SUPABASE_ANON_KEY: process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "",
    NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY: process.env.NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY ?? "",
  },
  async headers() {
    const allowLocalHttp = process.env.NODE_ENV !== "production" || process.env.NEXT_PUBLIC_E2E_AUTH_MODE === "true";
    const connectSrc = allowLocalHttp
      ? "connect-src 'self' https: wss: http://localhost:* http://127.0.0.1:* ws://localhost:* ws://127.0.0.1:*"
      : "connect-src 'self' https: wss:";
    const mediaSrc = allowLocalHttp
      ? "media-src 'self' blob: https: http://localhost:* http://127.0.0.1:*"
      : "media-src 'self' blob: https:";
    return [
      {
        source: "/(.*)",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
          { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
          { key: "Content-Security-Policy", value: `default-src 'self'; base-uri 'self'; object-src 'none'; frame-ancestors 'none'; form-action 'self'; script-src 'self' 'unsafe-inline' 'unsafe-eval' https://telegram.org https://cloud.umami.is; style-src 'self' 'unsafe-inline' https:; img-src 'self' data: blob: https:; font-src 'self' data: https:; ${connectSrc}; ${mediaSrc}; frame-src 'self' https:; worker-src 'self' blob:` },
        ],
      },
    ];
  },
};

export default nextConfig;
