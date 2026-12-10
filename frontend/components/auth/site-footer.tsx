import Link from "next/link";
import { cn } from "@/lib/utils";

/** Quiet legal footer: Privacy and Terms, available signed in or out. */
export function SiteFooter({ className, note }: { className?: string; note?: string }) {
  return (
    <footer
      className={cn(
        "flex flex-wrap items-center justify-start gap-x-6 gap-y-1 px-4 py-4 text-xs text-muted-foreground sm:px-6",
        className,
      )}
    >
      <p>{note ?? "MbareTrade AI · Mbare Musika negotiation assistant"}</p>
      <nav aria-label="Legal" className="flex items-center gap-4">
        <Link href="/privacy" className="rounded underline-offset-4 hover:text-foreground hover:underline max-sm:py-2">
          Privacy
        </Link>
        <Link href="/terms" className="rounded underline-offset-4 hover:text-foreground hover:underline max-sm:py-2">
          Terms
        </Link>
      </nav>
    </footer>
  );
}
