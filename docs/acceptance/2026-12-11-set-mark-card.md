# Set Mark — acceptance card

DCS World video game add-on (Mi-24P), single-player — nothing here touches real hardware.

**Branch to test: `main`.** DoD passed; this feature merges there automatically.

**Published card (use this one in flight):** https://claude.ai/artifact/LVHvtqiiRLW5TodSwfEigc —
same content as below, laid out for reading in a cockpit. This file is the source of truth; the
card is generated from it.

## What this checks

Five mark forms, all converging on one readback ("mark N") and one failure split ("say again" for
not understood, "unable, <why>" for understood-but-can't): the two legacy forms ("mark here" /
"mark target", now ported to Lua rules and fixed to share the one readback), "set mark from mark
N / waypoint N, bearing/heading B, distance D", and "set mark snail L L D-D-D". See
`plans/set-mark/plan.md` for the full design; `plans/set-mark/dod.md` for what was checked without
a flight.

## Restart required

Both services gained new rules/actions and a new wire field — **restart both** before testing:

- **body-layer**: new `config/rules/marks.lua`, `mark.*` action namespace.
- **audio-adapter**: new `distance`/`snail_digits` slot types, `TranscriptEvent.
  t_ptt_release_wall` now carried onto `GET /transcripts/poll`.

## Not testable this flight

- **The map-feature form** ("mark, village at 2 o'clock") — not built this pass, out of this
  plan's scope entirely (not a defect).
- **"from waypoint N"** parses but always answers "unable, no waypoints yet" — `[[BL-B143]]`,
  deferred by design, not a bug if you hear it.
- **Petrovich speaking a mark back as a snail reference** — not built; he only ever says "mark N".

## Test Cases

1. **Say "mark here"** (try the variants too: "mark this position", "remember this location",
   "mark current position"). **Expect:** "mark 1." each time. **Record:** did every wording
   produce the same readback with no retry needed?
2. **Select an attack-run target, then say "mark target".** **Expect:** "mark 2." **Record:**
   anything unexpected?
3. **Say "set mark from mark 1 bearing 045, distance 1 5 km".** **Expect:** "mark 3." at roughly
   **15 km** from mark 1 (not 1.5 km) along a 045° bearing. **Record:** does the resulting point
   on the chart look right for 15 km at that bearing?
4. **Say "set mark from mark 1 bearing 045, distance 1 point 5 kilometers".** **Expect:** "mark
   4." at roughly **1.5 km** from mark 1 — this is the case the digit-run-vs-decimal distinction
   exists to get right. **Record:** did it come out as 1.5 km, not 15 km?
5. **Say "set mark snail Charlie Uniform 5 dash 1 dash 6".** **Expect:** "mark 5." at the centre
   of that snail cell. **Record:** does it land where the chart's own snail grid puts "CU 5-1-6"?
6. **(Caucasus only) Cross-zone/cross-band probe.** Fly near the Kobuleti/Kutaisi area (the
   zone 37/38 boundary, ~42°E) and say a snail square you can read off the chart on the *other*
   side of that boundary from where you are. **Expect:** it resolves to the correct square, not
   "unable, not on this map." **Record:** which square, and did it resolve correctly?

## Edge Cases to Probe

- **"set mark from mark 99 bearing 045, distance 1 km"** (no such mark). **Expect:** "unable, no
  mark 99." — a number in the sentence, not a generic refusal.
- **"set mark from waypoint 1 bearing 045, distance 1 km"**. **Expect:** "unable, no waypoints
  yet." (known, not a defect).
- **"set mark snail Charlie Uniform 0 dash 1 dash 6"** (a "0" digit — never valid in this
  grammar). **Expect:** "say again," not "unable."
- **Garble the middle of any mark command on purpose.** **Expect:** "say again," never a wrong
  mark and never silence.
- **A wildly oversized distance** (if you can make Whisper mishear a huge digit run). **Expect:**
  "say again," not a mark far off the map.

## The one thing worth the most if you can get it

**How close was "mark here"'s position to where you actually released the talk key** — not where
the handler happened to run a moment later? This is the feature's whole reason for threading a
release timestamp through at all (U28); a fixture clock cannot tell us whether a few seconds of
real recognition latency at real flight speed puts the mark noticeably off the spot you meant.

## Pass Criteria

All five forms above produce the expected "mark N" readback and (where the mission-memory log can
confirm it) the expected position; the unable/say-again split matches the cases above; nothing
crashes, nothing silently no-ops, and the pre-existing flight-control commands this same rule
engine also serves still work normally.

## Bring back

- Anything that surprised you is worth more than anything on this list.
- Did any of the five wordings need a retry?
- "1 5 km" vs "1 point 5 km" — did both come out right, and how far off (if at all) does the
  resulting mark look on the chart?
- The release-timestamp question above, if you can judge it.
- Anything about the 26-letter phonetic alphabet (Alpha/Bravo/.../Zulu) under real engine/radio
  noise that felt different from the shorter word-sets you already know.
