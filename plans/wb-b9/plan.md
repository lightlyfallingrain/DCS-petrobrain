# WB-B9 · Second element steering

Architect · 96bc7b7e2d095106a59d4535766bc76b473a9a6e · Initial design, addressing decision pending

## Goal and acceptance

In a four-ship DCS flight, Three leads the second element and Four follows Three. One departure order gives both the same steering intent. The player sees Four trailing Three through the departure and a subsequent course change. Two stays with lead. An element rejoin releases both aircraft back to DCS formation control. The first slice covers heading, speed or altitude steering and rejoin. Defer Cover Me, cover roles and coordinated attacks to the WB-B4 dependency.

## Design

```text
Element steering order → resolve Three and Four as a pair → Three steers
                                           └──────────────→ Four steers with Three
Element rejoin         → release both to DCS formation
```

- **Recipients.** Resolve the second element from the current four-ship mission roster with the player in slot One and controllable AI in Three and Four. Keep radio eligibility at the radio/action boundary. Check both identities and flight state at dispatch. A missing, ineligible or unready member makes a new element order unavailable before either goal changes. Individual and flight-wide orders keep their existing behavior and dispatch once per recipient.
- **Shared steering.** Route one explicit element request to the wingbrain manager as a single operation. Resolve omitted course, speed and altitude from Three's goal or current state once. Give both existing per-aircraft controllers the same resulting course, speed, altitude and reference. The hook generates heading waypoints relative to each aircraft. An absolute fly-to or hold point guides both toward one position and stays outside this slice.
- **Following.** Shared steering is the first mechanism to evaluate. Its success criterion is Four's actual trajectory relative to Three, including through a course change. Equal values can also produce parallel tracks that preserve existing errors in relative position. If the trajectory criterion fails, investigate whether DCS can attach Four to Three during steering. Bring the evidence back for a design decision before adding active relative following.
- **Lifetime and failures.** The manager tracks paired goals by mission and recipient identity. Rejoin clears the pair and queues the existing rejoin goal for both. A replacement order to one member ends the pairing and releases its partner's old paired goal. A flight order that supersedes both supplies both replacement goals directly. On roster loss release the survivor's paired goal. Drop stale requests at mission change. Prepare both goals before publishing either. Existing per-aircraft delivery retries independently and may apply partially in DCS. Report queue acceptance without claiming both aircraft are executing, and prevent replaced or released goals from being retried.

## Evidence and verification

- The [four-ship probe](../../wingbrain/research/2026-12-28-four-ship-steering.md) confirmed independent steering of Three and its return on release. Four stayed near lead during that departure. Four's later track does not establish a stable following reference. Both simultaneously receiving steering remains untested.
- The [action layer](../../body-layer/src/rules/actions.py) currently fans out radio recipients through individual calls. Add element admission there and keep coordinated goal preparation in the [wingbrain manager](../../body-layer/src/wingbrain/manager.py). Reuse the [per-aircraft hook](../../aircraft-layer/dcs-export/petrobrain-mission-start-hook.lua) and its existing wire format for the shared-steering trial.
- Exercise the normal radio/action entry point offline. Verify identical resolved commands and distinct recipients, no goal for Two, partial readiness, stale roster, retry and supersession, and two releases on rejoin. Use synthetic flight state and mocked DCS controllers to check dispatch semantics. Run touched subproject checks and full suites at implementation DoD.
- For DCS behavior, propose sampling the next four-ship departure, course change and rejoin, including relative position and separation between Three and Four and whether Two stayed with lead. Agree separately whether a dedicated run is required. Until observed, describe Four's following in DCS as unverified.

## Decisions Requiring User Input

- **U1** How should the player address the element? Recommend an explicit “Second element” call to preserve individual Three and Four calls under [RA-2](../../radio/ROADMAP/RA-2.md). The alternative is to make routine steering addressed to Three steer both, which changes the existing meaning of a call to Three.

## Next action

Settle U1 and review the shared-steering trial scope. Then implement the paired flight-command path and assess whether it yields the requested following behavior.
