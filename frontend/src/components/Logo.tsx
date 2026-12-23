"use client";

import { useBrand } from "@/components/BrandProvider";

export function Logo({ light = false }: { light?: boolean }) {
  const { brand } = useBrand();
  const initials = brand.company_name
    .split(/\s+/)
    .slice(0, 2)
    .map((w) => w[0])
    .join("")
    .toUpperCase();
  return (
    <span className="flex min-w-0 items-center gap-2.5">
      {brand.logo_url ? (
        // eslint-disable-next-line @next/next/no-img-element -- logo URL is set at runtime in Settings
        <img src={brand.logo_url} alt="" className="h-9 w-auto max-w-32 object-contain" />
      ) : (
        <span
          aria-hidden
          className={`grid h-9 w-9 place-items-center rounded-lg text-sm font-bold ${
            light ? "bg-white text-brand" : "bg-brand text-white"
          }`}
        >
          {initials}
        </span>
      )}
      <span className={`whitespace-nowrap text-base font-bold tracking-tight sm:text-lg ${light ? "text-white" : "text-brand"}`}>{brand.company_name}</span>
    </span>
  );
}
