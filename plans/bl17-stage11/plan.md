# BL-17 Stage 11

Architect · 19c96e116073c444beb31bf5d8e465aa19e8a285 · **DESIGN READY**

## Goal and scope

Give the player one place to edit simulated cockpit procedures. Complete E1–E5 in [alignment.md](alignment.md) using the existing Lua rules and effector queue. Keep current events and airframe configuration. This stage completes the named BL-17 follow-up while the spoken-command milestone remains closed.

## Migration

- Use the existing Markdown loader as a comparison oracle before removing it. It reports ten valid Mi-24P copilot tables. They contain no switch conditions, use the default step delay, and contain one wait.
- Replace each table with a Mi-24P-scoped `when.trigger` copilot binding and its ordered `effector.sequence` rows, then remove that Markdown source in the same change. Put the bindings in the existing cockpit rules file where practical. Preserve each trigger key, wait, named value and spoken row. Keep existing light and seat bindings. Verify the Lua-built payloads against the baseline (event, scope, ordered rows, speech, delay and readback set).
- The old loader progressed multiple triggers in the same poll, coalesced re-fires and rechecked the role on each poll. The prior Lua decisions use dispatch-time role and one dispatch per firing. Once enqueued, execution is FIFO and can continue through a seat change. An airborne start now completes the common table before the airborne table. Keep this existing Lua behavior per U2, U4 and U6. Do not copy the legacy scheduler or give migrated events queue priority.

## Impact completion

The poll loop delivers fired effector triggers before moving pending tables into the queue and advancing it. The simulated impact reset currently checks the retiring per-trigger cursor after advancement. Preserve that check against actual outstanding work.

- Give an `EffectorTable` optional host-owned origin of type `EffectorTrigger`. Preserve the file label for logging. Set the origin in the main runtime's table submission closure using a scoped `ContextVar` around built-in effector trigger dispatch. Reset the context in `finally`. Direct, speech, delayed and other independently dispatched work keeps its existing behavior. Synchronous custom handlers emitted by an effector binding run in the scope of that originating event.
- Add a query for pending work by trigger that checks undelivered firings and matching origins anywhere in the FIFO. Use it for the impact completion gate. A matching table counts while waiting behind another table, in an explicit wait, or retrying a write. It clears when its last row completes. No matching queued table means no gate once delivery has finished. Mission reset uses the existing replacement of `EffectorRunState` and console pending requests. Do not change the Lua API, add a separate counter or infer completion from file names, row contents or elapsed time.

## Loader retirement

After migrating the last table, remove Markdown parsing, `SequenceFile`, the legacy condition column machinery and the legacy per-trigger cursor path. Keep trigger enumeration, row types, registry checks, timing keys, readback and normal write retry behavior. Simplify the poll loop and startup config tuple together. Keep the aircraft registries, polled files, generated switch reference and generated trigger catalog under their current paths. Update rule and startup docs and regenerate the trigger catalog. Explain how custom Markdown authors map aircraft, role, trigger, rows and waits to Lua. Keep rule and remaining registry/polled diagnostics active.

## Verification

- Exercise payload parity and real dispatch for both seats and another aircraft. Check air and ground startup delivery (including the existing light rules), completed-row speech and mission reset. Cover impact pending before dispatch, behind an unrelated queue head, through wait/retry, completion with unrelated work remaining and no matching binding. Adapt engine and poll tests to the live queue interfaces and drop tests specific to the removed Markdown grammar and parallel cursor model.
- Run the rule checker, generated-reference checks, body-layer changed-file checks and full body-layer suite. Record evidence at the tested revision. Live DCS checks require explicit agreement.

## Decisions Requiring User Input

Answered in the Lua trigger plan and Stage 11 alignment. The serial queue, firing delivery and role selection reuse existing behavior. Completion provenance is a host implementation detail. Next, implement and independently verify the above scope.
