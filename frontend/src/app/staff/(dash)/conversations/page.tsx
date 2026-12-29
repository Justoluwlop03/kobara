"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import RichText from "@/components/RichText";
import { useStaff } from "@/components/StaffContext";
import { api, ApiError } from "@/lib/api";
import type { ChatMessage } from "@/lib/chat";

type Summary = {
  id: number;
  mode: "ai" | "staff";
  status: "open" | "closed";
  waiting: boolean;
  assigned_staff: string | null;
  assigned_staff_id: number | null;
  handover_reason: string | null;
  handover_summary: string | null;
  visitor_type: VisitorType | null;
  contact_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  verified: boolean;
  customer_messages: number;
  last_message: string;
  updated_at: string;
};

type Detail = Summary & { messages: ChatMessage[] };

const FILTERS = [
  { key: "waiting", label: "Waiting" },
  { key: "mine", label: "Mine" },
  { key: "active", label: "Active" },
  { key: "all", label: "All" },
] as const;

type FilterKey = (typeof FILTERS)[number]["key"];

type VisitorType = "customer" | "prospect" | "investor" | "other";

const VISITORS: { key: VisitorType; label: string; className: string }[] = [
  { key: "customer", label: "Customer", className: "bg-sky-100 text-sky-800" },
  { key: "prospect", label: "Prospect", className: "bg-emerald-100 text-emerald-800" },
  { key: "investor", label: "Investor", className: "bg-violet-100 text-violet-800" },
  { key: "other", label: "Other", className: "bg-slate-100 text-slate-700" },
];

function timeAgo(iso: string) {
  const mins = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (mins < 1) return "just now";
  if (mins < 60) return `${mins} min ago`;
  const h = Math.round(mins / 60);
  return h < 24 ? `${h} h ago` : new Date(iso).toLocaleDateString();
}

export default function ConversationsPage() {
  const staff = useStaff();
  const [filter, setFilter] = useState<FilterKey>("active");
  const [visitor, setVisitor] = useState<VisitorType | "unknown" | "">("");
  const [list, setList] = useState<Summary[] | null>(null);
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<Detail | null>(null);
  const [reply, setReply] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const endRef = useRef<HTMLDivElement>(null);

  const loadList = useCallback(
    () =>
      api<Summary[]>(`/staff/conversations?filter=${filter}${visitor ? `&visitor=${visitor}` : ""}`)
        .then(setList)
        .catch(() => setError("Could not load conversations.")),
    [filter, visitor],
  );

  const loadDetail = useCallback(
    (id: number) =>
      api<Detail>(`/staff/conversations/${id}`)
        .then(setDetail)
        .catch(() => setError("Could not load this conversation.")),
    [],
  );

  useEffect(() => {
    const first = setTimeout(() => void loadList(), 0);
    const id = setInterval(() => void loadList(), 5000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [loadList]);

  useEffect(() => {
    if (selected === null) return;
    const first = setTimeout(() => void loadDetail(selected), 0);
    const id = setInterval(() => void loadDetail(selected), 3000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [selected, loadDetail]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [detail?.messages.length]);

  async function act(path: string, body?: unknown) {
    if (selected === null) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/staff/conversations/${selected}${path}`, body ? { json: body } : { method: "POST" });
      await Promise.all([loadDetail(selected), loadList()]);
      return true;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That didn't work. Please try again.");
      return false;
    } finally {
      setBusy(false);
    }
  }

  async function setVisitorType(value: string) {
    if (selected === null) return;
    setBusy(true);
    setError(null);
    try {
      await api(`/staff/conversations/${selected}/visitor-type`, {
        method: "PUT",
        json: { visitor_type: value || null },
      });
      await Promise.all([loadDetail(selected), loadList()]);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "That didn't work. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  async function sendReply(e: React.FormEvent) {
    e.preventDefault();
    const text = reply.trim();
    if (!text) return;
    if (await act("/messages", { content: text })) setReply("");
  }

  const mine = detail?.assigned_staff_id === staff.id && detail.mode === "staff";

  return (
    <div>
      <h1 className="text-2xl font-bold text-brand">Conversations</h1>
      <p className="mt-1 text-slate-600">
        Chats with customers, prospects and investors. Take over to reply yourself, then hand back to the AI.
      </p>

      <div className="mt-6 grid gap-5 lg:grid-cols-[360px_1fr]">
        {/* List */}
        <section className={`${selected !== null ? "hidden lg:block" : ""}`}>
          <div className="flex gap-1 rounded-xl bg-slate-200/70 p-1">
            {FILTERS.map((f) => (
              <button
                key={f.key}
                onClick={() => {
                  setFilter(f.key);
                  setList(null);
                }}
                className={`flex-1 rounded-lg px-2 py-1.5 text-sm font-medium ${
                  filter === f.key ? "bg-white text-brand shadow-sm" : "text-slate-600"
                }`}
              >
                {f.label}
              </button>
            ))}
          </div>
          <label className="mt-2 flex items-center gap-2 text-sm text-slate-600">
            Who
            <select
              value={visitor}
              onChange={(e) => {
                setVisitor(e.target.value as VisitorType | "unknown" | "");
                setList(null);
              }}
              className="flex-1 rounded-lg border border-slate-300 bg-white px-2 py-1.5"
            >
              <option value="">Everyone</option>
              {VISITORS.map((v) => (
                <option key={v.key} value={v.key}>
                  {v.label}s
                </option>
              ))}
              <option value="unknown">Not known yet</option>
            </select>
          </label>
          <ul className="mt-3 space-y-2">
            {list?.map((c) => (
              <li key={c.id}>
                <button
                  onClick={() => setSelected(c.id)}
                  className={`w-full rounded-xl border bg-white p-3 text-left shadow-sm transition hover:border-brand/40 ${
                    selected === c.id ? "border-brand" : c.waiting ? "border-amber-400" : "border-slate-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-brand">{c.contact_name || `Chat #${c.id}`}</span>
                    <span className="text-xs text-slate-500">{timeAgo(c.updated_at)}</span>
                  </div>
                  <div className="mt-1 flex flex-wrap gap-1.5">
                    <ModeBadge c={c} />
                    <VisitorBadge type={c.visitor_type} />
                    {c.verified && <Badge className="bg-sky-100 text-sky-800">Verified</Badge>}
                    {c.status === "closed" && <Badge className="bg-slate-200 text-slate-700">Closed</Badge>}
                  </div>
                  {(c.contact_email || c.contact_phone) && <p className="mt-1 text-xs text-slate-500">{[c.contact_email, c.contact_phone].filter(Boolean).join(" · ")}</p>}
                  <p className="mt-1.5 line-clamp-2 text-sm text-slate-600">{c.last_message || "No messages yet"}</p>
                </button>
              </li>
            ))}
            {list?.length === 0 && <li className="p-4 text-center text-slate-500">No conversations here.</li>}
            {list === null && <li className="p-4 text-center text-slate-500">Loading…</li>}
          </ul>
        </section>

        {/* Detail */}
        <section className={`${selected === null ? "hidden lg:block" : ""}`}>
          {!detail || detail.id !== selected ? (
            <div className="grid h-64 place-items-center rounded-2xl border border-dashed border-slate-300 bg-white text-slate-500">
              {selected === null ? "Choose a conversation" : "Loading…"}
            </div>
          ) : (
            <div className="flex h-[calc(100vh-12rem)] min-h-[480px] flex-col rounded-2xl border border-slate-200 bg-white shadow-sm">
              <header className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-4">
                <button onClick={() => setSelected(null)} className="mr-1 rounded-lg px-2 py-1 text-brand lg:hidden">
                  ← Back
                </button>
                <div className="min-w-0"><h2 className="text-lg font-semibold text-brand">{detail.contact_name || `Chat #${detail.id}`}</h2><p className="text-xs text-slate-500">{detail.contact_email || "No email"} · {detail.contact_phone || "No phone"}</p></div>
                <ModeBadge c={detail} />
                <select
                  value={detail.visitor_type ?? ""}
                  disabled={busy}
                  onChange={(e) => void setVisitorType(e.target.value)}
                  aria-label="Who is this visitor"
                  title="Who is this visitor? Correct it if the assistant guessed wrong."
                  className="rounded-lg border border-slate-300 bg-white px-2 py-1 text-sm"
                >
                  <option value="">Not known yet</option>
                  {VISITORS.map((v) => (
                    <option key={v.key} value={v.key}>
                      {v.label}
                    </option>
                  ))}
                </select>
                <div className="ml-auto flex flex-wrap gap-2">
                  {detail.status === "open" && !mine && (
                    <button
                      disabled={busy}
                      onClick={() => act("/takeover")}
                      className="rounded-lg bg-accent px-3 py-2 font-semibold text-white disabled:opacity-60"
                    >
                      Take over
                    </button>
                  )}
                  {detail.mode === "staff" && (mine || staff.role === "admin" || detail.assigned_staff_id === null) && (
                    <button
                      disabled={busy}
                      onClick={() => act("/handback")}
                      className="rounded-lg border-2 border-brand px-3 py-1.5 font-semibold text-brand disabled:opacity-60"
                    >
                      Hand back to AI
                    </button>
                  )}
                  {detail.status === "open" && (
                    <button
                      disabled={busy}
                      onClick={() => window.confirm("Close this chat?") && act("/close")}
                      className="rounded-lg px-3 py-1.5 font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-60"
                    >
                      Close
                    </button>
                  )}
                </div>
              </header>

              {detail.handover_reason && (
                <div className="border-b border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                  <p>
                    <span className="font-semibold">Handover reason:</span> {detail.handover_reason}
                  </p>
                  {detail.handover_summary && (
                    <p className="mt-1">
                      <span className="font-semibold">Summary:</span> {detail.handover_summary}
                    </p>
                  )}
                </div>
              )}

              <div className="flex-1 space-y-2.5 overflow-y-auto bg-slate-50 p-4">
                {detail.messages.map((m, i) => (
                  <StaffBubble key={`${m.id}-${i}`} m={m} />
                ))}
                <div ref={endRef} />
              </div>

              {error && <p className="border-t border-red-200 bg-red-50 px-4 py-2 text-sm text-red-800">{error}</p>}

              {mine ? (
                <form onSubmit={sendReply} className="flex items-end gap-2 border-t border-slate-200 p-3">
                  <textarea
                    rows={2}
                    value={reply}
                    maxLength={4000}
                    onChange={(e) => setReply(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void sendReply(e);
                      }
                    }}
                    placeholder="Reply…"
                    className="flex-1 resize-none rounded-xl border border-slate-300 px-3 py-2"
                    aria-label="Reply"
                  />
                  <button
                    disabled={busy || !reply.trim()}
                    className="rounded-xl bg-accent px-4 py-2.5 font-semibold text-white disabled:opacity-50"
                  >
                    Send
                  </button>
                </form>
              ) : (
                <p className="border-t border-slate-200 p-3 text-center text-sm text-slate-500">
                  {detail.status === "closed"
                    ? "This chat is closed."
                    : detail.assigned_staff
                      ? `${detail.assigned_staff} is handling this chat.`
                      : "Take over to reply."}
                </p>
              )}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

function Badge({ children, className }: { children: React.ReactNode; className: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${className}`}>{children}</span>;
}

function VisitorBadge({ type }: { type: VisitorType | null }) {
  const v = VISITORS.find((x) => x.key === type);
  return v ? <Badge className={v.className}>{v.label}</Badge> : null;
}

function ModeBadge({ c }: { c: Summary }) {
  if (c.waiting) return <Badge className="bg-amber-100 text-amber-800">Waiting for staff</Badge>;
  if (c.mode === "staff") return <Badge className="bg-accent/15 text-accent">With {c.assigned_staff?.split(" ")[0]}</Badge>;
  return <Badge className="bg-slate-100 text-slate-700">AI</Badge>;
}

function StaffBubble({ m }: { m: ChatMessage }) {
  if (m.sender === "tool") {
    return <p className="text-center font-mono text-xs text-slate-400">{m.content}</p>;
  }
  if (m.sender === "system") {
    return <p className="text-center text-sm text-slate-500">{m.content}</p>;
  }
  const customer = m.sender === "customer";
  const label = customer ? "Visitor" : m.sender === "staff" ? `${m.staff_name ?? "Staff"} (staff)` : "AI";
  return (
    <div className={`flex flex-col ${customer ? "items-start" : "items-end"}`}>
      <span className="mx-1 mb-0.5 text-xs font-medium text-slate-500">{label}</span>
      <div
        className={`max-w-[80%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2.5 ${
          customer
            ? "rounded-tl-sm bg-white text-slate-800 shadow-sm"
            : m.sender === "staff"
              ? "rounded-tr-sm bg-accent text-white"
              : "rounded-tr-sm bg-brand text-white"
        }`}
      >
        {m.sender === "ai" ? <RichText text={m.content} /> : m.content}
      </div>
    </div>
  );
}
