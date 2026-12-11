// RC-3 map tool: MGRS grid overlay (U50, user 2026-12-10, DCS World video game add-on):
//
//   "Add one map tool: MGRS grid overlay
//    * 100 km x 100 km rectangle with horizontal and vertical grid line every 10 km. lines are
//      labeled.
//    * black lines
//    * no UI finesse yet
//    * keeps it 100 km x 100 km size *always*
//    * can be rotated
//    function: I align it with one MGRS grid, this overlay helps me see where a value reading *is*
//    on the map."
//
// A transparent square, 100 km a side at the 32m tier's measured scale, with black lines every
// 10 km labelled 00..90 (the first two digits of a 5-digit MGRS easting/northing; the far edge is
// the next square's 00). Eastings run along the bottom edge left to right, northings up the left
// edge, as on the chart (U52: on all four sides, 2.5 km tall on the chart). A press within a few
// screen px of an edge grabs it (U52); the inner lines never do, so drawing over them works. A drag moves it, Shift-drag (or a right-button
// drag, U47) turns it about the corner opposite the press (U51). Its size never changes.
(function () {
  "use strict";

  var CHART_M_PER_PX = 32; // the 32m tier, as ruler.js / rose.js
  var CHART_PX_PER_KM = 1000 / CHART_M_PER_PX;
  var GRID_SIDE_KM = 100;
  var GRID_STEP_KM = 10;
  var GRID_SIDE_PX = GRID_SIDE_KM * CHART_PX_PER_KM;
  // A press this close to the frame (screen px) grabs the overlay.
  var GRAB_SCREEN_PX = 6;
  // U53 (user, 2026-12-11: "style the grid tool like the rose tool. Give it edges outside the grid
  // square that can be used for dragging and rotating."): a celluloid frame this wide round the
  // square, carrying the labels; the frame is what grabs.
  var FRAME_KM = 5;
  var FRAME_PX = FRAME_KM * CHART_PX_PER_KM;
  // U55: edge ticks into the frame, this long (km on the chart); a first cut sized to stay clear
  // of the labels centred in the frame (FRAME_KM / 2 +- LABEL_SIZE_KM / 2 = 1.25 km from the edge
  // at the nearest, and labels sit only at the 10 km lines anyway).
  var TICK_LONG_KM = 1.5;
  var TICK_SHORT_KM = 0.7;
  var TICK_MIN_SCREEN_PX = 3;
  // U57: the snail variant's divisions per side -- 3 major (thick) x 3 sub (thin).
  var SNAIL_DIVISIONS = 9;
  // U52 (user, 2026-12-10: "map-fixed font size for grid labels, km-scale. 2.5 km initially"):
  // the numbers are this tall on the chart, so they scale with the map like the printed grid's.
  // Left out when that is under LABEL_MIN_SCREEN_PX on screen (ruler.js/rose.js use the same 6).
  var LABEL_SIZE_KM = 2.5;
  var LABEL_MIN_SCREEN_PX = 6;
  var ROTATE_MIN_RADIUS_PX = 1e-6;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  function isFinitePoint(p) {
    return Boolean(p) && isFiniteNumber(p.x) && isFiniteNumber(p.y);
  }

  function normalizeAngleDeg(angle) {
    var a = angle % 360;
    return a < 0 ? a + 360 : a;
  }

  // The label of the line `i` 10 km steps from the square's west (or south) edge: "00".."90",
  // and "00" again at the far edge (it is the next square's zero line).
  function gridLabel(i) {
    var km = (i * GRID_STEP_KM) % GRID_SIDE_KM;
    return ("0" + km).slice(-2);
  }

  // `point` (chart px) in the overlay's own frame: x east from the west edge, y north from the
  // south edge, in chart px, for an overlay centred on `center` turned `angleDeg` clockwise.
  function toLocal(point, center, angleDeg) {
    var a = (-angleDeg * Math.PI) / 180;
    var dx = point.x - center.x;
    var dy = point.y - center.y;
    var rx = dx * Math.cos(a) - dy * Math.sin(a);
    var ry = dx * Math.sin(a) + dy * Math.cos(a);
    return { x: rx + GRID_SIDE_PX / 2, y: GRID_SIDE_PX / 2 - ry };
  }

  // U52/U53: a press grabs the overlay only on its frame -- the band FRAME_PX wide outside the
  // square, its edge line included -- give or take `grabChartPx`. Null inside the square, so the
  // map underneath, the inner lines included, stays free for panning and drawing.
  function hitTestGrid(point, center, angleDeg, grabChartPx) {
    if (!isFinitePoint(point) || !isFinitePoint(center) || !isFiniteNumber(angleDeg) || !(grabChartPx > 0)) {
      return null;
    }
    var p = toLocal(point, center, angleDeg);
    var out = FRAME_PX + grabChartPx;
    if (p.x < -out || p.x > GRID_SIDE_PX + out || p.y < -out || p.y > GRID_SIDE_PX + out) {
      return null;
    }
    var inside =
      p.x > grabChartPx && p.x < GRID_SIDE_PX - grabChartPx && p.y > grabChartPx && p.y < GRID_SIDE_PX - grabChartPx;
    return inside ? null : { zone: "body" };
  }

  // The overlay's four corners in chart px (NW, NE, SE, SW) for its centre and clockwise angle.
  function gridCorners(center, angleDeg) {
    var a = (angleDeg * Math.PI) / 180;
    var cos = Math.cos(a);
    var sin = Math.sin(a);
    var h = GRID_SIDE_PX / 2;
    return [
      [-h, -h],
      [h, -h],
      [h, h],
      [-h, h]
    ].map(function (v) {
      return { x: center.x + v[0] * cos - v[1] * sin, y: center.y + v[0] * sin + v[1] * cos };
    });
  }

  // U51 (user, 2026-12-10: "grid overlay rotation: rotation point - opposite corner"): Shift-drag
  // turns the overlay about the corner farthest from where it was grabbed, so the corner the
  // player lined up stays put while the far side swings. The start records that pivot, the
  // centre's offset from it, and the angle relative to the pivot-to-pointer direction, so the
  // turn starts without a jump. Null for a press on the pivot or non-finite input.
  function shiftRotateStart(center, angleDeg, pointerPoint) {
    if (!isFinitePoint(center) || !isFinitePoint(pointerPoint) || !isFiniteNumber(angleDeg)) {
      return null;
    }
    var corners = gridCorners(center, angleDeg);
    var pivot = corners[0];
    var best = -1;
    corners.forEach(function (c) {
      var d = (c.x - pointerPoint.x) * (c.x - pointerPoint.x) + (c.y - pointerPoint.y) * (c.y - pointerPoint.y);
      if (d > best) {
        best = d;
        pivot = c;
      }
    });
    var dx = pointerPoint.x - pivot.x;
    var dy = pointerPoint.y - pivot.y;
    if (Math.sqrt(dx * dx + dy * dy) < ROTATE_MIN_RADIUS_PX) {
      return null;
    }
    return {
      pivot: pivot,
      centerOffset: { x: center.x - pivot.x, y: center.y - pivot.y },
      startAngleDeg: angleDeg,
      startPointerRad: Math.atan2(dy, dx)
    };
  }

  // The overlay's `{center, angleDeg, lengthPx}` for `pointerPoint`: turned about the recorded
  // pivot corner by the pointer's turn about it. Null for a pointer on the pivot or bad input.
  function shiftRotate(state, pointerPoint) {
    if (!state || !isFinitePoint(pointerPoint)) {
      return null;
    }
    var dx = pointerPoint.x - state.pivot.x;
    var dy = pointerPoint.y - state.pivot.y;
    if (Math.sqrt(dx * dx + dy * dy) < ROTATE_MIN_RADIUS_PX) {
      return null;
    }
    var turn = Math.atan2(dy, dx) - state.startPointerRad;
    var cos = Math.cos(turn);
    var sin = Math.sin(turn);
    var o = state.centerOffset;
    return {
      center: { x: state.pivot.x + o.x * cos - o.y * sin, y: state.pivot.y + o.x * sin + o.y * cos },
      angleDeg: normalizeAngleDeg(state.startAngleDeg + (turn * 180) / Math.PI),
      lengthPx: GRID_SIDE_PX // the size never changes
    };
  }

  var core = {
    CHART_PX_PER_KM: CHART_PX_PER_KM,
    GRID_SIDE_KM: GRID_SIDE_KM,
    GRID_STEP_KM: GRID_STEP_KM,
    GRID_SIDE_PX: GRID_SIDE_PX,
    FRAME_PX: FRAME_PX,
    SNAIL_DIVISIONS: SNAIL_DIVISIONS,
    gridLabel: gridLabel,
    toLocal: toLocal,
    gridCorners: gridCorners,
    hitTestGrid: hitTestGrid,
    shiftRotateStart: shiftRotateStart,
    shiftRotate: shiftRotate,
    normalizeAngleDeg: normalizeAngleDeg
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires the overlay onto the viewer and the chart-tools manager, as rose.js does:
    // `options` = {viewer, manager}. Returns {drawPreview(canvas), onTierOpened(terrain, tier)}.
    // U57 (user, 2026-12-11: "add another grid overlay tool: take the MGRS grid tool, copy and modify
    // to fix the soviet snail grid system ... use MGRS squares as the basis, split them into 9 major
    // squares, split each major square into 9 sub-squares ... thick guidelines divide section into 3
    // parts, thin guidelines divide into 9 parts ... no labels"): `options.variant === "snail"`
    // makes the same 100 km tool (frame, grab, turn; no edge ticks, U58) with thick lines at thirds and
    // thin lines at ninths, unlabelled, as kind "snail". Built as a variant, not a copy, so the
    // two cannot drift apart.
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var snail = options.variant === "snail";
      var kind = snail ? "snail" : "grid";
      var enabled = false; // 32m tier only, like the other tools: its size is set in km
      var INK = "rgba(0, 0, 0, 0.9)"; // the grid lines stay black (U50)
      // U59 (user, 2026-12-11, on the snail grid: "make the guidelines red so they stand out"):
      // the snail's inner lines, thick and thin, in red; its square edge stays black.
      var SNAIL_INK = "rgba(205, 20, 20, 0.95)";
      // U53: the rose's aged amber celluloid (rose.js T24) for the frame, a faint tint inside.
      var FRAME_FILL = "rgba(232, 200, 120, 0.42)";
      var SQUARE_FILL = "rgba(232, 200, 120, 0.08)";
      var RIM_STROKE = "rgba(130, 92, 32, 0.9)";
      var ENGRAVING = "rgba(28, 22, 12, 0.85)";

      function screenPxPerChartPx() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      function factory(initial) {
        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(isFiniteNumber(initial.angleDeg) ? initial.angleDeg : 0),
          lengthPx: GRID_SIDE_PX, // always 100 km, whatever was persisted or asked for
          hitTest: function (point) {
            var scale = screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return null;
            }
            return hitTestGrid(point, tool.center, tool.angleDeg, GRAB_SCREEN_PX / scale);
          },
          shiftDragStart: function (point) {
            return shiftRotateStart(tool.center, tool.angleDeg, point);
          },
          shiftDrag: function (state, point) {
            return shiftRotate(state, point);
          },
          draw: function (ctx, project, scaleOverride) {
            var scale = scaleOverride || screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return;
            }
            var c = project(tool.center);
            if (!isFinitePoint(c)) {
              return;
            }
            tool.lengthPx = GRID_SIDE_PX;
            var S = GRID_SIDE_PX * scale; // the side on screen
            var n = snail ? SNAIL_DIVISIONS : GRID_SIDE_KM / GRID_STEP_KM;
            var step = S / n;
            ctx.save();
            ctx.translate(c.x, c.y);
            ctx.rotate((tool.angleDeg * Math.PI) / 180);
            ctx.translate(-S / 2, -S / 2); // local origin: the north-west corner, y down
            // U53: the frame -- an amber celluloid band round the square, as the rose.
            var F = FRAME_PX * scale;
            ctx.beginPath();
            ctx.rect(-F, -F, S + 2 * F, S + 2 * F);
            ctx.rect(S, 0, -S, S); // the square, wound the other way: a hole
            ctx.fillStyle = FRAME_FILL;
            ctx.fill("nonzero");
            // U54 (user, 2026-12-11: "the weathering and wear and tear effect in it moves when
            // zooming -> remove the wear and tear effect"): plain celluloid, no wear pattern.
            var wear = typeof window !== "undefined" ? window.PetrobrainWear : null; // lettering only
            ctx.fillStyle = SQUARE_FILL;
            ctx.fillRect(0, 0, S, S);
            ctx.lineWidth = 2;
            ctx.strokeStyle = RIM_STROKE;
            ctx.strokeRect(-F, -F, S + 2 * F, S + 2 * F);
            ctx.strokeStyle = snail ? SNAIL_INK : INK;
            ctx.beginPath();
            for (var i = 0; i <= n; i++) {
              if (snail && i % 3 === 0) {
                continue; // the thirds are drawn thick below
              }
              ctx.moveTo(i * step, 0);
              ctx.lineTo(i * step, S);
              ctx.moveTo(0, i * step);
              ctx.lineTo(S, i * step);
            }
            ctx.lineWidth = 1;
            ctx.stroke();
            if (snail) {
              ctx.beginPath();
              for (var j = 1; j < 3; j++) {
                ctx.moveTo((j * S) / 3, 0);
                ctx.lineTo((j * S) / 3, S);
                ctx.moveTo(0, (j * S) / 3);
                ctx.lineTo(S, (j * S) / 3);
              }
              ctx.lineWidth = 2.5;
              ctx.stroke();
              ctx.strokeStyle = INK; // the square's edge, below, stays black
            }
            ctx.lineWidth = 2;
            ctx.strokeRect(0, 0, S, S);
            // U55 (user, 2026-12-11: "add tick marks to the scale at the edges. long tick every 5 km,
            // short every 1 km. No grid lines for them."): ticks from the square's edge out into the
            // frame on all four sides; none at the 10 km lines (those carry a line and a label).
            // Left out when 1 km is under TICK_MIN_SCREEN_PX on screen.
            var kmPx = CHART_PX_PER_KM * scale;
            // U58 (user, 2026-12-11, on the snail grid: "no tick marks at the edges").
            if (!snail && kmPx >= TICK_MIN_SCREEN_PX) {
              ctx.strokeStyle = INK;
              ctx.lineWidth = 1;
              ctx.beginPath();
              for (var k = 1; k < GRID_SIDE_KM; k++) {
                if (!snail && k % GRID_STEP_KM === 0) {
                  continue;
                }
                var len = (k % 5 === 0 ? TICK_LONG_KM : TICK_SHORT_KM) * kmPx;
                var t = k * kmPx;
                ctx.moveTo(t, 0);
                ctx.lineTo(t, -len);
                ctx.moveTo(t, S);
                ctx.lineTo(t, S + len);
                ctx.moveTo(0, t);
                ctx.lineTo(-len, t);
                ctx.moveTo(S, t);
                ctx.lineTo(S + len, t);
              }
              ctx.stroke();
            }
            // U52 (user, 2026-12-10: "line labels (numbers) on all sides"): eastings in the frame's
            // north and south bands, northings in its west and east bands, LABEL_SIZE_KM tall on
            // the chart, in the rose's ink and lettering (U53).
            var labelPx = LABEL_SIZE_KM * CHART_PX_PER_KM * scale;
            if (!snail && labelPx >= LABEL_MIN_SCREEN_PX && !scaleOverride) {
              ctx.fillStyle = ENGRAVING;
              ctx.font = wear ? wear.font(labelPx, true) : "bold " + labelPx.toFixed(1) + "px sans-serif";
              ctx.textAlign = "center";
              ctx.textBaseline = "middle";
              for (var e = 0; e <= n; e++) {
                ctx.fillText(gridLabel(e), e * step, S + F / 2);
                ctx.fillText(gridLabel(e), e * step, -F / 2);
              }
              for (var m = 0; m <= n; m++) {
                ctx.fillText(gridLabel(m), -F / 2, S - m * step);
                ctx.fillText(gridLabel(m), S + F / 2, S - m * step);
              }
            }
            ctx.restore();
          }
        };
        return tool;
      }

      // The toolbox picture: a small 10x10 grid square, pressed or dragged out to take one out.
      function drawPreview(canvas) {
        var w = canvas && canvas.clientWidth;
        if (!(w > 0)) {
          return;
        }
        var side = Math.round(w * 0.55);
        var dpr = window.devicePixelRatio || 1;
        canvas.style.height = side + 8 + "px";
        canvas.width = Math.max(1, Math.round(w * dpr));
        canvas.height = Math.max(1, Math.round((side + 8) * dpr));
        var c = canvas.getContext("2d");
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, w, side + 8);
        var inst = factory({ center: { x: 0, y: 0 }, angleDeg: 0 });
        var scale = side / (GRID_SIDE_PX + 2 * FRAME_PX);
        inst.draw(c, function () {
          return { x: w / 2, y: 4 + side / 2 };
        }, scale);
      }

      manager.registerKind(kind, factory, null);

      return {
        drawPreview: drawPreview,
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m";
          manager.setKindEnabled(kind, enabled);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainGrid = core;
  }
})();
