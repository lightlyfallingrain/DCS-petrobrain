# RC-5 (Stages 1-4) — kneeboard sync: mission layers and drawings shared across devices — acceptance card

DCS World video game add-on (Mi-24P), single-player — nothing here touches real hardware.

**Branch to test: `main`.** This feature (RC-5 Stages 1-4, `raster-chart-viewer` only) is DoD-passed
and merges there automatically.

**Published card (use this one in flight/at the planning table):**
https://claude.ai/artifact/Mm2qBMz8DxyiPD6jwJr79H — same content as below, laid out
for reading on a tablet or a second screen. This file is the source of truth; the card is generated
from it.

## What this checks

Two devices (the planning table and the kneeboard tablet, or any two browsers/tabs) open the chart
viewer with the **same** `?mission=<key>` URL and now share that mission's chart layers and
drawings (freehand strokes, layer add/rename/delete/reorder/visibility) and HQ sheets, through the
server, on disk — with a small delay (poll every ~1.5 s). Every other tool (ruler, rose, harppi,
pan/zoom, the MGRS/Snail toggle) stays private to each device, unchanged. No `?mission=` (standalone
mode) is unchanged except that its own layers now persist in `localStorage` instead of
`sessionStorage` (so they survive closing the tab, not just a refresh).

## What is NOT built yet — do not spend flight time on this

- **The brief page's own side ([[MI-10]]) is not built.** There is no button on the pilot's brief
  page yet that opens the chart viewer pre-filled with the mission's key. For this card, you
  open the chart viewer directly and type `?mission=<key>` onto its URL by hand, on both devices —
  any 12 lowercase hex characters, the same string on both (e.g. `a1b2c3d4e5f6`). A real mission's
  own key is not required for this check.
- **No merge/conflict UI.** Two devices racing to mint the same new layer/stroke id at the same
  instant is accepted, not solved (last-writer-wins, documented in the plan) — not something to
  hunt for; normal sequential use (plan one at the table, then the other on the kneeboard) is the
  tested case.

## Restart required

`raster-chart-viewer`'s server gained new routes and a re-keyed sheet store this feature needs —
**restart it** before testing, even if it's already running from an earlier build.

## Setup

**1. Start the server (Windows DCS machine, from WSL bash) — UNVERIFIED here: this needs the
Windows DCS machine and a real DCS install, neither reachable from this development sandbox.**
Exactly as `raster-chart-viewer/README.md`'s "Stage 7" section and `run-scripts/run-chart-viewer.sh`
already specify — nothing new added by this feature:

```bash
cd /mnt/c/Users/<you>/DCS-petrobrain/raster-chart-viewer/src
../.venv-win/Scripts/python.exe -m raster_chart_viewer --dcs-install "F:\Games\DCS World"
```

**2. What this DoD pass verified instead, directly, since the Windows machine is not reachable
from here:** a throwaway server instance (synthetic fixtures, never the live server, never a real
DCS install) was started locally and driven exactly like two independent devices would — one HTTP
client renamed the mission's default layer and drew a stroke, a second HTTP client polled with a
stale revision and saw both the rename and the stroke, then drew its own stroke, and the first
client's next poll saw that too. All four assertions passed on a real run (not predicted):

```
OK: device B's poll (since=0) saw device A's layer+stroke at revision 2
OK: device B's poll at the current revision (2) got the small unchanged body
OK: device A's poll saw device B's own stroke too (both S1 and S2 on L1), revision 3
OK: an unseen mission key starts with one empty layer (no strokes), revision 0
```

This exercises the exact mechanism Stage 6 depends on (the `ops`/`layers` HTTP routes, the
revision-based poll, two independent writers on one mission key) end to end over real HTTP. What it
cannot exercise is the browser/UI side: whether the drawn stroke actually *renders* on the second
device's canvas, whether the poll loop is actually wired into the page's redraw, and the felt
delay — that needs two real browsers, which is the rest of this card.

**3. Open the chart viewer on device A** (the planning table):
```
http://<windows-box-lan-ip>:7801/?mission=a1b2c3d4e5f6
```
(any 12 lowercase hex characters after `?mission=` — this exact one works for this check.)

**4. Open the identical URL on device B** (the kneeboard tablet, or a second browser/tab):
```
http://<windows-box-lan-ip>:7801/?mission=a1b2c3d4e5f6
```

## Test cases

1. **On device A**, draw a freehand stroke on the default layer. **Expect**: within ~1.5-3 s, the
   same stroke appears on **device B**, in the same place, same colour.
2. **On device B**, draw a second stroke, on a new layer you add there. **Expect**: within ~1.5-3 s,
   device A shows the new layer (visible in its layer list) and the new stroke.
3. **On device A**, rename a layer. **Expect**: device B's layer list shows the new name within the
   same delay, without losing that layer's strokes.
4. **On device A**, undo your last stroke (the undo button/shortcut). **Expect**: the stroke
   disappears locally right away, and from device B within the poll delay too.
5. **HQ sheet, from a third machine (or WSL)**: `tools/send_test_sheet.py --mission a1b2c3d4e5f6
   --terrain <a terrain your server is configured with> --route points.json` against the running
   server. **Expect**: the sheet appears on **both** device A and device B (HQ sheets are now
   per-mission too, Stage 4).
6. **Close and reopen the chart viewer with no `?mission=` at all** (standalone mode) on either
   device. **Expect**: your own pre-existing standalone layers (if any) are still there, private,
   untouched by whatever was drawn in mission mode above.

## Edge cases to probe

- **Draw on device A while device B is mid-stroke of its own** (don't lift the pen/finger on B
  before A's stroke lands). **Expect**: B's own in-progress stroke is never interrupted or lost —
  the incoming snapshot defers until B's gesture finishes, then both strokes are present.
- **A genuinely new mission key** (one neither device has used before) on both devices at once.
  **Expect**: both start from the same single empty default layer, no error.

## The one thing worth more than the rest

**The felt delay and whether anything silently went missing.** Required Fix 1 (review round 1)
exists specifically to stop a device's own new stroke from silently vanishing when it races a
delete on a reused id — if a stroke you drew ever fails to show up anywhere, on either device, that
is the one thing to report in full detail (what you drew, on which device, what you saw happen on
each screen, roughly how long you waited).

## Bring back

- How long, by feel, from drawing something on one device to seeing it on the other?
- Did anything you drew ever not show up on the other device at all?
- Did switching between mission mode and standalone mode (with/without `?mission=`) ever mix up
  which layers you were looking at?
- Anything that surprised you is worth more than anything on this list.
