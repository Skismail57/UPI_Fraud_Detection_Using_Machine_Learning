import { cn } from "@/lib/utils";
import type { ReactNode } from "react";

export function Card({
  children,
  className,
  title,
  action,
}: {
  children: ReactNode;
  className?: string;
  title?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <section className={cn("panel panel-pad edge-glow transition-shadow duration-300 hover:shadow-glow", className)}>
      {(title || action) && (
        <header className="mb-4 flex items-center justify-between gap-3">
          <h3 className="text-sm font-semibold tracking-tight text-ink">{title}</h3>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}
