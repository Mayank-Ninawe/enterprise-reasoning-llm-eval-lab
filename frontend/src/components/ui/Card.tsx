import type { HTMLAttributes, ReactNode } from "react";
import "./ui.css";

interface CardProps extends HTMLAttributes<HTMLDivElement> {
  interactive?: boolean;
  selected?: boolean;
  padded?: boolean;
  children: ReactNode;
}

export function Card({
  interactive = false,
  selected = false,
  padded = true,
  className = "",
  children,
  ...props
}: CardProps) {
  const classes = [
    "rt-card",
    interactive ? "rt-card-interactive" : "",
    selected ? "rt-card-selected" : "",
    padded ? "rt-card-pad" : "",
    className,
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <div className={classes} {...props}>
      {children}
    </div>
  );
}
