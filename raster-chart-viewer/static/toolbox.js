"use strict";

// RC-3: the toolbox on screen. Video game add-on context -- part of a browser viewer for DCS
// World's own RasterCharts, nothing here touches real hardware.
//
// User, 2026-12-09 (toolbox-spec.md T1-T3): "add tool box on screen - brown rectangle, with
// rounded corners - height 60% screen height - width toolbox_height/3 - floating position,
// initially at right edge". The concept (docs/acceptance/2026-12-08-rc3-ui-concept.md): tools are
// later dragged out of the box onto the chart and back. This stage is the box only.
//
// The box lies on the screen, not the chart: it does not pan or zoom. It is a DOM element outside
// #chart-area, so a press on it never reaches OpenSeadragon or chart-tools.js's capture listener
// (which would otherwise grab a tool lying under the box). Dragging it moves it; it is always
// kept wholly inside the chart area.
//
// Same two-layer shape as the other modules: a pure core (size and position maths) exported for
// `node --test`; DOM wiring built only when a browser `document` exists.
(function () {
  "use strict";

  var HEIGHT_FRACTION = 0.6; // T2: 60% of the chart area's height
  var WIDTH_PER_HEIGHT = 0.7 / 3; // T2: width = height / 3; T19 (user, 2026-12-09: "toolbox width *= .7")
  var EDGE_MARGIN_PX = 8; // T3: "initially at right edge", a small gap from it
  // T9 (user, 2026-12-09: "tool box can be pushed out of screen area in horizontal direction.
  // 30% (configurable) of it's width must always remain visible."): tools-config.json
  // `toolbox.min_visible_fraction`, bounded so the box can never be lost or pinned.
  var DEFAULT_MIN_VISIBLE_FRACTION = 0.3;
  var MIN_VISIBLE_FRACTION_LO = 0.05;
  var MIN_VISIBLE_FRACTION_HI = 1;

  function isFiniteNumber(value) {
    return typeof value === "number" && isFinite(value);
  }

  // The box's size (CSS px) for a chart area `areaHeight` px tall. Null for a non-finite or
  // non-positive height.
  function toolboxSize(areaHeight) {
    if (!isFiniteNumber(areaHeight) || areaHeight <= 0) {
      return null;
    }
    var height = areaHeight * HEIGHT_FRACTION;
    return { width: height * WIDTH_PER_HEIGHT, height: height };
  }

  // The visible-width fraction from a parsed tools-config.json object's optional `toolbox`.
  // Returns {fraction, error}; invalid -> the default with the reason.
  function minVisibleFractionFromConfig(config) {
    if (!config || typeof config !== "object" || config.toolbox === undefined) {
      return { fraction: DEFAULT_MIN_VISIBLE_FRACTION, error: null };
    }
    var t = config.toolbox;
    if (!t || typeof t !== "object" || Array.isArray(t)) {
      return { fraction: DEFAULT_MIN_VISIBLE_FRACTION, error: "toolbox must be an object" };
    }
    var f = t.min_visible_fraction === undefined ? DEFAULT_MIN_VISIBLE_FRACTION : t.min_visible_fraction;
    if (!isFiniteNumber(f) || f < MIN_VISIBLE_FRACTION_LO || f > MIN_VISIBLE_FRACTION_HI) {
      return {
        fraction: DEFAULT_MIN_VISIBLE_FRACTION,
        error: "toolbox.min_visible_fraction must be a number from " + MIN_VISIBLE_FRACTION_LO + " to " + MIN_VISIBLE_FRACTION_HI
      };
    }
    return { fraction: f, error: null };
  }

  // `pos` ({left, top}, px within the area) moved as little as needed to keep a box of `size`
  // inside an area `areaWidth` x `areaHeight`: wholly inside vertically; horizontally at least
  // `minVisibleFraction` of its width on screen (T9; default DEFAULT_MIN_VISIBLE_FRACTION).
  function clampToolboxPosition(pos, size, areaWidth, areaHeight, minVisibleFraction) {
    if (!pos || !size || !isFiniteNumber(pos.left) || !isFiniteNumber(pos.top)) {
      return null;
    }
    var f = isFiniteNumber(minVisibleFraction) ? minVisibleFraction : DEFAULT_MIN_VISIBLE_FRACTION;
    var visible = size.width * f;
    var minLeft = visible - size.width;
    var maxLeft = Math.max(minLeft, areaWidth - visible);
    var maxTop = Math.max(0, areaHeight - size.height);
    return {
      left: Math.min(Math.max(pos.left, minLeft), maxLeft),
      top: Math.min(Math.max(pos.top, 0), maxTop)
    };
  }

  // T3/T28: the first position -- the bottom-right corner, wholly on screen.
  function initialToolboxPosition(size, areaWidth, areaHeight) {
    if (!size) {
      return null;
    }
    return clampToolboxPosition(
      // T28 (user, 2026-12-10: "tool box default initial location bottom right corner, fully
      // visible"): in the bottom-right corner, a small gap from both edges.
      { left: areaWidth - size.width - EDGE_MARGIN_PX, top: areaHeight - size.height - EDGE_MARGIN_PX },
      size,
      areaWidth,
      areaHeight
    );
  }

  // T18 (user, 2026-12-09: "clear tools: swap button for a drawing - drawing: the tools in a
  // trash bin"): a bin with a ruler, the rose's rim and a harppi leg sticking out of it, drawn
  // into `canvas` at its CSS width, TRASH_HEIGHT_PX tall. Browser only.
  var TRASH_HEIGHT_PX = 52;
  var TRASH_DESIGN_WIDTH_PX = 100;
  function drawTrashBin(canvas) {
    var w = canvas && canvas.clientWidth;
    if (!(w > 0)) {
      return;
    }
    // T21: drawn for a 100 px wide box and scaled with the box, like the other pictures.
    var k = w / TRASH_DESIGN_WIDTH_PX;
    var h = TRASH_HEIGHT_PX * k;
    var dpr = window.devicePixelRatio || 1;
    canvas.style.height = h + "px";
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(h * dpr));
    var c = canvas.getContext("2d");
    c.setTransform(dpr * k, 0, 0, dpr * k, 0, 0);
    c.clearRect(0, 0, TRASH_DESIGN_WIDTH_PX, TRASH_HEIGHT_PX);
    w = TRASH_DESIGN_WIDTH_PX;
    h = TRASH_HEIGHT_PX;
    var cx = w / 2;
    var top = 20;
    var binW = 40;
    c.lineWidth = 1;
    c.strokeStyle = "rgba(30, 30, 30, 0.85)";
    // T25 (user, 2026-12-10: "pens, eraser, trashcan - them too, same stylishing"): a dented,
    // chipped Soviet painted-tin bin in faded green, holding the worn drafting tools (amber
    // celluloid ruler and rose, nickel harppi leg).
    var wear = typeof window !== "undefined" ? window.PetrobrainWear : null;
    // Behind the bin's front: the tools.
    c.beginPath(); // the rose's rim
    c.arc(cx + 8, top + 4, 13, Math.PI, 2 * Math.PI);
    c.fillStyle = "rgba(226, 192, 110, 0.95)";
    c.fill();
    c.stroke();
    c.save(); // the ruler, tilted
    c.translate(cx - 6, top - 2);
    c.rotate(-0.5);
    c.beginPath();
    c.rect(-4, -16, 8, 26);
    c.fillStyle = "rgba(236, 206, 128, 0.97)";
    c.fill();
    c.stroke();
    for (var k = -13; k < 8; k += 4) {
      c.beginPath();
      c.moveTo(-4, k);
      c.lineTo(-1, k);
      c.stroke();
    }
    c.restore();
    c.save(); // a harppi leg
    c.translate(cx + 14, top);
    c.rotate(0.45);
    c.fillStyle = "rgba(190, 186, 174, 0.97)";
    c.fillRect(-2, -18, 4, 18);
    c.strokeRect(-2, -18, 4, 18);
    c.restore();
    // The bin: a tapered, slightly dented body with ribs, and a lid.
    c.beginPath();
    c.moveTo(cx - binW / 2, top);
    c.lineTo(cx + binW / 2, top);
    c.lineTo(cx + binW / 2 - 5, h - 2);
    c.quadraticCurveTo(cx + 2, h - 3.5, cx - binW / 2 + 5, h - 2);
    c.lineTo(cx - binW / 2 + 1.5, top + 14);
    c.lineTo(cx - binW / 2 + 0.5, top + 18); // a dent
    c.closePath();
    var paint = c.createLinearGradient(cx - binW / 2, 0, cx + binW / 2, 0);
    paint.addColorStop(0, "rgba(78, 96, 72, 0.98)");
    paint.addColorStop(0.45, "rgba(112, 132, 100, 0.98)");
    paint.addColorStop(1, "rgba(66, 82, 60, 0.98)");
    c.fillStyle = paint;
    c.fill();
    if (wear) {
      wear.fillPath(c, "metal", cx - binW / 2, top, 0, 60, 1);
    }
    c.stroke();
    c.beginPath();
    c.rect(cx - binW / 2 - 3, top - 3, binW + 6, 4);
    c.fillStyle = "rgba(96, 116, 86, 0.98)";
    c.fill();
    if (wear) {
      wear.fillPath(c, "metal", cx - binW / 2, top - 3, 0, 60, 1);
    }
    c.stroke();
    c.strokeStyle = "rgba(40, 50, 36, 0.9)";
    for (var r = -1; r <= 1; r++) {
      c.beginPath();
      c.moveTo(cx + r * 10, top + 5);
      c.lineTo(cx + r * 8, h - 6);
      c.stroke();
    }
  }

  var core = {
    drawTrashBin: drawTrashBin,
    HEIGHT_FRACTION: HEIGHT_FRACTION,
    WIDTH_PER_HEIGHT: WIDTH_PER_HEIGHT,
    EDGE_MARGIN_PX: EDGE_MARGIN_PX,
    DEFAULT_MIN_VISIBLE_FRACTION: DEFAULT_MIN_VISIBLE_FRACTION,
    minVisibleFractionFromConfig: minVisibleFractionFromConfig,
    toolboxSize: toolboxSize,
    clampToolboxPosition: clampToolboxPosition,
    initialToolboxPosition: initialToolboxPosition
  };

  if (typeof document !== "undefined" && typeof window !== "undefined") {
    // `options`: {element: the box (positioned fixed by CSS), areaElement: #chart-area}.
    core.createToolbox = function (options) {
      var box = options.element;
      var area = options.areaElement;
      var pos = null; // {left, top} within the area, px
      var drag = null; // {pointerId, dx, dy}
      var minVisibleFraction = DEFAULT_MIN_VISIBLE_FRACTION; // T9; replaced by setConfig

      function layout() {
        var rect = area.getBoundingClientRect();
        var size = toolboxSize(rect.height);
        if (!size) {
          return;
        }
        // T21 (user, 2026-12-10: "I like it's on screen width now. Make height suitable to fit the
        // tools but not have extra"): the width stays T2/T19's share of the map height; the
        // height is the contents' own, capped at the map height (the box scrolls past that).
        // The pictures are redrawn first (their heights follow the width), then the box is
        // measured and placed.
        box.style.width = size.width + "px";
        box.style.height = "auto";
        box.style.maxHeight = rect.height + "px";
        if (typeof options.onLayout === "function" && size.width !== lastWidth) {
          lastWidth = size.width;
          options.onLayout();
        }
        var actual = { width: size.width, height: Math.min(box.offsetHeight || size.height, rect.height) };
        pos = pos
          ? clampToolboxPosition(pos, actual, rect.width, rect.height, minVisibleFraction)
          : initialToolboxPosition(actual, rect.width, rect.height);
        box.style.left = rect.left + pos.left + "px";
        box.style.top = rect.top + pos.top + "px";
      }
      var lastWidth = null;

      box.addEventListener("pointerdown", function (e) {
        if (e.pointerType === "mouse" && e.button !== 0) {
          return;
        }
        // T4: the tool buttons and layer rows inside the box work as before; only the box itself
        // (its background and gaps) drags it.
        if (e.target !== box && e.target.closest && e.target.closest("button, input, select, label, .layer-row, .tool-preview, .pen-pick, .mode-pick, .trash-pick")) {
          return;
        }
        var rect = area.getBoundingClientRect();
        drag = { pointerId: e.pointerId, dx: e.clientX - rect.left - pos.left, dy: e.clientY - rect.top - pos.top };
        box.setPointerCapture(e.pointerId);
        box.classList.add("dragging");
        e.preventDefault();
      });
      box.addEventListener("pointermove", function (e) {
        if (!drag || e.pointerId !== drag.pointerId) {
          return;
        }
        var rect = area.getBoundingClientRect();
        pos = { left: e.clientX - rect.left - drag.dx, top: e.clientY - rect.top - drag.dy };
        layout();
      });
      function endDrag(e) {
        if (drag && e.pointerId === drag.pointerId) {
          drag = null;
          box.classList.remove("dragging");
        }
      }
      box.addEventListener("pointerup", endDrag);
      box.addEventListener("pointercancel", endDrag);
      window.addEventListener("resize", layout);
      // T21: a picture redrawn later (config load, pen colour) changes the box's height; keep it
      // on screen.
      if (typeof ResizeObserver === "function") {
        var lastHeight = null;
        new ResizeObserver(function () {
          if (box.offsetHeight !== lastHeight) {
            lastHeight = box.offsetHeight;
            layout();
          }
        }).observe(box);
      }

      layout();
      return {
        layout: layout,
        // T9: apply a parsed tools-config.json object's optional `toolbox`.
        setConfig: function (config) {
          var result = minVisibleFractionFromConfig(config);
          if (result.error) {
            console.warn("tools-config.json: " + result.error + "; using " + DEFAULT_MIN_VISIBLE_FRACTION);
          }
          minVisibleFraction = result.fraction;
          layout();
        }
      };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainToolbox = core;
  }
})();
