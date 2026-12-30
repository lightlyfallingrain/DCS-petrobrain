# Lua custom triggers

Architect at `9f18234f51a749de80509021e779d18e04136eea` — **READY**. Scope is BL-B95's named Lua events in the single-player DCS World add-on. Existing engine, loader and actor scopes are sufficient.

## Decisions Requiring User Input

- **U1 (Answered)** Fire inside handlers only. A top-level call is a load diagnostic. A mission reload builds a fresh registry without firing events.

## Load and bind

- Add per-file `trigger.register(name)` and `trigger.fire(name)` to the Lua environment. Names are nonempty strings, matched exactly. An existing built-in name is reserved. Repeating a custom declaration is harmless.
- Collect declarations in the loader's existing per-file registration transaction. A file whose chunk fails contributes no declarations. Validate binding name membership after all successful chunks load, so a listener can precede its declaration in the same or another file. Preserve the existing isolated diagnostics for unknown names and invalid bindings.
- Keep existing built-in role restrictions. Custom listeners can choose `pilot`, `copilot`, `any` or `wingman`; `any` remains seat-only. Keep aircraft options and order. The registry and indexes belong to the loaded rule set. Registration during a handler and firing an undeclared or built-in name are rule errors. Use the load failure sink for invalid top-level calls, preserving other declarations.

## Dispatch

- Queue emissions on the active handler's dispatch state. Drain synchronously in FIFO order after the handler has left its budget context. Each event's listeners run in filename and declaration order. Preserve existing built-in sibling order. A failed handler drops its own queued emissions, while `unable` retains work already submitted.
- Inherit the origin's aircraft and actor throughout the chain. For crew speech capture `current_crew_state().seat` in the body runner. For wingman radio speech pass `wingman` in both radio call paths. Built-in trigger entry already supplies the role. Drain before any radio scope closes or speech write buffer commits.
- Reuse the handler budget and exception boundaries. Preserve the initial speech rule's existing failure/rollback contract. For a successful speech origin, keep its lines and successful listener lines even if a listener fails. Report that listener as an action-file error without setting the origin's rollback flag. The trigger entry retains its existing lines-plus-error contract. A failed listener does not stop its siblings.
- Scope pending events to the current dispatch and clear them on exit. Use a single hard per-dispatch work cap counting queued events and attempted custom listener calls. The cap bounds fanout, repeated emissions and cycles, even if each handler finishes within its own VM budget. Stop further custom work at the cap and report a rule failure. The built-in dispatch budget and handler behavior stay intact.

## Verification

- Add real-sandbox regressions for forward binding, same-file binding, duplicate declarations, rejected-file isolation, built-in protection, handler-only fire, role and aircraft filters, speech and trigger origins, ordering, listener and origin failures, and bounded chaining. Verify existing entry points with the body-layer suites.
- `tools/check_rules.py` currently invokes individual handlers directly for contextual diagnostics. Give those invocations the same per-handler emission context and validation. Continue to exercise each listener independently in its own scenario; avoid rerunning a full event for every bound handler. Include a checker smoke case firing a valid custom name and reporting an unknown one.
- Document both signatures, one declaration per name, actor filters and queued delivery in the Lua API and a cross-file example. No flight validation gate is needed for this script API.

Next action — implement and independently verify at a committed feature revision.
