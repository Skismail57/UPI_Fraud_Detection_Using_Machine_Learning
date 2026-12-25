"use client";

import { useState } from "react";
import { ExternalLink, Loader2, PlusCircle, Snowflake } from "lucide-react";
import { useCreateReport, useReports } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn, formatINR } from "@/lib/utils";

const REASONS = [
  "UPI fraudulent transfer",
  "Phishing / scam link",
  "Unauthorized debit",
  "Fake KYC update",
  "QR code scan fraud",
  "Impersonation (courier / deposit)",
  "Other",
];

const STATUS_TONE: Record<string, Tone> = {
  under_review: "warning",
  review: "warning",
  open: "warning",
  frozen: "brand",
  resolved: "success",
  closed: "muted",
  rejected: "muted",
};

const statusTone = (s: string): Tone => STATUS_TONE[s.toLowerCase()] ?? "muted";

export default function ReportsPage() {
  const { data, isLoading, isError } = useReports(50);
  const reports = data ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Operate"
        title="Fraud Reports"
        description="File a victim or analyst complaint and follow the fund-trace across mule accounts."
      />

      <NewReportForm />

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — reports will appear when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : reports.length === 0 ? (
        <p className="py-14 text-center text-sm text-faint">No reports filed yet.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-3">
          {reports.map((r) => (
            <li key={r.id} className="panel panel-pad flex flex-col gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-xs text-muted">{r.id}</span>
                <Badge tone={statusTone(r.status)}>{r.status.replace(/_/g, " ")}</Badge>
                <span className="text-sm font-semibold text-ink">{r.reason}</span>
                <span className="ml-auto flex items-center gap-2 text-[11px] text-faint">
                  {r.transaction_id && (
                    <span className="font-mono">{r.transaction_id}</span>
                  )}
                  {r.identifier && <span className="font-mono">{r.identifier}</span>}
                </span>
              </div>

              {r.note && <p className="text-sm text-muted">{r.note}</p>}

              <div>
                <p className="eyebrow mb-2">Frozen accounts</p>
                {r.frozen_accounts.length === 0 ? (
                  <p className="text-sm text-faint">—</p>
                ) : (
                  <ul className="flex flex-wrap gap-1.5">
                    {r.frozen_accounts.map((a) => (
                      <li
                        key={a}
                        className="chip border-brand/25 bg-brand/10 font-mono text-brand"
                      >
                        <Snowflake className="h-3 w-3" />
                        {a}
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              <div>
                <p className="eyebrow mb-2">Fund trace</p>
                {r.trace.length === 0 ? (
                  <p className="text-sm text-faint">—</p>
                ) : (
                  <ol className="space-y-1.5">
                    {[...r.trace]
                      .sort((a, b) => a.hop - b.hop)
                      .map((h) => (
                        <li
                          key={h.hop}
                          className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs"
                        >
                          <span className="font-mono text-faint">hop {h.hop}</span>
                          <ExternalLink className="h-3 w-3 text-faint" />
                          <span className="font-mono text-ink">{h.account}</span>
                          <span className="font-mono text-muted">{formatINR(h.amount)}</span>
                          <span className="ml-auto text-[11px] text-faint">
                            {new Date(h.ts).toLocaleString("en-IN")}
                          </span>
                        </li>
                      ))}
                  </ol>
                )}
              </div>
            </li>
          ))}
        </ul>
      )}
    </>
  );
}

function NewReportForm() {
  const create = useCreateReport();
  const [reason, setReason] = useState(REASONS[0]);
  const [transactionId, setTransactionId] = useState("");
  const [identifier, setIdentifier] = useState("");
  const [note, setNote] = useState("");
  const [reporter, setReporter] = useState("");

  const canSubmit = reason.trim().length > 0 && !create.isPending;

  return (
    <Card title="File a report" className="mb-4">
      <form
        className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3"
        onSubmit={(e) => {
          e.preventDefault();
          if (!canSubmit) return;
          create.mutate(
            {
              reason,
              transaction_id: transactionId.trim() || undefined,
              identifier: identifier.trim() || undefined,
              note: note.trim() || undefined,
              reporter: reporter.trim() || undefined,
            },
            {
              onSuccess: () => {
                setTransactionId("");
                setIdentifier("");
                setNote("");
                setReporter("");
              },
            },
          );
        }}
      >
        <label className="block">
          <span className="eyebrow mb-1 block">Reason</span>
          <select
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            className="input"
          >
            {REASONS.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </label>
        <Field
          label="Transaction ID (optional)"
          value={transactionId}
          onChange={setTransactionId}
          mono
        />
        <Field
          label="Payee UPI ID (optional)"
          value={identifier}
          onChange={setIdentifier}
          mono
        />
        <Field label="Reporter" value={reporter} onChange={setReporter} />

        <label className="block sm:col-span-2">
          <span className="eyebrow mb-1 block">Note</span>
          <textarea
            value={note}
            onChange={(e) => setNote(e.target.value)}
            placeholder="What happened? Any amounts, dates or references…"
            rows={2}
            className="input min-h-[44px] resize-y"
          />
        </label>

        <div className="sm:col-span-2 lg:col-span-3">
          <button
            type="submit"
            disabled={!canSubmit}
            className={cn("btn btn-primary", create.isPending && "opacity-70")}
          >
            {create.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <PlusCircle className="h-4 w-4" />
            )}
            Submit report
          </button>
          {create.isError && (
            <span className="ml-3 text-xs text-danger">Backend unreachable.</span>
          )}
          {create.isSuccess && (
            <span className="ml-3 text-xs text-success">Report filed.</span>
          )}
        </div>
      </form>
    </Card>
  );
}

function Field({
  label,
  value,
  onChange,
  mono = false,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  mono?: boolean;
}) {
  return (
    <label className="block">
      <span className="eyebrow mb-1 block">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={cn("input", mono && "font-mono")}
      />
    </label>
  );
}
