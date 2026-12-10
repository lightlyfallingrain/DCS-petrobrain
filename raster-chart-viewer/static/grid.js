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
// edge, as on the chart. A press within a few screen px of a line grabs it -- the map stays free
// for panning and drawing between the lines. A drag moves it, Shift-drag (or a right-button
// drag, U47) turns it about the corner opposite the press (U51). Its size never changes.
(function () {
  "use strict";

  var CHART_M_PER_PX = 32; // the 32m tier, as ruler.js / rose.js
  var CHART_PX_PER_KM = 1000 / CHART_M_PER_PX;
  var GRID_SIDE_KM = 100;
  var GRID_STEP_KM = 10;
  var GRID_SIDE_PX = GRID_SIDE_KM * CHART_PX_PER_KM;
  // A press this close to a line (screen px) grabs the overlay.
  var GRAB_SCREEN_PX = 6;
  // Labels: this tall on screen, and left out when a 10 km cell is too small to hold them.
  var LABEL_SCREEN_PX = 12;
  var LABEL_MIN_CELL_SCREEN_PX = 22;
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

  // A press grabs the overlay only within `grabChartPx` of one of its 22 lines (inside the
  // square, or just past its frame). Null otherwise, so the map underneath stays usable.
  function hitTestGrid(point, center, angleDeg, grabChartPx) {
    if (!isFinitePoint(point) || !isFinitePoint(center) || !isFiniteNumber(angleDeg) || !(grabChartPx > 0)) {
      return null;
    }
    var p = toLocal(point, center, angleDeg);
    var step = GRID_STEP_KM * CHART_PX_PER_KM;
    if (p.x < -grabChartPx || p.x > GRID_SIDE_PX + grabChartPx || p.y < -grabChartPx || p.y > GRID_SIDE_PX + grabChartPx) {
      return null;
    }
    function nearLine(v) {
      var k = Math.round(v / step);
      return k >= 0 && k * step <= GRID_SIDE_PX + 1e-6 && Math.abs(v - k * step) <= grabChartPx;
    }
    return nearLine(p.x) || nearLine(p.y) ? { zone: "body" } : null;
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
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var enabled = false; // 32m tier only, like the other tools: its size is set in km
      var INK = "rgba(0, 0, 0, 0.9)";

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
            var step = S / (GRID_SIDE_KM / GRID_STEP_KM);
            var n = GRID_SIDE_KM / GRID_STEP_KM;
            ctx.save();
            ctx.translate(c.x, c.y);
            ctx.rotate((tool.angleDeg * Math.PI) / 180);
            ctx.translate(-S / 2, -S / 2); // local origin: the north-west corner, y down
            ctx.strokeStyle = INK;
            ctx.beginPath();
            for (var i = 0; i <= n; i++) {
              ctx.moveTo(i * step, 0);
              ctx.lineTo(i * step, S);
              ctx.moveTo(0, i * step);
              ctx.lineTo(S, i * step);
            }
            ctx.lineWidth = 1;
            ctx.stroke();
            ctx.lineWidth = 2;
            ctx.strokeRect(0, 0, S, S);
            if (step >= LABEL_MIN_CELL_SCREEN_PX && !scaleOverride) {
              ctx.fillStyle = INK;
              ctx.font = "bold " + LABEL_SCREEN_PX + "px sans-serif";
              // Eastings under the south edge, left to right.
              ctx.textAlign = "center";
              ctx.textBaseline = "top";
              for (var e = 0; e <= n; e++) {
                ctx.fillText(gridLabel(e), e * step, S + 3);
              }
              // Northings left of the west edge, upwards from the south.
              ctx.textAlign = "right";
              ctx.textBaseline = "middle";
              for (var m = 0; m <= n; m++) {
                ctx.fillText(gridLabel(m), -4, S - m * step);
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
        var side = Math.round(w * 0.6);
        var dpr = window.devicePixelRatio || 1;
        canvas.style.height = side + 8 + "px";
        canvas.width = Math.max(1, Math.round(w * dpr));
        canvas.height = Math.max(1, Math.round((side + 8) * dpr));
        var c = canvas.getContext("2d");
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, w, side + 8);
        var inst = factory({ center: { x: 0, y: 0 }, angleDeg: 0 });
        var scale = side / GRID_SIDE_PX;
        c.fillStyle = "rgba(250, 245, 230, 0.85)";
        c.fillRect((w - side) / 2, 4, side, side);
        inst.draw(c, function () {
          return { x: w / 2, y: 4 + side / 2 };
        }, scale);
      }

      manager.registerKind("grid", factory, null);

      return {
        drawPreview: drawPreview,
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m";
          manager.setKindEnabled("grid", enabled);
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
