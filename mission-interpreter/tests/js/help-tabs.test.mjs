import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const page = readFileSync(new URL("../../static/index.html", import.meta.url), "utf8");
const source = page.slice(page.indexOf("function initVerticalTabs("), page.indexOf("function el("));

function openBriefing() {
  const nodes = {};
  const requests = [];
  const mapPlacement = [];
  const frameLoads = [];
  const window = { scrollY: 0, scrollTo(x, y) { this.scrollY = y; } };
  const attrsOf = tag => Object.fromEntries(
    Array.from(tag.matchAll(/([\w-]+)="([^"]*)"/g), match => match.slice(1))
  );
  function makeFrame(tag = "") {
    const attrs = attrsOf(tag);
    return {
      dataset: { src: attrs["data-src"] },
      hasAttribute(name) { return name in attrs; },
      set src(value) { attrs.src = value; frameLoads.push(value); },
      get src() { return attrs.src; }
    };
  }
  for (const id of ["page-tabs", "help-tabs"]) {
    const nav = page.match(new RegExp(`<nav [^>]*id="${id}"[^>]*>([\\s\\S]*?)</nav>`))[1];
    const tabs = Array.from(nav.matchAll(/<button[^>]+role="tab"[^>]*>([^<]+)<\/button>/g), match => {
      const attrs = attrsOf(match[0]);
      const tab = {
        id: attrs.id,
        label: match[1],
        tabIndex: Number(attrs.tabindex),
        focus() {},
        getAttribute(name) { return attrs[name]; },
        setAttribute(name, value) { attrs[name] = value; },
        addEventListener(name, callback) { this[name] = callback; }
      };
      nodes[tab.id] = tab;
      const panelId = attrs["aria-controls"];
      const panel = page.match(new RegExp(`<section [^>]*id="${panelId}"[^>]*>`))[0];
      nodes[panelId] = { hidden: /\bhidden>/.test(panel) };
      if (id === "help-tabs") {
        const frame = makeFrame(page.slice(page.indexOf(panel) + panel.length).match(/<iframe[^>]+>/)[0]);
        nodes[panelId].querySelector = () => frame;
      }
      return tab;
    });
    nodes[id] = {
      labels: tabs.map(tab => tab.label),
      querySelectorAll: () => tabs,
      querySelector: () => tabs.find(tab => tab.getAttribute("aria-selected") === "true")
    };
  }
  nodes["map-note"] = { replaceWith(frame) { this.frame = frame; } };
  runInNewContext(source, {
    document: { getElementById: id => nodes[id], createElement: () => makeFrame() },
    window,
    placeNavCard() { mapPlacement.push(!nodes["panel-map"].hidden); },
    briefLoaded: Promise.resolve(null),
    fetch(path) {
      requests.push(path);
      return Promise.resolve({ json: () => ({ chart_viewer_url: "http://chart.test/" }) });
    },
    chartViewerSrc: url => url
  });
  return { nodes, window, requests, frameLoads, mapPlacement };
}

function key(tab, key) {
  let handled = false;
  tab.keydown({ key, preventDefault() { handled = true; } });
  assert.equal(handled, true);
}

test("Help opens Command Map first and retains loaded topics and Briefing scroll", () => {
  const { nodes, window, frameLoads, mapPlacement, requests } = openBriefing();
  assert.deepEqual(nodes["page-tabs"].labels, ["Briefing", "Map", "Help"]);
  assert.deepEqual(nodes["help-tabs"].labels, ["Command Map", "Formation"]);
  assert.deepEqual(frameLoads, []);
  window.scrollY = 480;
  key(nodes["tab-briefing"], "End");
  assert.equal(nodes["panel-help"].hidden, false);
  assert.equal(nodes["panel-briefing"].hidden, true);
  assert.equal(nodes["panel-command-map"].hidden, false);
  assert.deepEqual(frameLoads, ["/help/command-map"]);

  key(nodes["tab-command-map"], "ArrowDown");
  assert.equal(nodes["panel-command-map"].hidden, true);
  assert.equal(nodes["panel-formation"].hidden, false);
  assert.equal(nodes["tab-command-map"].tabIndex, -1);
  assert.equal(nodes["tab-formation"].tabIndex, 0);
  assert.equal(nodes["tab-help"].getAttribute("aria-selected"), "true");
  assert.deepEqual(frameLoads, ["/help/command-map", "/help/formation"]);
  assert.deepEqual(mapPlacement, [false]);
  assert.deepEqual(requests, []);

  key(nodes["tab-help"], "Home");
  assert.equal(window.scrollY, 480);
  nodes["tab-help"].click();
  assert.equal(nodes["panel-formation"].hidden, false);
  key(nodes["tab-formation"], "ArrowUp");
  assert.equal(nodes["panel-command-map"].hidden, false);
  assert.deepEqual(frameLoads, ["/help/command-map", "/help/formation"]);
});

test("switching between Map and Help keeps the existing map frame", async () => {
  const { nodes, requests, mapPlacement } = openBriefing();
  nodes["tab-map"].click();
  await new Promise(resolve => setImmediate(resolve));
  const original = nodes["map-note"].frame;
  assert.equal(original.src, "http://chart.test/");
  nodes["tab-help"].click();
  assert.equal(nodes["panel-map"].hidden, true);
  nodes["tab-map"].click();
  assert.equal(nodes["panel-help"].hidden, true);
  assert.equal(nodes["map-note"].frame, original);
  assert.deepEqual(requests, ["/page-config"]);
  assert.deepEqual(mapPlacement, [true, false, true]);
});
