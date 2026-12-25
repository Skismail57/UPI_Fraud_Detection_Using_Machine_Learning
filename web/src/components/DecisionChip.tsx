import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  KeyRound,
  type LucideIcon,
} from "lucide-react";
import type { Decision } from "@/lib/api";
import type { Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

/**
 * Single source of truth for how each graded decision is presented.
 * `tone` maps to the semantic palette; the icon guarantees the meaning is never
 * conveyed by colour alone.
 */
export const DECISION_META: Record<
  Decision,
  { label: string; tone: Tone; chip: string; description: string; icon: LucideIcon }
> = {
  APPROVE: {
    label: "Approve",
    tone: "success",
    chip: "border-success/30 bg-success/10 text-success",
    description: "Low risk — the payment is allowed to proceed.",
    icon: CheckCircle2,
  },
  WARN: {
    label: "Warn",
    tone: "warning",
    chip: "border-warning/30 bg-warning/10 text-warning",
    description: "Elevated risk — allow but show the payer a caution.",
    icon: AlertTriangle,
  },
  STEP_UP: {
    label: "Step-up",
    tone: "warning",
    chip: "border-warning/30 bg-warning/10 text-warning",
    description: "Require extra authentication before releasing funds.",
    icon: KeyRound,
  },
  HOLD: {
    label: "Hold",
    tone: "danger",
    chip: "border-danger/30 bg-danger/10 text-danger",
    description: "Pause the payment for analyst review.",
    icon: Clock,
  },
  BLOCK: {
    label: "Block",
    tone: "danger",
    chip: "border-danger/30 bg-danger/10 text-danger",
    description: "High risk — the payment is blocked outright.",
    icon: Ban,
  },
};

export function DecisionChip({
  decision,
  className,
  withIcon = true,
}: {
  decision: Decision;
  className?: string;
  withIcon?: boolean;
}) {
  const meta = DECISION_META[decision];
  const Icon = meta.icon;
  return (
    <span
      className={cn(
        "chip font-semibold uppercase tracking-wide",
        meta.chip,
        className,
      )}
    >
      {withIcon && <Icon className="h-3 w-3" />}
      {meta.label}
    </span>
  );
}
