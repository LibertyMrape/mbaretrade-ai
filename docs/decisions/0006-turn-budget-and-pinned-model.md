# ADR-0006: 12-round turn budget; pinned live model

- Status: accepted

## Context
- There is no externally imposed turn limit, so the agent needs its own budget (assumption A-03).
- The mock benchmark compared turn budgets:
  - **10 rounds:** mean surplus share 58.8%, valid agreements 88.6%.
  - **12 rounds:** 69.8% and 75.7%.
- Router-style model aliases (for example `*/auto`) let the provider choose the model per call, so live runs cannot be reproduced.

## Decision
1. `StrategyConfig.max_turns = 12` (concession rounds before the deadline). This trades some deal rate for more surplus per deal.
2. Live mode always uses one concrete model id from `LLM_MODEL` (default `gpt-4o-mini`, a placeholder you can change). Aliases ending in `/auto` are refused, and the meter flags any call where the served model differs from the configured one.
3. Offers keep stating the **full quantity** (`max_qty`). The opponent learns our stock or demand, and this is accepted as a residual risk: a binding offer must name a quantity, and selling or buying the full quantity is the brief's goal.

## Consequences
- Revisit `max_turns` if a deployment context defines a turn limit or scoring formula.
- Live results are only valid for the model they were measured with. Re-run `python -m app.services.evaluation.live_eval` after changing `LLM_MODEL`.
