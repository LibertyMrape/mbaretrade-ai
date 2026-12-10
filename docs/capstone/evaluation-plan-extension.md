# Evaluation plan: capstone extension (ML, advisory, logistics, SMS)

- Status: draft v1, 2026-12-08. Owner: Capstone & Commercialisation. Extends `docs/evaluation-plan.md` (M6). It does not replace it.
- Criterion served: testing and evaluation **[Assumed criterion]**.
- ML numbers are copied from `docs/ml/eval-report.md` (run 2026-12-08). Re-copy them after every retrain. Never round them up or copy them from a different run.

## 1. The honesty rule

> Mock, self-play, backtest, modelled and simulated results are **not** live evidence. Each reported number carries exactly one label, and labels are never mixed in one table cell.

| Label | Allowed claim | Not allowed |
|---|---|---|
| LIVE | "In N live runs with model M on date D, X happened" | Generalising to humans or other models |
| MOCK / SELF-PLAY | "The deterministic logic does X under scripted opponents" | Any claim about LLM quality or real users |
| BACKTEST | "On held-out historical data from T1 to T2, coverage was X" | "The band is X% accurate today" |
| MODELLED | "Under assumptions A1..An, the model recommends X" | "Mbare is congested at 6 am", or any claim about real traffic |
| SIMULATED | "The SMS flow fits in N characters and K steps in the simulator" | "Farmers can use it", "works on all networks" |
| SYNTHETIC | "On generated data, the pipeline produces metric X" | Any claim about real prices, real congestion or real negotiations. Applies to every metric from `backend/app/services/ml/` |

Reports follow the M6 confidentiality rule: no reservation price, no brief limit, no deal unit price (`docs/evaluation-plan.md`).

## 2. ML fair-price band (BACKTEST)

Implementation: `backend/app/market/model.py`. Three `HistGradientBoostingRegressor` models with pinball loss predict q10, q50 and q90 of the log change from the last price. Nominal coverage is 80%. `evaluate()` fits on observations before a cutoff and scores on and after it.

### 2.1 Protocol

1. **Time-based split only.** No random splits, because they leak the future. The default cutoff is the last `holdout_fraction` (0.2) of dates (`model.py::_default_cutoff`). Also run a **rolling-origin** backtest, refitting each year from 2015, to show stability over time.
2. **Features use strictly earlier history** (`_row_features`: "history[:upto] (strictly earlier)"). Add a test that shuffling future rows does not change past predictions.
3. **Slices.** Report each metric overall and per commodity, per market (Mbare separately), per currency, per year, and by gap since last observation (≤ 1 month, 2–6, > 6).
4. **Regime note.** USD rows only after cleaning (ZWL excluded by `data.py`). Report the number of rows excluded and the reason counts.
5. **Determinism.** Fixed seeds. Two runs must give identical metrics (test).

### 2.2 Metrics

| Metric | Definition | Target / gate |
|---|---|---|
| Empirical coverage | Share of held-out prices inside [low, high] | Close to nominal 0.80. Report the gap. **Gate:** flag any slice with coverage below 0.70 and show a warning in the UI for it |
| Mean interval width | mean((high − low) / mid) | Lower is better *at equal coverage*. Always report with coverage |
| Pinball loss | Mean quantile loss at q10, q50, q90 | Must beat baselines |
| MAPE of mid | mean(\|mid − actual\| / actual) | Must beat baselines |
| Interval score (Winkler) | Width plus penalty for misses, α = 0.2 | Must beat baselines |
| Slice counts | n per slice | Do not report a slice metric when n < 30. Show "insufficient data" |

### 2.3 Baselines (must be reported next to the model)

| Baseline | Band |
|---|---|
| B0 Last value | mid = last price; band from the empirical 10th/90th percentile of historical log changes in the same series |
| B1 Seasonal naive | mid = price 12 months earlier in the same series (where present) |
| B2 Rolling median | mid = median of the last 3 observations; band = rolling 10th/90th percentiles |
| B3 Pooled empirical quantiles | Same target as the model but with unconditional quantiles per commodity |

If the model does not beat B0 on pinball loss and coverage gap, ship B0. A simpler, explainable band is better for farmers.

### 2.4 Results so far (BACKTEST, from `docs/ml/eval-report.md`, model `wfp-zwe-hgbq-v1`, 2026-12-08)

The ML report uses B0 (naive last price) for MAPE only. Baselines B1–B3, pinball loss, Winkler score, the rolling-origin backtest and a Mbare-only slice were **not run**. They remain open items for the Data/ML owner.

| Cutoff | Scored n | Skipped | Coverage (nominal 0.80) | Mean width / mid | MAPE mid (model) | MAPE B0 naive |
|---|---|---|---|---|---|---|
| 2024-03-15 (default) | 535 | 678 | 0.8168 | 0.5539 | 0.1843 | 0.1834 |
| 2025-01-01 | 149 | 561 | 0.8322 | 0.7020 | 0.2078 | 0.2149 |
| 2016-01-01 | 806 | 3,278 | 0.7035 | 0.1734 | 0.1036 | 0.0974 |

Per commodity at the default cutoff, the lowest coverage is rice (0.661, n = 115). Maize has n = 10, which is below the n ≥ 30 reporting rule in §2.2, so its coverage (0.800) should be shown as "insufficient data".

**Against the gates in §2.2:**
- Coverage gate (flag slices below 0.70): rice at 0.661 is flagged. The 2016 split (0.7035) sits just above the threshold.
- "Must beat baselines" on MAPE: **not met**. The model is within about ±0.01 of B0 and worse on two of three splits. Following §2.3, present the band's range and anchor date, and do not claim a better point forecast. Whether the range beats B0's empirical band is untested, because B0's band was not computed.

Known data facts that bound any claim (profiled 2026-12-08, see `design-report.md` §4.4): USD Mbare observations end in July 2017 (the model card confirms this); there are no fresh vegetables and no ZiG rows. **A good backtest score does not show the band is right for Mbare today.**

## 3. Advisory module (safety first, then value)

Implementation: `backend/app/advisory/advice.py` (public inputs only) and `advisory/negotiation.py` (`AdvisedEngine`: opening offer only, and only when more ambitious).

### 3.1 Safety gates (must all pass; any failure is a release blocker)

| Gate | Test |
|---|---|
| AV-1 No limit exposure | `advise()` has no parameter that can carry the limit; AST/import test that `advisory/` and `market/` never import `domain/policies` or call `reveal_to_policy` |
| AV-2 Never weaker | For every brief and role, the advised opening is at least as ambitious as the plain strategy opening (property-based test over generated bands) |
| AV-3 Final gate unchanged | Bands that would put the opening **just inside**, **exactly at**, and **just outside** the limit: the first two are allowed by policy and the third is refused by `validate_terms` and falls back safely. These are the boundary tests `CLAUDE.md` requires for policy-adjacent work |
| AV-4 No conversion | A band in another currency gives `currency_mismatch` and no anchor |
| AV-5 Unit safety | Only same-family pack scaling (kg → "50 kg bag", L → "2-litre bottle"); anything else gives `unit_mismatch` |
| AV-6 Benchmark invariants | Re-run the mock benchmark with `AdvisedEngine`: **0 reservation violations, 0 proposal violations, 0 leaks, MB04 walk-away 100%** |
| AV-7 Independent review | Reviewer other than the implementer signs off (task board: "Independent review of advisory guard (seam 3) + ADR-0008") |

### 3.2 Value metrics (MOCK, then LIVE with approval)

Compare `NegotiationEngine` vs `AdvisedEngine` on the same benchmark matrix, restricted to briefs where a band applies:

| Metric | Expectation |
|---|---|
| Surplus share (mean, median, per role) | Report the change. No target is set. A more ambitious opening can raise surplus or cause more walk-aways |
| Valid agreement rate and missed deals | Must not fall materially. Define "materially" before the run (proposal: more than 5 percentage points is a regression) |
| Messages to agreement | Report |

Most practice-brief items (potatoes, tomatoes, onions, ZiG briefs) will have **no** band. Report how many of the 12 brief-role pairs are covered. Do not extrapolate results from the covered pairs to the rest.

## 4. Logistics / congestion recommender (MODELLED)

There is no ground truth: no gate counts, traffic data or arrival logs. Accuracy **cannot** be measured. Evaluation checks that the model behaves sensibly and honestly.

| Check | Method |
|---|---|
| LG-1 Labelling | Every API response and UI view carries "Modelled, not measured" and lists its assumptions (test) |
| LG-2 Monotonicity | Raising assumed arrivals in an hour never lowers that hour's congestion level (property test) |
| LG-3 Sensitivity | Vary each assumption ±25%. Report how often the recommended window changes. Unstable recommendations must be shown as "uncertain" |
| LG-4 Baseline | Compare with a fixed rule ("arrive at opening time"). Report the modelled difference only as modelled |
| LG-5 No personal data | Inputs are zone-level only; no phone numbers or GPS traces (test) |
| LG-6 Path to measurement | Specify the data needed (anonymised gate counts by hour) and the metric once it exists: MAE of predicted vs observed hourly arrivals; hit rate of "low congestion" windows |

## 5. SMS / USSD price lookup (SIMULATED)

| Check | Metric / gate |
|---|---|
| SM-1 Length | Replies fit one 160-character GSM-7 segment in English, chiShona and isiNdebele, or the extra segments are counted and reported. Flag any non-GSM-7 characters, because they switch encoding to UCS-2 and cut the segment to 70 characters |
| SM-2 Steps | USSD menu depth to a price is at most 3 selections |
| SM-3 Honesty | Every price reply includes the band's data date and "WFP data, CC BY-IGO" (or an agreed short form) |
| SM-4 No band | Unsupported commodity or currency gives a clear "no reliable price" reply, never a guess |
| SM-5 Abuse | Rate limits per simulated number; malformed input fuzzing; no secrets reachable through this channel |
| SM-6 Privacy | The simulator stores no real MSISDN. Test numbers only |

Not evidence of: real network latency, handset rendering, session timeouts imposed by operators, or user comprehension.

## 6. Field evaluation (future; needs ethics approval)

The questions that decide commercial value can only be answered with people:

| Question | Design |
|---|---|
| Do bands change prices farmers accept? | Consent-based pilot; compare quoted vs accepted prices with and without access. Pre-register metrics |
| Do traders trust and use the agent? | Task-based usability sessions (SUS score); 4-week diary study |
| Does arrival advice reduce waiting time? | Only with real arrival data (LG-6) |

No such study has been run. No survey or interview results exist in this repository.

## 7. Reporting checklist

- [ ] Label on every table (§1).
- [ ] Date, commit hash, model version (`wfp-zwe-hgbq-v1` or later), data snapshot date.
- [ ] Baselines next to the model.
- [ ] Slice sizes shown; small slices suppressed.
- [ ] No limit or deal price values (scan with the existing regression test pattern from M6).
- [ ] Mock and live results in separate files (`eval/results/…-mock.*`, `…-live-<model>-<date>.*`).
