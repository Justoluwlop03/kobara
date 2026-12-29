"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

const STATUSES = ["submitted", "under_review", "more_info_needed", "approved", "rejected", "paid"] as const;
type ClaimStatus = (typeof STATUSES)[number];
type ClaimRow = { id: number; claim_number: string; customer: string; phone: string; policy_number: string; product: string; incident_date: string | null; notified_at: string; status: ClaimStatus; estimated_loss: number | null; assigned_officer: string | null; assigned_officer_id: number | null; updated_at: string };
type ClaimDetail = ClaimRow & { location: string | null; description: string; details: Record<string, unknown>; files: { id: number; name: string; content_type: string; size_bytes: number | null; status: string }[]; events: { id: number; from_status: string | null; to_status: string; note: string | null; actor: string; created_at: string }[] };
type ClaimList = { claims: ClaimRow[]; counts: Record<string, number> };
const LABEL: Record<ClaimStatus, string> = { submitted: "Submitted", under_review: "Under review", more_info_needed: "More information needed", approved: "Approved", rejected: "Rejected", paid: "Paid" };
const dateText = (v: string | null) => {
  if (!v) return "Not recorded";
  const d = /^\d{4}-\d{2}-\d{2}$/.test(v) ? new Date(`${v}T12:00:00`) : new Date(v);
  return d.toLocaleDateString();
};
const money = (v: number | null) => v === null ? "Not estimated" : new Intl.NumberFormat(undefined, { style: "currency", currency: "NGN", maximumFractionDigits: 0 }).format(v);
const errorText = (e: unknown) => e instanceof ApiError ? e.message : "Could not complete that action.";

export default function ClaimsPage() {
  const [filter, setFilter] = useState("open");
  const [query, setQuery] = useState("");
  const [data, setData] = useState<ClaimList | null>(null);
  const [selected, setSelected] = useState<ClaimDetail | null>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  const load = useCallback(async () => {
    const params = new URLSearchParams({ status: filter });
    if (query.trim()) params.set("q", query.trim());
    const result = await api<ClaimList>(`/staff/claims?${params.toString()}`);
    setData(result);
    if (selected) {
      const latest = result.claims.find((c) => c.id === selected.id);
      if (latest) setSelected(await api<ClaimDetail>(`/staff/claims/${latest.id}`));
    }
  }, [filter, query, selected?.id]);
  useEffect(() => { void load().catch((e) => setError(errorText(e))); }, [load]);

  async function selectClaim(c: ClaimRow) {
    setError(null); setMessage(null);
    try { setSelected(await api<ClaimDetail>(`/staff/claims/${c.id}`)); }
    catch (e) { setError(errorText(e)); }
  }
  async function update(body: { status?: ClaimStatus; note?: string; assign_to_me?: boolean; unassign?: boolean }) {
    if (!selected) return;
    setBusy(true); setError(null); setMessage(null);
    try {
      setSelected(await api<ClaimDetail>(`/staff/claims/${selected.id}`, { method: "PATCH", json: body }));
      setNote(""); setMessage("Claim updated and recorded in its history.");
      const params = new URLSearchParams({ status: filter });
      if (query.trim()) params.set("q", query.trim());
      setData(await api<ClaimList>(`/staff/claims?${params.toString()}`));
    } catch (e) { setError(errorText(e)); }
    finally { setBusy(false); }
  }

  return <div>
    <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">Claims workspace</p>
    <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-brand">Claims</h1>
    <p className="mt-1 text-slate-600">Review claims, assign ownership, and record status changes and staff notes.</p>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-3 text-red-800">{error}</p>}
    {message && <p role="status" className="mt-4 rounded-xl bg-emerald-50 p-3 text-emerald-800">{message}</p>}
    <div className="mt-6 grid gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(360px,.9fr)]">
      <section className="min-w-0 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold text-brand">Claim queue <span className="text-sm font-normal text-slate-500">({data?.claims.length ?? 0})</span></h2>
          <label className="text-sm text-slate-600">Show <select value={filter} onChange={(e) => setFilter(e.target.value)} className="ml-1 rounded-lg border border-slate-300 bg-white px-2 py-1"><option value="open">Open claims</option>{STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}</option>)}<option value="all">All claims</option></select></label></div>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search claim, customer, phone or policy" className="mt-3 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
        <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Claim</th><th className="py-2 pr-3">Customer</th><th className="py-2 pr-3">Status</th><th className="py-2">Notified</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{data?.claims.map((c) => <tr key={c.id} className={selected?.id === c.id ? "bg-sky-50" : ""}><td className="py-3 pr-3"><button onClick={() => void selectClaim(c)} className="font-semibold text-brand underline-offset-2 hover:underline">{c.claim_number}</button><p className="text-xs text-slate-500">{c.policy_number} · {c.product}</p></td><td className="py-3 pr-3">{c.customer}<p className="text-xs text-slate-500">{c.phone}</p></td><td className="py-3 pr-3">{LABEL[c.status]}{c.assigned_officer && <p className="text-xs text-slate-500">{c.assigned_officer}</p>}</td><td className="whitespace-nowrap py-3">{dateText(c.notified_at)}</td></tr>)}</tbody></table>
          {data && data.claims.length === 0 && <p className="py-8 text-center text-sm text-slate-500">No claims match this view.</p>}{!data && <p className="py-8 text-center text-sm text-slate-500">Loading claims…</p>}</div>
      </section>
      <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
        {!selected ? <div className="py-10 text-center text-slate-500"><p className="font-semibold text-slate-700">Select a claim</p><p className="mt-1 text-sm">Claim details and actions will appear here.</p></div> : <>
          <div className="flex flex-wrap items-start justify-between gap-3"><div><p className="text-sm text-slate-500">{selected.policy_number} · {selected.product}</p><h2 className="text-xl font-bold text-brand">{selected.claim_number}</h2><p className="mt-1 text-sm text-slate-600">{selected.customer} · {selected.phone}</p></div><button disabled={busy || selected.assigned_officer_id !== null} onClick={() => void update({ assign_to_me: true })} className="rounded-lg border border-slate-300 px-3 py-2 text-sm font-semibold text-brand disabled:opacity-50">{selected.assigned_officer ? `Assigned to ${selected.assigned_officer}` : "Assign to me"}</button></div>
          <dl className="mt-5 grid grid-cols-2 gap-3 rounded-xl bg-slate-50 p-3 text-sm"><div><dt className="text-slate-500">Incident date</dt><dd className="font-medium">{dateText(selected.incident_date)}</dd></div><div><dt className="text-slate-500">Notified</dt><dd className="font-medium">{dateText(selected.notified_at)}</dd></div><div><dt className="text-slate-500">Estimated loss</dt><dd className="font-medium">{money(selected.estimated_loss)}</dd></div><div><dt className="text-slate-500">Location</dt><dd className="font-medium">{selected.location || "Not recorded"}</dd></div></dl>
          <div className="mt-4"><label className="text-sm font-semibold text-slate-700">Claim status</label><select value={selected.status} disabled={busy} onChange={(e) => void update({ status: e.target.value as ClaimStatus })} className="mt-1 block w-full rounded-lg border border-slate-300 bg-white px-3 py-2">{STATUSES.map((s) => <option key={s} value={s}>{LABEL[s]}</option>)}</select></div>
          <div className="mt-4"><h3 className="text-sm font-semibold text-slate-700">Incident description</h3><p className="mt-1 whitespace-pre-wrap text-sm leading-relaxed text-slate-600">{selected.description}</p></div>
          <div className="mt-4"><h3 className="text-sm font-semibold text-slate-700">Supporting files</h3>{selected.files.length ? <ul className="mt-1 space-y-1 text-sm text-slate-600">{selected.files.map((f) => <li key={f.id}>{f.name} <span className="text-xs text-slate-400">({f.status})</span></li>)}</ul> : <p className="mt-1 text-sm text-slate-500">No files attached.</p>}</div>
          <form onSubmit={(e) => { e.preventDefault(); if (note.trim()) void update({ note: note.trim() }); }} className="mt-5 border-t border-slate-200 pt-4"><label htmlFor="claim-note" className="text-sm font-semibold text-slate-700">Add a staff note</label><textarea id="claim-note" value={note} onChange={(e) => setNote(e.target.value)} maxLength={4000} rows={3} className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" placeholder="Record an update, decision context, or follow-up needed." /><button disabled={busy || !note.trim()} className="mt-2 rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">Save note</button></form>
          <div className="mt-5 border-t border-slate-200 pt-4"><h3 className="font-semibold text-brand">History</h3>{selected.events.length ? <ol className="mt-3 space-y-3">{[...selected.events].reverse().map((e) => <li key={e.id} className="border-l-2 border-slate-200 pl-3 text-sm"><p className="font-medium text-slate-700">{e.from_status ? `${LABEL[e.from_status as ClaimStatus] ?? e.from_status} → ` : ""}{LABEL[e.to_status as ClaimStatus] ?? e.to_status}</p>{e.note && <p className="mt-0.5 whitespace-pre-wrap text-slate-600">{e.note}</p>}<p className="mt-0.5 text-xs text-slate-400">{e.actor} · {new Date(e.created_at).toLocaleString()}</p></li>)}</ol> : <p className="mt-1 text-sm text-slate-500">No status changes have been recorded.</p>}</div>
        </>}</section>
    </div>
  </div>;
}
