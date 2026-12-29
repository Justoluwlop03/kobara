"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Details = { bank_name: string; account_name: string; account_number: string; payment_instructions: string };
type State = { draft: Details; approved: Details; approved_by: string | null; approved_at: string | null };
const EMPTY: Details = { bank_name: "", account_name: "", account_number: "", payment_instructions: "" };
const normalize = (value?: Partial<Details> | null): Details => ({
  bank_name: value?.bank_name || "",
  account_name: value?.account_name || "",
  account_number: value?.account_number || "",
  payment_instructions: value?.payment_instructions || "",
});

export default function PaymentDetailsPanel() {
  const [form, setForm] = useState<Details>(EMPTY);
  const [state, setState] = useState<State | null>(null);
  const [busy, setBusy] = useState(false);
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  useEffect(() => {
    api<State>("/staff/payment-details").then((s) => {
      const next = { ...s, draft: normalize(s.draft), approved: normalize(s.approved) };
      setState(next);
      setForm(next.draft);
    })
      .catch((e: unknown) => setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Could not load payment details." }));
  }, []);

  async function save() {
    setBusy(true); setMessage(null);
    try {
      const s = await api<State>("/staff/payment-details", { method: "PUT", json: form });
      const next = { ...s, draft: normalize(s.draft), approved: normalize(s.approved) };
      setState(next); setForm(next.draft);
      setMessage({ ok: true, text: "Draft saved. An admin must approve it before the assistant can share it." });
    } catch (e) { setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Could not save the draft." }); }
    finally { setBusy(false); }
  }
  async function approve() {
    setBusy(true); setMessage(null);
    try {
      const s = await api<State>("/staff/payment-details/approve", { method: "POST" });
      const next = { ...s, draft: normalize(s.draft), approved: normalize(s.approved) };
      setState(next); setForm(next.draft);
      setConfirmOpen(false);
      setMessage({ ok: true, text: "Bank details approved. The assistant can now share this account when a customer asks how to pay." });
    } catch (e) { setMessage({ ok: false, text: e instanceof ApiError ? e.message : "Could not approve the details." }); }
    finally { setBusy(false); }
  }
  const set = (key: keyof Details) => (value: string) => setForm((old) => ({ ...old, [key]: value }));
  const approved = !!state?.approved?.account_number;
  const draftDirty = !state || ["bank_name", "account_name", "account_number", "payment_instructions"].some(
    (key) => form[key as keyof Details] !== (state.draft?.[key as keyof Details] || ""),
  );

  return <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
    <div className="flex flex-wrap items-start justify-between gap-3"><div><h2 className="text-lg font-semibold text-brand">Customer payment account</h2><p className="mt-1 max-w-2xl text-sm text-slate-600">Save the insurer’s bank details, then approve them. The assistant can only share the approved copy.</p></div><span className={`rounded-full px-3 py-1 text-xs font-semibold ${approved ? "bg-emerald-100 text-emerald-800" : "bg-amber-100 text-amber-800"}`}>{approved ? "Approved for AI" : "Not approved"}</span></div>
    <div className="mt-4 grid gap-3 sm:grid-cols-2">
      <Field label="Bank name" value={form.bank_name} onChange={set("bank_name")} />
      <Field label="Account name" value={form.account_name} onChange={set("account_name")} />
      <Field label="Account number" value={form.account_number} onChange={set("account_number")} />
      <Field label="Payment instructions (optional)" value={form.payment_instructions} onChange={set("payment_instructions")} />
    </div>
    <p className="mt-3 text-xs text-slate-500">Editing and saving any detail clears the current approval. The assistant will stop sharing account details until an admin approves the updated draft.</p>
    {approved && <p className="mt-2 text-xs text-emerald-800">Approved by {state?.approved_by || "admin"}{state?.approved_at ? ` · ${new Date(state.approved_at).toLocaleString()}` : ""}</p>}
    <div className="mt-4 flex flex-wrap gap-2"><button disabled={busy || !form.bank_name?.trim() || !form.account_name?.trim() || !form.account_number?.trim()} onClick={() => void save()} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-brand disabled:opacity-50">Save as draft</button><button disabled={busy || draftDirty || !form.bank_name?.trim() || !form.account_name?.trim() || !form.account_number?.trim()} onClick={() => setConfirmOpen(true)} className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">Approve for AI</button></div>
    {draftDirty && <p className="mt-2 text-xs text-amber-800">Save the current values as a draft before approving them.</p>}
    {message && <p role="status" className={`mt-3 text-sm ${message.ok ? "text-emerald-800" : "text-red-800"}`}>{message.text}</p>}
    {confirmOpen && <div className="fixed inset-0 z-[100] grid place-items-center bg-slate-950/50 p-4" onMouseDown={(e) => { if (e.target === e.currentTarget && !busy) setConfirmOpen(false); }}>
      <section role="dialog" aria-modal="true" aria-labelledby="approve-payment-title" className="w-full max-w-md rounded-2xl bg-white p-6 shadow-2xl ring-1 ring-black/10">
        <div className="flex items-start gap-3"><span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-amber-100 text-amber-800" aria-hidden="true">!</span><div><h3 id="approve-payment-title" className="text-lg font-bold text-brand">Approve payment account?</h3><p className="mt-1 text-sm leading-relaxed text-slate-600">The AI assistant will be allowed to share these bank details with customers who ask how to pay.</p></div></div>
        <dl className="mt-4 rounded-xl bg-slate-50 p-3 text-sm"><div className="flex justify-between gap-3"><dt className="text-slate-500">Bank</dt><dd className="text-right font-semibold text-slate-800">{state?.draft.bank_name}</dd></div><div className="mt-2 flex justify-between gap-3"><dt className="text-slate-500">Account name</dt><dd className="text-right font-semibold text-slate-800">{state?.draft.account_name}</dd></div><div className="mt-2 flex justify-between gap-3"><dt className="text-slate-500">Account number</dt><dd className="text-right font-semibold text-slate-800">{state?.draft.account_number}</dd></div></dl>
        <div className="mt-5 flex justify-end gap-2"><button autoFocus disabled={busy} onClick={() => setConfirmOpen(false)} className="rounded-lg border border-slate-300 px-4 py-2 text-sm font-semibold text-slate-700 disabled:opacity-50">Cancel</button><button disabled={busy} onClick={() => void approve()} className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white disabled:opacity-50">{busy ? "Approving…" : "Approve account"}</button></div>
      </section>
    </div>}
  </section>;
}

function Field({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) {
  return <label className="block text-sm font-medium text-slate-700">{label}<input value={value || ""} maxLength={500} onChange={(e) => onChange(e.target.value)} className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 font-normal" /></label>;
}
