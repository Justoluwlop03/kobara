"use client";

import { useEffect, useState } from "react";

import { useStaff } from "@/components/StaffContext";
import { api, ApiError } from "@/lib/api";
import { ROLE_LABEL } from "@/lib/types";

type Account = {
  two_factor_enabled: boolean;
  two_factor_required: boolean;
  must_change_password: boolean;
  setup_required: "password" | "two_factor" | null;
  last_login_at: string | null;
  password_changed_at: string | null;
};

type Setup = { secret: string; uri: string; qr_svg: string };

const input =
  "mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2 outline-none focus:border-accent focus:ring-4 focus:ring-accent/15";

function msgOf(e: unknown) {
  return e instanceof ApiError ? e.message : "That didn't work. Please try again.";
}

export default function AccountPage() {
  const staff = useStaff();
  const [acct, setAcct] = useState<Account | null>(null);

  const load = () =>
    api<Account>("/staff/account")
      .then(setAcct)
      .catch(() => {});
  useEffect(() => {
    void load();
  }, []);

  if (!acct) return <p className="text-slate-500">Loading…</p>;

  return (
    <div className="max-w-2xl">
      <h1 className="text-2xl font-bold text-brand">My account</h1>
      <p className="mt-1 text-slate-600">
        {staff.name} · {staff.email} · {ROLE_LABEL[staff.role]}
      </p>

      {acct.setup_required === "password" && (
        <p className="mt-5 rounded-xl bg-amber-50 px-4 py-3 text-amber-900 ring-1 ring-amber-200">
          Welcome! You signed in with a temporary password. Choose your own password to open the dashboard.
        </p>
      )}
      {acct.setup_required === "two_factor" && (
        <p className="mt-5 rounded-xl bg-amber-50 px-4 py-3 text-amber-900 ring-1 ring-amber-200">
          Your company requires two-step login. Set it up below to open the dashboard.
        </p>
      )}

      <PasswordCard acct={acct} />
      {acct.setup_required !== "password" && <TwoFactorCard acct={acct} reload={load} />}
    </div>
  );
}

function PasswordCard({ acct }: { acct: Account }) {
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [again, setAgain] = useState("");
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setMsg(null);
    if (next !== again) return setMsg({ ok: false, text: "The two new passwords don't match." });
    setBusy(true);
    try {
      await api("/staff/account/password", { json: { current_password: current, new_password: next } });
      if (acct.setup_required) {
        // Reload so the dashboard opens with the updated account.
        // Full reload on purpose: the dashboard must load the account afresh once setup is done.
        window.location.assign(acct.two_factor_required && !acct.two_factor_enabled ? "/staff/account" : "/staff");
        return;
      }
      setCurrent("");
      setNext("");
      setAgain("");
      setMsg({ ok: true, text: "Password changed. Other browsers signed in as you have been signed out." });
    } catch (err) {
      setMsg({ ok: false, text: msgOf(err) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-brand">Password</h2>
      {acct.password_changed_at && (
        <p className="text-sm text-slate-500">Last changed {new Date(acct.password_changed_at).toLocaleDateString()}</p>
      )}
      <label className="mt-4 block text-sm font-semibold text-slate-700">
        {acct.must_change_password ? "Temporary password" : "Current password"}
        <input
          type="password"
          autoComplete="current-password"
          value={current}
          onChange={(e) => setCurrent(e.target.value)}
          className={input}
        />
      </label>
      <label className="mt-3 block text-sm font-semibold text-slate-700">
        New password
        <input
          type="password"
          autoComplete="new-password"
          value={next}
          onChange={(e) => setNext(e.target.value)}
          className={input}
        />
      </label>
      <label className="mt-3 block text-sm font-semibold text-slate-700">
        New password again
        <input
          type="password"
          autoComplete="new-password"
          value={again}
          onChange={(e) => setAgain(e.target.value)}
          className={input}
        />
      </label>
      <p className="mt-2 text-sm text-slate-500">
        At least 10 characters. A few random words with a number is easy to remember and hard to guess.
      </p>
      {msg && (
        <p
          role="alert"
          className={`mt-3 rounded-lg px-3 py-2 text-sm ${msg.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
        >
          {msg.text}
        </p>
      )}
      <button
        disabled={busy || !current || !next}
        className="mt-4 rounded-xl bg-brand px-4 py-2 font-semibold text-white disabled:opacity-50"
      >
        {busy ? "Saving…" : "Change password"}
      </button>
    </form>
  );
}

function TwoFactorCard({ acct, reload }: { acct: Account; reload: () => Promise<void> }) {
  const [password, setPassword] = useState("");
  const [code, setCode] = useState("");
  const [setup, setSetup] = useState<Setup | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setMsg(null);
    try {
      await fn();
    } catch (err) {
      setMsg({ ok: false, text: msgOf(err) });
    } finally {
      setBusy(false);
    }
  }

  const start = () =>
    run(async () => {
      setSetup(await api<Setup>("/staff/account/two-factor/start", { json: { password } }));
      setPassword("");
    });

  const confirm = () =>
    run(async () => {
      await api("/staff/account/two-factor/confirm", { json: { code } });
      setSetup(null);
      setCode("");
      if (acct.setup_required) {
        // Full reload on purpose: the dashboard must load the account afresh once setup is done.
        // eslint-disable-next-line @next/next/no-location-assign-relative-destination
        window.location.assign("/staff");
        return;
      }
      await reload();
      setMsg({ ok: true, text: "Two-step login is on. You'll need a code from the app each time you sign in." });
    });

  const disable = () =>
    run(async () => {
      await api("/staff/account/two-factor/disable", { json: { password, code } });
      setPassword("");
      setCode("");
      await reload();
      setMsg({ ok: true, text: "Two-step login is off." });
    });

  return (
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
      <div className="flex items-center justify-between gap-2">
        <h2 className="text-lg font-semibold text-brand">Two-step login</h2>
        <span
          className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
            acct.two_factor_enabled ? "bg-emerald-100 text-emerald-800" : "bg-slate-100 text-slate-700"
          }`}
        >
          {acct.two_factor_enabled ? "On" : "Off"}
        </span>
      </div>
      <p className="mt-1 text-sm text-slate-600">
        After your password, you also enter a 6-digit code from an authenticator app on your phone (Google
        Authenticator, Microsoft Authenticator or similar). A stolen password alone is then not enough.
      </p>

      {!acct.two_factor_enabled && !setup && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void start();
          }}
          className="mt-4"
        >
          <label className="block text-sm font-semibold text-slate-700">
            Your password, to start
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={input}
            />
          </label>
          <button
            disabled={busy || !password}
            className="mt-3 rounded-xl bg-accent px-4 py-2 font-semibold text-white disabled:opacity-50"
          >
            Set up two-step login
          </button>
        </form>
      )}

      {setup && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void confirm();
          }}
          className="mt-4"
        >
          <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-700">
            <li>Open your authenticator app and add an account.</li>
            <li>Scan this QR code, or type the key below.</li>
            <li>Enter the 6-digit code the app shows.</li>
          </ol>
          <div className="mt-3 flex flex-wrap items-center gap-4">
            {/* The SVG is generated by our own server from the secret: no outside content. */}
            <div
              className="h-48 w-48 rounded-xl bg-white p-1 ring-1 ring-slate-200 [&>svg]:h-full [&>svg]:w-full"
              dangerouslySetInnerHTML={{ __html: setup.qr_svg }}
            />
            <div className="text-sm">
              <p className="text-slate-500">Key</p>
              <p className="select-all font-mono text-base text-slate-800">{setup.secret}</p>
            </div>
          </div>
          <label className="mt-4 block text-sm font-semibold text-slate-700">
            Code from the app
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={7}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className={`${input} max-w-40 text-center tracking-[0.3em]`}
            />
          </label>
          <div className="mt-3 flex gap-2">
            <button
              disabled={busy || code.replace(/\D/g, "").length !== 6}
              className="rounded-xl bg-accent px-4 py-2 font-semibold text-white disabled:opacity-50"
            >
              Turn on
            </button>
            <button
              type="button"
              onClick={() => setSetup(null)}
              className="rounded-xl px-4 py-2 text-slate-600 hover:bg-slate-100"
            >
              Cancel
            </button>
          </div>
        </form>
      )}

      {acct.two_factor_enabled && !acct.two_factor_required && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void disable();
          }}
          className="mt-4 grid gap-3 sm:grid-cols-2"
        >
          <label className="block text-sm font-semibold text-slate-700">
            Password
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className={input}
            />
          </label>
          <label className="block text-sm font-semibold text-slate-700">
            Code from the app
            <input
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={7}
              value={code}
              onChange={(e) => setCode(e.target.value)}
              className={input}
            />
          </label>
          <div>
            <button
              disabled={busy || !password || !code}
              className="rounded-xl border-2 border-red-300 px-4 py-1.5 font-semibold text-red-700 disabled:opacity-50"
            >
              Turn off two-step login
            </button>
          </div>
        </form>
      )}
      {acct.two_factor_enabled && acct.two_factor_required && (
        <p className="mt-3 text-sm text-slate-500">
          Your company requires two-step login. New phone? Ask an admin to reset it, then set it up again.
        </p>
      )}

      {msg && (
        <p
          role="alert"
          className={`mt-3 rounded-lg px-3 py-2 text-sm ${msg.ok ? "bg-emerald-50 text-emerald-800" : "bg-red-50 text-red-800"}`}
        >
          {msg.text}
        </p>
      )}
    </section>
  );
}
