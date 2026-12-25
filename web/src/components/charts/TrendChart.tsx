"use client";

import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { TimeseriesPoint } from "@/lib/api";

// Fixed semantic hexes: teal for volume, red for fraud. Readable on both themes.
const BRAND = "#0F9D8A";
const DANGER = "#D64545";
const GRID = "rgba(148,163,184,0.16)";
const AXIS = "#7C8FA1";

export function TrendChart({ data }: { data: TimeseriesPoint[] }) {
  const rows = data.map((p) => ({
    time: new Date(p.ts).toLocaleTimeString("en-IN", {
      hour: "2-digit",
      minute: "2-digit",
    }),
    total: p.total,
    fraud: p.fraud,
    blocked: p.blocked,
  }));

  return (
    <ResponsiveContainer width="100%" height={260}>
      <AreaChart data={rows} margin={{ top: 8, right: 8, left: -18, bottom: 0 }}>
        <defs>
          <linearGradient id="gTotal" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={BRAND} stopOpacity={0.35} />
            <stop offset="100%" stopColor={BRAND} stopOpacity={0} />
          </linearGradient>
          <linearGradient id="gFraud" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={DANGER} stopOpacity={0.35} />
            <stop offset="100%" stopColor={DANGER} stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid stroke={GRID} vertical={false} />
        <XAxis dataKey="time" stroke={AXIS} fontSize={11} tickLine={false} axisLine={false} />
        <YAxis stroke={AXIS} fontSize={11} tickLine={false} axisLine={false} />
        <Tooltip
          contentStyle={{
            background: "rgba(14,22,33,0.94)",
            border: "1px solid rgba(255,255,255,0.1)",
            borderRadius: 12,
            fontSize: 12,
            color: "#E8EEF2",
            backdropFilter: "blur(8px)",
          }}
          labelStyle={{ color: "#9AAAB8" }}
        />
        <Area type="monotone" dataKey="total" stroke={BRAND} strokeWidth={2} fill="url(#gTotal)" name="Total" />
        <Area type="monotone" dataKey="fraud" stroke={DANGER} strokeWidth={2} fill="url(#gFraud)" name="Fraud" />
      </AreaChart>
    </ResponsiveContainer>
  );
}
