"use client";

import { useCallback, useEffect, useState } from "react";

import { useStaff } from "@/components/StaffContext";
import { api, ApiError } from "@/lib/api";
import { ROLE_LABEL, type StaffRole } from "@/lib/types";

type Member = {
  id: number;
  name: string;
  email: string;
  role: StaffRole;
  is_active: boolean;
  two_factor_enabled: boolean;
  must_change_password: boolean;
  last_login_at: string | null;
  demo: boolean;
};

type List = { staff: Member[]; two_factor_required: boolean; active_demo_accounts: number };

const ROLES: { key: StaffRole; text: string }[] = [
  { key: "agent", text: "Chats, leads & quotes, renewals" },
  { key: "claims_officer", text: "Chats and claims" },
  { key: "admin", text: "Everything, including staff, prices, website and the bot" },
];

function msgOf(e: unknown) {
  return e instanceof ApiError ? e.message : "That didn't work. Please try again.";
}

export default function TeamPage() {
  const me = useStaff();
  const [data, setData] = useState<List | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // A temporary password is shown once, right after it is made.
  const [temp, setTemp] = useState<{ name: string; email: string; password: string } | null>(null);
  const [form, setForm] = useState({ name: "", email: "", role: "agent" as StaffRole });

  const load = useCallback(
    () =>
      api<List>("/staff/users")
        .then(setData)
        .catch((e) => setError(msgOf(e))),
    [],
  );
  useEffect(() => {
    void load();
  }, [load]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
      await load();
    } catch (e) {
      setError(msgOf(e));
    } finally {
      setBusy(false);
    }
  }

  const add = (e: React.FormEvent) => {
    e.preventDefault();
    void run(async () => {
      const r = await api<{ staff: Member; temporary_password: string }>("/staff/users", { json: form });
      setTemp({ name: r.staff.name, email: r.staff.email, password: r.temporary_password });
      setForm({ name: "", email: "", role: "agent" });
    });
  };

  const patch = (m: Member, body: Partial<Pick<Member, "role" | "is_active">>) =>
    run(async () => {
      await api(`/staff/users/${m.id}`, { method: "PATCH", json: body });
    });

  const resetPassword = (m: Member) =>
    window.confirm(`Give ${m.name} a new temporary password? Their current password stops working.`) &&
    run(async () => {
      const r = await api<{ temporary_password: string }>(`/staff/users/${m.id}/reset-password`, { method: "POST" });
      setTemp({ name: m.name, email: m.email, password: r.temporary_password });
    });

  const resetTwoFactor = (m: Member) =>
    window.confirm(`Reset two-step login for ${m.name}? Do this only if they lost their phone.`) &&
    run(async () => {
      await api(`/staff/users/${m.id}/reset-two-factor`, { method: "POST" });
    });

  const setPolicy = (required: boolean) =>
    run(async () => {
      await api("/staff/users/policy", { method: "PUT", json: { two_factor_required: required } });
    });

  if (!data) return <p className="text-slate-500">{error ?? "Loading…"}</p>;

  return (
    <div>
      <h1 className="text-2xl font-bold text-brand">Staff</h1>
      <p className="mt-1 text-slate-600">
        Add the people who use this dashboard and choose what each one can do. Switching an account off signs that
        person out at once; their past work stays in the audit log.
      </p>

      {data.active_demo_accounts > 0 && (
        <p className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-red-900 ring-1 ring-red-200">
          <strong>{data.active_demo_accounts} sample account(s) (@kobara.demo) are still switched on</strong> with the
          sample password that anyone can find. Add your real staff, then switch the sample accounts off before you go
          live.
        </p>
      )}

      {temp && (
        <div role="status" className="mt-5 rounded-xl bg-emerald-50 px-4 py-3 text-emerald-900 ring-1 ring-emerald-200">
          <p>
            Temporary password for <strong>{temp.name}</strong> ({temp.email}):
          </p>
          <p className="mt-1 select-all font-mono text-xl tracking-wide">{temp.password}</p>
          <p className="mt-1 text-sm">
            Give it to them in person or by phone, not in a group chat. It is shown only now. They choose their own
            password when they first sign in.
          </p>
          <div className="mt-2 flex gap-3 text-sm">
            <button
              onClick={() => void navigator.clipboard?.writeText(temp.password)}
              className="font-semibold underline"
            >
              Copy
            </button>
            <button onClick={() => setTemp(null)} className="underline">
              Done
            </button>
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-5 rounded-xl bg-red-50 px-4 py-3 text-red-800 ring-1 ring-red-200">
          {error}
        </p>
      )}

      <div className="mt-6 overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-slate-200 bg-slate-50 text-slate-500">
            <tr>
              <th className="px-4 py-2.5 font-medium">Person</th>
              <th className="px-4 py-2.5 font-medium">Role</th>
              <th className="px-4 py-2.5 font-medium">Sign-in</th>
              <th className="px-4 py-2.5 font-medium">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {data.staff.map((m) => {
              const self = m.id === me.id;
              return (
                <tr key={m.id} className={m.is_active ? "" : "bg-slate-50 text-slate-400"}>
                  <td className="px-4 py-3">
                    <p className="font-semibold text-slate-800">
                      {m.name} {self && <span className="text-xs font-normal text-slate-500">(you)</span>}
                    </p>
                    <p className="text-slate-500">{m.email}</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {!m.is_active && <Tag className="bg-slate-200 text-slate-700">Switched off</Tag>}
                      {m.demo && m.is_active && <Tag className="bg-red-100 text-red-800">Sample account</Tag>}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    <select
                      value={m.role}
                      disabled={busy || self || !m.is_active}
                      onChange={(e) => void patch(m, { role: e.target.value as StaffRole })}
                      aria-label={`Role of ${m.name}`}
                      className="rounded-lg border border-slate-300 bg-white px-2 py-1"
                    >
                      {ROLES.map((r) => (
                        <option key={r.key} value={r.key}>
                          {ROLE_LABEL[r.key]}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td className="px-4 py-3">
                    <p>
                      {m.last_login_at ? `Last ${new Date(m.last_login_at).toLocaleDateString()}` : "Never signed in"}
                    </p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      {m.two_factor_enabled ? (
                        <Tag className="bg-emerald-100 text-emerald-800">Two-step on</Tag>
                      ) : (
                        <Tag className="bg-amber-100 text-amber-800">Two-step off</Tag>
                      )}
                      {m.must_change_password && <Tag className="bg-sky-100 text-sky-800">Temporary password</Tag>}
                    </div>
                  </td>
                  <td className="px-4 py-3">
                    {self ? (
                      <span className="text-slate-400">Use My account</span>
                    ) : (
                      <div className="flex flex-wrap gap-x-3 gap-y-1">
                        {m.is_active && (
                          <>
                            <Action onClick={() => void resetPassword(m)} disabled={busy}>
                              Reset password
                            </Action>
                            {m.two_factor_enabled && (
                              <Action onClick={() => void resetTwoFactor(m)} disabled={busy}>
                                Reset two-step
                              </Action>
                            )}
                          </>
                        )}
                        <Action
                          danger={m.is_active}
                          disabled={busy}
                          onClick={() =>
                            (!m.is_active ||
                              window.confirm(`Switch off ${m.name}'s account? They are signed out at once.`)) &&
                            void patch(m, { is_active: !m.is_active })
                          }
                        >
                          {m.is_active ? "Switch off" : "Switch on"}
                        </Action>
                      </div>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>

      <div className="mt-6 grid gap-5 lg:grid-cols-2">
        <form onSubmit={add} className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-brand">Add a staff member</h2>
          <label className="mt-3 block text-sm font-semibold text-slate-700">
            Full name
            <input
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
            />
          </label>
          <label className="mt-3 block text-sm font-semibold text-slate-700">
            Work email
            <input
              type="email"
              value={form.email}
              onChange={(e) => setForm({ ...form, email: e.target.value })}
              className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2"
            />
          </label>
          <fieldset className="mt-3">
            <legend className="text-sm font-semibold text-slate-700">Role</legend>
            {ROLES.map((r) => (
              <label key={r.key} className="mt-1.5 flex items-start gap-2 text-sm">
                <input
                  type="radio"
                  name="role"
                  className="mt-1"
                  checked={form.role === r.key}
                  onChange={() => setForm({ ...form, role: r.key })}
                />
                <span>
                  <strong>{ROLE_LABEL[r.key]}</strong> <span className="text-slate-500">: {r.text}</span>
                </span>
              </label>
            ))}
          </fieldset>
          <button
            disabled={busy || form.name.trim().length < 2 || !form.email.includes("@")}
            className="mt-4 rounded-xl bg-accent px-4 py-2 font-semibold text-white disabled:opacity-50"
          >
            Add and make a temporary password
          </button>
        </form>

        <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-lg font-semibold text-brand">Two-step login for everyone</h2>
          <p className="mt-1 text-sm text-slate-600">
            When this is on, every staff member must set up an authenticator app before they can use the dashboard.
            Recommended, because the dashboard shows customers&apos; personal details.
          </p>
          <label className="mt-4 flex items-center gap-3">
            <input
              type="checkbox"
              className="h-5 w-5"
              checked={data.two_factor_required}
              disabled={busy}
              onChange={(e) => void setPolicy(e.target.checked)}
            />
            <span className="font-semibold text-slate-800">Require two-step login</span>
          </label>
          {!me.two_factor_enabled && !data.two_factor_required && (
            <p className="mt-2 text-sm text-slate-500">Turn it on for your own account first, in My account.</p>
          )}
        </section>
      </div>
    </div>
  );
}

function Tag({ children, className }: { children: React.ReactNode; className: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${className}`}>{children}</span>;
}

function Action({
  children,
  onClick,
  disabled,
  danger,
}: {
  children: React.ReactNode;
  onClick: () => void;
  disabled?: boolean;
  danger?: boolean;
}) {
  return (
    <button
      onClick={onClick}
      disabled={disabled}
      className={`font-medium underline-offset-2 hover:underline disabled:opacity-50 ${danger ? "text-red-700" : "text-brand"}`}
    >
      {children}
    </button>
  );
}
