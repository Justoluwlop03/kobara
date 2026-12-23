"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { AlertIcon, ArrowIcon, ChatIcon, RefreshIcon, ShieldIcon, TagIcon } from "@/components/Icons";
import { can, useStaff } from "@/components/StaffContext";
import { api } from "@/lib/api";

type Overview = {
  new_quotes: number;
  open_claims: number;
  claims_over_45_days: number;
  expiring_30_days: number;
  chats_waiting_for_staff: number;
  active_policies: number;
  published_documents: number;
  draft_documents: number;
};

type Card = {
  key: Exclude<keyof Overview, "published_documents" | "draft_documents">;
  label: string;
  hint: string;
  href: string;
  icon: (p: { className?: string }) => React.ReactNode;
  area: Parameters<typeof can>[1];
  warn?: boolean;
};

const CARDS: Card[] = [
  { key: "chats_waiting_for_staff", label: "Chats waiting for staff", hint: "Customers asked for a person", href: "/staff/conversations", icon: ChatIcon, area: "chats" },
  { key: "new_quotes", label: "New leads", hint: "Quotes and call-backs not yet contacted", href: "/staff/quotes", icon: TagIcon, area: "quotes" },
  { key: "open_claims", label: "Open claims", hint: "Submitted, in review or waiting for info", href: "/staff/claims", icon: ShieldIcon, area: "claims" },
  { key: "claims_over_45_days", label: "Claims open 45+ days", hint: "Admitted claims must settle within 60 days of notification", href: "/staff/claims", icon: AlertIcon, area: "claims", warn: true },
  { key: "expiring_30_days", label: "Expiring in 30 days", hint: "Policies due for renewal", href: "/staff/renewals", icon: RefreshIcon, area: "renewals" },
  { key: "active_policies", label: "Active policies", hint: "Currently in force", href: "/staff", icon: ShieldIcon, area: "chats" },
];

function greeting() {
  const h = new Date().getHours();
  return h < 12 ? "Good morning" : h < 17 ? "Good afternoon" : "Good evening";
}

export default function OverviewPage() {
  const staff = useStaff();
  const [data, setData] = useState<Overview | null>(null);
  const [error, setError] = useState(false);
  const [hello, setHello] = useState("Welcome");

  useEffect(() => {
    const t = setTimeout(() => setHello(greeting()), 0); // client clock only, avoids hydration mismatch
    api<Overview>("/staff/overview")
      .then(setData)
      .catch(() => setError(true));
    return () => clearTimeout(t);
  }, []);

  const cards = CARDS.filter((c) => can(staff.role, c.area));

  return (
    <div>
      <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">Overview</p>
      <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-brand">
        {hello}, {staff.name.split(" ")[0]}
      </h1>
      <p className="mt-1 text-slate-500">
        {new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })} · here&apos;s what
        needs attention.
      </p>

      {error && <p className="mt-6 rounded-xl bg-red-50 p-4 text-red-800">Could not load the overview.</p>}

      {data && data.published_documents === 0 && (
        <div role="alert" className="mt-6 rounded-2xl border border-amber-300 bg-amber-50 p-5 text-amber-900">
          <p className="font-semibold">The assistant has no published documents, so it cannot answer questions about your products.</p>
          <p className="mt-1 text-sm">
            {data.draft_documents > 0
              ? `You have ${data.draft_documents} draft document${data.draft_documents === 1 ? "" : "s"}. Drafts are only used on the Test the bot screen. Publish them when the wording is approved and the assistant will use them in real chats.`
              : "Upload your policy wordings, product guides and company information so the assistant can answer from them."}
          </p>
          {staff.role === "admin" && (
            <Link href="/staff/training" className="mt-3 inline-block font-semibold underline">
              Go to Train the bot
            </Link>
          )}
        </div>
      )}

      <div className="mt-8 grid gap-5 sm:grid-cols-2 xl:grid-cols-3">
        {cards.map((c, i) => {
          const value = data?.[c.key];
          const alert = c.warn && typeof value === "number" && value > 0;
          return (
            <Link
              key={c.key}
              href={c.href}
              className={`group relative animate-fade-up overflow-hidden rounded-3xl bg-white p-6 shadow-sm ring-1 transition hover:-translate-y-1 hover:shadow-xl ${
                alert ? "ring-amber-300" : "ring-slate-200/80"
              }`}
              style={{ animationDelay: `${i * 60}ms` }}
            >
              <div
                className={`pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full blur-2xl transition group-hover:scale-125 ${
                  alert ? "bg-amber-300/30" : "bg-accent/10"
                }`}
              />
              <div className="relative flex items-start justify-between">
                <span
                  className={`grid h-12 w-12 place-items-center rounded-2xl ${
                    alert ? "bg-amber-100 text-amber-700" : "bg-brand text-white"
                  }`}
                >
                  <c.icon className="h-6 w-6" />
                </span>
                <ArrowIcon className="h-5 w-5 text-slate-300 transition group-hover:translate-x-1 group-hover:text-accent" />
              </div>
              <p className={`relative mt-5 text-5xl font-extrabold tracking-tight ${alert ? "text-amber-700" : "text-brand"}`}>
                {value ?? <span className="inline-block h-12 w-16 animate-pulse rounded-lg bg-slate-100 align-middle" />}
              </p>
              <p className="relative mt-1 font-semibold text-slate-800">{c.label}</p>
              <p className="relative mt-0.5 text-sm text-slate-500">{c.hint}</p>
            </Link>
          );
        })}
      </div>
    </div>
  );
}
