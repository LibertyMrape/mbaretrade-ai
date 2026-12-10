"use client";

import { useCallback, useEffect, useId, useState } from "react";
import { Loader2, RefreshCw, Store } from "lucide-react";
import { api } from "@/lib/api";
import { asApiError } from "@/lib/errors";
import { formatTemplate } from "@/lib/i18n/dictionaries";
import { currencySymbol, groupThousands } from "@/lib/money";
import type { Role, ScenarioPublic, SessionView } from "@/lib/types";
import { cn } from "@/lib/utils";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";
import { Term } from "@/components/glossary";
import { useLanguage } from "./language-provider";

type Load = { state: "loading" } | { state: "error"; detail: string } | { state: "ready"; scenarios: ScenarioPublic[] };

const shell =
  "mx-auto grid w-full max-w-6xl items-start gap-x-10 gap-y-8 px-4 pb-16 pt-8 sm:px-6 sm:pt-10 lg:grid-cols-[minmax(0,1fr)_22rem]";

function Intro() {
  const { t } = useLanguage();
  return (
    <div className="max-w-2xl border-b border-border/70 pb-6 lg:col-span-2 lg:max-w-none">
      <h1 className="text-3xl font-semibold tracking-tight text-balance sm:text-4xl">
        {t.setup.heading}
      </h1>
      <p className="mt-2.5 max-w-2xl text-sm leading-relaxed text-pretty text-muted-foreground sm:text-base">
        {t.setup.introBeforeBinding}
        <Term k="binding">{t.setup.introBindingWord}</Term>
        {t.setup.introAfterBinding}{" "}
        {t.setup.subIntroBeforePerUnit}
        <Term k="perUnit">{t.setup.subIntroPerUnitWord}</Term>
        {t.setup.subIntroBetween}
        <Term k="zig">ZiG</Term>
        {t.setup.subIntroAfterZig}
      </p>
    </div>
  );
}

function StallSkeletons() {
  return (
    <div className="overflow-hidden rounded-xl border bg-card">
      {[0, 1, 2, 3].map((i) => (
        <div key={i} className={cn("flex items-center justify-between px-5 py-5", i > 0 && "border-t")}>
          <div className="grid gap-2">
            <Skeleton className="h-5 w-32" />
            <Skeleton className="h-4 w-48" />
          </div>
          <Skeleton className="h-6 w-28" />
        </div>
      ))}
    </div>
  );
}

export function SetupSkeleton() {
  return (
    <div className={shell} aria-hidden>
      <div className="lg:col-span-2">
        <Skeleton className="h-12 w-full max-w-lg" />
        <Skeleton className="mt-4 h-5 w-full max-w-md" />
      </div>
      <StallSkeletons />
      <div className="grid content-start gap-4">
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-10 w-full" />
        <Skeleton className="h-11 w-full" />
      </div>
    </div>
  );
}

export function SessionSetup({
  onCreated,
  notice,
}: {
  onCreated: (view: SessionView) => void;
  notice?: string | null;
}) {
  const { language, t } = useLanguage();
  const [load, setLoad] = useState<Load>({ state: "loading" });
  const [scenarioId, setScenarioId] = useState<string | null>(null);
  /** The AGENT's role. The person picks their own side; the agent takes the other. */
  const [agentRole, setAgentRole] = useState<Role>("seller");
  const [agentOpens, setAgentOpens] = useState(true);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const fetchScenarios = useCallback(async () => {
    setLoad({ state: "loading" });
    try {
      const scenarios = await api.listScenarios();
      setLoad({ state: "ready", scenarios });
      setScenarioId((cur) => cur ?? scenarios[0]?.id ?? null);
    } catch (e) {
      setLoad({ state: "error", detail: asApiError(e).detail });
    }
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data load
    void fetchScenarios();
  }, [fetchScenarios]);

  async function start(e: React.FormEvent) {
    e.preventDefault();
    if (!scenarioId || creating) return;
    setCreating(true);
    setCreateError(null);
    try {
      const view = await api.createSession({
        scenario_id: scenarioId,
        agent_role: agentRole,
        agent_opens: agentOpens,
        language,
      });
      onCreated(view);
    } catch (err) {
      setCreateError(asApiError(err).detail);
      setCreating(false);
    }
  }

  const selected = load.state === "ready" ? (load.scenarios.find((s) => s.id === scenarioId) ?? null) : null;
  const youBuy = agentRole === "seller";
  const reload = (
    <Button type="button" variant="outline" onClick={() => void fetchScenarios()}>
      <RefreshCw aria-hidden /> {t.setup.loadAgain}
    </Button>
  );

  return (
    <form onSubmit={start} className={shell}>
      <Intro />

      {notice && (
        <Alert className="lg:col-span-2 lg:max-w-2xl">
          <AlertTitle>{t.setup.noticeTitle}</AlertTitle>
          <AlertDescription>{notice}</AlertDescription>
        </Alert>
      )}

      <fieldset className="min-w-0">
        <legend className="mb-3 flex w-full justify-between text-sm font-medium text-muted-foreground">
          <span>{t.setup.pickStall}</span>
          <span className="hidden sm:inline">{t.setup.marketPriceThisWeek}</span>
        </legend>

        {load.state === "loading" && (
          <div aria-busy="true" aria-label={t.setup.loadingStalls}>
            <StallSkeletons />
          </div>
        )}

        {load.state === "error" && (
          <EmptyStalls
            title={t.setup.errorTitle}
            body={formatTemplate(t.setup.errorBody, { detail: load.detail })}
            action={reload}
          />
        )}

        {load.state === "ready" && load.scenarios.length === 0 && (
          <EmptyStalls title={t.setup.emptyTitle} body={t.setup.emptyBody} action={reload} />
        )}

        {load.state === "ready" && load.scenarios.length > 0 && (
          <ul className="overflow-hidden rounded-xl border border-border/80 bg-card">
            {load.scenarios.map((s, i) => (
              <li key={s.id} className={cn(i > 0 && "border-t border-border/70")}>
                <StallRow scenario={s} checked={scenarioId === s.id} onSelect={() => setScenarioId(s.id)} />
              </li>
            ))}
          </ul>
        )}
      </fieldset>

      <div className="grid content-start gap-6 rounded-xl border border-border/80 bg-card p-5 lg:sticky lg:top-20 lg:mt-8">
        <Choice
          label={t.setup.yourSide}
          value={youBuy ? "buy" : "sell"}
          onChange={(v) => setAgentRole(v === "buy" ? "seller" : "buyer")}
          options={[
            { value: "buy", text: t.common.youBuy },
            { value: "sell", text: t.common.youSell },
          ]}
          hint={youBuy ? t.setup.agentSellsHint : t.setup.agentBuysHint}
        />
        <Choice
          label={t.setup.whoOpens}
          value={agentOpens ? "agent" : "you"}
          onChange={(v) => setAgentOpens(v === "agent")}
          options={[
            { value: "agent", text: t.setup.theAgent },
            { value: "you", text: t.common.you },
          ]}
          hint={agentOpens ? t.setup.agentOpensHint : t.setup.youOpenHint}
        />

        <div className="grid gap-3 border-t pt-6">
          <p className="text-sm text-muted-foreground" aria-live="polite">
            {selected
              ? formatTemplate(youBuy ? t.setup.summaryBuy : t.setup.summarySell, {
                  item: selected.item.toLowerCase(),
                  unit: selected.unit,
                  currency: selected.currency,
                })
              : t.setup.pickStallPrompt}
          </p>

          {createError && (
            <Alert variant="destructive">
              <AlertTitle>{t.setup.createErrorTitle}</AlertTitle>
              <AlertDescription>{formatTemplate(t.setup.createErrorHint, { detail: createError })}</AlertDescription>
            </Alert>
          )}

          <Button
            type="submit"
            size="lg"
            disabled={!scenarioId || creating || load.state !== "ready"}
            className="h-11 w-full text-[15px]"
          >
            {creating && <Loader2 className="animate-spin" aria-hidden />}
            {creating ? t.setup.starting : t.setup.startHaggling}
          </Button>
        </div>
      </div>
    </form>
  );
}

function EmptyStalls({ title, body, action }: { title: string; body: string; action: React.ReactNode }) {
  return (
    <div role="status" className="flex flex-col items-start gap-3 rounded-xl border border-dashed bg-card px-6 py-10">
      <span className="grid size-10 place-items-center rounded-full bg-muted">
        <Store className="size-5 text-muted-foreground" aria-hidden />
      </span>
      <p className="font-medium">{title}</p>
      <p className="max-w-md text-sm text-muted-foreground">{body}</p>
      {action}
    </div>
  );
}

/** One stall: name and unit on the left, this week's market band on the right. */
function StallRow({
  scenario: s,
  checked,
  onSelect,
}: {
  scenario: ScenarioPublic;
  checked: boolean;
  onSelect: () => void;
}) {
  const { t } = useLanguage();
  const cur = currencySymbol(s.currency);
  return (
    <label
      className={cn(
        "relative flex cursor-pointer items-start gap-4 px-5 py-4 transition-colors",
        checked ? "bg-accent" : "hover:bg-muted/60",
        "has-[:focus-visible]:outline-2 has-[:focus-visible]:-outline-offset-2 has-[:focus-visible]:outline-ring",
      )}
    >
      <input type="radio" name="scenario" value={s.id} checked={checked} onChange={onSelect} className="sr-only" />
      <span
        aria-hidden
        className={cn(
          "mt-1.5 grid size-4 shrink-0 place-items-center rounded-full border",
          checked ? "border-primary bg-primary" : "border-input bg-background",
        )}
      >
        {checked && <span className="size-1.5 rounded-full bg-primary-foreground" />}
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-baseline justify-between gap-x-6 gap-y-0.5">
          <span className="text-lg font-semibold tracking-tight">{s.item}</span>
          <span className="tnum text-lg font-semibold tracking-tight whitespace-nowrap">
            <span className="text-sm font-medium text-muted-foreground">{cur} </span>
            {groupThousands(s.market_low)}
            <span className="font-normal text-muted-foreground"> {t.common.to} </span>
            {groupThousands(s.market_high)}
          </span>
        </span>
        <span className="mt-0.5 flex flex-wrap items-baseline justify-between gap-x-6 text-sm text-muted-foreground">
          <span>{formatTemplate(t.setup.perUnitInCurrency, { unit: s.unit, currency: s.currency })}</span>
        </span>
        {checked && <span className="mt-2 block max-w-prose text-sm text-muted-foreground">{s.market_guide}</span>}
      </span>
    </label>
  );
}

function Choice<V extends string>({
  label,
  value,
  onChange,
  options,
  hint,
}: {
  label: string;
  value: V;
  onChange: (v: V) => void;
  options: readonly { value: V; text: string }[];
  hint: string;
}) {
  const id = useId();
  return (
    <div className="grid gap-2">
      <p id={id} className="text-sm font-medium text-muted-foreground">
        {label}
      </p>
      <ToggleGroup
        type="single"
        variant="outline"
        value={value}
        onValueChange={(v) => {
          if (v) onChange(v as V);
        }}
        aria-labelledby={id}
        className="grid w-full grid-cols-2"
      >
        {options.map((o) => (
          <ToggleGroupItem
            key={o.value}
            value={o.value}
            className="relative h-10 max-sm:h-11 data-[state=on]:z-10 data-[state=on]:bg-accent data-[state=on]:font-semibold data-[state=on]:text-accent-foreground data-[state=on]:shadow-[inset_0_0_0_1.5px_var(--primary)]"
          >
            {o.text}
          </ToggleGroupItem>
        ))}
      </ToggleGroup>
      <p className="text-sm text-muted-foreground">{hint}</p>
    </div>
  );
}
