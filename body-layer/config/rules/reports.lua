-- A busy channel defers the whole query. In that case the scheduler will
-- render it from current belief when the channel becomes available.
local function answer(result)
  if result.text then say(result.text) end
end

when.speech("report_all", {
  "report", "report contacts", "what do you see", "describe", "describe contacts"
}, "always", function()
  answer(report.contacts())
end)

when.speech("report", {
  "report <filters:report_filters>", "describe <filters:report_filters>"
}, "always", function(s)
  answer(report.contacts(s.descriptor, s.clock, s.sector, s.relative, s.band))
end)

when.speech("report_bearing_deg", "report bearing <bearing_degrees:bearing>", "always", function(s)
  if type(s.bearing_degrees) ~= "number" then
    say("say again -- no bearing heard")
    return
  end
  answer(report.bearing(s.bearing_degrees))
end)
