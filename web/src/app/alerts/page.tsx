"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Check, CheckCircle2, Loader2, ScanSearch } from "lucide-react";
import { api, type AlertInfo } from "@/lib/api";
import { useAlerts, useMe } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

type Filter = "all" | "unacknowledged" | "acknowledged";

const SEVERITY_TONE: Record<AlertInfo["severity"], Tone> = {
  low: "muted",
  medium: "warning",
  high: "danger",
  critical: "danger",
};

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "unacknowledged", label: "Unacknowledged" },
  { key: "acknowledged", label: "Acknowledged" },
];

export default function AlertsPage() {
  const [filter, setFilter] = useState<Filter>("all");
  const acknowledged = filter === "all" ? undefined : filter === "acknowledged";

  const { data, isLoading, isError } = useAlerts(acknowledged);
  const { data: me } = useMe();
  const qc = useQueryClient();

  const ack = useMutation({
    mutationFn: (id: string) => api.ackAlert(id, me?.name),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["alerts"] });
      qc.invalidateQueries({ queryKey: ["team"] });
    },
  });

  const alerts = data ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Monitor"
        title="Alerts"
        description="Operational alert queue with severity ranking and acknowledgement."
      />

      <div className="mb-4 flex flex-wrap gap-2">
        {FILTERS.map((f) => (
          <button
            key={f.key}
            onClick={() => setFilter(f.key)}
            className={cn("btn", filter === f.key && "btn-primary")}
          >
            {f.label}
          </button>
        ))}
      </div>

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — alerts will appear when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : alerts.length === 0 ? (
        <p className="py-14 text-center text-sm text-faint">No alerts to display.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-3">
          {alerts.map((a) => (
            <li
              key={a.id}
              className={cn(
                "panel panel-pad flex flex-col gap-2",
                a.acknowledged && "opacity-70",
              )}
            >
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone={SEVERITY_TONE[a.severity]}>{a.severity}</Badge>
                <span className="text-sm font-semibold text-ink">{a.title}</span>
                {a.acknowledged && (
                  <span className="flex items-center gap-1 text-[11px] text-success">
                    <Check className="h-3 w-3" /> acked
                  </span>
                )}
                <span className="ml-auto text-[11px] text-faint">
                  {new Date(a.ts).toLocaleString("en-IN")}
                </span>
              </div>

              <p className="text-sm text-muted">{a.message}</p>

              <div className="flex flex-wrap items-center justify-between gap-2">
                {a.transaction_id ? (
                  <Link
                    href={`/investigate/${a.transaction_id}`}
                    className="btn btn-ghost px-2 py-1 font-mono text-[11px]"
                  >
                    <ScanSearch className="h-3.5 w-3.5" />
                    {a.transaction_id}
                  </Link>
                ) : (
                  <span className="text-[11px] text-faint">—</span>
                )}

                {!a.acknowledged && (
                  <button
                    className="btn"
                    disabled={ack.isPending}
                    onClick={() => ack.mutate(a.id)}
                  >
                    {ack.isPending ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4" />
                    )}
                    Acknowledge
                  </button>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}
