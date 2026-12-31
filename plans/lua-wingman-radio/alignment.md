# Lua wingman radio commands

## Goal check

Goal Aligner reviewed `e69795e9ba51ecb17e088145e9deca3f471a1fe2`. **ALIGNED** for design.

The user wants channel and formation commands in `wingman.lua` for “easy creation of new rules and behaviour.”

- **E1.** A rule author can change the decision and spoken response in each shipped handler, or create a new wingman speech rule with a different name using either capability. A handler that declines to act must prevent the corresponding request. Today `WingmanRadio.command` bypasses both empty handlers. Exercise an edited handler and a custom rule through radio dispatch.

The following compatibility expectations follow from existing player behavior.

- **E2.** Under RA-2, only recipients of a live player command can switch. Each acknowledges on the old frequency before switching to the requested briefing preset. Missing presets give silence. A failed or stale exchange cannot retune a member. Preserve ordered replies and player-initiated check-in. See `test_radio_retune.py`.
- **E3.** Under WB-B3 and WB-B11, a whole-flight or unaddressed call reaching all AI wingmen can request one shared formation, including spacing. Preserve the refusal for partial reception and numbered calls even with a sole wingman. Keep silence for zero recipients, clarification for malformed formations and “unable” for failed requests. See `TestFormation` in `test_wingbrain_radio.py`.
- **E4.** Preserve existing Lua formation settings and controller behavior. The Lua setter accepts queued changes while radio reports native transport failure immediately. Treating a queued change as a successful transmission would defeat E3. See `WingbrainManager.request_formation` and `plans/lua-formation/plan.md`.

No unresolved user decision. Next action is architecture for these two commands.
