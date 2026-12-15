## Security Deep Analysis: mi-b12-labels

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Mode 2, batch Stage 1 + amendments 1–4 · `955e3a3a..1134574b`. Non-agentic mode: performed by the
main loop that wrote the code (self-review). Changed-code diff read first, then a grep of added lines
for `eval|exec|subprocess|os.system|open(|pickle|innerHTML|.read()|urlopen` — no hits in this
batch.

### Dependency Status
No dependency change in either subproject. (A venv was created inside this worktree from
`raster-chart-viewer/CLAUDE.md`'s documented reinstall line to run its checks; not committed.)

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `sheets.py` `_parse_mark` polyline `fill` | new field on a LAN endpoint | Allowlist (`ALLOWED_FILLS`), never a caller colour/alpha string reaching the canvas; the closed-polyline check compares two already-list-validated JSON values (no exception path). Unknown value → `422`, nothing stored. Reload keeps a fill only if still allowlisted. | None |
| `hq-sheets.js` / `drawing.js` mark parsers | untrusted JSON from the viewer's own API / localStorage | `fill` checked against `HQ_FILLS`; an unknown one drops the mark. The canvas `fillStyle` is a page constant, never data. | None |
| `chart_route_sender._label` / `_tag` | `.miz`-derived text (callsigns, unit types) sent as text marks | Control characters stripped, clipped to the viewer's 40; drawn with canvas `fillText` (no HTML). The viewer re-validates. | None |
| `briefing_facts.FriendlyGround.callsign` / `unit_types` | new fields from the `.miz` | Strings from MI's own parsed mission, own-side crew-available groups only (no hidden/late-activation group reaches `BriefingFacts`). | None |
| `server.py` draw-allied counts | `shape_count` | Pure counting; no input reaches it beyond the marks MI built. | None |

No LAN-command findings by rule (user, 2026-11-28).

### Verdict
APPROVED

### Required Fixes (if any)
None.
