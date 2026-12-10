# Model card: fair-price band (`wfp-zwe-hgbq-v1`)

**What it does.** Given a commodity, market, date and currency, it returns an advisory 80% price
band (`low`, `mid`, `high`) for a retail unit price in Zimbabwe, as a `FairPriceBand`
(`backend/app/market/contracts.py`). Consumers use it via `app.market.service`.

**What it is not.** It is not a limit, an offer or a decision. It never reads or receives the
reservation price, and a band must never move a price across a reservation limit
(ADR-0001). It never converts currency (ADR-0003). A band is in the currency of its series.

## Data
- WFP VAM food prices for Zimbabwe, from HDX, licence CC BY-IGO. sha256 `12d04b8644dc18c828cc673d7813788de80c7c9c729fa6abbdc4e9123a7f2e96`, downloaded 2026-12-08. See `data/wfp/SOURCE.md`.
- 28,874 rows read. 22,743 excluded as `unsupported_currency` (ZWL, the old Zimbabwe dollar: not a tradeable currency here and never converted). 487 excluded as `price_outlier`. **5,644 USD observations kept**, covering 26 commodities and 132 markets from 2010-01-15 to 2026-05-15. The file has no ZiG/ZWG rows, so the model can only answer in USD.
- Cleaning (`app/market/data.py`): commodity and unit are trimmed and lower-cased, market keeps the source spelling, retail rows only, duplicates dropped, and prices quantised to cents with half-even rounding. That rounding applies to public observations only. ADR-0002's reject-not-round rule protects binding prices, which this layer never produces.
- Outlier rule: exclude a price more than 4x above, or below a quarter of, the median of its (commodity, unit, currency) group. Reason: from March to December 2024 the file has a second "USD" cluster about 10x the rest. For example, vegetable oil in 2024-03 sits around 1.09 to 1.18 in some markets and 10.41 to 17+ in others. That pattern fits ZiG values tagged as USD. These rows are dropped, not relabelled.

## Model
- One pooled model across all series (commodity × market × currency). It predicts the log change from the series' previous observation: `r = log(price) − log(lag1)`.
- Three `HistGradientBoostingRegressor`s (scikit-learn 1.9.1) with quantile loss at q = 0.10, 0.50 and 0.90. The band is `lag1 · exp(q)`. Quantiles are sorted to prevent crossing, then quantised to cents (minimum 0.01).
- Features: commodity, market and currency (native categorical); target month sin/cos (seasonality); months since the last observation; momentum (log lag1 − log mean of the last 3 prices); log price level; calendar time.
- Hyper-parameters: learning_rate 0.05, max_iter 300, max_leaf_nodes 15, min_samples_leaf 20, l2 1.0, no early stopping, random_state 0. Fitting is deterministic, and a test checks this.
- Artifact: `data/wfp/models/price_model.joblib` plus a sidecar `price_model.json` holding its sha256, which is checked before unpickling. Training rows: 4,640 (observations that have an earlier price in their series).

## Evaluation (actual numbers, `python -m app.market.train`, 2026-12-08)
Time-based holdout. The model is fit on rows dated before the cutoff and scored on rows on or after it. Scoring is one step ahead: each holdout price is predicted from the series' previous *actual* price, which is known at forecast time. The model parameters only ever see training rows. Baseline: naive last value.

| Cutoff | Train rows | Holdout scored | Skipped | Coverage (nominal 0.80) | MAPE mid | MAPE naive | Mean band width / mid |
|---|---|---|---|---|---|---|---|
| 2024-03-15 (default, 80/20 by rows) | 3,641 | 535 | 678 | **0.817** | 0.184 | 0.183 | 0.554 |
| 2025-01-01 | 4,065 | 149 | 561 | 0.832 | 0.208 | 0.215 | 0.702 |
| 2016-01-01 | 1,456 | 806 | 3,278 | 0.704 | 0.104 | 0.097 | 0.173 |

"Skipped" counts holdout rows whose series had no earlier price, or whose series never appeared in training. Many markets first appear in 2024.

**Reading.** The band's coverage is close to nominal on the two recent holdouts, but it undercovers (0.70) on the 2016 split. The mid point is **no better than the naive last price**. MAPE is within ±0.01 of the baseline on every split and slightly worse on two of the three. The value lies in the calibrated *range*, not in a sharper point forecast. Per-commodity results are in `docs/ml/eval-report.md`.

## Limitations
- **Stale series.** A band is anchored on the last observation before the requested date. USD data for Mbare ends in July 2017, so a 2026 Mbare band is a 2017 price with a 9-year gap. Consumers must show the anchor date (`price_history(...)[-1].observed_on`).
- Bands are wide (mean width 55% of mid on the default split) and under-cover for rice (0.66) on the default split.
- USD only. There are no ZiG observations, so `get_band(..., currency="ZiG")` raises `MarketDataError`.
- The outlier rule is a heuristic tuned for dollarised USD prices. It would have to be revisited for a fast-inflating currency, and it can drop genuine price shocks larger than 4x.
- The data is sparse: median 3 observations per commodity/market, a gap between 2018 and 2023, and source/enumerator changes over time.
- The coverage claim is empirical on past holdouts only. It is not a guarantee.

## NDS2 relevance
NDS2 (2026–2030) prioritises food and nutrition security and a modern, market-oriented agriculture. Smallholders selling at Mbare Musika usually negotiate without reference prices. A transparent, sourced price range with its data date and its coverage stated lets them judge an offer against public market evidence. It can also flag stale or thin evidence. The model does this without automating any decision for them.
