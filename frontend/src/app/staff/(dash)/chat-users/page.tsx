"use client";

import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";

type Signup = { id: number; full_name: string; email: string | null; phone: string | null; created_at: string; chat_status: string };

export default function ChatUsersPage() {
  const [users, setUsers] = useState<Signup[] | null>(null);
  const [query, setQuery] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const timer = setTimeout(() => {
      const params = new URLSearchParams();
      if (query.trim()) params.set("q", query.trim());
      api<Signup[]>(`/staff/conversations/signups${params.size ? `?${params}` : ""}`)
        .then(setUsers)
        .catch((e: unknown) => setError(e instanceof ApiError ? e.message : "Could not load chat sign-ups."));
    }, 150);
    return () => clearTimeout(timer);
  }, [query]);

  return <div>
    <p className="text-sm font-semibold uppercase tracking-[0.14em] text-accent">Admin</p>
    <h1 className="mt-1 text-3xl font-extrabold tracking-tight text-brand">Chat sign-ups</h1>
    <p className="mt-1 text-slate-600">Contact details visitors submitted before starting a chat.</p>
    {error && <p role="alert" className="mt-4 rounded-xl bg-red-50 p-3 text-red-800">{error}</p>}
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3"><h2 className="font-semibold text-brand">All chat sign-ups <span className="font-normal text-slate-500">({users?.length ?? 0})</span></h2>
        <input value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Search name, email or phone" aria-label="Search chat sign-ups" className="w-full rounded-xl border border-slate-300 px-3 py-2 text-sm sm:max-w-sm" />
      </div>
      <div className="mt-4 overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 text-xs uppercase tracking-wide text-slate-500"><tr><th className="py-2 pr-4">Full name</th><th className="py-2 pr-4">Email</th><th className="py-2 pr-4">Phone number</th><th className="py-2 pr-4">Signed up</th><th className="py-2">Chat</th></tr></thead>
          <tbody className="divide-y divide-slate-100">{users?.map((u) => <tr key={u.id}><td className="py-3 pr-4 font-semibold text-slate-800">{u.full_name}</td><td className="py-3 pr-4">{u.email || "—"}</td><td className="py-3 pr-4">{u.phone || "—"}</td><td className="whitespace-nowrap py-3 pr-4">{new Date(u.created_at).toLocaleString()}</td><td className="py-3 capitalize">{u.chat_status}</td></tr>)}</tbody>
        </table>
        {users === null && !error && <p className="py-8 text-center text-sm text-slate-500">Loading sign-ups…</p>}
        {users?.length === 0 && <p className="py-8 text-center text-sm text-slate-500">No chat sign-ups found.</p>}
      </div>
    </section>
  </div>;
}
