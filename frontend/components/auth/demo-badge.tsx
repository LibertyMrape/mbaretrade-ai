import { TriangleAlert } from "lucide-react";
import { DEMO_MODE } from "@/lib/api";
import { cn } from "@/lib/utils";

/** Visible whenever the in-browser mock (NEXT_PUBLIC_USE_MOCK=1) is answering, including mock auth. */
export function DemoBadge({ className }: { className?: string }) {
  if (!DEMO_MODE) return null;
  return (
    <span
      className={cn(
        "inline-flex h-7 items-center gap-1.5 rounded-full border border-dashed border-destructive/60 bg-destructive/5 px-2.5 text-xs font-medium whitespace-nowrap text-destructive",
        className,
      )}
      title="An in-browser stand-in is answering. Accounts and sessions here are not secure."
    >
      <TriangleAlert className="size-3.5" aria-hidden />
      Demo mode – not secure
    </span>
  );
}
