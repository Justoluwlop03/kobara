"use client";

import Link from "next/link";
import { useState } from "react";

import AIKeysPanel from "@/components/AIKeysPanel";
import PaymentDetailsPanel from "@/components/PaymentDetailsPanel";
import { useBrand } from "@/components/BrandProvider";
import { api } from "@/lib/api";

export default function SettingsPage() {
  const { brand } = useBrand();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  async function reset() {
    if (!window.confirm("Reset all customers, policies, claims, quotes and chats to the original sample data?")) return;
    setBusy(true);
    setMessage(null);
    try {
      await api("/staff/demo/reset", { method: "POST" });
      setMessage({ ok: true, text: "Demo data has been reset." });
    } catch (e) {
      setMessage({ ok: false, text: (e as Error).message });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-bold text-brand">Settings</h1>

      <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="text-lg font-semibold text-brand">Branding and website</h2>
        <p className="mt-1 text-slate-600">
          {brand.company_name}, assistant {brand.assistant_name}. Change the name, logo, colours, contact details, chat
          welcome and all home-page text on the Website page.
        </p>
        <Link href="/staff/website" className="mt-4 inline-block rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white hover:bg-brand-deep">
          Edit the website
        </Link>
      </section>

      <AIKeysPanel />

      <PaymentDetailsPanel />

      {brand.demo_mode && (
        <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-brand">Demo data</h2>
          <p className="mt-1 text-slate-600">
            Replace all customers, policies, claims, quotes, prices and chats with made-up sample data. Staff
            accounts, branding, AI keys, everything the bot was trained with, and the audit log are kept.
          </p>
          <button
            onClick={reset}
            disabled={busy}
            className="mt-4 rounded-xl border-2 border-red-700 px-4 py-2.5 font-semibold text-red-700 transition hover:bg-red-700 hover:text-white disabled:opacity-60"
          >
            {busy ? "Resetting…" : "Reset demo data"}
          </button>
          {message && (
            <p role="status" className={`mt-3 ${message.ok ? "text-accent" : "text-red-800"}`}>
              {message.text}
            </p>
          )}
        </section>
      )}
    </div>
  );
}
