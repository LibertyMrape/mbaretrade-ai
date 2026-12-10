# Commercialisation and sustainability plan

- Status: draft v1, 2026-12-08. Owner: Capstone & Commercialisation.
- Criterion served: commercialisation and sustainability **[Assumed criterion]**.
- Honesty rule: every number is either **sourced** (with a link) or labelled **ASSUMPTION A-x** with its formula. No survey, interview or pilot has been run. Prices below are proposals to test, not validated willingness to pay.
- Confidentiality: no brief limit or reservation price appears here.

## 1. Business model canvas

| Block | Content |
|---|---|
| **Customer segments** | (1) Smallholder farmers selling into Harare; (2) Mbare traders and vendors; (3) buyers and aggregators; (4) City of Harare / market authority; (5) agritech firms, NGOs and development partners |
| **Value propositions** | A fair-price reference with stated uncertainty; a negotiation assistant that **cannot** agree outside the user's limit; a "when to go" arrival hint (modelled); aggregated market insight for planners. Details in §2 |
| **Channels** | USSD/SMS through an MNO or licensed aggregator (PLANNED; simulated today); web console (built); partner APIs; farmer unions, cooperatives and NGO programmes as distribution |
| **Customer relationships** | Self-serve freemium; assisted onboarding at the market through agents; account management for B2G and API clients |
| **Revenue streams** | Trader subscription; sponsored farmer bundles paid by NGOs/partners; B2G dashboard licence; API licence. Pricing in §3 |
| **Key resources** | Deterministic negotiation core and its test suite; price-band model and pipeline; trilingual UI; public WFP data (CC BY-IGO); security/NFR baseline |
| **Key activities** | Data ingest and model refresh; model evaluation and labelling; security operations; partner integration; field support |
| **Key partners** | MNO or USSD/SMS aggregator (named generically; none approached); mobile-money provider(s) (generic); farmer unions and cooperatives; City of Harare; data partners (WFP via HDX; possible future partners such as AGRITEX or AMA, **not approached**) |
| **Cost structure** | Hosting; LLM tokens; SMS/USSD session fees; staff; compliance (CDPA licensing, DPO); field agents. Details in §6 |

## 2. Value propositions by segment

| Segment | Job to be done | What MbareTrade AI offers | Evidence status |
|---|---|---|---|
| Smallholder farmers | Know whether an offer is fair before selling; avoid wasted trips | SMS/USSD band lookup in English, chiShona or isiNdebele; arrival-time hint | Hypothesis. SMS/USSD SIMULATED; bands BACKTEST for staples only; arrival MODELLED |
| Mbare traders / vendors | Negotiate quickly without over-committing; delegate haggling to staff safely | Negotiation agent and console with a hard per-unit limit guard, confirm-before-binding, deal receipt | Guard behaviour verified (MOCK + small LIVE sample). Commercial value is a hypothesis |
| Buyers / aggregators | Plan procurement; benchmark supplier quotes | Price bands with coverage; buyer-role agent with a maximum-price guard | Hypothesis |
| City of Harare / market authority | Manage congestion, plan stalls, understand prices | Aggregated, anonymised dashboard of modelled arrivals and public price bands | PLANNED. Any congestion figures are MODELLED until real data exists |
| Agritech / NGOs / partners | Add price advice and safe negotiation to their programmes | API for bands and the guarded negotiation engine; sponsored farmer access | Mubatsiri's model of selling SMS price information to "aid agencies and NGOs" shows that this buyer type exists ([Techzim 2013](https://techzim.co.zw/2013/11/mubatsiri-investments-partners-ecofarmer-esoko-keep-farmers-informed)) |

**Unique selling point.** A code-enforced reservation guard: the system cannot agree outside the user's limit, and the LLM never sees it (ADR-0001). In public sources, comparable Zimbabwean services publish prices only (§5).

## 3. Revenue model and pricing tiers

All prices are **ASSUMPTIONS** to test in a pilot. They are quoted in USD for planning. A ZiG price list would be set and reviewed separately, never computed by automatic conversion (ADR-0003 policy applied to billing by choice; see §7 currency risk).

| Tier | Who pays | What is included | Proposed price | Basis |
|---|---|---|---|---|
| **Free (SMS/USSD)** | Nobody (farmer) | N band lookups per month, arrival hint, three languages | Free; N = 4 lookups/month (A-P1) | Adoption first. Session cost is carried by sponsors or the trader tier |
| **Sponsored farmer bundle** | NGO, union or programme | Unlimited lookups for a named cohort, cohort-level (aggregate) reports | USD 0.50 per farmer per month (A-P2) | Comparable: EcoFarmer charged "a monthly subscription fee of $1" in 2018 ([Techzim 2018](https://techzim.co.zw/2018/08/econet-sets-sights-on-agriculture-industry-as-it-revamps-ecofarmer)). Current pricing not verified |
| **Trader** | Trader / vendor | Web console, negotiation agent, deal receipts, Guide helper, bands | USD 3 per month (A-P3) | Assumption. Must be tested against trader margins (no data) |
| **B2G dashboard** | City of Harare or market authority | Aggregated, anonymised arrival model and price dashboard; quarterly report | USD 12 000 per year per market (A-P4) | Assumption. Public procurement rules apply (not researched) |
| **API** | Agritech firm, NGO, aggregator | Band API; guarded negotiation API; rate limits; SLA | USD 300 per month base + usage (A-P5) | Assumption. Must carry WFP attribution (§7) |

## 4. Market sizing: TAM, SAM, SOM

Method: bottom-up, per segment, with every input sourced or assumed. These figures are **illustrative planning numbers**. They are not forecasts.

### 4.1 Inputs

| ID | Input | Value | Source / status |
|---|---|---|---|
| I-1 | Trader capacity of the reconstructed Mbare market | 10 000 | Sourced: Government statement, 29 Oct 2024 ([Pindula News](https://news.pindula.co.zw/2024/10/30/reconstructed-mbare-market-to-accommodate-10000-traders-government/)). This is **capacity**, not current occupancy |
| I-2 | Traders directly affected by the Oct 2024 fire | 4 695 | Sourced ([NewsDay](https://newsday.co.zw/local-news/article/200034285/5-000-traders-affected-by-mbare-musika-inferno)). A lower bound on pre-fire traders in the affected area |
| I-3 | Mobile penetration, 2024 | 101.39% | Sourced: NDS 2 para. 1076. A SIM ratio, not unique users |
| I-4 | Smallholder farm households that sell into Harare | **Unknown** | [TO SOURCE]. A ZIMSTAT presentation reportedly says Zimbabwe has never run an agricultural census and relies on sample surveys (source 9, unverified). The 2024/25 Post-Harvest Survey sampled 58 000 households, which is a sample size, not a population |
| I-5 | Number of Zimbabwe municipal markets | **Unknown** | EcoFarmer cited "over 30 municipal markets" (2018) for its price coverage. Not a census of markets |
| A-P1..A-P5 | Prices | §3 | ASSUMPTIONS |
| A-S1 | Trader adoption by year 3 | 5% | ASSUMPTION |
| A-S2 | Sponsored farmers by year 3 | 20 000 | ASSUMPTION (for example, 4 NGO programmes of 5 000) |
| A-S3 | B2G contracts by year 3 | 1 (Harare) | ASSUMPTION |
| A-S4 | API clients by year 3 | 3 | ASSUMPTION |
| A-M1 | Markets nationally comparable to Mbare for a B2G sale | 10 | ASSUMPTION |
| A-F1 | Addressable farmer households (illustrative) | 100 000 / 300 000 / 1 000 000 | ASSUMPTION for sensitivity only, pending I-4 |

### 4.2 Calculations

**Traders (Mbare only).**
- SAM_traders = I-1 × A-P3 × 12 = 10 000 × 3 × 12 = **USD 360 000 per year** (if every stall holder paid).
- SOM_traders (year 3) = SAM_traders × A-S1 = 360 000 × 0.05 = **USD 18 000 per year**.
- TAM_traders is not computed. No sourced count of traders across all Zimbabwean markets was found.

**Farmers (sponsored).**
- TAM_farmers = A-F1 × A-P2 × 12. Sensitivity: 100 000 → USD 600 000; 300 000 → USD 1.8 m; 1 000 000 → USD 6.0 m per year. **All three are assumption-driven.** Replace them with I-4 once sourced.
- SOM_farmers (year 3) = A-S2 × A-P2 × 12 = 20 000 × 0.5 × 12 = **USD 120 000 per year**.

**B2G.**
- TAM_B2G = A-M1 × A-P4 = 10 × 12 000 = **USD 120 000 per year**.
- SOM_B2G (year 3) = A-S3 × A-P4 = **USD 12 000 per year**.

**API.**
- SOM_API (year 3) = A-S4 × A-P5 × 12 = 3 × 300 × 12 = **USD 10 800 per year** (base fees only).

**Year-3 SOM total** = 18 000 + 120 000 + 12 000 + 10 800 = **USD 160 800 per year**. This is an illustrative figure built entirely on assumptions A-P* and A-S*. It shows that sponsored farmer bundles dominate, which matches the comparable-product evidence that NGOs pay for farmer price information.

## 5. Competitive landscape

Only products confirmed in a fetched source are listed. "Status today" was **not verified** for any of them.

| Competitor | Offer (as sourced) | Channel | Price (as sourced) | Our difference |
|---|---|---|---|---|
| EcoFarmer (Econet) | "market prices for 37 commodities from over 30 municipal markets across Zimbabwe", farming tips, discounts (2018) | USSD | "$1" per month (2018) | We add a calibrated band with coverage, a negotiation guard, and arrival hints. EcoFarmer has the reach of an MNO, which we lack |
| Mubatsiri / Esoko | "weekly prices of 33 fresh farm produce from 21 markets around Zimbabwe" (2013) | SMS | Not stated; sold to NGOs | Same as above. They have fresh-produce data, which the WFP file lacks |
| Goho app | E-learning for young farmers; "real-time updates on prices at the Mbare Musika market" (2022) | App | Not stated | We serve feature phones and add negotiation safety. Goho reportedly has live Mbare prices, which we do not |
| Informal channels (word of mouth, messaging groups) | Unknown | Phone, messaging | Free | Hypothesis only, no source. Likely the real default competitor |

**Implication.** Competitors hold the data we lack: fresh produce, live Mbare prices and MNO reach. A **data or distribution partnership** is more realistic than head-on competition.

## 6. Cost structure

| Cost | Driver | Basis |
|---|---|---|
| LLM tokens | ~2 calls per opponent message (design target) | Estimate; measure with your own provider via `live_eval`. Unit price per token depends on the chosen provider and model. Cost per message = tokens × price per token. Mock mode costs nothing |
| SMS/USSD | Per session or per message fee to MNO/aggregator | **Unknown**; needs quotes. Free-tier cap A-P1 limits exposure |
| Hosting | Single FastAPI process plus Next.js plus SQLite today | Small. Must change for scale (`--workers 1` limit, in-memory sessions) |
| Compliance | POTRAZ data-controller licensing, DPO, breach procedure | `docs/non-functional-requirements.md` PRIV-10, PRIV-11 ("confirm with counsel") |
| People | Engineering, data, field agents at the market, partnerships | Not estimated |
| Model refresh | Monthly WFP update cadence ("updates may occur more or less frequently") | HDX metadata |

Contribution per paying trader = A-P3 − (LLM cost per trader-month + SMS cost per trader-month + payment fees). Two of the three cost inputs are unknown, so the margin cannot be stated yet. Getting those quotes is roadmap item Y1-3.

## 7. Risks

| Risk | Type | Likelihood / impact (judgement) | Mitigation |
|---|---|---|---|
| CDPA [Ch. 12:07] non-compliance (licensing, DPO, transfers to LLM provider abroad, 24 h breach notice) | Regulatory | Medium / High | NFR §1.11 controls; production gate PRIV-11; transfer record PRIV-09; privacy page exists (`frontend/app/privacy/page.tsx`); confirm with counsel |
| SMS/USSD needs a licensed operator; access may be costly or slow | Regulatory / commercial | High / High | Partner with an aggregator; web and app channels first; keep the simulator for demos |
| Handling payments triggers financial regulation | Regulatory | Low if avoided / High | Do not hold funds; bill through established payment partners. Payments are a project non-goal |
| Agricultural marketing regulation (AMA or others) applies to price services | Regulatory | **Unknown** | **[UNVERIFIED]**. Ask AMA and counsel before launch |
| **Data licence** | Legal | Low / Medium | WFP data on HDX is licensed **CC BY-IGO** ([legal code](http://creativecommons.org/licenses/by/3.0/igo/legalcode)). Attribution is required. The BY licence family does not prohibit commercial use, but **read the IGO legal code with counsel**: it has IGO-specific terms. Do not imply WFP endorsement. Pass attribution and licence to API clients |
| Data fitness: no fresh produce, no ZiG, USD Mbare data ends July 2017 | Product | High / High | Show data age and coverage; no band where unsupported; seek partner data (AGRITEX, AMA, City of Harare) |
| **Currency volatility (USD / ZiG)** | Financial | High / Medium | ZiG introduced by the RBZ on 5 April 2024 (widely reported, e.g. [The Herald](https://www.herald.co.zw/rbz-unveils-new-currency/); primary RBZ statement not read). NDS 2 commits to "maintaining the stability of the local currency-the Zimbabwe Gold (ZiG)" (para. 47). A report says the RBZ set milestones for ZiG to become sole legal tender by 2030 ([AllAfrica, Sep 2025](https://allafrica.com/stories/202509020413.html); **not opened, unverified**). Mitigation: separate USD and ZiG price lists reviewed on a schedule; no automatic conversion in the product (ADR-0003); USD-denominated B2G/API contracts where lawful |
| Model harm: a stale or wrong band anchors farmers low | Ethical / reputational | Medium / High | Band is advice only; coverage and data age shown; "modelled not measured" policy (`ethics-and-data.md`) |
| Over-reliance on the agent (automation bias) | Ethical | Medium / Medium | Confirm-before-binding UI; user sets the limit; guard cannot be overridden by the model |
| MNO-backed competitor bundles price data cheaply | Competitive | High / Medium | Partner rather than compete; focus on the negotiation guard and B2G |
| Limit leakage or binding outside the limit | Security | Low / Critical | Deterministic gate, redaction, red-team suites (`docs/threat-model.md`) |

## 8. Sustainability

- **Financial.** Mixed revenue: sponsored farmer access (partner-funded) cross-subsidises the free tier; trader, B2G and API fees cover operations. No single stream is assumed to be enough on its own (§4.2).
- **Technical.** The deterministic core has no per-call cost. Mock mode runs fully offline. The LLM is optional for the guard to work, so provider price changes do not threaten safety.
- **Data.** Depends on the WFP monthly feed. Partnerships for fresh produce data are needed for long-term relevance.
- **Social.** Three languages and feature-phone access. A field study and a grievance channel for farmers and traders are needed before scale.
- **Environmental.** A modelled arrival hint could reduce wasted trips. This is **unmeasured** and must not be claimed as an outcome.

## 9. Three-year roadmap

| Period | Milestones | Exit criteria |
|---|---|---|
| **Year 1 (2027)**: validate | Y1-1 Ethics-approved field study with Mbare traders and farmers; Y1-2 data-partner talks (AGRITEX, AMA, City of Harare); Y1-3 SMS/USSD aggregator and LLM cost quotes; Y1-4 CDPA production gate (licence, DPO, ROPA); Y1-5 pilot with ≤ 100 traders on the web console | Willingness to pay measured; unit costs known; legal sign-off |
| **Year 2 (2028)**: pilot channels | Live USSD pilot with one partner; first sponsored farmer cohort; first B2G dashboard trial (Harare); persistent session store and multi-worker deployment | Pilot KPIs: lookups per user, retention, zero guard violations in production audit log |
| **Year 3 (2029)**: scale | Further markets (A-M1); API product; conformal-calibrated bands; real arrival data if a partner provides it (then drop the MODELLED label only for measured parts) | Year-3 SOM tracked against §4.2; independent security review |

## Sources

1. Pindula News, 30 Oct 2024. https://news.pindula.co.zw/2024/10/30/reconstructed-mbare-market-to-accommodate-10000-traders-government/
2. NewsDay, 30 Oct 2024. https://newsday.co.zw/local-news/article/200034285/5-000-traders-affected-by-mbare-musika-inferno
3. NDS 2 (Government of Zimbabwe, 2025). https://zimtreasury.co.zw/wp-content/uploads/2026/04/National-Development-Strategy-2-NDS2-2026-2030.pdf
4. Techzim, 29 Aug 2018 (EcoFarmer). https://techzim.co.zw/2018/08/econet-sets-sights-on-agriculture-industry-as-it-revamps-ecofarmer
5. Techzim, 8 Nov 2013 (Mubatsiri/Esoko). https://techzim.co.zw/2013/11/mubatsiri-investments-partners-ecofarmer-esoko-keep-farmers-informed
6. WIPO Magazine, 29 Jul 2022 (Goho). https://www.wipo.int/web/wipo-magazine/articles/goho-app-helping-zimbabwes-young-farmers-tackle-climate-change-63509
7. HDX dataset and licence metadata. https://data.humdata.org/dataset/wfp-food-prices-for-zimbabwe ; licence legal code http://creativecommons.org/licenses/by/3.0/igo/legalcode
8. Ministry of Lands, Agriculture…, *2024/25 Post-Harvest Survey Report* (ZIMSTAT-hosted). https://www.zimstat.co.zw/wp-content/uploads/production/agriculture/2024_25_POST_HARVEST_SURVEY_REPORT_141025.pdf
9. ZIMSTAT statement that no agricultural census has been run: from a web-search summary of a ZIMSTAT presentation (https://www.slideshare.net/ExternalEvents/national-practices-on-data-collection-methods-for-statistics-on-structural-aspects-of-agriculture). **Not opened; treat as unverified.**
10. The Herald, "RBZ unveils new currency" (search result; not opened). https://www.herald.co.zw/rbz-unveils-new-currency/
11. AllAfrica, Sep 2025, ZiG sole legal tender by 2030 (search result; not opened). https://allafrica.com/stories/202509020413.html
