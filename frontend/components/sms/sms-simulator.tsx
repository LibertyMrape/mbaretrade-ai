"use client";

import {
  ArrowUp,
  BatteryCharging,
  Check,
  ChevronLeft,
  Copy,
  RotateCcw,
  ShieldCheck,
  Signal,
  Sparkles,
  Volume2,
  VolumeX,
  Wifi,
} from "lucide-react";
import { useCallback, useEffect, useId, useRef, useState, type FormEvent } from "react";
import { useLanguage } from "@/components/language-provider";
import { MarketFrame } from "@/components/market/market-frame";
import { marketApi } from "@/lib/market-api";
import { marketErrorMessage } from "@/lib/market-client";
import { smsCounter } from "@/lib/market-view";
import { cn } from "@/lib/utils";

const DEFAULT_EXAMPLE = "PRICE MAIZE HARARE USD";

const CARRIERS = ["Network A · 4G", "Network B · 4G", "Network C · 3G"] as const;
type Carrier = (typeof CARRIERS)[number];

interface QuickCommand {
  label: string;
  command: string;
  tag: "USD" | "ZiG" | "INFO";
}

const QUICK_COMMANDS: readonly QuickCommand[] = [
  { label: "Maize · Harare", command: "PRICE MAIZE HARARE USD", tag: "USD" },
  { label: "Tomatoes · Mbare", command: "PRICE TOMATOES MBARE ZIG", tag: "ZiG" },
  { label: "Potatoes · Mbare", command: "PRICE POTATOES MBARE USD", tag: "USD" },
  { label: "Sugar Beans · Byo", command: "PRICE BEANS BULAWAYO USD", tag: "USD" },
  { label: "Onions · Mbare", command: "PRICE ONIONS MBARE USD", tag: "USD" },
  { label: "Cooking Oil · Mbare", command: "PRICE COOKING OIL MBARE ZIG", tag: "ZiG" },
  { label: "All Crops", command: "CROPS", tag: "INFO" },
  { label: "All Markets", command: "MARKETS", tag: "INFO" },
  { label: "Mbare Arrival Bays", command: "BAYS", tag: "INFO" },
  { label: "Help Menu", command: "HELP", tag: "INFO" },
];

interface Bubble {
  id: number;
  from: "you" | "service" | "error";
  text: string;
  time: string;
}

function nowTimeLabel(): string {
  const d = new Date();
  return `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
}

export function SmsSimulator() {
  const { language, tts } = useLanguage();
  const [carrier, setCarrier] = useState<Carrier>("Network A · 4G");
  const [clock, setClock] = useState("09:41");
  const [text, setText] = useState("");
  const [bubbles, setBubbles] = useState<Bubble[]>([]);
  const [sending, setSending] = useState(false);
  const [voiceReplies, setVoiceReplies] = useState(false);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const [history, setHistory] = useState<string[]>([]);
  const [historyIdx, setHistoryIdx] = useState<number>(-1);

  const nextId = useRef(1);
  const logRef = useRef<HTMLOListElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const inputId = useId();
  const counterId = useId();

  const count = smsCounter(text);
  const empty = text.trim().length === 0;
  const lastYouId = [...bubbles].reverse().find((b) => b.from === "you")?.id ?? null;

  useEffect(() => {
    setClock(nowTimeLabel());
    const id = window.setInterval(() => setClock(nowTimeLabel()), 30_000);
    return () => window.clearInterval(id);
  }, []);

  useEffect(() => {
    logRef.current?.lastElementChild?.scrollIntoView({ block: "end", behavior: "smooth" });
  }, [bubbles, sending]);

  const sendMessage = useCallback(
    async (raw: string) => {
      const message = raw.trim();
      if (!message || sending) return;
      const check = smsCounter(message);
      if (check.over) return;

      const sentAt = nowTimeLabel();
      const userId = nextId.current++;
      setBubbles((prev) => [...prev, { id: userId, from: "you", text: message, time: sentAt }]);
      setHistory((prev) => (prev[0] === message ? prev : [message, ...prev].slice(0, 20)));
      setHistoryIdx(-1);
      setText("");
      setSending(true);

      try {
        const res = await marketApi.simulateSms(message);
        const replyId = nextId.current++;
        setBubbles((prev) => [...prev, { id: replyId, from: "service", text: res.reply, time: nowTimeLabel() }]);
        if (voiceReplies && tts.supported) {
          tts.toggle(`sms-${replyId}`, res.reply, language);
        }
      } catch (err) {
        const errId = nextId.current++;
        setBubbles((prev) => [...prev, { id: errId, from: "error", text: marketErrorMessage(err), time: nowTimeLabel() }]);
      } finally {
        setSending(false);
        requestAnimationFrame(() => inputRef.current?.focus());
      }
    },
    [language, sending, tts, voiceReplies],
  );

  const onSubmit = (e: FormEvent) => {
    e.preventDefault();
    void sendMessage(text);
  };

  const resetThread = () => {
    if (tts.speakingId?.startsWith("sms-")) tts.stop();
    setBubbles([]);
    setText("");
    setHistoryIdx(-1);
    inputRef.current?.focus();
  };

  const copyBubble = async (id: number, body: string) => {
    try {
      await navigator.clipboard.writeText(body);
      setCopiedId(id);
      window.setTimeout(() => setCopiedId((cur) => (cur === id ? null : cur)), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  return (
    <MarketFrame
      title="SMS simulator"
      description="Test MbareTrade AI's low-bandwidth SMS price and arrival lookup service in real time. Answers come from a synthetic Oct 2025 – Dec 2026 demo price series (not recorded prices); nothing is sent over a real cellular network."
    >
      <div className="grid items-start gap-6 lg:grid-cols-[23.5rem_minmax(0,1fr)] xl:gap-8">
        {/* Left: Realistic iPhone 18 Pro Titanium Handset */}
        <div className="relative mx-auto w-full max-w-[23.5rem] select-none">
          {/* Tactile titanium side buttons */}
          <span
            aria-hidden
            className="absolute top-28 -left-[3px] h-7 w-[3px] rounded-l-sm bg-zinc-500/80 dark:bg-zinc-600"
          />
          <span
            aria-hidden
            className="absolute top-40 -left-[3px] h-12 w-[3px] rounded-l-sm bg-zinc-500/80 dark:bg-zinc-600"
          />
          <span
            aria-hidden
            className="absolute top-56 -left-[3px] h-12 w-[3px] rounded-l-sm bg-zinc-500/80 dark:bg-zinc-600"
          />
          <span
            aria-hidden
            className="absolute top-44 -right-[3px] h-16 w-[3px] rounded-r-sm bg-zinc-500/80 dark:bg-zinc-600"
          />

          {/* Outer Titanium Bezel */}
          <div className="rounded-[3.35rem] bg-gradient-to-b from-zinc-700 via-zinc-800 to-zinc-900 p-[10px] shadow-[0_24px_60px_-15px_rgba(0,0,0,0.55)] ring-1 ring-white/20 dark:from-zinc-700 dark:via-zinc-900 dark:to-black">
            {/* Inner OLED Display */}
            <div className="flex flex-col overflow-hidden rounded-[2.7rem] bg-background text-foreground ring-1 ring-black/20 dark:ring-white/10">
              {/* iOS Status Bar + Dynamic Island */}
              <div className="relative flex items-center justify-between px-6 pt-3.5 pb-2 text-[11px] font-semibold tracking-tight">
                <span className="tnum w-14">{clock}</span>

                {/* Dynamic Island */}
                <div
                  aria-hidden
                  className="flex h-6 w-[6.75rem] items-center justify-between rounded-full bg-black px-2.5 shadow-inner ring-1 ring-white/10"
                >
                  <span
                    className={cn(
                      "size-2 rounded-full transition-colors",
                      sending ? "animate-pulse bg-deal" : "bg-zinc-700",
                    )}
                  />
                  <span className="size-2.5 rounded-full bg-zinc-900 ring-1 ring-zinc-700/80" />
                </div>

                <div className="flex w-14 items-center justify-end gap-1.5">
                  <Signal className="size-3" aria-hidden />
                  <Wifi className="size-3" aria-hidden />
                  <BatteryCharging className="size-3.5 text-deal-text" aria-hidden />
                </div>
              </div>

              {/* iOS Messages Contact Header */}
              <div className="flex items-center justify-between border-b border-border/70 bg-card/85 px-3.5 py-2.5 backdrop-blur-md">
                <div className="flex min-w-0 items-center gap-2">
                  <ChevronLeft className="size-5 shrink-0 text-primary" aria-hidden />
                  <div className="grid size-8 shrink-0 place-items-center rounded-full bg-[#0B359A] text-xs font-bold text-white shadow-xs">
                    MT
                  </div>
                  <div className="min-w-0">
                    <p className="flex items-center gap-1 truncate text-xs font-semibold">
                      <span>MbareTrade AI</span>
                      <ShieldCheck className="size-3.5 shrink-0 text-deal-text" aria-hidden />
                    </p>
                    <p className="truncate text-[10px] text-muted-foreground">
                      Shortcode 3826 · {carrier}
                    </p>
                  </div>
                </div>

                <div className="flex items-center gap-1">
                  {tts.supported && (
                    <button
                      type="button"
                      onClick={() => setVoiceReplies((v) => !v)}
                      aria-pressed={voiceReplies}
                      aria-label={voiceReplies ? "Mute spoken SMS replies" : "Read SMS replies aloud"}
                      title={voiceReplies ? "Voice replies on" : "Voice replies off"}
                      className={cn(
                        "grid size-7 place-items-center rounded-full transition-colors",
                        voiceReplies
                          ? "bg-deal/20 text-deal-text"
                          : "text-muted-foreground hover:bg-secondary hover:text-foreground",
                      )}
                    >
                      {voiceReplies ? <Volume2 className="size-3.5" /> : <VolumeX className="size-3.5" />}
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={resetThread}
                    disabled={bubbles.length === 0 && !text}
                    aria-label="Clear SMS conversation"
                    title="Clear thread"
                    className="grid size-7 place-items-center rounded-full text-muted-foreground transition-colors hover:bg-secondary hover:text-foreground disabled:opacity-40"
                  >
                    <RotateCcw className="size-3.5" />
                  </button>
                </div>
              </div>

              {/* Conversation Thread */}
              <ol
                ref={logRef}
                aria-label="Messages"
                aria-live="polite"
                className="flex h-[24rem] flex-col gap-2.5 overflow-y-auto bg-secondary/25 px-3.5 py-4 select-text"
              >
                <li className="text-center text-[10px] font-medium tracking-wide text-muted-foreground">
                  Text Message · SMS · Simulated
                </li>

                {bubbles.length === 0 && (
                  <li className="my-auto flex flex-col items-center gap-3 px-4 text-center">
                    <div className="grid size-11 place-items-center rounded-2xl bg-[#0B359A]/15 text-[#0B359A] dark:bg-deal/15 dark:text-deal-text">
                      <Sparkles className="size-5" aria-hidden />
                    </div>
                    <div className="space-y-1">
                      <p className="text-xs font-semibold text-foreground">Ready for live SMS lookups</p>
                      <p className="text-[11px] leading-relaxed text-muted-foreground">
                        Text <span className="font-mono text-foreground">PRICE MAIZE HARARE USD</span>,{" "}
                        <span className="font-mono text-foreground">CROPS</span>,{" "}
                        <span className="font-mono text-foreground">MARKETS</span>, or{" "}
                        <span className="font-mono text-foreground">BAYS</span>.
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => void sendMessage(DEFAULT_EXAMPLE)}
                      className="rounded-full border border-border bg-card px-3.5 py-1.5 font-mono text-[11px] font-medium text-foreground shadow-2xs transition-colors hover:bg-secondary"
                    >
                      Try: {DEFAULT_EXAMPLE}
                    </button>
                  </li>
                )}

                {bubbles.map((b) => {
                  const isYou = b.from === "you";
                  const isErr = b.from === "error";
                  const speaking = tts.speakingId === `sms-${b.id}`;
                  return (
                    <li key={b.id} className={cn("flex flex-col gap-1", isYou ? "items-end" : "items-start")}>
                      <div
                        className={cn(
                          "max-w-[86%] rounded-2xl px-3.5 py-2 text-[13px] leading-snug break-words whitespace-pre-wrap shadow-2xs",
                          isYou && "rounded-br-sm bg-[#16A34A] text-white",
                          !isYou && !isErr && "rounded-bl-sm border border-border/80 bg-card text-foreground",
                          isErr && "rounded-bl-sm border border-destructive/40 bg-destructive/10 text-destructive",
                        )}
                      >
                        <span className="sr-only">
                          {isYou ? "You: " : isErr ? "Not delivered: " : "MbareTrade SMS: "}
                        </span>
                        {b.text}
                      </div>

                      <div className="flex items-center gap-2 px-1 text-[10px] text-muted-foreground">
                        <span className="tnum">{b.time}</span>
                        {isYou && b.id === lastYouId && <span>Delivered</span>}
                        {!isYou && !isErr && (
                          <>
                            <button
                              type="button"
                              onClick={() => void copyBubble(b.id, b.text)}
                              className="inline-flex items-center gap-0.5 hover:text-foreground"
                              aria-label="Copy SMS reply"
                            >
                              {copiedId === b.id ? (
                                <>
                                  <Check className="size-3 text-deal-text" /> Copied
                                </>
                              ) : (
                                <>
                                  <Copy className="size-3" /> Copy
                                </>
                              )}
                            </button>
                            {tts.supported && (
                              <button
                                type="button"
                                onClick={() => tts.toggle(`sms-${b.id}`, b.text, language)}
                                className={cn("inline-flex items-center gap-0.5 hover:text-foreground", speaking && "text-deal-text")}
                                aria-label={speaking ? "Stop speaking" : "Listen to reply"}
                              >
                                {speaking ? <VolumeX className="size-3" /> : <Volume2 className="size-3" />}
                                {speaking ? "Stop" : "Listen"}
                              </button>
                            )}
                          </>
                        )}
                      </div>
                    </li>
                  );
                })}

                {sending && (
                  <li
                    aria-label="Waiting for reply"
                    className="inline-flex w-fit items-center gap-1 self-start rounded-2xl rounded-bl-sm border border-border/80 bg-card px-3.5 py-2.5"
                  >
                    <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.2s]" />
                    <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground [animation-delay:-0.1s]" />
                    <span className="size-1.5 animate-bounce rounded-full bg-muted-foreground" />
                  </li>
                )}
              </ol>

              {/* iPhone 18 iMessage / SMS Input Bar */}
              <form onSubmit={onSubmit} className="border-t border-border/70 bg-card px-3 pt-2.5 pb-2">
                <label htmlFor={inputId} className="sr-only">
                  SMS command
                </label>
                <div className="flex items-end gap-2 rounded-3xl border border-input bg-background px-3 py-1.5 focus-within:border-ring focus-within:ring-2 focus-within:ring-ring/30">
                  <textarea
                    ref={inputRef}
                    id={inputId}
                    value={text}
                    rows={1}
                    onChange={(e) => setText(e.target.value)}
                    onKeyDown={(e) => {
                      if (e.key === "Enter" && !e.shiftKey) {
                        e.preventDefault();
                        void sendMessage(text);
                      } else if (e.key === "ArrowUp" && !text && history.length > 0) {
                        e.preventDefault();
                        const nextIdx = Math.min(historyIdx + 1, history.length - 1);
                        setHistoryIdx(nextIdx);
                        setText(history[nextIdx] ?? "");
                      }
                    }}
                    aria-describedby={counterId}
                    aria-invalid={count.over || undefined}
                    placeholder="Text Message · SMS"
                    className="max-h-24 min-h-7 flex-1 resize-none bg-transparent py-1 text-sm outline-none placeholder:text-muted-foreground/70"
                  />
                  <button
                    type="submit"
                    disabled={empty || count.over || sending}
                    aria-label="Send SMS"
                    className={cn(
                      "grid size-7 shrink-0 place-items-center rounded-full transition-all",
                      empty || count.over || sending
                        ? "bg-secondary text-muted-foreground"
                        : "bg-[#16A34A] text-white shadow-xs hover:bg-[#15803D]",
                    )}
                  >
                    <ArrowUp className="size-4 stroke-[2.5]" aria-hidden />
                  </button>
                </div>

                <p
                  id={counterId}
                  className={cn(
                    "tnum mt-1.5 flex items-center justify-between px-2 text-[10px]",
                    count.over ? "font-semibold text-destructive" : "text-muted-foreground",
                  )}
                >
                  <span>{count.unicode ? "UCS-2 · 70 chars/SMS" : "GSM-7 · 160 chars/SMS"}</span>
                  <span aria-live={count.remaining <= 10 ? "polite" : "off"}>
                    {count.label}
                    {count.over ? ` (${-count.remaining} over)` : ""}
                  </span>
                </p>

                {/* iPhone 18 Home Indicator */}
                <div className="mt-2 flex justify-center pb-0.5" aria-hidden>
                  <span className="h-1 w-28 rounded-full bg-foreground/25" />
                </div>
              </form>
            </div>
          </div>
        </div>

        {/* Right: Clean Control & Reference Panels */}
        <div className="grid gap-4">
          {/* Card 1: Live SMS Telemetry + Carrier Switcher */}
          <section className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <div className="rounded-xl border border-border/80 bg-card p-3.5">
              <p className="text-[10px] font-medium tracking-wider text-muted-foreground uppercase">Data Window</p>
              <p className="tnum mt-1 text-sm font-semibold">Oct 2025 – Dec 2026</p>
              <p className="mt-0.5 text-[11px] text-deal-text">Synthetic demo series</p>
            </div>
            <div className="rounded-xl border border-border/80 bg-card p-3.5">
              <p className="text-[10px] font-medium tracking-wider text-muted-foreground uppercase">Encoding</p>
              <p className="mt-1 text-sm font-semibold">{count.unicode ? "UCS-2" : "GSM-7"}</p>
              <p className="tnum mt-0.5 text-[11px] text-muted-foreground">{count.label} chars</p>
            </div>
            <div className="rounded-xl border border-border/80 bg-card p-3.5">
              <p className="text-[10px] font-medium tracking-wider text-muted-foreground uppercase">Messages</p>
              <p className="tnum mt-1 text-sm font-semibold">{bubbles.length}</p>
              <p className="mt-0.5 text-[11px] text-muted-foreground">Simulated · $0.00</p>
            </div>
            <div className="rounded-xl border border-[#1E4FBF]/60 bg-[#0B359A] p-3.5 text-white">
              <p className="text-[10px] font-medium tracking-wider text-white/75 uppercase">ZW Network</p>
              <select
                aria-label="Simulated Zimbabwe mobile network"
                value={carrier}
                onChange={(e) => setCarrier(e.target.value as Carrier)}
                className="mt-1 w-full cursor-pointer rounded-md bg-white/10 px-1.5 py-0.5 text-sm font-semibold text-white outline-none focus-visible:ring-2 focus-visible:ring-white/50"
              >
                {CARRIERS.map((c) => (
                  <option key={c} value={c} className="bg-zinc-900 text-white">
                    {c}
                  </option>
                ))}
              </select>
              <p className="mt-0.5 text-[11px] text-[#7CF5CC]">Shortcode 3826</p>
            </div>
          </section>

          {/* Card 2: One-Tap Quick-Send Commands */}
          <section className="rounded-xl border border-border/80 bg-card p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-semibold tracking-tight">One-Tap Live SMS Commands</h2>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  Tap any command to send directly from the iPhone 18 handset and see the live server reply.
                </p>
              </div>
              <span className="text-[11px] text-muted-foreground">USD & ZiG kept strictly separate</span>
            </div>

            <div className="mt-4 grid grid-cols-1 gap-2 sm:grid-cols-2">
              {QUICK_COMMANDS.map((q) => (
                <button
                  key={q.command}
                  type="button"
                  disabled={sending}
                  onClick={() => void sendMessage(q.command)}
                  className="group flex items-center justify-between gap-2 rounded-lg border border-border/70 bg-secondary/35 px-3 py-2 text-left transition-colors hover:border-border hover:bg-secondary disabled:opacity-50"
                >
                  <div className="min-w-0">
                    <p className="truncate text-xs font-medium text-foreground">{q.label}</p>
                    <p className="truncate font-mono text-[11px] text-muted-foreground group-hover:text-foreground">
                      {q.command}
                    </p>
                  </div>
                  <span
                    className={cn(
                      "shrink-0 rounded px-1.5 py-0.5 text-[10px] font-semibold",
                      q.tag === "USD" && "bg-[#0B359A]/15 text-[#0B359A] dark:bg-[#6366F1]/20 dark:text-[#A5B4FC]",
                      q.tag === "ZiG" && "bg-deal/15 text-deal-text",
                      q.tag === "INFO" && "bg-secondary text-muted-foreground",
                    )}
                  >
                    {q.tag}
                  </span>
                </button>
              ))}
            </div>
          </section>

          {/* Card 3: Clean SMS Grammar Reference */}
          <section className="rounded-xl border border-border/80 bg-card p-5">
            <h2 className="text-sm font-semibold tracking-tight">SMS Command Reference</h2>
            <div className="mt-3 divide-y divide-border/60 text-xs">
              <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3 py-2">
                <span className="font-mono font-medium text-foreground">PRICE &lt;crop&gt; [&lt;market&gt;] &lt;USD|ZIG&gt;</span>
                <span className="text-muted-foreground">
                  Latest observed price + 80% modelled fair range in native currency (Harare / Musika = Mbare).
                </span>
              </div>
              <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3 py-2">
                <span className="font-mono font-medium text-foreground">CROPS</span>
                <span className="text-muted-foreground">Lists every crop currently tracked in the Zimbabwe price feed.</span>
              </div>
              <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3 py-2">
                <span className="font-mono font-medium text-foreground">MARKETS</span>
                <span className="text-muted-foreground">Lists supported markets (Mbare, Bulawayo, Mutare, Gweru, Masvingo).</span>
              </div>
              <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3 py-2">
                <span className="font-mono font-medium text-foreground">BAYS</span>
                <span className="text-muted-foreground">Shows modelled low-congestion arrival windows for Mbare Musika.</span>
              </div>
              <div className="grid grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)] gap-3 py-2">
                <span className="font-mono font-medium text-foreground">HELP</span>
                <span className="text-muted-foreground">Returns the compact 1-segment usage guide (&le;160 chars).</span>
              </div>
            </div>
            <p className="mt-3 border-t border-border/60 pt-3 text-[11px] text-muted-foreground">
              Security &amp; fairness invariant: inbound SMS text is never echoed back (preventing injection), replies
              always fit one 160-character SMS segment, and USD/ZiG prices are never converted.
            </p>
          </section>
        </div>
      </div>
    </MarketFrame>
  );
}
