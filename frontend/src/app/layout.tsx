import type { Metadata, Viewport } from "next";
import { Plus_Jakarta_Sans } from "next/font/google";

import { BrandProvider } from "@/components/BrandProvider";
import { DemoBanner } from "@/components/DemoBanner";

import "./globals.css";

const jakarta = Plus_Jakarta_Sans({
  subsets: ["latin"],
  variable: "--font-jakarta",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Kobara Insurance",
  description: "Insurance answers, quotes, claims and renewals, any time of day.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#0F2A4A",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en" className={jakarta.variable}>
      <body className="min-h-screen">
        <BrandProvider>
          <DemoBanner />
          {children}
        </BrandProvider>
      </body>
    </html>
  );
}
