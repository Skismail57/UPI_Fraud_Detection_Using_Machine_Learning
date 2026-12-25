"use client";

import {
  Ban,
  Loader2,
  ShieldAlert,
  Target,
  Timer,
  Wallet,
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
import {
  useGeo,
  useHourly,
  useMerchants,
  useOverview,
  useTimeseries,
  useTopPayees,
} from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";
import { TrendChart } from "@/components/charts/TrendChart";
import { DecisionDonut, decisionSlices } from "@/components/charts/DecisionDonut";
import { DecisionLegend } from "@/components/DecisionLegend";
import { cn, formatINR, formatNumber } from "@/lib/utils";

export default function AnalyticsPage() {
  const { data: series, isLoading: seriesLoading } = useTimeseries(180);
  const { data: merchants } = useMerchants(10);
  const { data: overview } = useOverview();
  const { data: hourly } = useHourly(24);
  const { data: geo } = useGeo(60);
  const { data: payees } = useTopPayees(10);

  const slices = decisionSlices(overview?.decisions);
  const merchantList = merchants ?? [];
  const hourlyRows = (hourly ?? []).map((h) => ({
    hour: `${String(h.hour).padStart(2, "0")}:00`,
    rate: Number((h.fraud_rate * 100).toFixed(2)),
    total: h.total,
  }));

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Analytics"
        description="Detection performance, geographic spread and payee concentration across the fraud program."
      />

      <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-5">
        <StatCard
          label="Volume"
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
        <StatCard
          label="Avg Latency"
          value={overview?.avg_latency_ms ?? 0}
          decimals={1}
          suffix="ms"
          icon={Timer}
          tone="brand"
        />
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Detection Trend · last 180 min" className="lg:col-span-2">
          {seriesLoading ? (
            <Spinner />
          ) : series && series.length ? (
            <TrendChart data={series} />
          ) : (
            <Empty label="Collecting telemetry…" />
          )}
        </Card>

        <Card title="Decision Mix">
          {overview ? (
            <>
              <DecisionDonut data={slices} />
              <DecisionLegend decisions={overview.decisions} />
            </>
          ) : (
            <Empty label="Awaiting decisions…" />
          )}
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Fraud rate by hour">
          {hourlyRows.length === 0 ? (
            <Empty label="No hourly data yet." />
          ) : (
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={hourlyRows} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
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
          )}
        </Card>

        <Card title="Fraud by state">
          {!geo || geo.length === 0 ? (
            <Empty label="No geographic data yet." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[420px] text-sm">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                    <th className="py-2 pr-4 font-medium">State</th>
                    <th className="py-2 pr-4 text-right font-medium">Total</th>
                    <th className="py-2 pr-4 text-right font-medium">Fraud</th>
                    <th className="py-2 text-right font-medium">Rate</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/[0.06]">
                  {geo.slice(0, 10).map((g) => (
                    <tr key={g.state}>
                      <td className="max-w-[180px] truncate py-2.5 pr-4 text-ink">{g.state}</td>
                      <td className="py-2.5 pr-4 text-right font-mono text-muted">
                        {formatNumber(g.total)}
                      </td>
                      <td
                        className={cn(
                          "py-2.5 pr-4 text-right font-mono",
                          g.fraud > 0 ? "text-danger" : "text-faint",
                        )}
                      >
                        {formatNumber(g.fraud)}
                      </td>
                      <td className="py-2.5 text-right font-mono text-ink">
                        {(g.fraud_rate * 100).toFixed(2)}%
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-2">
        <Card title="Highest-risk payees">
          {!payees || payees.length === 0 ? (
            <Empty label="No payee data yet." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] text-sm">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                    <th className="py-2 pr-4 font-medium">Payee</th>
                    <th className="py-2 pr-4 font-medium">Type</th>
                    <th className="py-2 pr-4 text-right font-medium">Txn</th>
                    <th className="py-2 text-right font-medium">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/[0.06]">
                  {payees.map((p) => (
                    <tr key={`${p.type}:${p.identifier}`}>
                      <td className="max-w-[200px] truncate py-2.5 pr-4 font-mono text-xs text-ink">
                        {p.identifier}
                      </td>
                      <td className="py-2.5 pr-4 text-muted">{p.type}</td>
                      <td className="py-2.5 pr-4 text-right font-mono text-muted">
                        {formatNumber(p.total)}
                      </td>
                      <td className="py-2.5 text-right">
                        <span className="flex items-center justify-end gap-2">
                          <span className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-line/10 sm:block">
                            <span
                              className="block h-full rounded-full bg-danger"
                              style={{ width: `${Math.min(100, p.risk * 100)}%` }}
                            />
                          </span>
                          <span className="font-mono text-[11px] text-muted">
                            {(p.risk * 100).toFixed(0)}%
                          </span>
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card title="Top merchants by volume">
          {merchantList.length === 0 ? (
            <Empty label="No merchant data yet." />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[460px] text-sm">
                <thead>
                  <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                    <th className="py-2 pr-4 font-medium">Merchant</th>
                    <th className="py-2 pr-4 text-right font-medium">Count</th>
                    <th className="py-2 pr-4 text-right font-medium">Fraud</th>
                    <th className="py-2 text-right font-medium">Avg Amount</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line/[0.06]">
                  {merchantList.map((m) => (
                    <tr key={m.merchant}>
                      <td className="max-w-[200px] truncate py-2.5 pr-4 text-ink">
                        {m.merchant}
                      </td>
                      <td className="py-2.5 pr-4 text-right font-mono text-muted">
                        {formatNumber(m.count)}
                      </td>
                      <td
                        className={cn(
                          "py-2.5 pr-4 text-right font-mono",
                          m.fraud_count > 0 ? "text-danger" : "text-faint",
                        )}
                      >
                        {formatNumber(m.fraud_count)}
                      </td>
                      <td className="py-2.5 text-right font-mono text-ink">
                        {formatINR(m.avg_amount)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
    </>
  );
}

function Spinner() {
  return (
    <div className="flex justify-center py-16">
      <Loader2 className="h-6 w-6 animate-spin text-brand" />
    </div>
  );
}

function Empty({ label }: { label: string }) {
  return (
    <div className="grid h-[240px] place-items-center text-sm text-faint">{label}</div>
  );
}
