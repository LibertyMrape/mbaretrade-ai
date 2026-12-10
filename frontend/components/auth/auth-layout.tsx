import Link from "next/link";
import type { ReactNode } from "react";
import { BrandMark } from "@/components/brand-mark";
import { ThemeToggle } from "@/components/theme-toggle";
import { DemoBadge } from "./demo-badge";
import { SiteFooter } from "./site-footer";

/**
 * Split layout for the signed-out pages: the form on the left (the only thing on phones),
 * a quiet navy brand panel on the right from lg up.
 */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="grid min-h-dvh lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="flex min-w-0 flex-col px-5 py-4 sm:px-10 sm:py-6">
        <header className="flex items-center gap-2">
          <Link
            href="/"
            className="flex items-center gap-2 rounded-md text-[15px] font-semibold tracking-tight whitespace-nowrap"
          >
            <BrandMark />
            MbareTrade AI
          </Link>
          <div className="ml-auto flex items-center gap-2">
            <DemoBadge className="max-[380px]:hidden" />
            <ThemeToggle />
          </div>
        </header>
        <DemoBadge className="mt-3 self-start min-[381px]:hidden" />
        <main className="flex flex-1 items-center justify-center py-10 sm:py-14">
          <div className="w-full max-w-sm">{children}</div>
        </main>
        <SiteFooter className="px-0 sm:px-0" note="You are signed out after 15 minutes of inactivity." />
      </div>
      <BrandPanel />
    </div>
  );
}

function BrandPanel() {
  return (
    <aside
      aria-label="About MbareTrade AI"
      className="relative hidden overflow-hidden bg-[#001C5C] text-white lg:flex lg:flex-col lg:justify-between lg:p-12 xl:p-16 dark:border-l dark:border-border dark:bg-[#040E2E]"
    >
      {/* Soft navy light and a fine grid: texture without noise. */}
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 bg-[radial-gradient(120%_80%_at_100%_0%,#072C88_0%,transparent_60%)] dark:bg-[radial-gradient(120%_80%_at_100%_0%,#0A1F63_0%,transparent_60%)]"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute inset-0 opacity-[0.07] [background-image:linear-gradient(#fff_1px,transparent_1px),linear-gradient(90deg,#fff_1px,transparent_1px)] [background-size:48px_48px] [mask-image:radial-gradient(70%_60%_at_60%_40%,#000,transparent)]"
      />

      <p className="relative text-sm font-medium text-[#B9C7EC]">Mbare Musika market, Harare</p>

      <div className="relative">
        <PriceRail />
        <h2 className="mt-10 max-w-md text-4xl leading-[1.1] font-semibold tracking-[-0.025em] text-balance">
          Haggle hard. Never cross the line.
        </h2>
        <p className="mt-4 max-w-md text-base leading-relaxed text-[#C9D4F0]">
          MbareTrade AI trades produce at fair market prices and never binds to a deal outside its limit. Sign in to
          negotiate with it.
        </p>
      </div>

      <ul className="relative grid gap-2 text-sm text-[#C9D4F0]">
        <li className="flex items-center gap-2">
          <span aria-hidden className="size-1.5 rounded-full bg-[#14E0A1]" />
          Prices in USD or ZiG, never converted
        </li>
        <li className="flex items-center gap-2">
          <span aria-hidden className="size-1.5 rounded-full bg-[#14E0A1]" />A deal binds only when both sides agree
        </li>
      </ul>
    </aside>
  );
}

/** The app's price rail in miniature: two offers converging on a mint deal point. */
function PriceRail() {
  return (
    <svg viewBox="0 0 420 120" className="w-full max-w-md" aria-hidden>
      <line x1="10" y1="60" x2="410" y2="60" stroke="#ffffff" strokeOpacity="0.18" strokeWidth="2" />
      {[10, 110, 210, 310, 410].map((x) => (
        <line key={x} x1={x} y1="54" x2={x} y2="66" stroke="#ffffff" strokeOpacity="0.25" strokeWidth="2" />
      ))}
      {/* Seller lane (top), conceding from the right. */}
      <path d="M380 30 L330 30 L290 30 L262 30" stroke="#9DB7FF" strokeWidth="2" strokeDasharray="2 6" strokeLinecap="round" fill="none" />
      <circle cx="380" cy="30" r="5" fill="#9DB7FF" fillOpacity="0.45" />
      <circle cx="330" cy="30" r="5" fill="#9DB7FF" fillOpacity="0.7" />
      <circle cx="262" cy="30" r="7" fill="#9DB7FF" />
      {/* Buyer lane (bottom), conceding from the left. */}
      <path d="M60 90 L140 90 L200 90 L238 90" stroke="#ffffff" strokeOpacity="0.6" strokeWidth="2" strokeDasharray="2 6" strokeLinecap="round" fill="none" />
      <circle cx="60" cy="90" r="5" fill="#ffffff" fillOpacity="0.35" />
      <circle cx="140" cy="90" r="5" fill="#ffffff" fillOpacity="0.6" />
      <circle cx="238" cy="90" r="7" fill="#ffffff" />
      {/* The deal. */}
      <circle cx="250" cy="60" r="16" fill="#14E0A1" fillOpacity="0.18" />
      <circle cx="250" cy="60" r="8" fill="#14E0A1" />
    </svg>
  );
}
