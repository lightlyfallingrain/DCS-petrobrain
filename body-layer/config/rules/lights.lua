-- The copilot's cabin flood light, by the light outside (BL-B184).
--
-- Mission start (ground or air start; user: "close enough" to cold start
-- only): white while it is not day. Every takeoff: red while it is not day.
-- Unknown light (no mission clock) switches nothing.

-- The Mi-24P's own switch: the rules run only when you fly the Mi-24P.
local MI_24P = { aircraft = { "Mi-24P" } }

local function not_day()
  local light = param.light()
  return light == "dusk" or light == "night"
end

local function cabin_light(value)
  local t = effector.sequence()
  t.row("o_cabin_light", value)
  effector.execute(t)
end

when.trigger("mission-start", "copilot", function()
  if not_day() then
    cabin_light("white")
  end
end, MI_24P)

when.trigger("takeoff", "copilot", function()
  if not_day() then
    cabin_light("red")
  end
end, MI_24P)
