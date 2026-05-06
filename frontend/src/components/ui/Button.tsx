import type { ButtonHTMLAttributes } from "react";
import { cn } from "../../utils/cn";

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: "primary" | "ghost" | "outline";
  size?: "sm" | "md" | "lg";
}

export function Button({
  className,
  variant = "primary",
  size = "md",
  ...props
}: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center rounded-btn font-medium transition",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-accent",
        "disabled:opacity-50 disabled:pointer-events-none",
        variant === "primary" &&
          "bg-accent text-black hover:bg-[#00f7ad] shadow-glow",
        variant === "outline" &&
          "border border-border text-text hover:border-border-bright",
        variant === "ghost" && "text-text-muted hover:text-text",
        size === "sm" && "px-3 py-1.5 text-sm",
        size === "md" && "px-4 py-2 text-sm",
        size === "lg" && "px-5 py-2.5 text-base",
        className
      )}
      {...props}
    />
  );
}
