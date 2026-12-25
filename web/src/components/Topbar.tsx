"use client";

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useRouter } from "next/navigation";
import {
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
  Search,
  Bell,
  Wifi,
  WifiOff,
  ChevronDown,
  FileSearch,
  SlidersHorizontal,
  Gauge,
  Smartphone,
  LogOut,
  FlaskConical,
  RotateCcw,
} from "lucide-react";
import { useAlerts, useDemoInfo, useDemoReset, useMe, useRealtime } from "@/lib/hooks";
import { useLive } from "@/lib/store";
import { ThemeToggle } from "./ThemeToggle";
import { cn } from "@/lib/utils";

/** Two-letter initials from a display name ("Arjun Mehta" → "AM"). */
function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return "OP";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase();
}

const ROLE_LABEL: Record<string, string> = {
  admin: "Administrator",
  analyst: "Fraud Analyst",
  investigator: "Investigator",
  reviewer: "Reviewer",
  auditor: "Auditor",
};

function UserMenu() {
  const router = useRouter();
  const { data: me } = useMe();
  const { data: demo } = useDemoInfo();
  const resetDemo = useDemoReset();
  const [open, setOpen] = useState(false);
  const [resetMsg, setResetMsg] = useState<string | null>(null);
  const [pos, setPos] = useState<{ top: number; right: number }>({ top: 0, right: 0 });
  const btnRef = useRef<HTMLButtonElement>(null);
  const menuRef = useRef<HTMLDivElement>(null);

  // Position + close handling. The panel is rendered in a portal so no ancestor
  // stacking context or `overflow` can ever clip or swallow its clicks.
  useEffect(() => {
    if (!open) return;
    const place = () => {
      const rect = btnRef.current?.getBoundingClientRect();
      if (rect) setPos({ top: rect.bottom + 8, right: window.innerWidth - rect.right });
    };
    place();
    const onPointer = (e: MouseEvent) => {
      const target = e.target as Node;
      if (btnRef.current?.contains(target) || menuRef.current?.contains(target)) return;
      setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onPointer);
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", place);
    window.addEventListener("scroll", place, true);
    return () => {
      document.removeEventListener("mousedown", onPointer);
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", place);
      window.removeEventListener("scroll", place, true);
    };
  }, [open]);

  const name = me?.name || "Operator";
  const role = me?.role || "analyst";
  const perms = me?.permissions ?? [];

  const go = (href: string) => {
    setOpen(false);
    router.push(href);
  };

  const signOut = () => {
    setOpen(false);
    try {
      localStorage.removeItem("token");
    } catch {
      /* storage unavailable */
    }
    router.push("/");
  };

  const doReset = () => {
    resetDemo.mutate(undefined, {
      onSuccess: (r) => {
        const total = Object.values(r.cleared).reduce((a, b) => a + b, 0);
        setResetMsg(`Cleared ${total} simulated record(s).`);
        setTimeout(() => setResetMsg(null), 3000);
      },
    });
  };

  return (
    <div className="relative">
      <button
        ref={btnRef}
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="menu"
        aria-expanded={open}
        className="flex cursor-pointer items-center gap-2 rounded-xl border border-line/10 bg-line/[0.04] py-1 pl-1 pr-2 transition hover:border-brand-glow/40 hover:bg-line/[0.07] active:scale-[0.98]"
        title={`Signed in as ${name} · ${ROLE_LABEL[role] ?? role} — click for menu`}
      >
        <span className="grid h-7 w-7 place-items-center rounded-lg bg-brand-grad text-xs font-semibold text-white">
          {initials(name)}
        </span>
        <span className="hidden max-w-[9rem] truncate text-xs text-muted sm:inline">
          {name}
        </span>
        <span className="hidden rounded-full border border-brand/30 bg-brand/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-brand sm:inline">
          Demo
        </span>
        <ChevronDown
          className={cn("h-4 w-4 text-faint transition", open && "rotate-180")}
        />
      </button>

      {open &&
        typeof document !== "undefined" &&
        createPortal(
          <div
            ref={menuRef}
            role="menu"
            style={{ position: "fixed", top: pos.top, right: Math.max(8, pos.right) }}
            className="glass-strong z-[100] w-72 overflow-hidden rounded-2xl p-1.5 shadow-glow-lg"
          >
            <div className="flex items-center gap-3 rounded-xl px-3 py-3">
              <span className="grid h-10 w-10 place-items-center rounded-xl bg-brand-grad text-sm font-semibold text-white">
                {initials(name)}
              </span>
              <div className="min-w-0">
                <p className="flex items-center gap-1.5 truncate text-sm font-semibold text-ink">
                  {name}
                  <span className="rounded-full border border-brand/30 bg-brand/10 px-1.5 py-0.5 text-[9px] font-semibold uppercase tracking-wide text-brand">
                    Demo
                  </span>
                </p>
                <p className="truncate text-[11px] text-muted">
                  {ROLE_LABEL[role] ?? role}
                </p>
              </div>
            </div>

            {demo?.read_only && (
              <p className="mx-1 mb-1 rounded-xl bg-line/[0.04] px-3 py-2 text-[10px] leading-snug text-faint">
                Read-only visitor session — configuration changes are disabled.
              </p>
            )}

            {perms.length > 0 && (
              <div className="mx-1 mb-1 flex flex-wrap gap-1 rounded-xl bg-line/[0.04] px-3 py-2">
                <p className="eyebrow mb-1 w-full">Permissions · {perms.length}</p>
                {perms.slice(0, 6).map((p) => (
                  <span
                    key={p}
                    className="rounded-md border border-brand/25 bg-brand/10 px-1.5 py-0.5 text-[10px] font-medium capitalize text-brand"
                  >
                    {p.replace(/_/g, " ")}
                  </span>
                ))}
              </div>
            )}

            <div className="my-1 h-px bg-line/10" />

            {demo?.simulated && (
              <div className="mx-1 mb-1 rounded-xl border border-warning/25 bg-warning/[0.08] px-3 py-2">
                <p className="flex items-center gap-1.5 text-[11px] font-semibold text-warning">
                  <FlaskConical className="h-3.5 w-3.5" /> Simulated demo data
                </p>
                <p className="mt-1 text-[10px] leading-snug text-muted">{demo.notice}</p>
                {resetMsg && (
                  <p className="mt-1 text-[10px] font-medium text-success">{resetMsg}</p>
                )}
              </div>
            )}

            <MenuItem icon={FileSearch} label="My cases" onClick={() => go("/cases")} />
            <MenuItem icon={Bell} label="Alerts & notifications" onClick={() => go("/alerts")} />
            <MenuItem icon={SlidersHorizontal} label="Rules engine" onClick={() => go("/rules")} />
            <MenuItem icon={Gauge} label="Model health" onClick={() => go("/monitor")} />
            <MenuItem icon={Smartphone} label="Customer app" onClick={() => go("/customer")} />

            <div className="my-1 h-px bg-line/10" />

            <MenuItem
              icon={RotateCcw}
              label={resetDemo.isPending ? "Resetting…" : "Reset demo data"}
              onClick={doReset}
            />

            <MenuItem icon={LogOut} label="Sign out" onClick={signOut} danger />
          </div>,
          document.body,
        )}
    </div>
  );
}

function MenuItem({
  icon: Icon,
  label,
  onClick,
  danger,
}: {
  icon: React.ComponentType<{ className?: string }>;
  label: string;
  onClick: () => void;
  danger?: boolean;
}) {
  return (
    <button
      role="menuitem"
      onClick={onClick}
      className={cn(
        "flex w-full items-center gap-2.5 rounded-lg px-3 py-2 text-left text-sm transition",
        danger
          ? "text-danger hover:bg-danger/10"
          : "text-muted hover:bg-line/[0.06] hover:text-ink",
      )}
    >
      <Icon className="h-4 w-4" />
      {label}
    </button>
  );
}

export function Topbar({
  collapsed,
  onToggleCollapse,
  onOpenMobile,
}: {
  collapsed: boolean;
  onToggleCollapse: () => void;
  onOpenMobile: () => void;
}) {
  const router = useRouter();
  const connected = useLive((s) => s.connected);
  const { data: realtime } = useRealtime();
  const [term, setTerm] = useState("");
  const { data: alerts } = useAlerts(false);
  const unack = alerts?.length ?? 0;

  const submitSearch = (e: React.FormEvent) => {
    e.preventDefault();
    const q = term.trim();
    router.push(q ? `/transactions?q=${encodeURIComponent(q)}` : "/transactions");
  };

  return (
    <header className="sticky top-0 z-30 flex items-center gap-2 border-b border-line/10 bg-base/80 px-3 py-3 backdrop-blur-md sm:px-5">
      <button
        onClick={onOpenMobile}
        className="btn btn-ghost px-2 md:hidden"
        aria-label="Open navigation"
      >
        <Menu className="h-5 w-5" />
      </button>
      <button
        onClick={onToggleCollapse}
        className="btn btn-ghost hidden px-2 md:inline-flex"
        aria-label="Toggle sidebar"
      >
        {collapsed ? (
          <PanelLeftOpen className="h-5 w-5" />
        ) : (
          <PanelLeftClose className="h-5 w-5" />
        )}
      </button>

      <form onSubmit={submitSearch} className="relative hidden flex-1 lg:block">
        <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-faint" />
        <input
          value={term}
          onChange={(e) => setTerm(e.target.value)}
          placeholder="Search transactions, UPI IDs, merchants…  ⏎"
          className="input max-w-md pl-9"
        />
      </form>

      <div className="ml-auto flex items-center gap-2">
        <span
          className={cn(
            "chip hidden sm:inline-flex",
            connected
              ? "border-success/30 bg-success/10 text-success"
              : "border-warning/30 bg-warning/10 text-warning",
          )}
          title={
            realtime
              ? `${realtime.payments_per_sec.toFixed(1)} payments/s · p95 ${realtime.p95_latency_ms.toFixed(0)} ms`
              : "live stream"
          }
        >
          {connected ? <Wifi className="h-3 w-3" /> : <WifiOff className="h-3 w-3" />}
          {connected ? "Live stream" : "Reconnecting"}
        </span>

        <ThemeToggle />

        <button
          onClick={() => router.push("/alerts")}
          className="btn btn-ghost relative px-2"
          aria-label={`Notifications${unack ? ` (${unack} unacknowledged)` : ""}`}
          title={unack ? `${unack} unacknowledged alert(s)` : "No unacknowledged alerts"}
        >
          <Bell className="h-5 w-5" />
          {unack > 0 && (
            <span className="absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-danger px-1 text-[9px] font-semibold text-white shadow-[0_0_8px_rgba(214,69,69,0.8)]">
              {unack > 99 ? "99+" : unack}
            </span>
          )}
        </button>

        <UserMenu />
      </div>
    </header>
  );
}
