---
name: bl-b154-stage7-old-law-hover-facts
description: BL-B154 Stage 7 (DCS video game add-on) - three facts a hover plan gets wrong by assumption - the adjustable pedal stops are ALREADY switched by body-layer sequences; the old law's "speed up to 60 km/h" never passes the commanded speed (does nothing in a commanded hover); mode 1 has no hover words at all
metadata:
  type: project
---

Found while writing amendment 14 (plan `plans/flight-law-one-law/plan.md` 1.25, 2026-12-11). Each was
believed otherwise in the brief or the groundwork.

1. **The adjustable pedal stops (SPUU-52) are already off at every take and on at every hand-back.**
   `body-layer/config/sequences/mi-24p/controls-to-petrovich.md` (`p_spuu_power` off) and
   `controls-to-player.md` (on, any cause), fired on `fd_mode` edges in `flight_authority.py`
   (`controls_to_petrovich_edge`, `controls_to_player_edge`). A grep of the Lua finds nothing because
   the switch lives in body-layer's sequence files, not the law.
2. **Today's law's pedal speed-up is `min(speed_goal, 60 km/h)`** (`flight_control.lua`
   `law_speed_shaper`). With "speed 0" commanded it pushes nothing. The user's 2026-12-11 rule ("if
   unable to maintain heading, speed up, straight ahead, 60 km/h, no special case") is therefore new
   behaviour, not inherited.
3. **Mode 1 has no hover words.** "hold", "move ...", translate all return `NOT_READY`
   (`body-layer/src/rules/actions.py` `_axes_hvrt_unready`). "Read the answer off the old law" for the
   BL-B144 questions mostly yields "it is not there".

Also: λ is fed with FORWARD ground speed (`est.v_g_f`), though the profile comment still says "full
vector length (U12)".

**Why:** the brief said the stops switch "was not found in a first grep" and asked to design it; designing
it would have built a second mechanism beside a working one.

**How to apply:** for any cockpit switch Petrovich is said to set, grep
`body-layer/config/sequences/` before the Lua. For any "the old law does X" claim, read the clamp around X
(a `min(goal, ...)` changes what it means). Check these files still say so before relying on this.
