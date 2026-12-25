"use client";

import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, Save } from "lucide-react";
import { api, type RuleInfo } from "@/lib/api";
import { useDemoInfo, useRules } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

const SEVERITY_TONE: Record<string, Tone> = {
  low: "muted",
  medium: "warning",
  high: "danger",
  critical: "danger",
};

const severityTone = (s: string): Tone => SEVERITY_TONE[s.toLowerCase()] ?? "muted";

export default function RulesPage() {
  const { data, isLoading, isError } = useRules();
  const { data: demo } = useDemoInfo();
  const readOnly = Boolean(demo?.read_only);
  const rules = data ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Rules Engine"
        description="Toggle and tune the business rules that back the decision engine."
      />

      {readOnly && (
        <div className="mb-4 rounded-xl border border-brand/25 bg-brand/[0.08] px-4 py-2.5 text-[12px] text-muted">
          Read-only demo — rule changes are disabled for visitors. Thresholds are
          enforced by the backend, so the API rejects unauthorised writes too.
        </div>
      )}

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — rules will appear when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : rules.length === 0 ? (
        <p className="py-14 text-center text-sm text-faint">No rules configured.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-3">
          {rules.map((r) => (
            <RuleRow key={r.id} rule={r} readOnly={readOnly} />
          ))}
        </ul>
      )}
    </>
  );
}

function RuleRow({ rule, readOnly }: { rule: RuleInfo; readOnly: boolean }) {
  const qc = useQueryClient();
  const [threshold, setThreshold] = useState(String(rule.threshold));

  const mutation = useMutation({
    mutationFn: (body: { enabled?: boolean; threshold?: number }) =>
      api.updateRule(rule.id, body),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["rules"] }),
  });

  const disabled = readOnly || mutation.isPending;

  const saveThreshold = () => {
    if (readOnly) return;
    const value = Number(threshold);
    if (!Number.isNaN(value)) mutation.mutate({ threshold: value });
  };

  return (
    <li className="panel panel-pad flex flex-col gap-3 sm:flex-row sm:items-center">
      <div className="min-w-0 flex-1">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-sm font-semibold text-ink">{rule.name}</span>
          <span className="chip border-line/10 bg-line/5 font-mono text-faint">
            {rule.type}
          </span>
          <Badge tone={severityTone(rule.severity)}>{rule.severity}</Badge>
        </div>
        <p className="mt-1 text-sm text-muted">{rule.description}</p>
      </div>

      <div className="flex flex-wrap items-center gap-4">
        <div className="flex items-center gap-2">
          <span className="eyebrow">Enabled</span>
          <button
            type="button"
            role="switch"
            aria-checked={rule.enabled}
            aria-label={`Toggle ${rule.name}`}
            disabled={disabled}
            title={readOnly ? "Read-only demo" : undefined}
            onClick={() => !readOnly && mutation.mutate({ enabled: !rule.enabled })}
            className={cn(
              "relative h-6 w-11 shrink-0 rounded-full transition",
              rule.enabled ? "bg-brand-grad" : "bg-line/10",
              disabled && "cursor-not-allowed opacity-60",
            )}
          >
            <span
              className={cn(
                "absolute top-0.5 h-5 w-5 rounded-full bg-white shadow transition-all",
                rule.enabled ? "left-[22px]" : "left-0.5",
              )}
            />
          </button>
        </div>

        <div className="flex items-center gap-2">
          <span className="eyebrow">Threshold</span>
          <input
            type="number"
            step="0.01"
            value={threshold}
            disabled={readOnly}
            onChange={(e) => setThreshold(e.target.value)}
            className="input w-24 font-mono disabled:cursor-not-allowed disabled:opacity-60"
          />
          <button
            type="button"
            className="btn"
            disabled={disabled}
            title={readOnly ? "Read-only demo" : undefined}
            onClick={saveThreshold}
          >
            {mutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Save className="h-4 w-4" />
            )}
            Save
          </button>
        </div>
      </div>
    </li>
  );
}
