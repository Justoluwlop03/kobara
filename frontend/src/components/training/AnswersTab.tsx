"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

import {
  type Answer,
  type AnswerPrefill,
  btn,
  card,
  input,
  Notice,
  PRODUCT_NAMES,
  type ProductCode,
  primaryBtn,
  when,
} from "./shared";

type Form = { question: string; answer: string; keywords: string; product: ProductCode | ""; is_active: boolean };
const EMPTY: Form = { question: "", answer: "", keywords: "", product: "", is_active: true };

export default function AnswersTab({
  prefill,
  onSaved,
}: {
  prefill: AnswerPrefill | null;
  onSaved: () => void;
}) {
  const [answers, setAnswers] = useState<Answer[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState<Form>(prefill ? { ...EMPTY, question: prefill.question } : EMPTY);
  const [editing, setEditing] = useState<number | null>(null);
  const [sourceId, setSourceId] = useState<number | null>(prefill?.source_message_id ?? null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [filter, setFilter] = useState("");
  const formRef = useRef<HTMLFormElement>(null);

  async function load() {
    try {
      setAnswers((await api<{ answers: Answer[] }>("/staff/training/answers")).answers);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => {
    let cancelled = false;
    api<{ answers: Answer[] }>("/staff/training/answers")
      .then((r) => !cancelled && setAnswers(r.answers))
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, []);

  function startEdit(a: Answer) {
    setEditing(a.id);
    setSourceId(null);
    setForm({ question: a.question, answer: a.answer, keywords: a.keywords, product: a.product ?? "", is_active: a.is_active });
    setNotice(null);
    formRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  function cancel() {
    setEditing(null);
    setSourceId(null);
    setForm(EMPTY);
  }

  async function save(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setNotice(null);
    const body = { ...form, product: form.product || null };
    try {
      if (editing) {
        await api(`/staff/training/answers/${editing}`, { method: "PATCH", json: body });
        setNotice({ ok: true, text: "Answer updated. The bot uses it from the next message." });
      } else {
        await api("/staff/training/answers", { json: { ...body, source_message_id: sourceId } });
        setNotice({ ok: true, text: "Answer saved. The bot uses it from the next message." });
      }
      cancel();
      await load();
      onSaved();
    } catch (err) {
      setNotice({ ok: false, text: (err as Error).message });
    } finally {
      setBusy(false);
    }
  }

  async function toggle(a: Answer) {
    await api(`/staff/training/answers/${a.id}`, { method: "PATCH", json: { is_active: !a.is_active } }).catch((e) =>
      setNotice({ ok: false, text: (e as Error).message }),
    );
    await load();
  }

  async function remove(a: Answer) {
    if (!window.confirm(`Delete the answer to "${a.question}"?`)) return;
    await api(`/staff/training/answers/${a.id}`, { method: "DELETE" }).catch((e) =>
      setNotice({ ok: false, text: (e as Error).message }),
    );
    if (editing === a.id) cancel();
    await load();
  }

  const q = filter.trim().toLowerCase();
  const shown = (answers ?? []).filter(
    (a) => !q || `${a.question} ${a.answer} ${a.keywords}`.toLowerCase().includes(q),
  );

  return (
    <div className="space-y-6">
      <form ref={formRef} onSubmit={save} className={card}>
        <h2 className="text-lg font-semibold text-brand">{editing ? "Edit answer" : "Teach the bot an answer"}</h2>
        <p className="mt-1 text-sm text-slate-600">
          When a customer asks something like this, the bot answers with your words. Keep it short and factual.
          {sourceId && " This answers a question the bot could not answer."}
        </p>
        <div className="mt-4 grid gap-4">
          <label className="text-sm">
            <span className="font-medium text-slate-700">Customer question</span>
            <input
              className={input}
              value={form.question}
              onChange={(e) => setForm({ ...form, question: e.target.value })}
              placeholder="What are your opening hours?"
              minLength={3}
              maxLength={300}
              required
            />
          </label>
          <label className="text-sm">
            <span className="font-medium text-slate-700">Approved answer</span>
            <textarea
              className={`${input} min-h-28`}
              value={form.answer}
              onChange={(e) => setForm({ ...form, answer: e.target.value })}
              placeholder="Our offices open 8am to 5pm, Monday to Friday."
              maxLength={2000}
              required
            />
            <span className="mt-1 block text-right text-xs text-slate-400">{form.answer.length}/2000</span>
          </label>
          <div className="grid gap-4 sm:grid-cols-[1fr_auto]">
            <label className="text-sm">
              <span className="font-medium text-slate-700">Other words customers use (optional)</span>
              <input
                className={input}
                value={form.keywords}
                onChange={(e) => setForm({ ...form, keywords: e.target.value })}
                placeholder="open, close, time, weekend, Saturday"
                maxLength={300}
              />
            </label>
            <label className="text-sm">
              <span className="font-medium text-slate-700">Product</span>
              <select
                className={input}
                value={form.product}
                onChange={(e) => setForm({ ...form, product: e.target.value as ProductCode | "" })}
              >
                <option value="">Any</option>
                {Object.entries(PRODUCT_NAMES).map(([code, name]) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input
              type="checkbox"
              checked={form.is_active}
              onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
            />
            Switched on (the bot can use it)
          </label>
        </div>
        <div className="mt-4 flex gap-2">
          <button type="submit" disabled={busy} className={primaryBtn}>
            {busy ? "Saving…" : editing ? "Save changes" : "Save answer"}
          </button>
          {(editing || sourceId) && (
            <button type="button" className={btn} onClick={cancel}>
              Cancel
            </button>
          )}
        </div>
        <Notice value={notice} />
      </form>

      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-brand">Approved answers {answers && `(${answers.length})`}</h2>
          <input
            className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
            placeholder="Search answers"
            value={filter}
            onChange={(e) => setFilter(e.target.value)}
            aria-label="Search answers"
          />
        </div>
        {error && <p className="mt-4 text-red-800">{error}</p>}
        {answers && answers.length === 0 && (
          <p className="mt-4 text-slate-500">
            No answers yet. Start with the questions customers ask most, or look at the Unanswered tab.
          </p>
        )}
        <ul className="mt-4 divide-y divide-slate-100">
          {shown.map((a) => (
            <li key={a.id} className="py-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-800">{a.question}</span>
                {a.product && (
                  <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-medium text-brand">
                    {PRODUCT_NAMES[a.product]}
                  </span>
                )}
                {!a.is_active && (
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                    Switched off
                  </span>
                )}
              </div>
              <p className="mt-1 whitespace-pre-wrap text-sm text-slate-700">{a.answer}</p>
              {a.keywords && <p className="mt-1 text-xs text-slate-500">Also matches: {a.keywords}</p>}
              <p className="mt-1 text-xs text-slate-500">
                Used {a.times_used} {a.times_used === 1 ? "time" : "times"} · last used {when(a.last_used_at)}
              </p>
              <div className="mt-2 flex flex-wrap gap-2">
                <button className={btn} onClick={() => startEdit(a)}>
                  Edit
                </button>
                <button className={btn} onClick={() => toggle(a)}>
                  {a.is_active ? "Switch off" : "Switch on"}
                </button>
                <button className={`${btn} border-red-300 text-red-700 hover:bg-red-50`} onClick={() => remove(a)}>
                  Delete
                </button>
              </div>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
