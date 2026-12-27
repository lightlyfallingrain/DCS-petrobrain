local function speak(result)
  for i = 1, result.count do say(result[tostring(i)]) end
end

local function text(value)
  if type(value) == "string" then return value end
end

local function integer(value)
  if math.type(value) == "integer" then return value end
end

local function flag(value)
  if value == nil or value == false or value == 0 or value == "" then return 0 end
  return 1
end

when.speech("watch_nearest", {"watch nearest", "follow nearest"}, "always", function()
  speak(target.watch_nearest())
end)

when.speech("watch_nearest_air_defence", {
  "watch nearest air defence", "watch nearest air defense",
  "follow nearest air defence", "follow nearest air defense"
}, "always", function()
  speak(target.watch_nearest_air_defence())
end)

when.speech("follow", {"follow", "follow <filters:follow_filters>", "watch <filters:watch_filters>"},
  "always", function(s)
  speak(target.follow(text(s.descriptor), integer(s.clock), integer(s.range_km), flag(s.referent)))
end)

when.speech("select_target", {
  "select target <filters:target_filters>", "set target <filters:target_filters>",
  "target <filters:target_filters>", "target boresight", "set target boresight",
  "select target boresight"
}, "always", function(s)
  speak(target.select_target(text(s.descriptor), integer(s.clock), text(s.sector), text(s.relative),
    text(s.band), flag(s.referent), flag(s.boresight), integer(s.range_km), integer(s.mark),
    text(s.mark_sector), text(s.unheard)))
end)

when.speech("choose_group", "group <option:group_option>", "always", function(s)
  speak(target.choose_group(s.option))
end)

when.speech("set_identification", "set <filters:identification_filters>", "always", function(s)
  speak(target.set_identification(text(s.identification), text(s.descriptor),
    integer(s.clock), flag(s.referent)))
end)

when.speech("drop_target", "drop target", "always", function()
  speak(target.drop_target())
end)

when.speech("step", "step <filters:step_filters>", "always", function(s)
  speak(target.step(text(s.direction), integer(s.count)))
end)

when.speech("engage", {
  "engage", "engage target", "engage <filters:engage_filters>", "engage boresight",
  "engage boresight [with] <weapon:guns|rockets|missiles>"
}, "always", function(s)
  speak(target.engage(text(s.descriptor), integer(s.clock), text(s.sector), text(s.relative),
    text(s.band), flag(s.referent), flag(s.boresight), text(s.weapon)))
end)

when.speech("disengage", {"disengage", "stop attack", "abort"}, "always", function()
  speak(target.disengage())
end)

-- "where is target", or "where is it/that [<descriptor>] [<clock>]".
-- The answer is spoken later, once the poll loop has the run state.
when.speech("where_is_it", {
  "where is target", "where is <filters:referent_filters>"
}, "always", function(s)
  speak(target.where_is_it(text(s.descriptor), integer(s.clock), flag(s.referent)))
end)

when.speech("share_wingman_contact", {
  "send target data", "transmit target data", "send target data <filters:target_filters>"
}, "always", function(s)
  speak(target.share_wingman_contact(text(s.descriptor), integer(s.clock), text(s.sector),
    text(s.relative), text(s.band), s.referent and flag(s.referent) or nil, integer(s.range_km),
    integer(s.mark), text(s.mark_sector), text(s.unheard)))
end)
