import { FlaskConical } from "lucide-react";
import { cn } from "@/lib/utils";

/**
 * The honesty label that travels with every model number: what it is, and that it is not advice
 * or measurement. Text, not colour alone.
 */
export function ModelLabel({ children, className }: { children: string; className?: string }) {
  return (
    <span
      className={cn(
        "inline-flex w-fit items-center gap-1.5 rounded-full border border-dashed border-border bg-muted px-2.5 py-0.5 text-xs font-medium text-muted-foreground",
        className,
      )}
    >
      <FlaskConical className="size-3.5" aria-hidden />
      {children}
    </span>
  );
}
