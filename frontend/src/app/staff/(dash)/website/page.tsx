"use client";

// Admin editor for the public website: brand, contact details, chat welcome,
// every block of home-page text, and the product cards.

import { useEffect, useMemo, useRef, useState } from "react";

import { useBrand } from "@/components/BrandProvider";
import { btn, card, input, Notice, primaryBtn } from "@/components/training/shared";
import { api } from "@/lib/api";
import type { SiteContent, TitleText } from "@/lib/types";

type Settings = {
  company_name: string;
  assistant_name: string;
  logo_url: string;
  primary_color: string;
  accent_color: string;
  phone_number: string;
  email: string;
  address: string;
  working_hours: string;
  emergency_number: string;
  welcome_message: string;
  investor_relations_email: string;
  investor_relations_phone: string;
};

type ProductRow = { code: string; name: string; description: string; is_active: boolean; points: string[] };

type WebsiteData = {
  settings: Settings & { contrast: Record<string, number> };
  content: SiteContent;
  products: ProductRow[];
  default_content: SiteContent;
  min_contrast: number;
};

type Msg = { ok: boolean; text: string } | null;
type Tab = "brand" | "home" | "products";

const SETTING_KEYS: (keyof Settings)[] = [
  "company_name",
  "assistant_name",
  "primary_color",
  "accent_color",
  "phone_number",
  "email",
  "address",
  "working_hours",
  "emergency_number",
  "welcome_message",
  "investor_relations_email",
  "investor_relations_phone",
];

const HEX = /^#[0-9a-fA-F]{6}$/;

/** WCAG contrast ratio of a colour against white. */
function contrast(hex: string): number | null {
  if (!HEX.test(hex)) return null;
  const ch = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  const lum = 0.2126 * ch[0] + 0.7152 * ch[1] + 0.0722 * ch[2];
  return 1.05 / (lum + 0.05);
}

const clone = <T,>(v: T): T => JSON.parse(JSON.stringify(v)) as T;
const pick = (s: Settings) => Object.fromEntries(SETTING_KEYS.map((k) => [k, s[k] ?? ""])) as Partial<Settings>;

// ---- Small form pieces ----------------------------------------------------------------------

function Text({
  label,
  value,
  onChange,
  max,
  hint,
  multiline,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  max: number;
  hint?: string;
  multiline?: boolean;
  type?: string;
}) {
  return (
    <label className="block text-sm font-medium text-slate-700">
      <span className="flex justify-between gap-2">
        <span>{label}</span>
        <span className={`text-xs font-normal ${value.length > max * 0.9 ? "text-amber-700" : "text-slate-400"}`}>
          {value.length}/{max}
        </span>
      </span>
      {multiline ? (
        <textarea
          className={`${input} font-normal`}
          rows={3}
          maxLength={max}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      ) : (
        <input
          className={`${input} font-normal`}
          type={type}
          maxLength={max}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
      {hint && <span className="mt-1 block text-xs font-normal text-slate-500">{hint}</span>}
    </label>
  );
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (v: boolean) => void }) {
  return (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm font-medium text-slate-700">
      <input type="checkbox" className="h-4 w-4 accent-[var(--brand-accent)]" checked={checked} onChange={(e) => onChange(e.target.checked)} />
      {label}
    </label>
  );
}

function Block({
  title,
  show,
  onShow,
  children,
}: {
  title: string;
  show?: boolean;
  onShow?: (v: boolean) => void;
  children: React.ReactNode;
}) {
  return (
    <details className={`${card} mt-4 open:pb-6`} open>
      <summary className="flex cursor-pointer list-none items-center justify-between gap-4">
        <h3 className="text-base font-semibold text-brand">
          {title}
          {show === false && <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-500">Hidden</span>}
        </h3>
        {onShow && (
          <span onClick={(e) => e.stopPropagation()}>
            <Toggle label="Show on website" checked={show ?? true} onChange={onShow} />
          </span>
        )}
      </summary>
      <div className="mt-4 space-y-4">{children}</div>
    </details>
  );
}

/** Up / down / remove buttons for one row of a list. */
function RowTools({
  index,
  count,
  onMove,
  onRemove,
}: {
  index: number;
  count: number;
  onMove: (from: number, to: number) => void;
  onRemove?: () => void;
}) {
  return (
    <span className="flex gap-1">
      <button type="button" className={btn} disabled={index === 0} onClick={() => onMove(index, index - 1)} aria-label="Move up">
        ↑
      </button>
      <button
        type="button"
        className={btn}
        disabled={index === count - 1}
        onClick={() => onMove(index, index + 1)}
        aria-label="Move down"
      >
        ↓
      </button>
      {onRemove && (
        <button type="button" className={`${btn} text-red-700`} onClick={onRemove} aria-label="Remove">
          Remove
        </button>
      )}
    </span>
  );
}

function move<T>(list: T[], from: number, to: number): T[] {
  const next = [...list];
  const [item] = next.splice(from, 1);
  next.splice(to, 0, item);
  return next;
}

function TitleTextList({
  items,
  onChange,
  fixed,
}: {
  items: TitleText[];
  onChange: (v: TitleText[]) => void;
  /** Fixed-length lists (each item has its own icon) can be reordered but not grown. */
  fixed?: boolean;
}) {
  const set = (i: number, patch: Partial<TitleText>) => onChange(items.map((it, j) => (j === i ? { ...it, ...patch } : it)));
  return (
    <div className="space-y-3">
      {items.map((it, i) => (
        <div key={i} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
          <div className="mb-2 flex items-center justify-between">
            <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Item {i + 1}</span>
            <RowTools
              index={i}
              count={items.length}
              onMove={(a, b) => onChange(move(items, a, b))}
              onRemove={fixed || items.length <= 1 ? undefined : () => onChange(items.filter((_, j) => j !== i))}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
            <Text label="Title" value={it.title} max={80} onChange={(v) => set(i, { title: v })} />
            <Text label="Text" value={it.text} max={200} onChange={(v) => set(i, { text: v })} />
          </div>
        </div>
      ))}
      {!fixed && items.length < 4 && (
        <button type="button" className={btn} onClick={() => onChange([...items, { title: "", text: "" }])}>
          + Add item
        </button>
      )}
    </div>
  );
}

// ---- Tabs ------------------------------------------------------------------------------------

function BrandTab({
  s,
  set,
  minContrast,
  onLogo,
  logoBusy,
}: {
  s: Settings;
  set: (patch: Partial<Settings>) => void;
  minContrast: number;
  onLogo: (file: File | null) => void;
  logoBusy: boolean;
}) {
  const fileRef = useRef<HTMLInputElement>(null);
  return (
    <>
      <section className={`${card} mt-4`}>
        <h2 className="text-lg font-semibold text-brand">Brand</h2>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Text label="Company name" value={s.company_name} max={80} onChange={(v) => set({ company_name: v })} />
          <Text
            label="Assistant name"
            value={s.assistant_name}
            max={30}
            onChange={(v) => set({ assistant_name: v })}
            hint="The name the chat assistant uses. Page text can use {assistant} to insert it."
          />
        </div>

        <div className="mt-6">
          <span className="text-sm font-medium text-slate-700">Logo</span>
          <div className="mt-2 flex flex-wrap items-center gap-4">
            <div className="grid h-16 w-40 place-items-center rounded-xl border border-dashed border-slate-300 bg-slate-50 p-2">
              {s.logo_url ? (
                // eslint-disable-next-line @next/next/no-img-element
                <img src={s.logo_url} alt="Current logo" className="max-h-12 max-w-full object-contain" />
              ) : (
                <span className="text-xs text-slate-500">No logo: the name is shown</span>
              )}
            </div>
            <input
              ref={fileRef}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              className="hidden"
              onChange={(e) => {
                onLogo(e.target.files?.[0] ?? null);
                e.target.value = "";
              }}
            />
            <button type="button" className={btn} disabled={logoBusy} onClick={() => fileRef.current?.click()}>
              {logoBusy ? "Working…" : s.logo_url ? "Replace logo" : "Upload logo"}
            </button>
            {s.logo_url && (
              <button type="button" className={`${btn} text-red-700`} disabled={logoBusy} onClick={() => onLogo(null)}>
                Remove logo
              </button>
            )}
          </div>
          <p className="mt-1 text-xs text-slate-500">PNG, JPG or WebP, up to 1 MB. A wide logo on a clear background works best. Saved straight away.</p>
        </div>

        <div className="mt-6 grid gap-4 sm:grid-cols-2">
          {(
            [
              ["primary_color", "Main colour", "Headings, header and buttons"],
              ["accent_color", "Accent colour", "Highlights and success messages"],
            ] as const
          ).map(([key, label, hint]) => {
            const ratio = contrast(s[key]);
            return (
              <div key={key}>
                <span className="text-sm font-medium text-slate-700">{label}</span>
                <div className="mt-1 flex items-center gap-2">
                  <input
                    type="color"
                    aria-label={`${label} picker`}
                    className="h-10 w-12 cursor-pointer rounded border border-slate-300"
                    value={HEX.test(s[key]) ? s[key] : "#000000"}
                    onChange={(e) => set({ [key]: e.target.value.toUpperCase() })}
                  />
                  <input
                    className="w-28 rounded-lg border border-slate-300 px-3 py-2 font-mono text-sm"
                    value={s[key]}
                    maxLength={7}
                    onChange={(e) => set({ [key]: e.target.value })}
                    aria-label={`${label} hex code`}
                  />
                  <span
                    className="rounded-lg px-3 py-2 text-sm font-semibold text-white"
                    style={{ background: HEX.test(s[key]) ? s[key] : "#999" }}
                  >
                    Aa
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">{hint}</p>
                {ratio === null ? (
                  <p className="mt-1 text-xs text-red-800">Use a colour code like #0F2A4A.</p>
                ) : ratio < minContrast ? (
                  <p className="mt-1 text-xs text-red-800">
                    Too light ({ratio.toFixed(1)}:1): white text on it would be hard to read. Pick a darker shade.
                  </p>
                ) : ratio < 4.5 ? (
                  <p className="mt-1 text-xs text-amber-700">
                    Allowed, but small white text is hard to read ({ratio.toFixed(1)}:1). A darker shade is better.
                  </p>
                ) : (
                  <p className="mt-1 text-xs text-accent">Good contrast ({ratio.toFixed(1)}:1).</p>
                )}
              </div>
            );
          })}
        </div>
      </section>

      <section className={`${card} mt-4`}>
        <h2 className="text-lg font-semibold text-brand">Contact details</h2>
        <p className="mt-1 text-sm text-slate-600">Shown in the header, footer and chat. Leave a field empty to hide it.</p>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <Text label="Phone number" value={s.phone_number} max={40} onChange={(v) => set({ phone_number: v })} type="tel" />
          <Text label="Email" value={s.email} max={120} onChange={(v) => set({ email: v })} type="email" />
          <Text label="Working hours" value={s.working_hours} max={120} onChange={(v) => set({ working_hours: v })} hint="For example: Mon–Fri, 8am–5pm" />
          <Text
            label="Emergency number"
            value={s.emergency_number}
            max={20}
            onChange={(v) => set({ emergency_number: v })}
            hint="Given to customers who report an accident with injuries."
          />
          <div className="sm:col-span-2">
            <Text label="Office address" value={s.address} max={200} onChange={(v) => set({ address: v })} multiline />
          </div>
        </div>
        <h3 className="mt-6 text-base font-semibold text-brand">Investor relations</h3>
        <p className="mt-1 text-sm text-slate-600">
          Shown in the footer, and given by the assistant to investors and shareholders whose questions your documents do not
          answer. Leave empty to hand those chats to your team instead.
        </p>
        <div className="mt-3 grid gap-4 sm:grid-cols-2">
          <Text
            label="Investor relations email"
            value={s.investor_relations_email}
            max={120}
            type="email"
            onChange={(v) => set({ investor_relations_email: v })}
          />
          <Text
            label="Investor relations phone"
            value={s.investor_relations_phone}
            max={40}
            type="tel"
            onChange={(v) => set({ investor_relations_phone: v })}
          />
        </div>
      </section>

      <section className={`${card} mt-4`}>
        <h2 className="text-lg font-semibold text-brand">Chat</h2>
        <div className="mt-4">
          <Text
            label="Welcome message"
            value={s.welcome_message}
            max={500}
            onChange={(v) => set({ welcome_message: v })}
            multiline
            hint="The first message customers see when they open the chat."
          />
        </div>
      </section>
    </>
  );
}

function HomeTab({
  c,
  setC,
  onReset,
}: {
  c: SiteContent;
  setC: (fn: (c: SiteContent) => void) => void;
  onReset: () => void;
}) {
  return (
    <>
      <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
        <span>
          Type <code className="rounded bg-white px-1">{"{assistant}"}</code> or <code className="rounded bg-white px-1">{"{company}"}</code> to
          insert the names from the Brand tab.
        </span>
        <button type="button" className={btn} onClick={onReset}>
          Reset page text to default
        </button>
      </div>

      <Block title="Top of the page">
        <Text label="Badge" value={c.hero.badge} max={80} onChange={(v) => setC((d) => void (d.hero.badge = v))} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="Headline" value={c.hero.title} max={200} onChange={(v) => setC((d) => void (d.hero.title = v))} />
          <Text
            label="Highlighted words"
            value={c.hero.highlight}
            max={80}
            onChange={(v) => setC((d) => void (d.hero.highlight = v))}
            hint="Shown after the headline in the accent colour."
          />
        </div>
        <Text label="Intro paragraph" value={c.hero.subtitle} max={600} multiline onChange={(v) => setC((d) => void (d.hero.subtitle = v))} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="Main button" value={c.hero.primary_button} max={40} onChange={(v) => setC((d) => void (d.hero.primary_button = v))} hint="Opens the chat." />
          <Text
            label="Second button"
            value={c.hero.secondary_button}
            max={40}
            onChange={(v) => setC((d) => void (d.hero.secondary_button = v))}
            hint="Starts a claim. Leave empty to hide."
          />
        </div>
        <div>
          <span className="text-sm font-medium text-slate-700">Ticked points (up to 4)</span>
          <div className="mt-2 space-y-2">
            {c.hero.points.map((p, i) => (
              <div key={i} className="flex items-center gap-2">
                <input
                  className="w-full rounded-lg border border-slate-300 px-3 py-2"
                  maxLength={80}
                  value={p}
                  aria-label={`Point ${i + 1}`}
                  onChange={(e) => setC((d) => void (d.hero.points[i] = e.target.value))}
                />
                <RowTools
                  index={i}
                  count={c.hero.points.length}
                  onMove={(a, b) => setC((d) => void (d.hero.points = move(d.hero.points, a, b)))}
                  onRemove={() => setC((d) => void d.hero.points.splice(i, 1))}
                />
              </div>
            ))}
          </div>
          {c.hero.points.length < 4 && (
            <button type="button" className={`${btn} mt-2`} onClick={() => setC((d) => void d.hero.points.push(""))}>
              + Add point
            </button>
          )}
        </div>
      </Block>

      <Block title="Trust strip" show={c.trust.show} onShow={(v) => setC((d) => void (d.trust.show = v))}>
        <TitleTextList items={c.trust.items} fixed onChange={(v) => setC((d) => void (d.trust.items = v))} />
      </Block>

      <Block title="Products section" show={c.products.show} onShow={(v) => setC((d) => void (d.products.show = v))}>
        <Intro value={c.products} onChange={(patch) => setC((d) => void Object.assign(d.products, patch))} />
        <p className="text-sm text-slate-500">The product cards themselves are edited on the Products tab.</p>
      </Block>

      <Block title="“Not sure?” help card" show={c.help_card.show} onShow={(v) => setC((d) => void (d.help_card.show = v))}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="Title" value={c.help_card.title} max={80} onChange={(v) => setC((d) => void (d.help_card.title = v))} />
          <Text label="Button" value={c.help_card.button} max={40} onChange={(v) => setC((d) => void (d.help_card.button = v))} />
        </div>
        <Text label="Text" value={c.help_card.text} max={200} multiline onChange={(v) => setC((d) => void (d.help_card.text = v))} />
      </Block>

      <Block title="How it works" show={c.how.show} onShow={(v) => setC((d) => void (d.how.show = v))}>
        <Intro value={c.how} onChange={(patch) => setC((d) => void Object.assign(d.how, patch))} />
        <TitleTextList items={c.how.items} fixed onChange={(v) => setC((d) => void (d.how.items = v))} />
      </Block>

      <Block title="Claims steps" show={c.claims.show} onShow={(v) => setC((d) => void (d.claims.show = v))}>
        <Intro value={c.claims} onChange={(patch) => setC((d) => void Object.assign(d.claims, patch))} />
        <TitleTextList items={c.claims.items} fixed onChange={(v) => setC((d) => void (d.claims.items = v))} />
      </Block>

      <Block title="Questions and answers (FAQ)" show={c.faq.show} onShow={(v) => setC((d) => void (d.faq.show = v))}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="Small heading" value={c.faq.eyebrow} max={80} onChange={(v) => setC((d) => void (d.faq.eyebrow = v))} />
          <Text label="Heading" value={c.faq.title} max={200} onChange={(v) => setC((d) => void (d.faq.title = v))} />
        </div>
        <p className="text-sm text-slate-500">
          Only write what your documents say. Visitors will treat these answers as a promise.
        </p>
        {c.faq.items.map((f, i) => (
          <div key={i} className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <div className="mb-2 flex items-center justify-between">
              <span className="text-xs font-semibold uppercase tracking-wide text-slate-500">Question {i + 1}</span>
              <RowTools
                index={i}
                count={c.faq.items.length}
                onMove={(a, b) => setC((d) => void (d.faq.items = move(d.faq.items, a, b)))}
                onRemove={() => setC((d) => void d.faq.items.splice(i, 1))}
              />
            </div>
            <Text label="Question" value={f.q} max={200} onChange={(v) => setC((d) => void (d.faq.items[i].q = v))} />
            <div className="mt-3">
              <Text label="Answer" value={f.a} max={600} multiline onChange={(v) => setC((d) => void (d.faq.items[i].a = v))} />
            </div>
          </div>
        ))}
        {c.faq.items.length < 20 && (
          <button type="button" className={btn} onClick={() => setC((d) => void d.faq.items.push({ q: "", a: "" }))}>
            + Add question
          </button>
        )}
      </Block>

      <Block title="Closing call to action" show={c.cta.show} onShow={(v) => setC((d) => void (d.cta.show = v))}>
        <div className="grid gap-4 sm:grid-cols-2">
          <Text label="Heading" value={c.cta.title} max={200} onChange={(v) => setC((d) => void (d.cta.title = v))} />
          <Text label="Highlighted words" value={c.cta.highlight} max={80} onChange={(v) => setC((d) => void (d.cta.highlight = v))} />
        </div>
        <Text label="Text" value={c.cta.subtitle} max={200} multiline onChange={(v) => setC((d) => void (d.cta.subtitle = v))} />
      </Block>

      <Block title="Footer">
        <Text label="Tagline" value={c.footer.tagline} max={200} multiline onChange={(v) => setC((d) => void (d.footer.tagline = v))} />
      </Block>
    </>
  );
}

function Intro({
  value,
  onChange,
}: {
  value: { eyebrow: string; title: string; subtitle: string };
  onChange: (patch: Partial<{ eyebrow: string; title: string; subtitle: string }>) => void;
}) {
  return (
    <>
      <div className="grid gap-4 sm:grid-cols-2">
        <Text label="Small heading" value={value.eyebrow} max={80} onChange={(v) => onChange({ eyebrow: v })} />
        <Text label="Heading" value={value.title} max={200} onChange={(v) => onChange({ title: v })} />
      </div>
      <Text label="Text" value={value.subtitle} max={600} multiline onChange={(v) => onChange({ subtitle: v })} />
    </>
  );
}

function ProductsTab({ products, setProducts }: { products: ProductRow[]; setProducts: (p: ProductRow[]) => void }) {
  const set = (i: number, patch: Partial<ProductRow>) => setProducts(products.map((p, j) => (j === i ? { ...p, ...patch } : p)));
  return (
    <>
      <p className="mt-4 rounded-xl bg-slate-50 px-4 py-3 text-sm text-slate-600">
        Hidden products disappear from the website. The order here is the order on the page.
      </p>
      {products.map((p, i) => (
        <section key={p.code} className={`${card} mt-4 ${p.is_active ? "" : "opacity-70"}`}>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h3 className="text-base font-semibold text-brand">
              {p.name || "Untitled"}
              {!p.is_active && <span className="ml-2 rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-500">Hidden</span>}
            </h3>
            <span className="flex items-center gap-4">
              <Toggle label="Show on website" checked={p.is_active} onChange={(v) => set(i, { is_active: v })} />
              <RowTools index={i} count={products.length} onMove={(a, b) => setProducts(move(products, a, b))} />
            </span>
          </div>
          <div className="mt-4 space-y-4">
            <Text label="Name" value={p.name} max={60} onChange={(v) => set(i, { name: v })} />
            <Text label="Description" value={p.description} max={300} multiline onChange={(v) => set(i, { description: v })} />
            <div>
              <span className="text-sm font-medium text-slate-700">Key points (up to 4)</span>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {[0, 1, 2, 3].map((k) => (
                  <input
                    key={k}
                    className="rounded-lg border border-slate-300 px-3 py-2"
                    maxLength={60}
                    placeholder={`Point ${k + 1}`}
                    aria-label={`${p.name} point ${k + 1}`}
                    value={p.points[k] ?? ""}
                    onChange={(e) => {
                      const pts = [0, 1, 2, 3].map((n) => p.points[n] ?? "");
                      pts[k] = e.target.value;
                      set(i, { points: pts });
                    }}
                  />
                ))}
              </div>
              <p className="mt-1 text-xs text-slate-500">Empty points are left out.</p>
            </div>
          </div>
        </section>
      ))}
    </>
  );
}

// ---- Page ------------------------------------------------------------------------------------

export default function WebsitePage() {
  const { reload } = useBrand();
  const [data, setData] = useState<WebsiteData | null>(null);
  const [loadError, setLoadError] = useState("");
  const [tab, setTab] = useState<Tab>("brand");
  const [settings, setSettings] = useState<Settings | null>(null);
  const [content, setContent] = useState<SiteContent | null>(null);
  const [products, setProducts] = useState<ProductRow[]>([]);
  const [saved, setSaved] = useState({ settings: "", content: "", products: "" });
  const [busy, setBusy] = useState(false);
  const [logoBusy, setLogoBusy] = useState(false);
  const [msg, setMsg] = useState<Msg>(null);

  function apply(d: WebsiteData) {
    setData(d);
    setSettings(clone(d.settings));
    setContent(clone(d.content));
    setProducts(clone(d.products));
    setSaved({
      settings: JSON.stringify(pick(d.settings)),
      content: JSON.stringify(d.content),
      products: JSON.stringify(d.products),
    });
  }

  useEffect(() => {
    api<WebsiteData>("/staff/website")
      .then(apply)
      .catch((e: Error) => setLoadError(e.message));
  }, []);

  const dirty = useMemo(
    () => ({
      settings: !!settings && JSON.stringify(pick(settings)) !== saved.settings,
      content: !!content && JSON.stringify(content) !== saved.content,
      products: JSON.stringify(products) !== saved.products,
    }),
    [settings, content, products, saved],
  );
  const anyDirty = dirty.settings || dirty.content || dirty.products;

  // Warn before leaving with unsaved changes.
  useEffect(() => {
    if (!anyDirty) return;
    const h = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", h);
    return () => window.removeEventListener("beforeunload", h);
  }, [anyDirty]);

  if (loadError) return <p className="text-red-800">{loadError}</p>;
  if (!data || !settings || !content) return <p className="text-slate-500">Loading…</p>;

  const setS = (patch: Partial<Settings>) => {
    setMsg(null);
    setSettings((s) => (s ? { ...s, ...patch } : s));
  };
  const setC = (fn: (c: SiteContent) => void) => {
    setMsg(null);
    setContent((c) => {
      if (!c) return c;
      const next = clone(c);
      fn(next);
      return next;
    });
  };
  const editProducts = (p: ProductRow[]) => {
    setMsg(null);
    setProducts(p);
  };

  async function save() {
    if (!settings || !content) return;
    setBusy(true);
    setMsg(null);
    const done: string[] = [];
    try {
      if (dirty.settings) {
        await api("/staff/website/settings", { method: "PUT", json: pick(settings) });
        done.push("brand and contact details");
      }
      if (dirty.content) {
        const cleaned = clone(content);
        cleaned.hero.points = cleaned.hero.points.map((p) => p.trim()).filter(Boolean);
        cleaned.faq.items = cleaned.faq.items.filter((f) => f.q.trim() || f.a.trim());
        await api("/staff/website/content", { method: "PUT", json: cleaned });
        done.push("page text");
      }
      if (dirty.products) {
        await api("/staff/website/products", {
          method: "PUT",
          json: { products: products.map((p) => ({ ...p, points: p.points.filter((x) => x.trim()) })) },
        });
        done.push("products");
      }
      apply(await api<WebsiteData>("/staff/website"));
      await reload();
      setMsg({ ok: true, text: `Saved ${done.join(", ")}. The website is updated.` });
    } catch (e) {
      const prefix = done.length ? `Saved ${done.join(", ")}, but ` : "";
      setMsg({ ok: false, text: `${prefix}${(e as Error).message}` });
      // Refresh what did save so the unsaved-changes markers stay correct.
      if (done.length) {
        const fresh = await api<WebsiteData>("/staff/website").catch(() => null);
        if (fresh) {
          setSaved({
            settings: JSON.stringify(pick(fresh.settings)),
            content: JSON.stringify(fresh.content),
            products: JSON.stringify(fresh.products),
          });
          await reload();
        }
      }
    } finally {
      setBusy(false);
    }
  }

  function discard() {
    if (data && window.confirm("Throw away your unsaved changes?")) apply(data);
  }

  function resetText() {
    if (data && window.confirm("Replace all home-page text with the default text? You can still discard before saving.")) {
      setContent(clone(data.default_content));
    }
  }

  async function onLogo(file: File | null) {
    setLogoBusy(true);
    setMsg(null);
    try {
      let url = "";
      if (file) {
        if (file.size > 1024 * 1024) throw new Error("That image is over 1 MB. Please use a smaller file.");
        const form = new FormData();
        form.append("file", file);
        url = (await api<{ logo_url: string }>("/staff/website/logo", { method: "POST", body: form })).logo_url;
      } else {
        if (!window.confirm("Remove the logo? The company name will be shown instead.")) return;
        await api("/staff/website/logo", { method: "DELETE" });
      }
      setSettings((s) => (s ? { ...s, logo_url: url } : s));
      setData((d) => (d ? { ...d, settings: { ...d.settings, logo_url: url } } : d));
      await reload();
      setMsg({ ok: true, text: file ? "Logo uploaded." : "Logo removed." });
    } catch (e) {
      setMsg({ ok: false, text: (e as Error).message });
    } finally {
      setLogoBusy(false);
    }
  }

  const tabs: { id: Tab; label: string; dirty: boolean }[] = [
    { id: "brand", label: "Brand & contact", dirty: dirty.settings },
    { id: "home", label: "Home page", dirty: dirty.content },
    { id: "products", label: "Products", dirty: dirty.products },
  ];

  return (
    <div className="max-w-4xl pb-28">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-brand">Website</h1>
          <p className="mt-1 text-slate-600">Change what customers see on the website and in the chat.</p>
        </div>
        <a href="/" target="_blank" rel="noopener" className={btn}>
          View website ↗
        </a>
      </div>

      <div role="tablist" className="mt-6 flex gap-1 border-b border-slate-200">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`-mb-px border-b-2 px-4 py-2 text-sm font-semibold transition ${
              tab === t.id ? "border-brand text-brand" : "border-transparent text-slate-500 hover:text-slate-800"
            }`}
          >
            {t.label}
            {t.dirty && <span className="ml-1.5 inline-block h-2 w-2 rounded-full bg-amber-500" title="Unsaved changes" />}
          </button>
        ))}
      </div>

      {tab === "brand" && (
        <BrandTab s={settings} set={setS} minContrast={data.min_contrast} onLogo={onLogo} logoBusy={logoBusy} />
      )}
      {tab === "home" && <HomeTab c={content} setC={setC} onReset={resetText} />}
      {tab === "products" && <ProductsTab products={products} setProducts={editProducts} />}

      <div className="fixed inset-x-0 bottom-0 z-30 border-t border-slate-200 bg-white/95 backdrop-blur lg:left-72">
        <div className="mx-auto flex max-w-4xl flex-wrap items-center justify-between gap-3 px-6 py-3">
          <div className="min-w-0 text-sm">
            {msg ? (
              <Notice value={msg} />
            ) : anyDirty ? (
              <span className="text-amber-700">You have unsaved changes.</span>
            ) : (
              <span className="text-slate-500">All changes saved.</span>
            )}
          </div>
          <div className="flex gap-2">
            <button type="button" className={btn} disabled={!anyDirty || busy} onClick={discard}>
              Discard
            </button>
            <button type="button" className={primaryBtn} disabled={!anyDirty || busy} onClick={save}>
              {busy ? "Saving…" : "Save changes"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
