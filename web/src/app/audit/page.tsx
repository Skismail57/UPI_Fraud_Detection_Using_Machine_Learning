"use client";

import { useMemo, useState } from "react";
import { ChevronDown, ChevronRight, Loader2, RefreshCw, Search, ShieldAlert, ShieldCheck, X } from "lucide-react";
import type { AuditEntry, AuditVerify } from "@/lib/api";
import { useAudit, useAuditVerify } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

type ActionTone = Tone;

function actionTone(action: string): ActionTone {
  const a = action.toLowerCase();
  if (a.includes("delete") || a.includes("block") || a.includes("remove")) return "danger";
  if (a.includes("ack")) return "warning";
  if (a.includes("create") || a.includes("add") || a.includes("insert")) return "success";
  if (a.includes("update") || a.includes("edit") || a.includes("patch")) return "brand";
  return "muted";
}

const BORDER_TONE: Record<ActionTone, string> = {
  success: "border-l-success",
  brand: "border-l-brand",
  warning: "border-l-warning",
  danger: "border-l-danger",
  muted: "border-l-hairline",
};

const fmtTs = (s: string) => {
  const d = new Date(s);
  return isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN");
};

export default function AuditPage() {
  const { data, isLoading, isError } = useAudit({ limit: 100 });
  const { data: integrity, isLoading: verifying } = useAuditVerify();
  const [entityType, setEntityType] = useState("all");
  const [action, setAction] = useState("all");
  const [search, setSearch] = useState("");
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  const entries = data ?? [];

  const entityTypes = useMemo(
    () => Array.from(new Set(entries.map((e) => e.entity_type))).sort(),
    [entries],
  );
  const actions = useMemo(
    () => Array.from(new Set(entries.map((e) => e.action))).sort(),
    [entries],
  );

  const query = search.trim().toLowerCase();

  const filtered = entries.filter((e) => {
    if (entityType !== "all" && e.entity_type !== entityType) return false;
    if (action !== "all" && e.action !== action) return false;
    if (query) {
      const hay = `${e.actor} ${e.entity_id} ${JSON.stringify(e.detail ?? {})}`.toLowerCase();
      if (!hay.includes(query)) return false;
    }
    return true;
  });

  const byAction = useMemo(() => countBy(entries, (e) => e.action), [entries]);
  const byEntity = useMemo(() => countBy(entries, (e) => e.entity_type), [entries]);

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Audit & Compliance"
        description="Tamper-evident trail of every decision, rule change and case action."
        action={<IntegrityBadge integrity={integrity} loading={verifying} />}
      />

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <SummaryCard title="By action" rows={byAction} />
        <SummaryCard title="By entity type" rows={byEntity} />
      </div>

      <Card title="Audit log" className="mt-4">
        <div className="mb-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
          <label className="flex items-center gap-2 text-xs text-muted">
            Entity
            <select
              value={entityType}
              onChange={(e) => setEntityType(e.target.value)}
              className="input py-1.5"
            >
              <option value="all">All</option>
              {entityTypes.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>
          <label className="flex items-center gap-2 text-xs text-muted">
            Action
            <select
              value={action}
              onChange={(e) => setAction(e.target.value)}
              className="input py-1.5"
            >
              <option value="all">All</option>
              {actions.map((a) => (
                <option key={a} value={a}>
                  {a}
                </option>
              ))}
            </select>
          </label>
          <div className="relative sm:ml-auto sm:w-64">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
            <input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search actor / value…"
              className="input pl-9 pr-9"
            />
            {search && (
              <button
                onClick={() => setSearch("")}
                aria-label="Clear search"
                className="absolute right-2 top-1/2 -translate-y-1/2 rounded-md p-1 text-faint hover:text-ink"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            )}
          </div>
        </div>

        {isError && (
          <p className="mb-3 text-sm text-muted">
            Backend offline — the audit trail will appear when the API reconnects.
          </p>
        )}

        {isLoading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-6 w-6 animate-spin text-brand" />
          </div>
        ) : filtered.length === 0 ? (
          <p className="py-14 text-center text-sm text-faint">
            {entries.length === 0 ? "No audit entries yet." : "No entries match the filters."}
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-sm">
              <thead>
                <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                  <th className="w-8 py-2" />
                  <th className="py-2 pr-4 font-medium">Timestamp</th>
                  <th className="py-2 pr-4 font-medium">Entity</th>
                  <th className="py-2 pr-4 font-medium">Entity ID</th>
                  <th className="py-2 pr-4 font-medium">Action</th>
                  <th className="py-2 font-medium">Actor</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/[0.06]">
                {filtered.map((e) => {
                  const tone = actionTone(e.action);
                  const open = expanded.has(e.id);
                  return (
                    <AuditRow
                      key={e.id}
                      entry={e}
                      tone={tone}
                      open={open}
                      onToggle={() => toggle(e.id)}
                    />
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </Card>
    </>
  );
}

function AuditRow({
  entry,
  tone,
  open,
  onToggle,
}: {
  entry: AuditEntry;
  tone: ActionTone;
  open: boolean;
  onToggle: () => void;
}) {
  const detailEntries = Object.entries(entry.detail ?? {});
  return (
    <>
      <tr
        className={cn(
          "cursor-pointer border-l-2 hover:bg-white/[0.02]",
          BORDER_TONE[tone],
        )}
        onClick={onToggle}
      >
        <td className="py-2.5 pl-2">
          {open ? (
            <ChevronDown className="h-4 w-4 text-faint" />
          ) : (
            <ChevronRight className="h-4 w-4 text-faint" />
          )}
        </td>
        <td className="whitespace-nowrap py-2.5 pr-4 text-[11px] text-faint">
          {fmtTs(entry.ts)}
        </td>
        <td className="py-2.5 pr-4 text-muted">{entry.entity_type}</td>
        <td className="max-w-[200px] truncate py-2.5 pr-4 font-mono text-xs text-ink">
          {entry.entity_id}
        </td>
        <td className="py-2.5 pr-4">
          <Badge tone={tone}>{entry.action}</Badge>
        </td>
        <td className="max-w-[200px] truncate py-2.5 text-muted">{entry.actor}</td>
      </tr>
      {open && (
        <tr className={cn("border-l-2 bg-black/20", BORDER_TONE[tone])}>
          <td />
          <td colSpan={5} className="py-3 pr-4">
            <span className="eyebrow mb-2 block">Detail</span>
            {detailEntries.length === 0 ? (
              <p className="text-xs text-faint">No additional detail.</p>
            ) : (
              <dl className="grid grid-cols-1 gap-x-6 gap-y-1.5 sm:grid-cols-2">
                {detailEntries.map(([k, v]) => (
                  <div key={k} className="flex items-start justify-between gap-3 border-b border-white/[0.05] py-1">
                    <dt className="text-xs text-faint">{k}</dt>
                    <dd className="max-w-[60%] break-words text-right font-mono text-xs text-ink">
                      {renderValue(v)}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
          </td>
        </tr>
      )}
    </>
  );
}

function renderValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

function SummaryCard({
  title,
  rows,
}: {
  title: string;
  rows: { label: string; count: number }[];
}) {
  return (
    <Card
      title={title}
      action={
        <span className="flex items-center gap-1.5 text-faint">
          <ShieldCheck className="h-4 w-4" />
        </span>
      }
    >
      {rows.length === 0 ? (
        <p className="py-6 text-center text-sm text-faint">No data yet.</p>
      ) : (
        <ul className="flex flex-wrap gap-2">
          {rows.map((r) => (
            <li
              key={r.label}
              className="chip border-hairline bg-white/5 text-muted"
            >
              <span className="text-ink">{r.label || "—"}</span>
              <span className="font-mono text-[11px] text-faint">{r.count}</span>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function countBy(entries: AuditEntry[], key: (e: AuditEntry) => string) {
  const map = new Map<string, number>();
  for (const e of entries) {
    const k = key(e);
    map.set(k, (map.get(k) ?? 0) + 1);
  }
  return Array.from(map.entries())
    .map(([label, count]) => ({ label, count }))
    .sort((a, b) => b.count - a.count);
}

function IntegrityBadge({
  integrity,
  loading,
}: {
  integrity?: AuditVerify;
  loading: boolean;
}) {
  if (loading && !integrity) {
    return (
      <Badge tone="muted" className="gap-1.5">
        <RefreshCw className="h-3.5 w-3.5 animate-spin" />
        Verifying chain…
      </Badge>
    );
  }
  if (!integrity) {
    return (
      <Badge tone="muted" className="gap-1.5">
        <ShieldCheck className="h-3.5 w-3.5" />
        Integrity unknown
      </Badge>
    );
  }
  if (integrity.ok) {
    return (
      <Badge tone="success" className="gap-1.5">
        <ShieldCheck className="h-3.5 w-3.5" />
        Chain verified · {integrity.total} entries
      </Badge>
    );
  }
  return (
    <Badge tone="danger" className="gap-1.5">
      <ShieldAlert className="h-3.5 w-3.5" />
      Tampering detected · {integrity.broken} broken
    </Badge>
  );
}
