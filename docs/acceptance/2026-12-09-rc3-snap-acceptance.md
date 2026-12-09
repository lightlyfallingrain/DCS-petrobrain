> **Not needed:** the user live-tested the snap stage and approved it before this card was written (*"approved"*, 2026-12-09; recorded in `plans/rc3-chart-measuring/snap-spec.md`). Kept for reference only.

# RC-3 snap-to-ruler-edge — live acceptance

Video game add-on context: `raster-chart-viewer` is a single-user LAN web page showing DCS
World's own chart tiles; this is a drawing-aid test, not a flight or anything touching real
hardware.

**Branch: `main`, after this merge.** DoD passed all mechanical checks for the snap-to-ruler-edge
stage (`plans/rc3-chart-measuring/snap-spec.md`) at tip `d98770ce`; the main loop merges it to
`main` right after this report. No checkout needed beyond pulling `main` on the Windows box once
merged.

## Why this card exists

The DoD pass found that the "approved" quote on record for this plan (*"ruler approved. perf,
sec, merge. then drawing a line with the ruler."*, 2026-12-09) is about the **ruler**, said
*before* the snap feature was built — it is an instruction to build the snap feature next, not a
report that it was tested. Reviewer, Performance Reviewer and Security all read the code and
approved it; none of the three flew it in a browser. The snap-to-ruler-edge interaction itself has
**not yet been confirmed live**. Everything below can be checked from any device on the LAN — a
browser is enough, no DCS session required.

## Setup

**UNVERIFIED — needs the Windows DCS box.** Could not be run from this session (no Windows/DCS
access here); commands are copied verbatim from `raster-chart-viewer/README.md` and
`raster-chart-viewer/ROADMAP/RC-3.md`, not invented.

```
cd /mnt/c/Users/<you>/DCS-petrobrain/raster-chart-viewer/src
../.venv-win/Scripts/python.exe -m raster_chart_viewer --dcs-install "F:\Games\DCS World"
```

Then open `http://<windows-box-lan-ip>:7801/` from any device on the LAN. Pick a terrain, 32m or
64m tier. Add at least one ruler from the toolbar.

## What is not testable here

Two items already carried on `raster-chart-viewer/ROADMAP/RC-3.md` as `#needs-flight` from the
ruler stage — checking the ruler's scale against ≥100 km of printed MGRS grid, and the 32m/64m
tier-gating reappear check — are **not** part of this card. This card is scoped to the
snap-to-ruler-edge behaviour only.

## Test cases

1. **Draw near the ticked edge** — start a marker stroke within about half the ruler's width of
   its *ticked* long edge, between the ruler's ends. *Expect:* the stroke snaps and runs as a
   straight line exactly along that edge, not following your hand.
2. **Draw near the plain edge** — start a stroke the same distance from the ruler's *other* long
   edge (no ticks). *Expect:* it does **not** snap — ordinary freehand drawing.
3. **Leave by distance** — while snapped, drag the pointer more than about one ruler-width away
   from the edge. *Expect:* the stroke switches to freehand from exactly that point, with no gap
   or jump back to where the snap left off.
4. **Leave by running off the end** — while snapped, drag past either end of the ruler.
   *Expect:* same as above — freehand from that point, no snapping back.
5. **No re-snapping mid-stroke** — after leaving the edge (by either method above), drag back
   close to the same edge within the same stroke. *Expect:* it stays freehand — snapping only
   happens at the start of a stroke.
6. **Two rulers close together** — place two rulers near each other and start a stroke closer to
   one's ticked edge than the other's. *Expect:* it snaps to the nearer one.
7. **Touch or pen** — repeat case 1 with one finger or a pen instead of the mouse. *Expect:* same
   snap behaviour.
8. **Ruler still drags and rotates normally** — with the **hand** tool selected (right-click, or
   the hand button), drag a ruler's body and rotate it by an end handle. *Expect:* unchanged from
   the ruler stage — moves/rotates exactly as before, snapping plays no part.
9. **Freehand elsewhere is unaffected** — draw a stroke far from every ruler. *Expect:* ordinary
   RC-2 freehand drawing, unchanged.

## Edge cases to probe

- **Start a stroke exactly at a ruler's end**, right at the snap-distance boundary. *Correct
  behaviour:* either cleanly snaps (projection lands within the ruler's span) or cleanly doesn't —
  not a stroke that jitters or jumps.
- **Snap, then immediately release** without moving. *Correct behaviour:* a short straight segment
  at the start point's own projection onto the edge, not a zero-length or missing stroke.
- **A very short, fast drag** that crosses from "within the snap band" to "past the leave distance"
  in one motion (e.g. a quick flick). *Correct behaviour:* still reads as leaving to freehand from
  the last point tested — no stuck-snapped state.

## The prize

**Case 3 and case 5 together** — does leaving the edge, and *staying* left (no accidental
re-snap), feel natural with your own hand speed? The snap/leave distances
(`SNAP_DISTANCE_WIDTH_FRACTION = 0.5`, `LEAVE_DISTANCE_WIDTH_FRACTION = 1`) are first cuts the
plan always expected to tune live — this is the measurement that would drive a retune.

## Bring back

- Does the snap distance (half the ruler's width) feel right, or does it grab too early/late?
- Does the leave distance (one ruler width) feel right, or does the stroke cling to the edge too
  long, or let go too easily?
- Anything that surprised you is worth more than anything on this list.
