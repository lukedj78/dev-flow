#!/usr/bin/env node
// page_to_board.mjs — turn running pages into artboards of a claude.ai Design canvas, with their real layout, text and colours.
//
//   node page_to_board.mjs --out DIR [options] <ID>=<url> [<ID>=<url> ...]
//   node page_to_board.mjs --out DIR --link            write the addresses of assets.json into the boards, no browser
//   node page_to_board.mjs --find-browser
//
// A screen that starts from a library's block is a page before it is a drawing: this writes its boards, so nobody draws it again by hand.
// For each page: <ID>-desktop.dc.html and <ID>-phone.dc.html, one more of each in dark, the pictures and fonts they use in assets/, and
// boards.json with each board's title, width and height (for the canvas's own index).
//
//   --widths 1440,390      the widths; 500 or less is a phone
//   --dark HOW             draw the dark theme too. HOW is how the page turns dark: class:dark, attr:data-theme=dark, or media
//   --title ID="Words"     the screen's name, for the board's title (repeatable)
//   --lang it              the language of the copy (default: the page's own)
//   --cookie name=value    sent to every page (repeatable): a theme, a demo session. Never a real person's session
//   --until "<JS>"         wait until this expression is true in the page, e.g. a 3D viewer that says when it is ready
//   --settle SECONDS       how long a page that keeps moving is waited for (default 15)
//   --jobs N               pages at the same time (default 4)
//   --check                draw each board alone and compare it with the page, pixel by pixel; both pictures go to check/
//   --timeout SECONDS      for one page to load (default 60)
//
// Every text, box and icon stays an element that can be edited on the canvas. What HTML cannot say (a 3D or chart <canvas>, a video, an
// embedded frame) becomes a picture of what was on screen. A board is written only when it changed: the last line lists the ones to publish.
//
// A canvas takes no picture inside a board's file: pictures and fonts are uploaded to it first. The boards name them /_blob/<file> until
// DIR/assets.json says where each one is ({"3f…a1.webp": "/_blob/<id>"}); then --link, and the next runs, write that address.
//
// Zero dependencies: Node >= 22 and an installed Chrome, Chromium or Edge (CHROME_PATH to choose). Nothing is written outside DIR.
// Exit 0 done (also when a check says "look"), 1 a page failed (the others are written), 2 bad input, 3 no browser.

import { spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const USAGE = 'usage: node page_to_board.mjs --out DIR [--widths 1440,390] [--dark class:dark|attr:data-theme=dark|media] [--title ID="Words"] [--lang it]\n'
  + '       [--cookie name=value] [--until "<JS>"] [--settle S] [--jobs N] [--check] [--timeout S] <ID>=<url> ...   |   --out DIR --link';
const MAX_HEIGHT = 8000;      // a frame on the canvas cannot be taller
const LOOK_SHARE = 0.5;       // percent of different pixels, or
const LOOK_CELL = 40;         // percent of them inside one small cell: somebody has to look
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function fail(code, message) { process.stderr.write(message + "\n"); process.exit(code); }

function parseArgs(argv) {
  const o = { pages: [], widths: [1440, 390], dark: null, titles: {}, lang: null, cookies: [], until: null, settle: 15, jobs: 4, check: false, timeout: 60, out: null, link: false, find: false };
  const pair = (text, what) => { const i = String(text ?? "").indexOf("="); if (i < 1) fail(2, `${what}: ${text}\n${USAGE}`); return [text.slice(0, i), text.slice(i + 1)]; };
  const number = (text, flag) => { const n = Number(text); if (!(n > 0)) fail(2, `${flag} needs a number above zero`); return n; };
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i];
    if (a === "-h" || a === "--help") { process.stdout.write(USAGE + "\n"); process.exit(0); }
    else if (a === "--find-browser") o.find = true;
    else if (a === "--link") o.link = true;
    else if (a === "--check") o.check = true;
    else if (a === "--out") o.out = argv[++i];
    else if (a === "--widths") o.widths = String(argv[++i] ?? "").split(",").map((w) => number(w, "--widths"));
    else if (a === "--dark") {
      o.dark = argv[++i];
      if (!/^(media|class:[\w-]+|attr:[\w-]+=[\w-]+)$/.test(o.dark ?? "")) fail(2, "--dark is class:<name>, attr:<name>=<value> or media");
    }
    else if (a === "--title") { const [k, v] = pair(argv[++i], "--title takes ID=Words"); o.titles[k] = v; }
    else if (a === "--cookie") { const [name, value] = pair(argv[++i], "--cookie takes name=value"); o.cookies.push({ name, value }); }
    else if (a === "--lang") o.lang = argv[++i];
    else if (a === "--until") o.until = argv[++i];
    else if (a === "--settle") o.settle = number(argv[++i], "--settle");
    else if (a === "--jobs") o.jobs = number(argv[++i], "--jobs");
    else if (a === "--timeout") o.timeout = number(argv[++i], "--timeout");
    else if (a.startsWith("-")) fail(2, `unknown option ${a}\n${USAGE}`);
    else {
      const [id, url] = pair(a, "a page is <ID>=<url>");
      if (!/^[A-Za-z0-9_][\w-]*$/.test(id)) fail(2, `${id}: an ID is letters, digits, - and _, it becomes the board's file name`);
      if (!/^https?:\/\//.test(url)) fail(2, `${url}: the address of a page that is running, http(s)://`);
      if (o.pages.some((p) => p.id === id)) fail(2, `${id} is there twice`);
      o.pages.push({ id, url });
    }
  }
  if (new Set(o.widths.map((w) => w <= 500)).size !== o.widths.length) fail(2, "--widths takes one desktop width and one phone width (500 or less)");
  return o;
}

// ─── the browser: a minimal DevTools client, as in app-verification's render_probe.mjs ──────────────────────────

function findBrowser() {
  if (process.env.CHROME_PATH) return existsSync(process.env.CHROME_PATH) ? process.env.CHROME_PATH : null;
  return ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge", "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium", "/usr/bin/chromium-browser", "/snap/bin/chromium", "/usr/bin/microsoft-edge", "/opt/pw-browsers/chromium",
    "C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe", "C:\\Program Files (x86)\\Google\\Chrome\\Application\\chrome.exe",
    "C:\\Program Files (x86)\\Microsoft\\Edge\\Application\\msedge.exe"].find((p) => existsSync(p)) || null;
}

function launch(browser) {
  const profile = mkdtempSync(join(tmpdir(), "page-to-board-"));
  const proxy = process.env.HTTPS_PROXY || process.env.https_proxy;   // a cloud session reaches the web only through it
  const child = spawn(browser, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run",
    "--no-default-browser-check", "--disable-extensions", "--hide-scrollbars", "--mute-audio", "--disable-breakpad", "--disable-crash-reporter",
    // 3D without a graphics card: the software renderer, which Chrome no longer starts by itself. A Mac has its own.
    ...(process.platform === "linux" ? ["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"] : []),
    ...(proxy ? [`--proxy-server=${proxy}`] : []),
    ...(process.getuid?.() === 0 ? ["--no-sandbox"] : []), "about:blank",
  ], { stdio: ["ignore", "ignore", "pipe"], detached: process.platform !== "win32" });
  const exited = new Promise((r) => child.once("exit", r));
  const signal = (s) => { try { process.platform === "win32" ? child.kill(s) : process.kill(-child.pid, s); } catch {} };
  const cleanup = async () => {
    if (child.exitCode === null && child.signalCode === null) { signal("SIGTERM"); await Promise.race([exited, sleep(3000)]); }
    signal("SIGKILL");
    for (let i = 0; i < 20 && existsSync(profile); i++) {
      try { rmSync(profile, { recursive: true, force: true, maxRetries: 3, retryDelay: 50 }); } catch {}
      if (existsSync(profile)) await sleep(150);
    }
  };
  const ws = new Promise((resolve, reject) => {
    let said = "";
    const timer = setTimeout(() => reject(new Error(`the browser did not start within 90 s: ${said.slice(-400)}`)), 90_000);
    child.stderr.on("data", (d) => { said += d; const m = said.match(/DevTools listening on (ws:\/\/\S+)/); if (m) { clearTimeout(timer); resolve(m[1]); } });
    child.on("error", (e) => { clearTimeout(timer); reject(e); });
    child.on("exit", (c) => { clearTimeout(timer); reject(new Error(`the browser exited (${c}): ${said.slice(-400)}`)); });
  });
  return { ws, cleanup };
}

function connect(url) {
  const sock = new WebSocket(url), pending = new Map(), listeners = new Set();
  let next = 1;
  sock.onmessage = (ev) => {
    const m = JSON.parse(ev.data);
    if (m.id) { const p = pending.get(m.id); pending.delete(m.id); m.error ? p?.reject(new Error(m.error.message)) : p?.resolve(m.result); }
    else for (const l of [...listeners]) l(m);
  };
  sock.onclose = () => { for (const p of pending.values()) p.reject(new Error("the browser closed")); pending.clear(); };
  const ready = new Promise((resolve, reject) => { sock.onopen = resolve; sock.onerror = () => reject(new Error("cannot reach the browser")); });
  const send = (method, params = {}, sessionId) => new Promise((resolve, reject) => {
    const id = next++; pending.set(id, { resolve, reject }); sock.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
  });
  return { ready, send, listeners, close: () => sock.close() };
}

/** One tab with its own cookies: cdp(method, params), and run(fn, ...args) inside the page. */
async function openTab(browser) {
  const { browserContextId } = await browser.send("Target.createBrowserContext");
  const { targetId } = await browser.send("Target.createTarget", { url: "about:blank", browserContextId });
  const { sessionId } = await browser.send("Target.attachToTarget", { targetId, flatten: true });
  const cdp = (method, params) => browser.send(method, params, sessionId);
  const evaluate = async (expression) => {
    const r = await cdp("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description?.split("\n").slice(0, 2).join(" ") || r.exceptionDetails.text);
    return r.result.value;
  };
  const run = (fn, ...args) => evaluate(`(${fn})(...${JSON.stringify(args)})`);
  const loaded = (ms) => new Promise((resolve, reject) => {
    const l = (m) => { if (m.sessionId === sessionId && m.method === "Page.loadEventFired") { clearTimeout(t); browser.listeners.delete(l); resolve(); } };
    const t = setTimeout(() => { browser.listeners.delete(l); reject(new Error(`the page did not load within ${ms / 1000} s`)); }, ms);
    browser.listeners.add(l);
  });
  const size = (width, height, phone = false, scale = 1) => cdp("Emulation.setDeviceMetricsOverride", { width, height, deviceScaleFactor: scale, mobile: false, hasTouch: phone });
  const shot = async (params = {}) => Buffer.from((await cdp("Page.captureScreenshot", { format: "png", ...params })).data, "base64");
  const close = () => browser.send("Target.disposeBrowserContext", { browserContextId }).catch(() => {});
  await cdp("Page.enable");
  await cdp("Runtime.enable");
  return { cdp, evaluate, run, loaded, size, shot, close, browserContextId };
}

// ─── what runs in the page: the drawn document as HTML with its styles written on each element ──────────────────

function readPage() {
  const INHERITED = ["color", "font-family", "font-size", "font-weight", "font-style", "font-variant-numeric", "font-feature-settings", "line-height", "letter-spacing", "word-spacing",
    "text-align", "text-transform", "text-indent", "white-space", "text-wrap-style", "word-break", "overflow-wrap", "hyphens", "text-shadow", "direction", "visibility",
    "list-style-type", "list-style-position", "border-collapse", "writing-mode", "-webkit-text-stroke-width", "-webkit-text-stroke-color"];
  // Compared with the same tag in an empty page that has only the board's reset.
  const OWN = ["display", "float", "clear", "z-index", "isolation", "opacity", "mix-blend-mode", "overflow-x", "overflow-y", "flex-direction", "flex-wrap", "justify-content", "align-items",
    "align-content", "justify-items", "align-self", "justify-self", "order", "row-gap", "column-gap", "grid-auto-flow", "grid-row-start", "grid-row-end", "grid-column-start", "grid-column-end",
    "column-count", "column-width", "background-color", "background-size", "background-position-x", "background-position-y", "background-repeat", "background-clip", "background-origin",
    "box-shadow", "filter", "backdrop-filter", "clip-path", "mask-size", "mask-position", "mask-repeat", "mask-composite",
    "vertical-align", "object-fit", "object-position", "text-overflow", "-webkit-line-clamp", "-webkit-box-orient", "-webkit-background-clip", "-webkit-text-fill-color", "table-layout",
    "appearance", "resize", "-webkit-box-decoration-break", "rotate", "scale", "translate"];
  const COLOUR = /(?:oklch|oklab|lch|lab|hwb|hsla?|rgba?|color|color-mix)\((?:[^()]|\((?:[^()]|\([^()]*\))*\))*\)/g;
  const SKIP = /^(script|style|noscript|template|link|meta|title|head|next-route-announcer|nextjs-portal|vercel-live-feedback)$/i;
  const KEEP = new Set(("a abbr address article aside b blockquote br button caption cite code col colgroup dd details dfn div dl dt em fieldset figcaption figure footer form h1 h2 h3 h4 h5 h6 "
    + "header hr i img input kbd label legend li main mark menu meter nav ol optgroup option p pre progress q s samp section select small span strong sub summary sup table tbody td textarea "
    + "tfoot th thead time tr u ul var").split(" "));
  const VOID = new Set(["img", "input", "br", "hr", "col"]);
  const ATTRIBUTES = /^(type|placeholder|alt|colspan|rowspan|scope|span|start|reversed|checked|disabled|selected|open|multiple|min|max|low|high|optimum|dir|lang|role|aria-(?!labelledby|describedby|controls|owns|activedescendant|details|errormessage|flowto|live|atomic|relevant|busy).*)$/;
  const SIDES = ["top", "right", "bottom", "left"], CORNERS = ["top-left", "top-right", "bottom-right", "bottom-left"];

  const urls = [], pictures = [], rules = [], warnings = new Set();
  const asset = (url) => { let i = urls.indexOf(url); if (i < 0) i = urls.push(url) - 1; return `@asset(${i})@`; };
  const escape = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/\{\{/g, "{&#8203;{").replace(/\}\}/g, "}&#8203;}");   // {{ }} is a hole on the canvas
  const attribute = (k, v) => ` ${k}="${escape(String(v)).replace(/"/g, "&quot;")}"`;
  const px = (v) => { const n = Math.round(parseFloat(v) * 100) / 100; return n ? `${n}px` : "0"; };
  const same = (list) => (list.every((v) => v === list[0]) ? list[0] : list[0] === list[2] && list[1] === list[3] ? `${list[0]} ${list[1]}` : list.join(" "));

  const ink = Object.assign(document.createElement("canvas"), { width: 1, height: 1 }).getContext("2d", { willReadFrequently: true }), known = new Map();
  const colour = (c) => {   // as hex or rgba(): the canvas's colour fields read those
    if (!known.has(c)) {
      ink.clearRect(0, 0, 1, 1); ink.fillStyle = "#000"; ink.fillStyle = c; ink.fillRect(0, 0, 1, 1);
      const [r, g, b, a] = ink.getImageData(0, 0, 1, 1).data;
      const alpha = Number(c.match(/(?:\/|rgba\((?:[^,]+,){3})\s*([\d.]+)\)$/)?.[1] ?? a / 255);   // the pixel's alpha has 256 steps only
      known.set(c, a === 0 ? "transparent" : a === 255 ? `#${[r, g, b].map((x) => x.toString(16).padStart(2, "0")).join("")}` : `rgba(${r}, ${g}, ${b}, ${Math.round(alpha * 1000) / 1000})`);
    }
    return known.get(c);
  };
  const colours = (v) => v.replace(COLOUR, colour);

  const frame = document.createElement("iframe");
  frame.style.cssText = "position:fixed;left:-9999px;width:100px;height:100px;border:0";
  document.documentElement.append(frame);
  const empty = frame.contentDocument;
  empty.head.append(Object.assign(empty.createElement("style"), { textContent: "@reset@" }));
  const plain = empty.body.appendChild(empty.createElement("div")); plain.className = "board";
  const bases = new Map();
  const base = (tag) => {
    if (!bases.has(tag)) {
      const cs = frame.contentWindow.getComputedStyle(plain.appendChild(empty.createElement(tag)));
      bases.set(tag, Object.fromEntries([...OWN, ...INHERITED].map((p) => [p, cs.getPropertyValue(p)])));
    }
    return bases.get(tag);
  };

  const inheritedOf = (cs) => Object.fromEntries(INHERITED.map((p) => [p, cs.getPropertyValue(p)]));
  const positioned = (cs) => cs.position !== "static";
  const onlyText = (e) => !e.children.length && e.textContent.trim() !== "";
  const oneLine = (e, cs) => {
    const range = document.createRange(); range.selectNodeContents(e);
    const boxes = [...range.getClientRects()].filter((r) => r.width > 1);
    return boxes.length > 0 && Math.max(...boxes.map((r) => r.bottom)) - Math.min(...boxes.map((r) => r.top)) < parseFloat(cs.fontSize) * 1.8;
  };

  /** The style of one element, as declarations, given what it inherits from its parent on the board. */
  const styleOf = (e, cs, tag, up, parent, lifted) => {
    const s = {}, b = base(tag), d = cs.display, inline = d === "inline", flexOrGrid = /flex|grid/.test(d), pseudo = typeof e === "string";
    for (const p of INHERITED) {
      const v = cs.getPropertyValue(p);
      // The board's reset makes every element take its parent's text: what differs is written.
      if (v !== up[p] && !(p === "-webkit-text-stroke-color" && cs.webkitTextStrokeWidth === "0px")) s[p] = /color/.test(p) ? colour(v) : p === "text-shadow" ? colours(v) : /size|height|spacing|indent/.test(p) && /px$/.test(v) ? px(v) : v;
    }
    for (const p of OWN) {
      const v = cs.getPropertyValue(p);
      if (v === b[p] || (v === "auto" && p !== "z-index" && !(p in b))) continue;
      if (p === "-webkit-text-fill-color" && v === cs.color) continue;
      if (/^(flex-direction|flex-wrap|justify-|align-(?!self)|row-gap|grid-auto)/.test(p) && !flexOrGrid) continue;
      if (p === "column-gap" && !flexOrGrid && cs.columnCount === "auto") continue;
      if (/^background-(size|position|repeat|clip|origin)/.test(p) && cs.backgroundImage === "none") continue;
      if (/^mask-/.test(p) && cs.maskImage === "none") continue;
      if (p === "z-index" && !positioned(cs) && !/flex|grid/.test(parent?.display ?? "")) continue;
      if (p === "vertical-align" && !(inline || d === "table-cell" || d.startsWith("inline"))) continue;
      s[p] = /color|shadow|filter/.test(p) ? colours(v) : v.replace(/[\d.]+px/g, px);
    }
    if (s["overflow-x"] || s["overflow-y"]) { delete s["overflow-x"]; delete s["overflow-y"]; s.overflow = cs.overflowX === "clip" && cs.overflowY === "visible" ? "clip visible" : "hidden"; }
    if (s["-webkit-line-clamp"]) { s.display = "-webkit-box"; s["-webkit-box-orient"] = "vertical"; }   // the computed display is another one
    if (s["row-gap"] && s["row-gap"] === s["column-gap"]) { s.gap = s["row-gap"]; delete s["row-gap"]; delete s["column-gap"]; }
    if (/grid/.test(d)) for (const p of ["grid-template-columns", "grid-template-rows"]) {
      const v = cs.getPropertyValue(p);
      if (v !== "none" && !/subgrid/.test(v)) s[p] = v.replace(/\[[^\]]*\]/g, " ").replace(/[\d.]+px/g, px).replace(/\s+/g, " ").trim();
    }
    for (const p of ["margin", "padding"]) {
      const v = same(SIDES.map((k) => px(cs.getPropertyValue(`${p}-${k}`))));
      if (v !== "0" && !(p === "margin" && lifted)) s[p] = v;
    }
    const border = SIDES.map((k) => (parseFloat(cs.getPropertyValue(`border-${k}-width`)) ? `${px(cs.getPropertyValue(`border-${k}-width`))} ${cs.getPropertyValue(`border-${k}-style`)} ${colour(cs.getPropertyValue(`border-${k}-color`))}` : ""));
    if (border[0] && border.every((v) => v === border[0])) s.border = border[0]; else SIDES.forEach((k, i) => { if (border[i]) s[`border-${k}`] = border[i]; });
    const radius = same(CORNERS.map((k) => { const v = cs.getPropertyValue(`border-${k}-radius`).split(" ")[0]; return v.endsWith("%") ? v : parseFloat(v) > 999 ? "999px" : px(v); }));
    if (!/^0%?$/.test(radius)) s["border-radius"] = radius;
    if (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) && colour(cs.outlineColor) !== "transparent") {
      s.outline = `${px(cs.outlineWidth)} ${cs.outlineStyle === "auto" ? "solid" : cs.outlineStyle} ${colour(cs.outlineColor)}`;
      if (parseFloat(cs.outlineOffset)) s["outline-offset"] = px(cs.outlineOffset);
    }
    if (cs.textDecorationLine !== "none") s["text-decoration"] = `${cs.textDecorationLine} ${cs.textDecorationStyle} ${colour(cs.textDecorationColor)} ${cs.textDecorationThickness === "auto" ? "" : cs.textDecorationThickness}`.trim();
    if (cs.textDecorationLine !== "none" && cs.textUnderlineOffset !== "auto") s["text-underline-offset"] = cs.textUnderlineOffset;
    if (cs.transform !== "none" && !lifted) s.transform = cs.transform;
    if (s.transform || s.rotate || s.scale) s["transform-origin"] = cs.transformOrigin.replace(/[\d.]+px/g, px);
    if (lifted) for (const p of ["translate", "scale", "rotate"]) delete s[p];

    // url() is not read from a style attribute on the canvas: those go in a rule.
    const named = {};
    for (const p of ["background-image", "mask-image"]) {
      const v = cs.getPropertyValue(p);
      if (v === "none") continue;
      if (/url\(/.test(v)) named[p] = colours(v).replace(/url\("?([^")]+)"?\)/g, (_, u) => `url(${u.startsWith("#") ? u : asset(u)})`);
      else s[p] = colours(v);
    }
    let name = "";
    if (Object.keys(named).length) { name = `bg${rules.length + 1}`; rules.push(`.${name}{${Object.entries(named).map(([k, v]) => `${k}:${v}`).join(";")}}`); }

    if (lifted) { s.position = "absolute"; s.left = px(lifted.left); s.top = px(lifted.top); }
    else if (cs.position === "absolute") { s.position = "absolute"; s.left = px(cs.left); s.top = px(cs.top); }
    else if (positioned(cs)) {
      s.position = "relative";   // a sticky bar is drawn where it stands
      if (cs.position === "relative") for (const p of ["left", "top"]) if (parseFloat(cs[p])) s[p] = px(cs[p]);
    }
    // Sizes as they came out, so a board does not move with another browser's rounding.
    if (!inline && !/^table-(row|header|footer|column)/.test(d)) {
      const extra = (a, b2) => (cs.boxSizing === "border-box" ? 0 : ["padding-", "border-"].reduce((n, p) => n + [a, b2].reduce((m, k) => m + (parseFloat(cs.getPropertyValue(p === "border-" ? `border-${k}-width` : `padding-${k}`)) || 0), 0), 0));
      const w = parseFloat(cs.width) + extra("left", "right"), h = parseFloat(cs.height) + extra("top", "bottom");
      const box = lifted && cs.transform === "none" ? [lifted.width, lifted.height] : [w, h];
      if (!Number.isNaN(box[0])) s.width = `${Math.ceil(box[0] * 100) / 100}px`;
      if (!Number.isNaN(box[1]) && d !== "table") s[!pseudo && onlyText(e) && !["button", "textarea", "select"].includes(tag) ? "min-height" : "height"] = px(box[1]);
      if (/flex|grid/.test(parent?.display ?? "") && !/absolute|fixed/.test(cs.position) && /flex/.test(parent.display)) s["flex-shrink"] = "0";
    } else if (d === "table-row") s.height = px(cs.height);
    if (d === "table") s["border-spacing"] = cs.borderSpacing;
    return [s, name];
  };
  const write = (tag, attributes, [s, name], inside) => {
    const css = Object.entries(s).map(([k, v]) => `${k}:${v}`).join(";").replace(/"/g, "'");
    const head = `<${tag}${name ? attribute("class", name) : ""}${attributes}${css ? attribute("style", css) : ""}>`;
    return VOID.has(tag) ? head : `${head}${inside}</${tag}>`;
  };

  const pseudo = (e, which, up, own) => {
    const cs = getComputedStyle(e, which);
    if (/^(none|normal)$/.test(cs.content) || cs.display === "none" || cs.opacity === "0") return "";
    const text = [...cs.content.matchAll(/"((?:[^"\\]|\\.)*)"/g)].map((m) => m[1].replace(/\\(.)/g, "$1")).join("");
    if (/url\(|counter/.test(cs.content)) warnings.add("a picture or a counter made by CSS content is missing");
    if (!text && (cs.display === "inline" || !(parseFloat(cs.width) && parseFloat(cs.height)))) return "";
    return write("span", ' aria-hidden="true"', styleOf(which, cs, "span", up, own, null), escape(text));
  };

  const SVG = ["fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-opacity", "stroke-dasharray", "stroke-dashoffset", "stroke-linecap", "stroke-linejoin", "opacity", "stop-color",
    "stop-opacity", "text-anchor", "dominant-baseline", "font-size", "font-weight", "font-family", "letter-spacing"];
  const svgPlain = { fill: "rgb(0, 0, 0)", stroke: "none", "stroke-width": "1px", opacity: "1", "stop-color": "rgb(0, 0, 0)", "stop-opacity": "1" };
  const drawing = (e, up, root) => {
    if (e.nodeType === 3) return escape(e.data);
    if (e.nodeType !== 1 || /^(title|desc|metadata|script|style)$/i.test(e.tagName)) return "";
    const cs = getComputedStyle(e);
    if (cs.display === "none" && !/^(defs|symbol|clipPath|mask|linearGradient|radialGradient|stop|pattern|filter|marker|fe\w+)$/.test(e.tagName) && !e.closest("defs, symbol, clipPath, mask, pattern, marker")) return "";
    if (e.tagName === "foreignObject") return `<foreignObject${[...e.attributes].filter((a) => /^(x|y|width|height|transform)$/.test(a.name)).map((a) => attribute(a.name, a.value)).join("")}>${[...e.childNodes].map((c) => walk(c, up, cs)).join("")}</foreignObject>`;
    if (e.tagName === "use") {
      const id = e.getAttribute("href") ?? e.getAttribute("xlink:href") ?? "", from = id.startsWith("#") && document.getElementById(id.slice(1));
      if (!from) { warnings.add("an icon kept in another file is missing"); return ""; }
    }
    const out = {};
    for (const a of e.attributes) if (!/^(class|style|id$|data-|on|aria-|role|tabindex|focusable|xmlns)/.test(a.name) || a.name === "id") out[a.name] = a.value;
    const above = root ? null : getComputedStyle(e.parentElement);
    for (const p of SVG) {
      const v = cs.getPropertyValue(p), from = /^(opacity|stop-)/.test(p) || root ? (svgPlain[p] ?? plainSvg(p)) : above.getPropertyValue(p);
      if (root && p === "opacity") continue;
      if (v !== from || (p in out && !/^(url|none)/.test(out[p]))) out[p] = colours(v).replace(/"/g, "'").replace(/px\b/g, "");
    }
    if (!root && cs.transform !== "none" && !e.hasAttribute("transform")) out.transform = cs.transform, out.style = `transform-origin:${cs.transformOrigin};transform-box:${cs.transformBox}`;
    const inside = [...e.childNodes].map((c) => drawing(c, up, false)).join("");
    if (root) return [out, inside];
    return `<${e.tagName}${Object.entries(out).map(([k, v]) => attribute(k, v)).join("")}>${inside}</${e.tagName}>`;
  };
  const freshSvg = empty.body.appendChild(empty.createElementNS("http://www.w3.org/2000/svg", "svg"));
  const plainSvg = (p) => frame.contentWindow.getComputedStyle(freshSvg).getPropertyValue(p);

  const top = [];   // fixed bars and open dialogs: they belong to the board, not to the box they are written in
  const walk = (e, up, parent, lift = false) => {
    if (e.nodeType === 3) {
      if (/\S/.test(e.data)) return escape(e.data);
      const beside = (way) => { let n = e[way]; while (n?.nodeType === 8) n = n[way]; return n?.nodeType === 3; };   // "1", " ", "of" are three texts to React and one to who reads
      return e.data && (!/flex|grid/.test(parent?.display ?? "") || beside("previousSibling") || beside("nextSibling")) ? " " : "";
    }
    if (e.nodeType !== 1 || SKIP.test(e.tagName) || e === frame) return "";
    const cs = getComputedStyle(e), box = e.getBoundingClientRect(), d = cs.display;
    if (d === "none") return "";
    const children = () => [...(e.shadowRoot?.childNodes ?? (e.tagName === "SLOT" && e.assignedNodes().length ? e.assignedNodes() : e.childNodes))];
    if (d === "contents") return children().map((c) => walk(c, up, parent)).join("");
    const flying = /absolute|fixed/.test(cs.position);
    const gone = cs.opacity === "0" || (cs.visibility !== "visible" && ![...e.querySelectorAll("*")].some((c) => getComputedStyle(c).visibility === "visible"));
    if (gone && flying) return "";
    if (flying && box.width <= 1.5 && box.height <= 1.5 && cs.overflow !== "visible") return "";   // words for screen readers only
    if (e.tagName === "INPUT" && e.type === "hidden") return "";
    const modal = e.matches(":modal") || (e.hasAttribute("popover") && e.matches(":popover-open"));
    if (!lift && (cs.position === "fixed" || modal)) { top.push([e, modal]); return ""; }

    const isSvg = e.tagName.toLowerCase() === "svg";
    const flat = /^(canvas|video|iframe|object|embed)$/i.test(e.tagName);
    let tag = e.tagName.toLowerCase();
    if (flat) tag = "img"; else if (!KEEP.has(tag)) tag = d === "inline" ? "span" : "div";
    const [s, name] = styleOf(e, cs, isSvg ? "span" : tag, up, parent, lift ? box : null), own = { ...up, ...inheritedOf(cs) };
    if (gone) { s.visibility = "hidden"; delete s.opacity; return write("span", ' aria-hidden="true"', [{ ...s, display: d }, ""], ""); }
    if (flat) {
      e.dataset.boardPicture = pictures.length;
      pictures.push({ x: box.left + scrollX, y: box.top + scrollY, width: box.width, height: box.height });
      return write("img", attribute("src", `@picture(${pictures.length - 1})@`) + attribute("alt", e.getAttribute("aria-label") ?? e.title ?? ""), [{ ...s, width: px(cs.width), height: px(cs.height), padding: "0" }, name], "");
    }
    if (isSvg) {
      const [out, inside] = drawing(e, own, true);
      delete out.width; delete out.height;
      for (const p of INHERITED) if (p !== "color" && p !== "visibility" && !inside.includes("foreignObject")) delete s[p];
      if (cs.overflow === "visible") s.overflow = "visible";
      const said = e.getAttribute("aria-label");
      return write("svg", Object.entries(out).map(([k, v]) => attribute(k, v)).join("") + (said ? ` role="img"${attribute("aria-label", said)}` : ' aria-hidden="true"'), [s, name], inside);
    }
    let attributes = [...e.attributes].filter((a) => ATTRIBUTES.test(a.name) && !(a.name === "type" && tag === "button")).map((a) => attribute(a.name, a.value)).join("");
    if (tag === "img") {
      if (!(e.complete && e.naturalWidth)) warnings.add("a picture of the page did not load");
      else attributes += attribute("src", asset(e.currentSrc || e.src));
      if (!e.hasAttribute("alt")) attributes += ' alt=""';
      return write(tag, attributes, [s, name], "");
    }
    if (tag === "a") attributes += attribute("href", e.href ? `@link(${e.href})@` : "#");
    if (tag === "button") attributes += ' type="button"';
    if (tag === "input" || tag === "textarea" || tag === "select") {
      const label = e.getAttribute("aria-label") ?? e.labels?.[0]?.textContent.trim();
      if (label && !e.hasAttribute("aria-label")) attributes += attribute("aria-label", label);
      const hint = getComputedStyle(e, "::placeholder").color, rule = `.hint${colour(hint).replace(/\W/g, "")}::placeholder{color:${colour(hint)};opacity:1}`;
      if (tag !== "select" && e.placeholder) { if (!rules.includes(rule)) rules.push(rule); attributes += attribute("class", rule.slice(1, rule.indexOf(":"))); }
      if (name && attributes.includes(" class=")) { attributes = attributes.replace(' class="', ` class="${name} `); }
      if (tag === "textarea") return write(tag, attributes, [s, attributes.includes(" class=") ? "" : name], escape(e.value));
      if (tag === "input") {
        if (/^(checkbox|radio)$/.test(e.type)) { attributes = attributes.replace(/ checked="[^"]*"/, "") + (e.checked ? ' checked=""' : ""); }
        else if (e.value && e.type !== "file") attributes += attribute("value", e.type === "password" ? "•".repeat(e.value.length) : e.value);
        return write(tag, attributes, [s, attributes.includes(" class=") ? "" : name], "");
      }
      return write(tag, attributes, [s, name], `<option selected="">${escape(e.selectedOptions[0]?.textContent ?? "")}</option>`);
    }
    if (s["text-overflow"] && e.scrollWidth <= e.clientWidth) { delete s["text-overflow"]; if (onlyText(e)) delete s.overflow; }   // cut only what the page cuts
    const inside = pseudo(e, "::before", own, cs) + children().map((c) => walk(c, own, cs)).join("") + pseudo(e, "::after", own, cs);
    if (d !== "inline" && own["white-space"] === "normal" && onlyText(e) && oneLine(e, cs)) s["white-space"] = "nowrap";   // one line stays one line
    return write(tag, attributes, [s, name], inside);
  };

  const W = innerWidth, H = DIALOG_OPEN ? innerHeight : Math.max(innerHeight, Math.ceil(document.documentElement.scrollHeight));
  const body = getComputedStyle(document.body), html = getComputedStyle(document.documentElement);
  const start = { ...Object.fromEntries(INHERITED.map((p) => [p, base("div")[p]])), ...inheritedOf(body) };
  const behind = [body, html].find((cs) => colour(cs.backgroundColor) !== "transparent" || cs.backgroundImage !== "none") ?? body;
  // The page's own ground covers the whole board; the body keeps its layout only.
  const [s] = styleOf(document.body, body, "div", start, null, null);
  for (const p of ["background-color", "background-image", "overflow", "height"]) delete s[p];
  s["min-height"] = px(document.body.offsetHeight);
  const main = write("div", "", [s, ""], pseudo(document.body, "::before", start, body) + [...document.body.childNodes].map((c) => walk(c, start, body)).join("") + pseudo(document.body, "::after", start, body));
  let lifted = "";
  for (let i = 0; i < top.length; i++) {
    const [e, modal] = top[i];
    const drop = modal ? colour(getComputedStyle(e, "::backdrop").backgroundColor) : "transparent";
    if (drop !== "transparent") lifted += `<div style="position:absolute;left:0;top:0;width:${W}px;height:${H}px;background-color:${drop}"></div>`;
    lifted += walk(e, start, null, true);
  }
  // The fonts that were drawn, from the style sheets that declare them.
  const faces = [], drawn = [...document.fonts].filter((f) => f.status === "loaded");
  const clean = (t) => t.replace(/^["']|["']$/g, "").toLowerCase();
  const collect = (list, from) => {
    for (const r of list) {
      if (r.cssRules && !(r instanceof CSSStyleRule)) collect(r.cssRules, from);
      if (r.styleSheet) { try { collect(r.styleSheet.cssRules, r.styleSheet.href ?? from); } catch {} }
      if (r.constructor.name !== "CSSFontFaceRule") continue;
      const g = (p) => r.style.getPropertyValue(p), u = g("src").match(/url\("?([^")]+)"?\)\s*(?:format\("?(?:woff2?|truetype|opentype)[^)]*\))?/);
      if (!u || !drawn.some((f) => clean(f.family) === clean(g("font-family")) && f.style === (g("font-style") || "normal") && f.weight === (g("font-weight") || "400").replace("normal", "400").replace("bold", "700")
        && (!g("unicode-range") || f.unicodeRange.replace(/\s/g, "").toLowerCase() === g("unicode-range").replace(/\s/g, "").toLowerCase()))) continue;
      const more = ["font-style", "font-weight", "unicode-range", "ascent-override", "descent-override", "line-gap-override", "size-adjust"].filter((p) => g(p)).map((p) => `${p}:${g(p)}`).join(";");
      faces.push(`@font-face{font-family:${g("font-family").replace(/"/g, "'")};src:url(${asset(new URL(u[1], from).href)});${more ? more + ";" : ""}font-display:block}`);
    }
  };
  return (async () => {
    for (const sheet of document.styleSheets) {
      try { collect(sheet.cssRules, sheet.href ?? location.href); } catch {
        try { const copy = new CSSStyleSheet(); copy.replaceSync(await (await fetch(sheet.href)).text()); collect(copy.cssRules, sheet.href); } catch { warnings.add(`a style sheet could not be read for its fonts: ${sheet.href}`); }
      }
    }
    frame.remove();
    const rootStyle = { position: "relative", isolation: "isolate", width: `${W}px`, height: `${H}px`, overflow: "hidden" };
    for (const p of INHERITED) if (start[p] !== base("div")[p] || /^(color|font-family|font-size|line-height)$/.test(p)) if (!/stroke/.test(p)) rootStyle[p] = /color/.test(p) ? colour(start[p]) : start[p];
    rootStyle["background-color"] = colour(behind.backgroundColor) === "transparent" ? "#ffffff" : colour(behind.backgroundColor);
    let rootName = "";
    if (behind.backgroundImage !== "none") {
      rules.push(`.ground{background-image:${colours(behind.backgroundImage).replace(/url\("?([^")]+)"?\)/g, (_, u) => `url(${asset(u)})`)};background-size:${behind.backgroundSize};background-position:${behind.backgroundPosition};background-repeat:${behind.backgroundRepeat}}`);
      rootName = "ground";
    }
    return { html: write("div", "", [rootStyle, rootName], main + lifted), rules, faces: [...new Set(faces)], urls, pictures, warnings: [...warnings], width: W, height: H, lang: document.documentElement.lang, title: document.title };
  })();
}

// ─── one page ───────────────────────────────────────────────────────────────────────────────────────────────────

const RESET = ":where(.board,.board *){box-sizing:border-box;margin:0;padding:0;border:0 solid;font:inherit;font-feature-settings:inherit;letter-spacing:inherit;word-spacing:inherit;color:inherit;background:none;text-align:inherit;"
  + "text-transform:inherit;text-indent:inherit;text-decoration:none;white-space:inherit;list-style:inherit;line-height:inherit;border-collapse:inherit;-webkit-font-smoothing:antialiased}";

/** Two pictures the same, one after the other: nothing moves any more. */
async function settle(tab, seconds) {
  const end = Date.now() + seconds * 1000;
  let last = "";
  while (Date.now() < end) {
    const now = createHash("sha1").update(await tab.shot()).digest("hex");
    if (now === last) return true;
    last = now;
    await sleep(300);
  }
  return false;
}

const STOP = () => {   // entrances at their end, loops at their start
  for (const a of document.getAnimations()) if (a.timeline === document.timeline) { try { a.finish(); } catch { a.cancel(); } }
};
const SCROLL = async () => {   // lazy pictures and sections that appear on scroll
  const wait = (ms) => new Promise((r) => setTimeout(r, ms));
  for (const i of document.images) i.loading = "eager";
  for (let y = 0; y < Math.min(document.documentElement.scrollHeight, 20000); y += innerHeight * 0.8) { scrollTo(0, y); await wait(60); }
  scrollTo(0, 0);
  await Promise.race([Promise.all([...document.images].map((i) => i.decode().catch(() => {}))), wait(8000)]);
  await document.fonts.ready;
};
// With a dialog open the board is the window: what is under it is not the subject, and nobody can scroll there.
const DIALOG = `[...document.querySelectorAll("dialog, [role=dialog], [role=alertdialog]")].find((e) => e.getClientRects().length && (e.matches(":modal")
  || [document.body, document.documentElement].some((r) => getComputedStyle(r).overflowY === "hidden")))`;
const HIDDEN = (dialog) => {   // how much is below the fold: of the page, and of the tallest box that scrolls inside it
  let inner = 0;
  const open = eval(dialog);
  for (const e of open ? [open, ...open.querySelectorAll("*")] : document.body.querySelectorAll("*")) {
    if (e.clientHeight > 200 && e.scrollHeight - e.clientHeight > 4 && /auto|scroll/.test(getComputedStyle(e).overflowY) && !/^(TEXTAREA|PRE)$/.test(e.tagName)) inner = Math.max(inner, e.scrollHeight - e.clientHeight);
  }
  return { page: open ? 0 : Math.max(0, document.documentElement.scrollHeight - innerHeight), inner };
};

/** The window as tall as what it shows, unless the page is made of window heights and would only stretch. */
async function unfold(tab, width, height, phone) {
  let h = height, hidden = await tab.run(HIDDEN, DIALOG);
  for (let i = 0; i < 5 && hidden.page + hidden.inner > 4; i++) {
    const before = h, was = hidden.page + hidden.inner;
    h = Math.min(MAX_HEIGHT, h + (hidden.page || hidden.inner));
    await tab.size(width, h, phone, 2);
    await sleep(150);
    hidden = await tab.run(HIDDEN, DIALOG);
    if (hidden.page + hidden.inner >= was * 0.9 || h === before) { h = before; await tab.size(width, h, phone, 2); await sleep(150); break; }
  }
  return h;
}

async function bytesOf(tab, url) {
  const got = await tab.run(async (u) => {
    try {
      const r = await fetch(u);
      if (!r.ok) return null;
      const b = new Uint8Array(await r.arrayBuffer());
      let t = ""; for (let i = 0; i < b.length; i += 32768) t += String.fromCharCode(...b.subarray(i, i + 32768));
      return btoa(t);
    } catch { return null; }
  }, url);
  if (got) return Buffer.from(got, "base64");
  try {   // another site's picture, which the page may show and not read
    const { frameTree } = await tab.cdp("Page.getFrameTree");
    const r = await tab.cdp("Page.getResourceContent", { frameId: frameTree.frame.id, url });
    return Buffer.from(r.content, r.base64Encoded ? "base64" : "utf8");
  } catch { return null; }
}

const TYPES = { png: "image/png", jpg: "image/jpeg", gif: "image/gif", webp: "image/webp", avif: "image/avif", svg: "image/svg+xml", woff2: "font/woff2", woff: "font/woff", ttf: "font/ttf", otf: "font/otf" };
function kindOf(b) {
  const head = b.subarray(0, 12).toString("latin1");
  if (head.startsWith("\x89PNG")) return "png";
  if (head.startsWith("\xff\xd8")) return "jpg";
  if (head.startsWith("GIF8")) return "gif";
  if (head.startsWith("RIFF") && head.endsWith("WEBP")) return "webp";
  if (/^....ftypavi[fs]/s.test(head)) return "avif";
  if (head.startsWith("wOF2")) return "woff2";
  if (head.startsWith("wOFF")) return "woff";
  if (head.startsWith("OTTO")) return "otf";
  if (head.startsWith("\0\x01\0\0")) return "ttf";
  return /<svg[\s>]/i.test(b.subarray(0, 2000).toString("utf8")) ? "svg" : null;
}

const quote = (t) => String(t).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/"/g, "&quot;");
const place = (url) => { const u = new URL(url); return u.host + u.pathname.replace(/\/$/, "") + u.search; };

function boardFile(r, title, lang) {
  return `<!doctype html>
<html lang="${quote(lang)}">
<head>
<meta charset="utf-8">
<title>${quote(title)}</title>
<script src="./support.js"></script>
</head>
<body>
<x-dc>
<helmet>
<style>
body{margin:0}
${[...r.faces, RESET, ...r.rules].join("\n")}
</style>
</helmet>
<div class="board">${r.html}</div>
</x-dc>
<script type="text/x-dc" data-dc-script data-props='{"$preview":{"width":${r.width},"height":${r.height}}}'>
class Component extends DCLogic { renderVals() { return {} } }
</script>
</body>
</html>
`;
}

const COMPARE = async (a, b) => {
  const load = async (data) => { const i = new Image(); i.src = `data:image/png;base64,${data}`; await i.decode(); const c = new OffscreenCanvas(i.width, i.height).getContext("2d"); c.drawImage(i, 0, 0); return c.getImageData(0, 0, i.width, i.height); };
  const [p, q] = [await load(a), await load(b)];
  if (p.width !== q.width || p.height !== q.height) return { share: 100, cell: 100, at: null, size: `${p.width}x${p.height} and ${q.width}x${q.height}` };
  const cells = new Map(); let n = 0;
  for (let i = 0, k = 0; i < p.data.length; i += 4, k++) {
    if (Math.max(Math.abs(p.data[i] - q.data[i]), Math.abs(p.data[i + 1] - q.data[i + 1]), Math.abs(p.data[i + 2] - q.data[i + 2])) <= 60) continue;
    n++; const c = `${Math.floor((k % p.width) / 16)},${Math.floor(k / p.width / 12)}`; cells.set(c, (cells.get(c) ?? 0) + 1);
  }
  const [where, most] = [...cells].sort((x, y) => y[1] - x[1])[0] ?? [null, 0];
  return { share: Math.round(n / (p.width * p.height) * 10000) / 100, cell: Math.round(most / 1.92), at: where && where.split(",").map((v, i) => v * (i ? 12 : 16)) };
};

async function convert(browser, o, { id, url }, width, state) {
  const phone = width <= 500, size = phone ? "phone" : "desktop", said = [], tab = await openTab(browser);
  try {
    const media = (scheme) => tab.cdp("Emulation.setEmulatedMedia", { features: [{ name: "prefers-reduced-motion", value: "reduce" }, { name: "prefers-color-scheme", value: scheme }] });
    await media("light");
    await tab.cdp("Page.setBypassCSP", { enabled: true });
    for (const c of o.cookies) await tab.cdp("Network.setCookie", { ...c, url });
    const first = phone ? 844 : 900;
    await tab.size(width, first, phone, 2);
    const loaded = tab.loaded(o.timeout * 1000);
    loaded.catch(() => {});
    const gone = await tab.cdp("Page.navigate", { url });
    if (gone.errorText) throw new Error(`the page cannot be opened: ${gone.errorText}`);
    await loaded;
    const status = await tab.run(() => performance.getEntriesByType("navigation")[0]?.responseStatus ?? 0);
    if (status >= 400) said.push(`the page answered ${status}: this may be an error page and not the screen`);
    const until = async (expression, seconds) => { for (const end = Date.now() + seconds * 1000; Date.now() < end; await sleep(150)) if (await tab.evaluate(`!!(${expression})`)) return true; return false; };
    // A development server answers before the page is there.
    if (!await until("document.body && (document.body.innerText.trim() || document.querySelector('canvas, img, svg'))", 30)) throw new Error("the page is empty");
    let light = null;
    const ready = async () => { if (o.until && !await until(o.until, o.timeout)) said.push("--until never became true"); };
    await ready();
    await tab.run(SCROLL);
    const height = await unfold(tab, width, first, phone);
    for (const dark of o.dark ? [false, true] : [false]) {
      if (dark) {
        if (o.dark === "media") await media("dark");
        else await tab.run((how) => {
          const root = document.documentElement, [, kind, name, value] = /^(\w+):([\w-]+)=?(.*)$/.exec(how);
          if (kind === "class") { root.classList.remove("light"); root.classList.add(name); } else root.setAttribute(name, value);
          if (root.style.colorScheme) root.style.colorScheme = "dark";
        }, o.dark);
        // Chrome reads automatic margins as zero after a change of theme, until the page is laid out again.
        await tab.size(width - 1, height, phone, 2); await sleep(60); await tab.size(width, height, phone, 2);
        await ready();
      }
      await sleep(100);
      await tab.run(STOP);
      if (!await settle(tab, o.settle)) said.push(`still moving after ${o.settle} s, drawn as it was`);
      const file = `${id}-${size}${dark ? "-dark" : ""}.dc.html`;
      const r = await tab.evaluate(`(${String(readPage).replace("@reset@", () => RESET).replace("DIALOG_OPEN", () => DIALOG)})()`);
      said.push(...r.warnings);
      if (dark && r.html === light) said.push("the same as the light one: --dark did not change this page");
      light = r.html;
      if (r.height > MAX_HEIGHT) { said.push(`${r.height} px tall, cut at ${MAX_HEIGHT}`); r.html = r.html.replace(`height:${r.height}px`, `height:${MAX_HEIGHT}px`); r.height = MAX_HEIGHT; }
      const clip = { x: 0, y: 0, width: r.width, height: r.height, scale: 0.5 }, whole = { clip, captureBeyondViewport: r.height > height };
      const page = o.check ? await tab.shot(whole) : null;

      const names = [], keep = (b) => {
        const kind = b && kindOf(b);
        if (!kind) return null;
        const name = `${createHash("sha256").update(b).digest("hex").slice(0, 16)}.${kind}`;
        if (!existsSync(join(o.out, "assets", name))) writeFileSync(join(o.out, "assets", name), b);
        names.push(name);
        return name;
      };
      const files = [], shots = [];
      for (const u of r.urls) { const name = keep(await bytesOf(tab, u)); if (!name) said.push(`missing: ${u.slice(0, 120)}`); files.push(name); }
      for (let i = 0; i < r.pictures.length; i++) {
        const p = r.pictures[i];
        if (p.width < 1 || p.height < 1) { shots.push(null); continue; }
        await tab.run((n) => {
          const s = document.head.appendChild(document.createElement("style")); s.id = "board-alone";
          s.textContent = `html,body{background:none!important}*,*::before,*::after{visibility:hidden!important}[data-board-picture="${n}"]{visibility:visible!important}`;
        }, i);
        await tab.cdp("Emulation.setDefaultBackgroundColorOverride", { color: { r: 0, g: 0, b: 0, a: 0 } });
        await sleep(100);
        shots.push(keep(await tab.shot({ format: "webp", quality: 90, clip: { ...p, scale: 1 }, captureBeyondViewport: true })));
        await tab.cdp("Emulation.setDefaultBackgroundColorOverride", {});
        await tab.run(() => document.getElementById("board-alone").remove());
      }
      const address = (n) => (n ? state.assets[n] ?? `/_blob/${n}` : "");
      const fill = (t) => t.replace(/@asset\((\d+)\)@/g, (_, i) => address(files[i])).replace(/@picture\((\d+)\)@/g, (_, i) => address(shots[i]));
      r.html = fill(r.html).replace(/@link\((.*?)\)@/g, (_, to) => {
        let target = null;
        try { target = state.places.get(place(to.replace(/&amp;/g, "&"))); } catch {}
        return target && target !== id ? `${target}-${size}${dark ? "-dark" : ""}.dc.html` : "#";
      });
      r.rules = r.rules.map(fill); r.faces = r.faces.map(fill);
      const name = o.titles[id] ?? state.boards[file]?.name;
      const title = [id, name, size, dark && "dark"].filter(Boolean).join(" · "), text = boardFile(r, title, o.lang ?? (r.lang || "en"));
      const at = join(o.out, file), changed = !existsSync(at) || readFileSync(at, "utf8") !== text;
      if (changed) writeFileSync(at, text);
      state.boards[file] = { title, ...(name ? { name } : {}), w: r.width, h: r.height, from: url };
      const line = { file, size: `${r.width}x${r.height}`, kb: Math.round(Buffer.byteLength(text) / 1024), changed, notes: [...new Set(said.splice(0))] };
      if (o.check) {
        const alone = await openTab(browser);
        try {
          await alone.size(r.width, r.height, phone, 2);
          const inline = text.replace(/<script[\s\S]*?<\/script>/g, "").replace(/<\/?(x-dc|helmet)>/g, "")
            .replace(/\/_blob\/[\w.-]+/g, (u) => { const n = names.find((x) => address(x) === u); return n ? `data:${TYPES[n.split(".").pop()]};base64,${readFileSync(join(o.out, "assets", n)).toString("base64")}` : u; });
          const { frameTree } = await alone.cdp("Page.getFrameTree");
          await alone.cdp("Page.setDocumentContent", { frameId: frameTree.frame.id, html: inline });
          await alone.run(async () => { await Promise.all([...document.images].map((i) => i.decode().catch(() => {}))); await Promise.all([...document.fonts].map((f) => f.load().catch(() => {}))); });
          await sleep(100);
          const drawn = await alone.shot({ clip });
          const d = await alone.run(COMPARE, page.toString("base64"), drawn.toString("base64"));
          line.check = { ...d, look: d.share > LOOK_SHARE || d.cell > LOOK_CELL };
          const stem = join(o.out, "check", file.replace(".dc.html", ""));
          writeFileSync(`${stem}-page.png`, page); writeFileSync(`${stem}-board.png`, drawn);
        } finally { await alone.close(); }
      }
      state.done.push(line);
      process.stdout.write(`${file}  ${line.size}  ${line.kb} KB${changed ? "" : "  unchanged"}${line.check ? `  ${line.check.share}% differs${line.check.look ? `, LOOK${line.check.at ? ` at ${line.check.at.join(",")}` : ` (${line.check.size})`}` : ""}` : ""}\n${line.notes.map((n) => `    ${n}\n`).join("")}`);
    }
  } catch (e) {
    state.failed.push(`${id} ${size}`);
    process.stdout.write(`${id}-${size}  FAILED  ${e.message}\n`);
  } finally { await tab.close(); }
}

// ─── the command ────────────────────────────────────────────────────────────────────────────────────────────────

const readJson = (path) => { try { return existsSync(path) ? JSON.parse(readFileSync(path, "utf8")) : {}; } catch { return fail(2, `${path} is not readable JSON`); } };

/** The boards of DIR with the addresses of assets.json; the files that still have none. */
function link(out, assets) {
  const changed = [], waiting = new Set();
  for (const f of readdirSync(out).filter((n) => n.endsWith(".dc.html"))) {
    const text = readFileSync(join(out, f), "utf8");
    const next = text.replace(/\/_blob\/([0-9a-f]{16}\.\w+)/g, (all, n) => { if (!assets[n]) waiting.add(n); return assets[n] ?? all; });
    if (next !== text) { writeFileSync(join(out, f), next); changed.push(f); }
  }
  return { changed, waiting: [...waiting] };
}

async function main() {
  const o = parseArgs(process.argv.slice(2));
  const browserPath = o.find || !o.link ? findBrowser() : null;
  if (o.find) { process.stdout.write(`${browserPath ?? "no browser"}\n`); return browserPath && typeof WebSocket !== "undefined" ? 0 : 3; }
  if (!o.out || (!o.link && !o.pages.length)) fail(2, USAGE);
  const assets = readJson(join(o.out, "assets.json"));
  for (const [n, v] of Object.entries(assets)) if (!/^\/_blob\/[\w.-]+$/.test(v)) fail(2, `assets.json: ${n} is ${v}, and the canvas's uploads are /_blob/<id>`);
  const tell = ({ changed, waiting }) => {
    process.stdout.write(`to publish: ${changed.length ? changed.sort().join(" ") : "nothing changed"}\n`);
    if (waiting.length) process.stdout.write(`to upload first, then write in ${join(o.out, "assets.json")} and run --link: ${waiting.map((n) => `assets/${n}`).join(" ")}\n`);
  };
  if (o.link) {
    if (!existsSync(o.out)) fail(2, `${o.out} is not there`);
    tell(link(o.out, assets));
    return 0;
  }
  if (typeof WebSocket === "undefined") fail(3, `Node 22 or later is needed, this is ${process.version}`);
  if (!browserPath) fail(3, "no Chrome, Chromium or Edge found: set CHROME_PATH");
  for (const d of ["", "assets", ...(o.check ? ["check"] : [])]) mkdirSync(join(o.out, d), { recursive: true });
  const state = { assets, boards: readJson(join(o.out, "boards.json")), places: new Map(), done: [], failed: [] };
  for (const [file, b] of Object.entries(state.boards)) if (b.from) state.places.set(place(b.from), file.replace(/-(desktop|phone)(-dark)?\.dc\.html$/, ""));
  for (const p of o.pages) state.places.set(place(p.url), p.id);
  const { ws, cleanup } = launch(browserPath);
  let browser;
  try {
    browser = connect(await ws);
    await browser.ready;
    const queue = o.pages.flatMap((p) => o.widths.map((w) => [p, w]));
    await Promise.all(Array.from({ length: Math.min(o.jobs, queue.length) }, async () => { for (let j; (j = queue.shift());) await convert(browser, o, j[0], j[1], state); }));
  } finally { browser?.close(); await cleanup(); }
  writeFileSync(join(o.out, "boards.json"), JSON.stringify(Object.fromEntries(Object.entries(state.boards).sort(([a], [b]) => a.localeCompare(b, "en", { numeric: true }))), null, 1) + "\n");
  tell({ changed: state.done.filter((l) => l.changed).map((l) => l.file), waiting: link(o.out, assets).waiting });
  const look = state.done.filter((l) => l.check?.look).map((l) => l.file);
  if (look.length) process.stdout.write(`look at these, in check/: ${look.join(" ")}\n`);
  if (state.failed.length) process.stdout.write(`not drawn: ${state.failed.join(", ")}\n`);
  return state.failed.length ? 1 : 0;
}

main().then((code) => process.exit(code), (e) => fail(3, `page_to_board: ${e.message}`));
