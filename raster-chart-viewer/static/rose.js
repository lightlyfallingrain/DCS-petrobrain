"use strict";

// RC-3: the compass rose, a bearing tool over the chart. Video game add-on context -- this is a
// browser measuring tool over DCS World's own RasterCharts, nothing here touches real hardware.
//
// The user's description (plans/rc3-chart-measuring/compass-rose-spec.md): a clear plastic disc
// with degree markings on its edge. The player turns it until N lines up with a grid line and
// reads a bearing off the edge where a drawn line crosses it. No readout and no computed north
// (U2/U5): the rose only carries engraving.
//
// Settled 2026-12-09 (R2-R4, "1 - yes 2 - yes 3 - mock-up look"):
// - R2: it lies on the chart and scales with zoom, like every tool since U20; its radius comes
//   from tools-config.json `roses[0].radius_km`. A rose already on the chart keeps its own radius
//   (stored in the shared `lengthPx` field), as a ruler keeps its length (U27).
// - R3: a plain drag anywhere on the disc moves it (chart-tools.js's generic body move); Shift-drag
//   rotates it about its centre, following the pointer, through the same shiftDragStart/shiftDrag
//   hooks the ruler's U31 uses -- Shift can be pressed or released mid-drag. No rim circle.
// - R4: the mock's look: a tinted clear disc, dark engraving, 1 deg / 5 deg / 10 deg ticks,
//   numbers every 10 deg (N/E/S/W at the cardinals), a centre cross.
//
// Same two-layer shape as ruler.js and harppi.js: a pure core with no DOM, exported for
// `node --test`; a chart-tools wiring layer on top, built only when a browser `document` exists.
(function () {
  "use strict";

  // Chart px per km on the 32m tier (ruler.js's CHART_M_PER_PX, measured against the MGRS grid).
  // The rose is 32m-tier only, like the other tools, because its radius is set in km.
  var CHART_M_PER_PX = 32;
  var CHART_PX_PER_KM = 1000 / CHART_M_PER_PX;

  // Built-in rose (R2's first cut: 10 km radius). label_size_km is the height of the numbers.
  var DEFAULT_ROSE_SPEC = { radiusKm: 10, labelSizeKm: 0.6 };
  var ROSE_RADIUS_MIN_KM = 0.5;
  var ROSE_RADIUS_MAX_KM = 500;
  var ROSE_LABEL_SIZE_MIN_KM = 0.05;
  // Numbers taller than a sixth of the radius would collide around the ring.
  var ROSE_LABEL_SIZE_MAX_RADIUS_FRACTION = 1 / 6;

  // Tick lengths as fractions of the radius (R4: minor every 1 deg, medium every 5, major every 10).
  var MINOR_TICK_RADIUS_FRACTION = 0.03;
  var MEDIUM_TICK_RADIUS_FRACTION = 0.055;
  var MAJOR_TICK_RADIUS_FRACTION = 0.09;
  // The centre cross's half-length, as a fraction of the radius.
  var CENTRE_CROSS_RADIUS_FRACTION = 0.05;

  // Below these on-screen sizes a mark is left out rather than drawn as noise: a number shorter
  // than 6 px cannot be read (ruler.js and harppi.js use the same 6), and ticks closer than 2.5 px
  // merge into a solid band.
  var LABEL_MIN_SCREEN_PX = 6;
  var TICK_MIN_SPACING_SCREEN_PX = 2.5;

  // A Shift-press this close to the centre (chart px) has no direction to rotate by.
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

  // The rose spec to use from a parsed tools-config.json object: the first entry of
  // `config.roses` when valid, else DEFAULT_ROSE_SPEC with `error` saying why. Returns
  // `{spec, error}`. A config with no `roses` at all is not an error: the default is simply used.
  function roseSpecFromConfig(config) {
    function fallback(error) {
      return { spec: DEFAULT_ROSE_SPEC, error: error };
    }
    if (!config || typeof config !== "object" || config.roses === undefined) {
      return { spec: DEFAULT_ROSE_SPEC, error: null };
    }
    if (!Array.isArray(config.roses) || config.roses.length === 0) {
      return fallback("roses must be a list with at least one entry");
    }
    var r = config.roses[0];
    if (!r || typeof r !== "object") {
      return fallback("first rose is not an object");
    }
    var radiusKm = r.radius_km === undefined ? DEFAULT_ROSE_SPEC.radiusKm : r.radius_km;
    if (!isFiniteNumber(radiusKm) || radiusKm < ROSE_RADIUS_MIN_KM || radiusKm > ROSE_RADIUS_MAX_KM) {
      return fallback("radius_km must be a number from " + ROSE_RADIUS_MIN_KM + " to " + ROSE_RADIUS_MAX_KM);
    }
    var labelSizeKm = r.label_size_km === undefined ? DEFAULT_ROSE_SPEC.labelSizeKm : r.label_size_km;
    var labelMax = radiusKm * ROSE_LABEL_SIZE_MAX_RADIUS_FRACTION;
    if (!isFiniteNumber(labelSizeKm) || labelSizeKm < ROSE_LABEL_SIZE_MIN_KM || labelSizeKm > labelMax) {
      return fallback("label_size_km must be a number from " + ROSE_LABEL_SIZE_MIN_KM + " to radius_km / 6");
    }
    return { spec: { radiusKm: radiusKm, labelSizeKm: labelSizeKm }, error: null };
  }

  // The engraved number at a whole-degree bearing that is a multiple of 10: N/E/S/W at the
  // cardinals, otherwise three digits ("010", "350"), as on the mock.
  function roseLabel(deg) {
    var d = normalizeAngleDeg(Math.round(deg));
    var cardinals = { 0: "N", 90: "E", 180: "S", 270: "W" };
    if (cardinals[d] !== undefined) {
      return cardinals[d];
    }
    return ("00" + d).slice(-3);
  }

  // The 360 one-degree ticks: `{deg, kind}` with kind "major" every 10 deg, "medium" every 5,
  // else "minor". Fixed, so built once.
  var ROSE_TICKS = (function () {
    var ticks = [];
    for (var d = 0; d < 360; d++) {
      ticks.push({ deg: d, kind: d % 10 === 0 ? "major" : d % 5 === 0 ? "medium" : "minor" });
    }
    return ticks;
  })();

  // Which tick kinds to draw at a given on-screen radius: a kind is drawn only while its ticks
  // are at least TICK_MIN_SPACING_SCREEN_PX apart along the rim (1 deg, 5 deg or 10 deg of arc).
  function visibleTickKinds(screenRadiusPx) {
    var perDegree = (2 * Math.PI * screenRadiusPx) / 360;
    return {
      minor: perDegree >= TICK_MIN_SPACING_SCREEN_PX,
      medium: perDegree * 5 >= TICK_MIN_SPACING_SCREEN_PX,
      major: perDegree * 10 >= TICK_MIN_SPACING_SCREEN_PX
    };
  }

  // A press anywhere on the disc grabs it (R3); there are no other zones.
  function hitTestRose(point, center, radiusPx) {
    if (!isFinitePoint(point) || !isFinitePoint(center) || !(radiusPx > 0)) {
      return null;
    }
    var dx = point.x - center.x;
    var dy = point.y - center.y;
    return dx * dx + dy * dy <= radiusPx * radiusPx ? { zone: "body" } : null;
  }

  // R3: Shift-drag rotates about the centre. The start records the rose's angle relative to the
  // centre-to-pointer direction, so the turn starts without a jump. Null for a press on the
  // centre (no direction) or non-finite input.
  function shiftRotateStart(center, angleDeg, pointerPoint) {
    if (!isFinitePoint(center) || !isFinitePoint(pointerPoint) || !isFiniteNumber(angleDeg)) {
      return null;
    }
    var dx = pointerPoint.x - center.x;
    var dy = pointerPoint.y - center.y;
    if (Math.sqrt(dx * dx + dy * dy) < ROTATE_MIN_RADIUS_PX) {
      return null;
    }
    return { center: { x: center.x, y: center.y }, offsetRad: (angleDeg * Math.PI) / 180 - Math.atan2(dy, dx) };
  }

  // The rose's `{center, angleDeg}` for `pointerPoint`: the centre stays, the angle follows the
  // pointer. Null for a pointer on the centre or non-finite input (keep the last pose).
  function shiftRotate(state, pointerPoint) {
    if (!state || !isFinitePoint(pointerPoint)) {
      return null;
    }
    var dx = pointerPoint.x - state.center.x;
    var dy = pointerPoint.y - state.center.y;
    if (Math.sqrt(dx * dx + dy * dy) < ROTATE_MIN_RADIUS_PX) {
      return null;
    }
    var rad = Math.atan2(dy, dx) + state.offsetRad;
    return { center: { x: state.center.x, y: state.center.y }, angleDeg: normalizeAngleDeg((rad * 180) / Math.PI) };
  }

  // U38 (user, 2026-12-10: tool size "a certain (configurable) proportion of screen width ... .4
  // for rose", set "At take-out"): a rose taken out of the box is this share of the view's width
  // across (its diameter).
  var DEFAULT_SCREEN_FRACTION = 0.4;
  var SCREEN_FRACTION_MIN = 0.05;
  var SCREEN_FRACTION_MAX = 1;

  // `{fraction, error}` from the first configured rose's optional `screen_fraction`.
  function screenFractionFromConfig(config) {
    var r = config && typeof config === "object" && Array.isArray(config.roses) ? config.roses[0] : undefined;
    if (!r || typeof r !== "object" || r.screen_fraction === undefined) {
      return { fraction: DEFAULT_SCREEN_FRACTION, error: null };
    }
    var f = r.screen_fraction;
    if (!isFiniteNumber(f) || f < SCREEN_FRACTION_MIN || f > SCREEN_FRACTION_MAX) {
      return {
        fraction: DEFAULT_SCREEN_FRACTION,
        error: "roses[0].screen_fraction must be a number from " + SCREEN_FRACTION_MIN + " to " + SCREEN_FRACTION_MAX
      };
    }
    return { fraction: f, error: null };
  }

  // U38: the radius for a rose taken out of a view `viewWidthChartPx` wide, held to the
  // configurable bounds; null if the width is unusable.
  function radiusForViewPx(viewWidthChartPx, fraction) {
    if (!isFiniteNumber(viewWidthChartPx) || viewWidthChartPx <= 0 || !isFiniteNumber(fraction)) {
      return null;
    }
    var r = (fraction * viewWidthChartPx) / 2;
    return Math.min(Math.max(r, ROSE_RADIUS_MIN_KM * CHART_PX_PER_KM), ROSE_RADIUS_MAX_KM * CHART_PX_PER_KM);
  }

  // U38: the numbers' height for a rose of radius `radiusPx`, in the configured rose's proportion.
  function labelSizePxForRadius(spec, radiusPx) {
    return (spec.labelSizeKm / spec.radiusKm) * radiusPx;
  }

  // A restored radius is kept only if it lies within the configurable bounds (sane values: a
  // tampered or stale session entry cannot draw a rose of a million km or a single pixel).
  function restoredRadiusPx(lengthPx, spec) {
    var min = ROSE_RADIUS_MIN_KM * CHART_PX_PER_KM;
    var max = ROSE_RADIUS_MAX_KM * CHART_PX_PER_KM;
    if (isFiniteNumber(lengthPx) && lengthPx >= min && lengthPx <= max) {
      return lengthPx;
    }
    return spec.radiusKm * CHART_PX_PER_KM;
  }

  var core = {
    CHART_PX_PER_KM: CHART_PX_PER_KM,
    DEFAULT_ROSE_SPEC: DEFAULT_ROSE_SPEC,
    ROSE_TICKS: ROSE_TICKS,
    normalizeAngleDeg: normalizeAngleDeg,
    roseSpecFromConfig: roseSpecFromConfig,
    DEFAULT_SCREEN_FRACTION: DEFAULT_SCREEN_FRACTION,
    screenFractionFromConfig: screenFractionFromConfig,
    radiusForViewPx: radiusForViewPx,
    labelSizePxForRadius: labelSizePxForRadius,
    roseLabel: roseLabel,
    visibleTickKinds: visibleTickKinds,
    hitTestRose: hitTestRose,
    shiftRotateStart: shiftRotateStart,
    shiftRotate: shiftRotate,
    restoredRadiusPx: restoredRadiusPx
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // Wires the rose onto the viewer and the shared chart-tools manager, the same way as
    // ruler.js's createController: `options` = {viewer, manager, toolbarContainer}. Returns
    // {setConfig(config), onTierOpened(terrainKey, tier)}.
    core.createController = function (options) {
      var viewer = options.viewer;
      var manager = options.manager;
      var toolbarContainer = options.toolbarContainer;

      var enabled = false; // 32m tier only, as the other tools
      var spec = DEFAULT_ROSE_SPEC;

      // T24 (user, 2026-12-10: "make the tools themselvel look 70's soviet and used/weathered"):
      // an aged, amber-yellowed celluloid protractor disc, scratched and grimy, faded black ink.
      var DISC_FILL = "rgba(232, 200, 120, 0.42)";
      var RIM_STROKE = "rgba(130, 92, 32, 0.9)";
      var SPOKE_STROKE = "rgba(28, 22, 12, 0.22)"; // R5: the faint 10-degree lines
      var INNER_RING_STROKE = "rgba(60, 45, 20, 0.35)";
      var ENGRAVING = "rgba(28, 22, 12, 0.85)";
      var WEAR_TILE_KM = 6; // one wear tile spans this much of the disc

      function screenPxPerChartPx() {
        var p0 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(0, 0));
        var p1 = viewer.viewport.imageToViewerElementCoordinates(new OpenSeadragon.Point(1, 0));
        var dx = p1.x - p0.x;
        var dy = p1.y - p0.y;
        return Math.sqrt(dx * dx + dy * dy);
      }

      var screenFraction = DEFAULT_SCREEN_FRACTION; // U38

      function factory(initial) {
        var tool = {
          center: { x: initial.center.x, y: initial.center.y },
          angleDeg: normalizeAngleDeg(isFiniteNumber(initial.angleDeg) ? initial.angleDeg : 0),
          // The radius, in the manager's shared persisted field.
          lengthPx:
            isFiniteNumber(initial.lengthPx) || !isFiniteNumber(initial.viewWidthChartPx)
              ? restoredRadiusPx(initial.lengthPx, spec)
              : radiusForViewPx(initial.viewWidthChartPx, screenFraction) || spec.radiusKm * CHART_PX_PER_KM,
          hitTest: function (point) {
            return hitTestRose(point, tool.center, tool.lengthPx);
          },
          shiftDragStart: function (point) {
            return shiftRotateStart(tool.center, tool.angleDeg, point);
          },
          shiftDrag: function (state, point) {
            return shiftRotate(state, point);
          },
          // `scaleOverride` (screen px per chart px) is for the toolbox picture (T8), drawn at
          // its own size rather than the map's zoom.
          draw: function (ctx, project, scaleOverride) {
            var scale = scaleOverride || screenPxPerChartPx();
            if (!isFiniteNumber(scale) || scale <= 0) {
              return;
            }
            var c = project(tool.center);
            if (!isFinitePoint(c)) {
              return;
            }
            var R = tool.lengthPx * scale;
            var labelPx = labelSizePxForRadius(spec, tool.lengthPx) * scale; // U38: scales with the rose
            var majorLen = R * MAJOR_TICK_RADIUS_FRACTION;
            ctx.save();
            ctx.translate(c.x, c.y);
            // The disc and its rim.
            ctx.beginPath();
            ctx.arc(0, 0, R, 0, Math.PI * 2);
            ctx.fillStyle = DISC_FILL;
            ctx.fill();
            ctx.lineWidth = 2;
            ctx.strokeStyle = RIM_STROKE;
            ctx.stroke();
            // The engraving turns with the disc: local -y is the rose's N.
            ctx.rotate((tool.angleDeg * Math.PI) / 180);
            var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
            if (wear) {
              ctx.beginPath();
              ctx.arc(0, 0, R - 1, 0, Math.PI * 2);
              wear.fillPath(ctx, "plastic", 0, 0, 0, WEAR_TILE_KM * CHART_PX_PER_KM * scale, 0.9);
            }
            var show = visibleTickKinds(R);
            ctx.strokeStyle = ENGRAVING;
            ROSE_TICKS.forEach(function (tick) {
              if (!show[tick.kind]) {
                return;
              }
              var len =
                tick.kind === "major"
                  ? majorLen
                  : R * (tick.kind === "medium" ? MEDIUM_TICK_RADIUS_FRACTION : MINOR_TICK_RADIUS_FRACTION);
              var a = ((tick.deg - 90) * Math.PI) / 180;
              var cos = Math.cos(a);
              var sin = Math.sin(a);
              ctx.lineWidth = tick.kind === "major" ? 1.6 : 1;
              ctx.beginPath();
              ctx.moveTo(R * cos, R * sin);
              ctx.lineTo((R - len) * cos, (R - len) * sin);
              ctx.stroke();
            });
            // Numbers every 10 deg, upright when read from outside the rim; cardinals in bold and
            // a size larger.
            var labelRadius = R - majorLen - labelPx * 0.75;
            if (labelPx >= LABEL_MIN_SCREEN_PX && labelRadius > labelPx) {
              ctx.fillStyle = ENGRAVING;
              ctx.textAlign = "center";
              ctx.textBaseline = "middle";
              for (var d = 0; d < 360; d += 10) {
                var cardinal = d % 90 === 0;
                var size = cardinal ? labelPx * 1.4 : labelPx;
                ctx.font = wear ? wear.font(size, cardinal) : (cardinal ? "bold " : "") + size.toFixed(1) + "px sans-serif";
                var r = cardinal ? labelRadius - (size - labelPx) * 0.5 : labelRadius;
                ctx.save();
                ctx.rotate((d * Math.PI) / 180);
                ctx.fillText(roseLabel(d), 0, -r);
                ctx.restore();
              }
            }
            // A faint inner ring inside the numbers, and the centre cross.
            var innerRing = labelRadius - labelPx * 1.1;
            // R5 (user, 2026-12-10: "draw faint lines from center point to each x*10 bearing"):
            // hairlines from the centre out to the inner ring (or to the ticks when the numbers
            // are not drawn), starting just past the centre cross so the 36 lines do not blot it.
            var spokeOuter = labelPx >= LABEL_MIN_SCREEN_PX && innerRing > 0 ? innerRing : R - majorLen;
            var spokeInner = R * CENTRE_CROSS_RADIUS_FRACTION * 1.4;
            if (spokeOuter > spokeInner) {
              ctx.beginPath();
              for (var s = 0; s < 360; s += 10) {
                var sa = ((s - 90) * Math.PI) / 180;
                ctx.moveTo(spokeInner * Math.cos(sa), spokeInner * Math.sin(sa));
                ctx.lineTo(spokeOuter * Math.cos(sa), spokeOuter * Math.sin(sa));
              }
              ctx.lineWidth = 0.8;
              ctx.strokeStyle = SPOKE_STROKE;
              ctx.stroke();
            }
            if (innerRing > 0) {
              ctx.beginPath();
              ctx.arc(0, 0, innerRing, 0, Math.PI * 2);
              ctx.lineWidth = 1;
              ctx.strokeStyle = INNER_RING_STROKE;
              ctx.stroke();
            }
            var cross = Math.max(R * CENTRE_CROSS_RADIUS_FRACTION, 4);
            ctx.beginPath();
            ctx.moveTo(-cross, 0);
            ctx.lineTo(cross, 0);
            ctx.moveTo(0, -cross);
            ctx.lineTo(0, cross);
            ctx.lineWidth = 1.5;
            ctx.strokeStyle = ENGRAVING;
            ctx.stroke();
            ctx.restore();
          }
        };
        return tool;
      }


      // T8 (user, 2026-12-09: "At bottom of tool box, put image of rose and above it harppi. Fit
      // to tool box width with same margin as buttons have."): draws this tool into `canvas` at
      // the canvas's CSS width, with the tool's own draw code, and sets the canvas height to fit.
      function sizePreview(canvas, widthPx, heightPx) {
        var dpr = window.devicePixelRatio || 1;
        canvas.style.height = heightPx + "px";
        canvas.width = Math.max(1, Math.round(widthPx * dpr));
        canvas.height = Math.max(1, Math.round(heightPx * dpr));
        var c = canvas.getContext("2d");
        c.setTransform(dpr, 0, 0, dpr, 0, 0);
        c.clearRect(0, 0, widthPx, heightPx);
        return c;
      }

      function drawPreview(canvas) {
        var w = canvas && canvas.clientWidth;
        if (!(w > 0)) {
          return;
        }
        var R = spec.radiusKm * CHART_PX_PER_KM;
        var inst = factory({ center: { x: 0, y: 0 }, angleDeg: 0, lengthPx: R });
        var scale = (w - 4) / (2 * R); // 2 px for the rim's line on each side
        var c = sizePreview(canvas, w, w);
        inst.draw(c, function (p) {
          return { x: w / 2 + p.x * scale, y: w / 2 + p.y * scale };
        }, scale);
      }

      var roseButton = document.createElement("button");
      roseButton.type = "button";
      roseButton.className = "draw-tool-btn";
      roseButton.textContent = "Rose";
      roseButton.title = "Add a compass rose (Shift-drag to turn it)";
      roseButton.disabled = true;
      roseButton.addEventListener("click", function () {
        if (enabled) {
          manager.addInstance("rose");
        }
      });
      // T12 (user, 2026-12-09: "remove button for: ruler, harppi, rose. Keep images and their
      // functionality"): the button is only shown when the page gives a toolbar for it; the
      // toolbox picture (drawPreview + chart-tools addSpawnSource) takes tools out instead.
      if (toolbarContainer) {
        toolbarContainer.appendChild(roseButton);
      }

      manager.registerKind("rose", factory, roseButton);

      return {
        // Apply a parsed tools-config.json object. A bad first rose keeps the built-in default,
        // with the reason in the console. Roses already on the chart keep their own radius.
        setConfig: function (config) {
          var result = roseSpecFromConfig(config);
          if (result.error) {
            console.warn("tools-config.json: " + result.error + "; using the built-in 10 km rose");
          }
          spec = result.spec;
          var fraction = screenFractionFromConfig(config); // U38
          if (fraction.error) {
            console.warn("tools-config.json: " + fraction.error + "; using " + DEFAULT_SCREEN_FRACTION);
          }
          screenFraction = fraction.fraction;
          manager.redraw();
        },
        drawPreview: drawPreview,
        onTierOpened: function (terrainKey, tier) {
          enabled = tier === "32m";
          roseButton.disabled = !enabled;
          manager.setKindEnabled("rose", enabled);
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainRose = core;
  }
})();
