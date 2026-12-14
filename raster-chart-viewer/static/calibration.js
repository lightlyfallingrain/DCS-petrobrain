"use strict";

// Paper-sheet calibration overlay (plan `plans/hq-chart-layers/plan.md`, "Stage 2, revised
// (U10/U11)", Stage 2.2/2.3). Video game add-on context -- this draws the measured sheet map of
// DCS World's own RasterCharts in the browser, and lets the user correct it by tapping; nothing
// here touches real hardware.
//
// The "Calibrate" toggle shows the paper-sheet borders the offline tool (`tools/fit_chart.py
// calibrate`) measured and pushed to the server, plus a small marker at every predicted graticule
// crossing; "lines" adds every other whole-degree graticule edge. While Calibrate is on *and*
// drawing.js reports hand mode (`isHandMode`), a tap -- not a drag, which still pans -- on a
// visible segment toggles its seam override (auto -> seam -> not_seam -> auto).
//
// Crossing-dot rework (user feedback 2026-12-11: a tap on a dot carries no position information,
// measured at 1-12 px of tap noise in no common direction): a tap on a predicted crossing dot
// never itself records a position. It only flags the dot off (recoloured, nothing sent); the next
// tap anywhere -- hit or not, including a seam line underneath, which this takes precedence over
// -- places the real crossing there (`POST .../clicks` `anchor`) and clears the flag. Tapping the
// flagged dot itself again places its crossing right there (for one printed under its dot); Esc
// cancels a flag. A dot with an `anchor` click already on record
// (any kind labelling that lat/lon, in fact) draws in a third, "corrected" colour with its placed
// marker and a thin line back to the prediction -- derived each poll from the clicks list, so it
// survives a reload and an Undo removing it. "Reset dots" (`DELETE .../clicks/<id>`, once per
// `anchor` click; no bulk route) clears every placed crossing but leaves seam toggles alone.
// `POST`/`DELETE .../clicks` is still "Undo"'s own route, and undoes the most recent click this
// page itself made. Neither this file nor the store fits anything from a click -- that is Stage
// 2.4's job; this stage only has to make the click land correctly.
//
// Two layers, the same split as hq-sheets.js:
//   - a pure core (`parseResults`, `segmentStyle`, `sheetStyle`, `projectPath`, `isUpdating`,
//     `hitTest`, `isTap`, `nextOverride`, `crossingClickFor`, `crossingVisual`, `decideTap`,
//     `anchorClickIds`) with no DOM, exported for `node --test`. It holds no fitting logic and no
//     lat/lon maths; every label comes from the server.
//   - DOM wiring (`createController`): its own `#calib-overlay` canvas, projected with
//     `imageToViewerElementCoordinates` as drawing.js does (image coordinates are chart px on the
//     32m tier, pixel i spanning [i, i+1), the same convention the tool measures in), and a 3 s poll
//     of `GET /api/v1/calibration/<terrain>/<tier>` while the overlay is on. Tap capture rides
//     OpenSeadragon's own `canvas-press`/`canvas-drag`/`canvas-release` events (the same ones
//     drawing.js listens to), never a raw DOM pointer listener -- that is how a press already
//     claimed by a chart tool (chart-tools.js's capture-phase `stopPropagation`) or by a pen
//     stroke (drawing.js's own handler on the same events) never also reaches this module.
(function () {
  "use strict";

  var EDGE_STATES = ["seam", "not_seam", "unsure", "no_data"];
  var VERDICTS = ["good", "needs_click", "bad", "no_data"];
  var REQUEST_KINDS = ["seed", "anchor", "check"];

  // Magenta for a seam (plan, "Drawn on the chart"); grey for the other degree edges.
  var SEAM_COLOR = "rgba(230, 0, 200, 0.9)";
  var LINE_COLOR = "rgba(90, 90, 90, 0.8)";
  // Screen px, not chart px: the borders stay readable at every zoom.
  var SEAM_WIDTH_PX = 4;
  var LINE_WIDTH_PX = 1.5;
  var UNSURE_DASH = [10, 7];
  // An edge drawn from the predictor rather than a measured line.
  var PREDICTED_DASH = [2, 5];
  // Sheet tints by verdict; a sheet with no verdict yet (Stage 2.2) is not filled.
  var VERDICT_FILLS = {
    good: "rgba(40, 170, 60, 0.18)",
    needs_click: "rgba(240, 160, 0, 0.22)",
    bad: "rgba(220, 30, 30, 0.22)"
  };
  // Amber dot at every predicted crossing (plan "What the user clicks": the crossing's lat/lon
  // label is prefilled from the nearest predicted crossing) -- distinct from the magenta seams and
  // the verdict fills, so it reads as "a tap target" rather than part of the measured sheet map.
  var CROSSING_MARKER_COLOR = "rgba(255, 200, 0, 0.9)";
  var CROSSING_MARKER_RADIUS_PX = 4;
  // Crossing-dot rework: three more colours, each told apart from amber and from each other --
  // a flagged dot is a red ring (no fill, so it never reads as "placed"); a corrected dot (one
  // with an anchor click on record) fills green; its placed marker is a cyan cross, joined to the
  // prediction by a thin line in the same cyan.
  var FLAGGED_RING_COLOR = "rgba(220, 30, 30, 0.95)";
  var FLAGGED_RING_RADIUS_PX = CROSSING_MARKER_RADIUS_PX + 3;
  var CORRECTED_DOT_COLOR = "rgba(20, 190, 110, 0.95)";
  var PLACED_MARKER_COLOR = "rgba(0, 220, 220, 0.95)";
  var PLACED_CONNECTOR_COLOR = "rgba(0, 220, 220, 0.55)";
  var PLACED_MARKER_RADIUS_PX = CROSSING_MARKER_RADIUS_PX + 1;

  // Stage 2.4: a requested click's own ring, on top of whatever the crossing dot underneath is
  // already drawing -- a distinct colour from the flagged/corrected states above, so "the fit
  // wants this one clicked" reads apart from "you flagged this one yourself".
  var REQUESTED_RING_COLOR = "rgba(0, 120, 255, 0.95)";
  var REQUESTED_RING_RADIUS_PX = CROSSING_MARKER_RADIUS_PX + 6;
  var REQUESTED_RING_DASH = [4, 3];
  var REQUESTED_LABEL_OFFSET_PX = REQUESTED_RING_RADIUS_PX + 6;

  // Click kinds that label a whole-degree lat/lon crossing rather than an edge
  // (calibration.py's own `_CROSSING_CLICK_KINDS`) -- what "a dot that has an anchor click on
  // record" (crossing-dot rework point 4) looks for among the stored clicks. `navaid` (Stage
  // 2.5, U20 adaptation) is deliberately *not* one of these: a navaid is almost never exactly on
  // a whole-degree crossing, so it is identified by `navaid_id`, parsed separately below.
  var CROSSING_CLICK_KINDS = ["seed", "anchor", "check"];
  var ALL_CLICK_KINDS = ["seed", "anchor", "check", "seam_toggle", "navaid"];

  // Stage 2.5 (U15): the navaid gate's own search ring -- dashed until answered, filled once a
  // `navaid` click names this ring's own id. Distinct colours from the crossing-dot/seam palette
  // above so the gate reads as its own thing, not another kind of crossing.
  var NAVAID_RING_COLOR = "rgba(0, 170, 255, 0.9)";
  var NAVAID_RING_ANSWERED_COLOR = "rgba(20, 190, 110, 0.95)";
  var NAVAID_RING_DASH = [6, 4];
  var NAVAID_TAP_MARKER_COLOR = "rgba(0, 220, 220, 0.95)";
  var NAVAID_TAP_MARKER_RADIUS_PX = 5;
  var NAVAID_LABEL_OFFSET_PX = 10;

  // Stage 2.3: a press that moves more than this many screen px before release is a drag (still
  // pans), not a tap -- same slop convention as the page's own middle-click detection
  // (index.html's MIDDLE_CLICK_SLOP_PX).
  var TAP_SLOP_SCREEN_PX = 4;
  // "A tap lands on the nearest thing within 25 screen px" (plan "What the user clicks").
  var HIT_RADIUS_SCREEN_PX = 25;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function isFinitePoint(point) {
    return Array.isArray(point) && point.length === 2 && isFiniteNumber(point[0]) && isFiniteNumber(point[1]);
  }

  function parsePath(raw, minPoints) {
    if (!Array.isArray(raw) || raw.length < minPoints) {
      return null;
    }
    for (var i = 0; i < raw.length; i++) {
      if (!isFinitePoint(raw[i])) {
        return null;
      }
    }
    return raw.map(function (p) {
      return [p[0], p[1]];
    });
  }

  function parseSegment(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string") {
      return null;
    }
    if (EDGE_STATES.indexOf(raw.state) === -1) {
      return null;
    }
    var trace = parsePath(raw.trace, 2);
    if (!trace) {
      return null;
    }
    return {
      id: raw.id,
      state: raw.state,
      auto: EDGE_STATES.indexOf(raw.auto) === -1 ? raw.state : raw.auto,
      override: raw.override === "seam" || raw.override === "not_seam" ? raw.override : null,
      measured: raw.measured === true,
      trace: trace
    };
  }

  function parseSheet(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || !isFinitePoint(raw.label_px)) {
      return null;
    }
    if (!Array.isArray(raw.outline) || raw.outline.length === 0) {
      return null;
    }
    var loops = [];
    for (var i = 0; i < raw.outline.length; i++) {
      var loop = parsePath(raw.outline[i], 3);
      if (!loop) {
        return null;
      }
      loops.push(loop);
    }
    var residual = isFiniteNumber(raw.residual_m) && raw.residual_m >= 0 ? raw.residual_m : null;
    return {
      id: raw.id,
      outline: loops,
      label: [raw.label_px[0], raw.label_px[1]],
      verdict: VERDICTS.indexOf(raw.verdict) === -1 ? null : raw.verdict,
      residualM: residual,
      unsure: raw.unsure === true,
      rectangular: raw.rectangular !== false
    };
  }

  // One predicted graticule crossing from `results.crossings` -- a tap target for a labelled
  // crossing click (Stage 2.3), not itself measured: its lat/lon is whole-degree (the label,
  // prefilled from this) and its px is wherever the model currently predicts that crossing to be.
  function parseCrossing(raw) {
    if (!raw || typeof raw !== "object" || !isFinitePoint(raw.px)) {
      return null;
    }
    if (typeof raw.lat !== "number" || raw.lat % 1 !== 0 || typeof raw.lon !== "number" || raw.lon % 1 !== 0) {
      return null;
    }
    return { lat: raw.lat, lon: raw.lon, px: [raw.px[0], raw.px[1]] };
  }

  // One Stage 2.4b (U20) requested click from `results.requested_clicks` -- a crossing the
  // per-cell fit wants the user to click next, on top of the predicted crossing already drawn at
  // the same px. `cell` is `[lat, lon]`, the cell's own south-west corner (`chartlines.
  // build_results`'s own key, replacing Stage 2.4's per-sheet `sheet` id). `label` is ready to
  // show as-is (`paper_sheets.RequestedClick`, e.g. "click 35N 37E").
  function parseRequestedClick(raw) {
    if (!raw || typeof raw !== "object" || !isFinitePoint(raw.px)) {
      return null;
    }
    if (!Array.isArray(raw.cell) || raw.cell.length !== 2 || raw.cell[0] % 1 !== 0 || raw.cell[1] % 1 !== 0) {
      return null;
    }
    if (REQUEST_KINDS.indexOf(raw.kind) === -1 || typeof raw.label !== "string") {
      return null;
    }
    if (typeof raw.lat !== "number" || raw.lat % 1 !== 0 || typeof raw.lon !== "number" || raw.lon % 1 !== 0) {
      return null;
    }
    return {
      kind: raw.kind,
      lat: raw.lat,
      lon: raw.lon,
      px: [raw.px[0], raw.px[1]],
      cell: [raw.cell[0], raw.cell[1]],
      label: raw.label
    };
  }

  // One Stage 2.4b (U20) cell fit from `results.cells` -- verdict and held-out error for one 1x1
  // degree cell, keyed by its south-west corner `[lat, lon]`. Only what the overlay draws (`cell`,
  // `verdict`) and what the status line reports (`heldOutMedianM`) are kept; the curve
  // coefficients in `model` are the fit's own internals, never read client-side.
  function parseCell(raw) {
    if (!raw || typeof raw !== "object") {
      return null;
    }
    if (!Array.isArray(raw.cell) || raw.cell.length !== 2 || raw.cell[0] % 1 !== 0 || raw.cell[1] % 1 !== 0) {
      return null;
    }
    if (VERDICTS.indexOf(raw.verdict) === -1) {
      return null;
    }
    var heldOutMedianM = isFiniteNumber(raw.held_out_median_m) && raw.held_out_median_m >= 0 ? raw.held_out_median_m : null;
    return {
      cell: [raw.cell[0], raw.cell[1]],
      verdict: raw.verdict,
      heldOutMedianM: heldOutMedianM
    };
  }

  // The four chart-px corners of `cell` (`[lat, lon]`, its south-west corner), looked up from
  // `results.crossings` (every surveyed cell's own four corners, already keyed the same way by
  // `chartlines.build_results`) -- not recomputed from the projection, which stays out of this
  // module (plan, "The store holds no... projection maths"). `null` if any corner is missing (a
  // cell at the edge of what was surveyed).
  function cellQuad(cell, crossingByLatLon) {
    var lat = cell[0];
    var lon = cell[1];
    var sw = crossingByLatLon[lat + "," + lon];
    var se = crossingByLatLon[lat + "," + (lon + 1)];
    var ne = crossingByLatLon[(lat + 1) + "," + (lon + 1)];
    var nw = crossingByLatLon[(lat + 1) + "," + lon];
    if (!sw || !se || !ne || !nw) {
      return null;
    }
    return [sw, se, ne, nw];
  }

  // `results.crossings` (already parsed) -> `{"lat,lon": px}`, `cellQuad`'s own lookup.
  function crossingLookup(crossings) {
    var byLatLon = {};
    (crossings || []).forEach(function (crossing) {
      byLatLon[crossing.lat + "," + crossing.lon] = crossing.px;
    });
    return byLatLon;
  }

  // One Stage 2.5 (U15) navaid-gate search ring from `results.navaid_gate` -- `fit_chart.py
  // navaid-gate`'s own push, built from the current best-available fit. `ringPx`/`radiusPx` are
  // the ring the page draws; the page never draws (or lets a caller read) the navaid's own
  // predicted point itself (plan, "the page shows a 3 km search ring ... never the predicted
  // point"), so this is the *only* position this record carries.
  function parseNavaidRing(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string" || raw.id === "") {
      return null;
    }
    if (!isFinitePoint(raw.ring_px) || !isFiniteNumber(raw.radius_px) || raw.radius_px <= 0) {
      return null;
    }
    return { id: raw.id, ringPx: [raw.ring_px[0], raw.ring_px[1]], radiusPx: raw.radius_px };
  }

  // One stored click from `body.clicks` -- the store's own validated record (`calibration.py`'s
  // `parse_click_request` already ran server-side), parsed defensively anyway since it crossed a
  // boundary. `lat`/`lon` are only present (and only trusted) on a crossing-labelling kind; a
  // `seam_toggle` click never carries them, which is exactly what tells `crossingClickFor` apart
  // from it.
  function parseClick(raw) {
    if (!raw || typeof raw !== "object" || typeof raw.id !== "string") {
      return null;
    }
    if (ALL_CLICK_KINDS.indexOf(raw.kind) === -1 || !isFinitePoint(raw.px)) {
      return null;
    }
    var click = { id: raw.id, kind: raw.kind, px: [raw.px[0], raw.px[1]] };
    if (CROSSING_CLICK_KINDS.indexOf(raw.kind) !== -1) {
      if (typeof raw.lat !== "number" || raw.lat % 1 !== 0 || typeof raw.lon !== "number" || raw.lon % 1 !== 0) {
        return null;
      }
      click.lat = raw.lat;
      click.lon = raw.lon;
    } else if (raw.kind === "navaid") {
      if (typeof raw.navaid_id !== "string" || raw.navaid_id === "") {
        return null;
      }
      click.navaidId = raw.navaid_id;
    }
    return click;
  }

  // The server's `GET .../calibration/<terrain>/<tier>` body -> what the overlay draws, or null for
  // a body that is not one (no revision). Bad segments/sheets/crossings/clicks are dropped one by
  // one, never the whole map. A body with only revisions (nothing changed since `since`) comes back
  // with `changed: false` and nothing to replace.
  function parseResults(body) {
    if (!body || typeof body !== "object" || !isFiniteNumber(body.revision)) {
      return null;
    }
    var out = {
      revision: body.revision,
      clicksRevision: isFiniteNumber(body.clicks_revision) ? body.clicks_revision : 0,
      changed: "results" in body,
      chartChanged: body.chart_changed === true,
      basedOnClicksRevision: null,
      segments: [],
      sheets: [],
      cells: [],
      crossings: [],
      requestedClicks: [],
      navaidGate: [],
      // The store serves `clicks` unconditionally whenever anything changed (`CalibrationStore.
      // get`), independent of whether `results` itself is null -- so these are parsed before the
      // `results`-only early return below, never nested inside it.
      clicks: []
    };
    (Array.isArray(body.clicks) ? body.clicks : []).forEach(function (raw) {
      var click = parseClick(raw);
      if (click) {
        out.clicks.push(click);
      }
    });
    var results = body.results;
    if (!out.changed || !results || typeof results !== "object") {
      return out;
    }
    out.basedOnClicksRevision = isFiniteNumber(results.based_on_clicks_revision)
      ? results.based_on_clicks_revision
      : null;
    (Array.isArray(results.segments) ? results.segments : []).forEach(function (raw) {
      var seg = parseSegment(raw);
      if (seg) {
        out.segments.push(seg);
      }
    });
    (Array.isArray(results.sheets) ? results.sheets : []).forEach(function (raw) {
      var sheet = parseSheet(raw);
      if (sheet) {
        out.sheets.push(sheet);
      }
    });
    (Array.isArray(results.cells) ? results.cells : []).forEach(function (raw) {
      var cell = parseCell(raw);
      if (!cell) {
        return;
      }
      // A cell the picture is cut through comes once per side of the cut: one tint, the worse one.
      var same = out.cells.filter(function (c) {
        return c.cell[0] === cell.cell[0] && c.cell[1] === cell.cell[1];
      })[0];
      if (!same) {
        out.cells.push(cell);
      } else if (VERDICTS.indexOf(cell.verdict) > VERDICTS.indexOf(same.verdict)) {
        same.verdict = cell.verdict;
        same.heldOutMedianM = cell.heldOutMedianM;
      }
    });
    (Array.isArray(results.crossings) ? results.crossings : []).forEach(function (raw) {
      var crossing = parseCrossing(raw);
      if (crossing) {
        out.crossings.push(crossing);
      }
    });
    (Array.isArray(results.requested_clicks) ? results.requested_clicks : []).forEach(function (raw) {
      var request = parseRequestedClick(raw);
      if (request) {
        out.requestedClicks.push(request);
      }
    });
    (Array.isArray(results.navaid_gate) ? results.navaid_gate : []).forEach(function (raw) {
      var ring = parseNavaidRing(raw);
      if (ring) {
        out.navaidGate.push(ring);
      }
    });
    return out;
  }

  // The most recent `navaid` click naming `id`, or null -- same "latest wins" convention as
  // `crossingClickFor`.
  function navaidClickFor(clicks, id) {
    var found = null;
    (clicks || []).forEach(function (click) {
      if (click && click.kind === "navaid" && click.navaidId === id) {
        found = click;
      }
    });
    return found;
  }

  // The navaid-gate ring a tap at `screenPoint` answers, or null. `ringCandidates`:
  // `{ring, screenPx, screenRadius, answered}`. A tap anywhere inside a ring counts (user,
  // 2026-12-12: a tap on the printed symbol away from the hidden centre must register). Where
  // rings overlap, an unanswered ring wins over an answered one, then the ring whose centre is
  // nearest relative to its own radius -- so tapping a second symbol inside an overlap answers
  // the other ring rather than re-answering the first. Navaid-gate mode's own tap handling never
  // falls through to the Calibrate seam/crossing logic (`decideNavaidTap` below).
  function hitTestNavaidGate(screenPoint, ringCandidates) {
    var best = null;
    var bestKey = null;
    (ringCandidates || []).forEach(function (candidate) {
      if (!isFinitePoint(candidate.screenPx) || !(candidate.screenRadius > 0)) {
        return;
      }
      var d = Math.hypot(screenPoint[0] - candidate.screenPx[0], screenPoint[1] - candidate.screenPx[1]);
      if (d > candidate.screenRadius) {
        return;
      }
      var key = [candidate.answered ? 1 : 0, d / candidate.screenRadius];
      if (bestKey === null || key[0] < bestKey[0] || (key[0] === bestKey[0] && key[1] < bestKey[1])) {
        bestKey = key;
        best = candidate;
      }
    });
    return best;
  }

  // Navaid-gate mode's own tap decision (plan, U15): "the user taps the printed symbol" -- `px`
  // is the *raw* tap location (`chartPx`), never `hit.ring.ringPx` (the search ring's own
  // centre), so the residual `navaid-gate`'s report computes is against where the user actually
  // tapped, not a value this page already knew. A drag (`moved`) or a tap that hit no ring
  // decides nothing.
  function decideNavaidTap(moved, hit, chartPx) {
    if (moved || !hit) {
      return null;
    }
    return { action: "navaid", id: hit.ring.id, px: chartPx };
  }

  // Results built from fewer clicks than the server holds: the page says "updating..." until the
  // tool catches up (plan, "Co-moving Fields").
  function isUpdating(parsed) {
    return (
      parsed !== null &&
      parsed.basedOnClicksRevision !== null &&
      parsed.basedOnClicksRevision < parsed.clicksRevision
    );
  }

  // How to draw one edge: `{visible, color, widthPx, dash}`. A seam is thick magenta, an unsure
  // edge dashed magenta; every other edge is thin grey and shown only with "lines" on.
  function segmentStyle(segment, showLines) {
    if (segment.state === "seam" || segment.state === "unsure") {
      return {
        visible: true,
        color: SEAM_COLOR,
        widthPx: SEAM_WIDTH_PX,
        dash: segment.state === "unsure" ? UNSURE_DASH : segment.measured ? [] : PREDICTED_DASH
      };
    }
    return {
      visible: showLines === true,
      color: LINE_COLOR,
      widthPx: LINE_WIDTH_PX,
      dash: segment.measured ? [] : PREDICTED_DASH
    };
  }

  // How to draw one paper sheet: `{fill, label}`. `fill` is null without a verdict; the label is
  // the id, plus its residual once Stage 2.4 has one ("P07 · 31 m"), plus "?" when unsure.
  function sheetStyle(sheet) {
    var label = sheet.id;
    if (sheet.residualM !== null) {
      label += " · " + Math.round(sheet.residualM) + " m";
    }
    if (sheet.unsure) {
      label += " ?";
    }
    return {
      fill: sheet.verdict && VERDICT_FILLS[sheet.verdict] ? VERDICT_FILLS[sheet.verdict] : null,
      label: label
    };
  }

  // Chart px -> screen px through `toScreen` (the viewport's own projection, injected).
  function projectPath(path, toScreen) {
    return path.map(function (p) {
      return toScreen(p);
    });
  }

  // Stage 2.3: tap vs drag, and nearest-target hit-testing -- pure geometry, screen px throughout
  // (the hit radius is "25 screen px" regardless of zoom, plan "What the user clicks"), so these
  // are testable without OpenSeadragon. The DOM layer below builds the candidate arrays by
  // projecting `state.data`'s own chart-px geometry through `toScreen` at tap time, not every
  // frame -- geometry duplicated locally rather than pulled from chart-tools.js's
  // `distanceToEdge`/`projectPointOnSegment`, the same module-boundary choice hq-sheets.js's own
  // comment explains for its mark parsing.

  // Point-to-segment distance in screen px; the segment's own direction when non-degenerate,
  // otherwise the distance to its single point.
  function distanceToSegment(p, a, b) {
    var dx = b[0] - a[0];
    var dy = b[1] - a[1];
    var lenSq = dx * dx + dy * dy;
    var projX;
    var projY;
    if (!isFiniteNumber(lenSq) || lenSq < 1e-9) {
      projX = a[0];
      projY = a[1];
    } else {
      var t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / lenSq;
      var clampedT = Math.max(0, Math.min(1, t));
      projX = a[0] + clampedT * dx;
      projY = a[1] + clampedT * dy;
    }
    return Math.hypot(p[0] - projX, p[1] - projY);
  }

  // The least distance from `p` to any leg of the polyline `points` (at least 2 points).
  function distanceToPolyline(p, points) {
    var best = Infinity;
    for (var i = 0; i + 1 < points.length; i++) {
      var d = distanceToSegment(p, points[i], points[i + 1]);
      if (d < best) {
        best = d;
      }
    }
    return best;
  }

  // Whether a press that moved this far (screen px, in either axis combined) before release counts
  // as a tap rather than a drag -- a drag still pans (plan "What the user clicks"), so it must
  // never reach handleTap.
  function isTap(dxScreenPx, dyScreenPx) {
    return Math.hypot(dxScreenPx, dyScreenPx) <= TAP_SLOP_SCREEN_PX;
  }

  // Among `segmentCandidates` (`{visible, screenTrace}`, plus whatever else the caller wants back)
  // and `crossingCandidates` (`{screenPx}`, likewise), the one nearest `screenPoint` and within
  // `HIT_RADIUS_SCREEN_PX` -- or null. An invisible segment (a plain graticule line with "lines"
  // off) is never a target: nothing un-drawn is an "obvious target" for a tap. A crossing wins a
  // tie against a segment at the same distance -- a point is a more specific target than a line
  // running through the same spot. Returns `{kind: "segment"|"crossing", candidate, distPx}`.
  function hitTest(screenPoint, segmentCandidates, crossingCandidates) {
    var best = null;
    var bestDist = HIT_RADIUS_SCREEN_PX;
    (segmentCandidates || []).forEach(function (candidate) {
      if (!candidate.visible || !Array.isArray(candidate.screenTrace) || candidate.screenTrace.length < 2) {
        return;
      }
      var d = distanceToPolyline(screenPoint, candidate.screenTrace);
      if (d <= bestDist) {
        bestDist = d;
        best = { kind: "segment", candidate: candidate, distPx: d };
      }
    });
    (crossingCandidates || []).forEach(function (candidate) {
      if (!isFinitePoint(candidate.screenPx)) {
        return;
      }
      var d = Math.hypot(screenPoint[0] - candidate.screenPx[0], screenPoint[1] - candidate.screenPx[1]);
      if (d <= bestDist) {
        bestDist = d;
        best = { kind: "crossing", candidate: candidate, distPx: d };
      }
    });
    return best;
  }

  // Seam-toggle cycling order (plan "The sheet map": "one tap on a segment cycles it through auto,
  // seam and not seam"). `currentOverride` is the segment's own `override` field (null while
  // automatic); returns the override to send next, or null to clear it back to automatic.
  function nextOverride(currentOverride) {
    if (currentOverride === null) {
      return "seam";
    }
    if (currentOverride === "seam") {
      return "not_seam";
    }
    return null;
  }

  // Crossing-dot rework -----------------------------------------------------------------------

  // The most recent click in `clicks` (parsed, `parseResults`' own shape) that labels this
  // `lat`/`lon` crossing, or null. Clicks are server-appended in order (`CalibrationStore.
  // add_click`), so the last match is the newest -- an earlier one at the same crossing (a stale
  // `seed`/`check` from before this rework, say) is superseded rather than ambiguous.
  function crossingClickFor(clicks, lat, lon) {
    var found = null;
    (clicks || []).forEach(function (click) {
      if (click && typeof click.lat === "number" && click.lat === lat && click.lon === lon) {
        found = click;
      }
    });
    return found;
  }

  // What one predicted crossing dot looks like right now: `{state: "flagged"|"corrected"|
  // "untouched", anchorPx}` (`anchorPx` only set for "corrected"). `flagged` is `state.flagged`
  // from the controller (`{lat, lon}` or null) -- client-only and never derived from `clicks`,
  // since flagging itself sends nothing to the server (point 1). It is checked first, so
  // re-flagging an already-corrected dot (to replace its placed point) still shows as flagged.
  function crossingVisual(crossing, clicks, flagged) {
    if (flagged !== null && flagged.lat === crossing.lat && flagged.lon === crossing.lon) {
      return { state: "flagged", anchorPx: null };
    }
    var click = crossingClickFor(clicks, crossing.lat, crossing.lon);
    if (click) {
      return { state: "corrected", anchorPx: click.px };
    }
    return { state: "untouched", anchorPx: null };
  }

  // The one decision a validated release makes (plan "Crossing-dot rework"), pure: whether the
  // press moved past the tap slop (`moved` -- a drag still pans and decides nothing here, so this
  // is checked first and unconditionally), whether a dot is currently flagged off awaiting its
  // real crossing (`flagged`: `{lat, lon}` or null), the nearest hit among the segments and
  // crossings currently drawn (`hit`, from `hitTest` -- always computed against both, even while
  // flagged, so tapping the *same* flagged dot again is distinguishable from tapping anything
  // else), and the chart-px point of the tap itself (`chartPx`). Returns one of:
  //   null                                           -- a drag, or an unflagged tap that hit nothing
  //   {action: "place", lat, lon, px}                 -- any tap while a dot is flagged, the
  //                                                       flagged dot itself included: a crossing
  //                                                       printed right under its dot is placed by
  //                                                       tapping the dot again (user, 2026-12-11:
  //                                                       a tap that close "is not registered as
  //                                                       click away from dot"). Esc cancels a flag
  //                                                       (keydown listener), not a tap --
  //                                                       this is checked before `hit.kind` is ever
  //                                                       read again, so a seam underneath never
  //                                                       toggles (point 6)
  //   {action: "flag", lat, lon}                       -- tapped an untouched/corrected crossing dot
  //   {action: "toggle_seam", edge, override, px}       -- tapped a seam segment, nothing flagged
  function decideTap(moved, flagged, hit, chartPx) {
    if (moved) {
      return null;
    }
    if (flagged !== null) {
      return { action: "place", lat: flagged.lat, lon: flagged.lon, px: chartPx };
    }
    if (!hit) {
      return null;
    }
    if (hit.kind === "crossing") {
      return { action: "flag", lat: hit.candidate.crossing.lat, lon: hit.candidate.crossing.lon };
    }
    return {
      action: "toggle_seam",
      edge: hit.candidate.seg.id,
      override: nextOverride(hit.candidate.seg.override),
      px: chartPx
    };
  }

  // The ids of every `anchor` click in `clicks` -- what "Reset dots" deletes (one `DELETE
  // .../clicks/<id>` per id; seam toggles, which are a different kind, are left alone).
  function anchorClickIds(clicks) {
    return (clicks || [])
      .filter(function (click) {
        return click && click.kind === "anchor";
      })
      .map(function (click) {
        return click.id;
      });
  }

  var core = {
    parseResults: parseResults,
    isUpdating: isUpdating,
    segmentStyle: segmentStyle,
    sheetStyle: sheetStyle,
    projectPath: projectPath,
    isTap: isTap,
    hitTest: hitTest,
    nextOverride: nextOverride,
    crossingClickFor: crossingClickFor,
    crossingVisual: crossingVisual,
    decideTap: decideTap,
    anchorClickIds: anchorClickIds,
    parseRequestedClick: parseRequestedClick,
    parseCell: parseCell,
    cellQuad: cellQuad,
    crossingLookup: crossingLookup,
    parseNavaidRing: parseNavaidRing,
    navaidClickFor: navaidClickFor,
    hitTestNavaidGate: hitTestNavaidGate,
    decideNavaidTap: decideNavaidTap
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // The plan's poll period while Calibrate is on ("a 3 s poll while on"); off, nothing polls.
    var POLL_INTERVAL_MS = 3000;
    var LABEL_FONT = "bold 15px sans-serif";

    // options: viewer (OpenSeadragon), canvas (#calib-overlay), viewerElement (#viewer),
    // toggleButton ("Calibrate"), linesButton ("lines"), undoButton ("Undo", optional -- no
    // undo stack without one), resetDotsButton ("Reset dots", optional -- without one, every
    // placed crossing stays), statusElement (optional), baseUrl (optional, defaults to the
    // page's own origin), drawingController (optional -- `isHandMode()`; without one, taps are
    // never captured, same as if hand mode were never active). Returns
    // `{onTierOpened(terrain, tier)}`.
    core.createController = function (options) {
      var viewer = options.viewer;
      var canvas = options.canvas;
      var ctx = canvas.getContext("2d");
      var viewerElement = options.viewerElement;
      var baseUrl = options.baseUrl || "";
      var drawingController = options.drawingController;
      var state = {
        terrain: null,
        tier: null,
        on: options.initiallyOn === true,
        lines: options.initiallyLines === true,
        // Stage 2.5 (U15): while on (and Calibrate is also on), a tap answers the nearest
        // navaid-gate ring instead of a seam/crossing -- `handleTap` checks this first.
        navaidGate: options.initiallyNavaidGate === true,
        since: null,
        data: null,
        timer: null,
        // Stage 2.3: the click ids this page itself added this session, most recent last --
        // "Undo" (plan "What the user clicks") only ever undoes one of these, never a click made
        // elsewhere (the tool's seed/anchor clicks, or another tab's taps).
        undoStack: [],
        // The press currently tracked for tap-vs-drag, or null between presses.
        press: null,
        // Crossing-dot rework: the predicted crossing currently flagged off and awaiting its real
        // position (`{lat, lon}`), or null. Client-only -- flagging sends nothing to the server
        // (point 1), so this never survives a reload and is cleared on every terrain/tier switch.
        flagged: null
      };

      function available() {
        return state.tier === "32m" && state.terrain !== null;
      }

      function setStatus(text) {
        if (options.statusElement) {
          options.statusElement.textContent = text;
        }
      }

      function resizeCanvas() {
        var rect = viewerElement.getBoundingClientRect();
        var dpr = window.devicePixelRatio || 1;
        var w = Math.max(1, Math.round(rect.width * dpr));
        var h = Math.max(1, Math.round(rect.height * dpr));
        if (canvas.width !== w) {
          canvas.width = w;
        }
        if (canvas.height !== h) {
          canvas.height = h;
        }
        canvas.style.width = rect.width + "px";
        canvas.style.height = rect.height + "px";
        return dpr;
      }

      function toScreen(point) {
        var p = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(point[0], point[1]));
        return [p.x, p.y];
      }

      function tracePath(points) {
        ctx.moveTo(points[0][0], points[0][1]);
        for (var i = 1; i < points.length; i++) {
          ctx.lineTo(points[i][0], points[i][1]);
        }
      }

      function redraw() {
        var dpr = resizeCanvas();
        ctx.clearRect(0, 0, canvas.width, canvas.height);
        if (!state.on || !available() || !state.data || !viewer.viewport) {
          return;
        }
        ctx.save();
        ctx.scale(dpr, dpr);
        state.data.sheets.forEach(function (sheet) {
          var style = sheetStyle(sheet);
          if (style.fill) {
            ctx.beginPath();
            sheet.outline.forEach(function (loop) {
              tracePath(projectPath(loop, toScreen));
              ctx.closePath();
            });
            ctx.fillStyle = style.fill;
            ctx.fill("evenodd");
          }
        });
        // Stage 2.4b (U20): a paper sheet carries no fit of its own any more (`sheetStyle`'s fill
        // above is always null) -- the verdict tint moves to each 1x1 cell, one quad per cell
        // looked up from the same `crossings` the predicted-crossing dots below already use.
        var crossingByLatLon = crossingLookup(state.data.crossings);
        state.data.cells.forEach(function (cell) {
          var fill = VERDICT_FILLS[cell.verdict];
          if (!fill) {
            return;
          }
          var quad = cellQuad(cell.cell, crossingByLatLon);
          if (!quad) {
            return;
          }
          ctx.beginPath();
          tracePath(projectPath(quad, toScreen));
          ctx.closePath();
          ctx.fillStyle = fill;
          ctx.fill();
        });
        ctx.lineCap = "round";
        state.data.segments.forEach(function (seg) {
          var style = segmentStyle(seg, state.lines);
          if (!style.visible) {
            return;
          }
          ctx.beginPath();
          tracePath(projectPath(seg.trace, toScreen));
          ctx.strokeStyle = style.color;
          ctx.lineWidth = style.widthPx;
          ctx.setLineDash(style.dash);
          ctx.stroke();
        });
        ctx.setLineDash([]);
        state.data.crossings.forEach(function (crossing) {
          var p = toScreen(crossing.px);
          var visual = crossingVisual(crossing, state.data.clicks, state.flagged);
          if (visual.state === "flagged") {
            ctx.beginPath();
            ctx.arc(p[0], p[1], FLAGGED_RING_RADIUS_PX, 0, Math.PI * 2);
            ctx.strokeStyle = FLAGGED_RING_COLOR;
            ctx.lineWidth = 2.5;
            ctx.stroke();
            return;
          }
          if (visual.state === "corrected") {
            var markerP = toScreen(visual.anchorPx);
            ctx.beginPath();
            ctx.moveTo(p[0], p[1]);
            ctx.lineTo(markerP[0], markerP[1]);
            ctx.strokeStyle = PLACED_CONNECTOR_COLOR;
            ctx.lineWidth = 1;
            ctx.stroke();
            ctx.beginPath();
            ctx.arc(p[0], p[1], CROSSING_MARKER_RADIUS_PX, 0, Math.PI * 2);
            ctx.fillStyle = CORRECTED_DOT_COLOR;
            ctx.fill();
            ctx.beginPath();
            ctx.moveTo(markerP[0] - PLACED_MARKER_RADIUS_PX, markerP[1] - PLACED_MARKER_RADIUS_PX);
            ctx.lineTo(markerP[0] + PLACED_MARKER_RADIUS_PX, markerP[1] + PLACED_MARKER_RADIUS_PX);
            ctx.moveTo(markerP[0] + PLACED_MARKER_RADIUS_PX, markerP[1] - PLACED_MARKER_RADIUS_PX);
            ctx.lineTo(markerP[0] - PLACED_MARKER_RADIUS_PX, markerP[1] + PLACED_MARKER_RADIUS_PX);
            ctx.strokeStyle = PLACED_MARKER_COLOR;
            ctx.lineWidth = 2;
            ctx.stroke();
            return;
          }
          ctx.beginPath();
          ctx.arc(p[0], p[1], CROSSING_MARKER_RADIUS_PX, 0, Math.PI * 2);
          ctx.fillStyle = CROSSING_MARKER_COLOR;
          ctx.fill();
        });
        ctx.font = LABEL_FONT;
        ctx.textAlign = "center";
        ctx.textBaseline = "middle";
        state.data.sheets.forEach(function (sheet) {
          var p = toScreen(sheet.label);
          var label = sheetStyle(sheet).label;
          ctx.lineWidth = 4;
          ctx.strokeStyle = "rgba(255, 255, 255, 0.9)";
          ctx.strokeText(label, p[0], p[1]);
          ctx.fillStyle = "rgb(150, 0, 130)";
          ctx.fillText(label, p[0], p[1]);
        });
        // Stage 2.4: a dashed ring on every requested click, plus its own label -- on top of
        // whatever the crossing dot at the same px is already drawing (plan, "The sheet map":
        // "each requested click is a target ring, labelled").
        state.data.requestedClicks.forEach(function (request) {
          var p = toScreen(request.px);
          ctx.beginPath();
          ctx.arc(p[0], p[1], REQUESTED_RING_RADIUS_PX, 0, Math.PI * 2);
          ctx.strokeStyle = REQUESTED_RING_COLOR;
          ctx.lineWidth = 2;
          ctx.setLineDash(REQUESTED_RING_DASH);
          ctx.stroke();
          ctx.setLineDash([]);
          ctx.lineWidth = 3;
          ctx.strokeStyle = "rgba(255, 255, 255, 0.9)";
          ctx.strokeText(request.label, p[0], p[1] - REQUESTED_LABEL_OFFSET_PX);
          ctx.fillStyle = REQUESTED_RING_COLOR;
          ctx.fillText(request.label, p[0], p[1] - REQUESTED_LABEL_OFFSET_PX);
        });
        // Stage 2.5 (U15): the navaid gate's own search rings, drawn only in Navaid-gate mode --
        // never the predicted point itself (plan), only the ring and, once answered, the user's
        // own tap. An answered ring fills solid and draws a cross at the *tapped* point, the same
        // "corrected dot" shape the crossing dots above use, so a glance tells the two states
        // apart the same way.
        if (state.navaidGate) {
          state.data.navaidGate.forEach(function (ring) {
            var p = toScreen(ring.ringPx);
            // `radiusPx` is chart px (ground-derived, like a mark's own `radius_px` elsewhere in
            // this project); projecting a second point `radiusPx` chart-px south of centre and
            // measuring the screen distance to it is what makes the drawn ring scale with the
            // current zoom, the same way every traced line above already does point by point.
            var edge = toScreen([ring.ringPx[0], ring.ringPx[1] + ring.radiusPx]);
            var screenRadius = Math.hypot(edge[0] - p[0], edge[1] - p[1]);
            var answer = navaidClickFor(state.data.clicks, ring.id);
            ctx.beginPath();
            ctx.arc(p[0], p[1], screenRadius, 0, Math.PI * 2);
            if (answer) {
              ctx.fillStyle = "rgba(20, 190, 110, 0.12)";
              ctx.fill();
              ctx.strokeStyle = NAVAID_RING_ANSWERED_COLOR;
            } else {
              ctx.setLineDash(NAVAID_RING_DASH);
              ctx.strokeStyle = NAVAID_RING_COLOR;
            }
            ctx.lineWidth = 2;
            ctx.stroke();
            ctx.setLineDash([]);
            if (answer) {
              var tapP = toScreen(answer.px);
              ctx.beginPath();
              ctx.moveTo(tapP[0] - NAVAID_TAP_MARKER_RADIUS_PX, tapP[1] - NAVAID_TAP_MARKER_RADIUS_PX);
              ctx.lineTo(tapP[0] + NAVAID_TAP_MARKER_RADIUS_PX, tapP[1] + NAVAID_TAP_MARKER_RADIUS_PX);
              ctx.moveTo(tapP[0] + NAVAID_TAP_MARKER_RADIUS_PX, tapP[1] - NAVAID_TAP_MARKER_RADIUS_PX);
              ctx.lineTo(tapP[0] - NAVAID_TAP_MARKER_RADIUS_PX, tapP[1] + NAVAID_TAP_MARKER_RADIUS_PX);
              ctx.strokeStyle = NAVAID_TAP_MARKER_COLOR;
              ctx.lineWidth = 2;
              ctx.stroke();
            }
            ctx.lineWidth = 3;
            ctx.strokeStyle = "rgba(255, 255, 255, 0.9)";
            ctx.strokeText(ring.id, p[0], p[1] - screenRadius - NAVAID_LABEL_OFFSET_PX);
            ctx.fillStyle = answer ? NAVAID_RING_ANSWERED_COLOR : NAVAID_RING_COLOR;
            ctx.fillText(ring.id, p[0], p[1] - screenRadius - NAVAID_LABEL_OFFSET_PX);
          });
        }
        ctx.restore();
      }

      function describe() {
        if (!state.on || !available()) {
          return "";
        }
        if (!state.data) {
          return "calibration: loading";
        }
        if (state.data.chartChanged) {
          return "calibration: chart changed -- run the tool again";
        }
        if (isUpdating(state.data)) {
          return "calibration: updating...";
        }
        if (state.navaidGate) {
          var answered = state.data.navaidGate.filter(function (ring) {
            return navaidClickFor(state.data.clicks, ring.id) !== null;
          }).length;
          return "navaid gate: " + answered + " / " + state.data.navaidGate.length + " answered";
        }
        return "calibration: " + state.data.sheets.length + " paper sheets";
      }

      function poll() {
        if (!state.on || !available()) {
          return;
        }
        var url =
          baseUrl +
          "/api/v1/calibration/" +
          encodeURIComponent(state.terrain) +
          "/" +
          encodeURIComponent(state.tier) +
          (state.since === null ? "" : "?since=" + encodeURIComponent(String(state.since)));
        fetch(url)
          .then(function (resp) {
            return resp.ok ? resp.json() : null;
          })
          .then(function (body) {
            var parsed = parseResults(body);
            if (!parsed) {
              return;
            }
            if (parsed.changed || !state.data) {
              state.data = parsed;
            }
            state.since = parsed.revision;
            setStatus(describe());
            renderButtons();
            redraw();
          })
          .catch(function () {
            // A LAN hiccup: try again next tick; the chart stays usable without the overlay.
          });
      }

      function startOrStop() {
        if (state.timer !== null) {
          clearInterval(state.timer);
          state.timer = null;
        }
        if (state.on && available()) {
          poll();
          state.timer = setInterval(poll, POLL_INTERVAL_MS);
        }
        setStatus(describe());
        redraw();
      }

      function renderButtons() {
        if (options.toggleButton) {
          options.toggleButton.classList.toggle("active", state.on);
          options.toggleButton.disabled = !available();
        }
        if (options.linesButton) {
          options.linesButton.classList.toggle("active", state.lines);
          options.linesButton.disabled = !available() || !state.on;
        }
        if (options.undoButton) {
          options.undoButton.disabled = !available() || !state.on || state.undoStack.length === 0;
        }
        if (options.resetDotsButton) {
          var anchorCount = state.data ? anchorClickIds(state.data.clicks).length : 0;
          options.resetDotsButton.disabled = !available() || !state.on || anchorCount === 0;
        }
        if (options.navaidGateButton) {
          options.navaidGateButton.classList.toggle("active", state.navaidGate);
          var hasRings = state.data ? state.data.navaidGate.length > 0 : false;
          options.navaidGateButton.disabled = !available() || !state.on || !hasRings;
        }
      }

      // Stage 2.3: POST one click; on success it joins this page's own undo stack and the next
      // poll is forced right away (rather than waiting POLL_INTERVAL_MS) so "updating..." shows
      // promptly. A dropped request (LAN hiccup) is simply lost -- never retried, since a retry
      // after the user already tapped again would duplicate the click.
      function sendClick(fields) {
        var url =
          baseUrl + "/api/v1/calibration/" + encodeURIComponent(state.terrain) + "/" + encodeURIComponent(state.tier) + "/clicks";
        fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(fields) })
          .then(function (resp) {
            return resp.ok ? resp.json() : null;
          })
          .then(function (body) {
            if (body && typeof body.id === "string") {
              state.undoStack.push(body.id);
              renderButtons();
            }
            poll();
          })
          .catch(function () {
            // A LAN hiccup: the click is lost; the user can tap again.
          });
      }

      function undo() {
        var id = state.undoStack.pop();
        if (!id) {
          return;
        }
        renderButtons();
        var url =
          baseUrl +
          "/api/v1/calibration/" +
          encodeURIComponent(state.terrain) +
          "/" +
          encodeURIComponent(state.tier) +
          "/clicks/" +
          encodeURIComponent(id);
        fetch(url, { method: "DELETE" })
          .then(function () {
            poll();
          })
          .catch(function () {
            // A LAN hiccup: the click stays undone on this page (it already left the undo stack);
            // the server-side record, if the DELETE never arrived, is unwound by tapping again.
          });
      }

      // Crossing-dot rework point 7 ("I had to ask for a reset twice today"): delete every placed
      // crossing (every `anchor` click) after a confirm(). One `DELETE .../clicks/<id>` per id --
      // there is no bulk route, and this adds none (no server change needed); seam toggles are a
      // different click kind and are never touched. Any id about to be deleted is also dropped
      // from the undo stack, so "Undo" never re-targets a click this just removed.
      function resetDots() {
        if (!state.data) {
          return;
        }
        var ids = anchorClickIds(state.data.clicks);
        if (ids.length === 0) {
          return;
        }
        if (!window.confirm("Delete all " + ids.length + " placed crossing" + (ids.length === 1 ? "" : "s") + "? Seam toggles are kept.")) {
          return;
        }
        state.flagged = null;
        state.undoStack = state.undoStack.filter(function (id) {
          return ids.indexOf(id) === -1;
        });
        renderButtons();
        Promise.all(
          ids.map(function (id) {
            var url =
              baseUrl +
              "/api/v1/calibration/" +
              encodeURIComponent(state.terrain) +
              "/" +
              encodeURIComponent(state.tier) +
              "/clicks/" +
              encodeURIComponent(id);
            return fetch(url, { method: "DELETE" }).catch(function () {
              // A LAN hiccup on one id: the rest still go through; a dot left over is reset again.
            });
          })
        ).then(function () {
          poll();
        });
      }

      // Stage 2.3: the one tap target under `screenPoint`, built from `state.data`'s own
      // chart-px geometry projected fresh (never cached -- the viewport can have moved since the
      // last redraw). Only segments currently drawn (`segmentStyle(...).visible`) are candidates:
      // nothing un-drawn is an "obvious target" for a tap (hitTest's own doc comment).
      function hitTarget(screenPoint) {
        var segmentCandidates = state.data.segments.map(function (seg) {
          return {
            seg: seg,
            visible: segmentStyle(seg, state.lines).visible,
            screenTrace: projectPath(seg.trace, toScreen)
          };
        });
        var crossingCandidates = state.data.crossings.map(function (crossing) {
          return { crossing: crossing, screenPx: toScreen(crossing.px) };
        });
        return hitTest(screenPoint, segmentCandidates, crossingCandidates);
      }

      // One release, validated (`decideTap`): toggle the nearest visible segment's seam override,
      // flag a predicted crossing dot off, place the real crossing for an already-flagged dot
      // (`POST .../clicks` `anchor`, labelled from that dot's own predicted lat/lon -- nothing is
      // typed). Esc cancels a flag (the keydown listener below). `moved` is the press's own
      // tap-vs-drag verdict; passed through
      // rather than filtered out above `decideTap` is the single place that decision is made. No-op
      // off the mosaic.
      function handleTap(screenPoint, moved) {
        if (!state.data) {
          return;
        }
        var imagePoint = viewer.viewport.viewerElementToImageCoordinates(new OpenSeadragon.Point(screenPoint[0], screenPoint[1]));
        var chartPx = [imagePoint.x, imagePoint.y];
        if (!isFinitePoint(chartPx)) {
          return;
        }
        // Stage 2.5 (U15): Navaid-gate mode's own tap handling, checked first and exclusively --
        // it never falls through to the seam/crossing logic below, and nothing below ever
        // answers a navaid ring.
        if (state.navaidGate) {
          var ringCandidates = state.data.navaidGate.map(function (ring) {
            var centre = toScreen(ring.ringPx);
            var edge = toScreen([ring.ringPx[0], ring.ringPx[1] + ring.radiusPx]);
            return {
              ring: ring,
              screenPx: centre,
              screenRadius: Math.hypot(edge[0] - centre[0], edge[1] - centre[1]),
              answered: Boolean(navaidClickFor(state.data.clicks, ring.id))
            };
          });
          var ringHit = hitTestNavaidGate(screenPoint, ringCandidates);
          var navaidDecision = decideNavaidTap(moved, ringHit, chartPx);
          if (navaidDecision) {
            sendClick({ kind: "navaid", navaid_id: navaidDecision.id, px: navaidDecision.px });
          }
          return;
        }
        var hit = hitTarget(screenPoint);
        var decision = decideTap(moved, state.flagged, hit, chartPx);
        if (!decision) {
          return;
        }
        if (decision.action === "flag") {
          state.flagged = { lat: decision.lat, lon: decision.lon };
          redraw();
          return;
        }
        if (decision.action === "place") {
          state.flagged = null;
          redraw();
          sendClick({ kind: "anchor", lat: decision.lat, lon: decision.lon, px: decision.px });
          return;
        }
        sendClick({ kind: "seam_toggle", edge: decision.edge, override: decision.override, px: decision.px });
      }

      // Esc drops a flagged dot without placing anything. A tap never cancels, since a tap on the
      // flagged dot itself places its crossing there (`decideTap`).
      document.addEventListener("keydown", function (e) {
        if (e.key === "Escape" && state.flagged !== null) {
          state.flagged = null;
          redraw();
        }
      });

      // Stage 2.3: tap capture rides the same OpenSeadragon canvas-press/-drag/-release events
      // drawing.js listens to (module comment above) -- never a raw DOM pointer listener, and
      // never touching `e.preventDefaultAction`, so a drag still pans exactly as before and a
      // press chart-tools.js or drawing.js already claimed never reaches here. `isHandMode()` is
      // the one gate: off it, every one of these three is a no-op, so pens, the eraser and chart
      // tools are completely unaffected by Calibrate being on.
      function isHandMode() {
        return Boolean(drawingController) && typeof drawingController.isHandMode === "function" && drawingController.isHandMode();
      }

      function onCalibPress(e) {
        if (!state.on || !available() || !isHandMode()) {
          state.press = null;
          return;
        }
        if (e.originalEvent && typeof e.originalEvent.button === "number" && e.originalEvent.button !== 0) {
          state.press = null; // U25 convention: a non-primary mouse button never taps
          return;
        }
        state.press = { screen: [e.position.x, e.position.y], moved: false };
      }

      function onCalibDrag(e) {
        if (!state.press) {
          return;
        }
        if (!isTap(e.position.x - state.press.screen[0], e.position.y - state.press.screen[1])) {
          state.press.moved = true;
        }
      }

      function onCalibRelease() {
        if (!state.press) {
          return;
        }
        var press = state.press;
        state.press = null;
        handleTap(press.screen, press.moved);
      }

      if (options.toggleButton) {
        options.toggleButton.addEventListener("click", function () {
          state.on = !state.on;
          renderButtons();
          startOrStop();
        });
      }
      if (options.linesButton) {
        options.linesButton.addEventListener("click", function () {
          state.lines = !state.lines;
          renderButtons();
          redraw();
        });
      }
      if (options.undoButton) {
        options.undoButton.addEventListener("click", undo);
      }
      if (options.resetDotsButton) {
        options.resetDotsButton.addEventListener("click", resetDots);
      }
      if (options.navaidGateButton) {
        options.navaidGateButton.addEventListener("click", function () {
          state.navaidGate = !state.navaidGate;
          renderButtons();
          redraw();
        });
      }
      viewer.addHandler("canvas-press", onCalibPress);
      viewer.addHandler("canvas-drag", onCalibDrag);
      viewer.addHandler("canvas-release", onCalibRelease);
      viewer.addHandler("update-viewport", redraw);
      viewer.addHandler("resize", redraw);

      return {
        onTierOpened: function (terrain, tier) {
          if (terrain !== state.terrain || tier !== state.tier) {
            state.data = null;
            state.since = null;
            // A click's id is scoped to its own (terrain, tier) store -- undoing it after
            // switching away would 404 harmlessly, but there is nothing to undo *here* either.
            state.undoStack = [];
            // A flagged dot is scoped to this (terrain, tier)'s own crossings too.
            state.flagged = null;
          }
          state.terrain = terrain;
          state.tier = tier;
          renderButtons();
          startOrStop();
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainCalibration = core;
  }
})();
