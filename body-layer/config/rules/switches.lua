-- Switch setup when the controls or the player's seat change hands.
--
-- Moved from config/sequences/mi-24p/controls-to-petrovich.md,
-- controls-to-player.md and seat-pilot.md (plans/lua-trigger-rules/plan.md
-- Stage 4, 2026-12-15). Same rows, same order, same step delays. Two
-- changes: the handlers run with Petrovich in either seat (role "any";
-- the tables ran only with you in the pilot seat), and seat-pilot
-- switches only when you fly -- with Petrovich flying, mode 1 or mode 2,
-- the stops and the damper are left as they are.

-- These are the Mi-24P's own switches (SAU, SPUU-52, pedal damper): the
-- rules run only when you fly the Mi-24P.
local MI_24P = { aircraft = { "Mi-24P" } }

-- SAU channel buttons are momentary: press, hold 0.5 s, release
-- (debug 2026-11-29, defect 4).
local function press(t, button)
  t.row(button, "on")
  t.wait(0.5)
  t.row(button, "off")
end

-- Petrovich takes the raw axes (enters mode 1, any path).
when.trigger("controls-to-petrovich", "any", function()
  local t = effector.sequence{ step_delay_s = 0 }
  -- H heading, K bank, T pitch, B altitude: all off while he flies mode 1
  -- (user, 2026-11-28: "on entering mode 1 ... SAU H, K, T OFF";
  -- B: "set off on take").
  for _, channel in ipairs({ "h", "k", "t", "b" }) do
    press(t, "p_sau_" .. channel .. "_channel_off")
  end
  -- Adjustable stops (SPUU-52) off while he flies: right-pedal cap
  -- -0.566 -> -0.678 (probe 2026-11-28; user chose option 2).
  t.row("p_spuu_power", "off")
  effector.execute(t)
end, MI_24P)

-- The controls come back to you, any cause.
when.trigger("controls-to-player", "any", function()
  local t = effector.sequence{ step_delay_s = 0 }
  -- H, K, T on for you on every handover; B (altitude) stays off.
  for _, channel in ipairs({ "h", "k", "t" }) do
    press(t, "p_sau_" .. channel .. "_channel_on")
  end
  -- Adjustable stops back on for you (user, 2026-11-28, option 2).
  t.row("p_spuu_power", "on")
  effector.execute(t)
end, MI_24P)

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
