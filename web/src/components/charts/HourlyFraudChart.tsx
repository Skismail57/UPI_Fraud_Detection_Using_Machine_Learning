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

export interface HourlyPoint {
  hour: string;
  rate: number;
  total: number;
}

/** Fraud-rate-by-hour bar chart (lazy-loaded so recharts stays off the route chunk). */
export function HourlyFraudChart({ data }: { data: HourlyPoint[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid stroke="rgba(148,163,184,0.16)" vertical={false} />
        <XAxis dataKey="hour" stroke="#7C8FA1" fontSize={10} tickLine={false} axisLine={false} />
        <YAxis stroke="#7C8FA1" fontSize={11} tickLine={false} axisLine={false} />
        <Tooltip
          cursor={{ fill: "rgba(15,157,138,0.08)" }}
          contentStyle={{
            background: "rgba(14,22,33,0.94)",
            border: "1px solid rgba(255,255,255,0.1)",
            borderRadius: 12,
            fontSize: 12,
            color: "#E8EEF2",
          }}
          labelStyle={{ color: "#9AAAB8" }}
        />
        <Bar dataKey="rate" fill="#D64545" radius={[6, 6, 0, 0]} name="Fraud %" />
      </BarChart>
    </ResponsiveContainer>
  );
}
