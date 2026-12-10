"use client";

import { CalendarClock, Loader2, RotateCw, Star, TriangleAlert } from "lucide-react";
import { useId, useState, type FormEvent } from "react";
import { FormAlert } from "@/components/auth/form-alert";
import { localIsoDate } from "@/components/market/local-date";
import { MarketFrame } from "@/components/market/market-frame";
import { ModelLabel } from "@/components/market/model-label";
import { NativeSelect } from "@/components/market/native-select";
import { commodityLabel, useCommodities } from "@/components/market/use-commodities";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { marketApi } from "@/lib/market-api";
import { marketErrorMessage, type ArrivalPlan } from "@/lib/market-client";
import {
  catalogueChoices,
  describeBand,
  describeSlot,
  formatMarketDate,
  MODELLED_LABEL,
  type CongestionLevel,
} from "@/lib/market-view";
import { cn } from "@/lib/utils";

export function LogisticsPlanner() {
  return (
    <MarketFrame
      title="Arrival planner"
      description="Pick a commodity and a day to see the arrival windows a model expects to be quieter at Mbare Musika. These are modelled estimates, not live traffic."
    >
      <PlannerBody />
    </MarketFrame>
  );
}

type PlanView = ArrivalPlan & { commodity: string };
type Result = { status: "idle" } | { status: "loading" } | { status: "ok"; plan: PlanView } | { status: "error"; message: string };

function PlannerBody() {
  const { state, retry } = useCommodities();
  const [commodity, setCommodity] = useState("");
  const [day, setDay] = useState(() => localIsoDate(1));
  const [result, setResult] = useState<Result>({ status: "idle" });
  const dayId = useId();

  if (state.status === "loading") return <Skeleton className="h-40 rounded-xl" />;
  if (state.status === "error") {
    return (
      <div className="grid gap-3">
        <FormAlert tone="offline" title="Could not load the commodity list">
          {state.message}
        </FormAlert>
        <Button variant="outline" className="w-fit" onClick={retry}>
          <RotateCw aria-hidden /> Try again
        </Button>
      </div>
    );
  }
  const items = state.catalogue.items;
  // Prefer a series at Mbare Musika so the plan can carry a (never converted) fair-price band.
  const choices = catalogueChoices(items, { commodity, market: "Mbare", currency: "USD" });
  const active = choices.selection?.commodity ?? "";

  const onSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (!active || !day) return;
    setResult({ status: "loading" });
    try {
      const s = choices.selection;
      const plan = await marketApi.recommendArrival(
        s ? { commodity: active, day, market: s.market, currency: s.currency } : { commodity: active, day },
      );
      setResult({ status: "ok", plan: { ...plan, commodity: active } });
    } catch (err) {
      setResult({ status: "error", message: marketErrorMessage(err) });
    }
  };

  return (
    <div className="grid gap-6">
      <div
        role="note"
        className="flex items-start gap-3 rounded-lg border border-dashed bg-muted px-4 py-3 text-sm"
      >
        <TriangleAlert className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
        <p>
          <span className="font-medium">{MODELLED_LABEL}.</span>{" "}
          <span className="text-muted-foreground">
            Windows come from a model of typical arrivals, not from sensors, cameras or live traffic. Plan with them, then
            check conditions on the day.
          </span>
        </p>
      </div>

      <form onSubmit={onSubmit} className="grid items-end gap-3 rounded-xl border bg-card p-5 sm:grid-cols-[1fr_1fr_auto] sm:p-6">
        <NativeSelect
          label="Commodity"
          value={active}
          onChange={setCommodity}
          options={choices.commodities.map((c) => ({ value: c, label: commodityLabel(c) }))}
          disabled={items.length === 0}
        />
        <div className="grid gap-1.5">
          <label htmlFor={dayId} className="text-xs font-medium text-muted-foreground">
            Market day
          </label>
          <Input id={dayId} type="date" value={day} min={localIsoDate(0)} onChange={(e) => setDay(e.target.value)} required />
        </div>
        <Button type="submit" size="lg" disabled={!active || !day || result.status === "loading"}>
          {result.status === "loading" ? <Loader2 className="animate-spin" aria-hidden /> : <CalendarClock aria-hidden />}
          {result.status === "loading" ? "Planning…" : "Plan arrival"}
        </Button>
      </form>

      <div aria-live="polite">
        {result.status === "error" && (
          <FormAlert tone="error" title="Could not plan arrival">
            {result.message}
          </FormAlert>
        )}
        {result.status === "loading" && (
          <div className="grid gap-2" role="status" aria-label="Planning arrival">
            {[0, 1, 2].map((i) => (
              <Skeleton key={i} className="h-16 rounded-lg" />
            ))}
          </div>
        )}
        {result.status === "ok" && <SlotList plan={result.plan} />}
      </div>
    </div>
  );
}

function SlotList({ plan }: { plan: PlanView }) {
  if (plan.slots.length === 0) {
    return <FormAlert tone="info" title="No windows for that day">The model has no arrival windows for this choice.</FormAlert>;
  }
  return (
    <section aria-labelledby="slots-h" className="grid gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="slots-h" className="font-semibold">
          {commodityLabel(plan.commodity)} · {plan.weekday} {formatMarketDate(plan.day)}
        </h2>
        <ModelLabel>{MODELLED_LABEL}</ModelLabel>
      </div>
      <ul className="grid gap-2">
        {plan.slots.map((slot, index) => {
          const d = describeSlot(slot, index);
          return (
            <li
              key={`${slot.start}-${slot.end}`}
              aria-label={d.ariaLabel}
              className={cn(
                "grid gap-2 rounded-lg border bg-card px-4 py-3 sm:grid-cols-[8rem_1fr_auto] sm:items-center",
                d.recommended && "border-primary ring-1 ring-primary/30",
              )}
            >
              <span className="text-lg font-semibold tabular-nums">{d.time}</span>
              <span className="grid gap-0.5">
                <span className="flex items-center gap-2 text-sm">
                  <CongestionMeter level={d.level} />
                  {d.congestion}
                </span>
                {slot.reasons.length > 0 && (
                  <span className="text-xs text-muted-foreground">{slot.reasons.join(" · ")}</span>
                )}
              </span>
              {d.recommended ? (
                <span className="inline-flex w-fit items-center gap-1 rounded-full bg-primary px-2.5 py-0.5 text-xs font-medium text-primary-foreground">
                  <Star className="size-3" aria-hidden /> {d.rank}
                </span>
              ) : (
                <span className="text-xs text-muted-foreground">{d.rank}</span>
              )}
            </li>
          );
        })}
      </ul>
      {plan.price_band && (
        <p className="rounded-lg border bg-card px-4 py-3 text-sm">
          <span className="font-medium">Fair-price context: {describeBand({ ...plan.price_band, anchor_age_days: null, stale: false, disclaimer: plan.disclaimer }).range}.</span>{" "}
          <span className="text-muted-foreground">{plan.price_band.note}</span>
        </p>
      )}
      <details className="text-xs text-muted-foreground">
        <summary className="cursor-pointer">Model assumptions ({plan.profile_version})</summary>
        <ul className="mt-2 list-disc pl-5">
          {plan.assumptions.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
      </details>
      <p className="text-xs text-muted-foreground">{plan.disclaimer} Every window above is a modelled estimate, not a measurement.</p>
    </section>
  );
}

/** Three bars, filled up to the level. Paired with the level in words, so never colour alone. */
function CongestionMeter({ level }: { level: CongestionLevel }) {
  const filled = level === "low" ? 1 : level === "medium" ? 2 : 3;
  return (
    <span className="flex items-end gap-0.5" aria-hidden>
      {[1, 2, 3].map((n) => (
        <span
          key={n}
          className={cn("w-1.5 rounded-sm", n <= filled ? "bg-foreground/70" : "bg-border")}
          style={{ height: 4 + n * 3 }}
        />
      ))}
    </span>
  );
}
