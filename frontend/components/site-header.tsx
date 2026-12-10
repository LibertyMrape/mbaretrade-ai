"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { cn } from "@/lib/utils";
import { UserMenu } from "./auth/user-menu";
import { BrandMark } from "./brand-mark";
import { useLanguage } from "./language-provider";
import { LanguageSwitcher } from "./language-switcher";
import { ThemeToggle } from "./theme-toggle";
import { ViewModeToggle } from "./view-mode";

/**
 * Clean top header:
 * Brand on the left; flat text primary nav + quiet aligned utility cluster on the right.
 */
export function SiteHeader({
  role,
  status,
  action,
  showViewToggle = true,
}: {
  role?: ReactNode;
  status?: ReactNode;
  action?: ReactNode;
  showViewToggle?: boolean;
}) {
  const pathname = usePathname();
  const { t } = useLanguage();

  const navLinks = [
    { href: "/", label: t.intelligence.backToTrading },
    { href: "/intelligence", label: t.intelligence.navLabel },
    { href: "/market", label: "Prices" },
    { href: "/logistics", label: "Arrivals" },
    { href: "/sms", label: "SMS" },
  ];

  return (
    <header className="sticky top-0 z-30 h-14 shrink-0 border-b border-border/70 bg-background/85 backdrop-blur-md">
      <div className="flex h-full w-full items-center gap-3 px-4 sm:px-6">
        {/* Left: Brand + optional active-trade role tag */}
        <div className="flex min-w-0 items-center gap-3">
          <Link
            href="/"
            className="flex items-center gap-2 rounded-md text-[15px] font-semibold tracking-tight whitespace-nowrap outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
          >
            <BrandMark />
            <span className="max-[480px]:sr-only">MbareTrade AI</span>
          </Link>
          {role && <div className="hidden md:flex items-center">{role}</div>}
        </div>

        {/* Right: Clean flat navigation + subtle divider + aligned utility controls */}
        <div className="ml-auto flex items-center gap-1.5 sm:gap-2">
          <nav aria-label="Primary navigation" className="hidden items-center gap-0.5 lg:flex">
            {navLinks.map(({ href, label }) => {
              const active = pathname === href;
              return (
                <Link
                  key={href}
                  href={href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "inline-flex h-8 items-center rounded-md px-2.5 text-[13px] font-medium transition-colors outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50",
                    active
                      ? "text-deal-text font-semibold"
                      : "text-muted-foreground hover:bg-secondary/60 hover:text-foreground",
                  )}
                >
                  {label}
                </Link>
              );
            })}
          </nav>

          <span className="mx-1 hidden h-4 w-px bg-border/80 lg:block" aria-hidden />

          <LanguageSwitcher />
          {showViewToggle && <ViewModeToggle className="hidden xl:flex" />}
          {status && <div className="hidden sm:flex items-center">{status}</div>}
          {action}
          <ThemeToggle />
          <UserMenu />
        </div>
      </div>
    </header>
  );
}
