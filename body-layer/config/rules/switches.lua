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

when.trigger("atgm-impact", "copilot", function()
  local t = effector.sequence()
  t.wait(1)
  t.row("radiation_reset", "pressed")
  t.row("radiation_reset", "released")
  effector.execute(t)
end, MI_24P)

when.trigger("atgm-run-end", "copilot", function()
  local t = effector.sequence()
  t.row("o_missile_pylon", "off")
  effector.execute(t)
end, MI_24P)

when.trigger("attack-run-stop", "copilot", function()
  local t = effector.sequence()
  t.row("o_missile_pylon", "off")
  effector.execute(t)
end, MI_24P)

when.trigger("observ-off", "copilot", function()
  local t = effector.sequence()
  t.row("observ", "off", "observ off")
  effector.execute(t)
end, MI_24P)

when.trigger("observ-on", "copilot", function()
  local t = effector.sequence()
  t.row("observ", "on", "observ on")
  effector.execute(t)
end, MI_24P)

when.trigger("takeoff", "copilot", function()
  local t = effector.sequence()
  t.row("missile_power", "on")
  t.row("cplr_distr", "on")
  t.row("sight_power", "on")
  t.row("scho_pwr_b1", "on")
  effector.execute(t)
end, MI_24P)

when.trigger("weapons-arm", "copilot", function()
  local t = effector.sequence()
  t.row("weapon_safety", "armed", "weapons armed")
  effector.execute(t)
end, MI_24P)

when.trigger("weapons-safe", "copilot", function()
  local t = effector.sequence()
  t.row("weapon_safety", "safe", "weapons safe")
  effector.execute(t)
end, MI_24P)

when.trigger("mission-start-in-air", "copilot", function()
  local t = effector.sequence()
  t.row("p_rwr_signal", "off")
  t.row("p_hide_stick_ui_helper", "off")
  t.row("p_sight_grid_brightness", "third")
  t.row("p_intercom_1", "on")
  t.row("p_intercom_2", "on")
  t.row("p_wpn_selector", "off")
  t.row("p_map_scale_selector", "up")
  t.row("p_iff_power", "on")
  effector.execute(t)
end, MI_24P)

when.trigger("mission-start", "copilot", function()
  local t = effector.sequence()
  t.row("p_hide_stick_ui_helper", "off")
  t.row("p_sight_grid_brightness", "third")
  effector.execute(t)
end, MI_24P)
