# Frontend design: MbareTrade AI trading floor

Owner: Frontend. Status: built (2026-12-07, revision 3). Scope: visual layer and components in `frontend/`.

The negotiation contract logic in `frontend/lib/` is unchanged (idempotent retry, 409 lock, 404 session lost, 413/422 keep the draft, mock fallback). Revision 3 added only the `/api/assist` client: types in `types.ts`, `api.assist` in `api.ts`, a rules-based `assist` in `mock-api.ts`, and `termsSentence()` in `money.ts`. `lib/utils.ts` has a tailwind-merge extension for the custom type scale.

Revision 2 follows the user's revised direction:
- shadcn/ui primitives;
- brand fonts and colours;
- an uncluttered page.

It replaces the revision 1 plan, which used Bricolage Grotesque and Atkinson Hyperlegible with a limewash, maize and leaf palette.

## Brief

- **Subject.** Produce trading at Mbare Musika, Harare: potatoes, tomatoes, maize, sugar beans, cooking oil, onions. Prices are in USD or ZiG and are never converted.
- **Audience.** Reviewers evaluating the agent, and an operator testing it.
- **Primary job.** Haggle with the agent and see at a glance:
  - where both sides stand;
  - what is binding;
  - how it ended.

## Tokens

### Colour (brand palette, `app/globals.css`)

| Token | Light | Dark | Role |
|---|---|---|---|
| `background` | `#F6F8FB` | `#061233` | Cool near-white / deep navy ground (never #111) |
| `card` | `#FFFFFF` | `#0A1A45` | Raised surfaces: rail, bubbles, dialogs |
| `foreground` | `#0B1B3F` | `#E8EEF9` | Ink |
| `muted-foreground` | `#4B5876` | `#A7B3CB` | Secondary text |
| `primary` | `#072C88` navy (deep `#001C5C`) | `#14E0A1` mint | The one primary action per screen, focus ring |
| `agent` | `#072C88` | `#9DB7FF` | The agent's lane, markers, labels |
| `you` | `#475569` slate | `#A3B1C6` | Your lane, bubbles, labels |
| `deal` | `#14E0A1` mint | `#14E0A1` | Deal stamp and deal badge fills, always with ink text (`deal-foreground`) |
| `deal-text` | `#04694C` | `#14E0A1` | Mint family dark enough for text |
| `destructive` | `#C0362C` | `#F97066` | Walk-away and errors only |

**Contrast (WCAG):**

| Pair | Ratio |
|---|---|
| ink on background | 15.9 |
| muted on background | 6.7 (light), 8.7 (dark) |
| white on navy | 12.2 |
| ink on mint | 9.8 |
| deal-text on background | 6.3 |
| destructive on background | 5.2 (light), 6.6 (dark) |
| dark-mode agent `#9DB7FF` on navy | 9.3 |
| slate on background | 7.1 (light), 8.5 (dark) |

**Deliberate deviation: the agent's colour in dark mode.** In dark mode `primary` becomes mint. If the agent's lane followed `primary`, it would read as "deal" before any deal exists. So the agent's lane uses its own `agent` token: navy in light mode, lifted navy `#9DB7FF` in dark mode. Mint keeps one meaning, "deal".

### Type

- **Inter Variable** (`@fontsource-variable/inter/opsz.css`) everywhere, with weights 400, 500 and 600.
- **JetBrains Mono Variable** only for session and stall IDs.
- Both fonts are self-hosted from npm, with no CDN fetch.
- **Money:**
  - `.tnum` sets tabular figures;
  - `.price` sets tabular figures, 600 weight, tracking -0.035em and line-height 1.
- **Scale:**

  | Use | Size |
  |---|---|
  | Small print and the rail's tick labels | 12px |
  | Meta text | 14px |
  | Body | 16px |
  | Stall names | 18px |
  | Your offer | 24px |
  | Rail labels and the stamp (`text-price-sm`) | 28px |
  | The agent's standing offer and the receipt (`text-price`) | 44px |
  | Setup headline | 48px |

- **Where Inter gets its expression.** Big tight-tracked prices with a smaller currency prefix ("US$" at about half size), against quiet 14px meta text.

### Layout

```
Desktop (>= 1024px)
+--------------------------------------------------------------------------------+
| [mark] MbareTrade AI  [You buy]             (o Live model) [moon] [+ New negotiation] |
+--------------------------------------------------------------------------------+
| Potatoes, per 15 kg pocket, in USD  [Haggling]            o Agent sells  o You buy |
|                                      Agent asks US$13.14                         |
|   agent lane  . . . . . . . . . . . . . . . . . . . ( 3 )(5)                    |
|   axis   8.00 ------10.00====[ US$ 3.14 apart ]=====12.00--------- 14.00          |
|   you lane   (2)-------(4)                                                       |
|               US$10.00 You offer                                                 |
+----------------------------------------------------------+---------------------+
|          conversation, max 3xl, centred in its column     | Terms on the table  |
|   Agent bubble (card, left)                               |  The agent's offer  |
|                         Your bubble (slate tint, right)   |  US$13.14 (44px)    |
|   [I accept] [Counter...] Walk away   (quick replies)     |  Your last | Qty    |
|   ( composer textarea                          (send) )   |  lock: binding note |
|                                                           |  Market this week i |
|                                                           |  > Offer history (5)|
+----------------------------------------------------------+---------------------+

Mobile (360-430px)
header (brand, badge, theme, + icon) / compact rail / "Terms on the table  Agent US$ 13.14 ^"
bar (opens a bottom Sheet) / conversation / quick replies / composer
```

### Principles

1. **One loud thing.** The price rail is the bold element:
   - two lanes converge on one axis;
   - the latest markers slide;
   - the gap is stated in words ("US$ 3.14 apart");
   - a mint stamp marks a deal;
   - a red cross marks a walk-away.

   Everything else is quiet shadcn: hairline borders, one radius per level (xl for containers, 2xl for bubbles, full for chips), and no cards within cards.
2. **One primary action per screen.**
   - Setup: "Start haggling". The selected toggles use the quiet accent, not filled navy.
   - Workspace: Send.
   - Receipt: "Copy terms".
3. **Progressive disclosure.**
   - The offer history is in an accordion, collapsed by default.
   - The market note and the engine explanation are in tooltips.
   - The stall's market note shows only for the selected stall.
   - On mobile the terms move to a bottom sheet.
4. **Only shown numbers.**
   - The rail plots only prices in transcript `terms`, `current_offers` and `agreement`.
   - The axis domain is padded from those prices alone.
   - Nothing hints at the agent's limit.
   - Once the session closes and the server clears `current_offers`, "last offer" falls back to each side's last priced transcript turn, which is still public data.
5. **The server decides the deal.**
   - The deal visuals, the "Deal agreed" toast and the receipt dialog appear only when `status === "agreed"` and `agreement` is non-null.
   - The quick replies only **prefill** the draft. Nothing is sent until the user presses Send.
6. **Motion.**
   - The latest rail markers and their price labels slide (650ms ease-out).
   - The typing dots bounce.
   - Under `prefers-reduced-motion`, all transitions and animations are cut to near-zero.
7. **Copy.**
   - Sentence case.
   - Actions keep one name: "Start haggling", "New negotiation", "Send", "Send again", "Copy terms", "Download transcript", "View receipt".
   - No all-caps eyebrows, no middle-dot meta strings, and no arrow suffixes on buttons.

## Revision against generic defaults

1. **Stalls.** A grid of identical rounded cards for the stalls would be the SaaS kit. Instead, the stalls are **one bordered list with dividers**:
   - each row has the name and unit on the left and this week's band on the right, in tabular figures;
   - the selected row tints and reveals its market note.
2. **Mint.** The obvious move was to make everything "primary" mint in dark mode. Instead, mint is reserved for the deal (see the deviation above).
3. **The gap.** A "Gap / unit" stat tile became a labelled band **on the rail itself**.
4. **The deal.** A green success alert became a slightly rotated mint stamp on the rail at the agreed price, plus a receipt dialog with export.

## Extras

- **Quick replies:**
  - "I accept" appears only while the agent has a standing offer, and its tooltip states the exact terms;
  - "Counter…" prefills the currency and quantity;
  - "Walk away" is there too.
- **Typing indicator** while the agent replies. **Skeletons** while the app boots and the stalls load.
- **Toasts (sonner):**
  - deal agreed;
  - no deal;
  - message not sent, with a "Send again" action that reuses the same `message_id`;
  - negotiation lost (404);
  - terms copied.
- **Deal receipt dialog:**
  - the unit price, quantity, total and currency;
  - "Copy terms" copies them to the clipboard;
  - "Download transcript" saves a `.txt` file of the public transcript.
- **Theme toggle** (next-themes): it starts from the system setting.

## Revision 3: friendly for everyone, fintech standards, the Guide

### Simple and Detailed
- A header toggle (in the status bar on phones) is remembered in `localStorage` (`mbaretrade.view`) and defaults to Simple.
- Simple view uses plain action words and shows terms only on accepted messages.
- Detailed view adds:
  - action codes, turn numbers, seconds and message ids;
  - client-side round-trip latency ("replied in 2.1 s");
  - "The agent read this as" on every message;
  - engine, status, session and stall details;
  - the full offer history table;
  - "Download transcript (JSON)".
- Both views use only fields the API returns.

### Fintech UX
- **Confirm before accepting.** "I accept", or typed acceptance words while the agent has an offer standing, opens "Confirm this deal?". It shows the unit price, the quantity, the currency, the total, and "This is binding. You can't undo it.". The buttons are "Confirm deal" and "Keep negotiating" (focused by default). This is UX only: the backend decides what binds.
- **Amounts.** Amounts always show the currency, 2 dp and tabular figures, with the total next to the unit price. The strings are consolidated in `lib/money.ts` (`formatMoney`, `formatQuantity`, `termsSentence`).
- **Status bar.** A stepper ("Choose a stall", "Negotiate", "Deal agreed" or "No deal") sits next to a binding chip ("Nothing is binding yet", "The deal is binding").
- **Glossary.** Tooltips (`components/glossary.tsx`) explain ZiG, US dollars, per unit, binding, counter-offer and walk away.
- **Onboarding.** A 3-step first-run dialog can be dismissed and is remembered as `mbaretrade.onboarded`.
- **Errors** say what happened and what to do next.
- **Accessibility.** Focus is visible. Live regions announce agent replies, the Guide and voice. On phones, every button and toggle is at least 44px; the Playwright run checks this at 390px and finds nothing smaller. Rail motion is off under reduced motion.

### The Guide (helper chat)
- The Guide opens from a floating "Need help?" button on desktop, or the "Help" button in the status bar on phones. It is a right-side sheet, or a bottom sheet on phones.
- The subtitle reads: "Explains the app. It can't see the trader's private numbers or make deals."
- It POSTs `/api/assist` with the session id and the last 6 turns. The history stays in the browser.
- Suggestion chips are offered.
- **Drafts never send themselves.** "Use this in my message" only fills in the composer. It is also hidden if a draft reads like an acceptance, as a second line of defence after the backend's own guarantee.
- **Fallback answers.** `mode: "mock"` on an answer means the rules fallback answered instead of the model. It is shown only in Detailed view, as a subtle "Quick answer" hint. It never changes the app's live or mock badge.
- If the backend has no `/api/assist` (it returns a 404 that is not `session_not_found`), `api.ts` falls back to the built-in rules guide. That guide uses the public SessionView on screen and never the reservation price.
- "Read aloud" uses `speechSynthesis`.

### Voice
- A Web Speech API mic sits in the Guide input and in the negotiation composer.
- While recording, a pulsing "Listening…" shows the interim text live, with a Stop control.
- The language is en-ZA, retried once in en-US if unsupported.
- The transcript lands in the input and is **never sent automatically**.
- The mic is hidden when the browser has no support.
- Denied permission gets a friendly message.
- A privacy tooltip explains that the browser's speech service turns voice into text.
- The state machine is `hooks/speech-controller.ts`. `npm test` covers it with a fake recognizer.
- **Real voice was not tested.** Headless Chromium has no speech service.

### Code structure
- `workspace.tsx` was split into:
  - `use-negotiation.ts` (state and contract behaviour);
  - `composer.tsx`, `confirm-deal-dialog.tsx`, `send-error-alert.tsx`, `mobile-terms-sheet.tsx`;
  - `session-derived.ts`;
  - `exports.ts`.
- The price rail is now `workspace/rail/`: `geometry.ts`, `marks.tsx` and `price-rail.tsx`.
- Dead code was removed:
  - `components/ui/scroll-area.tsx`;
  - unused CSS tokens (`--primary-deep`, `--sidebar`, `--text-display`).

## Data honesty notes

- Public scenario data has **no quantity**. The stall rows show the product, unit, currency and this week's band only.
- In Detailed view, opponent entries show the terms **the agent understood** ("The agent read this as …"). The rail always plots them on your lane.
- The engine badge combines two sources:
  - the transport: backend, forced mock, or offline mock;
  - the server's `mode`.
- The badge reads "Demo mode" or "Offline demo" whenever the in-browser stand-in is answering, even if a session reports `live`.

## Screenshots

Current screenshots of the main states (sign-in, negotiation, chiShona UI, Guide, market prices) are in `docs/screenshots/` and shown in the README. They are captured with Playwright against the mock-mode backend and the demo scenarios.

