export type Branding = {
  company_name: string;
  assistant_name: string;
  logo_url: string;
  primary_color: string;
  accent_color: string;
  phone_number: string;
  emergency_number: string;
  working_hours: string;
  welcome_message: string;
  email: string;
  address: string;
  investor_relations_email: string;
  investor_relations_phone: string;
  demo_mode: boolean;
  /** Home page text from Staff → Website. Null until loaded. */
  content: SiteContent | null;
};

export type TitleText = { title: string; text: string };

export type SiteContent = {
  hero: {
    badge: string;
    title: string;
    highlight: string;
    subtitle: string;
    primary_button: string;
    secondary_button: string;
    points: string[];
  };
  trust: { show: boolean; items: TitleText[] };
  products: { show: boolean; eyebrow: string; title: string; subtitle: string };
  help_card: { show: boolean; title: string; text: string; button: string };
  how: { show: boolean; eyebrow: string; title: string; subtitle: string; items: TitleText[] };
  claims: { show: boolean; eyebrow: string; title: string; subtitle: string; items: TitleText[] };
  faq: { show: boolean; eyebrow: string; title: string; items: { q: string; a: string }[] };
  cta: { show: boolean; title: string; highlight: string; subtitle: string };
  footer: { tagline: string };
};

export type Product = {
  code: "motor" | "health" | "life" | "home_business" | "general_asset";
  name: string;
  tagline: string;
  description: string;
  points: string[];
};

export type StaffRole = "admin" | "agent" | "claims_officer";

export type Staff = {
  id: number;
  name: string;
  email: string;
  role: StaffRole;
  two_factor_enabled?: boolean;
  /** Set while the account must choose a new password or set up two-step login first. */
  setup_required?: "password" | "two_factor" | null;
};

export const ROLE_LABEL: Record<StaffRole, string> = {
  admin: "Admin",
  agent: "Agent",
  claims_officer: "Claims officer",
};
