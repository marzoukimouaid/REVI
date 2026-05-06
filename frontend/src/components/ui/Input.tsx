import type { InputHTMLAttributes } from "react";
import { cn } from "../../utils/cn";

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {}

export function Input({ className, ...props }: InputProps) {
  return (
    <input
      className={cn(
        "h-10 rounded-btn border border-border bg-surface-2 px-3 text-sm text-text",
        "placeholder:text-text-dim focus:outline-none focus:border-border-bright",
        className
      )}
      {...props}
    />
  );
}
