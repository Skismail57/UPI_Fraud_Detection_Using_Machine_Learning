"use client";

import { AnimatePresence, motion } from "framer-motion";
import { useQuery } from "@tanstack/react-query";
import { X, Loader2 } from "lucide-react";
import { api } from "@/lib/api";
import { DecisionChip } from "./DecisionChip";
import { formatINR } from "@/lib/utils";

export function TransactionDetail({
  id,
  onClose,
}: {
  id: string | null;
  onClose: () => void;
}) {
  const { data, isLoading } = useQuery({
    queryKey: ["transaction", id],
    queryFn: () => api.transaction(id as string),
    enabled: Boolean(id),
  });

  const contribs = [...(data?.contributions ?? [])].sort(
    (a, b) => Math.abs(b.contribution) - Math.abs(a.contribution),
  );
  const max = Math.max(1e-6, ...contribs.map((c) => Math.abs(c.contribution)));

  return (
    <AnimatePresence>
      {id && (
        <>
          <motion.div
            className="fixed inset-0 z-40 bg-black/60 backdrop-blur-sm"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={onClose}
          />
          <motion.aside
            className="fixed inset-y-0 right-0 z-50 flex w-full max-w-md flex-col border-l border-line/10 bg-surface/95 backdrop-blur-2xl"
            initial={{ x: "100%" }}
            animate={{ x: 0 }}
            exit={{ x: "100%" }}
            transition={{ type: "spring", stiffness: 300, damping: 34 }}
          >
            <header className="flex items-center justify-between border-b border-line/10 px-5 py-4">
              <div>
                <p className="eyebrow">Transaction</p>
                <p className="font-mono text-sm text-ink">{id}</p>
              </div>
              <button
                onClick={onClose}
                className="rounded-lg p-1.5 text-muted hover:bg-line/5 hover:text-ink"
                aria-label="Close"
              >
                <X className="h-5 w-5" />
              </button>
            </header>

            <div className="flex-1 overflow-y-auto px-5 py-4">
              {isLoading || !data ? (
                <div className="flex justify-center py-16">
                  <Loader2 className="h-6 w-6 animate-spin text-brand" />
                </div>
              ) : (
                <div className="space-y-5">
                  <div className="flex items-center justify-between">
                    <DecisionChip decision={data.decision} />
                    <span className="font-mono text-lg text-ink">
                      {formatINR(data.amount)}
                    </span>
                  </div>

                  <div className="grid grid-cols-2 gap-3 text-sm">
                    <Row label="UPI ID" value={data.upi_id} />
                    <Row label="Merchant" value={data.merchant} />
                    <Row label="Category" value={data.merchant_category} />
                    <Row label="Location" value={data.location} />
                    <Row label="Device" value={data.device_id} />
                    <Row label="Channel" value={data.channel} />
                    <Row label="Risk" value={`${(data.risk_score * 100).toFixed(1)}%`} />
                    <Row label="Confidence" value={`${(data.confidence * 100).toFixed(1)}%`} />
                    <Row label="Latency" value={`${data.latency_ms.toFixed(1)} ms`} />
                    <Row label="Velocity (1h)" value={String(data.velocity_1h)} />
                  </div>

                  {contribs.length > 0 && (
                    <div>
                      <p className="eyebrow mb-2">Explainability · feature impact</p>
                      <ul className="space-y-2">
                        {contribs.slice(0, 8).map((c) => {
                          const pct = (Math.abs(c.contribution) / max) * 100;
                          const positive = c.contribution >= 0;
                          return (
                            <li key={c.feature}>
                              <div className="mb-1 flex justify-between text-[11px]">
                                <span className="text-muted">{c.feature}</span>
                                <span className="font-mono text-faint">
                                  {c.value.toFixed(3)}
                                </span>
                              </div>
                              <div className="h-1.5 w-full overflow-hidden rounded-full bg-line/5">
                                <motion.div
                                  className="h-full rounded-full"
                                  style={{
                                    background: positive ? "#D64545" : "#2EA36B",
                                  }}
                                  initial={{ width: 0 }}
                                  animate={{ width: `${pct}%` }}
                                  transition={{ duration: 0.5, ease: "easeOut" }}
                                />
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  )}

                  {Object.keys(data.model_scores ?? {}).length > 0 && (
                    <div>
                      <p className="eyebrow mb-2">Model scores</p>
                      <div className="flex flex-wrap gap-2">
                        {Object.entries(data.model_scores).map(([k, v]) => (
                          <span key={k} className="chip border-line/10 bg-line/5 text-muted">
                            {k}: {(v * 100).toFixed(0)}%
                          </span>
                        ))}
                      </div>
                    </div>
                  )}

                  {data.reasons.length > 0 && (
                    <div>
                      <p className="eyebrow mb-2">Triggered signals</p>
                      <ul className="space-y-1.5">
                        {data.reasons.map((r) => (
                          <li key={r} className="flex items-center gap-2 text-sm text-muted">
                            <span className="h-1.5 w-1.5 rounded-full bg-warning" />
                            {r}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          </motion.aside>
        </>
      )}
    </AnimatePresence>
  );
}

function Row({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-0.5">
      <span className="eyebrow">{label}</span>
      <span className="truncate text-ink">{value}</span>
    </div>
  );
}
