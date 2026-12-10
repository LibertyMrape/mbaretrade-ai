import { Skeleton } from "@/components/ui/skeleton";

export function AuthFormSkeleton({ fields }: { fields: number }) {
  return (
    <div className="grid gap-7" aria-hidden>
      <div className="grid gap-2">
        <Skeleton className="h-8 w-40" />
        <Skeleton className="h-4 w-64" />
      </div>
      <div className="grid gap-5">
        {Array.from({ length: fields }, (_, i) => (
          <div key={i} className="grid gap-2">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-10 w-full" />
          </div>
        ))}
        <Skeleton className="mt-1 h-11 w-full" />
      </div>
    </div>
  );
}
