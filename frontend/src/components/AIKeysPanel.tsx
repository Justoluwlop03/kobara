"use client";

import { useCallback, useEffect, useState } from "react";

import { api } from "@/lib/api";

type Provider = "groq" | "openai" | "custom";

type AIKey = {
  id: number;
  label: string;
  provider: Provider;
  base_url: string | null;
  model: string;
  key_hint: string;
  priority: number;
  is_active: boolean;
  status: "untested" | "ok" | "rate_limited" | "invalid" | "error";
  paused: boolean;
  last_error: string | null;
  last_error_at: string | null;
  cooldown_until: string | null;
  last_used_at: string | null;
  created_at: string;
};

type KeysResponse = {
  env_key: { configured: boolean; provider: string; model: string | null; key_hint: string | null; paused: boolean };
  default_model: string | null;
  providers: Record<Provider, string | null>;
  keys: AIKey[];
};

const STATUS_STYLE: Record<AIKey["status"], { label: string; cls: string }> = {
  ok: { label: "Working", cls: "bg-emerald-100 text-emerald-800" },
  untested: { label: "Not tested", cls: "bg-slate-100 text-slate-700" },
  rate_limited: { label: "Limit reached", cls: "bg-amber-100 text-amber-800" },
  invalid: { label: "Invalid", cls: "bg-red-100 text-red-800" },
  error: { label: "Error", cls: "bg-red-100 text-red-800" },
};

function when(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString();
}

const btn =
  "rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50";

export default function AIKeysPanel() {
  const [data, setData] = useState<KeysResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);

  // add form
  const [label, setLabel] = useState("");
  const [provider, setProvider] = useState<Provider>("groq");
  const [baseUrl, setBaseUrl] = useState("");
  const [apiKey, setApiKey] = useState("");
  const [models, setModels] = useState<string[] | null>(null);
  const [model, setModel] = useState("");
  const [formBusy, setFormBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setData(await api<KeysResponse>("/staff/ai-keys"));
      setError(null);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    api<KeysResponse>("/staff/ai-keys")
      .then((d) => !cancelled && setData(d))
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, []);

  function resetForm() {
    setLabel("");
    setApiKey("");
    setBaseUrl("");
    setModels(null);
    setModel("");
    setFormError(null);
  }

  function keyBody() {
    return { provider, api_key: apiKey.trim(), base_url: provider === "custom" ? baseUrl.trim() : null };
  }

  /** What is still missing before the key can be checked, in plain words, or null. */
  function missingForCheck(): string | null {
    if (apiKey.trim().length < 8) return "Paste the API key first.";
    if (provider === "custom" && !/^https:\/\/./.test(baseUrl.trim())) return "Enter the base URL, starting with https://.";
    return null;
  }

  /** Checks the key with the provider and picks a model. Returns the chosen model, or null if it failed. */
  async function runCheck(): Promise<string | null> {
    const missing = missingForCheck();
    if (missing) {
      setFormError(missing);
      return null;
    }
    setModels(null);
    try {
      const res = await api<{ models: string[] }>("/staff/ai-keys/check", { json: keyBody() });
      setModels(res.models);
      const preferred = [data?.default_model, "openai/gpt-oss-120b"].find((m) => m && res.models.includes(m));
      const chosen = preferred ?? res.models[0] ?? "";
      setModel(chosen);
      if (!chosen) setFormError("The key works, but no chat models were listed. Type the model name, then save.");
      return chosen || null;
    } catch (e) {
      setFormError((e as Error).message);
      return null;
    }
  }

  async function checkKey() {
    setFormBusy(true);
    setFormError(null);
    setNotice(null);
    await runCheck();
    setFormBusy(false);
  }

  async function addKey(e: React.FormEvent) {
    e.preventDefault();
    setFormError(null);
    setNotice(null);
    if (!label.trim()) {
      setFormError("Give this key a name, for example \u201cGroq backup 2\u201d.");
      return;
    }
    const missing = missingForCheck();
    if (missing) {
      setFormError(missing);
      return;
    }
    setFormBusy(true);
    try {
      // Not checked yet (or changed since): check it now, then save in one go.
      let chosen = model.trim();
      if (!models) {
        const checked = await runCheck();
        if (!checked) return; // runCheck already said why
        chosen = checked;
      } else if (!chosen) {
        setFormError("Type the model name, then save.");
        return;
      }
      await api("/staff/ai-keys", { json: { ...keyBody(), label: label.trim(), model: chosen } });
      resetForm();
      setNotice({ ok: true, text: "Backup key saved. It will be used if the keys above it fail." });
      await load();
    } catch (e) {
      setFormError((e as Error).message);
    } finally {
      setFormBusy(false);
    }
  }

  async function act(id: number, fn: () => Promise<unknown>, okText?: string) {
    setBusyId(id);
    setNotice(null);
    try {
      await fn();
      if (okText) setNotice({ ok: true, text: okText });
      await load();
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    } finally {
      setBusyId(null);
    }
  }

  async function testKey(k: AIKey) {
    setBusyId(k.id);
    setNotice(null);
    try {
      const res = await api<{ ok: boolean; message: string }>(`/staff/ai-keys/${k.id}/test`, { method: "POST" });
      setNotice({ ok: res.ok, text: `${k.label}: ${res.message}` });
      await load();
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    } finally {
      setBusyId(null);
    }
  }

  function move(index: number, delta: number) {
    if (!data) return;
    const ids = data.keys.map((k) => k.id);
    const target = index + delta;
    if (target < 0 || target >= ids.length) return;
    [ids[index], ids[target]] = [ids[target], ids[index]];
    act(ids[target], () => api("/staff/ai-keys/reorder", { json: { ids } }));
  }

  const env = data?.env_key;

  return (
    <section className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <h2 className="text-lg font-semibold text-brand">AI keys</h2>
      <p className="mt-1 text-slate-600">
        The assistant tries the keys in this order. If one runs out of credit or hits its limit, it switches to the
        next one straight away. Keys are stored encrypted and are never shown again after saving.
      </p>

      {error && <p className="mt-4 text-red-800">{error}</p>}
      {!data && !error && <p className="mt-4 text-slate-500">Loading…</p>}

      {data && (
        <>
          <ol className="mt-5 space-y-3">
            <li className="rounded-xl border border-slate-200 bg-slate-50 p-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-semibold text-slate-800">Main key (server .env file)</span>
                {env?.configured ? (
                  env.paused ? (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                      Paused for now
                    </span>
                  ) : (
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
                      In use
                    </span>
                  )
                ) : (
                  <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                    Not set
                  </span>
                )}
              </div>
              {env?.configured ? (
                <p className="mt-1 text-sm text-slate-600">
                  {env.provider} · {env.model} · key ending {env.key_hint}
                </p>
              ) : (
                <p className="mt-1 text-sm text-slate-600">Set AI_API_KEY and AI_MODEL in backend/.env to use one.</p>
              )}
              <p className="mt-1 text-xs text-slate-500">Change this one on the server, not here.</p>
            </li>

            {data.keys.map((k, i) => {
              const s = STATUS_STYLE[k.status] ?? STATUS_STYLE.error;
              const busy = busyId === k.id;
              return (
                <li key={k.id} className="rounded-xl border border-slate-200 p-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm text-slate-500">Backup {i + 1}</span>
                    <span className="font-semibold text-slate-800">{k.label}</span>
                    <span className={`rounded-full px-2 py-0.5 text-xs font-medium ${s.cls}`}>{s.label}</span>
                    {!k.is_active && (
                      <span className="rounded-full bg-slate-200 px-2 py-0.5 text-xs font-medium text-slate-700">
                        Switched off
                      </span>
                    )}
                    {k.is_active && k.paused && (
                      <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                        Resting until {when(k.cooldown_until)}
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-sm text-slate-600">
                    {k.provider} · {k.model} · key ending {k.key_hint}
                  </p>
                  <p className="mt-1 text-xs text-slate-500">Last used: {when(k.last_used_at)}</p>
                  {k.last_error && (
                    <p className="mt-1 text-xs text-red-800">
                      Last problem ({when(k.last_error_at)}): {k.last_error}
                    </p>
                  )}
                  <div className="mt-3 flex flex-wrap gap-2">
                    <button className={btn} disabled={busy} onClick={() => testKey(k)}>
                      Test
                    </button>
                    <button
                      className={btn}
                      disabled={busy}
                      onClick={() =>
                        act(k.id, () => api(`/staff/ai-keys/${k.id}`, { method: "PATCH", json: { is_active: !k.is_active } }))
                      }
                    >
                      {k.is_active ? "Switch off" : "Switch on"}
                    </button>
                    <button className={btn} disabled={busy || i === 0} onClick={() => move(i, -1)} aria-label="Move up">
                      ↑ Up
                    </button>
                    <button
                      className={btn}
                      disabled={busy || i === data.keys.length - 1}
                      onClick={() => move(i, 1)}
                      aria-label="Move down"
                    >
                      ↓ Down
                    </button>
                    <button
                      className={`${btn} border-red-300 text-red-700 hover:bg-red-50`}
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm(`Delete the key "${k.label}"? This cannot be undone.`))
                          act(k.id, () => api(`/staff/ai-keys/${k.id}`, { method: "DELETE" }), "Key deleted.");
                      }}
                    >
                      Delete
                    </button>
                  </div>
                </li>
              );
            })}
          </ol>

          {notice && (
            <p role="status" className={`mt-3 text-sm ${notice.ok ? "text-accent" : "text-red-800"}`}>
              {notice.text}
            </p>
          )}

          <form onSubmit={addKey} noValidate className="mt-6 rounded-xl border border-dashed border-slate-300 p-4">
            <h3 className="font-semibold text-slate-800">Add a backup key</h3>
            <div className="mt-3 grid gap-3 sm:grid-cols-2">
              <label className="text-sm">
                <span className="font-medium text-slate-700">Name</span>
                <input
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  placeholder="Groq backup 2"
                  maxLength={80}
                  required
                />
              </label>
              <label className="text-sm">
                <span className="font-medium text-slate-700">Provider</span>
                <select
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                  value={provider}
                  onChange={(e) => {
                    setProvider(e.target.value as Provider);
                    setModels(null);
                  }}
                >
                  <option value="groq">Groq</option>
                  <option value="openai">OpenAI</option>
                  <option value="custom">Other (OpenAI-compatible)</option>
                </select>
              </label>
              {provider === "custom" && (
                <label className="text-sm sm:col-span-2">
                  <span className="font-medium text-slate-700">Base URL</span>
                  <input
                    className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2"
                    value={baseUrl}
                    onChange={(e) => setBaseUrl(e.target.value)}
                    placeholder="https://api.example.com/v1"
                    pattern="https://.*"
                    required
                  />
                </label>
              )}
              <label className="text-sm sm:col-span-2">
                <span className="font-medium text-slate-700">API key</span>
                <input
                  type="password"
                  autoComplete="off"
                  className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 font-mono"
                  value={apiKey}
                  onChange={(e) => {
                    setApiKey(e.target.value);
                    setModels(null);
                  }}
                  placeholder={provider === "groq" ? "gsk_…" : "sk-…"}
                  minLength={8}
                  required
                />
              </label>
            </div>

            <div className="mt-3 flex flex-wrap items-end gap-3">
              <button
                type="button"
                className={btn}
                disabled={formBusy}
                onClick={checkKey}
              >
                Check key
              </button>
              {models && (
                <label className="text-sm">
                  <span className="font-medium text-slate-700">Model</span>
                  {models.length > 0 ? (
                    <select
                      className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                    >
                      {models.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  ) : (
                    <input
                      className="mt-1 block rounded-lg border border-slate-300 px-3 py-2"
                      value={model}
                      onChange={(e) => setModel(e.target.value)}
                      required
                    />
                  )}
                </label>
              )}
              <button
                type="submit"
                disabled={formBusy}
                className="rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-deep disabled:opacity-50"
              >
                {formBusy ? "Working…" : "Save key"}
              </button>
            </div>
            {!models && !formError && (
              <p className="mt-2 text-xs text-slate-500">
                Save checks the key with the provider first. Use Check key if you want to pick a different model.
              </p>
            )}
            {formError && (
              <p role="alert" className="mt-2 text-sm text-red-800">
                {formError}
              </p>
            )}
          </form>
        </>
      )}
    </section>
  );
}
