-- Fence in / fence out: the pilot's call on crossing into and out of the
-- hostile area. User direction, 2026-12-05: "On "fence in" run a fence_in
-- rule. On "fence out" run a fence_out rule. Leave the rules as stubs, I/we
-- will fill them up later."
--
-- Stubs: each only reads the call back, so the pilot hears it was
-- understood. The actions (switches, lights, weapons readiness, whatever
-- the fence checks become) are added to these handlers later.
--
-- Category "always": the call is valid whoever has the controls and on the
-- ground too; whatever an action needs, it checks itself.

when.speech("fence_in", "fence in", "always",
  function(s)
    say("Fence in.")
  end)

when.speech("fence_out", "fence out", "always",
  function(s)
    say("Fence out.")
  end)
