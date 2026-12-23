"use client";

import { useEffect, useRef, useState } from "react";

import RichText from "@/components/RichText";
import { api } from "@/lib/api";

import { btn, card, primaryBtn, type TestOptions } from "./shared";

type Step = { tool: string; ok: boolean; summary: string };
type Result = {
  ok: boolean;
  reply: string | null;
  error?: string;
  steps: Step[];
  approved_answers: { id: number; question: string; active: boolean }[];
  passages?: { document: string; page: number }[];
};
type Turn = { role: "user" | "assistant"; content: string; result?: Result };

const SAMPLES = [
  "What does your motor insurance cover?",
  "How do I make a claim?",
  "Where is your office?",
];

export default function TestTab({ options, setOptions }: { options: TestOptions; setOptions: (o: TestOptions) => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }, [turns, busy]);

  async function ask(text: string) {
    const question = text.trim();
    if (!question || busy) return;
    const history: Turn[] = [...turns, { role: "user", content: question }];
    setTurns(history);
    setDraft("");
    setBusy(true);
    setError(null);
    try {
      const result = await api<Result>("/staff/training/test", {
        json: {
          // Keep the last few turns so follow-up questions make sense.
          messages: history.slice(-11).map(({ role, content }) => ({ role, content })),
          use_drafts: options.useDrafts,
          instructions: options.instructions ?? null,
        },
      });
      if (result.ok && result.reply) {
        setTurns([...history, { role: "assistant", content: result.reply, result }]);
      } else {
        setTurns(history.slice(0, -1));
        setDraft(question);
        setError(result.error ?? "No reply.");
      }
    } catch (e) {
      setTurns(history.slice(0, -1));
      setDraft(question);
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className={card}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold text-brand">Test the bot</h2>
          <p className="mt-1 text-sm text-slate-600">
            Ask anything a customer might. Nothing here is saved or sent to customers, and no staff are called.
          </p>
        </div>
        <button className={btn} onClick={() => setTurns([])} disabled={busy || turns.length === 0}>
          Start again
        </button>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-4 rounded-xl bg-slate-50 p-3 text-sm">
        <label className="flex items-center gap-2 text-slate-700">
          <input
            type="checkbox"
            checked={options.useDrafts}
            onChange={(e) => setOptions({ ...options, useDrafts: e.target.checked })}
          />
          Use drafts (unpublished documents and switched-off answers)
        </label>
        {options.instructions !== undefined && (
          <span className="flex items-center gap-2 text-amber-800">
            Using your unsaved instructions
            <button className="underline" onClick={() => setOptions({ useDrafts: options.useDrafts })}>
              stop
            </button>
          </span>
        )}
      </div>

      <div className="mt-4 max-h-[32rem] min-h-48 space-y-4 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50/60 p-4">
        {turns.length === 0 && (
          <div className="text-sm text-slate-500">
            Try one of these:
            <div className="mt-2 flex flex-wrap gap-2">
              {SAMPLES.map((s) => (
                <button key={s} className={btn} onClick={() => ask(s)}>
                  {s}
                </button>
              ))}
            </div>
          </div>
        )}
        {turns.map((t, i) =>
          t.role === "user" ? (
            <div key={i} className="flex justify-end">
              <p className="max-w-[80%] whitespace-pre-wrap rounded-2xl rounded-br-md bg-brand px-4 py-2.5 text-white">
                {t.content}
              </p>
            </div>
          ) : (
            <div key={i} className="max-w-[85%]">
              <p className="whitespace-pre-wrap rounded-2xl rounded-bl-md bg-white px-4 py-2.5 text-slate-800 shadow-sm ring-1 ring-slate-100">
                <RichText text={t.content} />
              </p>
              {t.result && <HowItAnswered result={t.result} />}
            </div>
          ),
        )}
        {busy && <p className="text-sm text-slate-500">Thinking…</p>}
        <div ref={endRef} />
      </div>

      {error && <p className="mt-3 text-sm text-red-800">{error}</p>}

      <form
        className="mt-3 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          ask(draft);
        }}
      >
        <input
          className="flex-1 rounded-lg border border-slate-300 px-3 py-2"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Type a customer question"
          maxLength={2000}
          aria-label="Test question"
        />
        <button className={primaryBtn} disabled={busy || !draft.trim()}>
          Ask
        </button>
      </form>
    </section>
  );
}

function HowItAnswered({ result }: { result: Result }) {
  const pages = (result.passages ?? []).map((p) => `${p.document} p.${p.page}`);
  const items = [
    ...(pages.length ? [`Read: ${pages.join(", ")}`] : []),
    ...result.approved_answers.map(
      (a) => `Approved answer offered: "${a.question}"${a.active ? "" : " (switched off)"}`,
    ),
    ...result.steps.map((s) => s.summary),
  ];
  return (
    <ul className="mt-1 space-y-0.5 pl-2 text-xs text-slate-500">
      {items.length === 0 ? (
        <li>No document or approved answer was used.</li>
      ) : (
        items.map((text, i) => <li key={i}>• {text}</li>)
      )}
    </ul>
  );
}
