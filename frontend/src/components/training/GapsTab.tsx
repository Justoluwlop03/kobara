"use client";

import { useState } from "react";

import { api } from "@/lib/api";

import { btn, card, type Gap, Notice, primaryBtn, when } from "./shared";

export default function GapsTab({
  gaps,
  error,
  onAnswer,
  onChanged,
}: {
  gaps: Gap[] | null;
  error: string | null;
  onAnswer: (g: Gap) => void;
  onChanged: () => void;
}) {
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  async function dismiss(g: Gap) {
    try {
      await api(`/staff/training/gaps/${g.message_id}/dismiss`, { method: "POST" });
      onChanged();
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    }
  }

  return (
    <section className={card}>
      <h2 className="text-lg font-semibold text-brand">Questions the bot could not answer</h2>
      <p className="mt-1 text-sm text-slate-600">
        The bot said &ldquo;I can&apos;t confirm that from our documents&rdquo; to these. Write an approved answer
        so it can answer next time, or dismiss the ones that don&apos;t need one.
      </p>
      {error && <p className="mt-4 text-red-800">{error}</p>}
      {!gaps && !error && <p className="mt-4 text-slate-500">Loading…</p>}
      {gaps && gaps.length === 0 && <p className="mt-4 text-slate-500">Nothing waiting. Well done.</p>}
      <ul className="mt-4 divide-y divide-slate-100">
        {gaps?.map((g) => (
          <li key={g.message_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0">
              <p className="text-slate-800">&ldquo;{g.question}&rdquo;</p>
              <p className="text-xs text-slate-500">Asked {when(g.asked_at)}</p>
            </div>
            <div className="flex gap-2">
              <button className={primaryBtn} onClick={() => onAnswer(g)}>
                Write an answer
              </button>
              <button className={btn} onClick={() => dismiss(g)}>
                Dismiss
              </button>
            </div>
          </li>
        ))}
      </ul>
      <Notice value={notice} />
    </section>
  );
}
