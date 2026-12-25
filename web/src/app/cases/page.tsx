"use client";

import { useState } from "react";
import Link from "next/link";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Loader2, PlusCircle, ScanSearch, StickyNote, User } from "lucide-react";
import { api, type CaseInfo } from "@/lib/api";
import { useCases } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn } from "@/lib/utils";

const STATUS_TONE: Record<CaseInfo["status"], Tone> = {
  open: "warning",
  investigating: "brand",
  resolved: "success",
};

const STATUSES: CaseInfo["status"][] = ["open", "investigating", "resolved"];
const PRIORITIES = ["low", "medium", "high"];

export default function CasesPage() {
  const { data, isLoading, isError } = useCases();
  const cases = data ?? [];

  return (
    <>
      <PageHeader
        eyebrow="Investigate"
        title="Cases"
        description="End-to-end investigation workspace for flagged transactions."
      />

      <NewCaseForm />

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — cases will appear when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : cases.length === 0 ? (
        <p className="py-14 text-center text-sm text-faint">No cases yet.</p>
      ) : (
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
          {cases.map((c) => (
            <CaseCard key={c.id} c={c} />
          ))}
        </div>
      )}
    </>
  );
}

function CaseCard({ c }: { c: CaseInfo }) {
  const qc = useQueryClient();
  const [note, setNote] = useState("");

  const statusMutation = useMutation({
    mutationFn: (status: string) => api.updateCase(c.id, { status }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["cases"] }),
  });

  const noteMutation = useMutation({
    mutationFn: (text: string) => api.updateCase(c.id, { note: text }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cases"] });
      setNote("");
    },
  });

  return (
    <Card className="flex flex-col gap-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-ink">{c.title}</p>
          <Link
            href={`/investigate/${c.transaction_id}`}
            className="inline-flex items-center gap-1 font-mono text-[11px] text-faint hover:text-brand"
          >
            <ScanSearch className="h-3 w-3" />
            {c.transaction_id}
          </Link>
        </div>
        <Badge tone={STATUS_TONE[c.status]}>{c.status}</Badge>
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
        <span className="chip border-line/10 bg-line/5 text-muted">
          priority: {c.priority}
        </span>
        <span className="flex items-center gap-1">
          <User className="h-3.5 w-3.5" />
          {c.assignee ?? "unassigned"}
        </span>
        <span className="ml-auto text-[11px] text-faint">
          {new Date(c.created_at).toLocaleString("en-IN")}
        </span>
      </div>

      <label className="flex items-center gap-2 text-xs text-muted">
        Status
        <select
          value={c.status}
          onChange={(e) => statusMutation.mutate(e.target.value)}
          disabled={statusMutation.isPending}
          className="input max-w-[180px]"
        >
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>
      </label>

      {c.notes.length > 0 && (
        <ul className="space-y-2">
          {c.notes.map((n, i) => (
            <li
              key={i}
              className="rounded-lg border border-line/[0.06] bg-line/[0.02] p-2.5"
            >
              <div className="mb-1 flex items-center justify-between text-[10px] text-faint">
                <span>{n.author}</span>
                <span>{new Date(n.ts).toLocaleString("en-IN")}</span>
              </div>
              <p className="text-sm text-muted">{n.text}</p>
            </li>
          ))}
        </ul>
      )}

      <div className="flex flex-col gap-2 sm:flex-row">
        <textarea
          value={note}
          onChange={(e) => setNote(e.target.value)}
          placeholder="Add investigation note…"
          rows={1}
          className="input min-h-[40px] resize-y"
        />
        <button
          className="btn shrink-0"
          disabled={noteMutation.isPending || !note.trim()}
          onClick={() => noteMutation.mutate(note.trim())}
        >
          {noteMutation.isPending ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <StickyNote className="h-4 w-4" />
          )}
          Add note
        </button>
      </div>
    </Card>
  );
}

function NewCaseForm() {
  const qc = useQueryClient();
  const [transactionId, setTransactionId] = useState("");
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState("medium");
  const [assignee, setAssignee] = useState("");

  const mutation = useMutation({
    mutationFn: () =>
      api.createCase({
        transaction_id: transactionId.trim(),
        title: title.trim(),
        priority,
        assignee: assignee.trim() || undefined,
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["cases"] });
      setTransactionId("");
      setTitle("");
      setPriority("medium");
      setAssignee("");
    },
  });

  const canSubmit =
    transactionId.trim().length > 0 && title.trim().length > 0 && !mutation.isPending;

  return (
    <Card title="New case" className="mb-4">
      <form
        className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
        onSubmit={(e) => {
          e.preventDefault();
          if (canSubmit) mutation.mutate();
        }}
      >
        <Field label="Transaction ID" value={transactionId} onChange={setTransactionId} />
        <Field label="Title" value={title} onChange={setTitle} />
        <label className="block">
          <span className="eyebrow mb-1 block">Priority</span>
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value)}
            className="input"
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
        </label>
        <Field label="Assignee" value={assignee} onChange={setAssignee} />

        <div className="sm:col-span-2 lg:col-span-4">
          <button
            type="submit"
            disabled={!canSubmit}
            className={cn("btn btn-primary", mutation.isPending && "opacity-70")}
          >
            {mutation.isPending ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <PlusCircle className="h-4 w-4" />
            )}
            Create case
          </button>
          {mutation.isError && (
            <span className="ml-3 text-xs text-danger">Backend unreachable.</span>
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
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
}) {
  return (
    <label className="block">
      <span className="eyebrow mb-1 block">{label}</span>
      <input
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="input"
      />
    </label>
  );
}
