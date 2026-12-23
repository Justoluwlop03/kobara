// Types and small UI pieces shared by the "Train the bot" tabs.

export type ProductCode = "motor" | "health" | "life" | "home_business" | "general_asset";

export const PRODUCT_NAMES: Record<ProductCode, string> = {
  motor: "Motor",
  health: "Health",
  life: "Life",
  home_business: "Home & business",
  general_asset: "General asset",
};

export type Answer = {
  id: number;
  question: string;
  answer: string;
  keywords: string;
  product: ProductCode | null;
  is_active: boolean;
  times_used: number;
  last_used_at: string | null;
  updated_at: string | null;
};

export type Gap = { message_id: number; question: string; asked_at: string };

/** What the Answers form starts with when an admin answers a gap. */
export type AnswerPrefill = { question: string; source_message_id: number };

export type TestOptions = { useDrafts: boolean; instructions?: string; note?: string };

export const card = "rounded-2xl border border-slate-200 bg-white p-6 shadow-sm";
export const btn =
  "rounded-lg border border-slate-300 px-3 py-1.5 text-sm font-medium text-slate-700 transition hover:bg-slate-100 disabled:opacity-50";
export const primaryBtn =
  "rounded-lg bg-brand px-4 py-2 text-sm font-semibold text-white transition hover:bg-brand-deep disabled:opacity-50";
export const input = "mt-1 w-full rounded-lg border border-slate-300 px-3 py-2";

export function when(iso: string | null | undefined): string {
  return iso ? new Date(iso).toLocaleString() : "never";
}

export function Notice({ value }: { value: { ok: boolean; text: string } | null }) {
  if (!value) return null;
  return (
    <p role="status" className={`mt-3 text-sm ${value.ok ? "text-accent" : "text-red-800"}`}>
      {value.text}
    </p>
  );
}
