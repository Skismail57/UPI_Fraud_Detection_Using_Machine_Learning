"use client";

import { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Crosshair,
  Hash,
  ListChecks,
  Loader2,
  PlusCircle,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { ThreatIndicator } from "@/lib/api";
import { useCreateThreat, useThreats, useUpdateThreat } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

const THREAT_TYPES = ["upi_id", "device", "merchant", "ip", "bank_bin"] as const;

const TYPE_TONE: Record<string, Tone> = {
  upi_id: "brand",
  device: "warning",
  merchant: "brand",
  ip: "brand",
  bank_bin: "danger",
};

const typeTone = (t: string): Tone => TYPE_TONE[t] ?? "muted";

export default function ThreatPage() {
  const { data, isLoading, isError } = useThreats(50);
  const updateThreat = useUpdateThreat();

  const indicators = data?.indicators ?? [];
  const summary = data?.summary;

  const chartData = Object.entries(summary?.types ?? {}).map(([type, count]) => ({
    type,
    count,
  }));

  return (
    <>
      <PageHeader
        eyebrow="Investigate"
        title="Threat Intelligence"
        description="Aggregated reputation signals for UPI IDs, devices, merchants, IPs and bank BIN ranges."
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label="Total Indicators"
          value={summary?.total ?? indicators.length}
          icon={ListChecks}
          tone="brand"
        />
        <StatCard label="Active" value={summary?.active ?? 0} icon={Activity} tone="success" />
        <StatCard
          label="High Risk"
          value={summary?.high_risk ?? 0}
          icon={AlertTriangle}
          tone="danger"
        />
        <StatCard
          label="Total Hits"
          value={summary?.total_hits ?? 0}
          icon={Crosshair}
          tone="warning"
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Indicators by type" className="lg:col-span-1">
          {chartData.length === 0 ? (
            <div className="grid h-[220px] place-items-center text-sm text-faint">
              No indicators yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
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
          )}
        </Card>

        <AddIndicatorForm />
      </div>

      <Card title="Indicator feed" className="mt-4">
        {isError && (
          <p className="mb-3 text-sm text-muted">
            Backend offline — indicators will appear when the API reconnects.
          </p>
        )}
        {isLoading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-6 w-6 animate-spin text-brand" />
          </div>
        ) : indicators.length === 0 ? (
          <p className="py-14 text-center text-sm text-faint">No threat indicators yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-sm">
              <thead>
                <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                  <th className="py-2 pr-4 font-medium">Type</th>
                  <th className="py-2 pr-4 font-medium">Value</th>
                  <th className="py-2 pr-4 font-medium">Risk</th>
                  <th className="py-2 pr-4 font-medium">Source</th>
                  <th className="py-2 pr-4 font-medium">First seen</th>
                  <th className="py-2 pr-4 font-medium">Last seen</th>
                  <th className="py-2 pr-4 text-right font-medium">Hits</th>
                  <th className="py-2 text-right font-medium">State</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {indicators.map((ind) => (
                  <IndicatorRow
                    key={ind.id}
                    ind={ind}
                    updating={
                      updateThreat.isPending && updateThreat.variables?.id === ind.id
                    }
                    onToggle={(active) =>
                      updateThreat.mutate({ id: ind.id, body: { active } })
                    }
                  />
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function IndicatorRow({
  ind,
  updating,
  onToggle,
}: {
  ind: ThreatIndicator;
  updating: boolean;
  onToggle: (active: boolean) => void;
}) {
  const tone = ind.risk >= 0.7 ? "bg-danger" : ind.risk >= 0.4 ? "bg-warning" : "bg-brand";
  const fmt = (s: string) => {
    const d = new Date(s);
    return isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN");
  };

  return (
    <tr className="hover:bg-white/[0.02]">
      <td className="py-2.5 pr-4">
        <Badge tone={typeTone(ind.type)}>{ind.type}</Badge>
      </td>
      <td className="max-w-[240px] truncate py-2.5 pr-4 font-mono text-xs text-ink">
        {ind.value}
      </td>
      <td className="py-2.5 pr-4">
        <span className="flex items-center gap-2">
          <span className="h-1.5 w-14 overflow-hidden rounded-full bg-white/10">
            <span
              className={cn("block h-full rounded-full", tone)}
              style={{ width: `${Math.min(100, Math.max(0, ind.risk * 100))}%` }}
            />
          </span>
          <span className="font-mono text-[11px] text-muted">
            {(ind.risk * 100).toFixed(0)}%
          </span>
        </span>
      </td>
      <td className="max-w-[160px] truncate py-2.5 pr-4 text-muted">{ind.source || "—"}</td>
      <td className="py-2.5 pr-4 text-[11px] text-faint">{fmt(ind.first_seen)}</td>
      <td className="py-2.5 pr-4 text-[11px] text-faint">{fmt(ind.last_seen)}</td>
      <td className="py-2.5 pr-4 text-right font-mono text-muted">{ind.hits}</td>
      <td className="py-2.5 text-right">
        <button
          onClick={() => onToggle(!ind.active)}
          disabled={updating}
          className={cn(
            "chip disabled:opacity-60",
            ind.active
              ? "border-success/25 bg-success/10 text-success"
              : "border-hairline bg-white/5 text-faint",
          )}
        >
          {updating ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <span
              className={cn(
                "h-1.5 w-1.5 rounded-full",
                ind.active ? "bg-success" : "bg-faint",
              )}
            />
          )}
          {ind.active ? "active" : "paused"}
        </button>
      </td>
    </tr>
  );
}

function AddIndicatorForm() {
  const createThreat = useCreateThreat();
  const [type, setType] = useState<string>(THREAT_TYPES[0]);
  const [value, setValue] = useState("");
  const [risk, setRisk] = useState("0.7");
  const [source, setSource] = useState("");

  const riskNum = Number(risk);
  const valid =
    value.trim().length > 0 &&
    source.trim().length > 0 &&
    risk.trim().length > 0 &&
    !Number.isNaN(riskNum) &&
    riskNum >= 0 &&
    riskNum <= 1;

  return (
    <Card title="Add indicator" className="lg:col-span-2">
      <form
        className="grid grid-cols-1 gap-3 sm:grid-cols-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (!valid || createThreat.isPending) return;
          createThreat.mutate(
            {
              type,
              value: value.trim(),
              risk: riskNum,
              source: source.trim(),
            },
            {
              onSuccess: () => {
                setValue("");
                setSource("");
                setRisk("0.7");
              },
            },
          );
        }}
      >
        <label className="block">
          <span className="eyebrow mb-1 block">Type</span>
          <select value={type} onChange={(e) => setType(e.target.value)} className="input">
            {THREAT_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
        </label>
        <label className="block">
          <span className="eyebrow mb-1 block">Risk (0 – 1)</span>
          <input
            type="number"
            min={0}
            max={1}
            step={0.01}
            value={risk}
            onChange={(e) => setRisk(e.target.value)}
            className="input"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="eyebrow mb-1 block">Value</span>
          <input
            value={value}
            onChange={(e) => setValue(e.target.value)}
            placeholder="e.g. 203.0.113.42 or fraud-example.com"
            className="input"
          />
        </label>
        <label className="block sm:col-span-2">
          <span className="eyebrow mb-1 block">Source</span>
          <input
            value={source}
            onChange={(e) => setSource(e.target.value)}
            placeholder="e.g. internal-feed / partner"
            className="input"
          />
        </label>

        <div className="flex flex-wrap items-center gap-3 sm:col-span-2">
          <button
            type="submit"
            disabled={!valid || createThreat.isPending}
            className="btn btn-primary"
          >
            {createThreat.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <PlusCircle className="h-4 w-4" />
            )}
            Add indicator
          </button>
          {createThreat.isError && (
            <span className="text-xs text-danger">Failed to add indicator.</span>
          )}
          {createThreat.isSuccess && (
            <span className="text-xs text-success">
              <Hash className="mr-1 inline h-3.5 w-3.5" />
              Indicator added.
            </span>
          )}
        </div>
      </form>
    </Card>
  );
}
