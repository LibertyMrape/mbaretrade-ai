"use client";

import { useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ChevronDown,
  ChevronUp,
  Database,
  Loader2,
  RefreshCw,
  SlidersHorizontal,
  Volume2,
  VolumeX,
} from "lucide-react";
import { mlApi } from "@/lib/api";
import { asApiError } from "@/lib/errors";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { formatMoney, toCents } from "@/lib/money";
import type {
  Language,
  MLDatasetSampleResponse,
  MLForecastRequest,
  MLForecastResponse,
  MLOverviewResponse,
  SmartCityBayPulse,
} from "@/lib/types";
import { cn } from "@/lib/utils";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { useLanguage } from "@/components/language-provider";
import { PlatformShell } from "@/components/platform-shell";

interface ForecastInputs {
  scenario_id: string;
  season_month: number;
  lorry_arrivals: number;
  rainfall_index: number;
  fuel_index: number;
  spoilage_hours: number;
  bay_occupancy_pct: number;
}

const DEFAULT_INPUTS: ForecastInputs = {
  scenario_id: "MB01",
  season_month: 12,
  lorry_arrivals: 40,
  rainfall_index: 1.0,
  fuel_index: 1.05,
  spoilage_hours: 12,
  bay_occupancy_pct: 65,
};

function formatFeatureLabel(name: string): string {
  return name.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function stressDotClass(stress: "calm" | "busy" | "congested"): string {
  if (stress === "congested") return "bg-destructive";
  if (stress === "busy") return "bg-amber-400";
  return "bg-deal";
}

function riskTextClass(risk: "low" | "medium" | "high"): string {
  if (risk === "high") return "text-destructive";
  if (risk === "medium") return "text-amber-500 dark:text-amber-300";
  return "text-deal-text";
}

export function IntelligenceHub() {
  const { language, t, tts } = useLanguage();
  const forecastReqId = useRef(0);
  const initialForecastLoaded = useRef(false);

  const [overview, setOverview] = useState<MLOverviewResponse | null>(null);
  const [overviewLoading, setOverviewLoading] = useState(true);
  const [overviewError, setOverviewError] = useState<string | null>(null);
  const [refreshTick, setRefreshTick] = useState(0);

  const [inputs, setInputs] = useState<ForecastInputs>(DEFAULT_INPUTS);
  const [forecast, setForecast] = useState<MLForecastResponse | null>(null);
  const [forecastLoading, setForecastLoading] = useState(false);
  const [forecastError, setForecastError] = useState<string | null>(null);

  const [datasetOpen, setDatasetOpen] = useState(false);
  const [datasetFilter, setDatasetFilter] = useState<string>("");
  const [dataset, setDataset] = useState<MLDatasetSampleResponse | null>(null);
  const [datasetLoading, setDatasetLoading] = useState(false);
  const [datasetError, setDatasetError] = useState<string | null>(null);

  const runForecast = useCallback(async (nextInputs: ForecastInputs, lang: Language) => {
    const reqId = ++forecastReqId.current;
    setForecastLoading(true);
    setForecastError(null);
    try {
      const payload: MLForecastRequest = { ...nextInputs, language: lang };
      const res = await mlApi.forecast(payload);
      if (forecastReqId.current === reqId) setForecast(res);
    } catch (err) {
      if (forecastReqId.current === reqId) setForecastError(asApiError(err).detail);
    } finally {
      if (forecastReqId.current === reqId) setForecastLoading(false);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function loadOverview() {
      setOverviewLoading(true);
      setOverviewError(null);
      try {
        const data = await mlApi.overview(language);
        if (cancelled) return;
        setOverview(data);
        setOverviewLoading(false);
        if (!initialForecastLoaded.current) {
          initialForecastLoaded.current = true;
          const first = data.smart_city_pulse[0];
          const seeded: ForecastInputs = first
            ? {
                ...DEFAULT_INPUTS,
                scenario_id: first.scenario_id,
                lorry_arrivals: first.lorry_arrivals,
                bay_occupancy_pct: first.bay_occupancy_pct,
              }
            : DEFAULT_INPUTS;
          setInputs(seeded);
          void runForecast(seeded, language);
        }
      } catch (err) {
        if (cancelled) return;
        setOverviewError(asApiError(err).detail);
        setOverviewLoading(false);
      }
    }
    void loadOverview();
    return () => {
      cancelled = true;
    };
  }, [language, refreshTick, runForecast]);

  useEffect(() => {
    if (!initialForecastLoaded.current) return;
    void runForecast(inputs, language);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [language]);

  useEffect(() => {
    if (!datasetOpen) return;
    let cancelled = false;
    async function loadDataset() {
      setDatasetLoading(true);
      setDatasetError(null);
      try {
        const res = await mlApi.datasetSample(20, datasetFilter || undefined);
        if (cancelled) return;
        setDataset(res);
        setDatasetLoading(false);
      } catch (err) {
        if (cancelled) return;
        setDatasetError(asApiError(err).detail);
        setDatasetLoading(false);
      }
    }
    void loadDataset();
    return () => {
      cancelled = true;
    };
  }, [datasetOpen, datasetFilter]);

  const stalls = useMemo(() => overview?.smart_city_pulse ?? [], [overview]);
  const activeStall = useMemo(
    () => stalls.find((s) => s.scenario_id === inputs.scenario_id) ?? stalls[0] ?? null,
    [stalls, inputs.scenario_id],
  );

  function selectStall(stall: SmartCityBayPulse) {
    const next: ForecastInputs = {
      ...inputs,
      scenario_id: stall.scenario_id,
      lorry_arrivals: stall.lorry_arrivals,
      bay_occupancy_pct: stall.bay_occupancy_pct,
    };
    setInputs(next);
    void runForecast(next, language);
  }

  function applyPreset(preset: "normal" | "drought" | "glut") {
    const patch: Partial<ForecastInputs> =
      preset === "drought"
        ? { lorry_arrivals: 14, rainfall_index: 0.35, fuel_index: 1.45, spoilage_hours: 36, bay_occupancy_pct: 84 }
        : preset === "glut"
          ? { lorry_arrivals: 82, rainfall_index: 1.15, fuel_index: 0.92, spoilage_hours: 8, bay_occupancy_pct: 42 }
          : { lorry_arrivals: 40, rainfall_index: 1.0, fuel_index: 1.05, spoilage_hours: 12, bay_occupancy_pct: 62 };
    const next = { ...inputs, ...patch };
    setInputs(next);
    void runForecast(next, language);
  }

  const riskLabel = (risk: "low" | "medium" | "high") =>
    risk === "high" ? t.intelligence.riskHigh : risk === "medium" ? t.intelligence.riskMedium : t.intelligence.riskLow;

  const stressLabel = (stress: "calm" | "busy" | "congested") =>
    stress === "congested"
      ? t.intelligence.stressCongested
      : stress === "busy"
        ? t.intelligence.stressBusy
        : t.intelligence.stressCalm;

  const confidenceGeometry = useMemo(() => {
    if (!forecast) return null;
    const low = toCents(forecast.confidence_low);
    const high = toCents(forecast.confidence_high);
    const pred = toCents(forecast.predicted_unit_price);
    const mLow = toCents(forecast.market_guide_low);
    const mHigh = toCents(forecast.market_guide_high);
    if (low === null || high === null || pred === null || mLow === null || mHigh === null) return null;
    const min = Math.min(low, mLow);
    const max = Math.max(high, mHigh);
    const span = Math.max(1, max - min);
    const pct = (v: number) => Math.max(0, Math.min(100, ((v - min) / span) * 100));
    return { bandLeft: pct(low), bandWidth: Math.max(4, pct(high) - pct(low)), markerLeft: pct(pred) };
  }, [forecast]);

  const speakingSummary = tts.speakingId === "ml-forecast-summary";
  const stallSelectId = useId();
  const monthId = useId();
  const lorryId = useId();
  const rainId = useId();
  const fuelId = useId();
  const spoilId = useId();
  const bayId = useId();

  const priceR2 = overview?.models.price_forecaster.metrics.r2 ?? 0;
  const priceMae = overview?.models.price_forecaster.metrics.mae_pct ?? 0;
  const dealAuc = overview?.models.deal_classifier.metrics.roc_auc ?? 0;
  const dealAcc = (overview?.models.deal_classifier.metrics.accuracy ?? 0) * 100;
  const dealF1 = overview?.models.deal_classifier.metrics.f1 ?? 0;
  const anomalyPrec = (overview?.models.anomaly_detector.metrics.synthetic_precision ?? 1) * 100;

  return (
    <PlatformShell>
      <div className="space-y-5">
        {/* Clean single-row filter & context toolbar */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <label htmlFor={stallSelectId} className="sr-only">
              {t.intelligence.selectStallLabel}
            </label>
            <select
              id={stallSelectId}
              value={inputs.scenario_id}
              onChange={(e) => {
                const chosen = stalls.find((s) => s.scenario_id === e.target.value);
                if (chosen) selectStall(chosen);
                else {
                  const next = { ...inputs, scenario_id: e.target.value };
                  setInputs(next);
                  void runForecast(next, language);
                }
              }}
              className="h-9 rounded-lg border border-border bg-card px-3 text-xs font-medium text-foreground outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
            >
              {stalls.length === 0 ? (
                <option value="MB01">Potatoes (USD)</option>
              ) : (
                stalls.map((s) => (
                  <option key={s.scenario_id} value={s.scenario_id}>
                    {s.item} · {s.currency}
                  </option>
                ))
              )}
            </select>

            <div className="inline-flex h-9 items-center rounded-lg border border-border bg-card p-0.5 text-xs">
              {(
                [
                  ["normal", t.intelligence.presetNormal],
                  ["drought", t.intelligence.presetDrought],
                  ["glut", t.intelligence.presetGlut],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => applyPreset(key)}
                  className="h-full rounded-md px-2.5 font-medium text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground"
                >
                  {label}
                </button>
              ))}
            </div>

            <Button
              variant="outline"
              size="icon"
              className="size-9 rounded-lg"
              aria-label={t.intelligence.retry}
              onClick={() => setRefreshTick((n) => n + 1)}
              disabled={overviewLoading}
            >
              <RefreshCw className={cn("size-3.5", overviewLoading && "animate-spin")} />
            </Button>
          </div>

          <p className="tnum text-xs text-muted-foreground">
            {overview
              ? `${overview.dataset.commodities} stalls · ${overview.dataset.market_rows.toLocaleString()} market rows · ${t.intelligence.advisoryBadge}`
              : t.intelligence.advisoryBadge}
          </p>
        </div>

        {overviewError && (
          <Alert variant="destructive">
            <AlertTriangle className="size-4" />
            <AlertTitle>{t.intelligence.errorTitle}</AlertTitle>
            <AlertDescription className="flex flex-wrap items-center justify-between gap-2">
              <span>{overviewError}</span>
              <Button variant="outline" size="sm" onClick={() => setRefreshTick((n) => n + 1)}>
                {t.intelligence.retry}
              </Button>
            </AlertDescription>
          </Alert>
        )}

        {/* Row 1: 5-card KPI Metric Strip (including signature Royal-Blue accent card) */}
        <section aria-label={t.intelligence.kpiSectionTitle} className="grid grid-cols-2 gap-3.5 md:grid-cols-3 xl:grid-cols-5">
          {/* Card 1: Predicted Fair Price */}
          <div className="flex flex-col justify-between rounded-xl border border-border/80 bg-card p-4">
            <p className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">
              {t.intelligence.predictedFairPrice}
            </p>
            <p className="tnum mt-2 text-2xl font-bold tracking-tight">
              {forecast
                ? formatMoney(forecast.predicted_unit_price, forecast.currency)
                : activeStall
                  ? formatMoney(activeStall.predicted_fair_price, activeStall.currency)
                  : "—"}
            </p>
            <div className="mt-3 space-y-1.5">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                <div
                  className="h-full rounded-full bg-gradient-to-r from-[#5B6CFA] to-deal"
                  style={{ width: `${Math.max(18, Math.min(100, confidenceGeometry?.markerLeft ?? 55))}%` }}
                />
              </div>
              <p className="tnum truncate text-[11px] text-muted-foreground">
                {forecast
                  ? `${forecast.delta_vs_midpoint_pct >= 0 ? "+" : ""}${forecast.delta_vs_midpoint_pct.toFixed(1)}% vs guide · ${forecast.currency}`
                  : activeStall
                    ? `per ${activeStall.unit}`
                    : "\u00a0"}
              </p>
            </div>
          </div>

          {/* Card 2: Price Forecaster R² */}
          <div className="flex flex-col justify-between rounded-xl border border-border/80 bg-card p-4">
            <p className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">Price Model · R²</p>
            <p className="tnum mt-2 text-2xl font-bold tracking-tight">
              {overview ? priceR2.toFixed(3) : "—"}
            </p>
            <div className="mt-3 space-y-1.5">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                <div className="h-full rounded-full bg-deal" style={{ width: `${Math.min(100, priceR2 * 100)}%` }} />
              </div>
              <p className="tnum truncate text-[11px] text-muted-foreground">
                {overview ? `MAE ${priceMae.toFixed(1)}% · ${overview.models.price_forecaster.train_rows} train` : "\u00a0"}
              </p>
            </div>
          </div>

          {/* Card 3: Deal Classifier ROC-AUC */}
          <div className="flex flex-col justify-between rounded-xl border border-border/80 bg-card p-4">
            <p className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">Deal ROC-AUC</p>
            <p className="tnum mt-2 text-2xl font-bold tracking-tight">
              {overview ? dealAuc.toFixed(3) : "—"}
            </p>
            <div className="mt-3 space-y-1.5">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                <div className="h-full rounded-full bg-[#6366F1]" style={{ width: `${Math.min(100, dealAuc * 100)}%` }} />
              </div>
              <p className="tnum truncate text-[11px] text-muted-foreground">
                {overview ? `${dealAcc.toFixed(1)}% acc · F1 ${dealF1.toFixed(3)}` : "\u00a0"}
              </p>
            </div>
          </div>

          {/* Card 4: Anomaly & Fat-Finger Guard */}
          <div className="flex flex-col justify-between rounded-xl border border-border/80 bg-card p-4">
            <p className="text-[11px] font-medium tracking-wider text-muted-foreground uppercase">Anomaly Guard</p>
            <p className="tnum mt-2 text-2xl font-bold tracking-tight">
              {overview ? `${anomalyPrec.toFixed(0)}%` : "—"}
            </p>
            <div className="mt-3 space-y-1.5">
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                <div className="h-full rounded-full bg-deal" style={{ width: `${Math.min(100, anomalyPrec)}%` }} />
              </div>
              <p className="truncate text-[11px] text-muted-foreground">
                IsolationForest · total-vs-unit guard
              </p>
            </div>
          </div>

          {/* Card 5: Signature royal-blue Accent Card (Harare Bay Pulse) */}
          <div className="col-span-2 flex flex-col justify-between rounded-xl border border-[#1E4FBF]/60 bg-[#0B359A] p-4 text-white md:col-span-1">
            <p className="text-[11px] font-medium tracking-wider text-white/75 uppercase">Mbare Bay Pulse</p>
            <p className="tnum mt-2 text-2xl font-bold tracking-tight">
              {forecast ? `${inputs.bay_occupancy_pct}%` : activeStall ? `${activeStall.bay_occupancy_pct}%` : "—"}
            </p>
            <div className="mt-3 space-y-1">
              <p className="tnum truncate text-[11px] text-white/85">
                {activeStall ? `${activeStall.item} · ${inputs.lorry_arrivals} lorries` : "Harare wholesale bays"}
              </p>
              <p className="truncate text-[11px] text-[#7CF5CC]">
                {forecast ? `${stressLabel(forecast.bay_stress)} · ${riskLabel(forecast.spoilage_risk)}` : "Live telemetry"}
              </p>
            </div>
          </div>
        </section>

        {/* Row 2: Symmetric 2-Column Analytical Grid (two-column analytics grid) */}
        <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {/* Left Card: Smart Agriculture What-If Forecaster */}
          <div className="flex flex-col rounded-xl border border-border/80 bg-card p-5 sm:p-6">
            <div className="flex items-start justify-between gap-3">
              <div>
                <h2 className="text-base font-semibold tracking-tight">{t.intelligence.forecasterTitle}</h2>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {activeStall ? `${activeStall.item} (${activeStall.district_origin})` : t.intelligence.forecasterSubtitle}
                </p>
              </div>
              <div className="flex items-center gap-1.5">
                {tts.supported && forecast && (
                  <Button
                    type="button"
                    variant="outline"
                    size="icon"
                    className={cn("size-8 rounded-lg", speakingSummary && "border-primary text-deal-text")}
                    aria-label={speakingSummary ? t.common.stopReading : t.common.readAloud}
                    title={speakingSummary ? t.common.stopReading : t.common.readAloud}
                    onClick={() => tts.toggle("ml-forecast-summary", forecast.advisory_summary, language)}
                  >
                    {speakingSummary ? <VolumeX className="size-3.5" /> : <Volume2 className="size-3.5" />}
                  </Button>
                )}
                <Button
                  type="button"
                  size="sm"
                  className="h-8 gap-1.5 rounded-lg px-3 text-xs"
                  onClick={() => void runForecast(inputs, language)}
                  disabled={forecastLoading}
                >
                  {forecastLoading ? <Loader2 className="size-3.5 animate-spin" /> : <SlidersHorizontal className="size-3.5" />}
                  {t.intelligence.runForecast}
                </Button>
              </div>
            </div>

            {/* Clean 2-column aligned slider matrix */}
            <div className="mt-5 grid grid-cols-1 gap-x-6 gap-y-4 sm:grid-cols-2">
              <SliderControl
                id={monthId}
                label={t.intelligence.seasonMonthLabel}
                valueLabel={t.intelligence.months[inputs.season_month - 1] ?? `M${inputs.season_month}`}
                min={1}
                max={12}
                step={1}
                value={inputs.season_month}
                onChange={(v) => setInputs((p) => ({ ...p, season_month: v }))}
              />
              <SliderControl
                id={lorryId}
                label={t.intelligence.lorryArrivalsLabel}
                valueLabel={`${inputs.lorry_arrivals}`}
                min={1}
                max={120}
                step={1}
                value={inputs.lorry_arrivals}
                onChange={(v) => setInputs((p) => ({ ...p, lorry_arrivals: v }))}
              />
              <SliderControl
                id={rainId}
                label={t.intelligence.rainfallIndexLabel}
                valueLabel={`${inputs.rainfall_index.toFixed(2)}×`}
                min={0.2}
                max={1.8}
                step={0.05}
                value={inputs.rainfall_index}
                onChange={(v) => setInputs((p) => ({ ...p, rainfall_index: v }))}
              />
              <SliderControl
                id={fuelId}
                label={t.intelligence.fuelIndexLabel}
                valueLabel={`${inputs.fuel_index.toFixed(2)}×`}
                min={0.7}
                max={1.8}
                step={0.05}
                value={inputs.fuel_index}
                onChange={(v) => setInputs((p) => ({ ...p, fuel_index: v }))}
              />
              <SliderControl
                id={spoilId}
                label={t.intelligence.spoilageHoursLabel}
                valueLabel={`${inputs.spoilage_hours}h`}
                min={0}
                max={96}
                step={2}
                value={inputs.spoilage_hours}
                onChange={(v) => setInputs((p) => ({ ...p, spoilage_hours: v }))}
              />
              <SliderControl
                id={bayId}
                label={t.intelligence.bayOccupancyLabel}
                valueLabel={`${inputs.bay_occupancy_pct}%`}
                min={10}
                max={100}
                step={1}
                value={inputs.bay_occupancy_pct}
                onChange={(v) => setInputs((p) => ({ ...p, bay_occupancy_pct: v }))}
              />
            </div>

            {forecastError && (
              <p className="mt-4 text-xs text-destructive" role="alert">
                {forecastError}
              </p>
            )}

            {/* Clean Confidence Band + Advisory Footer */}
            {forecast && (
              <div className="mt-5 space-y-3 border-t border-border/70 pt-4">
                {confidenceGeometry && (
                  <div className="space-y-1.5">
                    <div className="tnum flex items-center justify-between text-[11px] text-muted-foreground">
                      <span>{t.intelligence.confidenceBand}</span>
                      <span>
                        {formatMoney(forecast.confidence_low, forecast.currency)} –{" "}
                        {formatMoney(forecast.confidence_high, forecast.currency)}
                      </span>
                    </div>
                    <div className="relative h-2 w-full rounded-full bg-secondary">
                      <div
                        className="absolute top-0 bottom-0 rounded-full bg-deal/40"
                        style={{ left: `${confidenceGeometry.bandLeft}%`, width: `${confidenceGeometry.bandWidth}%` }}
                      />
                      <div
                        className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-card bg-deal"
                        style={{ left: `${confidenceGeometry.markerLeft}%` }}
                      />
                    </div>
                  </div>
                )}

                <p className="text-xs leading-relaxed text-muted-foreground">{forecast.advisory_summary}</p>
              </div>
            )}
          </div>

          {/* Right Card: Harare Mbare Musika Bay Occupancy Chart & Stall Selector */}
          <div className="flex flex-col justify-between rounded-xl border border-border/80 bg-card p-5 sm:p-6">
            <div>
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold tracking-tight">{t.intelligence.pulseTitle}</h2>
                  <p className="mt-0.5 text-xs text-muted-foreground">{t.intelligence.pulseClickHint}</p>
                </div>
                <span className="tnum text-[11px] font-medium text-muted-foreground">Bay %</span>
              </div>

              {/* Clean vertical bar chart */}
              <div className="mt-6 grid h-44 grid-cols-6 items-end gap-3 border-b border-border/70 pb-3">
                {stalls.map((stall) => {
                  const selected = stall.scenario_id === inputs.scenario_id;
                  const barHeight = Math.max(12, Math.min(100, stall.bay_occupancy_pct));
                  const barColor =
                    stall.bay_stress === "congested"
                      ? "bg-[#6366F1]"
                      : selected
                        ? "bg-deal"
                        : "bg-deal/70 hover:bg-deal";
                  return (
                    <button
                      key={stall.scenario_id}
                      type="button"
                      onClick={() => selectStall(stall)}
                      aria-pressed={selected}
                      className="group flex h-full flex-col items-center justify-end gap-1.5 outline-none"
                    >
                      <span className="tnum text-[11px] font-medium text-muted-foreground group-hover:text-foreground">
                        {stall.bay_occupancy_pct}%
                      </span>
                      <div className="flex h-32 w-full max-w-9 items-end justify-center rounded-t-md bg-secondary/40">
                        <div
                          className={cn("w-full rounded-t-md transition-all", barColor)}
                          style={{ height: `${barHeight}%` }}
                        />
                      </div>
                      <span
                        className={cn(
                          "w-full truncate text-center text-[11px]",
                          selected ? "font-semibold text-deal-text" : "text-muted-foreground",
                        )}
                      >
                        {stall.item.split(" ")[0]}
                      </span>
                    </button>
                  );
                })}
              </div>

              {/* Compact aligned stall rows */}
              <div className="mt-3 divide-y divide-border/50">
                {stalls.map((stall) => {
                  const selected = stall.scenario_id === inputs.scenario_id;
                  return (
                    <button
                      key={stall.scenario_id}
                      type="button"
                      onClick={() => selectStall(stall)}
                      className={cn(
                        "grid w-full grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_auto_auto] items-center gap-3 rounded-md px-2 py-2 text-left text-xs transition-colors",
                        selected ? "bg-secondary/80" : "hover:bg-secondary/40",
                      )}
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <span className={cn("size-2 shrink-0 rounded-full", stressDotClass(stall.bay_stress))} />
                        <span className="truncate font-medium">{stall.item}</span>
                      </span>
                      <span className="truncate text-muted-foreground">{stall.district_origin}</span>
                      <span className={cn("tnum text-[11px] font-medium", riskTextClass(stall.spoilage_risk))}>
                        {stall.lorry_arrivals} lorries
                      </span>
                      <span className="tnum font-semibold text-right">
                        {formatMoney(stall.predicted_fair_price, stall.currency)}
                      </span>
                    </button>
                  );
                })}
              </div>
            </div>
          </div>
        </section>

        {/* Row 3: Symmetric 2-Column Feature Importances & NDS2 (2026-2030) KPIs */}
        {overview && (
          <section className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            {/* Left Card: Feature Importances */}
            <div className="rounded-xl border border-border/80 bg-card p-5 sm:p-6">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <h2 className="text-base font-semibold tracking-tight">Model Feature Drivers</h2>
                  <p className="mt-0.5 text-xs text-muted-foreground">
                    {overview.models.price_forecaster.algorithm} · {overview.dataset.split} split (seed{" "}
                    {overview.dataset.seed})
                  </p>
                </div>
                <span className="tnum text-[11px] text-muted-foreground">
                  {overview.dataset.negotiation_rows.toLocaleString()} neg. rows
                </span>
              </div>

              <div className="mt-5 space-y-3">
                {overview.models.price_forecaster.feature_importances.slice(0, 6).map((fi) => {
                  const pct = Math.max(2, Math.min(100, fi.importance * 100));
                  return (
                    <div key={fi.feature} className="space-y-1">
                      <div className="tnum flex items-center justify-between text-xs">
                        <span className="text-muted-foreground">{formatFeatureLabel(fi.feature)}</span>
                        <span className="font-medium">{pct.toFixed(1)}%</span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-secondary">
                        <div className="h-full rounded-full bg-deal" style={{ width: `${pct}%` }} />
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Right Card: NDS2 (2026-2030) Strategic KPIs */}
            <div className="rounded-xl border border-border/80 bg-card p-5 sm:p-6">
              <div>
                <h2 className="text-base font-semibold tracking-tight">{t.intelligence.kpiSectionTitle}</h2>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Zimbabwe NDS2 alignment across food security, digital inclusion, and dual-currency governance
                </p>
              </div>

              <div className="mt-5 grid grid-cols-1 gap-3 sm:grid-cols-2">
                {overview.nds2_kpis.map((kpi) => (
                  <div key={kpi.code} className="rounded-lg border border-border/70 bg-secondary/35 p-3.5">
                    <p className="text-[10px] font-semibold tracking-wider text-deal-text uppercase">{kpi.pillar}</p>
                    <p className="tnum mt-1 text-xl font-bold tracking-tight">{kpi.value}</p>
                    <p className="mt-0.5 text-xs font-medium">{kpi.label}</p>
                    <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground">{kpi.detail}</p>
                  </div>
                ))}
              </div>
            </div>
          </section>
        )}

        {/* Row 4: Clean Collapsible Mbare Musika Dataset Explorer */}
        <section className="rounded-xl border border-border/80 bg-card">
          <button
            type="button"
            aria-expanded={datasetOpen}
            onClick={() => setDatasetOpen((o) => !o)}
            className="flex w-full items-center justify-between gap-3 px-5 py-4 text-left transition-colors hover:bg-secondary/30"
          >
            <span className="flex items-center gap-2.5 text-sm font-semibold">
              <Database className="size-4 text-deal-text" aria-hidden />
              {t.intelligence.datasetExplorerTitle}
              {overview && (
                <span className="tnum text-xs font-normal text-muted-foreground">
                  ({overview.dataset.market_rows.toLocaleString()} rows)
                </span>
              )}
            </span>
            {datasetOpen ? (
              <ChevronUp className="size-4 text-muted-foreground" />
            ) : (
              <ChevronDown className="size-4 text-muted-foreground" />
            )}
          </button>

          {datasetOpen && (
            <div className="space-y-3 border-t border-border/70 px-5 py-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <select
                  aria-label={t.intelligence.selectStallLabel}
                  value={datasetFilter}
                  onChange={(e) => setDatasetFilter(e.target.value)}
                  className="h-8 rounded-lg border border-border bg-background px-2.5 text-xs outline-none focus-visible:ring-[3px] focus-visible:ring-ring/50"
                >
                  <option value="">{t.intelligence.filterAllCommodities}</option>
                  {stalls.map((s) => (
                    <option key={s.scenario_id} value={s.scenario_id}>
                      {s.scenario_id} · {s.item} ({s.currency})
                    </option>
                  ))}
                </select>
                {dataset && (
                  <span className="tnum text-xs text-muted-foreground">
                    {formatTemplate(t.intelligence.datasetRowsSummary, {
                      returned: String(dataset.returned_rows),
                      total: String(dataset.total_rows),
                    })}
                  </span>
                )}
              </div>

              {datasetLoading && (
                <div className="flex items-center gap-2 py-4 text-xs text-muted-foreground">
                  <Loader2 className="size-3.5 animate-spin" />
                  {t.intelligence.loadingDataset}
                </div>
              )}

              {datasetError && (
                <p className="text-xs text-destructive" role="alert">
                  {datasetError}
                </p>
              )}

              {dataset && !datasetLoading && (
                <div className="overflow-x-auto rounded-lg border border-border/70">
                  <table className="tnum w-full border-collapse text-left text-xs">
                    <thead>
                      <tr className="border-b border-border/70 bg-secondary/40 text-[11px] font-medium text-muted-foreground">
                        <th className="px-3 py-2">Date</th>
                        <th className="px-3 py-2">Stall</th>
                        <th className="px-3 py-2">District</th>
                        <th className="px-3 py-2 text-right">Lorries</th>
                        <th className="px-3 py-2 text-right">Bay %</th>
                        <th className="px-3 py-2 text-right">Spoilage</th>
                        <th className="px-3 py-2 text-right">Clearing Price</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border/50">
                      {dataset.rows.map((row, idx) => (
                        <tr key={String(row.record_id ?? idx)} className="hover:bg-secondary/30">
                          <td className="px-3 py-2 font-mono text-muted-foreground">{String(row.date ?? "")}</td>
                          <td className="px-3 py-2 font-medium">{String(row.item ?? row.scenario_id ?? "")}</td>
                          <td className="px-3 py-2 text-muted-foreground">{String(row.district_origin ?? "")}</td>
                          <td className="px-3 py-2 text-right">{String(row.lorry_arrivals ?? "")}</td>
                          <td className="px-3 py-2 text-right">{String(row.bay_occupancy_pct ?? "")}%</td>
                          <td className="px-3 py-2 text-right">{String(row.spoilage_hours ?? "")}h</td>
                          <td className="px-3 py-2 text-right font-semibold">
                            {row.currency === "ZiG" || row.currency === "USD"
                              ? formatMoney(String(row.clearing_price ?? "0.00"), row.currency)
                              : String(row.clearing_price ?? "")}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </section>
      </div>
    </PlatformShell>
  );
}

function SliderControl({
  id,
  label,
  valueLabel,
  min,
  max,
  step,
  value,
  onChange,
}: {
  id: string;
  label: string;
  valueLabel: string;
  min: number;
  max: number;
  step: number;
  value: number;
  onChange: (value: number) => void;
}) {
  return (
    <div className="space-y-1.5">
      <div className="flex items-center justify-between gap-2 text-xs">
        <label htmlFor={id} className="truncate font-medium text-muted-foreground">
          {label}
        </label>
        <span className="tnum shrink-0 font-mono text-xs font-semibold text-foreground">{valueLabel}</span>
      </div>
      <input
        id={id}
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="h-1.5 w-full cursor-pointer accent-primary"
      />
    </div>
  );
}
