"use client";

import { useCallback, useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Policy = { id: number; policy_number: string; customer: string; phone: string; email: string | null; product: string; expiry_date: string; days_until_expiry: number; premium: number; status: string; renewal_requested: boolean };
type Reminder = { id: number; policy_number: string; customer: string; days_before: number; reminder_date: string; delivery: string; subject: string | null; body: string | null };
type Renewals = { today: string; policies: Policy[]; reminders: Reminder[] };
const errText = (e: unknown) => e instanceof ApiError ? e.message : "Could not complete that action.";
const money = (v: number) => new Intl.NumberFormat(undefined, { style: "currency", currency: "NGN", maximumFractionDigits: 0 }).format(v);
const dateText = (v: string) => new Date(`${v}T12:00:00`).toLocaleDateString();

export default function RenewalsPage() {
  const [windowDays, setWindowDays] = useState("90");
  const [query, setQuery] = useState("");
  const [data, setData] = useState<Renewals | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);
  const load = useCallback(async () => {
    const params = new URLSearchParams({ window: windowDays });
    if (query.trim()) params.set("q", query.trim());
    setData(await api<Renewals>(`/staff/renewals?${params.toString()}`));
  }, [windowDays, query]);
  useEffect(() => { void load().catch((e) => setError(errText(e))); }, [load]);

  async function generate() {
    setBusy(true); setError(null); setMessage(null);
    try {
      const result = await api<{ created: number; message: string }>("/staff/renewals/preview", { method: "POST", json: { days_before: [30, 14, 7] } });
      setMessage(result.message); await load();
    } catch (e) { setError(errText(e)); }
    finally { setBusy(false); }
  }

  return <div>
    <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">Policy retention</p>
    <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-brand">Renewals</h1>
    <p className="mt-1 max-w-3xl text-slate-600">See active policies nearing expiry and prepare reminder drafts for review. Draft generation does not send customer messages.</p>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-3 text-red-800">{error}</p>}
    {message && <p role="status" className="mt-4 rounded-xl bg-emerald-50 p-3 text-emerald-800">{message}</p>}
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold text-brand">Policies nearing expiry <span className="font-normal text-slate-500">({data?.policies.length ?? 0})</span></h2><div className="flex flex-wrap items-center gap-2"><label className="text-sm text-slate-600">Next <select value={windowDays} onChange={(e) => setWindowDays(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-2 py-1"><option value="30">30 days</option><option value="60">60 days</option><option value="90">90 days</option><option value="180">180 days</option><option value="365">365 days</option></select></label><button onClick={() => void generate()} disabled={busy} className="rounded-lg bg-brand px-3 py-2 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Preparing…" : "Generate reminder previews"}</button></div></div>
      <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search policy, customer, phone or email" className="mt-3 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
      <div className="mt-4 overflow-x-auto"><table className="w-full text-left text-sm"><thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-3">Policy / customer</th><th className="py-2 pr-3">Product</th><th className="py-2 pr-3">Expiry</th><th className="py-2 pr-3">Premium</th><th className="py-2">Renewal</th></tr></thead><tbody className="divide-y divide-slate-100">{data?.policies.map((p) => <tr key={p.id}><td className="py-3 pr-3 font-medium text-slate-800">{p.policy_number}<p className="font-normal text-slate-500">{p.customer} · {p.phone}</p></td><td className="py-3 pr-3">{p.product}</td><td className="whitespace-nowrap py-3 pr-3">{dateText(p.expiry_date)}<p className={`text-xs ${p.days_until_expiry <= 14 ? "font-semibold text-amber-700" : "text-slate-500"}`}>{p.days_until_expiry} days</p></td><td className="py-3 pr-3">{money(p.premium)}</td><td className="py-3">{p.renewal_requested ? <span className="rounded-full bg-emerald-100 px-2 py-1 text-xs font-semibold text-emerald-800">Requested</span> : <span className="text-slate-500">Not requested</span>}</td></tr>)}</tbody></table>{data && data.policies.length === 0 && <p className="py-8 text-center text-sm text-slate-500">No active policies expire in this window.</p>}{!data && <p className="py-8 text-center text-sm text-slate-500">Loading renewals…</p>}</div>
    </section>
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm"><h2 className="font-semibold text-brand">Recent reminder previews <span className="font-normal text-slate-500">({data?.reminders.length ?? 0})</span></h2><p className="mt-1 text-sm text-slate-500">Preview records are saved for staff review. Delivery remains disabled until a messaging provider is configured.</p><div className="mt-3 space-y-3">{data?.reminders.map((r) => <article key={r.id} className="rounded-xl border border-slate-200 p-3"><div className="flex flex-wrap justify-between gap-2"><p className="font-semibold text-slate-800">{r.customer} · {r.policy_number}</p><span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-semibold text-amber-800">{r.delivery}</span></div><p className="mt-1 text-sm text-slate-600">{r.days_before}-day reminder · prepared {dateText(r.reminder_date)}</p><p className="mt-2 text-sm font-medium text-slate-700">{r.subject}</p><p className="mt-1 text-sm text-slate-600">{r.body}</p></article>)}{data && data.reminders.length === 0 && <p className="py-5 text-sm text-slate-500">No reminder previews have been prepared recently.</p>}</div></section>
  </div>;
}
