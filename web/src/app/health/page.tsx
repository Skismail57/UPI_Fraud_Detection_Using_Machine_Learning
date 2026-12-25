"use client";

import { useEffect, useState } from "react";
import type { ReactNode } from "react";
import type { LucideIcon } from "lucide-react";
import {
  Activity,
  Cpu,
  Database,
  Loader2,
  Radio,
  Server,
  Timer,
} from "lucide-react";
import { API_BASE } from "@/lib/api";
import { useHealth, useModels } from "@/lib/hooks";
import { useLive } from "@/lib/store";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { cn, formatUptime } from "@/lib/utils";

export default function HealthPage() {
  const { data: health, isLoading, isError } = useHealth();
  const { data: models } = useModels();
  const connected = useLive((s) => s.connected);

  const [latency, setLatency] = useState<number | null>(null);
  const [latencyError, setLatencyError] = useState(false);

  useEffect(() => {
    let cancelled = false;

    const probe = async () => {
      const start = performance.now();
      try {
        const res = await fetch(`${API_BASE}/api/health`, { cache: "no-store" });
        const ms = performance.now() - start;
        if (cancelled) return;
        setLatency(ms);
        setLatencyError(!res.ok);
      } catch {
        if (cancelled) return;
        setLatency(null);
        setLatencyError(true);
      }
    };

    probe();
    const timer = setInterval(probe, 5000);
    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, []);

  const apiUp = Boolean(health) && !isError;
  const dbUp = health?.db === "ok";
  const modelsLoaded = health?.models_loaded ?? models?.filter((m) => m.loaded).length ?? 0;
  const modelsTotal = health?.models_total ?? models?.length ?? 0;

  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="System Health"
        description="Latency, uptime and dependency status for the detection platform."
        action={
          <Badge tone={apiUp ? "success" : "danger"} icon={Activity}>
            {apiUp ? "operational" : "offline"}
          </Badge>
        }
      />

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — showing last known status. Metrics will populate when the API
          reconnects.
        </p>
      )}

      {isLoading && !health ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
          <Tile label="API Status" icon={Server}>
            <Badge tone={apiUp ? "success" : "danger"}>{health?.status ?? "offline"}</Badge>
          </Tile>
          <Tile label="Uptime" icon={Timer}>
            <span className="font-mono text-lg">{formatUptime(health?.uptime_s)}</span>
          </Tile>
          <Tile label="Database" icon={Database}>
            <Badge tone={dbUp ? "success" : "danger"}>{health?.db ?? "unknown"}</Badge>
          </Tile>
          <Tile label="Models Loaded" icon={Cpu}>
            <span className="font-mono text-lg">
              {modelsLoaded}
              <span className="text-muted"> / {modelsTotal}</span>
            </span>
          </Tile>
          <Tile label="Feed Simulation" icon={Radio}>
            <Badge tone={health?.simulated ? "warning" : "success"}>
              {health == null ? "unknown" : health.simulated ? "simulated" : "live"}
            </Badge>
          </Tile>
          <Tile label="Latency to API" icon={Activity}>
            <span
              className={cn(
                "font-mono text-lg",
                latencyError ? "text-danger" : "text-ink",
              )}
            >
              {latency == null ? "—" : `${latency.toFixed(0)} ms`}
            </span>
          </Tile>
        </div>
      )}

      <Card title="Dependencies" className="mt-4">
        <ul className="divide-y divide-line/[0.06]">
          <DepRow
            name="Fraud API"
            up={apiUp}
            detail={health?.status ?? "unreachable"}
          />
          <DepRow name="SQLite" up={dbUp} detail={health?.db ?? "unknown"} />
          <DepRow
            name="WebSocket stream"
            up={connected}
            detail={connected ? "streaming" : "disconnected"}
          />
        </ul>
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

function DepRow({
  name,
  up,
  detail,
}: {
  name: string;
  up: boolean;
  detail: string;
}) {
  return (
    <li className="flex items-center justify-between gap-3 py-3">
      <span className="flex items-center gap-2 text-sm text-ink">
        <span
          className={cn("h-2 w-2 rounded-full", up ? "bg-success" : "bg-danger")}
        />
        {name}
      </span>
      <span className="flex items-center gap-3 text-xs">
        <span className="font-mono text-faint">{detail}</span>
        <Badge tone={up ? "success" : "danger"}>{up ? "up" : "down"}</Badge>
      </span>
    </li>
  );
}
