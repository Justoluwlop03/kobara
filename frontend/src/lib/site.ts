import type { Branding } from "@/lib/types";

/** Replace {assistant} and {company} in admin-written website text. Output is plain text. */
export function fill(text: string, brand: Pick<Branding, "assistant_name" | "company_name">): string {
  return text.replaceAll("{assistant}", brand.assistant_name).replaceAll("{company}", brand.company_name);
}
