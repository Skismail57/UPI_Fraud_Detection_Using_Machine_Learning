"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { motion } from "framer-motion";
import { ShieldHalf, X } from "lucide-react";
import { NAV } from "@/lib/nav";
import { cn } from "@/lib/utils";
import { useLive } from "@/lib/store";

function NavContent({
  collapsed,
  onNavigate,
}: {
  collapsed: boolean;
  onNavigate?: () => void;
}) {
  const pathname = usePathname();

  return (
    <nav className="flex-1 space-y-5 overflow-y-auto px-3 py-4">
      {NAV.map((section) => (
        <div key={section.group}>
          {collapsed ? (
            <div className="mx-auto mb-2 h-px w-8 bg-line/10" />
          ) : (
            <p className="eyebrow px-2.5 pb-2">{section.group}</p>
          )}
          <ul className="space-y-1">
            {section.items.map((item) => {
              const active =
                item.href === "/" ? pathname === "/" : pathname.startsWith(item.href);
              const Icon = item.icon;
              return (
                <li key={item.href}>
                  <Link
                    href={item.href}
                    onClick={onNavigate}
                    title={collapsed ? item.label : undefined}
                    className={cn(
                      "group relative flex items-center rounded-xl border px-2.5 py-2.5 text-sm transition",
                      collapsed ? "justify-center" : "gap-3",
                      active
                        ? "border-brand/30 bg-brand/15 text-ink shadow-glow-sm"
                        : "border-transparent text-muted hover:bg-line/[0.06] hover:text-ink",
                    )}
                  >
                    {active && (
                      <motion.span
                        layoutId="nav-active"
                        className="absolute -left-px top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-full bg-brand"
                        transition={{ type: "spring", stiffness: 400, damping: 32 }}
                      />
                    )}
                    <Icon
                      className={cn(
                        "h-[18px] w-[18px] shrink-0 transition",
                        active ? "text-brand" : "group-hover:text-brand-soft",
                      )}
                    />
                    {!collapsed && (
                      <>
                        <span className="truncate">{item.label}</span>
                        {item.hint === "stream" && (
                          <span className="ml-auto h-1.5 w-1.5 animate-pulse rounded-full bg-danger shadow-[0_0_8px_rgba(214,69,69,0.8)]" />
                        )}
                      </>
                    )}
                  </Link>
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );
}

function Logo({ collapsed }: { collapsed: boolean }) {
  const connected = useLive((s) => s.connected);
  return (
    <div
      className={cn(
        "flex items-center border-b border-line/10 px-4 py-4",
        collapsed ? "justify-center" : "gap-3",
      )}
    >
      <span className="relative rounded-xl bg-brand-grad p-2 text-white shadow-glow-sm">
        <ShieldHalf className="h-5 w-5" />
        <span
          className={cn(
            "absolute -right-0.5 -top-0.5 h-2.5 w-2.5 rounded-full border-2 border-surface",
            connected ? "bg-success" : "bg-warning",
          )}
        />
      </span>
      {!collapsed && (
        <div className="min-w-0 leading-tight">
          <p className="truncate text-sm font-semibold tracking-tight text-ink">
            UPI Sentinel
          </p>
          <p className="truncate text-[11px] text-faint">
            Fraud Operations Console
          </p>
        </div>
      )}
    </div>
  );
}

export function Sidebar({
  collapsed,
  mobileOpen,
  onCloseMobile,
}: {
  collapsed: boolean;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}) {
  return (
    <>
      {/* Desktop rail */}
      <aside
        className={cn(
          "sticky top-0 hidden h-screen shrink-0 flex-col border-r border-line/10 bg-line/[0.03] backdrop-blur-md transition-[width] duration-300 ease-out md:flex",
          collapsed ? "w-[78px]" : "w-64",
        )}
      >
        <Logo collapsed={collapsed} />
        <NavContent collapsed={collapsed} />
        <div className="border-t border-line/10 px-4 py-3 text-[11px] text-faint">
          {collapsed ? "v0.2" : "v0.2 · real-time backend"}
        </div>
      </aside>

      {/* Mobile drawer */}
      <motion.aside
        className="fixed inset-y-0 left-0 z-50 flex w-72 flex-col border-r border-line/10 bg-surface/95 backdrop-blur-md md:hidden"
        initial={false}
        animate={{ x: mobileOpen ? 0 : "-100%" }}
        transition={{ type: "spring", stiffness: 320, damping: 34 }}
      >
        <div className="flex items-center justify-between pr-3">
          <Logo collapsed={false} />
          <button
            onClick={onCloseMobile}
            className="rounded-lg p-1.5 text-muted hover:bg-line/5 hover:text-ink"
            aria-label="Close navigation"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <NavContent collapsed={false} onNavigate={onCloseMobile} />
      </motion.aside>
    </>
  );
}
