import type { HTMLAttributes } from "react";
import { cn } from "../../utils/cn";

export interface BadgeProps extends HTMLAttributes<HTMLSpanElement> {
  tone?: "default" | "blue" | "red" | "yellow" | "green" | "purple";
}

export function Badge({ className, tone = "default", ...props }: BadgeProps) {
  const toneClass = {
    default: "bg-surface-2 text-text-muted border-border",
    blue: "bg-[rgba(61,142,248,0.12)] text-blue border-blue/40",
    red: "bg-[rgba(240,82,82,0.12)] text-red border-red/40",
    yellow: "bg-[rgba(240,180,41,0.12)] text-yellow border-yellow/40",
    green: "bg-[rgba(0,229,160,0.12)] text-accent border-accent/40",
    purple: "bg-[rgba(167,139,250,0.12)] text-purple border-purple/40"
  }[tone];

  return (
    <span
      className={cn(
        "inline-flex items-center rounded-tag border px-2 py-0.5 text-xs font-medium",
        toneClass,
        className
      )}
      {...props}
    />
  );
}
