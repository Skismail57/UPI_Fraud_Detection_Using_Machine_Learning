"use client";

import { useEffect } from "react";
import { motion, useMotionValue, useSpring, useTransform } from "framer-motion";
import type { LucideIcon } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Tone } from "./Badge";

const TONE_TEXT: Record<Tone, string> = {
  brand: "text-brand",
  success: "text-success",
  warning: "text-warning",
  danger: "text-danger",
  muted: "text-muted",
};

export function StatCard({
  label,
  value,
  suffix,
  prefix,
  decimals = 0,
  tone = "brand",
  delta,
  icon: Icon,
}: {
  label: string;
  value: number;
  suffix?: string;
  prefix?: string;
  decimals?: number;
  tone?: Tone;
  delta?: { value: number; positive?: boolean };
  icon?: LucideIcon;
}) {
  const raw = useMotionValue(0);
  const spring = useSpring(raw, { stiffness: 90, damping: 20 });
  const text = useTransform(spring, (v) =>
    v.toLocaleString("en-IN", {
      minimumFractionDigits: decimals,
      maximumFractionDigits: decimals,
    }),
  );

  useEffect(() => {
    raw.set(value);
  }, [value, raw]);

  return (
    <div className="panel panel-pad card-shine glass-hover flex flex-col gap-3">
      <div className="flex items-start justify-between">
        <span className="eyebrow">{label}</span>
        {Icon && (
          <span className={cn("rounded-lg border border-hairline p-1.5", TONE_TEXT[tone])}>
            <Icon className="h-4 w-4" />
          </span>
        )}
      </div>
      <div className="flex items-baseline gap-1">
        {prefix && <span className="text-lg text-muted">{prefix}</span>}
        <motion.span
          className={cn("font-mono text-3xl font-semibold tracking-tight", TONE_TEXT[tone])}
        >
          {text}
        </motion.span>
        {suffix && <span className="text-lg text-muted">{suffix}</span>}
      </div>
      {delta && (
        <div
          className={cn(
            "text-xs font-medium",
            delta.positive ? "text-success" : "text-danger",
          )}
        >
          {delta.positive ? "▲" : "▼"} {Math.abs(delta.value).toFixed(2)}% vs. yesterday
        </div>
      )}
    </div>
  );
}
