import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import type { ReactNode } from "react";
import { BrandMark } from "./brand-mark";
import { SiteFooter } from "./auth/site-footer";
import { ThemeToggle } from "./theme-toggle";

/** Public, readable legal page (no sign-in needed). */
export function LegalPage({ title, updated, children }: { title: string; updated: string; children: ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4 sm:px-6">
        <Link href="/" className="flex items-center gap-2 rounded-md text-[15px] font-semibold tracking-tight">
          <BrandMark />
          MbareTrade AI
        </Link>
        <div className="ml-auto">
          <ThemeToggle />
        </div>
      </header>
      <main className="mx-auto w-full max-w-2xl flex-1 px-4 py-10 sm:px-6 sm:py-14">
        <Link
          href="/"
          className="inline-flex items-center gap-1.5 rounded-md text-sm text-muted-foreground hover:text-foreground max-sm:min-h-11"
        >
          <ArrowLeft className="size-4" aria-hidden />
          Back to MbareTrade AI
        </Link>
        <p className="mt-6 inline-flex rounded-full border border-dashed px-2.5 py-1 text-xs font-medium text-muted-foreground">
          Draft – to be reviewed by counsel
        </p>
        <h1 className="mt-4 text-3xl font-semibold tracking-[-0.02em]">{title}</h1>
        <p className="mt-2 text-sm text-muted-foreground">Last updated {updated}</p>
        <div className="mt-8 grid gap-8 text-[15px] leading-relaxed [&_h2]:text-lg [&_h2]:font-semibold [&_h2]:tracking-tight [&_li]:mt-1.5 [&_p]:mt-2 [&_ul]:mt-2 [&_ul]:list-disc [&_ul]:pl-5 [&_a]:font-medium [&_a]:underline [&_a]:underline-offset-4">
          {children}
        </div>
      </main>
      <SiteFooter className="border-t" />
    </div>
  );
}
