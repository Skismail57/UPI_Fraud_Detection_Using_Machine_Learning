"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import { DECISIONS, type Decision } from "@/lib/api";
import { DECISION_META } from "@/components/DecisionChip";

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

export function DecisionDonut({ data }: { data: DecisionSlice[] }) {
  const slices = data.filter((d) => d.value > 0);
  const total = slices.reduce((s, d) => s + d.value, 0) || 1;

  return (
    <ResponsiveContainer width="100%" height={260}>
      <PieChart>
        <Pie
          data={slices}
          dataKey="value"
          nameKey="decision"
          innerRadius={62}
          outerRadius={92}
          paddingAngle={3}
          stroke="none"
        >
          {slices.map((d) => (
            <Cell key={d.decision} fill={DECISION_COLOR[d.decision]} />
          ))}
        </Pie>
        <Tooltip
          contentStyle={{
            background: "rgba(14,22,33,0.94)",
            border: "1px solid rgba(255,255,255,0.1)",
            borderRadius: 10,
            fontSize: 12,
            color: "#E8EEF2",
          }}
          formatter={(value: number, name) => [
            `${((value / total) * 100).toFixed(1)}%`,
            DECISION_META[name as Decision]?.label ?? name,
          ]}
        />
      </PieChart>
    </ResponsiveContainer>
  );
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
