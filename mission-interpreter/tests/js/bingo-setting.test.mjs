import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";
import EditSync from "../../static/edit-sync.js";

const pageHtml = readFileSync(new URL("../../static/index.html", import.meta.url), "utf8");
const source = pageHtml.slice(
  pageHtml.indexOf("function renderBingoSetting("),
  pageHtml.indexOf("function textSection(")
);
const settle = () => new Promise(resolve => setImmediate(resolve));

function render(fuel, saved = null) {
  const timers = new Map();
  const requests = [];
  let timer = 0;
  const el = (tag, attrs, children = []) => ({
    tag, attrs, children, isConnected: true, textContent: attrs.text || "",
    setAttribute(key, value) { this.attrs[key] = value; },
    addEventListener(name, fn) { this[name] = fn; }
  });
  const slider = runInNewContext(source + "\nrenderBingoSetting", {
    el, EditSync, EDIT_SAVE_DELAY_MS: 1, EDIT_FETCH_TIMEOUT_MS: 5000,
    setTimeout(fn) { timers.set(++timer, fn); return timer; },
    clearTimeout(id) { timers.delete(id); },
    fetch(url, options) {
      return new Promise(resolve => requests.push({
        url, ...JSON.parse(options.body), resolve
      }));
    }
  })({
    key: "mission",
    briefing_run_token: "run",
    loadout: { fuel_kg: fuel },
    bingo_fuel_kg: saved,
    bingo_revision: 0
  });
  const [input, output] = slider.children[1].children;
  return {
    input, output, feedback: slider.children[2], requests,
    move(value) { input.value = value; input.input(); },
    flush() { for (const [id, fn] of timers) { timers.delete(id); fn(); } }
  };
}

test("untouched shows 200 kg with no write and saved zero stays zero", () => {
  const normal = render(800);
  assert.equal(normal.input.value, 25);
  assert.equal(normal.output.textContent, "200 kg");
  normal.flush();
  assert.equal(normal.requests.length, 0);
  assert.equal(render(125).output.textContent, "200 kg");
  assert.equal(render(125).input.value, 100);
  assert.equal(render(null).input.disabled, true);
  assert.equal(render(null).output.textContent, "200 kg");
  assert.equal(render(800, 0).output.textContent, "0 kg");
});

test("input updates kg immediately and coalesces writes in order", async () => {
  const h = render(1001);
  h.move(50);
  assert.equal(h.output.textContent, "501 kg");
  h.flush();
  assert.equal(h.requests[0].url, "/missions/mission/bingo/run");
  assert.equal(h.requests[0].percent, 50);
  h.move(33);
  h.move(0);
  h.flush();
  assert.equal(h.output.textContent, "0 kg");
  assert.equal(h.requests.length, 1);
  h.requests[0].resolve({ ok: true, json: async () => ({ bingo_fuel_kg: 501, bingo_revision: 1 }) });
  await settle();
  assert.equal(h.output.textContent, "0 kg");
  assert.equal(h.requests[1].percent, 0);
  assert.equal(h.requests[1].revision, 1);
  h.requests[1].resolve({ ok: false });
  await settle();
  assert.match(h.feedback.textContent, /could not be saved/);
});



test("only the latest input retries a revision conflict", async () => {
  const h = render(1000);
  h.move(25);
  h.flush();
  h.move(20);
  h.flush();
  h.requests[0].resolve({
    status: 409, json: async () => ({ bingo_fuel_kg: 400, bingo_revision: 1 })
  });
  await settle();
  assert.equal(h.requests.length, 2);
  assert.equal(h.requests[1].percent, 20);
  assert.equal(h.requests[1].revision, 1);
  h.requests[1].resolve({
    status: 409, json: async () => ({ bingo_fuel_kg: 500, bingo_revision: 2 })
  });
  await settle();
  assert.equal(h.requests.length, 3);
  assert.equal(h.requests[2].percent, 20);
  assert.equal(h.requests[2].revision, 2);
  h.requests[2].resolve({
    ok: true, json: async () => ({ bingo_fuel_kg: 200, bingo_revision: 3 })
  });
  await settle();
  assert.equal(h.output.textContent, "200 kg");
  assert.equal(h.feedback.textContent, "");
});
