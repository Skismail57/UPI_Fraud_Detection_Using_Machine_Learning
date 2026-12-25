"use client";

import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Activity, Gauge, Loader2, Timer, Waves } from "lucide-react";
import { useDrift, useModelMetrics, useModelVersions } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

const TONE_TEXT: Record<Tone, string> = {
  brand: "text-brand",
  success: "text-success",
  warning: "text-warning",
  danger: "text-danger",
  muted: "text-muted",
};

const TONE_BAR: Record<Tone, string> = {
  brand: "bg-brand",
  success: "bg-success",
  warning: "bg-warning",
  danger: "bg-danger",
  muted: "bg-faint",
};

const fmt = (v?: number | null, d = 3) => (v == null ? "—" : v.toFixed(d));
const pct = (v?: number | null, d = 1) =>
  v == null ? "—" : `${(v * 100).toFixed(d)}%`;

/** Higher is better (recall / precision / PR-AUC). */
function scoreTone(v?: number | null): Tone {
  if (v == null) return "muted";
  if (v >= 0.85) return "success";
  if (v >= 0.6) return "warning";
  return "danger";
}

/** Lower is better (false-positive rate). */
function fprTone(v?: number | null): Tone {
  if (v == null) return "muted";
  if (v <= 0.01) return "success";
  if (v <= 0.03) return "warning";
  return "danger";
}

/** Population Stability Index bands (industry convention). */
function driftTone(psi: number): Tone {
  if (psi > 0.25) return "danger";
  if (psi > 0.1) return "warning";
  return "success";
}

export default function ModelHealthPage() {
  const { data: metrics, isLoading } = useModelMetrics();
  const { data: versions } = useModelVersions();
  const { data: drift } = useDrift();

  const rows = metrics ?? [];
  const versionList = versions ?? [];
  const best = [...rows].sort((a, b) => (b.pr_auc ?? 0) - (a.pr_auc ?? 0))[0];
  const active = versionList.find((v) => v.active) ?? versionList[0];
  const p95 = active?.p95_latency_ms ?? null;

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Model Health"
        description="Precision/recall, feature drift, serving latency and version history across the fraud ensemble."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile label="Active Model" icon={Gauge}>
          <span className="text-base font-semibold text-ink">
            {active?.algorithm ?? best?.algorithm ?? "—"}
          </span>
          {active?.version && (
            <span className="ml-2 font-mono text-xs text-faint">v{active.version}</span>
          )}
        </Tile>
        <Tile label="Best PR-AUC" icon={Activity}>
          <span className={cn("font-mono text-xl", TONE_TEXT[scoreTone(best?.pr_auc)])}>
            {fmt(best?.pr_auc)}
          </span>
        </Tile>
        <Tile label="p95 Latency" icon={Timer}>
          <span className="font-mono text-xl text-ink">
            {p95 == null ? "—" : p95.toFixed(0)}
            <span className="text-sm text-muted"> ms</span>
          </span>
        </Tile>
        <Tile label="Feature Drift" icon={Waves}>
          {drift ? (
            <Badge tone={driftTone(drift.psi)}>
              {drift.status} · PSI {drift.psi.toFixed(3)}
            </Badge>
          ) : (
            <span className="font-mono text-sm text-faint">n/a</span>
          )}
        </Tile>
      </div>

      <Card
        className="mt-4"
        title="Model comparison"
        action={
          <span className="text-xs text-faint">
            time-based test split · held-out archetype: qr_scam
          </span>
        }
      >
        {isLoading ? (
          <Loader />
        ) : rows.length === 0 ? (
          <Empty>No model metrics yet — run the training pipeline.</Empty>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[760px] border-collapse text-left text-sm">
              <thead>
                <tr className="border-b border-line/[0.08]">
                  <Th>Algorithm</Th>
                  <Th className="text-right">ROC-AUC</Th>
                  <Th className="text-right">PR-AUC</Th>
                  <Th className="text-right">Precision</Th>
                  <Th className="text-right">Recall</Th>
                  <Th className="text-right">F1</Th>
                  <Th className="text-right">FPR</Th>
                </tr>
              </thead>
              <tbody>
                {rows.map((m) => (
                  <tr key={m.name} className="border-b border-line/[0.05]">
                    <td className="px-3 py-3">
                      <span className="text-ink">{m.algorithm}</span>
                      <span className="ml-2 font-mono text-[11px] text-faint">{m.name}</span>
                    </td>
                    <td className={cn("px-3 py-3 text-right font-mono", TONE_TEXT[scoreTone(m.auc)])}>
                      {fmt(m.auc)}
                    </td>
                    <td className="px-3 py-3">
                      <MetricBar value={m.pr_auc} tone={scoreTone(m.pr_auc)} />
                    </td>
                    <td className={cn("px-3 py-3 text-right font-mono", TONE_TEXT[scoreTone(m.precision)])}>
                      {fmt(m.precision)}
                    </td>
                    <td className={cn("px-3 py-3 text-right font-mono", TONE_TEXT[scoreTone(m.recall)])}>
                      {fmt(m.recall)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono text-muted">{fmt(m.f1)}</td>
                    <td className={cn("px-3 py-3 text-right font-mono", TONE_TEXT[fprTone(m.fpr)])}>
                      {pct(m.fpr, 3)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="mt-4 grid grid-cols-1 gap-4 xl:grid-cols-2">
        <Card title="Feature drift (PSI)">
          {!drift || drift.features.length === 0 ? (
            <Empty>No live traffic to compare yet.</Empty>
          ) : (
            <ul className="flex flex-col gap-3">
              {drift.features.map((f) => {
                const tone = driftTone(f.psi);
                return (
                  <li key={f.feature}>
                    <div className="mb-1 flex items-center justify-between text-xs">
                      <span className="font-mono text-ink">{f.feature}</span>
                      <span className={cn("font-mono", TONE_TEXT[tone])}>
                        PSI {f.psi.toFixed(3)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-line/[0.08]">
                      <div
                        className={cn("h-full rounded-full", TONE_BAR[tone])}
                        style={{ width: `${Math.min(100, f.psi * 200)}%` }}
                      />
                    </div>
                    <div className="mt-1 flex justify-between font-mono text-[10px] text-faint">
                      <span>train μ {f.train_mean.toFixed(2)}</span>
                      <span>live μ {f.live_mean.toFixed(2)}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card title="Version history">
          {versionList.length === 0 ? (
            <Empty>No recorded versions.</Empty>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[420px] border-collapse text-left text-sm">
                <thead>
                  <tr className="border-b border-line/[0.08]">
                    <Th>Version</Th>
                    <Th>Algorithm</Th>
                    <Th>Trained</Th>
                    <Th className="text-right">PR-AUC</Th>
                    <Th className="text-right">p95</Th>
                    <Th className="text-right">Status</Th>
                  </tr>
                </thead>
                <tbody>
                  {versionList.map((v, i) => (
                    <tr key={`${v.algorithm}-${v.version}-${i}`} className="border-b border-line/[0.05]">
                      <td className="px-3 py-2.5 font-mono text-xs text-ink">v{v.version}</td>
                      <td className="px-3 py-2.5 text-muted">{v.algorithm}</td>
                      <td className="px-3 py-2.5 font-mono text-xs text-faint">
                        {new Date(v.trained_at).toLocaleDateString("en-IN")}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-muted">
                        {fmt(v.pr_auc)}
                      </td>
                      <td className="px-3 py-2.5 text-right font-mono text-xs text-faint">
                        {v.p95_latency_ms == null ? "—" : `${v.p95_latency_ms.toFixed(0)} ms`}
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        <Badge tone={v.active ? "success" : "muted"}>
                          {v.active ? "active" : "archived"}
                        </Badge>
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

function MetricBar({ value, tone }: { value?: number | null; tone: Tone }) {
  const v = value ?? 0;
  return (
    <div className="flex items-center justify-end gap-2">
      <div className="h-1.5 w-24 overflow-hidden rounded-full bg-line/[0.08]">
        <div
          className={cn("h-full rounded-full", TONE_BAR[tone])}
          style={{ width: `${Math.min(100, Math.max(0, v * 100))}%` }}
        />
      </div>
      <span className={cn("w-10 text-right font-mono", TONE_TEXT[tone])}>{fmt(value)}</span>
    </div>
  );
}

function Tile({
  label,
  icon: Icon,
  children,
}: {
  label: string;
  icon: LucideIcon;
  children: ReactNode;
}) {
  return (
    <div className="panel panel-pad">
      <div className="mb-2 flex items-center justify-between">
        <span className="eyebrow">{label}</span>
        <Icon className="h-4 w-4 text-brand" />
      </div>
      <div className="text-ink">{children}</div>
    </div>
  );
}

function Th({ children, className }: { children: ReactNode; className?: string }) {
  return <th className={cn("eyebrow px-3 py-2", className)}>{children}</th>;
}

function Loader() {
  return (
    <div className="flex justify-center py-14">
      <Loader2 className="h-6 w-6 animate-spin text-brand" />
    </div>
  );
}

function Empty({ children }: { children: ReactNode }) {
  return <p className="py-12 text-center text-sm text-faint">{children}</p>;
}
