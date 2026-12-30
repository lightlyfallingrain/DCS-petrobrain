# Definition of done

DoD · PASSED · `a69a529eff5ad11ddb7abc4f18c16a64345a99cc` with reviewed code `4ab1f6553ab0b6391790a71688ca78352a47f9f1`

- E1–E3. Shipped offsets resolve one coordinate, translate at full precision using grid north in the origin’s UTM zone, and create one offset mark with a ground-height request. The map check precedes the write. Tests cover both reference types, waypoint zero, missing and invalid references, and off-map refusal. Exported registrations matched the tracked audio-adapter fixture byte for byte.
- E4–E5. Point and corridor scans share coordinate and DCS ground-height handling. Heading-only flight shares the same steering driver across both reference types and compatibility actions. Tests cover pending height, OBSERV advice, both control modes, the controls gate, retaining the destination on route replacement, the named arrival call, and a finite mark beyond scan bounds. Review and Performance & Security approved the tested code. Later commits contain only verdicts.

Independent verification passed. Body-layer format, lint and types passed. The full body-layer suite reported 5,371 passed and four expected failures, including the slow tests. All 135 focused tests passed. The Lua checker passed for 14 files in the working tree and index snapshot. The command map was current with 89 tokens, the generated tuning defaults were current, and the integration diff passed `git diff --check`.

No roadmap entry or live flight acceptance applied. Verification was offline. The worktree was clean before recording this verdict. Next action is integration into `main` by the orchestrator.
