# Brain layer

Separate asynchronous model-backed interpretation service. Body-layer owns state, effects, tool execution and spoken output.

## Constraints
- Fire-and-forget HTTP: escalate returns before inference; polling drains bounded replies. Never block the caller on inference.
- Job slots are newest-wins with stale-result suppression. Addressed conversation and template selection use separate slots.
- Interpret only offered candidates/tools/commands. Validate structured replies; malformed output degrades safely, never invents actions or slot values.
- Tool loops remain stateless across rounds; body-layer executes and revalidates every call and final. Do not duplicate its authoritative state.
- Keep request size, response size, timeouts and resource lifetimes bounded, including the underlying model HTTP request.
- Model selection stays configurable. Stub remains default and enables offline verification. Preserve deferred template-model warm-up so the mission interpreter can use memory on the ground.
- No new web framework; stdlib service and HTTP client.

## Commands
From repository root:
- `.claude/scripts/subproject-checks.sh brain-layer --verify`
- `.claude/scripts/fast-tests.sh --full brain-layer`

Test asynchronous timing, supersession, malformed output and independent slots via stubs/loopback doubles; no live Ollama or DCS required for the normal suite.

## References
`README.md`, `RUN.md`, `src/server.py`, `src/job.py`, `src/decider.py`, `src/template_pick.py`, `src/ollama_client.py`, research and ROADMAP entries.
