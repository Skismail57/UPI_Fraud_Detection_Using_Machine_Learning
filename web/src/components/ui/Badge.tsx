import { cn } from "@/lib/utils";
import type { LucideIcon } from "lucide-react";

export type Tone = "brand" | "success" | "warning" | "danger" | "muted";

const TONE: Record<Tone, string> = {
  brand: "text-brand bg-brand/10 border-brand/25",
  success: "text-success bg-success/10 border-success/25",
  warning: "text-warning bg-warning/10 border-warning/25",
  danger: "text-danger bg-danger/10 border-danger/25",
  muted: "text-muted bg-line/5 border-hairline",
};

export function Badge({
  children,
  tone = "muted",
  className,
  icon: Icon,
}: {
  children: React.ReactNode;
  tone?: Tone;
  className?: string;
  icon?: LucideIcon;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-medium uppercase tracking-wide",
        TONE[tone],
        className,
      )}
    >
      {Icon && <Icon className="h-3 w-3" />}
      {children}
    </span>
  );
}
