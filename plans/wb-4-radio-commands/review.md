# WB-4 — self-review

Role: self-review (non-agentic workflow; not an independent DoD). Revision: f4749621 on
`feature/wb-2-lifecycle`. **Verdict: PASS.**

## Checks

| Check | Result |
|---|---|
| audio-adapter `--verify` | passed, 914 fast |
| audio-adapter full | 1055 passed, 2 skipped |
| body-layer `--verify` | passed, 4101 fast |
| body-layer full | 5014 passed, 4 xfailed, 1 failed: `test_mission_reading_client::test_request_full_polls_until_done_and_deposits_each_state`, untouched by the branch, passed 4/4 rerun alone (timing flake under load) |
| aircraft-layer full | 2274 passed, 12 xfailed (unchanged since WB-3) |
| `tools/check_rules.py` | ok, 12 files, `wingman.lua` dry-run included |
| generated outputs | `config/defaults.toml` and `shipped_rules.json` regenerated; fixture-current test passes |

## Decisions → evidence

| Decision | Evidence |
|---|---|
| U1 every wingman | `test_speed_goes_to_every_wingman_and_both_answer` |
| U2 readback, second voice | `readback` tests; `test_wingman_speech_uses_the_wingman_voice`; `/speak` voice tests |
| U3 role `wingman`, own triggers | `test_role_and_trigger_must_pair`, `test_an_any_binding_never_runs_for_a_wingman` |
| U4 altitude as Petrovich | `test_altitude_reference_as_petrovich`, `test_altitude_default_reference_reaches_the_command` |
| U5 five triggers | `TestTriggerEvents` (edges, re-arm, commanded, no player, mission stop) |
| Radio never Petrovich's | `test_petrovich_never_enables_a_wingman_rule`, `test_a_radio_transcript_goes_to_the_wingmen_only`, `test_a_petrovich_command_on_the_radio_matches_nothing` |
| Channels apart | `test_the_same_wording_on_two_channels_does_not_collide`, radio prompt tests |

## Findings

- Fixed during review: none outstanding.
- **Minor, accepted:** a radio command before the wingman's first state reading is read back
  but then dropped by WB-3's fill rule (logged). Only in the first second of a mission.
- **Minor, accepted:** radio clips skip the targeted second pass (letters/numbers); radio rules have
  no letter slots.
- **Resolved (branch review F3):** `wingman-damaged` has a `DAMAGED_COOLDOWN_S` cooldown, so a
  burning unit does not repeat "I'm hit." each tick.
- Radio utterances are in the normal log, not `--speech-log`.

## New player-facing behaviour

- Full press records and goes to the wingmen; readbacks "Two, Speed 2 0 0." / "Three.".
- Shipped trigger lines: "At the point.", "I'm hit.", Petrovich: "Number 2 is down.".

## Performance and security

- Wingman speech has its own `SpeechWorker`, never blocking the poll; PTT-held like Petrovich's.
- New inputs validated: rule `channel`, clip `channel`, `/debug/say` `channel`; `/speak` `voice` is a
  configured role name, never a model name. No new listeners; loopback defaults unchanged.
- Separation check: one scan of world objects per wingman per tick.

## Not verified

- No live flight. Piper loading `en_US-ryan-medium` per request is assumed from the existing
  "voice per request" design; it must be downloaded.

## Deploy

Download `en_US-ryan-medium`; restart audio-adapter and the capture process (Windows), and
body-layer. With WB-3: copy the mission-start hook, restart DCS and the collector.
