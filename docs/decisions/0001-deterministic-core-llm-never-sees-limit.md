# ADR-0001: Deterministic core; the LLM never sees the reservation price

- Date: 2026-12-07. Owner: maintainer. Status: accepted.

**Context.** The spec requires the policy layer, not the LLM, to enforce limits and requires zero leaks.

**Decision.** Strategy and policy code compute every price and decide every binding action. The LLM receives only public brief fields, history and the already-chosen action/terms, and returns structured extraction or phrasing. The limit value is never put in a prompt.

**Alternatives.** (a) Give the LLM the limit and instruct it to keep it secret. This is vulnerable to injection. (b) LLM chooses prices and code clamps them. This still needs the limit in context.

**Consequences.** Leakage via the model becomes structurally impossible. Strategic quality depends on the deterministic strategy plus LLM-derived signals such as opponent intent and pressure, which must be passed in as structured features. Token cost goes down because prompts are smaller.
