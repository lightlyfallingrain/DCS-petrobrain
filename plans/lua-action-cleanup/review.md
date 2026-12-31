# Independent review

Reviewer examined isolated revision `95ad7830519be5602bb043719d26fff5bfa4be41` against `ff27230a9ed7f1d9e5ef1864f9ea5a1a45ba635b`. **APPROVED** for the isolated cleanup. The combined scan revision still needs review.

- **U2.** All six retired Lua actions are absent from the exposed registry and shipped callers. The remaining live documentation references are migration instructions. The mark and waypoint rules still resolve coordinates, translate offsets with provenance, preserve DCS height handling, and pass an explicit arrival label to the same steering loop. The mark existence query retains its separate semantics.
- The unified formation setter dispatches immediate requests through the same reception scope, whole-flight check, attempt limit, and native delivery path. Default and explicit queued delivery use the existing manager action without delivery metadata. The Mode 1 per-receiver path is intact. Playback completion still gates radio tuning, and transmission accounting and report callbacks survive removal of the obsolete transmission-time hook.
- Independent verification passed with 234 focused body-layer tests, all 14 shipped Lua files, a byte comparison of the exported rule registrations against the adapter fixture, the command map, acceptance ledger and diff check. The tests use simulated and offline fixtures.

Next action is re-review on the scan-integrated revision.
