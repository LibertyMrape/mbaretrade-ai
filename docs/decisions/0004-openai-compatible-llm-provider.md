# ADR-0004: OpenAI-compatible LLM provider with a deterministic mock

- Status: accepted.

**Context.** The negotiation core is deterministic (ADR-0001). An LLM is optional: it can improve free-text extraction and phrasing, but the app must run, test and demo without any API key or network access.

**Decision.**
- `services/llm/openai_compat.py` talks to any OpenAI-compatible `/chat/completions` endpoint using only the Python standard library, so no vendor SDK is needed.
- `LLM_PROVIDER=mock` is the default and makes zero network calls. Live mode is opt-in: `LLM_PROVIDER=openai` with `LLM_API_KEY`, optional `LLM_BASE_URL` (default `https://api.openai.com/v1`, must be `https://`) and `LLM_MODEL` (default `gpt-4o-mini`). Any OpenAI-compatible service can be used by changing the base URL and model.
- Every live call is wrapped as `SecretGuardedProvider(MeteredProvider(...))`. The guard refuses any prompt containing the reservation price, as a backstop to ADR-0001.
- The opt-in live test (`RUN_LIVE_LLM=1`) sends synthetic text only.

**Alternatives.** The official `openai` SDK: adds a dependency for little gain over a ~100-line adapter.

**Consequences.** Live results depend on the configured model. Pin a concrete model id (router aliases ending in `/auto` are refused, ADR-0006) and record it with any live evaluation; mock results are never presented as live evidence.
