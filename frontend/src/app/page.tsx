"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { useBrand } from "@/components/BrandProvider";
import { ChatWidget } from "@/components/ChatWidget";
import { HeroChatPreview } from "@/components/HeroChatPreview";
import {
  AlertIcon,
  ArrowIcon,
  CameraIcon,
  ChatIcon,
  CheckIcon,
  ChevronIcon,
  ClockIcon,
  DocIcon,
  LockIcon,
  PhoneIcon,
  RefreshIcon,
  ShieldIcon,
  TagIcon,
  UsersIcon,
} from "@/components/Icons";
import { Logo } from "@/components/Logo";
import { ProductIcon } from "@/components/ProductIcon";
import { Reveal } from "@/components/Reveal";
import { api } from "@/lib/api";
import { fill } from "@/lib/site";
import type { Product } from "@/lib/types";

// Icons stay with their position; all text comes from Staff → Website.
const TRUST_ICONS = [ClockIcon, DocIcon, UsersIcon, ShieldIcon];
const HOW_ICONS = [DocIcon, TagIcon, CameraIcon, RefreshIcon];
const HOW_ASKS = [
  "What does my policy not cover?",
  "I'd like a quote.",
  "I'd like to report a claim.",
  "I want to renew my policy.",
];
const CLAIM_ICONS = [LockIcon, ChatIcon, CameraIcon, ShieldIcon];

export default function Home() {
  const { brand } = useBrand();
  const [products, setProducts] = useState<Product[] | null>(null);
  const [error, setError] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const [scrolled, setScrolled] = useState(false);

  useEffect(() => {
    api<Product[]>("/public/products")
      .then(setProducts)
      .catch(() => setError(true));
  }, []);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 24);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  function openChat(text = "") {
    if (text) setDraft(text);
    setChatOpen(true);
  }

  const name = brand.assistant_name;
  const tel = brand.phone_number.replace(/\s/g, "");
  const c = brand.content;
  const t = (text: string) => fill(text, brand);

  if (!c) {
    return (
      <div className="hero-bg grid min-h-screen place-items-center" aria-busy="true">
        <span className="h-10 w-10 animate-spin rounded-full border-4 border-white/20 border-t-white" aria-label="Loading" />
      </div>
    );
  }

  const nav = [
    { href: "#products", label: "Products", show: c.products.show },
    { href: "#how", label: c.how.eyebrow || "How it works", show: c.how.show },
    { href: "#claims", label: c.claims.eyebrow || "Claims", show: c.claims.show },
    { href: "#faq", label: "FAQ", show: c.faq.show && c.faq.items.length > 0 },
  ].filter((n) => n.show);

  return (
    <div className="flex min-h-screen flex-col">
      {/* ---------------- Navigation ---------------- */}
      <header
        className={`sticky top-0 z-30 transition-all duration-300 ${
          scrolled ? "bg-white/90 shadow-sm backdrop-blur-md" : "bg-brand"
        }`}
      >
        <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-5 py-3.5">
          <Link href="/" aria-label={`${brand.company_name} home`}>
            <Logo light={!scrolled} />
          </Link>
          <nav className="hidden items-center gap-7 md:flex">
            {nav.map((n) => (
              <a
                key={n.href}
                href={n.href}
                className={`text-[15px] font-medium transition ${
                  scrolled ? "text-slate-600 hover:text-brand" : "text-white/80 hover:text-white"
                }`}
              >
                {n.label}
              </a>
            ))}
          </nav>
          <button
            onClick={() => openChat()}
            className={`shrink-0 whitespace-nowrap rounded-full px-4 py-2 text-[15px] font-semibold transition ${
              scrolled ? "bg-brand text-white hover:bg-brand-deep" : "bg-white text-brand hover:bg-white/90"
            }`}
          >
            <span className="sm:hidden">Chat</span>
            <span className="hidden sm:inline">Chat with {name}</span>
          </button>
        </div>
      </header>

      <main className="flex-1">
        {/* ---------------- Hero ---------------- */}
        <section className="hero-bg relative -mt-px overflow-hidden text-white">
          <div className="grid-lines pointer-events-none absolute inset-0" />
          <div className="relative mx-auto grid max-w-6xl items-center gap-14 px-5 pb-20 pt-14 sm:pt-20 lg:grid-cols-[1.05fr_1fr] lg:pb-28">
            <div>
              <p className="inline-flex animate-fade-up items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3.5 py-1.5 text-sm font-medium text-white/90">
                <span className="relative flex h-2 w-2">
                  <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-300 opacity-75" />
                  <span className="relative inline-flex h-2 w-2 rounded-full bg-emerald-400" />
                </span>
                {t(c.hero.badge)}
              </p>
              <h1
                className="mt-6 animate-fade-up text-[2.6rem] font-extrabold leading-[1.05] tracking-tight sm:text-6xl"
                style={{ animationDelay: "80ms" }}
              >
                {t(c.hero.title)} {c.hero.highlight && <span className="text-gradient">{t(c.hero.highlight)}</span>}
              </h1>
              <p
                className="mt-6 max-w-xl animate-fade-up text-lg leading-relaxed text-white/80 sm:text-xl"
                style={{ animationDelay: "160ms" }}
              >
                {t(c.hero.subtitle)}
              </p>
              <div className="mt-9 flex animate-fade-up flex-wrap gap-3" style={{ animationDelay: "240ms" }}>
                <button
                  onClick={() => openChat()}
                  className="group inline-flex items-center gap-2 rounded-2xl bg-accent px-6 py-4 text-lg font-semibold text-white shadow-lg shadow-black/20 transition hover:-translate-y-0.5 hover:brightness-110"
                >
                  <ChatIcon className="h-5 w-5" /> {t(c.hero.primary_button)}
                  <ArrowIcon className="h-5 w-5 transition group-hover:translate-x-1" />
                </button>
                {c.hero.secondary_button && (
                  <button
                    onClick={() => openChat("I'd like to report a claim.")}
                    className="inline-flex items-center gap-2 rounded-2xl border border-white/25 bg-white/5 px-6 py-4 text-lg font-semibold text-white transition hover:bg-white/15"
                  >
                    {t(c.hero.secondary_button)}
                  </button>
                )}
              </div>
              <ul
                className="mt-10 grid animate-fade-up gap-3 text-[15px] text-white/80 sm:grid-cols-2"
                style={{ animationDelay: "320ms" }}
              >
                {c.hero.points.filter(Boolean).map((point, i) => (
                  <li key={i} className="flex items-center gap-2">
                    <span className="grid h-5 w-5 place-items-center rounded-full bg-accent/30 text-accent-bright">
                      <CheckIcon className="h-3.5 w-3.5" />
                    </span>
                    {t(point)}
                  </li>
                ))}
              </ul>
            </div>

            <div className="animate-fade-up" style={{ animationDelay: "200ms" }}>
              <HeroChatPreview />
            </div>
          </div>
          {/* curved bottom edge */}
          <svg viewBox="0 0 1440 60" preserveAspectRatio="none" className="absolute bottom-0 h-10 w-full text-white" aria-hidden>
            <path d="M0 60V20C240 52 480 60 720 44S1200 0 1440 18v42z" fill="currentColor" />
          </svg>
        </section>

        {/* ---------------- Trust strip ---------------- */}
        {c.trust.show && c.trust.items.length > 0 && (
        <section className="mx-auto max-w-6xl px-5">
          <div className="-mt-2 grid gap-4 rounded-3xl border border-slate-200 bg-white p-6 shadow-[0_20px_50px_-30px_rgb(15_42_74/0.35)] sm:grid-cols-2 lg:grid-cols-4">
            {c.trust.items.map((f, i) => {
              const Icon = TRUST_ICONS[i % TRUST_ICONS.length];
              return (
                <Reveal key={i} delay={i * 80} className="flex items-start gap-3.5">
                  <span className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-accent-soft text-accent">
                    <Icon className="h-5.5 w-5.5" />
                  </span>
                  <div>
                    <p className="font-bold text-brand">{t(f.title)}</p>
                    <p className="text-[15px] text-slate-500">{t(f.text)}</p>
                  </div>
                </Reveal>
              );
            })}
          </div>
        </section>
        )}

        {/* ---------------- Products ---------------- */}
        {c.products.show && (
        <section id="products" className="mx-auto max-w-6xl px-5 py-24">
          <Reveal className="max-w-2xl">
            <p className="font-semibold uppercase tracking-[0.14em] text-accent text-sm">{t(c.products.eyebrow)}</p>
            <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-brand sm:text-[2.6rem] sm:leading-tight">
              {t(c.products.title)}
            </h2>
            <p className="mt-4 text-lg text-slate-600">{t(c.products.subtitle)}</p>
          </Reveal>

          {error && (
            <p className="mt-8 rounded-2xl bg-red-50 p-5 text-red-800">
              We couldn&apos;t load our products right now. Please refresh the page
              {brand.phone_number ? ` or call us on ${brand.phone_number}` : ""}.
            </p>
          )}

          <div className="mt-12 grid gap-6 sm:grid-cols-2 lg:grid-cols-3">
            {(products ?? []).map((p, i) => (
              <Reveal key={p.code} delay={(i % 3) * 90} as="article" className={i === 0 ? "lg:row-span-1" : ""}>
                <div className="group relative flex h-full flex-col overflow-hidden rounded-3xl border border-slate-200 bg-white p-7 transition duration-300 hover:-translate-y-1.5 hover:border-transparent hover:shadow-[0_28px_60px_-24px_rgb(15_42_74/0.35)]">
                  <div className="pointer-events-none absolute -right-16 -top-16 h-44 w-44 rounded-full bg-accent/10 blur-2xl transition duration-500 group-hover:scale-150 group-hover:bg-accent/20" />
                  <span className="relative grid h-14 w-14 place-items-center rounded-2xl bg-brand text-white shadow-lg shadow-brand/25 transition duration-300 group-hover:bg-accent">
                    <ProductIcon code={p.code} />
                  </span>
                  <h3 className="relative mt-6 text-xl font-bold text-brand">{p.name}</h3>
                  <p className="relative mt-2 text-slate-600">{p.description}</p>
                  <ul className="relative mt-5 flex-1 space-y-2">
                    {p.points.map((pt) => (
                      <li key={pt} className="flex items-center gap-2 text-[15px] text-slate-700">
                        <CheckIcon className="h-4 w-4 shrink-0 text-accent" /> {pt}
                      </li>
                    ))}
                  </ul>
                  <div className="relative mt-7 flex flex-wrap gap-2">
                    <button
                      onClick={() => openChat(`I'd like a quote for ${p.name}.`)}
                      className="inline-flex items-center gap-1.5 rounded-xl bg-brand px-4 py-2.5 font-semibold text-white transition hover:bg-accent"
                    >
                      Get a quote <ArrowIcon className="h-4 w-4" />
                    </button>
                    <button
                      onClick={() => openChat(`What does ${p.name} cover?`)}
                      className="rounded-xl px-4 py-2.5 font-semibold text-brand transition hover:bg-brand-soft"
                    >
                      Ask a question
                    </button>
                  </div>
                </div>
              </Reveal>
            ))}

            {products && c.help_card.show && (
              <Reveal delay={180} as="article">
                <div className="hero-bg relative flex h-full flex-col justify-between overflow-hidden rounded-3xl p-7 text-white">
                  <div className="grid-lines pointer-events-none absolute inset-0" />
                  <div className="relative">
                    <ChatIcon className="h-9 w-9 text-accent-bright" />
                    <h3 className="mt-5 text-2xl font-bold">{t(c.help_card.title)}</h3>
                    <p className="mt-2 text-white/75">{t(c.help_card.text)}</p>
                  </div>
                  <button
                    onClick={() => openChat("I'm not sure which insurance I need. Can you help?")}
                    className="relative mt-8 inline-flex items-center gap-2 self-start rounded-xl bg-white px-5 py-3 font-semibold text-brand transition hover:bg-accent hover:text-white"
                  >
                    {t(c.help_card.button) || "Help me choose"} <ArrowIcon className="h-4 w-4" />
                  </button>
                </div>
              </Reveal>
            )}

            {products === null &&
              !error &&
              Array.from({ length: 6 }).map((_, i) => (
                <div key={i} className="h-[23rem] animate-pulse rounded-3xl bg-slate-100" aria-hidden />
              ))}
          </div>
        </section>
        )}

        {/* ---------------- What the assistant does ---------------- */}
        {c.how.show && (
        <section id="how" className="bg-brand-soft py-24">
          <div className="mx-auto max-w-6xl px-5">
            <Reveal className="mx-auto max-w-2xl text-center">
              <p className="font-semibold uppercase tracking-[0.14em] text-accent text-sm">{t(c.how.eyebrow)}</p>
              <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-brand sm:text-[2.6rem] sm:leading-tight">
                {t(c.how.title)}
              </h2>
              <p className="mt-4 text-lg text-slate-600">{t(c.how.subtitle)}</p>
            </Reveal>

            <div className="mt-14 grid gap-6 md:grid-cols-2">
              {c.how.items.map((item, i) => ({
                ...item,
                icon: HOW_ICONS[i % HOW_ICONS.length],
                ask: HOW_ASKS[i % HOW_ASKS.length],
              })).map((f, i) => (
                <Reveal key={i} delay={(i % 2) * 100}>
                  <div className="group flex h-full gap-5 rounded-3xl bg-white p-7 shadow-sm ring-1 ring-slate-200/70 transition hover:shadow-xl">
                    <span className="grid h-12 w-12 shrink-0 place-items-center rounded-2xl bg-accent-soft text-accent transition group-hover:bg-accent group-hover:text-white">
                      <f.icon className="h-6 w-6" />
                    </span>
                    <div>
                      <h3 className="text-xl font-bold text-brand">{t(f.title)}</h3>
                      <p className="mt-2 leading-relaxed text-slate-600">{t(f.text)}</p>
                      <button
                        onClick={() => openChat(f.ask)}
                        className="mt-4 inline-flex items-center gap-1.5 font-semibold text-accent hover:gap-2.5"
                      >
                        Try it <ArrowIcon className="h-4 w-4 transition-all" />
                      </button>
                    </div>
                  </div>
                </Reveal>
              ))}
            </div>
          </div>
        </section>
        )}

        {/* ---------------- Claims journey ---------------- */}
        {c.claims.show && (
        <section id="claims" className="mx-auto max-w-6xl px-5 py-24">
          <div className="grid items-start gap-14 lg:grid-cols-[1fr_1.15fr]">
            <Reveal>
              <p className="font-semibold uppercase tracking-[0.14em] text-accent text-sm">{t(c.claims.eyebrow)}</p>
              <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-brand sm:text-[2.6rem] sm:leading-tight">
                {t(c.claims.title)}
              </h2>
              <p className="mt-4 text-lg text-slate-600">{t(c.claims.subtitle)}</p>
              <div className="mt-8 flex items-start gap-4 rounded-2xl border border-red-200 bg-red-50 p-5">
                <AlertIcon className="mt-0.5 h-6 w-6 shrink-0 text-red-600" />
                <div>
                  <p className="font-bold text-red-900">Is anyone hurt or in danger?</p>
                  <p className="mt-1 text-red-800">
                    Get to safety and call <strong>{brand.emergency_number}</strong> first. Report the claim after.
                  </p>
                </div>
              </div>
              <button
                onClick={() => openChat("I'd like to report a claim.")}
                className="mt-8 inline-flex items-center gap-2 rounded-2xl bg-brand px-6 py-4 text-lg font-semibold text-white transition hover:-translate-y-0.5 hover:bg-accent"
              >
                Report a claim <ArrowIcon className="h-5 w-5" />
              </button>
            </Reveal>

            <ol className="relative space-y-5 before:absolute before:left-[1.4rem] before:top-4 before:h-[calc(100%-2rem)] before:w-0.5 before:bg-gradient-to-b before:from-accent before:to-accent/10">
              {c.claims.items.map((item, i) => ({ ...item, icon: CLAIM_ICONS[i % CLAIM_ICONS.length] })).map((s, i) => (
                <Reveal key={i} as="li" delay={i * 110} className="relative flex gap-5">
                  <span className="relative z-10 grid h-11 w-11 shrink-0 place-items-center rounded-full bg-white text-accent shadow-md ring-4 ring-white">
                    <s.icon className="h-5 w-5" />
                  </span>
                  <div className="flex-1 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm">
                    <p className="text-sm font-semibold text-accent">Step {i + 1}</p>
                    <p className="mt-0.5 text-lg font-bold text-brand">{t(s.title)}</p>
                    <p className="mt-1 text-slate-600">{t(s.text)}</p>
                  </div>
                </Reveal>
              ))}
            </ol>
          </div>
        </section>
        )}

        {/* ---------------- FAQ ---------------- */}
        {c.faq.show && c.faq.items.length > 0 && (
        <section id="faq" className="bg-slate-50 py-24">
          <div className="mx-auto max-w-3xl px-5">
            <Reveal className="text-center">
              <p className="font-semibold uppercase tracking-[0.14em] text-accent text-sm">{t(c.faq.eyebrow)}</p>
              <h2 className="mt-3 text-3xl font-extrabold tracking-tight text-brand sm:text-[2.6rem]">{t(c.faq.title)}</h2>
            </Reveal>
            <div className="mt-10 space-y-3">
              {c.faq.items.map((f, i) => (
                <Reveal key={i} delay={i * 60}>
                  <details className="group rounded-2xl border border-slate-200 bg-white px-6 py-1 shadow-sm open:shadow-md">
                    <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-4 text-lg font-semibold text-brand">
                      {t(f.q)}
                      <ChevronIcon className="chevron h-5 w-5 shrink-0 text-slate-400 transition" />
                    </summary>
                    <p className="whitespace-pre-line pb-5 leading-relaxed text-slate-600">{t(f.a)}</p>
                  </details>
                </Reveal>
              ))}
            </div>
          </div>
        </section>
        )}

        {/* ---------------- Final call to action ---------------- */}
        {c.cta.show && (
        <section className="mx-auto max-w-6xl px-5 py-24">
          <Reveal>
            <div className="hero-bg relative overflow-hidden rounded-[2rem] px-7 py-14 text-center text-white sm:px-14">
              <div className="grid-lines pointer-events-none absolute inset-0" />
              <div className="relative">
                <h2 className="mx-auto max-w-2xl text-3xl font-extrabold tracking-tight sm:text-5xl sm:leading-tight">
                  {t(c.cta.title)} {c.cta.highlight && <span className="text-gradient">{t(c.cta.highlight)}</span>}
                </h2>
                <p className="mx-auto mt-4 max-w-xl text-lg text-white/75">{t(c.cta.subtitle)}</p>
                <div className="mt-8 flex flex-wrap justify-center gap-3">
                  <button
                    onClick={() => openChat()}
                    className="inline-flex animate-pulse-ring items-center gap-2 rounded-2xl bg-accent px-7 py-4 text-lg font-semibold text-white transition hover:brightness-110"
                  >
                    <ChatIcon className="h-5 w-5" /> Chat with {name}
                  </button>
                  {brand.phone_number && (
                    <a
                      href={`tel:${tel}`}
                      className="inline-flex items-center gap-2 rounded-2xl border border-white/25 px-7 py-4 text-lg font-semibold transition hover:bg-white/10"
                    >
                      <PhoneIcon className="h-5 w-5" /> {brand.phone_number}
                    </a>
                  )}
                </div>
              </div>
            </div>
          </Reveal>
        </section>
        )}
      </main>

      {/* ---------------- Footer ---------------- */}
      <footer className="bg-brand-deep text-white/70">
        <div className="mx-auto grid max-w-6xl gap-10 px-5 py-14 sm:grid-cols-2 lg:grid-cols-4">
          <div className="lg:col-span-2">
            <Logo light />
            <p className="mt-4 max-w-sm text-[15px] leading-relaxed">{t(c.footer.tagline)}</p>
          </div>
          <div>
            <p className="font-semibold text-white">Products</p>
            <ul className="mt-3 space-y-2 text-[15px]">
              {(products ?? []).map((p) => (
                <li key={p.code}>
                  <button onClick={() => openChat(`Tell me about ${p.name}.`)} className="hover:text-white">
                    {p.name}
                  </button>
                </li>
              ))}
            </ul>
          </div>
          <div>
            <p className="font-semibold text-white">Contact</p>
            <ul className="mt-3 space-y-2 text-[15px]">
              {brand.phone_number && (
                <li>
                  <a href={`tel:${tel}`} className="hover:text-white">
                    {brand.phone_number}
                  </a>
                </li>
              )}
              {brand.email && (
                <li>
                  <a href={`mailto:${brand.email}`} className="hover:text-white">
                    {brand.email}
                  </a>
                </li>
              )}
              {brand.address && <li>{brand.address}</li>}
              {brand.working_hours && <li>{brand.working_hours}</li>}
              <li>Emergency: {brand.emergency_number}</li>
              {(brand.investor_relations_email || brand.investor_relations_phone) && (
                <li className="pt-2">
                  <span className="font-semibold text-white">Investors: </span>
                  {brand.investor_relations_email && (
                    <a href={`mailto:${brand.investor_relations_email}`} className="hover:text-white">
                      {brand.investor_relations_email}
                    </a>
                  )}
                  {brand.investor_relations_email && brand.investor_relations_phone && " · "}
                  {brand.investor_relations_phone}
                </li>
              )}
            </ul>
          </div>
        </div>
        <div className="border-t border-white/10">
          <div className="mx-auto flex max-w-6xl flex-col gap-2 px-5 py-5 text-sm sm:flex-row sm:items-center sm:justify-between">
            <p>
              © {new Date().getFullYear()} {brand.company_name}
            </p>
            <Link href="/staff" className="hover:text-white">
              Staff sign-in
            </Link>
          </div>
        </div>
      </footer>

      <ChatWidget open={chatOpen} setOpen={setChatOpen} draft={draft} setDraft={setDraft} />
    </div>
  );
}
