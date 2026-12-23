"use client";

import { useBrand } from "@/components/BrandProvider";

/** Shown on every page while the backend runs in demo mode. */
export function DemoBanner() {
  const { brand } = useBrand();
  if (!brand.demo_mode) return null;
  return (
    <div role="note" className="bg-amber-100 px-4 py-1.5 text-center text-sm font-medium text-amber-900">
      Demo - sample data. Customers, policies and prices are made up.
    </div>
  );
}
