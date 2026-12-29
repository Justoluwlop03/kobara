"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useState } from "react";

import {
  ChatIcon,
  GearIcon,
  GlobeIcon,
  HomeIcon,
  ListIcon,
  LogoutIcon,
  RefreshIcon,
  ShieldIcon,
  SparkIcon,
  TagIcon,
  UsersIcon,
} from "@/components/Icons";
import { Logo } from "@/components/Logo";
import { can, StaffContext } from "@/components/StaffContext";
import { api, ApiError } from "@/lib/api";
import { ROLE_LABEL, type Staff } from "@/lib/types";

type Area = Parameters<typeof can>[1];

const NAV: { href: string; label: string; icon: (p: { className?: string }) => React.ReactNode; area?: Area }[] = [
  { href: "/staff", label: "Overview", icon: HomeIcon },
  { href: "/staff/conversations", label: "Conversations", icon: ChatIcon, area: "chats" },
  { href: "/staff/chat-users", label: "Chat sign-ups", icon: UsersIcon, area: "admin" },
  { href: "/staff/quotes", label: "Leads & quotes", icon: TagIcon, area: "quotes" },
  { href: "/staff/claims", label: "Claims", icon: ShieldIcon, area: "claims" },
  { href: "/staff/renewals", label: "Renewals", icon: RefreshIcon, area: "renewals" },
  { href: "/staff/training", label: "Train the bot", icon: SparkIcon, area: "admin" },
  { href: "/staff/website", label: "Website", icon: GlobeIcon, area: "admin" },
  { href: "/staff/team", label: "Staff", icon: UsersIcon, area: "admin" },
  { href: "/staff/settings", label: "Settings", icon: GearIcon, area: "admin" },
  { href: "/staff/audit-log", label: "Audit log", icon: ListIcon, area: "admin" },
];

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const [staff, setStaff] = useState<Staff | null>(null);
  const [menuOpen, setMenuOpen] = useState(false);
  const [failed, setFailed] = useState(false);

  // Until a new password (or required two-step login) is set up, only My account is open.
  const setupPending = !!staff?.setup_required;
  useEffect(() => {
    if (setupPending && pathname !== "/staff/account") router.replace("/staff/account");
  }, [setupPending, pathname, router]);

  useEffect(() => {
    api<Staff>("/staff/me")
      .then(setStaff)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/staff/login");
        else setFailed(true);
      });
  }, [router]);

  async function logout() {
    await api("/staff/logout", { method: "POST" }).catch(() => {});
    router.replace("/staff/login");
  }

  if (failed) {
    return <p className="p-8 text-red-800">We couldn&apos;t reach the server. Please refresh the page.</p>;
  }
  if (!staff) {
    return (
      <div className="grid min-h-[60vh] place-items-center">
        <span className="h-10 w-10 animate-spin rounded-full border-4 border-slate-200 border-t-accent" aria-label="Loading" />
      </div>
    );
  }

  const items = setupPending ? [] : NAV.filter((n) => !n.area || can(staff.role, n.area));
  const initials = staff.name
    .split(" ")
    .map((w) => w[0])
    .slice(0, 2)
    .join("");

  return (
    <StaffContext.Provider value={staff}>
      <div className="min-h-[calc(100vh-2rem)] lg:flex">
        <aside className="hero-bg relative text-white lg:sticky lg:top-0 lg:flex lg:h-screen lg:w-72 lg:shrink-0 lg:flex-col">
          <div className="flex items-center justify-between px-5 py-5">
            <Link href="/staff">
              <Logo light />
            </Link>
            <button
              className="rounded-lg p-2 hover:bg-white/10 lg:hidden"
              onClick={() => setMenuOpen((o) => !o)}
              aria-expanded={menuOpen}
              aria-label="Menu"
            >
              <svg viewBox="0 0 24 24" className="h-6 w-6" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
                <path d="M4 7h16M4 12h16M4 17h16" />
              </svg>
            </button>
          </div>

          <div className={`${menuOpen ? "flex" : "hidden"} flex-1 flex-col px-3 pb-4 lg:flex`}>
            <p className="px-3 pb-2 pt-2 text-xs font-semibold uppercase tracking-[0.14em] text-white/40">Workspace</p>
            <nav className="space-y-1">
              {items.map((n) => {
                const active = n.href === "/staff" ? pathname === "/staff" : pathname.startsWith(n.href);
                return (
                  <Link
                    key={n.href}
                    href={n.href}
                    onClick={() => setMenuOpen(false)}
                    className={`group flex items-center gap-3 rounded-xl px-3 py-2.5 font-medium transition ${
                      active ? "bg-white text-brand shadow-lg shadow-black/10" : "text-white/75 hover:bg-white/10 hover:text-white"
                    }`}
                  >
                    <n.icon className={`h-5 w-5 ${active ? "text-accent" : "text-white/60 group-hover:text-white"}`} />
                    {n.label}
                  </Link>
                );
              })}
            </nav>

            <div className="glass mt-auto flex items-center gap-3 rounded-2xl p-3">
              <span className="grid h-10 w-10 shrink-0 place-items-center rounded-full bg-accent font-bold">{initials}</span>
              <Link href="/staff/account" onClick={() => setMenuOpen(false)} className="min-w-0 flex-1 rounded-lg hover:bg-white/5" title="My account">
                <p className="truncate font-semibold">{staff.name}</p>
                <p className="truncate text-sm text-white/60">{ROLE_LABEL[staff.role]} · My account</p>
              </Link>
              <button onClick={logout} className="rounded-lg p-2 text-white/70 transition hover:bg-white/10 hover:text-white" aria-label="Sign out" title="Sign out">
                <LogoutIcon className="h-5 w-5" />
              </button>
            </div>
          </div>
        </aside>
        <main className="min-w-0 flex-1 bg-slate-50 p-5 sm:p-8 lg:p-10">
          <div className="mx-auto max-w-7xl animate-fade-up">
            {setupPending && pathname !== "/staff/account" ? null : children}
          </div>
        </main>
      </div>
    </StaffContext.Provider>
  );
}
