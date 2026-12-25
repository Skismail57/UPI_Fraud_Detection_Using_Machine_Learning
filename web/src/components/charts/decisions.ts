import { DECISIONS, type Decision } from "@/lib/api";

/**
 * Pure decision helpers with **no chart library import**, so pages that only
 * need the colours or the slice maths stay free of the (heavy) recharts bundle.
 * The chart component lives in `DecisionDonut.tsx`.
 */

/** Semantic colours — green (approve) → amber (warn/step-up) → red (hold/block). */
export const DECISION_COLOR: Record<Decision, string> = {
  APPROVE: "#2EA36B",
  WARN: "#E5A100",
  STEP_UP: "#C98A00",
  HOLD: "#D64545",
  BLOCK: "#9E3232",
};

export interface DecisionSlice {
  decision: Decision;
  value: number;
}

/** Full ordered list (incl. zero counts) for legends / summaries. */
export function decisionSlices(
  decisions: Record<Decision, number> | undefined,
): DecisionSlice[] {
  if (!decisions) return [];
  return DECISIONS.map((decision) => ({
    decision,
    value: decisions[decision] ?? 0,
  }));
}
