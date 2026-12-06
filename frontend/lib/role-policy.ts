export type PolicyRole =
  | "city_administrator"
  | "pollution_control_officer"
  | "field_inspector"
  | "citizen";

export const ANALYST_ROLES: readonly PolicyRole[] = [
  "city_administrator",
  "pollution_control_officer",
];

export function isAnalystRole(role: string | null | undefined): boolean {
  return !!role && (ANALYST_ROLES as readonly string[]).includes(role);
}

export const ANALYST_ONLY_MODULES: Record<string, ReadonlySet<string>> = {
  intelligence: new Set(["analytics", "simulator"]),
  ai: new Set(["agents"]),
};

export function isAnalystOnlyModule(page: string, moduleId: string): boolean {
  return ANALYST_ONLY_MODULES[page]?.has(moduleId) ?? false;
}
