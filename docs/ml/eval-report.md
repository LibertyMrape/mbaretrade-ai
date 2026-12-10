# Evaluation report: `wfp-zwe-hgbq-v1` (2026-12-08)

Reproduce: `cd backend && python -m app.market.train`. This writes `data/wfp/models/evaluation.json`. The run is deterministic (random_state 0, no early stopping).

## Data after cleaning
| | Rows |
|---|---|
| Read | 28,874 |
| Excluded: `unsupported_currency` (ZWL) | 22,743 |
| Excluded: `price_outlier` (>4x or <1/4 of group median) | 487 |
| Kept (USD) | 5,644 |

## Protocol
- Time split by `cutoff`. Fit on observations with `observed_on < cutoff`, score on those on or after it. The default cutoff is the date at the 80th percentile of rows, which is 2024-03-15.
- One step ahead: a holdout price is predicted from its series' previous actual price, which is available at forecast time. Model parameters never see holdout rows. The test `test_evaluate_never_trains_on_the_holdout` checks this.
- Metrics: **coverage** is the share of holdout prices inside [low, high] after cent quantisation. **MAPE** is the mean of |mid − actual| / actual. The **naive baseline** is the previous actual price. **Width** is the mean of (high − low) / mid.
- Holdout rows with no earlier price in their series, or from a series unseen in training, are skipped and counted.

## Overall
| Cutoff | Train rows | Scored | Skipped | Coverage | MAPE mid | MAPE naive | Width |
|---|---|---|---|---|---|---|---|
| 2024-03-15 (default) | 3,641 | 535 | 678 | 0.8168 | 0.1843 | 0.1834 | 0.5539 |
| 2025-01-01 | 4,065 | 149 | 561 | 0.8322 | 0.2078 | 0.2149 | 0.7020 |
| 2016-01-01 | 1,456 | 806 | 3,278 | 0.7035 | 0.1036 | 0.0974 | 0.1734 |

## Per commodity (default cutoff 2024-03-15)
| Commodity | n | Coverage | MAPE mid | MAPE naive |
|---|---|---|---|---|
| fish (kapenta) | 39 | 0.923 | 0.086 | 0.084 |
| laundry soap | 71 | 0.789 | 0.304 | 0.307 |
| maize | 10 | 0.800 | 0.103 | 0.110 |
| maize meal | 109 | 0.917 | 0.067 | 0.061 |
| oil (vegetable) | 87 | 0.816 | 0.260 | 0.257 |
| rice | 115 | 0.661 | 0.255 | 0.259 |
| sugar | 57 | 0.860 | 0.109 | 0.107 |
| toothpaste | 47 | 0.872 | 0.154 | 0.150 |

## Findings
1. The 80% band is roughly calibrated on recent data (0.82 and 0.83) but under-covers on the 2016 split (0.70). Do not present it as a guarantee.
2. The mid point does not beat the naive last price: it is slightly worse at 2024-03-15 and 2016-01-01 and slightly better at 2025-01-01. Present the band's range, with the date of its anchor price, as the useful output.
3. The first run, before the outlier rule, gave coverage 0.716 and MAPE 0.492 against a naive 0.456 (cutoff 2024-05-15). Almost all of that error came from the March–December 2024 cluster of suspected ZiG values tagged as USD. That run is the reason for the outlier rule.
4. Rice under-covers (0.66) and maize has only 10 scored rows, so treat those results with caution.
