# ADR-0008: Advisory Machine Learning Layer for Smart Agriculture & Smart City Intelligence

- **Status:** Accepted
- **Date:** 2026-12-08
- **Owner:** maintainer
- **Related:** ADR-0001 (Deterministic Core), ADR-0002 (Decimal Money), ADR-0003 (No Currency Conversion), ADR-0007 (Authentication)

## Context
MbareTrade AI is evolving from a negotiation agent into a Capstone-grade, **NDS2 (Zimbabwe National Development Strategy 2, 2026–2030)** aligned Smart Agriculture and Smart City commercial platform centered on Harare's **Mbare Musika** wholesale market.

Users, agricultural cooperatives, municipal market operators, and Capstone assessors require:
1. A reproducible, clearly labelled **synthetic agricultural market & negotiation dataset** grounded in Zimbabwean wholesale produce trading (`USD` and `ZiG` separately, regional supply districts, seasonal/weather/fuel/spoilage/bay-congestion drivers).
2. Trained, reproducible **machine learning models** with transparent evaluation metrics (`MAE`, `RMSE`, `MAPE`, `R²`, `ROC-AUC`, `F1`, `Accuracy`, feature importances).
3. Live **Smart Agriculture** (fair price forecasting, spoilage urgency, fat-finger/total-vs-unit offer sanity checking) and **Smart City** (Harare Mbare Musika bay occupancy, supply-demand stress, price anomaly telemetry) intelligence surfaced inside the authenticated web platform in `en`, `sn`, and `nd`.

## Decision
1. **Strict Advisory Boundary (Preserves ADR-0001, ADR-0002, ADR-0003):**
   - The ML processing layer lives in `backend/app/services/ml/` and consumes **only public market & negotiation features**.
   - It **never** imports `ReservationPrice`, never calls `reveal_to_policy()`, and never touches `domain/policies/**` or `NegotiationState` transitions.
   - All ML outputs (predicted fair price, confidence intervals, deal-closing probability, anomaly alerts, bay stress) are strictly **advisory**. Only the deterministic trading core authorises proposals and binding agreements.
   - `USD` and `ZiG` models/forecasts remain strictly in each commodity's native currency; no cross-currency conversion is ever used in a binding decision.
   - Monetary values returned by `/api/ml/*` are formatted as exact 2-dp `Decimal` strings (`ROUND_HALF_UP` only for non-binding advisory display; never used to round a binding price to pass a policy check).

2. **Auditable Datasets & Reproducible In-Process Training (No Opaque Pickles):**
   - Two reproducible CSV datasets live under `backend/app/services/ml/data/`:
     - `mbare_musika_market_dataset.csv` (~2,400 seasonal market records across all 6 core Mbare Musika commodities & Zimbabwean farming districts: Mutoko, Domboshava, Mazowe, Marondera, Goromonzi, Bindura).
     - `mbare_musika_negotiations_dataset.csv` (~1,200 synthetic-but-calibrated negotiation records with public market features and deal outcomes).
   - Models are trained deterministically (`random_state=42`, fixed stratified/chronological 80/20 split) using `scikit-learn` (`GradientBoostingRegressor` / `RandomForestRegressor` for fair-price & quantile/residual intervals, `LogisticRegression` / `GradientBoostingClassifier` for deal-closing probability, and `IsolationForest` + domain `z-score` + total-vs-unit confusion detector for anomaly/fat-finger detection) and cached in memory on first use. No binary `.pkl` files are committed to git (eliminating deserialization attack surface and drift).

3. **Security & Auth:**
   - All `/api/ml/*` endpoints are protected by the default `auth_gate` (require an authenticated session cookie), enforce `X-MBT-CSRF: 1` on `POST`, enforce per-user rate limiting, and never expose private reservation prices or user PII.

## Consequences
- Every Capstone metric (`MAE`, `RMSE`, `MAPE`, `R²`, `ROC-AUC`, `F1`, `Accuracy`) is reproducible in CI (`pytest`) and live in `/api/ml/overview`.
- Traders immediately get real-time **fat-finger / total-vs-unit price protection** (e.g. catching `$150` per pocket on Onions when `$150` total for 17 pockets ≈ `$8.82/pocket`) and **Smart Agriculture / Smart City** market intelligence in English, chiShona, and isiNdebele.
- `backend/pyproject.toml` adds `numpy>=1.26` and `scikit-learn>=1.5`.
