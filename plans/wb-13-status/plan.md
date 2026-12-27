# WB-13 wingman status

- **Role** Architect
- **Revision** `9ebf2492`
- **Verdict** Ready for implementation following alignment review.

## Goal and acceptance

An addressed wingman answers `status` with that aircraft's remaining weapons by type and quantity, total fuel, and overall damage. Every responding member of a flight call gives its own full report in flight order. Use the latest fresh observation at command receipt. Preserve known zeroes and say which fields are unavailable. Keep requests read-only and use the existing radio addressing, frequency and playback sequencing.

## Design

1. **Sample.** Extend the existing 1 Hz mission-telemetry poll. Read additional fields only for live AI wingmen from the current `PetrobrainFlight.units` roster. Carry the mission-start sequence with the extras by passing the existing sequence into the census's mission-scripting state. Keep flight data in the existing unit-velocity UDP envelope as an optional companion keyed by unit name, with the same sample timestamps. Length-frame the bridge output so the Hook can split the legacy velocity payload from the companion. Encode free text in the companion unambiguously, including names with delimiter characters. Decode and validate the companion independently so absent or malformed extras cannot discard valid velocity/life telemetry. Bound supplemental records and datagram size.
2. **Measure.** Read `Unit:getAmmo()` with guarded fields. Report positive counts by weapon descriptor, falling back from display name to type name. A successful empty loadout is known empty. Invalid observations produce unavailable fields. Read `Unit:getFuel()` and `getDesc().fuelMassMax`; multiply finite nonnegative fuel fraction by a finite positive internal capacity to obtain kilograms, including external fuel, with no cap at one. Use the existing current and initial life values to describe overall damage, with no subsystem attribution. Guard reads independently so a failure in one field leaves other valid measurements available. [Ammo](https://wiki.hoggitworld.com/view/DCS_func_getAmmo), [fuel and external tanks](https://wiki.hoggitworld.com/view/DCS_func_getFuel), [internal fuel capacity](https://wiki.hoggitworld.com/view/DCS_Scripting_orig_Part_2), [initial life](https://wiki.hoggitworld.com/view/DCS_func_getLife0).
3. **Snapshot.** Use the velocity snapshot already fetched by the manager in the crew poll, before the radio receive loop. Read it by current receiver identity and unit name, checking mission sequence and receipt freshness. Reuse an existing appropriate freshness window where available, or declare a bounded tuning value tied to the 1 Hz cadence. Clear on disappearance or feed failure. Capture the formatted response per recipient at command receipt so queued playback cannot change the answer. Preserve radio member and mission guards through playback.
4. **Reply.** Register `status` in the existing wingman rules for speech matching, and handle its token in `WingmanRadio` as a read-only query alongside check-in. Use the reply scheduler with a per-recipient formatter that always includes the full report. Keep generic shared-command readback behavior intact. Format deterministic speech with fuel in kilograms and damage as overall condition based on life relative to initial life. Keep internal state out of belief and model inputs.

## Verification

- Exercise embedded Lua with synthetic AI flight, ammo and fuel APIs, including empty ammo, depleted fuel, external fuel above 100% of internal capacity, partial API failure and non-flight units.
- Check legacy and extended UDP/HTTP data, lossless field association, malformed companion isolation, stale/mismatched mission rejection and unavailable fields.
- Exercise production rule matching and addressed radio receive through reply scheduling, including distinct full responses to a flight call. Check read-only behavior and ordinary radio readback regression.
- Run required aircraft-layer and body-layer suites, changed Lua syntax checks and any applicable audio-adapter command-match checks. Source documentation and offline tests establish the interface assumptions. Note remaining live DCS observation gaps as flight feedback.

## Decisions Requiring User Input

**Answered** No user decisions required. The exact wording and numeric presentation are reversible details under the accepted goal.

**Next action** Verify design alignment, then implement the telemetry and radio slices.
