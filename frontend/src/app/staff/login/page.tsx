"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { useBrand } from "@/components/BrandProvider";
import { CheckIcon, LockIcon } from "@/components/Icons";
import { Logo } from "@/components/Logo";
import { api, ApiError } from "@/lib/api";
import type { Staff } from "@/lib/types";

export default function StaffLogin() {
  const router = useRouter();
  const { brand } = useBrand();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Set when the password was right and the account uses two-step login.
  const [challenge, setChallenge] = useState<string | null>(null);
  const [code, setCode] = useState("");

  function done(s: Staff) {
    router.replace(s.setup_required ? "/staff/account" : "/staff");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (challenge) {
        done(
          await api<Staff>("/staff/login/two-factor", {
            json: { challenge, code },
          }),
        );
        return;
      }
      const r = await api<Staff & { two_factor_required?: boolean; challenge?: string }>("/staff/login", {
        json: { email, password },
      });
      if (r.two_factor_required && r.challenge) {
        setChallenge(r.challenge);
        setPassword("");
      } else done(r);
    } catch (err) {
      if (challenge && err instanceof ApiError && /expired/.test(err.message)) {
        setChallenge(null);
        setCode("");
      }
      setError(err instanceof ApiError ? err.message : "We couldn't reach the server. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="grid min-h-[calc(100vh-2rem)] lg:grid-cols-2">
      {/* Brand panel */}
      <section className="hero-bg relative hidden overflow-hidden p-12 text-white lg:flex lg:flex-col lg:justify-between">
        <div className="grid-lines pointer-events-none absolute inset-0" />
        <Link href="/" className="relative">
          <Logo light />
        </Link>
        <div className="relative max-w-md">
          <h1 className="text-4xl font-extrabold leading-tight tracking-tight">
            Every chat, quote and claim <span className="text-gradient">in one place.</span>
          </h1>
          <ul className="mt-8 space-y-3 text-white/80">
            {[
              `Pick up chats ${brand.assistant_name} hands over`,
              "Follow up quotes and renewals",
              "Review and decide claims",
            ].map((t) => (
              <li key={t} className="flex items-center gap-3">
                <span className="grid h-6 w-6 place-items-center rounded-full bg-accent/30 text-accent-bright">
                  <CheckIcon className="h-4 w-4" />
                </span>
                {t}
              </li>
            ))}
          </ul>
        </div>
        <p className="relative text-sm text-white/50">
          © {new Date().getFullYear()} {brand.company_name}
        </p>
      </section>

      {/* Form */}
      <section className="grid place-items-center bg-slate-50 px-5 py-12">
        <form onSubmit={submit} className="w-full max-w-sm animate-fade-up">
          <div className="lg:hidden">
            <Logo />
          </div>
          <span className="mt-8 grid h-12 w-12 place-items-center rounded-2xl bg-brand text-white shadow-lg shadow-brand/25 lg:mt-0">
            <LockIcon className="h-6 w-6" />
          </span>
          <h2 className="mt-5 text-3xl font-extrabold tracking-tight text-brand">Staff sign-in</h2>
          <p className="mt-1 text-slate-500">Welcome back. Sign in to the {brand.company_name} dashboard.</p>

          {challenge ? (
            <>
              <label className="mt-8 block text-sm font-semibold text-slate-700" htmlFor="code">
                6-digit code from your authenticator app
              </label>
              <input
                id="code"
                inputMode="numeric"
                autoComplete="one-time-code"
                autoFocus
                required
                maxLength={7}
                value={code}
                onChange={(e) => setCode(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 text-center text-2xl tracking-[0.4em] outline-none transition focus:border-accent focus:ring-4 focus:ring-accent/15"
              />
              <p className="mt-2 text-sm text-slate-500">Lost your phone? Ask an admin to reset your two-step login.</p>
            </>
          ) : (
            <>
              <label className="mt-8 block text-sm font-semibold text-slate-700" htmlFor="email">
                Work email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 outline-none transition focus:border-accent focus:ring-4 focus:ring-accent/15"
              />
              <label className="mt-5 block text-sm font-semibold text-slate-700" htmlFor="password">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                className="mt-1.5 w-full rounded-xl border border-slate-300 bg-white px-4 py-3 outline-none transition focus:border-accent focus:ring-4 focus:ring-accent/15"
              />
            </>
          )}
          {error && (
            <p role="alert" className="mt-4 rounded-xl bg-red-50 px-4 py-3 text-red-800 ring-1 ring-red-200">
              {error}
            </p>
          )}
          <button
            disabled={busy}
            className="mt-7 w-full rounded-xl bg-brand py-3.5 font-semibold text-white shadow-lg shadow-brand/20 transition hover:-translate-y-0.5 hover:bg-brand-deep disabled:translate-y-0 disabled:opacity-60"
          >
            {busy ? "Signing in…" : challenge ? "Verify" : "Sign in"}
          </button>
          <Link href="/" className="mt-6 block text-center text-sm font-medium text-slate-500 hover:text-brand">
            ← Back to the website
          </Link>
        </form>
      </section>
    </main>
  );
}
