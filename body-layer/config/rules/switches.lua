-- Switch setup when the player's seat changes.
--
-- Moved from config/sequences/mi-24p/seat-pilot.md (plans/lua-trigger-rules/
-- plan.md Stage 4, 2026-12-15). The switches at a change of controls
-- (SAU channels, adjustable stops, both pedal dampers) are not rules any
-- more: body-layer holds them OFF while Petrovich flies mode 1 and turns
-- them ON once at handover (BL-B183, belief/mode1_switch_hold.py).

-- These are the Mi-24P's own switches (SPUU-52, pedal damper): the rule
-- runs only when you fly the Mi-24P.
local MI_24P = { aircraft = { "Mi-24P" } }

-- You return to the pilot seat. DCS turns these off while you are in the
-- operator seat. With Petrovich flying, mode 1 or mode 2, nothing is
-- switched: not the stops (U13) and not the pedal damper (user,
-- 2026-12-22: "if Petrovich is flying when player switches seat, do not
-- switch pedal damper").
when.trigger("seat-pilot", "any", function()
  if param.flying() ~= "player" then
    return
  end
  local t = effector.sequence()
  t.row("p_spuu_power", "on")
  t.row("p_pedal_damper", "on")
  t.row("p_pedal_damper_cover", "closed")
  effector.execute(t)
end, MI_24P)
