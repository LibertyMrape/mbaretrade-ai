"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  CalendarClock,
  ChevronsLeft,
  ChevronsRight,
  Handshake,
  LineChart,
  MessageSquareText,
  ShieldCheck,
  Sprout,
  UserRound,
} from "lucide-react";
import { useState, type ComponentType, type ReactNode } from "react";
import { DemoBadge } from "@/components/auth/demo-badge";
import { useLanguage } from "@/components/language-provider";
import { SiteHeader } from "@/components/site-header";
import { cn } from "@/lib/utils";

export interface NavItem {
  href: string;
  label: string;
  icon: ComponentType<{ className?: string }>;
}

export interface NavSection {
  title: string;
  items: NavItem[];
}

export function usePlatformNav(): NavSection[] {
  const { t } = useLanguage();
  return [
    {
      title: "Trade",
      items: [{ href: "/", label: t.intelligence.backToTrading, icon: Handshake }],
    },
    {
      title: "Intelligence",
      items: [
        { href: "/intelligence", label: t.intelligence.navLabel, icon: Sprout },
        { href: "/market", label: "Market prices", icon: LineChart },
      ],
    },
    {
      title: "Smart City",
      items: [
        { href: "/logistics", label: "Arrival planner", icon: CalendarClock },
        { href: "/sms", label: "SMS simulator", icon: MessageSquareText },
      ],
    },
    {
      title: "Govern",
      items: [{ href: "/account", label: "Account", icon: UserRound }],
    },
  ];
}

/**
 * Clean shell for intelligence, market, logistics, and SMS pages:
 * unified flat top bar + quiet collapsible left rail + spacious aligned canvas.
 */
export function PlatformShell({
  children,
  status,
}: {
  children: ReactNode;
  status?: ReactNode;
}) {
  const pathname = usePathname();
  const sections = usePlatformNav();
  const [collapsed, setCollapsed] = useState(false);

  const flatItems = sections.flatMap((s) => s.items);

  return (
    <div className="flex min-h-dvh flex-col bg-background">
      <SiteHeader showViewToggle={false} status={status ?? <DemoBadge />} />

      {/* Mobile horizontal nav strip (compact, single line, zero clutter) */}
      <nav
        aria-label="Workspace sections"
        className="flex items-center gap-1 overflow-x-auto border-b border-border/70 bg-background/95 px-4 py-2 lg:hidden"
      >
        {flatItems.map(({ href, label, icon: Icon }) => {
          const active = pathname === href;
          return (
            <Link
              key={href}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-2.5 text-xs font-medium transition-colors",
                active
                  ? "bg-secondary text-foreground"
                  : "text-muted-foreground hover:bg-secondary/50 hover:text-foreground",
              )}
            >
              <Icon className={cn("size-3.5", active && "text-deal-text")} aria-hidden />
              {label}
            </Link>
          );
        })}
      </nav>

      <div className="flex min-h-0 flex-1">
        {/* Desktop quiet collapsible sidebar (rail) */}
        <aside
          aria-label="Workspace navigation"
          className={cn(
            "hidden shrink-0 flex-col border-r border-border/70 bg-background/60 transition-[width] duration-200 lg:flex",
            collapsed ? "w-16" : "w-56",
          )}
        >
          <div className="flex-1 space-y-5 overflow-y-auto px-3 py-5">
            {sections.map((section) => (
              <div key={section.title}>
                {!collapsed && (
                  <p className="mb-1.5 px-2.5 text-[11px] font-medium tracking-wider text-muted-foreground/80 uppercase">
                    {section.title}
                  </p>
                )}
                <ul className="space-y-0.5">
                  {section.items.map(({ href, label, icon: Icon }) => {
                    const active = pathname === href;
                    return (
                      <li key={href}>
                        <Link
                          href={href}
                          title={collapsed ? label : undefined}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "flex h-9 items-center gap-2.5 rounded-lg px-2.5 text-[13px] font-medium transition-colors",
                            collapsed && "justify-center px-0",
                            active
                              ? "bg-secondary text-foreground shadow-2xs"
                              : "text-muted-foreground hover:bg-secondary/50 hover:text-foreground",
                          )}
                        >
                          <Icon
                            className={cn("size-4 shrink-0", active ? "text-deal-text" : "text-muted-foreground")}
                            aria-hidden
                          />
                          {!collapsed && <span className="truncate">{label}</span>}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            ))}
          </div>

          {/* Bottom advisory seal + collapse toggle */}
          <div className="flex items-center justify-between border-t border-border/70 px-3 py-2.5">
            {!collapsed && (
              <div className="flex min-w-0 items-center gap-2 rounded-md border border-border/70 bg-card/60 px-2.5 py-1.5 text-[11px] font-medium text-muted-foreground">
                <ShieldCheck className="size-3.5 shrink-0 text-deal-text" aria-hidden />
                <span className="truncate">Deterministic Core</span>
              </div>
            )}
            <button
              type="button"
              onClick={() => setCollapsed((v) => !v)}
              aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              className={cn(
                "grid size-8 shrink-0 place-items-center rounded-md text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground",
                collapsed && "mx-auto",
              )}
            >
              {collapsed ? <ChevronsRight className="size-4" /> : <ChevronsLeft className="size-4" />}
            </button>
          </div>
        </aside>

        {/* Main aligned content canvas */}
        <main className="min-w-0 flex-1 overflow-x-hidden">
          <div className="mx-auto w-full max-w-[1280px] px-4 py-6 sm:px-6 lg:px-8">{children}</div>
        </main>
      </div>
    </div>
  );
}
