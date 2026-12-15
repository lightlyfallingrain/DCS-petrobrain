### Performance Review

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Batch: Stage 1 + amendments 1–4 · `955e3a3a..1134574b`. Non-agentic mode: performed by the main
loop that wrote the code (self-review, from the diff on disk).

### Findings

#### MI mark building — per button press
- **Location:** `chart_route_sender.rows_to_marks`, `allied_flight_marks`, `allied_ground_marks`,
  `_tag`, `ground_label`.
- **Risk:** none. Per press, O(waypoints + flights + groups), a handful of small dicts each; a
  ground label walks its group's units once.
- **Action:** none.

#### Viewer mark parsing — per publish
- **Location:** `sheets._parse_mark` (polyline `fill` check: one membership test and one list
  comparison).
- **Risk:** none. Budget per sheet grows from 1–2 marks per item to 5 per tagged flight or group
  (route/circle + leader + box + 1–2 texts); a tag's lines add 2 + 5 points. Against the viewer's
  caps (500 marks, 5000 points per sheet) that is ~100 tagged items — far above a real mission's
  listed allied flights/groups (single digits to low tens in the three stored missions).
- **Action:** none.

#### Viewer painting — per redraw
- **Location:** `drawing.js paintHqMarks`: one `closePath` + `fill()` per backdrop box.
- **Risk:** a canvas rectangle fill per tag per frame; tens of tags at most. Negligible next to the
  chart tiles the page already composites.
- **Action:** MONITOR only if a mission ever lists hundreds of allied items.

### Verdict
APPROVED
