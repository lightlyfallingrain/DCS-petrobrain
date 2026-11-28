---
name: ledger-script-multi-section-plan-gap
description: accepted-items-ledger.sh only reaches the first "Decisions Requiring User Input" section in a plan.md that has several (one per amendment) -- it silently stops, does not error on the later U<n> ids
metadata:
  type: project
---

`plans/flight-lift-vector/plan.md` is ~4,500 lines with seven separate `## <name> amendment`
sections, each carrying its own "### Decisions Requiring User Input" block and its own `U<n>`
numbering continuing from the previous section (U1-U8 in the first block, ... U23-U28 in the
low-speed-yaw/floor-protection blocks near the end). Running
`.claude/scripts/accepted-items-ledger.sh plans/flight-lift-vector` only reports on U1-U8 -- it
reads the first "Decisions Requiring User Input" header it finds and never revisits the later
ones. No error or warning that later sections exist; it just exits 1 having said nothing about
U23-U28.

**Why this matters:** the ledger is supposed to be the mechanical floor that stops a U<n> from
surviving unbuilt across review passes (the whole point, per the BR-2/U4 retro this script exists
to answer). On a plan file shaped like this one -- long-running, amended repeatedly, numbering
continuing rather than restarting -- the mechanical check silently covers only a fraction of the
accepted items. A Reviewer who runs the script and sees no output for a late-numbered U<n> group
could wrongly read that as "nothing to check" rather than "the script didn't get there."

**How to apply:** on any plan file with more than one "## ... amendment" section (grep `^## ` in
plan.md -- more than one hit means this applies), do not trust the ledger's silence about later
U<n> ids. Read each later "Decisions Requiring User Input" section by hand and verify every U<n>
in it is named in the implementation log(s) as built or deferred, the same discipline
`reviewer.md`'s own worked example (BR-2/U4) describes for a plan with no ids at all. Flag in the
review that this was done by hand and why (the ledger's own coverage gap), the same posture as a
no-ID plan.

This may be worth fixing in the script itself (loop over every "Decisions Requiring User Input"
header, not just the first) -- flagging here rather than silently working around it every time.
