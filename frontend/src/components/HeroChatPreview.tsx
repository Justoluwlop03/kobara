"use client";

import { useEffect, useState } from "react";

import { useBrand } from "@/components/BrandProvider";
import { CheckIcon, DocIcon, UsersIcon } from "@/components/Icons";

// Example only. Shows how the assistant behaves without stating any policy facts.
const STEPS = [
  { who: "customer", text: "Does my motor policy cover flood damage?" },
  { who: "typing" },
  {
    who: "ai",
    text: "Let me check our motor policy for you. I'll tell you exactly what it says, and the document and page it's on.",
  },
  { who: "ai", text: "If our documents don't say, I'll tell you and connect you to our team. No guessing." },
] as const;

const DELAYS = [900, 1300, 1600, 1800, 4200]; // ms before each step, last = pause before replay

/** Decorative, looping example conversation for the hero. Hidden from screen readers. */
export function HeroChatPreview() {
  const { brand } = useBrand();
  const [shown, setShown] = useState(0);

  useEffect(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t = setTimeout(
      () => setShown((n) => (reduce ? STEPS.length : n >= STEPS.length ? 0 : n + 1)),
      reduce ? 0 : DELAYS[shown] ?? 1500,
    );
    return () => clearTimeout(t);
  }, [shown]);

  const visible = STEPS.slice(0, shown).filter((s, i) => s.who !== "typing" || i === shown - 1);

  return (
    <div className="hero-preview-stage relative mx-auto w-full max-w-md" aria-hidden>
      <div className="pointer-events-none absolute inset-x-8 top-8 h-4/5 rounded-[2rem] bg-accent/25 blur-3xl" />
      {/* floating accents */}
      <div className="absolute -left-8 -top-5 z-20 hidden animate-float items-center gap-2 rounded-xl bg-brand-deep px-3.5 py-2.5 text-sm font-semibold text-white shadow-2xl shadow-black/40 ring-1 ring-white/15 sm:flex">
        <DocIcon className="h-4 w-4 text-accent-bright" /> Answers cite our documents
      </div>
      <div
        className="absolute -bottom-6 -right-6 z-20 hidden animate-float items-center gap-2 rounded-xl bg-accent px-3.5 py-2.5 text-sm font-semibold text-white shadow-2xl shadow-black/40 ring-1 ring-white/20 sm:flex"
        style={{ animationDelay: "-3.5s" }}
      >
        <UsersIcon className="h-4 w-4" /> A real person can join any time
      </div>

      <div className="hero-preview-card relative overflow-hidden rounded-[1.75rem] bg-white shadow-[0_45px_90px_-28px_rgb(0_0_0/0.72)] ring-1 ring-white/30">
        <div className="flex items-center gap-3 bg-brand px-5 py-4 text-white">
          <span className="relative grid h-10 w-10 place-items-center rounded-full bg-accent font-bold">
            {brand.assistant_name.charAt(0)}
            <span className="absolute -bottom-0.5 -right-0.5 h-3 w-3 rounded-full border-2 border-brand bg-emerald-400" />
          </span>
          <div>
            <p className="font-semibold leading-tight">{brand.assistant_name}</p>
            <p className="text-xs text-white/70">AI assistant · replies instantly</p>
          </div>
          <span className="ml-auto rounded-full bg-white/10 px-2.5 py-1 text-[11px] font-medium uppercase tracking-wide text-white/80">
            Example
          </span>
        </div>

        <div className="flex h-[330px] flex-col justify-end gap-3 bg-slate-50 p-5">
          {visible.map((s, i) =>
            s.who === "typing" ? (
              <div key={`t${i}`} className="flex w-16 animate-pop gap-1 rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm">
                {[0, 150, 300].map((d) => (
                  <span key={d} className="h-2 w-2 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: `${d}ms` }} />
                ))}
              </div>
            ) : s.who === "customer" ? (
              <p key={i} className="max-w-[80%] animate-pop self-end rounded-2xl rounded-tr-sm bg-brand px-4 py-2.5 text-[15px] text-white">
                {s.text}
              </p>
            ) : (
              <p key={i} className="max-w-[88%] animate-pop rounded-2xl rounded-tl-sm bg-white px-4 py-2.5 text-[15px] text-slate-700 shadow-sm">
                {s.text}
              </p>
            ),
          )}
        </div>

        <div className="flex items-center gap-2 border-t border-slate-100 px-5 py-3.5 text-sm text-slate-400">
          <CheckIcon className="h-4 w-4 text-accent" /> Checked against the approved policy document
        </div>
      </div>
    </div>
  );
}
