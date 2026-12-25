"use client";

import { useState } from "react";
import {
  Activity,
  Gauge,
  ShieldAlert,
  Timer,
  type LucideIcon,
} from "lucide-react";
import { useOverview, useRealtime } from "@/lib/hooks";
import { useLive } from "@/lib/store";
import { DECISIONS, type Decision } from "@/lib/api";
import { DECISION_META } from "@/components/DecisionChip";
import { DECISION_COLOR } from "@/components/charts/DecisionDonut";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { LiveFeed } from "@/components/LiveFeed";
import { TransactionDetail } from "@/components/TransactionDetail";
import { cn } from "@/lib/utils";

const FILTERS: { key: "ALL" | Decision; label: string }[] = [
  { key: "ALL", label: "All" },
  ...DECISIONS.map((d) => ({ key: d, label: DECISION_META[d].label })),
];

export default function LiveMonitorPage() {
  const [filter, setFilter] = useState<"ALL" | Decision>("ALL");
  const [selected, setSelected] = useState<string | null>(null);
  const { data: overview } = useOverview();
  const { data: realtime } = useRealtime();
  const connected = useLive((s) => s.connected);
  const feedLen = useLive((s) => s.feed.length);

  return (
    <>
      <PageHeader
        eyebrow="Monitor"
        title="Live Monitor"
        description="Every transaction scored in real time, pushed over a WebSocket stream."
        action={
          <span
            className={cn(
              "chip",
              connected
                ? "border-success/30 bg-success/10 text-success"
                : "border-warning/30 bg-warning/10 text-warning",
            )}
          >
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-current" />
            {connected ? "Streaming" : "Reconnecting"}
          </span>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <Mini icon={Activity} label="In Feed" value={feedLen.toLocaleString("en-IN")} />
        <Mini
          icon={ShieldAlert}
          label="Fraud Rate"
          value={`${(((realtime?.fraud_rate ?? overview?.fraud_rate) ?? 0) * 100).toFixed(2)}%`}
        />
        <Mini
          icon={Gauge}
          label="Payments / s"
          value={(realtime?.payments_per_sec ?? 0).toFixed(1)}
        />
        <Mini
          icon={Timer}
          label="p95 Latency"
          value={`${(realtime?.p95_latency_ms ?? 0).toFixed(0)} ms`}
        />
      </div>

      <Card className="mt-4">
        <div className="mb-4 flex flex-wrap gap-2">
          {FILTERS.map((f) => {
            const active = filter === f.key;
            return (
              <button
                key={f.key}
                onClick={() => setFilter(f.key)}
                className={cn(
                  "inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition",
                  active
                    ? "border-brand/40 bg-brand/15 text-ink"
                    : "border-line/10 text-muted hover:bg-line/5",
                )}
              >
                {f.key !== "ALL" && (
                  <span
                    className="h-2 w-2 rounded-full"
                    style={{ backgroundColor: DECISION_COLOR[f.key] }}
                  />
                )}
                {f.label}
              </button>
            );
          })}
        </div>
        <LiveFeed
          limit={120}
          filter={(t) => filter === "ALL" || t.decision === filter}
          onSelect={(t) => setSelected(t.id)}
        />
      </Card>

      <TransactionDetail id={selected} onClose={() => setSelected(null)} />
    </>
  );
}

function Mini({
  icon: Icon,
  label,
  value,
}: {
  icon: LucideIcon;
  label: string;
  value: string;
}) {
  return (
    <div className="glass flex items-center gap-3 p-4">
      <span className="rounded-xl bg-brand/15 p-2 text-brand">
        <Icon className="h-5 w-5" />
      </span>
      <div className="min-w-0">
        <p className="eyebrow">{label}</p>
        <p className="truncate font-mono text-lg text-ink">{value}</p>
      </div>
    </div>
  );
}
