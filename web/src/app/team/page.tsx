"use client";

import { useMemo } from "react";
import {
  Activity,
  Briefcase,
  KeyRound,
  Loader2,
  Mail,
  ShieldCheck,
  Users,
} from "lucide-react";
import type { RoleInfo, TeamMember } from "@/lib/api";
import { useTeam, useUpdateTeamMember } from "@/lib/hooks";
import { PageHeader } from "@/components/ui/PageHeader";
import { Card } from "@/components/ui/Card";
import { Badge, type Tone } from "@/components/ui/Badge";
import { cn, formatNumber } from "@/lib/utils";

function statusTone(status: string): Tone {
  const s = status.toLowerCase();
  if (
    s.includes("inactive") ||
    s.includes("suspend") ||
    s.includes("disabl") ||
    s.includes("block")
  )
    return "danger";
  if (s.includes("active")) return "success";
  if (s.includes("away") || s.includes("idle") || s.includes("pending")) return "warning";
  return "muted";
}

const DEFAULT_STATUSES = ["active", "away", "offline", "suspended"];

const fmtDate = (s: string) => {
  const d = new Date(s);
  return isNaN(d.getTime()) ? "—" : d.toLocaleString("en-IN");
};

export default function TeamPage() {
  const { data, isLoading, isError } = useTeam();
  const updateMember = useUpdateTeamMember();

  const members = data?.members ?? [];
  const roles = data?.roles ?? [];

  const roleOptions = useMemo(() => {
    if (roles.length > 0) return roles.map((r) => ({ key: r.key, name: r.name }));
    return Array.from(new Set(members.map((m) => m.role))).map((r) => ({
      key: r,
      name: r,
    }));
  }, [roles, members]);

  const statusOptions = useMemo(() => {
    const set = new Set(members.map((m) => m.status));
    return Array.from(set).sort();
  }, [members]);

  const statuses = statusOptions.length > 0 ? statusOptions : DEFAULT_STATUSES;

  return (
    <>
      <PageHeader
        eyebrow="Admin"
        title="Team & RBAC"
        description="Role-based access, membership and investigator workload."
      />

      {isError && (
        <p className="mb-4 text-sm text-muted">
          Backend offline — the team roster will appear when the API reconnects.
        </p>
      )}

      {isLoading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-brand" />
        </div>
      ) : (
        <>
          <section className="mb-6">
            <h2 className="eyebrow mb-3">Roles</h2>
            {roles.length === 0 ? (
              <p className="panel panel-pad text-center text-sm text-faint">
                No roles defined.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
                {roles.map((r) => (
                  <RoleCard key={r.key} role={r} />
                ))}
              </div>
            )}
          </section>

          <section>
            <h2 className="eyebrow mb-3">Members</h2>
            {members.length === 0 ? (
              <p className="panel panel-pad text-center text-sm text-faint">
                No team members yet.
              </p>
            ) : (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {members.map((m) => (
                  <MemberCard
                    key={m.id}
                    member={m}
                    roles={roleOptions}
                    statuses={statuses}
                    pending={
                      updateMember.isPending && updateMember.variables?.id === m.id
                    }
                    onUpdate={(body) => updateMember.mutate({ id: m.id, body })}
                  />
                ))}
              </div>
            )}
          </section>
        </>
      )}
    </>
  );
}

function RoleCard({ role }: { role: RoleInfo }) {
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="rounded-lg bg-brand/10 p-1.5 text-brand">
            <ShieldCheck className="h-4 w-4" />
          </span>
          <span className="text-sm font-semibold text-ink">{role.name}</span>
        </div>
        <Badge tone="muted" icon={Users}>
          {formatNumber(role.members)}
        </Badge>
      </div>
      <p className="text-sm text-muted">{role.description}</p>
      {role.permissions.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {role.permissions.map((p) => (
            <li key={p} className="chip border-hairline bg-white/5 text-muted">
              <KeyRound className="h-3 w-3 text-brand" />
              {p}
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}

function MemberCard({
  member,
  roles,
  statuses,
  pending,
  onUpdate,
}: {
  member: TeamMember;
  roles: { key: string; name: string }[];
  statuses: string[];
  pending: boolean;
  onUpdate: (body: { role?: string; status?: string }) => void;
}) {
  const roleList = roles.some((r) => r.key === member.role)
    ? roles
    : [{ key: member.role, name: member.role }, ...roles];
  const statusList = statuses.includes(member.status)
    ? statuses
    : [member.status, ...statuses];

  return (
    <Card className={cn("flex flex-col gap-3", pending && "opacity-80")}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-semibold text-ink">{member.name}</p>
          <p className="flex items-center gap-1.5 truncate text-xs text-muted">
            <Mail className="h-3.5 w-3.5 shrink-0" />
            {member.email}
          </p>
        </div>
        <Badge tone={statusTone(member.status)}>{member.status}</Badge>
      </div>

      <div className="grid grid-cols-3 gap-2">
        <WorkloadStat label="Open cases" value={member.cases_open} />
        <WorkloadStat label="Total cases" value={member.cases_total} />
        <WorkloadStat label="Alerts acked" value={member.alerts_acked} />
      </div>

      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <label className="flex items-center gap-2 text-xs text-muted">
          <Briefcase className="h-3.5 w-3.5 text-faint" />
          <select
            value={member.role}
            onChange={(e) => onUpdate({ role: e.target.value })}
            disabled={pending}
            className="input py-1.5"
          >
            {roleList.map((r) => (
              <option key={r.key} value={r.key}>
                {r.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-xs text-muted">
          <Activity className="h-3.5 w-3.5 text-faint" />
          <select
            value={member.status}
            onChange={(e) => onUpdate({ status: e.target.value })}
            disabled={pending}
            className="input py-1.5"
          >
            {statusList.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>

      <div className="flex items-center gap-1.5 text-[11px] text-faint">
        {pending ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin text-brand" />
        ) : (
          <Activity className="h-3.5 w-3.5" />
        )}
        last active {fmtDate(member.last_active)}
      </div>
    </Card>
  );
}

function WorkloadStat({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg border border-white/[0.06] bg-white/[0.02] p-2.5 text-center">
      <div className="font-mono text-sm text-ink">{formatNumber(value)}</div>
      <div className="mt-0.5 text-[10px] uppercase tracking-wide text-faint">{label}</div>
    </div>
  );
}
