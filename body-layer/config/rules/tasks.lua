-- Ending standing modes: every task, scans only, or watches only. The
-- readback names what was cancelled, or that nothing was running.

local function speak(result)
  for i = 1, result.count do say(result[tostring(i)]) end
end

when.speech("cancel_task", {"cancel task", "cancel all", "cancel everything", "cancel"}, "always", function()
  speak(task.cancel_task())
end)

when.speech("cancel_scan", {"cancel scan", "stop scan", "stop scanning"}, "always", function()
  speak(task.cancel_scan())
end)

when.speech("cancel_watch", {
  "cancel watch", "stop watch", "stop watching", "cancel follow", "stop following"
}, "always", function()
  speak(task.cancel_watch())
end)
