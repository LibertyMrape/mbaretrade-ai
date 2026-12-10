"use client";

import { Info, RotateCw, TriangleAlert } from "lucide-react";
import { useEffect, useId, useMemo, useState } from "react";
import { FormAlert } from "@/components/auth/form-alert";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Skeleton } from "@/components/ui/skeleton";
import { marketApi } from "@/lib/market-api";
import { marketErrorMessage, type PriceHistory } from "@/lib/market-client";
import {
  catalogueChoices,
  describeBand,
  describeFreshness,
  formatMarketDate,
  formatMarketMoney,
  MODEL_DISCLAIMER,
  type FairPriceBand,
  type MarketCurrency,
} from "@/lib/market-view";
import { localIsoDate } from "./local-date";
import { MarketFrame } from "./market-frame";
import { ModelLabel } from "./model-label";
import { NativeSelect } from "./native-select";
import { PriceChart } from "./price-chart";
import { commodityLabel, useCommodities } from "./use-commodities";

/** A response tagged with the query it answers, so loading is derived (key !== current key), not stored. */
type Tagged<T> = { key: string; data: T; error: null } | { key: string; data: null; error: string };

export function MarketDashboard() {
  return (
    <MarketFrame
      title="Market prices"
      description="Price history (a labelled synthetic demo series unless the public WFP dataset is installed) and a model's fair-price range for the day you pick. Use it to sense-check a price, not to set one."
    >
      <DashboardBody />
    </MarketFrame>
  );
}

function DashboardBody() {
  const { state, retry } = useCommodities();
  const [commodity, setCommodity] = useState("");
  const [market, setMarket] = useState("");
  const [currency, setCurrency] = useState<MarketCurrency>("USD");
  const [on, setOn] = useState(() => localIsoDate(1));
  const [prices, setPrices] = useState<Tagged<PriceHistory> | null>(null);
  const [band, setBand] = useState<Tagged<FairPriceBand> | null>(null);
  const [reload, setReload] = useState(0);
  const dateId = useId();

  const items = useMemo(() => (state.status === "ready" ? state.catalogue.items : []), [state]);
  // Only offer combinations that have a recorded series; never fall back to another currency's data.
  const choices = useMemo(() => catalogueChoices(items, { commodity, market, currency }), [items, commodity, market, currency]);
  const activeCommodity = choices.selection?.commodity ?? "";
  const activeMarket = choices.selection?.market ?? "";
  const activeCurrency: MarketCurrency = choices.selection?.currency ?? currency;
  const markets = choices.markets;

  const pricesKey = JSON.stringify([activeCommodity, activeMarket, activeCurrency, reload]);
  const bandKey = JSON.stringify([activeCommodity, activeMarket, activeCurrency, on, reload]);

  useEffect(() => {
    if (!activeCommodity) return;
    let cancelled = false;
    const q = { commodity: activeCommodity, market: activeMarket || undefined, currency: activeCurrency };
    marketApi.prices(q).then(
      (data) => !cancelled && setPrices({ key: pricesKey, data, error: null }),
      (e) => !cancelled && setPrices({ key: pricesKey, data: null, error: marketErrorMessage(e, { currency: q.currency }) }),
    );
    return () => {
      cancelled = true;
    };
  }, [pricesKey, activeCommodity, activeMarket, activeCurrency]);

  useEffect(() => {
    if (!activeCommodity) return;
    let cancelled = false;
    const q = { commodity: activeCommodity, market: activeMarket || undefined, currency: activeCurrency, on };
    marketApi.forecast(q).then(
      (data) => !cancelled && setBand({ key: bandKey, data, error: null }),
      (e) => !cancelled && setBand({ key: bandKey, data: null, error: marketErrorMessage(e, { currency: q.currency }) }),
    );
    return () => {
      cancelled = true;
    };
  }, [bandKey, activeCommodity, activeMarket, activeCurrency, on]);

  if (state.status === "loading") return <DashboardSkeleton />;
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
  if (items.length === 0) {
    return <FormAlert tone="info" title="No market data yet">The server has no commodities to show.</FormAlert>;
  }

  const pricesBusy = prices?.key !== pricesKey;
  const bandBusy = band?.key !== bandKey;
  // While a new answer loads, the previous one stays on screen (faded), but only if it is in the
  // currency now selected: USD and ZiG are never drawn on one axis.
  const history = prices?.data && prices.data.currency === activeCurrency ? prices.data : null;
  const fair = band?.data && band.data.currency === activeCurrency ? band.data : null;
  const pricesError = !pricesBusy && prices?.error ? prices.error : null;
  const bandError = !bandBusy && band?.error ? band.error : null;
  const fairText = fair ? describeBand(fair) : null;
  const freshness = fair ? describeFreshness(fair) : null;
  const latest = history?.observations[history.observations.length - 1] ?? null;
  const unit = fair?.unit ?? history?.unit ?? choices.selection?.unit ?? "unit";
  const marketName = fair?.market ?? history?.market ?? (activeMarket || "Default market");
  const busy = pricesBusy || bandBusy;

  return (
    <div className="grid gap-6">
      {/* Filters: one row, above everything they scope. */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <NativeSelect
          label="Commodity"
          value={activeCommodity}
          onChange={setCommodity}
          options={choices.commodities.map((c) => ({ value: c, label: commodityLabel(c) }))}
        />
        <NativeSelect
          label="Market"
          value={activeMarket}
          onChange={setMarket}
          disabled={markets.length <= 1}
          options={markets.length ? markets.map((m: string) => ({ value: m, label: m })) : [{ value: "", label: marketName }]}
        />
        <NativeSelect
          label="Currency (never converted)"
          value={activeCurrency}
          onChange={(v) => setCurrency(v as MarketCurrency)}
          options={choices.currencies
            .filter((c) => c.available)
            .map(({ currency: c }) => ({ value: c, label: c === "USD" ? "US$ (USD)" : "ZiG" }))}
        />
        <div className="grid gap-1.5">
          <label htmlFor={dateId} className="text-xs font-medium text-muted-foreground">
            Forecast for
          </label>
          <Input
            id={dateId}
            type="date"
            value={on}
            min={localIsoDate(0)}
            onChange={(e) => e.target.value && setOn(e.target.value)}
          />
        </div>
      </div>

      <div aria-live="polite" className="sr-only">
        {busy ? "Loading prices…" : fairText ? fairText.sentence : ""}
      </div>

      {/* Headline: the band in words, with its label. */}
      <section aria-labelledby="band-h" className="grid gap-4 rounded-xl border bg-card p-5 sm:p-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="grid gap-1">
            <h2 id="band-h" className="text-sm font-medium text-muted-foreground">
              Fair-price range · {commodityLabel(activeCommodity)} · {marketName}
              {fair ? ` · ${formatMarketDate(fair.on)}` : ""}
            </h2>
            {fairText ? (
              <p className="text-3xl font-semibold tracking-[-0.02em] tabular-nums">{fairText.range}</p>
            ) : bandError ? (
              <p className="text-sm text-muted-foreground">No forecast: {bandError}</p>
            ) : (
              <Skeleton className="h-9 w-64" />
            )}
          </div>
          <ModelLabel>Model estimate, not advice</ModelLabel>
        </div>

        {freshness && (
          <div role="note" className="flex items-start gap-3 rounded-lg border border-dashed border-destructive/50 bg-destructive/5 px-4 py-3 text-sm">
            <TriangleAlert className="mt-0.5 size-4 shrink-0 text-destructive" aria-hidden />
            <p>
              <span className="font-medium">{freshness.title}.</span>{" "}
              <span className="text-muted-foreground">{freshness.body}</span>
            </p>
          </div>
        )}

        <dl className="grid grid-cols-2 gap-4 border-t pt-4 sm:grid-cols-4">
          <Stat label="Middle estimate" value={fair ? formatMarketMoney(fair.mid, fair.currency) : "—"} />
          <Stat
            label="Coverage"
            value={fairText?.coverage ?? "—"}
            hint={fairText ? `The model expects about ${fairText.coverage} of prices to fall in this range.` : undefined}
          />
          <Stat
            label="Latest recorded"
            value={latest && history ? formatMarketMoney(latest.price, history.currency) : "—"}
            hint={latest ? `on ${formatMarketDate(latest.observed_on)}` : undefined}
          />
          <Stat label="Unit" value={`per ${unit}`} />
        </dl>
      </section>

      <section aria-labelledby="chart-h" className="grid gap-4 rounded-xl border bg-card p-5 sm:p-6">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="chart-h" className="font-semibold">
            Price history
          </h2>
          <p className="text-xs text-muted-foreground">
            {activeCurrency === "USD" ? "US$" : "ZiG"} per {unit}
          </p>
        </div>
        {pricesError && !fair ? (
          <div className="grid gap-3">
            <FormAlert tone="error" title="Could not load price history">
              {pricesError}
            </FormAlert>
            <Button variant="outline" className="w-fit" onClick={() => setReload((n) => n + 1)}>
              <RotateCw aria-hidden /> Try again
            </Button>
          </div>
        ) : history || fair ? (
          <>
            {pricesError && (
              <p role="alert" className="text-sm text-destructive">
                Price history did not load: {pricesError}
              </p>
            )}
            <PriceChart points={history?.observations ?? []} band={fair} currency={activeCurrency} unit={unit} busy={busy} />
          </>
        ) : (
          <Skeleton className="h-[260px] w-full" />
        )}

        <div className="grid gap-1 border-t pt-4 text-xs text-muted-foreground">
          <p className="flex items-start gap-1.5">
            <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            <span>
              {MODEL_DISCLAIMER} The range is advisory only and never changes the limits your agent negotiates within.
            </span>
          </p>
          {history && <p>Price series: {history.provenance}</p>}
          {fairText && <p>{fairText.anchor}.</p>}
          {fairText && <p>{fairText.provenance}</p>}
        </div>
      </section>
    </div>
  );
}

function Stat({ label, value, hint }: { label: string; value: string; hint?: string }) {
  return (
    <div className="grid gap-0.5">
      <dt className="text-xs text-muted-foreground">{label}</dt>
      <dd className="text-lg font-semibold tabular-nums">{value}</dd>
      {hint && <dd className="text-xs text-muted-foreground">{hint}</dd>}
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div role="status" aria-label="Loading market data" className="grid gap-6">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-[62px]" />
        ))}
      </div>
      <Skeleton className="h-40 rounded-xl" />
      <Skeleton className="h-80 rounded-xl" />
    </div>
  );
}
