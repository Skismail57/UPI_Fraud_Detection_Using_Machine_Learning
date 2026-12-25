"use client";

import Link from "next/link";
import { AlertTriangle, ArrowLeft, Loader2 } from "lucide-react";
import { useTransaction } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge } from "@/components/ui/Badge";
import { DecisionChip } from "@/components/DecisionChip";
import { cn, formatINR, riskTone } from "@/lib/utils";

export default function InvestigatePage({ params }: { params: { id: string } }) {
  const { id } = params;
  const { data, isLoading, isError } = useTransaction(id);

  if (isLoading) {
    return (
      <>
        <BackToTransactions />
        <div className="flex justify-center py-24">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      </>
    );
  }

  if (isError || !data) {
    return (
      <>
        <BackToTransactions />
        <Card className="mt-4">
          <div className="flex flex-col items-center gap-3 py-12 text-center">
            <AlertTriangle className="h-8 w-8 text-warning" />
            <p className="text-sm text-ink">We couldn&apos;t load this transaction.</p>
            <p className="max-w-md text-xs text-muted">
              The transaction may not exist, or the backend is unreachable. Try
              again once the API is back online.
            </p>
            <Link href="/transactions" className="btn btn-primary mt-1">
              Back to Transactions
            </Link>
          </div>
        </Card>
      </>
    );
  }

  const contribs = [...(data.contributions ?? [])].sort(
    (a, b) => Math.abs(b.contribution) - Math.abs(a.contribution),
  );
  const max = Math.max(1e-6, ...contribs.map((c) => Math.abs(c.contribution)));
  const modelScores = Object.entries(data.model_scores ?? {});

  return (
    <>
      <BackToTransactions />

      <PageHeader
        eyebrow="Investigate"
        title={data.id}
        description={`Scored ${new Date(data.ts).toLocaleString("en-IN")} · ${data.channel}`}
        action={
          <div className="flex items-center gap-3">
            <DecisionChip decision={data.decision} />
            <Badge tone={riskTone(data.risk_score)}>
              risk {(data.risk_score * 100).toFixed(1)}%
            </Badge>
          </div>
        }
      />

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Transaction" className="lg:col-span-2">
          <dl className="grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
            <Field label="UPI ID" value={data.upi_id} mono />
            <Field label="Merchant" value={data.merchant} />
            <Field label="Category" value={data.merchant_category} />
            <Field label="Amount" value={formatINR(data.amount)} mono />
            <Field label="Channel" value={data.channel} />
            <Field label="Location" value={data.location} />
            <Field
              label="Timestamp"
              value={new Date(data.ts).toLocaleString("en-IN")}
            />
            <Field label="Device" value={data.device_id} mono />
          </dl>
        </Card>

        <Card title="Scoring">
          <dl className="grid grid-cols-2 gap-x-4 gap-y-4">
            <Field
              label="Risk"
              value={`${(data.risk_score * 100).toFixed(1)}%`}
              mono
            />
            <Field
              label="Confidence"
              value={`${(data.confidence * 100).toFixed(1)}%`}
              mono
            />
            <Field label="Latency" value={`${data.latency_ms.toFixed(1)} ms`} mono />
            <Field label="Velocity (1h)" value={String(data.velocity_1h)} mono />
            <Field
              label="Device risk"
              value={data.device_risk_score.toFixed(2)}
              mono
            />
            <Field
              label="Location risk"
              value={data.location_risk_score.toFixed(2)}
              mono
            />
            <Field
              label="Behaviour"
              value={data.user_behavior_score.toFixed(2)}
              mono
            />
            <Field label="Currency" value={data.currency} mono />
          </dl>

          {modelScores.length > 0 && (
            <div className="mt-4 border-t border-line/[0.06] pt-4">
              <p className="eyebrow mb-2">Model scores</p>
              <div className="flex flex-wrap gap-2">
                {modelScores.map(([k, v]) => (
                  <span key={k} className="chip border-line/10 bg-line/5 text-muted">
                    {k}: {(v * 100).toFixed(0)}%
                  </span>
                ))}
              </div>
            </div>
          )}
        </Card>
      </div>

      <div className="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
        <Card title="Explainability · feature impact" className="lg:col-span-2">
          {contribs.length === 0 ? (
            <p className="py-10 text-center text-sm text-faint">
              No explainability data for this transaction.
            </p>
          ) : (
            <ul className="space-y-3">
              {contribs.map((c) => {
                const pct = (Math.abs(c.contribution) / max) * 100;
                const positive = c.contribution >= 0;
                return (
                  <li key={c.feature}>
                    <div className="mb-1 flex items-center justify-between gap-3 text-[11px]">
                      <span className="truncate text-muted">{c.feature}</span>
                      <span className="flex shrink-0 items-center gap-2">
                        <span className="font-mono text-faint">
                          value {c.value.toFixed(3)}
                        </span>
                        <span
                          className={cn(
                            "font-mono font-semibold",
                            positive ? "text-danger" : "text-success",
                          )}
                        >
                          {positive ? "+" : ""}
                          {c.contribution.toFixed(4)}
                        </span>
                      </span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-line/5">
                      <div
                        className="h-full rounded-full"
                        style={{
                          width: `${pct}%`,
                          background: positive ? "#D64545" : "#2EA36B",
                        }}
                      />
                    </div>
                  </li>
                );
              })}
            </ul>
          )}
        </Card>

        <Card title="Triggered signals">
          {data.reasons.length === 0 ? (
            <p className="py-10 text-center text-sm text-faint">
              No signals were triggered.
            </p>
          ) : (
            <ul className="space-y-2">
              {data.reasons.map((r) => (
                <li
                  key={r}
                  className="flex items-start gap-2 text-sm text-muted"
                >
                  <span className="mt-1.5 h-1.5 w-1.5 shrink-0 rounded-full bg-warning" />
                  {r}
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  );
}

function BackToTransactions() {
  return (
    <Link
      href="/transactions"
      className="btn btn-ghost mb-4 inline-flex px-2.5 py-1 text-xs"
    >
      <ArrowLeft className="h-3.5 w-3.5" />
      Back to Transactions
    </Link>
  );
}

function Field({
  label,
  value,
  mono = false,
}: {
  label: string;
  value: string;
  mono?: boolean;
}) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="eyebrow">{label}</dt>
      <dd className={cn("truncate text-ink", mono && "font-mono")}>{value}</dd>
    </div>
  );
}
