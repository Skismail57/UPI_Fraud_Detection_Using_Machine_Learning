"use client";

import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

export interface ThreatTypePoint {
  type: string;
  count: number;
}

/** Threat-indicator counts by type (lazy-loaded so recharts stays off the route chunk). */
export function ThreatTypeChart({ data }: { data: ThreatTypePoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={220}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="#1E2A4A" vertical={false} />
        <XAxis
          dataKey="type"
          stroke="#5F7397"
          fontSize={11}
          tickLine={false}
          axisLine={false}
        />
        <YAxis
          stroke="#5F7397"
          fontSize={11}
          tickLine={false}
          axisLine={false}
          allowDecimals={false}
        />
        <Tooltip
          cursor={{ fill: "rgba(59,130,246,0.08)" }}
          contentStyle={{
            background: "rgba(10,17,40,0.92)",
            border: "1px solid rgba(255,255,255,0.1)",
            borderRadius: 12,
            fontSize: 12,
          }}
          labelStyle={{ color: "#9DB0CC" }}
        />
        <Bar dataKey="count" fill="#3B82F6" radius={[6, 6, 0, 0]} name="Count" />
      </BarChart>
    </ResponsiveContainer>
  );
}
