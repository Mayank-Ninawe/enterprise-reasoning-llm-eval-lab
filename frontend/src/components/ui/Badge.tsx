import type { ReactNode } from "react";
import "./ui.css";

export type BadgeTone = "neutral" | "success" | "warning" | "error" | "info" | "demo";

interface BadgeProps {
  tone?: BadgeTone;
  dot?: boolean;
  children: ReactNode;
  className?: string;
}

export function Badge({
  tone = "neutral",
  dot = false,
  children,
  className = "",
}: BadgeProps) {
  return (
    <span className={`rt-badge rt-badge-${tone} ${className}`.trim()}>
      {dot && <span className="rt-badge-dot" aria-hidden="true" />}
      {children}
    </span>
  );
}
