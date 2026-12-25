"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, PlusCircle, ScanSearch, Filter } from "lucide-react";
import { api, DECISIONS, type Decision, type IngestPayload, type Transaction } from "@/lib/api";
import { useTransactions } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { DecisionChip, DECISION_META } from "@/components/DecisionChip";
import { TransactionDetail } from "@/components/TransactionDetail";
import { formatINR, cn } from "@/lib/utils";

export default function TransactionsPage() {
  return (
    <Suspense fallback={null}>
      <TransactionsInner />
    </Suspense>
  );
}

function TransactionsInner() {
  const searchParams = useSearchParams();
  const urlQ = searchParams.get("q") ?? "";
  const [decision, setDecision] = useState<"" | Decision>("");
  const [minRisk, setMinRisk] = useState(0);
  const [q, setQ] = useState(urlQ);
  const [showForm, setShowForm] = useState(false);
  const [selected, setSelected] = useState<string | null>(null);

  useEffect(() => {
    setQ(urlQ);
  }, [urlQ]);

  const { data, isLoading } = useTransactions({
    limit: 60,
    decision: decision || undefined,
    min_risk: minRisk || undefined,
    q: q || undefined,
  });

  return (
    <>
      <PageHeader
        eyebrow="Monitor"
        title="Transactions"
        description="Search, filter and score UPI transactions against the live ensemble and rules engine."
        action={
          <button className="btn btn-primary" onClick={() => setShowForm((v) => !v)}>
            <PlusCircle className="h-4 w-4" />
            Ingest
          </button>
        }
      />

      {showForm && <IngestForm onDone={() => setShowForm(false)} />}

      <Card className="mt-4">
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="flex items-center gap-2 text-xs text-faint">
            <Filter className="h-3.5 w-3.5" /> Filters
          </div>
          <input
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="Search id / merchant / UPI…"
            className="input max-w-xs"
          />
          <select
            value={decision}
            onChange={(e) => setDecision(e.target.value as Decision | "")}
            className="input max-w-[150px]"
          >
            <option value="">All decisions</option>
            {DECISIONS.map((d) => (
              <option key={d} value={d}>
                {DECISION_META[d].label}
              </option>
            ))}
          </select>
          <label className="flex items-center gap-2 text-xs text-muted">
            Min risk
            <input
              type="range"
              min={0}
              max={1}
              step={0.05}
              value={minRisk}
              onChange={(e) => setMinRisk(Number(e.target.value))}
              className="accent-brand"
            />
            <span className="font-mono w-8 text-ink">{(minRisk * 100).toFixed(0)}%</span>
          </label>
        </div>

        {isLoading ? (
          <div className="flex justify-center py-16">
            <Loader2 className="h-6 w-6 animate-spin text-brand" />
          </div>
        ) : (data ?? []).length === 0 ? (
          <p className="py-14 text-center text-sm text-faint">No transactions match.</p>
        ) : (
          <ul className="divide-y divide-line/[0.06]">
            {(data ?? []).map((tx) => (
              <li
                key={tx.id}
                onClick={() => setSelected(tx.id)}
                className="flex cursor-pointer flex-wrap items-center gap-x-4 gap-y-1 py-3 transition hover:bg-line/[0.03]"
              >
                <span className="font-mono text-xs text-muted">{tx.id}</span>
                <DecisionChip decision={tx.decision} />
                <span className="min-w-0 flex-1 truncate text-sm text-ink">{tx.merchant}</span>
                <span className="hidden text-xs text-faint sm:inline">{tx.location}</span>
                <span className="font-mono text-sm text-ink">{formatINR(tx.amount)}</span>
                <span className="w-14 text-right font-mono text-xs text-faint">
                  {(tx.risk_score * 100).toFixed(0)}%
                </span>
                <Link
                  href={`/investigate/${tx.id}`}
                  onClick={(e) => e.stopPropagation()}
                  className="btn btn-ghost px-2 py-1 text-[11px]"
                  aria-label={`Investigate ${tx.id}`}
                >
                  <ScanSearch className="h-3.5 w-3.5" />
                  Investigate
                </Link>
              </li>
            ))}
          </ul>
        )}
      </Card>

      <TransactionDetail id={selected} onClose={() => setSelected(null)} />
    </>
  );
}

function IngestForm({ onDone }: { onDone: () => void }) {
  const qc = useQueryClient();
  const [amount, setAmount] = useState("45000");
  const [merchant, setMerchant] = useState("Crypto Exchange");
  const [upi, setUpi] = useState("user@upi");
  const [deviceRisk, setDeviceRisk] = useState(0.6);
  const [location, setLocation] = useState("Unknown");

  const [result, setResult] = useState<Transaction | null>(null);

  const mutation = useMutation({
    mutationFn: (body: IngestPayload) => api.ingest(body),
    onSuccess: (res) => {
      qc.invalidateQueries({ queryKey: ["transactions"] });
      qc.invalidateQueries({ queryKey: ["overview"] });
      setResult(res);
    },
  });

  return (
    <Card title="Score a new transaction" className="mt-4">
      <form
        className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5"
        onSubmit={(e) => {
          e.preventDefault();
          mutation.mutate({
            amount: Number(amount),
            merchant,
            upi_id: upi,
            location,
            device_risk_score: deviceRisk,
            hour: new Date().getHours(),
          });
        }}
      >
        <Field label="Amount (₹)" value={amount} onChange={setAmount} type="number" />
        <Field label="Merchant" value={merchant} onChange={setMerchant} />
        <Field label="UPI ID" value={upi} onChange={setUpi} />
        <Field label="Location" value={location} onChange={setLocation} />
        <label className="block">
          <span className="eyebrow mb-1 block">Device risk: {deviceRisk.toFixed(2)}</span>
          <input
            type="range"
            min={0}
            max={1}
            step={0.05}
            value={deviceRisk}
            onChange={(e) => setDeviceRisk(Number(e.target.value))}
            className="w-full accent-brand"
          />
        </label>
        <div className="sm:col-span-2 lg:col-span-5">
          <button
            type="submit"
            disabled={mutation.isPending}
            className={cn("btn btn-primary", mutation.isPending && "opacity-70")}
          >
            {mutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <ScanSearch className="h-4 w-4" />
            )}
            Analyze & persist
          </button>
          {mutation.isError && (
            <span className="ml-3 text-xs text-danger">Backend unreachable.</span>
          )}
        </div>
      </form>

      {result && (
        <div className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-line/10 bg-line/[0.03] p-3 text-sm">
          <DecisionChip decision={result.decision} />
          <span className="font-mono text-xs text-muted">{result.id}</span>
          <span className="text-muted">
            risk{" "}
            <span className="font-mono text-ink">
              {(result.risk_score * 100).toFixed(1)}%
            </span>
          </span>
          <span className="text-muted">
            conf{" "}
            <span className="font-mono text-ink">
              {(result.confidence * 100).toFixed(0)}%
            </span>
          </span>
          <span className="text-muted">
            latency{" "}
            <span className="font-mono text-ink">{result.latency_ms.toFixed(1)} ms</span>
          </span>
          <Link
            href={`/investigate/${result.id}`}
            className="btn btn-ghost ml-auto px-2 py-1 text-[11px]"
          >
            <ScanSearch className="h-3.5 w-3.5" /> Investigate
          </Link>
          <button onClick={onDone} className="btn btn-ghost px-2 py-1 text-[11px]">
            Close
          </button>
        </div>
      )}
    </Card>
  );
}

function Field({
  label,
  value,
  onChange,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  type?: string;
}) {
  return (
    <label className="block">
      <span className="eyebrow mb-1 block">{label}</span>
      <input
        type={type}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="input"
      />
    </label>
  );
}
