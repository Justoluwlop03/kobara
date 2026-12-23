// Small fetch wrapper. All calls go to /api/* which Next.js proxies to FastAPI.

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const match = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return match ? decodeURIComponent(match.split("=").slice(1).join("=")) : null;
}

export async function api<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}): Promise<T> {
  const { json, headers, ...rest } = init;
  const method = (rest.method ?? (json !== undefined ? "POST" : "GET")).toUpperCase();
  const h = new Headers(headers);
  if (json !== undefined) h.set("Content-Type", "application/json");
  if (method !== "GET") {
    const csrf = readCookie("kobara_csrf");
    if (csrf) h.set("X-CSRF-Token", csrf);
  }
  const res = await fetch(`/api${path}`, {
    ...rest,
    method,
    headers: h,
    credentials: "same-origin",
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  });
  if (!res.ok) {
    let message = "Something went wrong. Please try again.";
    try {
      const body = await res.json();
      if (typeof body.detail === "string") message = body.detail;
      else if (Array.isArray(body.detail) && body.detail[0]?.msg) {
        // FastAPI validation errors: show the first reason, without pydantic's prefix.
        const first = body.detail[0] as { msg: string; loc?: (string | number)[] };
        const field = (first.loc ?? []).filter((x) => typeof x === "string" && x !== "body").join(" › ");
        const reason = String(first.msg).replace(/^Value error, /, "");
        message = field ? `${field.replaceAll("_", " ")}: ${reason}` : reason;
      }
    } catch {
      /* not JSON */
    }
    throw new ApiError(res.status, message);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
