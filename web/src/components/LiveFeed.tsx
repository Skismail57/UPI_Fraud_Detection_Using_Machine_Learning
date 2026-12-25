"use client";

import { AnimatePresence, motion } from "framer-motion";
import { Inbox } from "lucide-react";
import type { Transaction } from "@/lib/api";
import { useLive } from "@/lib/store";
import { DecisionChip } from "./DecisionChip";
import { DECISION_COLOR } from "./charts/DecisionDonut";
import { formatINR } from "@/lib/utils";

export function LiveFeed({
  limit = 60,
  filter,
  onSelect,
}: {
  limit?: number;
  filter?: (t: Transaction) => boolean;
  onSelect?: (t: Transaction) => void;
}) {
  const feed = useLive((s) => s.feed);
  const rows = (filter ? feed.filter(filter) : feed).slice(0, limit);

  if (!rows.length) {
    return (
      <div className="flex flex-col items-center justify-center gap-2 py-16 text-center">
        <Inbox className="h-8 w-8 text-faint" />
        <p className="text-sm text-muted">Waiting for the live stream…</p>
        <p className="text-xs text-faint">
          Transactions appear here the moment they are scored.
        </p>
      </div>
    );
  }

  return (
    <ul className="divide-y divide-line/[0.06]">
      <AnimatePresence initial={false}>
        {rows.map((tx) => (
          <motion.li
            key={tx.id}
            layout
            initial={{ opacity: 0, y: -14, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.25, ease: "easeOut" }}
            onClick={() => onSelect?.(tx)}
            className="flex cursor-pointer items-center gap-3 py-2.5 transition hover:bg-line/[0.03]"
          >
            <span
              className="relative h-2 w-2 shrink-0 rounded-full"
              style={{ backgroundColor: DECISION_COLOR[tx.decision] }}
            >
              <span className="absolute inset-0 animate-pulseRing rounded-full bg-current opacity-60" />
            </span>

            <div className="min-w-0 flex-1">
              <div className="flex items-center gap-2">
                <span className="truncate font-mono text-xs text-ink">{tx.id}</span>
                <DecisionChip decision={tx.decision} />
              </div>
              <p className="truncate text-[11px] text-faint">
                {tx.merchant} · {tx.location} ·{" "}
                {new Date(tx.ts).toLocaleTimeString("en-IN")}
              </p>
            </div>

            <div className="shrink-0 text-right">
              <p className="font-mono text-sm text-ink">{formatINR(tx.amount)}</p>
              <p className="text-[11px] text-faint">
                risk {(tx.risk_score * 100).toFixed(0)}%
              </p>
            </div>
          </motion.li>
        ))}
      </AnimatePresence>
    </ul>
  );
}
