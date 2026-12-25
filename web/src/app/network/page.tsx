"use client";

import { useMemo, useState } from "react";
import {
  AlertTriangle,
  Flag,
  GitBranch,
  Loader2,
  Search,
  Share2,
  X,
} from "lucide-react";
import type { GraphEdge, GraphNode, GraphNodeType } from "@/lib/api";
import { useNetworkGraph } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { StatCard } from "@/components/ui/StatCard";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn, formatINR, formatNumber } from "@/lib/utils";

const W = 900;
const H = 600;

const BRAND_RGB: [number, number, number] = [59, 130, 246];
const DANGER_RGB: [number, number, number] = [244, 63, 94];

const clamp01 = (v: number) => Math.max(0, Math.min(1, v));

/** Interpolate brand blue -> danger red for a 0..1 risk. */
function riskColor(risk: number) {
  const t = clamp01(risk);
  const r = Math.round(BRAND_RGB[0] + (DANGER_RGB[0] - BRAND_RGB[0]) * t);
  const g = Math.round(BRAND_RGB[1] + (DANGER_RGB[1] - BRAND_RGB[1]) * t);
  const b = Math.round(BRAND_RGB[2] + (DANGER_RGB[2] - BRAND_RGB[2]) * t);
  return `rgb(${r}, ${g}, ${b})`;
}

const TYPE_TONE: Record<GraphNodeType, Tone> = {
  upi: "brand",
  merchant: "success",
  device: "warning",
};

type Filter = "all" | GraphNodeType;

const FILTERS: { key: Filter; label: string }[] = [
  { key: "all", label: "All" },
  { key: "upi", label: "UPI" },
  { key: "merchant", label: "Merchant" },
  { key: "device", label: "Device" },
];

interface Layout {
  positions: Map<string, { x: number; y: number; r: number }>;
  degrees: Map<string, number>;
}

/** Deterministic radial layout: merchant hubs with their neighbours clustered around them. */
function buildLayout(nodes: GraphNode[], edges: GraphEdge[]): Layout {
  const cx = W / 2;
  const cy = H / 2;
  const positions = new Map<string, { x: number; y: number; r: number }>();
  const degrees = new Map<string, number>();

  const adjacency = new Map<string, Set<string>>();
  const weightOf = new Map<string, number>();
  for (const e of edges) {
    if (!adjacency.has(e.source)) adjacency.set(e.source, new Set());
    if (!adjacency.has(e.target)) adjacency.set(e.target, new Set());
    adjacency.get(e.source)!.add(e.target);
    adjacency.get(e.target)!.add(e.source);
    const k = [e.source, e.target].sort().join("\u0000");
    weightOf.set(k, Math.max(weightOf.get(k) ?? 0, e.weight));
  }

  const merchants = nodes.filter((n) => n.type === "merchant");
  const others = nodes.filter((n) => n.type !== "merchant");

  const hubR = merchants.length <= 1 ? 0 : Math.min(W, H) * 0.3;
  merchants.forEach((m, i) => {
    const a =
      merchants.length <= 1 ? 0 : (i / merchants.length) * Math.PI * 2 - Math.PI / 2;
    positions.set(m.id, { x: cx + Math.cos(a) * hubR, y: cy + Math.sin(a) * hubR, r: 0 });
  });

  // Assign each neighbour to the merchant it shares the strongest edge with.
  const clusters = new Map<string, GraphNode[]>();
  merchants.forEach((m) => clusters.set(m.id, []));
  const assigned = new Set<string>();
  for (const o of others) {
    let best: GraphNode | null = null;
    let bestW = -1;
    for (const nbId of adjacency.get(o.id) ?? []) {
      const m = merchants.find((mm) => mm.id === nbId);
      if (!m) continue;
      const w = weightOf.get([o.id, nbId].sort().join("\u0000")) ?? 0;
      if (w > bestW) {
        bestW = w;
        best = m;
      }
    }
    if (best) {
      clusters.get(best.id)!.push(o);
      assigned.add(o.id);
    }
  }

  for (const m of merchants) {
    const hub = positions.get(m.id)!;
    const children = clusters.get(m.id)!;
    const n = children.length;
    const rad = Math.max(70, Math.min(150, 40 + n * 12));
    children.forEach((child, i) => {
      const a = n <= 1 ? 0 : (i / n) * Math.PI * 2;
      positions.set(child.id, {
        x: hub.x + Math.cos(a) * rad,
        y: hub.y + Math.sin(a) * rad,
        r: 0,
      });
    });
  }

  // Nodes with no merchant link sit on an outer ring.
  const unassigned = others.filter((o) => !assigned.has(o.id));
  unassigned.forEach((o, i) => {
    const a = unassigned.length <= 1 ? 0 : (i / unassigned.length) * Math.PI * 2;
    const rr = Math.min(W, H) * 0.46;
    positions.set(o.id, { x: cx + Math.cos(a) * rr, y: cy + Math.sin(a) * rr, r: 0 });
  });

  const maxCount = Math.max(1, ...nodes.map((n) => n.count));
  for (const n of nodes) {
    const p = positions.get(n.id);
    if (!p) continue;
    const scaled = 6 + 20 * Math.sqrt(Math.max(0, n.count) / maxCount);
    p.r = n.type === "merchant" ? scaled + 5 : scaled;
    p.x = Math.max(30, Math.min(W - 30, p.x));
    p.y = Math.max(30, Math.min(H - 30, p.y));
    degrees.set(n.id, adjacency.get(n.id)?.size ?? 0);
  }

  return { positions, degrees };
}

export default function NetworkPage() {
  const [focus, setFocus] = useState<"flagged" | "all">("flagged");
  const { data, isLoading, isError } = useNetworkGraph(focus);
  const [filter, setFilter] = useState<Filter>("all");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string | null>(null);

  const nodes = data?.nodes ?? [];
  const edges = data?.edges ?? [];
  const summary = data?.summary;

  const { positions, degrees } = useMemo(
    () => buildLayout(nodes, edges),
    [nodes, edges],
  );

  const nodeById = useMemo(() => {
    const m = new Map<string, GraphNode>();
    for (const n of nodes) m.set(n.id, n);
    return m;
  }, [nodes]);

  const neighbors = useMemo(() => {
    const m = new Map<string, Set<string>>();
    for (const e of edges) {
      if (!m.has(e.source)) m.set(e.source, new Set());
      if (!m.has(e.target)) m.set(e.target, new Set());
      m.get(e.source)!.add(e.target);
      m.get(e.target)!.add(e.source);
    }
    return m;
  }, [edges]);

  const maxWeight = useMemo(
    () => Math.max(1, ...edges.map((e) => e.weight)),
    [edges],
  );

  const query = search.trim().toLowerCase();

  const visible = (n: GraphNode) => filter === "all" || n.type === filter;

  const emphasized = (n: GraphNode) => {
    if (!visible(n)) return false;
    if (selected) {
      return n.id === selected || (neighbors.get(selected)?.has(n.id) ?? false);
    }
    if (query) return n.id.toLowerCase().includes(query);
    return true;
  };

  const edgeVisible = (e: GraphEdge) => {
    const a = nodeById.get(e.source);
    const b = nodeById.get(e.target);
    if (!a || !b) return false;
    return visible(a) && visible(b);
  };

  const edgeEmphasized = (e: GraphEdge) => {
    if (!edgeVisible(e)) return false;
    if (selected) return e.source === selected || e.target === selected;
    if (query) {
      return (
        e.source.toLowerCase().includes(query) &&
        e.target.toLowerCase().includes(query)
      );
    }
    return true;
  };

  const selectedNode = selected ? nodeById.get(selected) ?? null : null;

  const topEdges = useMemo(
    () => [...edges].sort((a, b) => b.weight - a.weight).slice(0, 12),
    [edges],
  );

  const hasGraph = nodes.length > 0;

  return (
    <>
      <PageHeader
        eyebrow="Investigate"
        title="Network Graph"
        description="Relationship map of UPI handles, merchants and devices to surface fraud rings and collusion."
      />

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — the graph will populate when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : !hasGraph ? (
        <p className="py-14 text-center text-sm text-faint">No network data to display.</p>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
            <StatCard
              label="Nodes"
              value={summary?.nodes ?? nodes.length}
              icon={Share2}
              tone="brand"
            />
            <StatCard
              label="Edges"
              value={summary?.edges ?? edges.length}
              icon={GitBranch}
              tone="brand"
            />
            <StatCard
              label="Flagged Nodes"
              value={summary?.flagged_nodes ?? 0}
              icon={AlertTriangle}
              tone="danger"
            />
            <StatCard
              label="Flagged Edges"
              value={summary?.flagged_edges ?? 0}
              icon={Flag}
              tone="danger"
            />
          </div>

          <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
            <Card title="Relationship graph" className="lg:col-span-2">
              <div className="mb-3 flex flex-wrap items-center gap-2">
                <div className="flex items-center gap-1 rounded-lg border border-line/[0.08] p-0.5">
                  {(
                    [
                      { key: "flagged", label: "Flagged + neighbours" },
                      { key: "all", label: "All traffic" },
                    ] as const
                  ).map((o) => (
                    <button
                      key={o.key}
                      onClick={() => setFocus(o.key)}
                      className={cn(
                        "rounded-md px-2.5 py-1 text-xs",
                        focus === o.key ? "bg-brand/15 text-brand" : "text-muted hover:text-ink",
                      )}
                    >
                      {o.label}
                    </button>
                  ))}
                </div>
                {FILTERS.map((f) => (
                  <button
                    key={f.key}
                    onClick={() => setFilter(f.key)}
                    className={cn("btn", filter === f.key && "btn-primary")}
                  >
                    {f.label}
                  </button>
                ))}
                <div className="relative ml-auto w-full sm:w-64">
                  <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
                  <input
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    placeholder="Search node id…"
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

              <div className="w-full overflow-hidden rounded-xl border border-white/[0.06] bg-black/20">
                <svg
                  viewBox={`0 0 ${W} ${H}`}
                  className="h-[320px] w-full sm:h-[420px] lg:h-[500px]"
                  onClick={() => setSelected(null)}
                >
                  {edges.filter(edgeVisible).map((e, i) => {
                    const a = positions.get(e.source);
                    const b = positions.get(e.target);
                    if (!a || !b) return null;
                    const width = 1 + 4 * (e.weight / maxWeight);
                    const on = edgeEmphasized(e);
                    return (
                      <line
                        key={`${e.source}-${e.target}-${i}`}
                        x1={a.x}
                        y1={a.y}
                        x2={b.x}
                        y2={b.y}
                        stroke={riskColor(e.risk)}
                        strokeWidth={width}
                        strokeOpacity={on ? 0.55 : 0.08}
                      />
                    );
                  })}

                  {nodes.filter(visible).map((n) => {
                    const p = positions.get(n.id);
                    if (!p) return null;
                    const on = emphasized(n);
                    const isSel = n.id === selected;
                    const showLabel =
                      n.type === "merchant" ||
                      p.r >= 15 ||
                      isSel ||
                      (query.length > 0 && n.id.toLowerCase().includes(query));
                    return (
                      <g
                        key={n.id}
                        className="cursor-pointer"
                        opacity={on ? 1 : 0.18}
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelected(n.id === selected ? null : n.id);
                        }}
                      >
                        <circle
                          cx={p.x}
                          cy={p.y}
                          r={p.r}
                          fill={riskColor(n.risk)}
                          stroke={isSel ? "#E6EDF7" : "rgba(255,255,255,0.18)"}
                          strokeWidth={isSel ? 2.5 : 1}
                        />
                        {showLabel && (
                          <text
                            x={p.x}
                            y={p.y + p.r + 12}
                            textAnchor="middle"
                            fontSize={10}
                            fill="#9DB0CC"
                          >
                            {n.id.length > 14 ? `${n.id.slice(0, 13)}…` : n.id}
                          </text>
                        )}
                      </g>
                    );
                  })}
                </svg>
              </div>

              <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-muted">
                {(["upi", "merchant", "device"] as GraphNodeType[]).map((t) => (
                  <span key={t} className="flex items-center gap-1.5">
                    <span
                      className="h-2.5 w-2.5 rounded-full"
                      style={{
                        background: t === "upi" ? "#3B82F6" : t === "merchant" ? "#10B981" : "#F59E0B",
                      }}
                    />
                    {t}
                  </span>
                ))}
                <span className="flex items-center gap-1.5">
                  risk
                  <span className="h-2 w-16 rounded-full" style={{ background: "linear-gradient(90deg,#3B82F6,#F43F5E)" }} />
                  high
                </span>
              </div>
            </Card>

            <Card
              title="Node details"
              action={
                selectedNode && (
                  <Badge tone={TYPE_TONE[selectedNode.type]}>{selectedNode.type}</Badge>
                )
              }
            >
              {selectedNode ? (
                <div className="space-y-4">
                  <div className="flex items-start justify-between gap-2">
                    <span className="break-all font-mono text-xs text-ink">
                      {selectedNode.id}
                    </span>
                    <button
                      onClick={() => setSelected(null)}
                      aria-label="Clear selection"
                      className="btn btn-ghost shrink-0 px-2 py-1"
                    >
                      <X className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  <dl className="grid grid-cols-2 gap-3">
                    <Stat label="Connections" value={formatNumber(degrees.get(selectedNode.id) ?? 0)} />
                    <Stat label="Volume (count)" value={formatNumber(selectedNode.count)} />
                    <Stat label="Amount" value={formatINR(selectedNode.amount)} />
                    <Stat
                      label="Risk"
                      value={`${(selectedNode.risk * 100).toFixed(0)}%`}
                      tone={selectedNode.risk >= 0.7 ? "danger" : selectedNode.risk >= 0.4 ? "warning" : "brand"}
                    />
                  </dl>
                  <div>
                    <span className="eyebrow mb-1 block">Risk profile</span>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${clamp01(selectedNode.risk) * 100}%`,
                          background: riskColor(selectedNode.risk),
                        }}
                      />
                    </div>
                  </div>
                </div>
              ) : (
                <p className="py-10 text-center text-sm text-faint">
                  Select a node to inspect its connections.
                </p>
              )}
            </Card>
          </div>

          <Card title="Top connections" className="mt-4">
            {topEdges.length === 0 ? (
              <p className="py-10 text-center text-sm text-faint">No connections yet.</p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full min-w-[560px] text-sm">
                  <thead>
                    <tr className="text-left text-[11px] uppercase tracking-wide text-faint">
                      <th className="py-2 pr-4 font-medium">Source</th>
                      <th className="py-2 pr-4 font-medium">Target</th>
                      <th className="py-2 pr-4 text-right font-medium">Weight</th>
                      <th className="py-2 pr-4 text-right font-medium">Amount</th>
                      <th className="py-2 text-right font-medium">Risk</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-white/[0.06]">
                    {topEdges.map((e, i) => (
                      <tr key={`${e.source}-${e.target}-${i}`}>
                        <td className="max-w-[180px] truncate py-2.5 pr-4 font-mono text-xs text-ink">
                          {e.source}
                        </td>
                        <td className="max-w-[180px] truncate py-2.5 pr-4 font-mono text-xs text-ink">
                          {e.target}
                        </td>
                        <td className="py-2.5 pr-4 text-right font-mono text-muted">
                          {formatNumber(e.weight)}
                        </td>
                        <td className="py-2.5 pr-4 text-right font-mono text-ink">
                          {formatINR(e.amount)}
                        </td>
                        <td className="py-2.5 text-right">
                          <span className="flex items-center justify-end gap-2">
                            <span className="hidden h-1.5 w-16 overflow-hidden rounded-full bg-white/10 sm:block">
                              <span
                                className="block h-full rounded-full"
                                style={{
                                  width: `${clamp01(e.risk) * 100}%`,
                                  background: riskColor(e.risk),
                                }}
                              />
                            </span>
                            <span className="font-mono text-[11px] text-muted">
                              {(e.risk * 100).toFixed(0)}%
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
        </>
      )}
    </>
  );
}

function Stat({
  label,
  value,
  tone = "ink",
}: {
  label: string;
  value: string;
  tone?: "ink" | "danger" | "warning" | "brand";
}) {
  const toneClass =
    tone === "danger"
      ? "text-danger"
      : tone === "warning"
        ? "text-warning"
        : tone === "brand"
          ? "text-brand"
          : "text-ink";
  return (
    <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-2.5">
      <dt className="eyebrow mb-1">{label}</dt>
      <dd className={cn("font-mono text-sm", toneClass)}>{value}</dd>
    </div>
  );
}
