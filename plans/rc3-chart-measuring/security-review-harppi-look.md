## Security Deep Analysis: rc3-chart-measuring — harppi look pass (U33 pen-colour keys, H17/H20/H24 shape/hit-test rework)

Batch: all commits on `feature/rc3-harppi-look`, commit range `32369444..a0af8ed2`. Context: a
hobby DCS World video game add-on; `raster-chart-viewer` is a single-user, LAN-only web page served
by a stdlib Python HTTP server, viewed over a chart image — nothing here touches real-world
systems. Threat model per root `CLAUDE.md`: (1) malicious dependency code, (2) an infected LAN host
port-scanning. A LAN peer sending a well-formed request is not a threat under this project's
standing rule.

### Dependency Status

No dependency change. `git diff 32369444...a0af8ed2 -- '*/package.json' '*/pyproject.toml'
'*/requirements*.txt'` is empty — confirmed directly.

### Server-side change

None. `git diff 32369444...a0af8ed2 -- raster-chart-viewer/src/` is empty — confirmed directly.
Every changed/added file is browser JS (`drawing.js`, `harppi.js`, `chart-tools.js`), `index.html`
wiring, the static `tools-config.json` content/doc comment, and test files. No new route, listener,
or static-file type — `tools-config.json` is served through the same already-reviewed generic
static-file path, unchanged here.

### New surfaces reviewed

The one genuinely new surface this batch adds is the `keys` object in `tools-config.json` and the
keyboard path it feeds (U33); the rest of the diff (H17 pen-compass look, H20/H24 hit-test/band
rework in `harppi.js`, the Shift-drag `zone` plumbing in `chart-tools.js`) is pure client-side
canvas geometry/hit-testing with no new input, storage, or network surface — out of this role's
scope (player-experience correctness, Reviewer's job) and not re-analysed here beyond confirming
that.

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `drawing.js` `colorKeysFromConfig` (new, ~L399-442) | Parses `tools-config.json`'s new `keys` object into a key→colour map | Same validated/fallback posture as `rulerSpecFromConfig`/`harppiSpecFromConfig` (prior reviews): rejects a non-object/array `keys`, rejects any colour name not in `ALLOWED_COLORS` (`["red","blue","black"]`), rejects a key that isn't exactly one printable non-space character, rejects two colours sharing a key — any violation falls back to `DEFAULT_COLOR_KEYS` with a logged reason, never throws into the fetch chain. Output is a small fixed-size object (≤3 entries); no loop bound derived from untrusted size. | None |
| `drawing.js` `onKeyDown`, new branch (~L720-730) | `e.key` (native `KeyboardEvent`, local keyboard) looked up in `colorKeyMap`; on a hit calls `setMode(keyColor)` | `keyColor` can only be a value already validated against `ALLOWED_COLORS` by `colorKeysFromConfig` above (`toMap` only ever stores the vetted colour name as the map value) — so this is not a path by which arbitrary config/attacker text reaches `setMode`/`state.mode`/`onModeChange`. Gated on no modifier held, not mid-stroke, and `!isTypingTarget(document.activeElement)`. `e.key` is the user's own local keyboard event, outside this role's storage/DOM/prototype checks by the same reasoning already on record for other native event fields (prior reviews, e.g. `e.shiftKey`/`e.metaKey`). | None |
| `drawing.js` `isTypingTarget`, `<select>` removed from the typing-target list (~L703) | Changes which focused elements suppress the pen-key/Space-pan/undo shortcuts | Behavioural-only: the keys that fire are the same already-reviewed `setMode`/`undoLastStroke` calls, now reachable while a `<select>` has focus instead of only while nothing does. No new code path into storage, the DOM, or the network. (The underlying “should the terrain picker keep eating keystrokes” question is a UX/correctness call, not a security one.) | None |
| `index.html` `onModeChange` callback, `terrainSelect.blur()` (~L200-205, L463) | New `(mode) => chartTools.redraw()` hook on colour-mode change; `blur()` called from a `change` listener | `redraw()` is the existing canvas repaint, already-reviewed; `mode` here is always a vetted colour or `"hand"`, same reasoning as above. `blur()` on the select itself is a standard, side-effect-free DOM call with no argument from untrusted data. | None |
| `tools-config.json` new `"keys"` block + doc comment | Static local config file, same served path as `rulers`/`harppis` | Confirms this role's standing finding that this file is not LAN-writable (no endpoint exists to modify it) — unchanged by this batch. | None |

### What was checked and found not applicable

- **Resource exhaustion / unbounded loop from `keys`**: the object has at most 3 entries
  (`ALLOWED_COLORS.length`); any extra/unknown key name fails validation before it can be stored,
  so there is no size-derived loop bound to overflow.
- **Injection via colour string**: `keyColor` values reaching `setMode` are drawn exclusively from
  `ALLOWED_COLORS`-checked entries, never from the raw `keys` object's key names or values passed
  through unchecked — confirmed by reading `toMap` and the validation loop above it.
- **Global keydown listener widening attack surface**: `onKeyDown` is `window`-scoped already
  (pre-existing, for Cmd/Ctrl-Z and Space-pan); this batch adds one more gated branch to the same
  listener, not a new listener or new reachability from off-page input — a LAN peer cannot inject a
  `KeyboardEvent` into this page.
- **New dependency / supply-chain surface**: none — confirmed above, no manifest touched.

### Passed to Reviewer

- `isTypingTarget` dropping `<select>` from its typing-target check changes keyboard-shortcut
  behaviour while the terrain picker has focus (U33 fix for "nothing happens on 1,2,3 keypress");
  whether this is the right fix for every focusable control on the page (not just the one `<select>`
  encountered) is a correctness/UX question for Reviewer, not a security one. No verdict given here.
- The H17/H20/H24 geometry rework in `harppi.js` (pen-compass shape, zone-based hit-testing, the
  scale band) is new trigonometry over local pointer/config input; a quick read shows the same
  finite-input-guard discipline as the already-approved H15/H16/H21 geometry (prior review), but a
  full correctness pass on hit-test boundaries/zone assignment is Reviewer's, not this role's.

### Verdict

APPROVED

### Required Fixes

None.

### Findings filed

No finding in this report crossed the bar for a backlog item — every row above resolved to "no
action required." Nothing filed to any `ROADMAP/` backlog as a result of this pass.
