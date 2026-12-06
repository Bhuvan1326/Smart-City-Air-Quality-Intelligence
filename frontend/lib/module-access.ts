"use client";

import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { useAuthStore, type UserRole } from "@/lib/store/auth";
import { isAnalystOnlyModule, isAnalystRole } from "@/lib/role-policy";

const CITIZEN_RESTRICTED_MODULES = {
  operations: new Set(["enforcement", "officer"]),
  intelligence: new Set(["analytics"]),
  administration: new Set(["admin"]),
  ai: new Set<string>(),
} as const;

export type GuardedPage = keyof typeof CITIZEN_RESTRICTED_MODULES;

export function isModuleAllowed(
  page: GuardedPage,
  moduleId: string,
  role: UserRole | null | undefined,
): boolean {
  if (isAnalystOnlyModule(page, moduleId) && !isAnalystRole(role)) return false;
  if (role !== "citizen") return true;
  return !(CITIZEN_RESTRICTED_MODULES[page] as ReadonlySet<string>).has(moduleId);
}

export function filterModulesForRole<T extends { id: string }>(
  page: GuardedPage,
  modules: readonly T[],
  role: UserRole | null | undefined,
): T[] {
  return modules.filter((m) => isModuleAllowed(page, m.id, role));
}

export function useModuleAccessGuard(
  page: GuardedPage,
  activeModuleId: string,
  fallbackModuleId: string,
) {
  const router = useRouter();
  const user = useAuthStore((s) => s.user);
  const hasHydrated = useAuthStore((s) => s.hasHydrated);

  useEffect(() => {
    if (!hasHydrated) return;
    if (!isModuleAllowed(page, activeModuleId, user?.role)) {
      router.replace(`/dashboard/${page}?module=${fallbackModuleId}`);
    }
  }, [hasHydrated, user?.role, activeModuleId, page, fallbackModuleId, router]);
}
