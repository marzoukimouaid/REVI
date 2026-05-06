import type { HTMLAttributes } from "react";
import { cn } from "../../utils/cn";

export interface CardProps extends HTMLAttributes<HTMLDivElement> {
  variant?: "default" | "panel";
}

export function Card({ className, variant = "default", ...props }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-card border border-border bg-surface",
        variant === "panel" && "rounded-panel shadow-panel",
        className
      )}
      {...props}
    />
  );
}
