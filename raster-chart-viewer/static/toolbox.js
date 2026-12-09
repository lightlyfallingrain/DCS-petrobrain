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
  var WIDTH_PER_HEIGHT = 1 / 3; // T2: width = height / 3
  var EDGE_MARGIN_PX = 8; // T3: "initially at right edge", a small gap from it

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

  // `pos` ({left, top}, px within the area) moved as little as needed to keep a box of `size`
  // wholly inside an area `areaWidth` x `areaHeight`. A box wider than the area sits at its left.
  function clampToolboxPosition(pos, size, areaWidth, areaHeight) {
    if (!pos || !size || !isFiniteNumber(pos.left) || !isFiniteNumber(pos.top)) {
      return null;
    }
    var maxLeft = Math.max(0, areaWidth - size.width);
    var maxTop = Math.max(0, areaHeight - size.height);
    return {
      left: Math.min(Math.max(pos.left, 0), maxLeft),
      top: Math.min(Math.max(pos.top, 0), maxTop)
    };
  }

  // T3: the first position -- at the right edge, vertically centred.
  function initialToolboxPosition(size, areaWidth, areaHeight) {
    if (!size) {
      return null;
    }
    return clampToolboxPosition(
      { left: areaWidth - size.width - EDGE_MARGIN_PX, top: (areaHeight - size.height) / 2 },
      size,
      areaWidth,
      areaHeight
    );
  }

  var core = {
    HEIGHT_FRACTION: HEIGHT_FRACTION,
    WIDTH_PER_HEIGHT: WIDTH_PER_HEIGHT,
    EDGE_MARGIN_PX: EDGE_MARGIN_PX,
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

      function layout() {
        var rect = area.getBoundingClientRect();
        var size = toolboxSize(rect.height);
        if (!size) {
          return;
        }
        pos = pos ? clampToolboxPosition(pos, size, rect.width, rect.height) : initialToolboxPosition(size, rect.width, rect.height);
        box.style.width = size.width + "px";
        box.style.height = size.height + "px";
        box.style.left = rect.left + pos.left + "px";
        box.style.top = rect.top + pos.top + "px";
        if (typeof options.onLayout === "function" && size.width !== lastWidth) {
          lastWidth = size.width;
          options.onLayout();
        }
      }
      var lastWidth = null;

      box.addEventListener("pointerdown", function (e) {
        if (e.pointerType === "mouse" && e.button !== 0) {
          return;
        }
        // T4: the tool buttons and layer rows inside the box work as before; only the box itself
        // (its background and gaps) drags it.
        if (e.target !== box && e.target.closest && e.target.closest("button, input, select, label, .layer-row")) {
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

      layout();
      return { layout: layout };
    };
  }

  if (typeof module !== "undefined" && module.exports) {
    module.exports = core;
  }
  if (typeof window !== "undefined") {
    window.PetrobrainToolbox = core;
  }
})();
