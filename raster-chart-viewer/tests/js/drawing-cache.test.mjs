import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runInNewContext } from "node:vm";

const source = readFileSync(new URL("../../static/drawing.js", import.meta.url), "utf8");

function viewerFixture() {
  const events = {};
  const keys = {};
  const paint = [];
  const blits = [];
  let zoom = 1;
  let pan = 0;
  let viewportWidth = 500;
  let context = 0;
  const noop = () => {};

  function element() {
    const id = context++;
    const ctx = {
      clearRect: noop, save: noop, restore: noop, scale: noop, setTransform: noop,
      beginPath: noop, moveTo: noop, lineTo: noop, arc: noop,
      fill() { paint.push([id, this.globalCompositeOperation, this.lineWidth]); },
      stroke() { paint.push([id, this.globalCompositeOperation, this.lineWidth]); },
      drawImage(source, ...args) { blits.push({ id, source, args }); }
    };
    return {
      id, style: {}, dataset: {}, children: [], events: {},
      classList: { toggle: noop },
      getBoundingClientRect: () => ({ width: viewportWidth, height: 300 }),
      addEventListener(name, handler) { this.events[name] = handler; },
      appendChild(child) { this.children.push(child); },
      getContext: () => ctx
    };
  }

  const window = {
    addEventListener(name, handler) { keys[name] = handler; },
    localStorage: { getItem: () => null, setItem: noop }
  };
  runInNewContext(source, {
    window, performance, document: { createElement: element },
    OpenSeadragon: { Point: class { constructor(x, y) { this.x = x; this.y = y; } } }
  });
  const canvas = element();
  const toolbar = element();
  const controller = window.PetrobrainDrawing.createController({
    canvas, toolbarContainer: toolbar, viewerElement: element(),
    viewer: {
      addHandler(name, handler) { events[name] = handler; },
      gestureSettingsMouse: {}, gestureSettingsTouch: {}, gestureSettingsPen: {},
      viewport: {
        imageToViewerElementCoordinates: ({ x, y }) => ({ x: x * zoom + pan, y: y * zoom }),
        viewerElementToImageCoordinates: ({ x, y }) => ({ x: (x - pan) / zoom, y: y / zoom })
      }
    }
  });
  controller.setConfig({ layers: { roll_seconds: 0, film_opacity: 0 } });
  controller.onTierOpened("test", "32m");

  return {
    controller, canvas, paint, blits, events,
    select(tool) {
      toolbar.children.find(({ dataset }) => (dataset.color || dataset.tool) === tool).events.click();
    },
    undo() { keys.keydown({ key: "z", ctrlKey: true, preventDefault: noop }); },
    view({ x = pan, scale = zoom, width = viewportWidth, dpr = window.devicePixelRatio || 1 }) {
      pan = x;
      zoom = scale;
      viewportWidth = width;
      window.devicePixelRatio = dpr;
      events["update-viewport"]();
    }
  };
}

test("heavy finished drawing is blitted on pan and rebuilt at new bounds, zoom and DPR", () => {
  const f = viewerFixture();
  const layer = f.controller.hqMergeTarget().layers[0];
  layer.strokes = Array.from({ length: 200 }, () => ({
    color: "red", points: Array.from({ length: 300 }, (_, i) => [i, i])
  }));
  f.view({});
  assert.equal(f.paint.length, 200);
  const bitmap = f.blits.at(-1).source;

  f.view({ x: 13.5 });
  assert.equal(f.paint.length, 200);
  assert.equal(f.blits.at(-1).source, bitmap);
  assert.deepEqual(f.blits.at(-1).args, [114.5, 128, 500, 300, 0, 0, 500, 300]);

  f.view({ x: 200 });
  assert.equal(f.paint.length, 400);
  f.view({ scale: 2 });
  assert.equal(f.paint.length, 600);
  assert.equal(f.paint.at(-1)[2], 32);
  f.view({ width: 600, dpr: 2 });
  assert.equal(f.paint.length, 800);
  assert.deepEqual(f.blits.at(-1).args.slice(2), [1200, 600, 0, 0, 600, 300]);
});

test("live erasing uses a scratch layer and undo refreshes the finished bitmap", () => {
  const f = viewerFixture();
  f.select("red");
  f.controller.beginExternalStroke([5, 5]);
  f.controller.endExternalStroke();
  f.controller.addLayer("Upper layer");
  f.controller.beginExternalStroke([10, 10]);
  f.controller.endExternalStroke();
  const upper = f.blits.at(-1).source;

  f.select("eraser");
  f.paint.length = 0;
  f.events["canvas-press"]({ position: { x: 10, y: 10 } });
  assert.equal(f.paint.length, 1);
  const [scratchId, operation] = f.paint[0];
  assert.equal(operation, "destination-out");
  assert.notEqual(scratchId, upper.id);
  assert.notEqual(scratchId, f.canvas.id);
  assert.equal(f.blits.at(-2).source, upper);
  assert.equal(f.blits.at(-1).source.id, scratchId);

  f.events["canvas-release"]();
  assert.equal(f.paint.at(-1)[0], upper.id);
  assert.equal(f.paint.at(-1)[1], "destination-out");
  f.paint.length = 0;
  f.undo();
  assert.deepEqual(f.paint, [[upper.id, "source-over", 16]]);
});

test("same-ID layer replacement refreshes rendering and oversized views replay directly", () => {
  const f = viewerFixture();
  const store = f.controller.hqMergeTarget();
  const layer = store.layers[0];
  const stroke = { id: "S1", color: "red", points: [[1, 1]] };
  layer.strokes.push(stroke);
  f.view({});
  const oldBitmap = f.blits.at(-1).source;

  store.layers[0] = { ...layer, strokes: [{ ...stroke, points: [[20, 20]] }] };
  f.view({});
  assert.notEqual(f.blits.at(-1).source, oldBitmap);
  assert.equal(f.paint.length, 2);

  const blitCount = f.blits.length;
  f.view({ width: 2000, dpr: 2 });
  assert.equal(f.blits.length, blitCount);
  assert.deepEqual(f.paint.at(-1), [f.canvas.id, "source-over", 16]);
});
