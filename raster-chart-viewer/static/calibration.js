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
// visible segment toggles its seam override (auto -> seam -> not_seam -> auto); a tap nearer a
// crossing marker records an anchor click there, labelled from that crossing's own predicted
// lat/lon. Both are `POST .../clicks`; "Undo" undoes the most recent one this page made
// (`DELETE .../clicks/<id>`). Neither this file nor the store fits anything from a click -- that
// is Stage 2.4's job; this stage only has to make the click land correctly.
//
// Two layers, the same split as hq-sheets.js:
//   - a pure core (`parseResults`, `segmentStyle`, `sheetStyle`, `projectPath`, `isUpdating`,
//     `hitTest`, `isTap`, `nextOverride`) with no DOM, exported for `node --test`. It holds no
//     fitting logic and no lat/lon maths; every label comes from the server.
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

  // The server's `GET .../calibration/<terrain>/<tier>` body -> what the overlay draws, or null for
  // a body that is not one (no revision). Bad segments/sheets/crossings are dropped one by one,
  // never the whole map. A body with only revisions (nothing changed since `since`) comes back with
  // `changed: false` and nothing to replace.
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
      crossings: []
    };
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
    (Array.isArray(results.crossings) ? results.crossings : []).forEach(function (raw) {
      var crossing = parseCrossing(raw);
      if (crossing) {
        out.crossings.push(crossing);
      }
    });
    return out;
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

  var core = {
    parseResults: parseResults,
    isUpdating: isUpdating,
    segmentStyle: segmentStyle,
    sheetStyle: sheetStyle,
    projectPath: projectPath,
    isTap: isTap,
    hitTest: hitTest,
    nextOverride: nextOverride
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // The plan's poll period while Calibrate is on ("a 3 s poll while on"); off, nothing polls.
    var POLL_INTERVAL_MS = 3000;
    var LABEL_FONT = "bold 15px sans-serif";

    // options: viewer (OpenSeadragon), canvas (#calib-overlay), viewerElement (#viewer),
    // toggleButton ("Calibrate"), linesButton ("lines"), undoButton ("Undo", optional -- no
    // undo stack without one), statusElement (optional), baseUrl (optional, defaults to the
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
        since: null,
        data: null,
        timer: null,
        // Stage 2.3: the click ids this page itself added this session, most recent last --
        // "Undo" (plan "What the user clicks") only ever undoes one of these, never a click made
        // elsewhere (the tool's seed/anchor clicks, or another tab's taps).
        undoStack: [],
        // The press currently tracked for tap-vs-drag, or null between presses.
        press: null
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

      // A tap (not a drag) lands: toggle the nearest visible segment's seam override, or record an
      // anchor click at the nearest crossing, labelled from that crossing's own predicted lat/lon
      // (plan "What the user clicks": "nothing is typed"). No-op off the mosaic, or with nothing
      // within HIT_RADIUS_SCREEN_PX.
      function handleTap(screenPoint) {
        if (!state.data) {
          return;
        }
        var hit = hitTarget(screenPoint);
        if (!hit) {
          return;
        }
        var imagePoint = viewer.viewport.viewerElementToImageCoordinates(new OpenSeadragon.Point(screenPoint[0], screenPoint[1]));
        var chartPx = [imagePoint.x, imagePoint.y];
        if (!isFinitePoint(chartPx)) {
          return;
        }
        if (hit.kind === "segment") {
          sendClick({
            kind: "seam_toggle",
            edge: hit.candidate.seg.id,
            override: nextOverride(hit.candidate.seg.override),
            px: chartPx
          });
        } else {
          sendClick({ kind: "anchor", lat: hit.candidate.crossing.lat, lon: hit.candidate.crossing.lon, px: chartPx });
        }
      }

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
        if (!press.moved) {
          handleTap(press.screen);
        }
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
