### Performance Review

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Batch: MI-10 (plan Stage 5) · `4a2b541d..9eb81287` on `feature/mi10-kneeboard-sync`.
Performed by the main loop in the Performance Reviewer role (non-agentic session) on code it wrote:
self-review, mitigated by measuring rather than reasoning.

**Paths, by frequency.** Per poll (every 1.5 s, per open brief page, two documents):
`GET .../edits/brief|nav?since=` → `load_edits` (lock, read file, `json.loads`). Per pause in
typing (0.4 s after the last keystroke) or per nav recompute: `PUT` → `save_brief_section` /
`save_edits` (lock, read, rewrite whole file atomically). Client per poll answer: `decideSnapshot`;
only when the revision changed, `mergeBriefSnapshot` (`JSON.stringify` per section) and one section
redraw.

**Measured** (`ReadingStore` directly, M-series Mac, 200 runs each; can-fail probe asserted first:
an empty store must return `(0, None)` and the filled one revision 1, both checked before timing):

| document | size | read (per poll) | write |
|---|---|---|---|
| brief, typical: 5 text sections × 500 chars + 3 tables × 20 rows | 9 007 B | 0.054 ms | 0.32 ms |
| nav, typical: 12 waypoints + 13 recomputed rows | 3 725 B | 0.044 ms | — |
| brief, worst the bounds allow: 64 sections × 60 000 chars | 3.8 MB | 4.2 ms | 12.7 ms |

Load: two devices × two documents / 1.5 s ≈ 2.7 reads/s → ~0.15 ms/s of service time typical.

### Findings

#### Poll reads the whole file even when nothing changed
- **Location:** `ReadingStore.load_edits` via `_handle_get_edits` — the `since == revision` answer
  is small on the wire, but the file is still read and parsed to learn the revision.
- **Risk:** none at real sizes (0.05 ms). At the bounds' worst case (3.8 MB, not reachable by
  typing a brief) ≈ 11 ms/s of one core, and 3.8 MB to each device per change. Same O(document)
  shape RC-B14 fixed on RC's write path, but here at 1/400 of the size.
- **Action:** MONITOR
- **Mitigation (if ever needed):** keep `(revision, mtime)` per key in memory and answer an
  unchanged poll without reading the file.

#### Each section write rewrites the whole brief document
- **Location:** `save_brief_section`.
- **Risk:** 0.3 ms per write at typical size, one write per pause in typing. Not a risk.
- **Action:** MONITOR

#### Polling continues while the tab is hidden
- **Location:** `pollEdits` (`setInterval`, no `visibilitychange` gate).
- **Risk:** a tablet with the brief open in a background tab keeps making two small LAN requests
  every 1.5 s. Same as RC's chart-viewer poll; trivial bandwidth, slight battery cost.
- **Action:** LATER — if the user notices battery drain, pause both pages' polls while hidden.

### Verdict
APPROVED — MONITOR
