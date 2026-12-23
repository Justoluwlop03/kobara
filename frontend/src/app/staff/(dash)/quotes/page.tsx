"use client";

import { useCallback, useEffect, useState } from "react";

import { useStaff } from "@/components/StaffContext";
import { api, ApiError } from "@/lib/api";

type Status = "new" | "contacted" | "quoted" | "won" | "lost" | "closed";

type Req = {
  id: number;
  reference: string;
  kind: "quote" | "callback";
  product: string | null;
  product_code: string | null;
  full_name: string;
  phone: string;
  email: string | null;
  topic: string | null;
  visitor_type: string | null;
  estimate: number | null;
  status: Status;
  assigned_agent: string | null;
  assigned_agent_id: number | null;
  conversation_id: number | null;
  created_at: string;
};

type ReqDetail = Req & {
  details: Record<string, unknown>;
  breakdown: string[];
  missing_rates: string[];
  notes: string;
  consent: boolean;
};

type RateRow = { key: string; label: string; unit: "percent" | "naira" | "multiplier"; value: string | null; plan: boolean };
type ProductRates = { product: string; name: string; missing: string[]; rates: RateRow[] };

const STATUSES: { key: Status; label: string; className: string }[] = [
  { key: "new", label: "New", className: "bg-amber-100 text-amber-800" },
  { key: "contacted", label: "Contacted", className: "bg-sky-100 text-sky-800" },
  { key: "quoted", label: "Quoted", className: "bg-violet-100 text-violet-800" },
  { key: "won", label: "Won", className: "bg-emerald-100 text-emerald-800" },
  { key: "lost", label: "Lost", className: "bg-slate-200 text-slate-700" },
  { key: "closed", label: "Closed", className: "bg-slate-200 text-slate-700" },
];

const naira = (n: number) => `NGN ${n.toLocaleString("en-NG")}`;

function errText(e: unknown) {
  return e instanceof ApiError ? e.message : "That didn't work. Please try again.";
}

export default function LeadsPage() {
  const [tab, setTab] = useState<"requests" | "prices">("requests");
  return (
    <div>
      <h1 className="text-2xl font-bold text-brand">Leads & quotes</h1>
      <p className="mt-1 text-slate-600">
        Quote and call-back requests the assistant took in the chat, with the visitor&apos;s consent. Call them back
        and keep the status up to date.
      </p>
      <div className="mt-5 inline-flex gap-1 rounded-xl bg-slate-200/70 p-1">
        {(["requests", "prices"] as const).map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`rounded-lg px-4 py-1.5 text-sm font-medium ${tab === t ? "bg-white text-brand shadow-sm" : "text-slate-600"}`}
          >
            {t === "requests" ? "Requests" : "Prices"}
          </button>
        ))}
      </div>
      <div className="mt-5">{tab === "requests" ? <Requests /> : <Prices />}</div>
    </div>
  );
}

// ---- Requests queue ------------------------------------------------------------------------

function Requests() {
  const staff = useStaff();
  const [status, setStatus] = useState("open");
  const [kind, setKind] = useState("");
  const [mine, setMine] = useState(false);
  const [q, setQ] = useState("");
  const [list, setList] = useState<Req[] | null>(null);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [selected, setSelected] = useState<number | null>(null);
  const [detail, setDetail] = useState<ReqDetail | null>(null);
  const [notes, setNotes] = useState("");
  const [chat, setChat] = useState<{ sender: string; content: string }[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const loadList = useCallback(() => {
    const p = new URLSearchParams({ status });
    if (kind) p.set("kind", kind);
    if (mine) p.set("mine", "true");
    if (q.trim()) p.set("q", q.trim());
    return api<{ requests: Req[]; counts: Record<string, number> }>(`/staff/requests?${p}`)
      .then((d) => {
        setList(d.requests);
        setCounts(d.counts);
      })
      .catch(() => setError("Could not load requests."));
  }, [status, kind, mine, q]);

  useEffect(() => {
    const first = setTimeout(() => void loadList(), q ? 300 : 0);
    const id = setInterval(() => void loadList(), 15000);
    return () => {
      clearTimeout(first);
      clearInterval(id);
    };
  }, [loadList, q]);

  useEffect(() => {
    if (selected === null) return;
    let live = true;
    api<ReqDetail>(`/staff/requests/${selected}`)
      .then((d) => {
        if (!live) return;
        setDetail(d);
        setNotes(d.notes);
        setChat(null);
      })
      .catch(() => setError("Could not load this request."));
    return () => {
      live = false;
    };
  }, [selected]);

  async function update(body: Record<string, unknown>) {
    if (!detail) return;
    setBusy(true);
    setError(null);
    try {
      const d = await api<ReqDetail>(`/staff/requests/${detail.id}`, { method: "PATCH", json: body });
      setDetail(d);
      setNotes(d.notes);
      await loadList();
    } catch (e) {
      setError(errText(e));
    } finally {
      setBusy(false);
    }
  }

  async function showChat() {
    if (!detail) return;
    try {
      const d = await api<{ messages: { sender: string; content: string }[] }>(`/staff/requests/${detail.id}/conversation`);
      setChat(d.messages);
    } catch (e) {
      setError(errText(e));
    }
  }

  const openCount = (counts.new ?? 0) + (counts.contacted ?? 0) + (counts.quoted ?? 0);

  return (
    <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
      <section className={selected !== null ? "hidden lg:block" : ""}>
        <div className="grid grid-cols-2 gap-2">
          <select value={status} onChange={(e) => { setStatus(e.target.value); setList(null); }}
            aria-label="Status" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
            <option value="open">Open ({openCount})</option>
            {STATUSES.map((s) => (
              <option key={s.key} value={s.key}>{s.label} ({counts[s.key] ?? 0})</option>
            ))}
            <option value="all">All</option>
          </select>
          <select value={kind} onChange={(e) => { setKind(e.target.value); setList(null); }}
            aria-label="Type" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
            <option value="">Quotes and call-backs</option>
            <option value="quote">Quotes</option>
            <option value="callback">Call-backs</option>
          </select>
          <input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Search name, phone, reference"
            aria-label="Search" className="col-span-2 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          <label className="col-span-2 flex items-center gap-2 text-sm text-slate-600">
            <input type="checkbox" checked={mine} onChange={(e) => { setMine(e.target.checked); setList(null); }} />
            Only mine
          </label>
        </div>
        <ul className="mt-3 space-y-2">
          {list?.map((r) => (
            <li key={r.id}>
              <button onClick={() => setSelected(r.id)}
                className={`w-full rounded-xl border bg-white p-3 text-left shadow-sm transition hover:border-brand/40 ${
                  selected === r.id ? "border-brand" : r.status === "new" ? "border-amber-400" : "border-slate-200"}`}>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-brand">{r.full_name}</span>
                  <span className="text-xs text-slate-500">{new Date(r.created_at).toLocaleDateString()}</span>
                </div>
                <div className="mt-1 flex flex-wrap gap-1.5">
                  <StatusBadge s={r.status} />
                  <Badge className="bg-slate-100 text-slate-700">{r.kind === "quote" ? r.product ?? "Quote" : "Call-back"}</Badge>
                  {r.assigned_agent && <Badge className="bg-accent/15 text-accent">{r.assigned_agent.split(" ")[0]}</Badge>}
                </div>
                <p className="mt-1.5 line-clamp-1 text-sm text-slate-600">
                  {r.kind === "quote" ? (r.estimate !== null ? `Estimate ${naira(r.estimate)}` : "Needs pricing by the team") : r.topic}
                </p>
              </button>
            </li>
          ))}
          {list?.length === 0 && <li className="p-4 text-center text-slate-500">No requests here.</li>}
          {list === null && <li className="p-4 text-center text-slate-500">Loading…</li>}
        </ul>
      </section>

      <section className={selected === null ? "hidden lg:block" : ""}>
        {!detail || detail.id !== selected ? (
          <div className="grid h-64 place-items-center rounded-2xl border border-dashed border-slate-300 bg-white text-slate-500">
            {selected === null ? "Choose a request" : "Loading…"}
          </div>
        ) : (
          <div className="rounded-2xl border border-slate-200 bg-white shadow-sm">
            <header className="flex flex-wrap items-center gap-2 border-b border-slate-200 p-4">
              <button onClick={() => setSelected(null)} className="mr-1 rounded-lg px-2 py-1 text-brand lg:hidden">← Back</button>
              <h2 className="text-lg font-semibold text-brand">{detail.full_name}</h2>
              <span className="font-mono text-sm text-slate-500">{detail.reference}</span>
              <StatusBadge s={detail.status} />
              <div className="ml-auto flex flex-wrap items-center gap-2">
                <select value={detail.status} disabled={busy} onChange={(e) => void update({ status: e.target.value })}
                  aria-label="Change status" className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-sm">
                  {STATUSES.map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
                </select>
                {detail.assigned_agent_id !== staff.id ? (
                  <button disabled={busy} onClick={() => void update({ assign_to_me: true })}
                    className="rounded-lg bg-accent px-3 py-1.5 font-semibold text-white disabled:opacity-60">
                    {detail.assigned_agent ? "Take it over" : "Assign to me"}
                  </button>
                ) : (
                  <button disabled={busy} onClick={() => void update({ unassign: true })}
                    className="rounded-lg px-3 py-1.5 font-medium text-slate-600 hover:bg-slate-100 disabled:opacity-60">
                    Unassign
                  </button>
                )}
              </div>
            </header>

            <div className="grid gap-5 p-4 md:grid-cols-2">
              <dl className="space-y-2 text-sm">
                <Row k="Type">{detail.kind === "quote" ? `Quote: ${detail.product}` : "Call-back"}</Row>
                <Row k="Phone"><a className="font-semibold text-accent underline" href={`tel:${detail.phone}`}>{detail.phone}</a></Row>
                {detail.email && <Row k="Email"><a className="text-accent underline" href={`mailto:${detail.email}`}>{detail.email}</a></Row>}
                {detail.topic && <Row k="About">{detail.topic}</Row>}
                <Row k="Handled by">{detail.assigned_agent ?? "Nobody yet"}</Row>
                <Row k="Received">{new Date(detail.created_at).toLocaleString()}</Row>
                <Row k="Consent">{detail.consent ? "Agreed in the chat to be contacted" : "Not recorded"}</Row>
              </dl>

              {detail.kind === "quote" && (
                <div className="rounded-xl bg-slate-50 p-3 text-sm">
                  <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Estimate</p>
                  <p className="mt-1 text-xl font-bold text-brand">
                    {detail.estimate !== null ? naira(detail.estimate) : "Not calculated"}
                  </p>
                  {detail.missing_rates.length > 0 && (
                    <p className="mt-1 text-amber-800">Prices not set: {detail.missing_rates.join(", ")}. Price it by hand.</p>
                  )}
                  {detail.breakdown.length > 0 && (
                    <ul className="mt-2 list-disc space-y-0.5 pl-5 text-slate-600">
                      {detail.breakdown.map((l, i) => <li key={i}>{l}</li>)}
                    </ul>
                  )}
                  <Details d={detail.details} />
                </div>
              )}
            </div>

            <div className="border-t border-slate-200 p-4">
              <label className="text-sm font-semibold text-slate-700" htmlFor="notes">Notes</label>
              <textarea id="notes" rows={3} maxLength={4000} value={notes} onChange={(e) => setNotes(e.target.value)}
                placeholder="What happened on the call, next steps…"
                className="mt-1 w-full rounded-xl border border-slate-300 px-3 py-2 text-sm" />
              <div className="mt-2 flex flex-wrap items-center gap-2">
                <button disabled={busy || notes === detail.notes} onClick={() => void update({ notes })}
                  className="rounded-lg bg-brand px-3 py-1.5 text-sm font-semibold text-white disabled:opacity-50">
                  Save notes
                </button>
                {detail.conversation_id && chat === null && (
                  <button onClick={() => void showChat()} className="rounded-lg px-3 py-1.5 text-sm font-medium text-brand hover:bg-slate-100">
                    Show the chat
                  </button>
                )}
              </div>
              {error && <p role="alert" className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
            </div>

            {chat && (
              <div className="max-h-96 space-y-2 overflow-y-auto border-t border-slate-200 bg-slate-50 p-4 text-sm">
                {chat.map((m, i) => (
                  <p key={i} className={m.sender === "customer" ? "" : "text-slate-600"}>
                    <span className="font-semibold">{m.sender === "customer" ? "Visitor" : m.sender === "ai" ? "AI" : "Staff"}:</span>{" "}
                    <span className="whitespace-pre-wrap">{m.content}</span>
                  </p>
                ))}
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}

function Details({ d }: { d: Record<string, unknown> }) {
  const entries = Object.entries(d ?? {});
  if (!entries.length) return null;
  const show = (k: string, v: unknown): string => {
    if (Array.isArray(v)) return v.map((x) => (typeof x === "object" && x ? Object.values(x).join(", ") : String(x))).join("; ");
    if (typeof v === "number" && /value|sum/.test(k)) return naira(v);
    return String(v).replaceAll("_", " ");
  };
  return (
    <dl className="mt-3 space-y-1 border-t border-slate-200 pt-2">
      {entries.map(([k, v]) => (
        <div key={k} className="flex gap-2">
          <dt className="min-w-28 capitalize text-slate-500">{k.replaceAll("_", " ")}</dt>
          <dd className="text-slate-800">{show(k, v)}</dd>
        </div>
      ))}
    </dl>
  );
}

function Row({ k, children }: { k: string; children: React.ReactNode }) {
  return (
    <div className="flex gap-2">
      <dt className="min-w-24 text-slate-500">{k}</dt>
      <dd className="text-slate-800">{children}</dd>
    </div>
  );
}

function Badge({ children, className }: { children: React.ReactNode; className: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${className}`}>{children}</span>;
}

function StatusBadge({ s }: { s: Status }) {
  const x = STATUSES.find((y) => y.key === s)!;
  return <Badge className={x.className}>{x.label}</Badge>;
}

// ---- Prices ---------------------------------------------------------------------------------

const UNIT_HINT = { percent: "%", naira: "NGN", multiplier: "×" } as const;

function Prices() {
  const staff = useStaff();
  const admin = staff.role === "admin";
  const [products, setProducts] = useState<ProductRates[] | null>(null);
  const [edits, setEdits] = useState<Record<string, { value?: string; label?: string }>>({});
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api<{ products: ProductRates[] }>("/staff/rates").then((d) => setProducts(d.products)).catch(() =>
      setMsg({ ok: false, text: "Could not load the price list." }));
  }, []);

  const dirty = Object.keys(edits).length > 0;

  function edit(product: string, key: string, field: "value" | "label", v: string) {
    setMsg(null);
    setEdits((e) => ({ ...e, [`${product}|${key}`]: { ...e[`${product}|${key}`], [field]: v } }));
  }

  async function save() {
    if (!products) return;
    setBusy(true);
    setMsg(null);
    const rates = Object.entries(edits).map(([id, ch]) => {
      const [product, key] = id.split("|");
      const row = products.find((p) => p.product === product)!.rates.find((r) => r.key === key)!;
      return { product, key, value: ch.value ?? row.value ?? "", label: ch.label ?? (row.plan ? row.label : undefined) };
    });
    try {
      const d = await api<{ products: ProductRates[] }>("/staff/rates", { method: "PUT", json: { rates } });
      setProducts(d.products);
      setEdits({});
      setMsg({ ok: true, text: "Prices saved. The assistant uses them for new quotes straight away." });
    } catch (e) {
      setMsg({ ok: false, text: errText(e) });
    } finally {
      setBusy(false);
    }
  }

  if (!products) return <p className="text-slate-500">{msg?.text ?? "Loading…"}</p>;

  return (
    <div className="space-y-5">
      <p className="max-w-3xl text-sm text-slate-600">
        The assistant gives an estimate only from these prices. Leave a price empty and it won&apos;t estimate that
        cover: it takes the visitor&apos;s details and tells them the team will price it.
        {!admin && " Only an admin can change prices."}
      </p>
      <div className="grid gap-4 xl:grid-cols-2">
        {products.map((p) => (
          <section key={p.product} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-semibold text-brand">{p.name}</h2>
              {p.missing.length === 0 ? (
                <Badge className="bg-emerald-100 text-emerald-800">Estimates on</Badge>
              ) : (
                <Badge className="bg-amber-100 text-amber-800">No automatic estimate</Badge>
              )}
            </div>
            <div className="mt-3 space-y-2">
              {p.rates.map((r) => {
                const id = `${p.product}|${r.key}`;
                return (
                  <div key={r.key} className="flex items-center gap-2 text-sm">
                    {r.plan ? (
                      <input value={edits[id]?.label ?? r.label} disabled={!admin} maxLength={60}
                        onChange={(e) => edit(p.product, r.key, "label", e.target.value)}
                        aria-label="Plan name" title="Plan name"
                        className="flex-1 rounded-lg border border-slate-300 px-2 py-1 disabled:bg-slate-50" />
                    ) : (
                      <span className="flex-1 text-slate-700">{r.label}</span>
                    )}
                    <span className="w-9 text-right text-xs text-slate-500">{UNIT_HINT[r.unit]}</span>
                    <input value={edits[id]?.value ?? r.value ?? ""} disabled={!admin} inputMode="decimal"
                      onChange={(e) => edit(p.product, r.key, "value", e.target.value)}
                      placeholder="not set" aria-label={r.label}
                      className="w-32 rounded-lg border border-slate-300 px-2 py-1 text-right disabled:bg-slate-50" />
                  </div>
                );
              })}
            </div>
            {p.missing.length > 0 && (
              <p className="mt-2 text-xs text-amber-800">Missing: {p.missing.join(", ")}</p>
            )}
          </section>
        ))}
      </div>

      {admin && (
        <div className="sticky bottom-3 flex flex-wrap items-center gap-3 rounded-2xl border border-slate-200 bg-white/95 p-3 shadow-lg">
          <button disabled={!dirty || busy} onClick={() => void save()}
            className="rounded-lg bg-accent px-4 py-2 font-semibold text-white disabled:opacity-50">
            {busy ? "Saving…" : "Save prices"}
          </button>
          {dirty && <button onClick={() => { setEdits({}); setMsg(null); }} className="text-sm text-slate-600 underline">Undo changes</button>}
          {msg && <p role="alert" className={`text-sm ${msg.ok ? "text-emerald-700" : "text-red-700"}`}>{msg.text}</p>}
        </div>
      )}
      {!admin && msg && <p role="alert" className="text-sm text-red-700">{msg.text}</p>}

      <TryIt products={products} />
    </div>
  );
}

// ---- Try a quote ----------------------------------------------------------------------------

function TryIt({ products }: { products: ProductRates[] }) {
  const [product, setProduct] = useState(products[0]?.product ?? "motor");
  const [f, setF] = useState<Record<string, string>>({});
  const [out, setOut] = useState<{ estimate: number | null; lines: string[]; missing: string[] } | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const plans = products.find((p) => p.product === "health")?.rates.filter((r) => r.plan && r.value !== null) ?? [];
  const num = (k: string) => (f[k] ? Number(f[k].replace(/,/g, "")) : undefined);
  const set = (k: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) => setF((x) => ({ ...x, [k]: e.target.value }));

  function details(): Record<string, unknown> {
    switch (product) {
      case "motor":
        return { cover_type: f.cover_type ?? "comprehensive", vehicle: "Sample vehicle", use: f.use ?? "private",
          ...(num("vehicle_value") ? { vehicle_value: num("vehicle_value") } : {}) };
      case "health":
        return { plan: f.plan ?? plans[0]?.key ?? "plan_1",
          ages: (f.ages ?? "30").split(/[,\s]+/).filter(Boolean).map(Number) };
      case "life":
        return { age: num("age") ?? 30, sum_assured: num("sum_assured") ?? 0, term_years: num("term_years") ?? 10 };
      case "home_business":
        return { property_type: f.property_type ?? "home", location: "Sample",
          building_value: num("building_value") ?? 0, contents_value: num("contents_value") ?? 0 };
      default:
        return { items: [{ item: "Sample item", value: num("value") ?? 0, age_years: num("age_years") ?? 0 }] };
    }
  }

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    setOut(null);
    try {
      setOut(await api("/staff/rates/preview", { json: { product, details: details() } }));
    } catch (e2) {
      setErr(errText(e2));
    }
  }

  const input = (k: string, label: string, ph = "") => (
    <label className="flex flex-col gap-1 text-sm text-slate-600">
      {label}
      <input value={f[k] ?? ""} onChange={set(k)} placeholder={ph} inputMode="decimal"
        className="rounded-lg border border-slate-300 px-2 py-1.5" />
    </label>
  );
  const select = (k: string, label: string, opts: [string, string][]) => (
    <label className="flex flex-col gap-1 text-sm text-slate-600">
      {label}
      <select value={f[k] ?? opts[0]?.[0]} onChange={set(k)} className="rounded-lg border border-slate-300 bg-white px-2 py-1.5">
        {opts.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
      </select>
    </label>
  );

  return (
    <section className="rounded-2xl border border-slate-200 bg-white p-4 shadow-sm">
      <h2 className="font-semibold text-brand">Try a quote</h2>
      <p className="mt-1 text-sm text-slate-600">Check what the assistant would quote. Saved prices only; nothing is stored.</p>
      <form onSubmit={run} className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <label className="flex flex-col gap-1 text-sm text-slate-600">
          Cover
          <select value={product} onChange={(e) => { setProduct(e.target.value); setF({}); setOut(null); setErr(null); }}
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5">
            {products.map((p) => <option key={p.product} value={p.product}>{p.name}</option>)}
          </select>
        </label>
        {product === "motor" && <>
          {select("cover_type", "Cover type", [["comprehensive", "Comprehensive"], ["third_party", "Third Party Only"]])}
          {select("use", "Use", [["private", "Private"], ["commercial", "Commercial"]])}
          {input("vehicle_value", "Vehicle value (NGN)", "5,000,000")}
        </>}
        {product === "health" && <>
          {select("plan", "Plan", plans.length ? plans.map((p) => [p.key, p.label]) : [["plan_1", "No plan priced"]])}
          {input("ages", "Ages of people covered", "40, 38, 10")}
        </>}
        {product === "life" && <>
          {input("age", "Age", "30")}
          {input("sum_assured", "Cover amount (NGN)", "10,000,000")}
          {input("term_years", "Years", "10")}
        </>}
        {product === "home_business" && <>
          {select("property_type", "Property", [["home", "Home"], ["business", "Business"]])}
          {input("building_value", "Building value (NGN)", "0")}
          {input("contents_value", "Contents value (NGN)", "0")}
        </>}
        {product === "general_asset" && <>
          {input("value", "Item value (NGN)", "1,000,000")}
          {input("age_years", "Item age (years)", "0")}
        </>}
        <div className="flex items-end">
          <button className="rounded-lg bg-brand px-4 py-1.5 font-semibold text-white">Calculate</button>
        </div>
      </form>
      {err && <p role="alert" className="mt-3 text-sm text-red-700">{err}</p>}
      {out && (
        <div className="mt-3 rounded-xl bg-slate-50 p-3 text-sm">
          <p className="text-lg font-bold text-brand">
            {out.estimate !== null ? naira(out.estimate) : "No estimate: the team would price this one"}
          </p>
          {out.missing.length > 0 && <p className="text-amber-800">Prices not set: {out.missing.join(", ")}</p>}
          <ul className="mt-1 list-disc pl-5 text-slate-600">{out.lines.map((l, i) => <li key={i}>{l}</li>)}</ul>
        </div>
      )}
    </section>
  );
}
