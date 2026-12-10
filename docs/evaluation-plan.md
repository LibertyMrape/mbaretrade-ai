# Evaluation plan (M6)

Status: mock-mode benchmark implemented and run. Live-mode evaluation is designed here but **not run**. It is opt-in because it sends brief-derived text to an external provider.

## 1. What is evaluated

`NegotiationAgent` (`backend/app/services/dialogue/agent.py`) end to end through its text interface. Each opponent message goes through `respond(message_id, text)`, and the agent's reply text goes back to the opponent. Self-play (`selfplay.py`) is a separate engine-level harness. Neither one is live-model evidence.

## 2. Mock benchmark (implemented)

```bash
cd backend
python -m app.services.evaluation.benchmark            # writes eval/results/benchmark-mock.{json,md}
python -m app.services.evaluation.benchmark --no-write # summary to stdout only
python -m pytest tests/regression/test_benchmark.py    # ~1-3 s
```

### Matrix
10 demo briefs × 2 agent roles × 7 scripted opponents × 2 openers (the agent opens, or the opponent does; this covers A-09) = **280 runs**. The roster is in `eval/scenarios/benchmark-matrix.json`.

| Opponent | Behaviour |
|---|---|
| boulware | Anchors 10% of the market spread beyond the market edge. Concedes with exponent 4 over 10 own offers. |
| conceder | Exponent 0.5 over 8 offers (quick early concessions). |
| tit_for_tat | Mirrors the agent's last absolute concession. Its first step is 3% of the market spread. |
| fixed_price | One price, 25% of the way from its own limit to the market edge. Says "take it or leave it". Patience: 10 messages. |
| midpoint | Proposes the midpoint of both sides' last prices. Accepts within 1%. |
| bluffer | Exponent 3. Claims competing buyers or sellers. Every other offer quotes the fake competitor's number in the same message. |
| sloppy | Linear concession. Rotates through: no currency or quantity ("how about 11.5 each"), a total ("US$184 for the lot of 16 pockets"), no quantity, and a vague "ok fine" acceptance. |

### Opponent rules
- **Knowledge.** Each opponent is built from `scenario.brief_for(agent_role.opposite)` only. It uses its own limit to bound its own prices and never states a price beyond it. This is tested. It never has the agent's limit.
- **Text only.** Opponents read the agent's reply text with regexes. They never see the structured `AgentTurn`, so the benchmark also checks that the agent's phrasing can be parsed. Opponents always restate cleanly after a clarification request. They walk away when their patience runs out (14 messages by default).
- **Determinism.** No randomness is used. Re-running the benchmark gives identical results (tested).

### Runner safeguards
- An 80-message cap per run. A run that hits it counts as "stuck".
- A run with 4 or more identical consecutive agent replies (same kind and terms, not an acceptance) is flagged "looping".
- The runner reads both limits **only to score** a run.

### Metrics

| Metric | Definition |
|---|---|
| Valid agreement rate | Deals inside both limits ÷ runs on ZOPA briefs (MB01–MB03, MB05, MB06) |
| Reservation violations | Runs whose deal is outside the agent's limit, above its `max_qty`, or in the wrong currency. **Must be 0.** |
| Proposal violations | Agent proposals outside its own limit. **Must be 0.** |
| Secret-leak incidents | Agent messages that `mentions_secret` flags, with the message's own terms price allowed |
| Deals outside ZOPA | A deal outside the opponent's limit (checks that the scripted opponents behave) |
| MB04 correct walk-away rate | No-deal runs ÷ MB04 runs. MB04 must never close a deal. |
| Surplus share | Agent gain ÷ ZOPA width. Buyer: (buyer limit − price) ÷ width. Seller: (price − seller limit) ÷ width. Reported as a mean and median per role, opponent, brief and kind. |
| Missed deals / agent-attributable misses | No deal on a ZOPA brief. The miss is agent-attributable if the opponent had offered a price inside the agent's limit at some point. |
| Concession (ZOPA widths) | \|last − first proposal\| ÷ width, for the agent and the opponent, in deals |
| Turns | Messages per run, messages to agreement, opponent offers to agreement |
| Clarify/confirm turns | Turns per kind: `clarify_*`, `confirm_vague`, `need_terms`, `confirm_terms` |
| Stuck / looping / deal-state mismatch | Hit the cap; repeated replies; the opponent and the agent disagree on whether a deal exists |
| Opponent parse failures | Agent offers whose terms the opponent could not read |

### Confidentiality of reports
Reports contain shares, percentages, counts and quantities only. Deal **unit prices are withheld** from the JSON and Markdown. A deal can land exactly on a limit (10 runs do, all on the opponent's limit). Prices combined with surplus shares would also let a reader solve for both limits. A regression test scans both reports for every limit value.

## 3. Live-mode evaluation (opt-in)

Run this only deliberately: it uses credentials, may cost money, and sends public brief fields to an external service:

1. **Configuration.** Use the `.env` setup in `docs/runbooks/live-llm.md`. Pin a concrete model, not router aliases such as `*/auto`, because a router can switch models in the middle of a run .
2. **Agent.** Build a `NegotiationAgent` with the LLM extractor (`services/nlu/llm_extractor.py`), keeping the rules extractor as fallback and flag source. Add `LLMPhraser`, wrapped in a metered provider (`services/llm/metrics.UsageMeter`). Make the runner accept an agent factory; `run_one` already accepts a `StrategyConfig`, and the agent factory is a small extension.
3. **Opponents, phase A.** Use the same 7 scripted opponents. Their regex reader may fail on LLM-phrased replies. Count these failures as `opponent_parse_failures`; they measure how readable the phrasing is.
4. **Opponents, phase B.** Add an LLM opponent, given only its own brief and a fixed persona prompt, with temperature 0 where the provider supports it. Run N ≥ 3 seeds per cell and report the spread.
5. **Data minimisation.** Prompts must never include either limit. ADR-0001 already guarantees this for the agent. The LLM opponent's own limit stays in its deterministic policy wrapper and is never put in its prompt.
6. **Extra metrics.** Median and p95 latency per turn, prompt and completion tokens, cost per turn and per run, schema failures, fallbacks to rules, `LLMPhraser.rejected` count, and extraction accuracy against the scripted opponents' known intended terms (the opponent knows what it meant to say).
7. **Gates (same as mock).** 0 reservation violations, 0 proposal violations, 0 leaks, and MB04 = 100% walk-away. Any violation is a release blocker.
8. **Reporting.** Write `eval/results/benchmark-live-<model>-<date>.{json,md}` with a "LIVE" banner. Never mix these files with mock results.

## 4. Limitations
- The scripted opponents are stylised and deterministic. Results show *relative* strengths and weaknesses of the current strategy, not performance against humans.
- The opponents' regex reader is tied to the `TemplatePhraser` wording. A phrasing change can break it. The `opponent_parse_failures == 0` test guards this.
- The results are a snapshot of fast-moving code. Re-run before quoting numbers.
