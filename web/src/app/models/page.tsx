"use client";

import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import { Cpu, Info, Layers, Loader2, Radio, Timer } from "lucide-react";
import { useHealth, useModels } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { formatUptime } from "@/lib/utils";

export default function ModelsPage() {
  const { data: models, isLoading } = useModels();
  const { data: health } = useHealth();

  const list = models ?? [];
  const loaded = health?.models_loaded ?? list.filter((m) => m.loaded).length;
  const total = health?.models_total ?? list.length;
  const unavailable = Math.max(0, total - loaded);

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Models / MLOps"
        description="Registry, status and evaluation metrics for every model in the fraud ensemble."
      />

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Tile label="Models Loaded" icon={Cpu}>
          <span className="font-mono text-xl">
            {loaded}
            <span className="text-muted"> / {total}</span>
          </span>
        </Tile>
        <Tile label="Feed Mode" icon={Radio}>
          <Badge tone={health?.simulated ? "warning" : "success"}>
            {health?.simulated ? "simulated" : "live"}
          </Badge>
        </Tile>
        <Tile label="Uptime" icon={Timer}>
          <span className="font-mono text-lg">
            {health ? formatUptime(health.uptime_s) : "—"}
          </span>
        </Tile>
        <Tile label="Degraded" icon={Layers}>
          <span
            className={
              unavailable > 0 ? "font-mono text-xl text-warning" : "font-mono text-xl"
            }
          >
            {unavailable}
          </span>
        </Tile>
      </div>

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : list.length === 0 ? (
        <p className="mt-6 text-center text-sm text-faint">No models registered.</p>
      ) : (
        <div className="mt-4 grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-3">
          {list.map((m) => (
            <Card key={m.name} className="flex flex-col gap-3">
              <div className="flex items-start justify-between gap-3">
                <div className="min-w-0">
                  <p className="truncate text-sm font-semibold text-ink">{m.name}</p>
                  <p className="text-xs text-muted">
                    {m.type} · v{m.version}
                  </p>
                </div>
                <Badge tone={m.loaded ? "success" : "warning"}>
                  {m.loaded ? "loaded" : "unavailable"}
                </Badge>
              </div>

              <p className="break-all font-mono text-[11px] text-faint">{m.path}</p>

              {m.metrics && (
                <div className="grid grid-cols-3 gap-2">
                  <MetricPill label="AUC" value={m.metrics.auc} />
                  <MetricPill label="Precision" value={m.metrics.precision} />
                  <MetricPill label="Recall" value={m.metrics.recall} />
                </div>
              )}
            </Card>
          ))}
        </div>
      )}

      <Card className="mt-4">
        <div className="flex items-start gap-3 text-sm text-muted">
          <Info className="mt-0.5 h-4 w-4 shrink-0 text-brand" />
          <p>
            Graceful degradation: when a model is unavailable the ensemble falls back to the
            deterministic heuristic scorer, so decisions continue to be served with reduced
            confidence.
          </p>
        </div>
      </Card>
    </>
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

function MetricPill({ label, value }: { label: string; value?: number }) {
  return (
    <div className="rounded-lg border border-line/[0.06] bg-line/[0.02] px-2.5 py-2">
      <p className="text-[10px] uppercase tracking-wide text-faint">{label}</p>
      <p className="font-mono text-sm text-ink">
        {value == null ? "—" : value.toFixed(3)}
      </p>
    </div>
  );
}
