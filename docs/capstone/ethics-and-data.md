# Ethics, data provenance and privacy

- Status: draft v1, 2026-12-08. Owner: Capstone & Commercialisation.
- Criterion served: ethics, security and privacy **[Assumed criterion]**; limitations **[Assumed criterion]**.
- This is not legal advice. CDPA items need confirmation by counsel before production (as `docs/non-functional-requirements.md` already says).

## 1. Data inventory and provenance

| Data | Origin | Personal? | Where | Licence / basis |
|---|---|---|---|---|
| WFP Zimbabwe food prices | WFP VAM via HDX, "Zimbabwe - Food Prices". Contributor: WFP. Source list includes AGRITEX, FEWS NET Markets Monitoring, the Ministry of Agriculture and many NGOs | No | `data/wfp/raw/wfp_food_prices_zwe.csv` | **CC BY-IGO** (HDX `license_id: cc-by-igo`, [legal code](http://creativecommons.org/licenses/by/3.0/igo/legalcode)) |
| Demo briefs | Original illustrative scenarios written for this project | No, but limits are treated as **confidential** | `practice_briefs.json` | Demo and testing. Limits are secret to the agent (`AGENTS.md`) |
| User accounts | Sign-up | Yes (email, name, password hash) | `data/mbaretrade.db` (SQLite) | Contract / consent; CDPA (NFR §1.11) |
| Negotiation transcripts | Users and opponents | Possibly (free text) | In memory | Service delivery. Retention gap G-13 is still open |
| Audit logs | System | Pseudonymous IDs; no password or email (verified, task board M8) | stderr JSON, SQLite `deal_audit` | Security / legitimate interest |
| Voice input | Browser speech services | Yes (voice) | Third-party browser vendor | Disclosed on the privacy page (G-06 closed) |
| Simulated SMS numbers | Test fixtures | Must be fake | Simulator | No real MSISDN may be stored |
| Generated market and negotiation rows (`backend/app/services/ml/dataset.py`) | Seeded random generator over public practice-brief market ranges | No | `backend/app/services/ml/data/` (generated on use) | Not data about the world. Label **SYNTHETIC**. ADR-0008 calls it "real"; see `design-report.md` §4.8 |
| Modelled arrival profiles | Assumptions written by the team | No | `backend/app/logistics/congestion_profile.json` | Not data. Labelled MODELLED |

### 1.1 WFP dataset facts (HDX metadata read 2026-12-08; file profiled the same day)

- Dataset date 2010-01-15 to 2026-05-15. HDX `last_modified` 2026-12-06. Update frequency 30 days, with the caveat "updates may occur more or less frequently".
- HDX description: "sourced from the World Food Programme Price Database … updated weekly but contains to a large extent monthly data."
- Local file: 28 874 rows, 336 markets, Retail only. Currencies: USD 6 131 rows, ZWL 22 743 rows, **no ZiG**. 6 295 rows flagged `actual` and 22 579 `aggregate`.
- Mbare: 332 rows, staples only. USD rows run January 2010 to July 2017; 11 ZWL rows from March 2022 are excluded by cleaning. **No potatoes, tomatoes or onions anywhere in the file.**

### 1.2 Licence obligations (CC BY-IGO)

1. **Attribute** WFP and HDX wherever a band or price derived from the data is shown (UI, SMS, API, reports). Proposed short form for SMS: "Src: WFP/HDX CC BY-IGO". `FairPriceBand.provenance` carries this.
2. **Indicate changes.** Bands are model outputs, not WFP figures. Say "modelled from WFP data". Never say "WFP price".
3. **No endorsement.** Never imply WFP or HDX endorses MbareTrade AI.
4. **Pass it on.** API clients receive the licence and attribution with every band.
5. **Check the IGO terms.** The IGO variant has terms specific to intergovernmental organisations. Have counsel read the legal code before commercial use (see `commercialisation.md` §7).

## 2. Privacy

Existing controls are documented. This extension adds no new personal-data category, provided SMS stays simulated.

| Topic | Where it is handled |
|---|---|
| CDPA [Chapter 12:07] and GDPR-style principles | `docs/non-functional-requirements.md` §1.11 (PRIV-01..PRIV-13) |
| Privacy notice and terms | `frontend/app/privacy/page.tsx`, `frontend/app/terms/page.tsx` |
| Breach response (CDPA 24 h, confirm with counsel), backups, rotation | `docs/runbooks/operations.md` |
| Auth, sessions, export and delete | ADR-0007; `docs/runbooks/auth.md` |
| Data sent to the LLM | Public brief fields and opponent text only; never the limit (ADR-0001). Live mode needs approval (`docs/runbooks/live-llm.md`) |
| Cross-border transfer to providers | Gap PRIV-09: transfer record still needed |

Extension-specific rules:

- **SMS/USSD.** A real deployment would process phone numbers, which are personal data. Before any live pilot: a lawful basis, a retention period (proposal: hash numbers for rate-limiting and keep no message bodies), and an entry in the processing record (PRIV-13).
- **B2G dashboard.** Only aggregates. Suppress any cell based on fewer than 10 users (proposed threshold; to review). Never export individual trader activity to the authority.
- **Model training uses only public data.** User negotiations are **not** used to train or tune the band model. Changing this would need consent and a new review.

## 3. Fairness to farmers and traders

| Risk | Who is harmed | Safeguard |
|---|---|---|
| A stale band anchors farmers low (USD Mbare data ends July 2017) | Farmers | Show the date of the latest observation used. Warn when it is older than 6 months. Show no band when the series is unsupported |
| Retail prices read as farm-gate prices | Farmers selling wholesale | Every band says "retail reference". The SMS reply includes "retail" |
| ZWL history excluded, so recent local-currency reality is missing | ZiG users | ZiG briefs get no band rather than a converted one (ADR-0003) |
| Band used against farmers by buyers ("the app says X") | Farmers | Show the band as a range with coverage, not a single number. Explain that 80% coverage means it is wrong about 1 time in 5 by design |
| Automation bias: users defer to the agent | Traders | The user sets the limit. Confirm-before-binding dialog. The agent cannot cross the limit whatever the model says |
| Language exclusion | Shona and Ndebele speakers | Trilingual UI, Guide and SMS (planned). Content must be reviewed by native speakers |
| Device exclusion | Feature-phone users | USSD/SMS channel (simulated today) |
| Dual use of B2G data for enforcement against vendors | Informal traders | Aggregates only, a contract clause limiting use to planning, and no individual data. NDS 2 itself calls for "dialogue and partnerships to build greater trust between informal sector operators and regulatory agencies" (para. 1234) |
| Unequal benefit: the tool helps one side of a negotiation | Counterparties | Buyer and seller roles are both available. The guard protects only the user's own limit and does not deceive about facts. The phrasing validator blocks invented terms and false finality claims (`eval/results/benchmark-live.md`, issues fixed) |

## 4. "Modelled, not measured" labelling policy

1. Every output carries one evidence label: LIVE, MOCK, SELF-PLAY, BACKTEST, MODELLED, SIMULATED or SYNTHETIC (definitions in `evaluation-plan-extension.md` §1).
2. **MODELLED** outputs (congestion, arrival windows) must:
   - show the words "Modelled, not measured" next to the value in the UI and in SMS;
   - link to or list the assumptions;
   - never be phrased as a current fact ("Mbare is busy now").
3. **SYNTHETIC** outputs (anything trained on `backend/app/services/ml/` generated rows, including "bay occupancy" and "lorry arrivals") must never be described as real, measured or "grounded in" Mbare trading.
4. **Bands** show coverage, data date, model version and "modelled from WFP data (CC BY-IGO)". `Advice.basis` defaults to `"modelled"` in `backend/app/advisory/advice.py`.
5. Reports and this capstone never present a MODELLED, MOCK or BACKTEST number as a real-world outcome. Any claim of real impact needs a field study (`evaluation-plan-extension.md` §6).
6. Removing a label needs new evidence of the stronger kind and a note in the task board.

## 5. AI-specific ethics

- **Human authority.** The user sets the limit. Code enforces it. Neither the LLM nor the ML model can authorise a deal (ADR-0001, ADR-0008).
- **Transparency to opponents.** The agent negotiates on someone's behalf. Whether to disclose that it is an AI is a policy choice. **[Open: for a commercial product, disclose by default.]**
- **Manipulation resistance.** Injection, false authority and fabricated acceptances are handled as data, not instructions (`docs/threat-model.md` T2–T5). Live testing found that attack-wrapped prices moved the agent a few cents. This was fixed: such prices are not recorded.
- **Honest phrasing.** The validator rejects claims of finality and added terms (same source).

## 6. Limitations

1. No user research, so fairness risks are reasoned, not observed.
2. The licence analysis is a reading of HDX metadata, not legal advice.
3. The WFP data does not cover the fresh produce in the demo briefs and has no recent Mbare series.
4. Logistics has no real data. All of it is modelled.
5. SMS privacy controls are designed for a simulator. A live deployment needs its own review.
6. Retention of in-memory transcripts is still a gap (NFR G-13).

## Sources

1. HDX dataset page and CKAN metadata, read 2026-12-08. https://data.humdata.org/dataset/wfp-food-prices-for-zimbabwe ; https://data.humdata.org/api/3/action/package_show?id=wfp-food-prices-for-zimbabwe
2. Creative Commons Attribution 3.0 IGO legal code (as linked by HDX). http://creativecommons.org/licenses/by/3.0/igo/legalcode (not opened in this task)
3. NDS 2, para. 1234. https://zimtreasury.co.zw/wp-content/uploads/2026/04/National-Development-Strategy-2-NDS2-2026-2030.pdf
