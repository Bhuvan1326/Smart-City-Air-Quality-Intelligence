"use client";

import { getAQICategory, type AQICategoryKey } from "@/lib/utils";

export interface AQIStatusBadgeProps {
  aqi?: number | null;
  category?: AQICategoryKey;
  size?: "sm" | "md" | "lg";
  showValue?: boolean;
  disabled?: boolean;
  className?: string;
}

const SIZE_CLASSES: Record<NonNullable<AQIStatusBadgeProps["size"]>, string> = {
  sm: "text-[10px] px-1.5 py-0.5 gap-1",
  md: "text-xs px-2 py-0.5 gap-1.5",
  lg: "text-sm px-3 py-1 gap-2",
};

const DOT_SIZE_CLASSES: Record<NonNullable<AQIStatusBadgeProps["size"]>, string> = {
  sm: "w-1.5 h-1.5",
  md: "w-2 h-2",
  lg: "w-2.5 h-2.5",
};

export function AQIStatusBadge({
  aqi,
  category,
  size = "md",
  showValue = false,
  disabled = false,
  className = "",
}: AQIStatusBadgeProps) {
  const resolvedAqi = aqi ?? (category ? categoryMidpoint(category) : 0);
  const { label, bgColor, textColor, borderColor, color } = getAQICategory(resolvedAqi);

  return (
    <span
      title={label}
      className={[
        "inline-flex items-center rounded-full font-medium border transition-colors",
        SIZE_CLASSES[size],
        disabled
          ? "bg-muted text-muted-foreground border-border opacity-60"
          : `${bgColor} ${textColor} ${borderColor} hover:brightness-95 dark:hover:brightness-110`,
        className,
      ].join(" ")}
    >
      <span
        className={`inline-block rounded-full ${DOT_SIZE_CLASSES[size]}`}
        style={{ backgroundColor: disabled ? undefined : color }}
        aria-hidden="true"
      />
      {showValue && resolvedAqi != null && <span className="font-semibold">{resolvedAqi}</span>}
      <span>{label}</span>
    </span>
  );
}

function categoryMidpoint(category: AQICategoryKey): number {
  const midpoints: Record<AQICategoryKey, number> = {
    good: 25,
    moderate: 75,
    sensitive: 125,
    unhealthy: 175,
    very_unhealthy: 250,
    hazardous: 350,
  };
  return midpoints[category];
}
