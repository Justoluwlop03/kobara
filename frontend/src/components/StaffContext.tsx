"use client";

import { createContext, useContext } from "react";

import type { Staff, StaffRole } from "@/lib/types";

export const StaffContext = createContext<Staff | null>(null);

export function useStaff(): Staff {
  const s = useContext(StaffContext);
  if (!s) throw new Error("useStaff must be used inside the staff dashboard");
  return s;
}

/** Mirrors the backend role rules. Admin can do everything. */
export function can(role: StaffRole, area: "chats" | "quotes" | "claims" | "renewals" | "admin"): boolean {
  if (role === "admin") return true;
  if (area === "chats") return true;
  if (area === "quotes" || area === "renewals") return role === "agent";
  if (area === "claims") return role === "claims_officer";
  return false;
}
