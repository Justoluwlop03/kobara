import type { NextConfig } from "next";

// The browser only ever talks to this Next.js app. /api/* is proxied to the
// FastAPI backend, so session and CSRF cookies are first-party (SameSite=Lax)
// even when the frontend (Vercel) and backend (Render) are on different domains.
const BACKEND_URL = process.env.BACKEND_URL ?? "http://localhost:8000";

const nextConfig: NextConfig = {
  experimental: {
    // Admins upload PDFs of up to 20 MB (backend MAX_DOCUMENT_MB) through the /api proxy;
    // the default 10 MB would cut larger uploads off.
    proxyClientMaxBodySize: "25mb",
  },
  turbopack: {
    rules: {
      "*.css": { loaders: ["@tailwindcss/turbopack"], as: "*.css" },
    },
  },
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${BACKEND_URL}/:path*` }];
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          { key: "X-Content-Type-Options", value: "nosniff" },
          { key: "X-Frame-Options", value: "DENY" },
          { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
        ],
      },
    ];
  },
};

export default nextConfig;
