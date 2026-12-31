#!/usr/bin/env node
// render_probe.mjs — measure a running page in headless Chrome, the things no source scan can see.
//
//   node render_probe.mjs <url> [--widths 1440,768,390] [--text PX] [--json] [--strict] [--out DIR] [--slice PX] [--photos] [--timeout SECONDS]
//                             [--text PX]   the size of the text the person chose in the browser (16 is the usual one, 32 is
//                             twice that). A page made in rem follows it, and that is where menus and buttons stop fitting.
//                             [--slice PX]   with --out, cut a longer page into pictures of that height, six at most: a picture
//                             much taller than wide is made small before a model looks at it.
//                             [--photos]   only the pictures, in half the time: nothing is measured, so the report has no findings.
//                             [--delay <url-substring>=<ms> ...]   hold matching requests (a client fetch, an RSC
//                             request), so the skeleton waiting for them stays on screen long enough to be measured.
//                             It delays the data, not the network: network throttling delays the first byte, and
//                             data that arrives within that window comes with the page — the skeleton never paints.
//   node render_probe.mjs --find-browser
//
// shadscan, check.py and the design lint read source. This opens the page and measures it at each width:
//   overflow-x      the page is wider than the viewport, with the outermost elements causing it      FAIL
//   headline-lines  a heading wraps to more than two lines (h1 FAIL, h2–h6 WARN)                      FAIL/WARN
//   reduced-hidden  text visible normally stays invisible with prefers-reduced-motion: reduce          FAIL
//   font-fallback   a declared @font-face used on the page failed to load                              WARN
//   broken-image    an <img> finished loading with no picture                                          FAIL
//   sidebar-phone   on a phone (≤ 480px) a sidebar covers more than 30% of the width                   FAIL
//   layout-shift    the page jumps while it loads — a block (often a skeleton) that is not the size of what
//                   replaces it: CLS (worst session window, as web-vitals) > 0.05 WARN, > 0.1 FAIL, with the
//                   elements that moved and the block that pushed them
// The report also lists every shadcn <Skeleton> (data-slot="skeleton") that was painted, with its first box: proof
// that a skeleton was on screen at all — a CLS of 0 with no skeleton seen says nothing about its size.
//
// Adapted from the idea of taste-skill v2's inspector (Leonxlnx/taste-skill, MIT) — not its code and not its rules —
// with one deliberate difference: it serves no files. Give it the dev server's URL (or a file:// path); a probe that
// served the working directory would expose .env to every script on the page.
//
// Zero dependencies: Node >= 22 (built-in WebSocket) and an installed Chrome, Chromium or Edge (CHROME_PATH to choose).
// A throwaway profile, removed on exit; nothing written outside --out. A measurement: exit 0, unless --strict and a
// FAIL (1). Exit 2 bad input, 3 the environment (no browser, Node too old, the browser would not start), 4 the page
// (cannot load, timed out, crashed) — so "environment missing, skip" is never confused with a broken run.

import { spawn } from "node:child_process";
import { existsSync, mkdtempSync, rmSync, mkdirSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const USAGE = "usage: node render_probe.mjs <http(s):// or file:// url> [--widths 1440,768,390] [--text PX] [--json] [--strict] [--out DIR] [--slice PX] [--photos] [--timeout SECONDS] [--delay <url-substring>=<ms>]";
// web-vitals: CLS <= 0.1 is "good". dev-flow's target for a measured skeleton is 0.05.
const CLS_WARN = 0.05, CLS_FAIL = 0.1;
const SETTLE_MS = 500;
const MAX_SLICES = 6;
// A cold `next dev` compile of a first route can take well over 30 s; the default leaves room for it.
const DEFAULT_TIMEOUT_S = 60;

class PageError extends Error {}  // exit 4: the page, not the machine

function fail(code, message) {
  process.stderr.write(message + "\n");
  process.exit(code);
}

function parseArgs(argv) {
  const opts = { widths: [1440, 768, 390], json: false, strict: false, out: null, url: null, findBrowser: false,
    timeoutMs: DEFAULT_TIMEOUT_S * 1000, delays: [], text: null, slice: null, photos: false };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "--json") opts.json = true;
    else if (a === "--strict") opts.strict = true;
    else if (a === "--find-browser") opts.findBrowser = true;
    else if (a === "--widths") opts.widths = String(argv[++i] || "").split(",").map(Number).filter((n) => n > 0);
    else if (a === "--out") opts.out = argv[++i];
    else if (a === "--text") {
      opts.text = Number(argv[++i]);
      if (!(opts.text >= 9 && opts.text <= 72)) fail(2, "--text is the browser's text size in pixels, 9 to 72: 16 is the usual one, 32 twice that");
    }
    else if (a === "--photos") opts.photos = true;
    else if (a === "--slice") {
      opts.slice = Number(argv[++i]);
      if (!(Number.isInteger(opts.slice) && opts.slice >= 200)) fail(2, "--slice is a height in pixels, 200 or more");
    }
    else if (a === "--delay") {
      const m = String(argv[++i] || "").match(/^(.+)=(\d+)$/);
      if (!m) fail(2, "--delay takes <url-substring>=<ms>, e.g. --delay /api/orders=800");
      opts.delays.push({ pattern: m[1], ms: Number(m[2]) });
    }
    else if (a === "--timeout") {
      const s = Number(argv[++i]);
      if (!(s > 0)) fail(2, "--timeout needs a number of seconds");
      opts.timeoutMs = s * 1000;
    }
    else if (a === "-h" || a === "--help") { process.stdout.write(USAGE + "\n"); process.exit(0); }
    else if (!opts.url) opts.url = a;
    else fail(2, `unexpected argument: ${a}\n${USAGE}`);
  }
  return opts;
}

function findBrowser() {
  if (process.env.CHROME_PATH) return existsSync(process.env.CHROME_PATH) ? process.env.CHROME_PATH : null;
  const candidates = [
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser",
    "/snap/bin/chromium", "/usr/bin/microsoft-edge",
    "/opt/pw-browsers/chromium",  // Claude's cloud sessions
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe",
  ];
  return candidates.find((p) => existsSync(p)) || null;
}

// ─── a minimal CDP client over the browser's WebSocket ──────────────────────────────────────────────────────────

function launch(browser, seconds) {
  const profile = mkdtempSync(join(tmpdir(), "render-probe-"));
  const child = spawn(browser, [
    "--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`,
    "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars",
    "--mute-audio", "--disable-breakpad", "--disable-crash-reporter",
    // As root, in a container, Chrome does not start with its sandbox. Anywhere else it stays on.
    ...(process.getuid?.() === 0 ? ["--no-sandbox"] : []), "about:blank",
    // Its own process group: Chrome's helpers (zygote, GPU, crashpad) outlive the main process on Linux and keep
    // writing into the profile; the cleanup signals the whole group.
  ], { stdio: ["ignore", "ignore", "pipe"], detached: process.platform !== "win32" });
  const exited = new Promise((resolve) => child.once("exit", resolve));
  // Chrome's helpers keep writing into the profile for a moment after the main process dies: wait for the exit,
  // then remove with retries — an immediate rmSync left `Default/Reporting and NEL-journal` behind in 2 of 20 runs.
  const signal = (sig) => {
    try { process.platform === "win32" ? child.kill(sig) : process.kill(-child.pid, sig); } catch {}
  };
  const cleanup = async () => {
    if (child.exitCode === null && child.signalCode === null) {
      signal("SIGTERM");
      await Promise.race([exited, new Promise((r) => setTimeout(r, 3000))]);
    }
    signal("SIGKILL");  // whatever of the group is still alive
    // Remove until it is gone: a helper finishing its last write can recreate a file after the first pass.
    for (let i = 0; i < 20 && existsSync(profile); i++) {
      try { rmSync(profile, { recursive: true, force: true, maxRetries: 3, retryDelay: 50 }); } catch {}
      if (existsSync(profile)) await new Promise((r) => setTimeout(r, 150));
    }
  };
  const ws = new Promise((resolve, reject) => {
    let buf = "";
    const timer = setTimeout(() => reject(Object.assign(new Error(`the browser did not open a DevTools socket within ${seconds}s`), { silent: true })), seconds * 1000);
    child.stderr.on("data", (d) => {
      buf += d;
      const m = buf.match(/DevTools listening on (ws:\/\/\S+)/);
      if (m) { clearTimeout(timer); resolve(m[1]); }
    });
    child.on("error", (e) => { clearTimeout(timer); reject(e); });
    child.on("exit", (code) => { clearTimeout(timer); reject(new Error(`the browser exited (${code}) before it was ready`)); });
  });
  return { ws, cleanup };
}

function connect(url) {
  const sock = new WebSocket(url);
  let nextId = 1;
  const pending = new Map();
  const listeners = [];
  sock.onmessage = (ev) => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(msg.error.message)) : resolve(msg.result);
    } else if (msg.method) {
      for (const l of listeners) l(msg);
    }
  };
  const ready = new Promise((resolve, reject) => { sock.onopen = resolve; sock.onerror = () => reject(new Error("cannot reach the DevTools socket")); });
  // A browser that crashes closes the socket: every call still waiting fails instead of hanging the probe.
  sock.onclose = () => {
    for (const { reject } of pending.values()) reject(new PageError("the browser closed the DevTools connection"));
    pending.clear();
  };
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = nextId++;
    pending.set(id, { resolve, reject });
    sock.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
  const once = (method, sessionId, timeoutMs) => new Promise((resolve, reject) => {
    const timer = setTimeout(() => reject(new PageError(`timed out after ${timeoutMs / 1000}s waiting for ${method}`)), timeoutMs);
    const l = (msg) => {
      if (msg.method === method && msg.sessionId === sessionId) {
        clearTimeout(timer);
        listeners.splice(listeners.indexOf(l), 1);
        resolve(msg.params);
      }
    };
    listeners.push(l);
  });
  const on = (method, fn) => listeners.push((msg) => { if (msg.method === method) fn(msg); });
  return { ready, send, once, on, close: () => sock.close() };
}

// Installed before any page script (Page.addScriptToEvaluateOnNewDocument): every frame for 15 s, record each shadcn
// <Skeleton> (data-slot="skeleton") the first time it is painted, with its box. By measure time the skeletons are gone.
const SKELETON_TRACKER = `(() => {
  const seen = new Map();
  window.__probeSkeletons = seen;
  const path = (el) => { const p = []; for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
    if (e.id) { p.unshift(e.tagName.toLowerCase() + "#" + e.id); break; }
    const i = e.parentElement ? [...e.parentElement.children].indexOf(e) + 1 : 1;
    p.unshift(e.tagName.toLowerCase() + ":nth-child(" + i + ")"); } return p.join(" > "); };
  const start = performance.now();
  const tick = () => {
    for (const el of document.querySelectorAll('[data-slot="skeleton"]')) {
      const r = el.getBoundingClientRect();
      const k = path(el);
      if (r.width > 0 && r.height > 0 && !seen.has(k)) seen.set(k, { el: k, width: Math.round(r.width), height: Math.round(r.height) });
    }
    if (performance.now() - start < 15000) requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
})();`;

// ─── what runs in the page ──────────────────────────────────────────────────────────────────────────────────────
// Kept as one function so it is evaluated, not injected as a script tag: the page's CSP does not apply to it.

async function measureInPage() {
  const vw = window.innerWidth;
  // The comparison key between the normal and the reduced-motion load: tag + position only. Classes change with
  // state (a reveal script adds `.in` only when motion is allowed), so a key with classes never matches across loads.
  const key = (el) => {
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      if (e.id) { parts.unshift(`#${e.id}`); break; }
      const i = e.parentElement ? [...e.parentElement.children].indexOf(e) + 1 : 1;
      parts.unshift(`${e.tagName.toLowerCase()}:nth-child(${i})`);
    }
    return parts.join(">");
  };
  const path = (el) => {
    const parts = [];
    for (let e = el; e && e.nodeType === 1 && e !== document.documentElement; e = e.parentElement) {
      let s = e.tagName.toLowerCase();
      if (e.id) { parts.unshift(`${s}#${e.id}`); break; }
      if (e.classList.length) s += "." + [...e.classList].slice(0, 2).join(".");
      const sib = e.parentElement ? [...e.parentElement.children].filter((c) => c.tagName === e.tagName) : [];
      if (sib.length > 1) s += `:nth-of-type(${sib.indexOf(e) + 1})`;
      parts.unshift(s);
    }
    return parts.join(" > ");
  };
  const hiddenByAncestor = (el) => {
    for (let e = el; e; e = e.parentElement) {
      const cs = getComputedStyle(e);
      if (cs.display === "none" || cs.visibility === "hidden" || e.getAttribute("aria-hidden") === "true" || e.hidden) return true;
    }
    return false;
  };
  const opacity = (el) => {
    let o = 1;
    for (let e = el; e; e = e.parentElement) o *= parseFloat(getComputedStyle(e).opacity);
    return o;
  };
  const clippedX = (el) => {
    for (let e = el.parentElement; e && e !== document.body; e = e.parentElement) {
      const ox = getComputedStyle(e).overflowX;
      if (ox !== "visible") return true;
    }
    return false;
  };
  const ownText = (el) => [...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim().length > 1);

  // overflow-x: outermost elements whose box crosses the right edge, outside any element that clips them
  const pageWidth = Math.max(document.documentElement.scrollWidth, document.body ? document.body.scrollWidth : 0);
  const culprits = [];
  if (pageWidth > vw + 1) {
    for (const el of document.body.querySelectorAll("*")) {
      const r = el.getBoundingClientRect();
      if (r.width === 0 || r.right <= vw + 1 || hiddenByAncestor(el) || clippedX(el)) continue;
      if (getComputedStyle(el).position === "fixed" && r.left >= vw) continue; // parked off-canvas
      if (culprits.some((c) => c.contains(el))) continue;
      culprits.push(el);
    }
  }

  // headings: count distinct line boxes of the text
  const headings = [];
  for (const h of document.querySelectorAll("h1, h2, h3, h4, h5, h6")) {
    if (hiddenByAncestor(h) || !h.textContent.trim()) continue;
    // Lines from the heading's text only, clustered by half a line height: an inline icon or a small badge makes
    // line boxes of different heights, and a Set of rounded tops counted a two-line h1 with both as five lines.
    const cs = getComputedStyle(h);
    const lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
    const tops = [];
    const walker = document.createTreeWalker(h, NodeFilter.SHOW_TEXT);
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      if (!n.textContent.trim()) continue;
      const range = document.createRange();
      range.selectNodeContents(n);
      for (const r of range.getClientRects()) if (r.width > 1) tops.push(r.top + r.height / 2);
    }
    tops.sort((a, b) => a - b);
    let lines = 0, last = -Infinity;
    for (const y of tops) { if (y - last > lh * 0.5) { lines++; last = y; } }
    headings.push({ tag: h.tagName.toLowerCase(), lines, text: h.textContent.trim().slice(0, 60), el: path(h) });
  }

  // text elements and their visibility, keyed by path (compared across the normal and the reduced-motion load)
  const text = {};
  for (const el of document.body.querySelectorAll("*")) {
    if (!ownText(el) || hiddenByAncestor(el)) continue;
    const r = el.getBoundingClientRect();
    if (r.width === 0 || r.height === 0) continue;
    text[key(el)] = { visible: opacity(el) >= 0.05, label: path(el) };
  }

  // fonts that failed and are in use
  const usedFamilies = new Set();
  for (const el of document.body.querySelectorAll("*")) {
    if (!ownText(el) || hiddenByAncestor(el)) continue;
    const first = getComputedStyle(el).fontFamily.split(",")[0].trim().replace(/^["']|["']$/g, "");
    usedFamilies.add(first.toLowerCase());
  }
  const failedFonts = [...document.fonts]
    .filter((f) => f.status === "error" && usedFamilies.has(f.family.replace(/^["']|["']$/g, "").toLowerCase()))
    .map((f) => f.family.replace(/^["']|["']$/g, ""));

  const brokenImages = [...document.images]
    .filter((img) => img.complete && img.naturalWidth === 0 && (img.currentSrc || img.src) && !hiddenByAncestor(img))
    .map((img) => `${path(img)} (${(img.currentSrc || img.src).slice(0, 80)})`);

  const sidebars = [];
  if (vw <= 480) {
    for (const el of document.querySelectorAll('aside, [data-sidebar="sidebar"], [role="complementary"]')) {
      const r = el.getBoundingClientRect();
      if (hiddenByAncestor(el) || r.width === 0 || r.right <= 0 || r.left >= vw || opacity(el) < 0.05) continue;
      const visible = Math.min(r.right, vw) - Math.max(r.left, 0);
      if (visible > 0.3 * vw) sidebars.push({ el: path(el), share: Math.round((100 * visible) / vw) });
    }
  }

  // Layout shifts since navigation (buffered), the way web-vitals counts them: shifts within 500 ms of user input
  // are excluded, and transforms (entrances) never produce one.
  const shifts = await new Promise((resolve) => {
    const out = [];
    try {
      const po = new PerformanceObserver((list) => { out.push(...list.getEntries()); });
      po.observe({ type: "layout-shift", buffered: true });
      setTimeout(() => { po.disconnect(); resolve(out); }, 100);
    } catch { resolve(out); }
  });
  // web-vitals' CLS: shifts grouped in session windows (a new window after a 1 s gap or 5 s from its first shift),
  // and the worst window is the score — a plain sum would add unrelated small shifts into a false WARN.
  const windows = [];
  let cur = null;
  for (const s of shifts) {
    if (s.hadRecentInput) continue;
    if (!cur || s.startTime - cur.last > 1000 || s.startTime - cur.first > 5000) {
      cur = { first: s.startTime, last: s.startTime, value: 0, entries: [] };
      windows.push(cur);
    }
    cur.value += s.value; cur.last = s.startTime; cur.entries.push(s);
  }
  const worst = windows.reduce((a, w) => (!a || w.value > a.value ? w : a), null);
  const cls = worst ? worst.value : 0;
  // The moved node is the victim; the block above it (what replaced the skeleton) is the one to size.
  const moved = new Map();
  for (const s of worst ? worst.entries : []) {
    for (const src of s.sources || []) {
      const el = src.node && (src.node.nodeType === 1 ? src.node : src.node.parentElement);
      if (!el || !el.isConnected) continue;
      const pusher = el.previousElementSibling || el.parentElement;
      const label = pusher && pusher !== document.body ? `${path(el)} (pushed by ${path(pusher)})` : path(el);
      moved.set(label, (moved.get(label) || 0) + s.value);
    }
  }
  const movedTop = [...moved.entries()].sort((a, b) => b[1] - a[1]).slice(0, 5).map(([p]) => p);
  const skeletons = window.__probeSkeletons ? [...window.__probeSkeletons.values()] : [];

  return {
    pageWidth, vw, href: location.href, cls: Math.round(cls * 1000) / 1000, moved: movedTop, skeletons,
    culprits: culprits.slice(0, 5).map((el) => `${path(el)} (${Math.round(el.getBoundingClientRect().right)}px)`),
    headings, text, failedFonts: [...new Set(failedFonts)], brokenImages, sidebars,
  };
}

// Scroll through once so scroll-triggered reveals and lazy images get their chance, then back to the top.
async function scrollThrough() {
  const step = Math.max(200, Math.floor(window.innerHeight * 0.8));
  for (let y = 0; y < document.documentElement.scrollHeight; y += step) {
    window.scrollTo(0, y);
    await new Promise((r) => setTimeout(r, 60));
  }
  window.scrollTo(0, 0);
  await new Promise((r) => setTimeout(r, 60));
  if (document.fonts && document.fonts.ready) await document.fonts.ready;
  // Wait for every finite animation to end (entrances, reveals), capped: a fixed sleep raced the first one.
  const finite = document.getAnimations().filter((a) => {
    const end = a.effect && a.effect.getComputedTiming ? a.effect.getComputedTiming().endTime : Infinity;
    return a.playState !== "finished" && Number.isFinite(end);
  });
  await Promise.race([
    Promise.all(finite.map((a) => a.finished.catch(() => null))),
    new Promise((r) => setTimeout(r, 3000)),
  ]);
  return true;
}

// Wait until the page stops shifting: no new layout-shift entry for 1 s, capped at 5 s. A client fetch that lands
// after load and the settle time is still a jump the reader sees.
async function waitForQuiet() {
  let last = performance.now();
  const po = new PerformanceObserver((list) => { if (list.getEntries().length) last = performance.now(); });
  try { po.observe({ type: "layout-shift", buffered: false }); } catch { return { capped: false }; }
  const start = performance.now();
  while (performance.now() - last < 1000 && performance.now() - start < 5000) {
    await new Promise((r) => setTimeout(r, 100));
  }
  po.disconnect();
  return { capped: performance.now() - start >= 5000 };
}

// ─── the run ────────────────────────────────────────────────────────────────────────────────────────────────────

async function navigate(cdp, sessionId, url, timeoutMs) {
  const loaded = cdp.once("Page.loadEventFired", sessionId, timeoutMs);
  const nav = await cdp.send("Page.navigate", { url }, sessionId);
  if (nav.errorText) { loaded.catch(() => {}); throw new PageError(`cannot load ${url}: ${nav.errorText}`); }
  await loaded;
}

async function evaluate(cdp, sessionId, expression) {
  const res = await cdp.send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true }, sessionId);
  if (res.exceptionDetails) throw new PageError(`measuring failed: ${res.exceptionDetails.text}`);
  return res.result.value;
}

async function probePage(cdp, sessionId, url, width, reduced, timeoutMs, delays, text) {
  const phone = width <= 480;
  await cdp.send("Emulation.setDeviceMetricsOverride",
    { width, height: phone ? 844 : 900, deviceScaleFactor: 1, mobile: false }, sessionId);
  // the reader's own setting, not a zoom: rem and em follow it, pixels do not, as in the browser's preferences
  if (text) await cdp.send("Page.setFontSizes", { fontSizes: { standard: text } }, sessionId);
  await cdp.send("Emulation.setEmulatedMedia",
    { features: [{ name: "prefers-reduced-motion", value: reduced ? "reduce" : "no-preference" }] }, sessionId);
  // Held requests only in the normal pass, which measures layout shift; the reduced-motion pass compares visibility.
  if (delays.length && !reduced) {
    await cdp.send("Fetch.enable", { patterns: delays.map((d) => ({ urlPattern: `*${d.pattern}*`, requestStage: "Request" })) }, sessionId);
  } else {
    await cdp.send("Fetch.disable", {}, sessionId);
  }
  // Through about:blank every time: navigating to the same URL with a #fragment is same-document — no load event,
  // and the second pass would wait for one that never comes.
  await navigate(cdp, sessionId, "about:blank", timeoutMs);
  await navigate(cdp, sessionId, url, timeoutMs);
  // A client-side redirect after load destroys the context mid-measure: wait for the new page and measure that.
  for (let attempt = 0; ; attempt++) {
    try {
      await evaluate(cdp, sessionId, `(${scrollThrough})()`);
      await new Promise((r) => setTimeout(r, SETTLE_MS));
      const quiet = await evaluate(cdp, sessionId, `(${waitForQuiet})()`);
      const m = await evaluate(cdp, sessionId, `(${measureInPage})()`);
      return { ...m, quietCapped: quiet.capped };
    } catch (err) {
      if (attempt >= 2 || !/navigated|context|destroyed|not found/i.test(err.message)) throw err;
      await cdp.once("Page.loadEventFired", sessionId, timeoutMs).catch(() => {});
    }
  }
}

function findingsFor(width, normal, reduced) {
  const out = [];
  const add = (level, id, message, elements = []) => out.push({ level, id, width, message, elements });
  if (normal.pageWidth > normal.vw + 1) {
    add("FAIL", "overflow-x", `the page is ${normal.pageWidth}px wide in a ${normal.vw}px viewport`, normal.culprits);
  }
  for (const h of normal.headings) {
    if (h.lines > 2) {
      add(h.tag === "h1" ? "FAIL" : "WARN", "headline-lines", `${h.tag} wraps to ${h.lines} lines: "${h.text}"`, [h.el]);
    }
  }
  const hidden = Object.keys(reduced.text).filter((k) => !reduced.text[k].visible && normal.text[k] && normal.text[k].visible);
  if (hidden.length) {
    add("FAIL", "reduced-hidden", `${hidden.length} text element(s) visible normally stay invisible with reduced motion`,
      hidden.slice(0, 5).map((k) => reduced.text[k].label));
  }
  if (normal.failedFonts.length) {
    add("WARN", "font-fallback", `declared font(s) failed to load and fell back: ${normal.failedFonts.join(", ")}`);
  }
  if (normal.brokenImages.length) {
    add("FAIL", "broken-image", `${normal.brokenImages.length} image(s) loaded with no picture`, normal.brokenImages.slice(0, 5));
  }
  for (const s of normal.sidebars) {
    add("FAIL", "sidebar-phone", `a sidebar covers ${s.share}% of a ${normal.vw}px phone`, [s.el]);
  }
  if (normal.cls > CLS_WARN) {
    add(normal.cls > CLS_FAIL ? "FAIL" : "WARN", "layout-shift",
      `the page shifts while it loads (CLS ${normal.cls}; target ≤ ${CLS_WARN}) — a block was not the size of what replaced it: size the one that pushed`,
      normal.moved);
  }
  return out;
}

async function main() {
  const opts = parseArgs(process.argv.slice(2));
  if (typeof WebSocket === "undefined") fail(3, `render_probe needs Node >= 22 (built-in WebSocket); this is ${process.version}.`);
  const browser = findBrowser();
  if (opts.findBrowser) {
    if (!browser) fail(3, "no Chrome, Chromium or Edge found — install one or set CHROME_PATH.");
    process.stdout.write(browser + "\n");
    return 0;
  }
  if (!opts.url || !/^(https?|file):\/\//i.test(opts.url)) fail(2, USAGE);
  if (!opts.widths.length) fail(2, "--widths needs comma-separated pixel widths, e.g. 1440,768,390");
  if (!browser) {
    fail(3, process.env.CHROME_PATH
      ? `CHROME_PATH=${process.env.CHROME_PATH} does not exist — point it at a Chrome, Chromium or Edge binary.`
      : "no Chrome, Chromium or Edge found — install one or set CHROME_PATH.");
  }

  // Chrome opens its socket in a tenth of a second. Now and then it starts and never does (seen in CI,
  // 2026-12-31): a second one, with a profile of its own, is worth more than a longer wait. Any other failure is final.
  let { ws, cleanup } = launch(browser, 10);
  for (const [sig, code] of [["SIGINT", 130], ["SIGTERM", 143], ["SIGHUP", 129]]) {
    process.on(sig, () => { cleanup().finally(() => process.exit(code)); });
  }
  let cdp;
  try {
    try {
      let url;
      try {
        url = await ws;
      } catch (err) {
        if (!err.silent) throw err;
        await cleanup();
        ({ ws, cleanup } = launch(browser, 20));
        url = await ws;
      }
      cdp = connect(url);
      await cdp.ready;
    } catch (err) {
      throw Object.assign(new Error(`the browser would not start: ${err.message}`), { exitCode: 3 });
    }
    const { targetId } = await cdp.send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await cdp.send("Target.attachToTarget", { targetId, flatten: true });
    await cdp.send("Page.enable", {}, sessionId);
    await cdp.send("Runtime.enable", {}, sessionId);
    await cdp.send("Page.addScriptToEvaluateOnNewDocument", { source: SKELETON_TRACKER }, sessionId);
    cdp.on("Fetch.requestPaused", (msg) => {
      if (msg.sessionId !== sessionId) return;
      const { requestId, request } = msg.params;
      const d = opts.delays.find((x) => request.url.includes(x.pattern));
      setTimeout(() => cdp.send("Fetch.continueRequest", { requestId }, sessionId).catch(() => {}), d ? d.ms : 0);
    });

    const findings = [];
    const finalUrls = new Set();
    const cls = {};
    const skeletons = {};
    const capped = new Set();
    if (opts.out) mkdirSync(opts.out, { recursive: true });
    for (const width of opts.widths) {
      const normal = await probePage(cdp, sessionId, opts.url, width, false, opts.timeoutMs, opts.delays, opts.text);
      finalUrls.add(normal.href);
      cls[width] = normal.cls;
      skeletons[width] = normal.skeletons;
      if (normal.quietCapped) capped.add(width);
      if (opts.out) {
        const save = async (part, clip) => {
          const shot = await cdp.send("Page.captureScreenshot", { format: "png", captureBeyondViewport: true, ...clip }, sessionId);
          writeFileSync(join(opts.out, `probe-${width}${opts.text ? `-text${opts.text}` : ""}${part}.png`), Buffer.from(shot.data, "base64"));
        };
        if (!opts.slice) await save("", {});
        else {
          const { cssContentSize: page } = await cdp.send("Page.getLayoutMetrics", {}, sessionId);
          const parts = Math.min(MAX_SLICES, Math.max(1, Math.ceil(page.height / opts.slice - 0.15)));
          for (let i = 0; i < parts; i++) {
            const y = i * opts.slice;
            const rest = page.height - y;   // a few pixels left over stay with the last piece
            await save(`-${i + 1}`, { clip: { x: 0, y, width: page.width, height: rest < opts.slice * 1.15 ? rest : opts.slice, scale: 1 } });
          }
        }
      }
      if (opts.photos) continue;
      const reduced = await probePage(cdp, sessionId, opts.url, width, true, opts.timeoutMs, opts.delays, opts.text);
      findings.push(...findingsFor(width, normal, reduced));
    }

    const finalUrl = [...finalUrls][0] || opts.url;
    const strip = (u) => u.split("#")[0];
    const notes = strip(finalUrl) !== strip(opts.url)
      ? [`redirected: ${opts.url} → ${finalUrl} — the findings are about the page that was measured`] : [];
    if (capped.size) notes.push(`still shifting after 5 s at ${[...capped].join(", ")}px — measured anyway; a loop or a slow stream keeps moving the page`);
    const report = {
      url: opts.url, final_url: finalUrl, notes, widths: opts.widths, text: opts.text, measured_at: new Date().toISOString(), cls, skeletons, findings,
      summary: { fail: findings.filter((f) => f.level === "FAIL").length, warn: findings.filter((f) => f.level === "WARN").length },
    };
    if (opts.out) writeFileSync(join(opts.out, `probe${opts.text ? `-text${opts.text}` : ""}.json`), JSON.stringify(report, null, 2) + "\n");
    if (opts.json) {
      process.stdout.write(JSON.stringify(report, null, 2) + "\n");
    } else {
      process.stdout.write(`render probe — ${opts.url} at ${opts.widths.join(", ")}px${opts.text ? `, text ${opts.text}px` : ""}\n`);
      for (const n of notes) process.stdout.write(`  note: ${n}\n`);
      for (const f of findings) {
        process.stdout.write(`  ${f.level} ${f.id} @${f.width} — ${f.message}\n`);
        for (const el of f.elements) process.stdout.write(`      ${el}\n`);
      }
      process.stdout.write(findings.length ? `${report.summary.fail} FAIL, ${report.summary.warn} WARN\n`
        : "  ✓ nothing measured wrong (overflow, headings, reduced motion, fonts, images, phone sidebar, layout shift)\n");
    }
    return opts.strict && report.summary.fail ? 1 : 0;
  } finally {
    if (cdp) {
      try { await Promise.race([cdp.send("Browser.close"), new Promise((r) => setTimeout(r, 2000))]); } catch {}
      cdp.close();
    }
    await cleanup();
  }
}

main().then((code) => process.exit(code), (err) => fail(err.exitCode || 4, `render_probe: ${err.message}`));
