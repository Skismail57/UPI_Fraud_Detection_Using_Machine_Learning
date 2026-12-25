"use client";

import { useState } from "react";
import {
  AlertTriangle,
  Ban,
  CheckCircle2,
  Clock,
  Loader2,
  KeyRound,
  ShieldAlert,
  Zap,
} from "lucide-react";
import type { Transaction } from "@/lib/api";
import { useIngest, useRunScenario, useSimulateScenarios, useTransactions } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { DecisionChip } from "@/components/DecisionChip";
import { cn, formatINR } from "@/lib/utils";

export default function CustomerAppPage() {
  const [payee, setPayee] = useState("prize.winner@okaxis");
  const [amount, setAmount] = useState("15000");
  const [result, setResult] = useState<Transaction | null>(null);
  const [confirmed, setConfirmed] = useState(false);

  const ingest = useIngest();

  const pay = () => {
    const value = Number(amount);
    if (!payee.trim() || !Number.isFinite(value) || value <= 0) return;
    ingest.mutate(
      {
        upi_id: payee.trim(),
        merchant: payee.trim().split("@")[0].replace(/[._]/g, " "),
        amount: value,
        channel: "UPI",
        hour: new Date().getHours(),
      },
      {
        onSuccess: (res) => {
          setResult(res);
          setConfirmed(false);
        },
      },
    );
  };

  return (
    <>
      <PageHeader
        eyebrow="Experience"
        title="Customer App"
        description="A simulated UPI payment flow — see exactly what the payer is shown when the risk engine intervenes before money moves."
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        <div className="flex justify-center">
          <div className="w-full max-w-[380px]">
            <div className="panel rounded-[2.75rem] p-3 shadow-glass">
              <div className="rounded-[2.25rem] border border-line/10 bg-elevated/60 px-5 pb-6 pt-3">
                <div className="mx-auto mb-5 h-1.5 w-16 rounded-full bg-line/15" />

                <div className="mb-4 flex items-center justify-between text-[11px] text-faint">
                  <span className="font-mono">9:41</span>
                  <span className="chip border-brand/25 bg-brand/10 text-brand">
                    <ShieldAlert className="h-3 w-3" /> UPI Pay
                  </span>
                </div>

                <div className="space-y-4">
                  <label className="block">
                    <span className="eyebrow mb-1 block">Payee UPI ID</span>
                    <input
                      value={payee}
                      onChange={(e) => setPayee(e.target.value)}
                      placeholder="name@bank"
                      className="input font-mono"
                    />
                  </label>

                  <label className="block">
                    <span className="eyebrow mb-1 block">Amount</span>
                    <div className="flex items-center gap-2 rounded-xl border border-line/10 bg-line/[0.04] px-3 py-2 backdrop-blur focus-within:border-brand/50">
                      <span className="font-mono text-lg text-muted">₹</span>
                      <input
                        type="number"
                        inputMode="decimal"
                        value={amount}
                        onChange={(e) => setAmount(e.target.value)}
                        placeholder="0"
                        className="w-full bg-transparent font-mono text-lg text-ink placeholder:text-faint focus:outline-none"
                      />
                    </div>
                  </label>

                  <button
                    type="button"
                    onClick={pay}
                    disabled={ingest.isPending}
                    className={cn(
                      "btn btn-primary w-full",
                      ingest.isPending && "opacity-70",
                    )}
                  >
                    {ingest.isPending ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Zap className="h-4 w-4" />
                    )}
                    Pay {formatINR(Number(amount) || 0)}
                  </button>

                  {ingest.isError && (
                    <p className="text-center text-xs text-danger">
                      Backend unreachable — start the API to score payments.
                    </p>
                  )}

                  {result && (
                    <ResultPanel
                      tx={result}
                      confirmed={confirmed}
                      onConfirm={() => setConfirmed(true)}
                      onCancel={() => setResult(null)}
                    />
                  )}
                </div>
              </div>
            </div>
          </div>
        </div>

        <ScamSimulator />
      </div>
    </>
  );
}

function ResultPanel({
  tx,
  confirmed,
  onConfirm,
  onCancel,
}: {
  tx: Transaction;
  confirmed: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const reasons = tx.reasons.slice(0, 4);

  if (tx.decision === "APPROVE") {
    return (
      <div className="rounded-2xl border border-success/30 bg-success/10 p-4">
        <div className="flex items-center gap-2 text-success">
          <CheckCircle2 className="h-5 w-5" />
          <span className="text-sm font-semibold">Payment approved</span>
        </div>
        <p className="mt-2 text-xs text-muted">
          {formatINR(tx.amount)} sent to{" "}
          <span className="font-mono text-ink">{tx.upi_id}</span>. Risk{" "}
          <span className="font-mono text-ink">
            {(tx.risk_score * 100).toFixed(0)}%
          </span>
          .
        </p>
      </div>
    );
  }

  if (tx.decision === "WARN" || tx.decision === "STEP_UP") {
    const stepUp = tx.decision === "STEP_UP";
    return (
      <div className="rounded-2xl border border-warning/30 bg-warning/10 p-4">
        <div className="flex items-center gap-2 text-warning">
          {stepUp ? <KeyRound className="h-5 w-5" /> : <AlertTriangle className="h-5 w-5" />}
          <span className="text-sm font-semibold">
            {stepUp ? "Extra verification required" : "Proceed with caution"}
          </span>
        </div>
        <p className="mt-2 text-xs text-muted">
          {stepUp
            ? "This payee looks risky. Confirm with your UPI PIN only if you trust them."
            : "This payee has some risk signals. Do you want to continue?"}
        </p>

        {reasons.length > 0 && <ReasonList reasons={reasons} tone="warning" />}

        {confirmed ? (
          <p className="mt-3 flex items-center gap-1.5 text-xs text-success">
            <CheckCircle2 className="h-3.5 w-3.5" />
            Authorised — payment will proceed.
          </p>
        ) : (
          <div className="mt-3 flex gap-2">
            <button type="button" className="btn btn-ghost text-xs" onClick={onCancel}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary text-xs" onClick={onConfirm}>
              {stepUp ? "Authorise" : "Continue"}
            </button>
          </div>
        )}
      </div>
    );
  }

  // HOLD / BLOCK
  const blocked = tx.decision === "BLOCK";
  return (
    <div className="rounded-2xl border border-danger/40 bg-danger/15 p-4">
      <div className="flex items-center gap-2 text-danger">
        {blocked ? <Ban className="h-5 w-5" /> : <Clock className="h-5 w-5" />}
        <span className="text-sm font-semibold">
          {blocked ? "Payment blocked" : "Payment on hold"}
        </span>
      </div>
      <p className="mt-2 text-xs text-muted">
        {blocked
          ? "No money has moved. We stopped this payment because it matches a known fraud pattern."
          : "This payment is paused for review. Funds will not move until it is cleared."}
      </p>
      <p className="mt-2 flex items-center justify-between text-xs text-muted">
        <span>
          To <span className="font-mono text-ink">{tx.upi_id}</span>
        </span>
        <span className="font-mono text-ink">{formatINR(tx.amount)}</span>
      </p>
      {reasons.length > 0 && <ReasonList reasons={reasons} tone="danger" />}
    </div>
  );
}

function ReasonList({
  reasons,
  tone,
}: {
  reasons: string[];
  tone: "warning" | "danger";
}) {
  return (
    <ul className="mt-3 space-y-1.5">
      {reasons.map((r) => (
        <li key={r} className="flex items-start gap-2 text-xs text-muted">
          <span
            className={cn(
              "mt-1 h-1.5 w-1.5 shrink-0 rounded-full",
              tone === "danger" ? "bg-danger" : "bg-warning",
            )}
          />
          {r}
        </li>
      ))}
    </ul>
  );
}

function ScamSimulator() {
  const { data: scenarios, isLoading } = useSimulateScenarios();
  const run = useRunScenario();
  const { data: recent } = useTransactions({ limit: 60 });
  const activeKey = run.isPending ? (run.variables?.scenario ?? null) : null;

  // The simulate endpoint returns the ids of the transactions it created;
  // resolve them against the recent transactions list for a rich display.
  const createdIds = new Set(run.data?.created ?? []);
  const flagged = (recent ?? []).filter((t) => createdIds.has(t.id));

  return (
    <Card title="Simulate a scam">
      <p className="mb-3 text-xs text-muted">
        Run a scripted fraud scenario against the engine and inspect the
        transactions it raises. Handy for demos and regression checks.
      </p>

      {isLoading ? (
        <div className="flex justify-center py-8">
          <Loader2 className="h-5 w-5 animate-spin text-brand" />
        </div>
      ) : (
        <div className="flex flex-wrap gap-2">
          {(scenarios ?? []).map((s) => (
            <button
              key={s.key}
              type="button"
              disabled={run.isPending}
              onClick={() => run.mutate({ scenario: s.key })}
              className={cn("btn", s.key === activeKey && "opacity-70")}
              title={s.description}
            >
              {s.key === activeKey ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Zap className="h-4 w-4" />
              )}
              {s.name}
            </button>
          ))}
          {(scenarios ?? []).length === 0 && (
            <p className="text-sm text-faint">No scenarios available.</p>
          )}
        </div>
      )}

      {run.isError && (
        <p className="mt-3 text-xs text-danger">Backend unreachable.</p>
      )}

      {run.data && (
        <div className="mt-4">
          <div className="mb-2 flex items-center justify-between">
            <p className="eyebrow">Flagged transactions</p>
            <span className="text-[11px] text-faint">{flagged.length} created</span>
          </div>
          <p className="mb-3 text-[11px] text-faint">{run.data.summary}</p>
          {flagged.length === 0 ? (
            <p className="text-sm text-faint">No transactions raised.</p>
          ) : (
            <ul className="space-y-2">
              {flagged.map((t) => (
                <li
                  key={t.id}
                  className="flex flex-wrap items-center gap-x-3 gap-y-1 rounded-xl border border-line/[0.06] bg-line/[0.02] px-3 py-2.5"
                >
                  <DecisionChip decision={t.decision} />
                  <span className="font-mono text-xs text-ink">{t.upi_id}</span>
                  <span className="truncate text-xs text-muted">{t.merchant}</span>
                  <span className="ml-auto font-mono text-sm text-ink">
                    {formatINR(t.amount)}
                  </span>
                  <span className="w-12 text-right font-mono text-xs text-faint">
                    {(t.risk_score * 100).toFixed(0)}%
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </Card>
  );
}
