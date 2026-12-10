# Runbook: opt-in live LLM check

1. Put the key in the repo-root `.env` (gitignored): `LLM_PROVIDER=openai`, `LLM_API_KEY=...`, optionally `LLM_BASE_URL=https://api.openai.com/v1` (any OpenAI-compatible `https://` endpoint) and `LLM_MODEL=gpt-4o-mini` (a concrete model id per ADR-0006; `*/auto` router aliases are refused).
2. Run the live test (synthetic text only, no brief data):
   ```
   RUN_LIVE_LLM=1 python -m pytest tests/live -s      # bash
   $env:RUN_LIVE_LLM=1; python -m pytest tests/live -s # PowerShell
   ```
3. The test prints `LIVE_METRICS` (calls, tokens, p50/p95 latency, the model that served the call). Record those numbers, with the model id and date, in any evaluation report. Report mock results separately; they are never live evidence.
4. Optional full live evaluation (makes real, possibly paid API calls): `cd backend && python -m app.services.evaluation.live_eval [--quick]`. Reports are written under the gitignored `eval/results/`.
