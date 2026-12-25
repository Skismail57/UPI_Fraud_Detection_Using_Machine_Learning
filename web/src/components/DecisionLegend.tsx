import { DECISIONS, type Decision } from "@/lib/api";
import { DECISION_META } from "./DecisionChip";
import { DECISION_COLOR } from "./charts/DecisionDonut";

/** Ordered legend for the five graded decisions — colour paired with icon + label. */
export function DecisionLegend({
  decisions,
  className,
}: {
  decisions: Record<Decision, number>;
  className?: string;
}) {
  return (
    <div
      className={
        className ??
        "mt-3 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-5"
      }
    >
      {DECISIONS.map((decision) => {
        const meta = DECISION_META[decision];
        const Icon = meta.icon;
        return (
          <div
            key={decision}
            className="rounded-lg border border-line/[0.06] bg-line/[0.02] px-2.5 py-2"
          >
            <div className="flex items-center gap-1.5 text-[11px] text-muted">
              <span
                className="h-2 w-2 shrink-0 rounded-full"
                style={{ backgroundColor: DECISION_COLOR[decision] }}
              />
              <Icon className="h-3 w-3 shrink-0" style={{ color: DECISION_COLOR[decision] }} />
              <span className="truncate">{meta.label}</span>
            </div>
            <p className="mt-1 font-mono text-sm text-ink">
              {(decisions[decision] ?? 0).toLocaleString("en-IN")}
            </p>
          </div>
        );
      })}
    </div>
  );
}
