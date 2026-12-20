when.speech("scan_ahead", "scan ahead", "always", function()
  scan.relative("ahead")
  say("Scanning ahead.")
end)

when.speech("scan_left", "scan left", "always", function()
  scan.relative("left")
  say("Scanning left.")
end)

when.speech("scan_right", "scan right", "always", function()
  scan.relative("right")
  say("Scanning right.")
end)

when.speech("scan_full", {"scan full", "full scan", "scan all around"}, "always", function()
  scan.relative("full")
  say("Scanning full arc.")
end)
