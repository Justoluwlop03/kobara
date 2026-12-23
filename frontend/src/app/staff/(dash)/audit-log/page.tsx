"use client";

import { useEffect, useState } from "react";

import { api } from "@/lib/api";

type Entry = {
  id: number;
  created_at: string;
  actor_type: string;
  actor: string | null;
  action: string;
  entity_type: string | null;
  entity_id: string | null;
  details: Record<string, unknown> | null;
  ip_address: string | null;
};

export default function AuditLogPage() {
  const [rows, setRows] = useState<Entry[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api<Entry[]>("/staff/audit-log?limit=200")
      .then(setRows)
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div>
      <h1 className="text-2xl font-bold text-brand">Audit log</h1>
      <p className="mt-1 text-slate-600">Every staff action and every AI tool call. One-time codes are never recorded.</p>
      {error && <p className="mt-6 text-red-800">{error}</p>}
      <div className="mt-6 overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full min-w-[720px] text-left text-sm">
          <thead className="bg-slate-100 text-slate-600">
            <tr>
              <th className="px-4 py-3 font-semibold">When</th>
              <th className="px-4 py-3 font-semibold">Who</th>
              <th className="px-4 py-3 font-semibold">Action</th>
              <th className="px-4 py-3 font-semibold">Item</th>
              <th className="px-4 py-3 font-semibold">Details</th>
            </tr>
          </thead>
          <tbody>
            {rows?.map((r) => (
              <tr key={r.id} className="border-t border-slate-100 align-top">
                <td className="whitespace-nowrap px-4 py-3 text-slate-600">{new Date(r.created_at).toLocaleString()}</td>
                <td className="px-4 py-3">
                  <span className="font-medium">{r.actor ?? "-"}</span>
                  <span className="ml-1 text-slate-500">({r.actor_type})</span>
                </td>
                <td className="px-4 py-3 font-mono text-[13px]">{r.action}</td>
                <td className="px-4 py-3">{r.entity_type ? `${r.entity_type} ${r.entity_id ?? ""}` : "-"}</td>
                <td className="max-w-xs break-words px-4 py-3 font-mono text-[12px] text-slate-600">
                  {r.details ? JSON.stringify(r.details) : ""}
                </td>
              </tr>
            ))}
            {rows?.length === 0 && (
              <tr>
                <td colSpan={5} className="px-4 py-6 text-center text-slate-500">
                  Nothing recorded yet.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
