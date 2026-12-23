"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";

import { api } from "@/lib/api";
import type { Branding } from "@/lib/types";

const DEFAULT_BRANDING: Branding = {
  company_name: "Kobara Insurance",
  assistant_name: "Kobi",
  logo_url: "",
  primary_color: "#0F2A4A",
  accent_color: "#12805C",
  phone_number: "",
  emergency_number: "112",
  working_hours: "",
  welcome_message: "",
  email: "",
  address: "",
  investor_relations_email: "",
  investor_relations_phone: "",
  demo_mode: false,
  content: null,
};

type Ctx = { brand: Branding; loaded: boolean; reload: () => Promise<void> };

const BrandContext = createContext<Ctx>({ brand: DEFAULT_BRANDING, loaded: false, reload: async () => {} });

const HEX = /^#[0-9a-fA-F]{6}$/;

export function BrandProvider({ children }: { children: React.ReactNode }) {
  const [brand, setBrand] = useState<Branding>(DEFAULT_BRANDING);
  const [loaded, setLoaded] = useState(false);

  const reload = useCallback(
    () =>
      api<Branding>("/public/settings")
        .then((data) => setBrand({ ...DEFAULT_BRANDING, ...data }))
        .catch(() => {
          /* keep defaults if the backend is unreachable */
        })
        .finally(() => setLoaded(true)),
    [],
  );

  useEffect(() => {
    let cancelled = false;
    api<Branding>("/public/settings")
      .then((data) => !cancelled && setBrand({ ...DEFAULT_BRANDING, ...data }))
      .catch(() => {})
      .finally(() => !cancelled && setLoaded(true));
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    const root = document.documentElement;
    if (HEX.test(brand.primary_color)) root.style.setProperty("--brand-primary", brand.primary_color);
    if (HEX.test(brand.accent_color)) root.style.setProperty("--brand-accent", brand.accent_color);
    document.title = brand.company_name;
  }, [brand]);

  return <BrandContext.Provider value={{ brand, loaded, reload }}>{children}</BrandContext.Provider>;
}

export function useBrand() {
  return useContext(BrandContext);
}
