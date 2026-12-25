"use client";

import dynamic from "next/dynamic";
import {
  Activity,
  Ban,
  Clock,
  ShieldAlert,
  Target,
  Wallet,
  TrendingUp,
} from "lucide-react";
import { useHealth, useMerchants, useModels, useOverview, useTimeseries } from "@/lib/hooks";
import { useLive } from "@/lib/store";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";
import { Badge } from "@/components/ui/Badge";
import { ChartFallback } from "@/components/charts/ChartFallback";
import { decisionSlices } from "@/components/charts/decisions";
import { DecisionLegend } from "@/components/DecisionLegend";
import { LiveFeed } from "@/components/LiveFeed";
import { formatINR, formatNumber } from "@/lib/utils";

// Charts are code-split: the shell paints first, recharts loads after.
const TrendChart = dynamic(
  () => import("@/components/charts/TrendChart").then((m) => m.TrendChart),
  { ssr: false, loading: () => <ChartFallback height={260} /> },
);
const DecisionDonut = dynamic(
  () => import("@/components/charts/DecisionDonut").then((m) => m.DecisionDonut),
  { ssr: false, loading: () => <ChartFallback height={260} /> },
);

export default function CommandCenterPage() {
  const { data: overview } = useOverview();
  const { data: series } = useTimeseries(60);
  const { data: models } = useModels();
  const { data: merchants } = useMerchants(6);
  const { data: health } = useHealth();
  const connected = useLive((s) => s.connected);

  const slices = decisionSlices(overview?.decisions);

  return (
    <>
      <PageHeader
        eyebrow="Overview"
        title="Command Center"
        description="Live fraud posture across the UPI network — volume, risk, model health and the real-time transaction stream."
        action={
          <Badge tone={connected ? "success" : "warning"} icon={Activity}>
            {connected ? "Real-time" : "Connecting…"}
          </Badge>
        }
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label="Transactions"
          value={overview?.total_transactions ?? 0}
          icon={Wallet}
          tone="brand"
        />
        <StatCard
          label="Fraud Rate"
          value={(overview?.fraud_rate ?? 0) * 100}
          decimals={2}
          suffix="%"
          icon={ShieldAlert}
          tone="danger"
        />
        <StatCard
          label="Blocked"
          value={overview?.blocked_count ?? 0}
          icon={Ban}
          tone="danger"
        />
        <StatCard
          label="Avg Risk"
          value={(overview?.avg_risk ?? 0) * 100}
          decimals={1}
          suffix="%"
          icon={Target}
          tone="success"
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Detection Trend · last 60 min" className="lg:col-span-2">
          {series && series.length ? (
            <TrendChart data={series} />
          ) : (
            <Empty height={260} label="Collecting telemetry…" />
          )}
        </Card>
        <Card title="Decision Distribution">
          {overview ? (
            <>
              <DecisionDonut data={slices} />
              <DecisionLegend decisions={overview.decisions} />
            </>
          ) : (
            <Empty height={260} label="Awaiting decisions…" />
          )}
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card
          title="Live Transaction Stream"
          className="lg:col-span-2"
          action={
            <span className="flex items-center gap-1.5 text-[11px] text-muted">
              <Activity className="h-3.5 w-3.5 text-brand" /> streaming
            </span>
          }
        >
          <LiveFeed limit={9} />
        </Card>

        <div className="space-y-4">
          <Card title="Operational Queue">
            <div className="grid grid-cols-3 gap-2 text-center">
              <Queue label="Actions required" value={overview?.actions_required ?? 0} />
              <Queue label="Pending alerts" value={overview?.pending_alerts ?? 0} />
              <Queue label="Open cases" value={overview?.open_cases ?? 0} />
            </div>
            {overview && (
              <p className="mt-3 flex items-center gap-1.5 text-[11px] text-muted">
                <Clock className="h-3.5 w-3.5 text-brand" />
                rolling {overview.window_minutes} min · avg latency{" "}
                {overview.avg_latency_ms.toFixed(1)} ms
              </p>
            )}
          </Card>

          <Card title="Model Registry">
            <ul className="space-y-3">
              {(models ?? []).map((m) => (
                <li key={m.name}>
                  <div className="mb-1 flex items-center justify-between text-xs">
                    <span className="text-ink">{m.name}</span>
                    <span className={m.loaded ? "text-success" : "text-faint"}>
                      {m.loaded ? "loaded" : "unavailable"}
                    </span>
                  </div>
                  <div className="h-1.5 overflow-hidden rounded-full bg-line/5">
                    <div
                      className="h-full rounded-full bg-brand-grad"
                      style={{ width: m.loaded ? "100%" : "8%" }}
                    />
                  </div>
                  <p className="mt-1 text-[10px] text-faint">{m.type}</p>
                </li>
              ))}
            </ul>
            {health && (
              <div className="mt-4 flex items-center gap-2 text-[11px] text-muted">
                <Activity className="h-3.5 w-3.5 text-brand" />
                {health.models_loaded}/{health.models_total} models loaded ·{" "}
                {health.simulated ? "simulated feed" : "live ingest"}
              </div>
            )}
          </Card>

          <Card title="Top Merchants by Volume">
            <ul className="space-y-2.5">
              {(merchants ?? []).slice(0, 6).map((m) => (
                <li key={m.merchant} className="flex items-center justify-between text-sm">
                  <span className="truncate text-muted">{m.merchant}</span>
                  <span className="flex items-center gap-2">
                    <span className="font-mono text-xs text-ink">
                      {formatNumber(m.count)}
                    </span>
                    {m.fraud_count > 0 && (
                      <TrendingUp className="h-3.5 w-3.5 text-danger" />
                    )}
                    <span className="font-mono text-[11px] text-faint">
                      {formatINR(m.avg_amount)}
                    </span>
                  </span>
                </li>
              ))}
              {(merchants ?? []).length === 0 && (
                <li className="text-sm text-faint">No merchant data yet.</li>
              )}
            </ul>
          </Card>
        </div>
      </div>
    </>
  );
}

function Queue({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-line/[0.06] bg-line/[0.02] px-2 py-3">
      <p className="font-mono text-lg text-ink">{formatNumber(value)}</p>
      <p className="mt-0.5 text-[10px] uppercase tracking-wide text-faint">{label}</p>
    </div>
  );
}

function Empty({ height, label }: { height: number; label: string }) {
  return (
    <div className="grid place-items-center text-sm text-faint" style={{ height }}>
      {label}
    </div>
  );
}
