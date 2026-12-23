"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

import { btn, card, input, Notice, primaryBtn, when } from "./shared";

type Saved = { text: string; max_length: number; updated_at: string | null };

const EXAMPLES = [
  "Greet customers by name once they have told us their name.",
  "When someone asks about motor insurance, mention that we offer a 10% discount for cars with a tracker.",
  "Keep replies under three sentences.",
];

export default function InstructionsTab({ onTest }: { onTest: (text: string) => void }) {
  const [saved, setSaved] = useState<Saved | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);

  useEffect(() => {
    let cancelled = false;
    api<Saved>("/staff/training/instructions")
      .then((r) => {
        if (cancelled) return;
        setSaved(r);
        setText(r.text);
      })
      .catch((e) => !cancelled && setNotice({ ok: false, text: (e as Error).message }));
    return () => {
      cancelled = true;
    };
  }, []);

  async function save() {
    setBusy(true);
    setNotice(null);
    try {
      const r = await api<Saved>("/staff/training/instructions", { method: "PUT", json: { text } });
      setSaved(r);
      setText(r.text);
      setNotice({ ok: true, text: "Saved. The bot follows these from the next message." });
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }

  const max = saved?.max_length ?? 3000;
  const changed = saved !== null && text !== saved.text;

  return (
    <section className={card}>
      <h2 className="text-lg font-semibold text-brand">Instructions for the bot</h2>
      <p className="mt-1 text-sm text-slate-600">
        House rules about tone and what to mention. Write one instruction per line, in plain words. The bot&apos;s safety
        rules always come first: these cannot make it promise claims, change prices, skip customer checks or share
        private details.
      </p>
      <textarea
        className={`${input} mt-4 min-h-48`}
        value={text}
        onChange={(e) => setText(e.target.value)}
        maxLength={max}
        placeholder={EXAMPLES.join("\n")}
        aria-label="Instructions for the bot"
      />
      <div className="mt-1 flex justify-between text-xs text-slate-400">
        <span>{saved?.updated_at ? `Last saved ${when(saved.updated_at)}` : "Not saved yet"}</span>
        <span>
          {text.length}/{max}
        </span>
      </div>
      <div className="mt-4 flex flex-wrap gap-2">
        <button className={primaryBtn} disabled={busy || !changed} onClick={save}>
          {busy ? "Saving…" : "Save instructions"}
        </button>
        <button className={btn} disabled={!text.trim()} onClick={() => onTest(text)}>
          Try them before saving
        </button>
        {changed && (
          <button className={btn} onClick={() => setText(saved?.text ?? "")}>
            Undo changes
          </button>
        )}
      </div>
      <Notice value={notice} />
    </section>
  );
}
