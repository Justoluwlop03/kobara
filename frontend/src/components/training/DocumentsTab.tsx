"use client";

import { useEffect, useRef, useState } from "react";

import { api } from "@/lib/api";

import { btn, card, input, Notice, PRODUCT_NAMES, type ProductCode, primaryBtn, when } from "./shared";

type Doc = {
  id: number;
  title: string;
  filename: string;
  file_size: number;
  pages: number;
  passages: number;
  text_chars: number;
  product: ProductCode | null;
  status: "draft" | "published";
  uploaded_at: string;
  uploaded_by: string | null;
  published_at: string | null;
  published_by: string | null;
  times_used: number;
  last_used_at: string | null;
};
type DocText = Doc & { passages_text: { page: number; text: string }[] };

function size(bytes: number): string {
  return bytes > 1024 * 1024 ? `${(bytes / 1024 / 1024).toFixed(1)} MB` : `${Math.max(1, Math.round(bytes / 1024))} KB`;
}

export default function DocumentsTab({ onTestDrafts }: { onTestDrafts: () => void }) {
  const [docs, setDocs] = useState<Doc[] | null>(null);
  const [maxMb, setMaxMb] = useState(20);
  const [error, setError] = useState<string | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [title, setTitle] = useState("");
  const [product, setProduct] = useState<ProductCode | "">("");
  const [uploading, setUploading] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  const [open, setOpen] = useState<DocText | null>(null);
  const [renaming, setRenaming] = useState<{ id: number; title: string } | null>(null);
  const fileInput = useRef<HTMLInputElement>(null);

  async function load() {
    try {
      const r = await api<{ documents: Doc[]; max_mb: number }>("/staff/training/documents");
      setDocs(r.documents);
      setMaxMb(r.max_mb);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  useEffect(() => {
    let cancelled = false;
    api<{ documents: Doc[]; max_mb: number }>("/staff/training/documents")
      .then((r) => {
        if (cancelled) return;
        setDocs(r.documents);
        setMaxMb(r.max_mb);
      })
      .catch((e) => !cancelled && setError((e as Error).message));
    return () => {
      cancelled = true;
    };
  }, []);

  function pick(f: File | null | undefined) {
    setNotice(null);
    if (!f) return;
    if (!f.name.toLowerCase().endsWith(".pdf") && f.type !== "application/pdf") {
      setNotice({ ok: false, text: "Only PDF files can be uploaded." });
      return;
    }
    if (f.size > maxMb * 1024 * 1024) {
      setNotice({ ok: false, text: `This file is larger than ${maxMb} MB.` });
      return;
    }
    setFile(f);
    setTitle(f.name.replace(/\.pdf$/i, ""));
  }

  async function upload(e: React.FormEvent) {
    e.preventDefault();
    if (!file) return;
    setUploading(true);
    setNotice(null);
    const form = new FormData();
    form.append("file", file);
    form.append("title", title.trim());
    form.append("product", product);
    try {
      const doc = await api<Doc>("/staff/training/documents", { method: "POST", body: form });
      setNotice({
        ok: true,
        text: `"${doc.title}" uploaded: ${doc.pages} pages read. It is a draft: test it, then publish it so customers get answers from it.`,
      });
      setFile(null);
      setTitle("");
      setProduct("");
      if (fileInput.current) fileInput.current.value = "";
      await load();
    } catch (err) {
      setNotice({ ok: false, text: (err as Error).message });
    } finally {
      setUploading(false);
    }
  }

  async function act(d: Doc, fn: () => Promise<unknown>, ok: string) {
    setBusyId(d.id);
    setNotice(null);
    try {
      await fn();
      setNotice({ ok: true, text: ok });
      await load();
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    } finally {
      setBusyId(null);
    }
  }

  async function toggleText(d: Doc) {
    if (open?.id === d.id) {
      setOpen(null);
      return;
    }
    setBusyId(d.id);
    try {
      setOpen(await api<DocText>(`/staff/training/documents/${d.id}`));
    } catch (e) {
      setNotice({ ok: false, text: (e as Error).message });
    } finally {
      setBusyId(null);
    }
  }

  const drafts = docs?.filter((d) => d.status === "draft").length ?? 0;
  const published = docs?.filter((d) => d.status === "published").length ?? 0;

  return (
    <div className="space-y-6">
      <form onSubmit={upload} className={card}>
        <h2 className="text-lg font-semibold text-brand">Upload a document</h2>
        <p className="mt-1 text-sm text-slate-600">
          Upload your policy wordings, product guides, price guides and company information (contacts, branches, how to
          pay, how to claim). The bot answers customers only from published documents and approved answers, and tells
          them the document and page.
        </p>

        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragging(false);
            pick(e.dataTransfer.files?.[0]);
          }}
          className={`mt-4 flex flex-col items-center justify-center rounded-xl border-2 border-dashed px-6 py-8 text-center transition ${
            dragging ? "border-accent bg-accent-soft" : "border-slate-300 bg-slate-50"
          }`}
        >
          {file ? (
            <p className="text-slate-800">
              <span className="font-semibold">{file.name}</span> · {size(file.size)}
            </p>
          ) : (
            <p className="text-slate-600">Drag a PDF here, or</p>
          )}
          <button type="button" className={`${btn} mt-3 bg-white`} onClick={() => fileInput.current?.click()}>
            {file ? "Choose a different file" : "Choose a PDF"}
          </button>
          <input
            ref={fileInput}
            type="file"
            accept="application/pdf,.pdf"
            className="hidden"
            onChange={(e) => pick(e.target.files?.[0])}
          />
          <p className="mt-2 text-xs text-slate-500">
            PDF only, up to {maxMb} MB. Scanned pages (photos of paper) can&apos;t be read: use a PDF saved from Word or
            similar.
          </p>
        </div>

        {file && (
          <div className="mt-4 grid gap-4 sm:grid-cols-[1fr_auto]">
            <label className="text-sm">
              <span className="font-medium text-slate-700">Name customers will see when the bot quotes it</span>
              <input className={input} value={title} onChange={(e) => setTitle(e.target.value)} maxLength={200} required />
            </label>
            <label className="text-sm">
              <span className="font-medium text-slate-700">About</span>
              <select className={input} value={product} onChange={(e) => setProduct(e.target.value as ProductCode | "")}>
                <option value="">General company info</option>
                {Object.entries(PRODUCT_NAMES).map(([code, name]) => (
                  <option key={code} value={code}>
                    {name}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}
        <div className="mt-4">
          <button type="submit" disabled={!file || uploading || !title.trim()} className={primaryBtn}>
            {uploading ? "Reading the PDF…" : "Upload"}
          </button>
        </div>
        <Notice value={notice} />
      </form>

      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold text-brand">Your documents {docs && `(${docs.length})`}</h2>
          {drafts > 0 && (
            <button className={btn} onClick={onTestDrafts}>
              Test {drafts === 1 ? "the draft" : `the ${drafts} drafts`}
            </button>
          )}
        </div>
        {error && <p className="mt-4 text-red-800">{error}</p>}
        {docs && published === 0 && drafts > 0 && (
          <p role="alert" className="mt-4 rounded-xl border border-amber-300 bg-amber-50 p-3 text-sm text-amber-900">
            <strong>Nothing is published yet, so real chats get no answers from these documents.</strong> Drafts are only
            used on the Test the bot screen. Publish a document once its wording is approved.
          </p>
        )}
        {docs && docs.length === 0 && (
          <p className="mt-4 text-slate-500">
            No documents yet. Until you upload and publish some, the bot can&apos;t answer questions about your products
            and will offer to connect customers to your team.
          </p>
        )}
        <ul className="mt-4 divide-y divide-slate-100">
          {docs?.map((d) => {
            const busy = busyId === d.id;
            return (
              <li key={d.id} className="py-4">
                <div className="flex flex-wrap items-center gap-2">
                  {renaming?.id === d.id ? (
                    <form
                      className="flex flex-wrap gap-2"
                      onSubmit={(e) => {
                        e.preventDefault();
                        act(
                          d,
                          () => api(`/staff/training/documents/${d.id}`, { method: "PATCH", json: { title: renaming.title } }),
                          "Renamed.",
                        ).then(() => setRenaming(null));
                      }}
                    >
                      <input
                        className="rounded-lg border border-slate-300 px-2 py-1"
                        value={renaming.title}
                        onChange={(e) => setRenaming({ id: d.id, title: e.target.value })}
                        maxLength={200}
                        aria-label="New name"
                        autoFocus
                      />
                      <button className={btn} disabled={!renaming.title.trim()}>
                        Save
                      </button>
                      <button type="button" className={btn} onClick={() => setRenaming(null)}>
                        Cancel
                      </button>
                    </form>
                  ) : (
                    <span className="font-semibold text-slate-800">{d.title}</span>
                  )}
                  {d.status === "published" ? (
                    <span className="rounded-full bg-emerald-100 px-2 py-0.5 text-xs font-medium text-emerald-800">
                      Live for customers
                    </span>
                  ) : (
                    <span className="rounded-full bg-amber-100 px-2 py-0.5 text-xs font-medium text-amber-800">
                      Draft: customers don&apos;t see it yet
                    </span>
                  )}
                  <span className="rounded-full bg-brand-soft px-2 py-0.5 text-xs font-medium text-brand">
                    {d.product ? PRODUCT_NAMES[d.product] : "General"}
                  </span>
                </div>
                <p className="mt-1 text-xs text-slate-500">
                  {d.filename} · {d.pages} pages · {size(d.file_size)} · uploaded {when(d.uploaded_at)}
                  {d.uploaded_by && ` by ${d.uploaded_by}`}
                  {d.published_at && ` · published ${when(d.published_at)}${d.published_by ? ` by ${d.published_by}` : ""}`}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  Used in {d.times_used} {d.times_used === 1 ? "answer" : "answers"} · last used {when(d.last_used_at)}
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {d.status === "draft" ? (
                    <button
                      className="rounded-lg bg-accent px-3 py-1.5 text-sm font-semibold text-white transition hover:opacity-90 disabled:opacity-50"
                      disabled={busy}
                      onClick={() => {
                        if (window.confirm(`Publish "${d.title}"? The bot will start answering customers from it straight away.`))
                          act(d, () => api(`/staff/training/documents/${d.id}/publish`, { method: "POST" }), "Published. The bot now uses it with customers.");
                      }}
                    >
                      Publish
                    </button>
                  ) : (
                    <button
                      className={btn}
                      disabled={busy}
                      onClick={() =>
                        act(d, () => api(`/staff/training/documents/${d.id}/unpublish`, { method: "POST" }), "Unpublished. Customers no longer get answers from it.")
                      }
                    >
                      Unpublish
                    </button>
                  )}
                  <button className={btn} disabled={busy} onClick={() => toggleText(d)}>
                    {open?.id === d.id ? "Hide text" : "See what the bot read"}
                  </button>
                  <a className={btn} href={`/api/staff/training/documents/${d.id}/file`}>
                    Download
                  </a>
                  <button className={btn} disabled={busy} onClick={() => setRenaming({ id: d.id, title: d.title })}>
                    Rename
                  </button>
                  <button
                    className={`${btn} border-red-300 text-red-700 hover:bg-red-50`}
                    disabled={busy}
                    onClick={() => {
                      if (window.confirm(`Delete "${d.title}"? The bot will stop using it and the file is removed.`))
                        act(d, () => api(`/staff/training/documents/${d.id}`, { method: "DELETE" }), "Deleted.");
                    }}
                  >
                    Delete
                  </button>
                </div>
                {open?.id === d.id && (
                  <div className="mt-3 max-h-96 space-y-3 overflow-y-auto rounded-xl border border-slate-200 bg-slate-50 p-4">
                    <p className="text-xs text-slate-500">
                      This is the text the bot reads, split into {open.passages_text.length} passages. If words are
                      missing or jumbled, the PDF may need to be saved again from the original file.
                    </p>
                    {open.passages_text.map((p, i) => (
                      <div key={i} className="text-sm">
                        <p className="text-xs font-semibold text-slate-500">Page {p.page}</p>
                        <p className="whitespace-pre-wrap text-slate-700">{p.text}</p>
                      </div>
                    ))}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </section>
    </div>
  );
}
