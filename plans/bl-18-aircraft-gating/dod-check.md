# BL-18 DoD

- Role: DoD, **self-review** (non-agentic workflow; not independent).
- Tested revision: `752e4946` on `experiment/codex` `e8bf2135` (no divergence).
- Verdict: **PASSED (pass 2)**. Pass 1 (`0c30f698`) failed on F1, now resolved.

## Checks run

| Check | Result |
| --- | --- |
| `subproject-checks.sh <sub> --verify`, body-layer / aircraft-layer | pass (4627 / 1930 fast) |
| `fast-tests.sh --full` body-layer | 4911 passed, 4 xfailed (5 runs; see limits) |
| `fast-tests.sh --full` aircraft-layer | 2187 passed, 12 xfailed |
| `tools/check_rules.py` (wording via audio-adapter venv) | ok, 11 files |
| `render_triggers.py`, `generate_defaults.py` | up to date |
| Committed state | clean |

## Requirement coverage

- U1 latch per mission: Lua `aircraft.lua` reset/resolve; body `latch_aircraft`, reset by
  `reset_for_new_mission`; tests for held type, mid-mission change, stale sample.
- U2/U3 one source per type, shared + mapped: Lua profile `configure`, `aircraft.toml`, parity
  test, per-aircraft registries/polled sets; 9K113 and AI-pilot wheel gated whole (Lua
  `Export.lua` + `commands.lua` op floor, body `lacks`).
- QNH sync with the wheel: tested dropped/kept.
- U4 no mask: `mask_for` → `UNMASKED`, tested.
- U5 "Unable.": `NO_EQUIPMENT` tested; filtered speech rule answers "Unable.", tested.
- Engage: missiles need 9K113; guns/rockets any aircraft, tested.
- Rule aircraft filter: load check, dispatch, `switches.lua` Mi-24P, tested.

## Findings

- **F1 resolved** (`752e4946`): sight cap without the 9K113 was untested (plan Verification; user
  verbatim "No 9K113 optics in detection"). Added
  `test_run_once_aircraft_without_9k113_caps_sight_to_binoculars` (real latch, "UH-1H"); red with
  the clamp removed, green with it.

## Limits

- One body-layer full run on `752e4946` had 1 failure, name not captured; 5 later full runs clean,
  and BL-18's threaded mission-start tests 20/20 in isolation. Treated as an unidentified flake.

## Notes

- `accepted-items-ledger.sh` does not read `- **U<n> Answered**` bullets; U1–U5 traced by hand.
- No live check agreed.
- Command map stale on the baseline too (`set_mark_bearing`); BL-18 adds no vocabulary.
