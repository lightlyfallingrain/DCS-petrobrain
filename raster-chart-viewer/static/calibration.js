"use strict";

// Paper-sheet calibration overlay (plan `plans/hq-chart-layers/plan.md`, "Stage 2, revised
// (U10/U11)", Stage 2.2). Video game add-on context -- this draws the measured sheet map of DCS
// World's own RasterCharts in the browser; nothing here touches real hardware.
//
// Read-only in Stage 2.2: the "Calibrate" toggle shows the paper-sheet borders the offline tool
// (`tools/fit_chart.py calibrate`) measured and pushed to the server; "lines" adds every other
// whole-degree graticule edge. Taps and clicks are Stage 2.3.
//
// Two layers, the same split as hq-sheets.js:
//   - a pure core (`parseResults`, `segmentStyle`, `sheetStyle`, `projectPath`, `isUpdating`) with
//     no DOM, exported for `node --test`. It holds no fitting logic and no lat/lon maths; every
//     label comes from the server.
//   - DOM wiring (`createController`): its own `#calib-overlay` canvas, projected with
//     `imageToViewerElementCoordinates` as drawing.js does (image coordinates are chart px on the
//     32m tier, pixel i spanning [i, i+1), the same convention the tool measures in), and a 3 s poll
//     of `GET /api/v1/calibration/<terrain>/<tier>` while the overlay is on.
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

  // The server's `GET .../calibration/<terrain>/<tier>` body -> what the overlay draws, or null for
  // a body that is not one (no revision). Bad segments/sheets are dropped one by one, never the
  // whole map. A body with only revisions (nothing changed since `since`) comes back with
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
      sheets: []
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

  var core = {
    parseResults: parseResults,
    isUpdating: isUpdating,
    segmentStyle: segmentStyle,
    sheetStyle: sheetStyle,
    projectPath: projectPath
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // The plan's poll period while Calibrate is on ("a 3 s poll while on"); off, nothing polls.
    var POLL_INTERVAL_MS = 3000;
    var LABEL_FONT = "bold 15px sans-serif";

    // options: viewer (OpenSeadragon), canvas (#calib-overlay), viewerElement (#viewer),
    // toggleButton ("Calibrate"), linesButton ("lines"), statusElement (optional), baseUrl
    // (optional, defaults to the page's own origin). Returns `{onTierOpened(terrain, tier)}`.
    core.createController = function (options) {
      var viewer = options.viewer;
      var canvas = options.canvas;
      var ctx = canvas.getContext("2d");
      var viewerElement = options.viewerElement;
      var baseUrl = options.baseUrl || "";
      var state = {
        terrain: null,
        tier: null,
        on: options.initiallyOn === true,
        lines: options.initiallyLines === true,
        since: null,
        data: null,
        timer: null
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
      viewer.addHandler("update-viewport", redraw);
      viewer.addHandler("resize", redraw);

      return {
        onTierOpened: function (terrain, tier) {
          if (terrain !== state.terrain || tier !== state.tier) {
            state.data = null;
            state.since = null;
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
