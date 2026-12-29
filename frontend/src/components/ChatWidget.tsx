"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { useBrand } from "@/components/BrandProvider";
import { ChatIcon, LockIcon, UsersIcon } from "@/components/Icons";
import RichText from "@/components/RichText";
import { api, ApiError } from "@/lib/api";
import { type ChatMessage, type ChatState, lastServerId, mergeMessages } from "@/lib/chat";

const POLL_MS = 4000;

const QUICK_REPLIES = [
  "What does my policy cover?",
  "I'd like a quote",
  "I want to report a claim",
  "I want to renew my policy",
];

type Props = {
  open: boolean;
  setOpen: (open: boolean) => void;
  draft: string;
  setDraft: (text: string) => void;
};

type SignupInput = { name: string; email: string; phone: string; consent_given: boolean };
type StartResult = (ChatState & { needs_signup?: false }) | { needs_signup: true };

/** Customer chat. Full-screen on phones, a floating panel on larger screens. */
export function ChatWidget({ open, setOpen, draft, setDraft }: Props) {
  const { brand } = useBrand();
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [mode, setMode] = useState<"ai" | "staff">("ai");
  const [staffName, setStaffName] = useState<string | null>(null);
  const [started, setStarted] = useState(false);
  const [signupRequired, setSignupRequired] = useState(false);
  const [starting, setStarting] = useState(false);
  const [signup, setSignup] = useState<SignupInput>({ name: "", email: "", phone: "", consent_given: false });
  const [sending, setSending] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const messagesRef = useRef<ChatMessage[]>([]);
  useEffect(() => {
    messagesRef.current = messages;
  }, [messages]);

  const apply = useCallback((s: ChatState, dropPending = false) => {
    setMode(s.mode);
    setStaffName(s.staff_name);
    setMessages((prev) => mergeMessages(prev, s.messages, dropPending));
  }, []);

  const start = useCallback(async (details?: SignupInput) => {
    setStarting(true);
    setNotice(null);
    try {
      const s = await api<StartResult>("/chat/conversations", { json: details ?? {} });
      if (s.needs_signup) {
        setSignupRequired(true);
        setStarted(false);
        return;
      }
      setMessages([]);
      apply(s);
      setStarted(true);
      setSignupRequired(false);
    } catch (err) {
      setNotice(err instanceof ApiError
        ? err.message
        : `We couldn't start the chat. Please try again${brand.phone_number ? ` or call ${brand.phone_number}` : ""}.`);
    } finally {
      setStarting(false);
    }
  }, [apply, brand.phone_number]);

  // Start (or resume) the conversation the first time the widget opens.
  useEffect(() => {
    if (open && !started && !signupRequired) {
      const t = setTimeout(() => void start(), 0);
      return () => clearTimeout(t);
    }
  }, [open, started, signupRequired, start]);

  // Poll for staff replies while open.
  useEffect(() => {
    if (!open || !started) return;
    const id = setInterval(async () => {
      try {
        apply(await api<ChatState>(`/chat/messages?after=${lastServerId(messagesRef.current)}`));
      } catch (e) {
        if (e instanceof ApiError && e.status === 404) setStarted(false); // chat closed by staff: start fresh
      }
    }, POLL_MS);
    return () => clearInterval(id);
  }, [open, started, apply]);

  useEffect(() => {
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    if (!open) return;
    inputRef.current?.focus();
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, setOpen]);

  async function send(textArg?: string) {
    const text = (textArg ?? draft).trim();
    if (!text || sending || !started) return;
    const after = lastServerId(messages);
    setDraft("");
    setNotice(null);
    setSending(true);
    setMessages((prev) => [
      ...prev,
      { id: -Date.now(), sender: "customer", content: text, created_at: new Date().toISOString() },
    ]);
    try {
      apply(await api<ChatState>("/chat/messages", { json: { content: text, after } }), true);
    } catch (err) {
      setMessages((prev) => prev.filter((m) => m.id > 0));
      setDraft(text);
      if (err instanceof ApiError && err.status === 429) setNotice("You're sending messages quickly. Please wait a moment.");
      else if (err instanceof ApiError && err.status === 404) {
        setNotice("This chat has ended. Starting a new one…");
        setStarted(false);
      } else setNotice("Your message didn't send. Please check your connection and try again.");
    } finally {
      setSending(false);
      inputRef.current?.focus();
    }
  }

  async function talkToPerson() {
    try {
      apply(await api<ChatState>("/chat/handover", { json: { after: lastServerId(messages) } }));
    } catch {
      setNotice(`We couldn't reach our team right now${brand.phone_number ? `. Please call ${brand.phone_number}` : ""}.`);
    }
  }

  const withStaff = mode === "staff";
  const title = withStaff && staffName ? staffName : brand.assistant_name;
  const subtitle = withStaff
    ? staffName
      ? `${brand.company_name} team`
      : "Connecting you to our team…"
    : "AI assistant · replies instantly";
  const customerHasSpoken = messages.some((m) => m.sender === "customer");

  return (
    <>
      {!open && (
        <button
          onClick={() => setOpen(true)}
          aria-label={`Chat with ${brand.assistant_name}`}
          className="group fixed bottom-4 right-4 z-40 flex animate-pulse-ring items-center gap-2.5 rounded-full bg-accent p-4 font-semibold text-white shadow-xl shadow-black/20 transition hover:-translate-y-0.5 hover:brightness-110 sm:bottom-5 sm:right-5 sm:py-3.5 sm:pl-4 sm:pr-5"
        >
          <ChatIcon className="h-6 w-6" />
          <span className="hidden sm:inline">Chat with {brand.assistant_name}</span>
        </button>
      )}

      {open && (
        <div
          role="dialog"
          aria-label={`Chat with ${brand.assistant_name}`}
          className="fixed inset-0 z-50 flex min-h-0 min-w-0 animate-pop flex-col overflow-hidden bg-white sm:inset-auto sm:bottom-5 sm:right-5 sm:h-[680px] sm:max-h-[calc(100dvh-2.5rem)] sm:w-[min(420px,calc(100vw-2rem))] sm:rounded-[1.75rem] sm:shadow-[0_30px_80px_-15px_rgb(0_0_0/0.4)] sm:ring-1 sm:ring-slate-200"
        >
          <header className="hero-bg relative flex items-center gap-3 px-4 py-4 text-white">
            <span
              className={`relative grid h-11 w-11 shrink-0 place-items-center rounded-full font-bold ${
                withStaff ? "bg-white text-brand" : "bg-accent"
              }`}
            >
              {withStaff && staffName ? staffName.charAt(0) : withStaff ? <UsersIcon className="h-5 w-5" /> : brand.assistant_name.charAt(0)}
              <span className="absolute -bottom-0.5 -right-0.5 h-3.5 w-3.5 rounded-full border-2 border-brand bg-emerald-400" />
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-[17px] font-bold leading-tight">{title}</p>
              <p className="truncate text-sm text-white/70">{subtitle}</p>
            </div>
            <button onClick={() => setOpen(false)} className="rounded-full p-2 transition hover:bg-white/15" aria-label="Close chat">
              <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} aria-hidden>
                <path d="M6 6l12 12M18 6L6 18" />
              </svg>
            </button>
          </header>

          {!withStaff && started && (
            <button
              onClick={talkToPerson}
              className="flex items-center justify-center gap-2 border-b border-slate-100 bg-white py-2 text-sm font-semibold text-brand transition hover:bg-brand-soft"
            >
              <UsersIcon className="h-4 w-4" /> Talk to a person
            </button>
          )}

          {!started && (
            <form
              className="min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain bg-gradient-to-b from-slate-50 to-white p-4 sm:p-5"
              onSubmit={(e) => {
                e.preventDefault();
                void start({ ...signup, name: signup.name.trim(), email: signup.email.trim(), phone: signup.phone.trim() });
              }}
            >
              <div className="mb-5">
                <h2 className="text-xl font-bold text-brand">Before we start</h2>
                <p className="mt-1 text-sm leading-relaxed text-slate-600">Share your contact details so our team can follow up if you need help after this chat.</p>
              </div>
              <label className="mb-3 block text-sm font-semibold text-slate-700">Full name
                <input required autoComplete="name" maxLength={160} value={signup.name} onChange={(e) => setSignup({ ...signup, name: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 font-normal" />
              </label>
              <label className="mb-3 block text-sm font-semibold text-slate-700">Email address
                <input required type="email" autoComplete="email" maxLength={255} value={signup.email} onChange={(e) => setSignup({ ...signup, email: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 font-normal" />
              </label>
              <label className="mb-4 block text-sm font-semibold text-slate-700">Phone number
                <input required type="tel" autoComplete="tel" maxLength={32} value={signup.phone} onChange={(e) => setSignup({ ...signup, phone: e.target.value })} className="mt-1 w-full rounded-xl border border-slate-300 bg-white px-3 py-2.5 font-normal" />
              </label>
              <label className="flex items-start gap-2.5 text-xs leading-relaxed text-slate-600">
                <input required type="checkbox" checked={signup.consent_given} onChange={(e) => setSignup({ ...signup, consent_given: e.target.checked })} className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--accent)]" />
                <span>I agree that {brand.company_name} may use these details to respond to this chat.</span>
              </label>
              {notice && <p role="alert" className="mt-3 rounded-lg bg-amber-50 px-3 py-2 text-sm text-amber-900">{notice}</p>}
              <button disabled={starting} className="mt-5 w-full rounded-xl bg-accent px-4 py-3 font-semibold text-white transition hover:brightness-110 disabled:opacity-60">{starting ? "Starting chat…" : "Continue to chat"}</button>
              <p className="mt-3 text-center text-[11px] text-slate-400">Your details are visible to our support team. Never share card numbers, PINs, BVN or NIN in chat.</p>
            </form>
          )}

          <div ref={listRef} className={`${started ? "" : "hidden"} min-h-0 min-w-0 flex-1 space-y-3 overflow-x-hidden overflow-y-auto overscroll-contain bg-gradient-to-b from-slate-50 to-white p-3 sm:p-4`} aria-live="polite">
            <p className="mx-auto flex max-w-xs items-center justify-center gap-1.5 rounded-full bg-white px-3 py-1.5 text-center text-xs text-slate-500 ring-1 ring-slate-200">
              <LockIcon className="h-3.5 w-3.5 shrink-0" /> Never share card numbers, PINs, BVN or NIN here.
            </p>
            {messages.map((m) => (
              <Bubble key={m.id} m={m} assistant={brand.assistant_name} />
            ))}
            {sending && !withStaff && (
              <div className="flex w-16 animate-pop gap-1 rounded-2xl rounded-tl-sm bg-white px-4 py-3 shadow-sm ring-1 ring-slate-100" aria-label="Typing">
                {[0, 150, 300].map((d) => (
                  <span key={d} className="h-2 w-2 animate-bounce rounded-full bg-slate-400" style={{ animationDelay: `${d}ms` }} />
                ))}
              </div>
            )}
            {started && !customerHasSpoken && !sending && (
              <div className="flex flex-wrap gap-2 pt-1">
                {QUICK_REPLIES.map((q, i) => (
                  <button
                    key={q}
                    onClick={() => void send(q)}
                    className="animate-pop rounded-full border border-accent/40 bg-white px-3.5 py-2 text-sm font-medium text-accent transition hover:bg-accent hover:text-white"
                    style={{ animationDelay: `${150 + i * 70}ms` }}
                  >
                    {q}
                  </button>
                ))}
              </div>
            )}
          </div>

          {notice && (
            <p role="alert" className={`${started ? "" : "hidden"} border-t border-amber-200 bg-amber-50 px-4 py-2 text-sm text-amber-900`}>
              {notice}
            </p>
          )}

          <form
            className={`${started ? "" : "hidden"} min-w-0 shrink-0 border-t border-slate-100 bg-white p-3`}
            onSubmit={(e) => {
              e.preventDefault();
              void send();
            }}
          >
            <div className="flex min-w-0 items-end gap-2 rounded-2xl border border-slate-200 bg-slate-50 p-1.5 transition focus-within:border-brand/40 focus-within:bg-white focus-within:ring-2 focus-within:ring-brand/25">
              <textarea
                className="chat-message-input max-h-32 min-w-0 flex-1 resize-none bg-transparent px-3 py-2.5 text-sm leading-relaxed text-slate-800 outline-none placeholder:text-slate-400 disabled:opacity-60"
                ref={inputRef}
                rows={1}
                value={draft}
                maxLength={2000}
                disabled={!started}
                onChange={(e) => setDraft(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === "Enter" && !e.shiftKey) {
                    e.preventDefault();
                    void send();
                  }
                }}
                placeholder={withStaff ? "Message our team…" : `Message ${brand.assistant_name}…`}
                aria-label="Message"
              />
              <button
                disabled={!draft.trim() || sending || !started}
                aria-label="Send"
                className="grid h-11 w-11 shrink-0 place-items-center rounded-xl bg-accent text-white transition hover:brightness-110 disabled:bg-slate-300"
              >
                <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth={2} strokeLinecap="round" strokeLinejoin="round" aria-hidden>
                  <path d="M5 12h13M13 6l6 6-6 6" />
                </svg>
              </button>
            </div>
            <p className="mt-2 text-center text-[11px] text-slate-400">
              {brand.assistant_name} is an AI and can make mistakes. Our team makes all final decisions.
            </p>
          </form>
        </div>
      )}
    </>
  );
}

function Bubble({ m, assistant }: { m: ChatMessage; assistant: string }) {
  if (m.sender === "system") {
    return (
      <p className="mx-auto max-w-[90%] animate-pop rounded-xl bg-brand-soft px-3 py-2 text-center text-sm text-slate-600">
        {m.content}
      </p>
    );
  }
  const mine = m.sender === "customer";
  const staff = m.sender === "staff";
  return (
    <div className={`flex min-w-0 max-w-full animate-pop items-end gap-2 ${mine ? "flex-row-reverse" : ""}`}>
      {!mine && (
        <span
          className={`grid h-7 w-7 shrink-0 place-items-center rounded-full text-xs font-bold ${
            staff ? "bg-white text-accent ring-1 ring-accent/40" : "bg-brand text-white"
          }`}
          aria-hidden
        >
          {(staff ? m.staff_name ?? "S" : assistant).charAt(0)}
        </span>
      )}
      <div className={`flex min-w-0 max-w-[82%] flex-col ${mine ? "items-end" : "items-start"}`}>
        {staff && m.staff_name && <span className="mb-0.5 ml-1 text-xs font-semibold text-accent">{m.staff_name} · team</span>}
        <div
          className={`max-w-full whitespace-pre-wrap break-words px-4 py-2.5 leading-relaxed [overflow-wrap:anywhere] ${
            mine
              ? "rounded-2xl rounded-br-md bg-brand text-white"
              : staff
                ? "rounded-2xl rounded-bl-md border border-accent/25 bg-accent-soft text-slate-800"
                : "rounded-2xl rounded-bl-md bg-white text-slate-800 shadow-sm ring-1 ring-slate-100"
          } ${m.id < 0 ? "opacity-70" : ""}`}
        >
          {m.sender === "ai" ? <RichText text={m.content} /> : m.content}
        </div>
      </div>
    </div>
  );
}
