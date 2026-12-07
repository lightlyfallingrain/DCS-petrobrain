-- The mission-briefing walk-through command -- plans/bl15-mission-start/
-- plan-stage2.md, U6: "Petrovich, briefing" always answers "unable" until
-- the walk-through itself exists. Category "always": this is a query, not
-- a flight-control action, so it has no has-controls/on-ground precondition
-- of its own, true whether or not a reading currently exists for this
-- mission.
when.speech("briefing", "[do] [ready for] briefing", "always",
  function(s)
    say(unable("NO_BRIEFING_YET"))
  end)
