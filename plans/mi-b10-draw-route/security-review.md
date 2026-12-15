## Security Deep Analysis: mi-b10-draw-route

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Mode 2, batch Stage 1 · `b18b9222..472dd852`. Non-agentic mode: performed by the main loop that
wrote the code (self-review). Method: changed-code diff read first, then a pattern grep over the
added lines (`eval|exec|subprocess|os.system|open(|pickle|innerHTML|.read()|urlopen`).

### Dependency Status
No dependency change (stdlib `urllib`, `json`, `math` only).

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `server.py` `POST /missions/{key}/draw-route` | new endpoint on the existing MI listener | No new socket. Body read through the existing `_read_body` (Content-Length validated and capped), key checked by `is_valid_key` (64 hex) before any use, JSON parse and row cap shared with Send. A LAN peer spamming it creates viewer sheets — a "LAN command", not a threat (user, 2026-11-28); the viewer's own caps (10 drafts, 50 published → 429) bound it anyway. | None |
| `chart_route_sender.py` URL building | path from data | Short key is a 12-hex slice of a validated key; `sheet_id` comes from the viewer's reply and is `quote(..., safe='')`d, so a hostile reply cannot add path segments or a query. Base URL is operator config (`--chart-viewer-url`). | None |
| `chart_route_sender.py` `_exchange` / `_refusal_text` | `response.read()` / `exc.read()` unbounded | A process at the viewer's address (infected LAN host taking the IP) could answer with a very large body and grow MI's memory for that one request thread. Same unbounded pattern as the existing `waypoint_sender._exchange` and `WorldModelClient`. Needs the attacker to impersonate the configured peer; impact is one MI handler's memory. Low probability, low impact. | Low risk — accepted by the user, (A), 2026-12-15 |
| `chart_route_sender.py` reply parse | `json.loads` of viewer reply | Only `sheet_id` is used, type-checked as a non-empty `str`; NaN/∞ in the reply are never read as numbers. | None |
| `chart_route_sender.py` request body | `json.dumps(allow_nan=False)` | Non-finite positions refused before send (`math.isfinite`), with tests; `allow_nan=False` as a second net. | None |
| `index.html` `postNavPlan` | viewer error text shown on page | Shown through `showError` → `textContent`, not `innerHTML`: no script injection from a hostile viewer reply. | None |
| `chart_route_sender.py` timeouts | 3 s per socket operation | A slow-drip peer can hold one `ThreadingHTTPServer` thread longer than 3 s in total; other requests are served on their own threads. Same posture as Send. | None |

Low-risk finding, presented to the user:

```
Risk: unbounded read of the chart viewer's reply body (chart_route_sender._exchange, _refusal_text)
Probability: low (attacker must take over the configured viewer's LAN address)
Impact: low (memory of one MI request thread; no code execution, no file access)
Options:
  (A) Ignore — document acceptance (consistent with waypoint_sender and WorldModelClient)
  (B) Backlog — cap reply reads across all of MI's HTTP clients in one pass
  (C) Fix in this feature — cap reads in chart_route_sender only (a few lines + test)
  (D) Stop
Recommendation: (A) or (B); (C) would leave MI's three clients inconsistent.
```

### Verdict
APPROVED. Low-risk finding: **user chose (A) accept, 2026-12-15** — consistent with `waypoint_sender` and `WorldModelClient`.

### Required Fixes (if any)
None.
