import { NextResponse, type NextRequest } from "next/server";

// Passes the visitor's real IP to the backend for its rate limits and audit log.
//
// Where the website runs decides which header holds an address the visitor can't fake:
// - Render: Cloudflare sits in front and sets True-Client-IP (Render only appends to X-Forwarded-For, so that one
//   can be faked).
// - Vercel: Vercel's edge sets x-real-ip and overwrites X-Forwarded-For with the address it saw.
// We forward the address as X-Kobara-Client-IP together with PROXY_SECRET, which the backend checks, so a visitor
// can't fake either header.
const SECRET = process.env.PROXY_SECRET ?? "";
const ON_VERCEL = !!process.env.VERCEL;

function visitorIp(request: NextRequest): string | undefined {
  if (ON_VERCEL) {
    return (
      request.headers.get("x-real-ip")?.trim() ||
      request.headers.get("x-forwarded-for")?.split(",")[0]?.trim() ||
      undefined
    );
  }
  return request.headers.get("true-client-ip")?.trim() || undefined;
}

export function proxy(request: NextRequest) {
  const headers = new Headers(request.headers);
  // Never pass on values a visitor sent themselves.
  headers.delete("x-kobara-client-ip");
  headers.delete("x-kobara-proxy-secret");

  const ip = visitorIp(request);
  if (SECRET && ip) {
    headers.set("x-kobara-client-ip", ip);
    headers.set("x-kobara-proxy-secret", SECRET);
  }
  return NextResponse.next({ request: { headers } });
}

export const config = {
  matcher: "/api/:path*",
};
