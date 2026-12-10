"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { CalendarClock, LineChart, MessageSquareText } from "lucide-react";
import type { ReactNode } from "react";
import { PlatformShell } from "@/components/platform-shell";
import { cn } from "@/lib/utils";

export const MARKET_TOOLS = [
  { href: "/market", label: "Market prices", icon: LineChart },
  { href: "/logistics", label: "Arrival planner", icon: CalendarClock },
  { href: "/sms", label: "SMS simulator", icon: MessageSquareText },
] as const;

/** Compact inline tabs retained for backwards compatibility where needed. */
export function MarketNav() {
  const pathname = usePathname();
  return (
    <nav aria-label="Market tools" className="flex gap-1 overflow-x-auto">
      {MARKET_TOOLS.map(({ href, label, icon: Icon }) => {
        const current = pathname === href;
        return (
          <Link
            key={href}
            href={href}
            aria-current={current ? "page" : undefined}
            className={cn(
              "inline-flex h-8 shrink-0 items-center gap-1.5 rounded-md px-3 text-xs font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
              current
                ? "bg-secondary text-foreground"
                : "text-muted-foreground hover:bg-secondary/50 hover:text-foreground",
            )}
          >
            <Icon className="size-3.5" aria-hidden />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}

/** Unified dashboard-style shell shared by /market, /logistics, and /sms. */
export function MarketFrame({
  title,
  description,
  children,
}: {
  title: string;
  description: ReactNode;
  children: ReactNode;
}) {
  return (
    <PlatformShell>
      <div className="space-y-6">
        <div className="flex flex-col gap-1 border-b border-border/70 pb-5">
          <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
          <p className="max-w-2xl text-sm text-muted-foreground">{description}</p>
        </div>
        <div>{children}</div>
      </div>
    </PlatformShell>
  );
}

/** Minimal link kept exported for any legacy import; SiteHeader now renders flat nav directly. */
export function MarketToolsLink() {
  return null;
}
