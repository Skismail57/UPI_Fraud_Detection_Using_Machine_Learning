"use client";

import { Cell, Pie, PieChart, ResponsiveContainer, Tooltip } from "recharts";
import type { Decision } from "@/lib/api";
import { DECISION_META } from "@/components/DecisionChip";
import { DECISION_COLOR, type DecisionSlice } from "./decisions";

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
