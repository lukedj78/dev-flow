#!/usr/bin/env node
/**
 * Cloudflare's build-packet.cjs, unchanged but for one thing: the files named in a list are shown to the reviewer also when they are in a folder for
 * tests, fixtures or documents. A script there runs like any other, and the packet would only say that it changed.
 *
 *   node build-packet.cjs <Cloudflare's build-packet.cjs> <a JSON list of paths> [its own options]
 *
 * Their copy is pinned and stays as it is on disk (change_review.py): the rule is added to the text while it is loaded. Exit 2 when the text is not the
 * one this was written for.
 */
const fs = require("fs");
const Module = require("module");

const [script, list, ...rest] = process.argv.slice(2);
const HERE = "  if (TEST_DIR.test(p) || TEST_FILE.test(p)";
const text = fs.readFileSync(script, "utf8").replace(/^#!.*/, "");
if (text.split(HERE).length !== 2) {
  console.error(`${script} is not the version that this script knows`);
  process.exit(2);
}
const shown = `  if (${JSON.stringify(JSON.parse(fs.readFileSync(list, "utf8")))}.includes(p)) return { role: "review", reason: null };\n`;
const it = new Module(script, null);
it.filename = script;
it.paths = Module._nodeModulePaths(require("path").dirname(script));
process.argv = [process.argv[0], script, ...rest];
process.mainModule = it;
it._compile(text.replace(HERE, () => shown + HERE), script);
