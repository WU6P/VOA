// build_single.mjs — the whole web page as ONE offline HTML file:
// engine, page scripts, coefficient/antenna/land/callsign data and CSS
// inlined, so it opens from file:// (a phone's Files app, a laptop on a plane)
// with no server and no network.
//
//     node tools/build_single.mjs            # -> dist/voacap.html
//
// The ES modules are bundled by a deliberately small bundler that knows the
// only forms this code base uses (import {..} / import * as X / export
// function|const|let|class) and fails loudly on anything else.  Each module
// becomes a function; exported functions are put on its exports object
// before its imports run, so the one import cycle (luffy -> output2 ->
// output -> plots -> luffy) resolves just as ES modules do.  fetch() of the
// data files is answered from the inlined copies.  The engine runs in a Blob
// worker; if the browser refuses one (some do from file://) it runs in the
// page instead.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

export const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
const read = (p) => readFileSync(path.join(ROOT, p), 'utf8');

function fail(msg) { throw new Error('build_single: ' + msg); }

// one module -> the body of `(exports, __req) => { ... }`
function transform(id, src) {
  const imports = [], fnExports = [], valExports = [];
  src = src.replace(/^import\s+([\s\S]*?)\s+from\s+'([^']+)';?[ \t]*$/gm, (m, what, from) => {
    if (!from.startsWith('.')) fail(`${id}: import from ${from} is not bundleable`);
    const dep = path.posix.normalize(path.posix.join(path.posix.dirname(id), from));
    what = what.trim();
    let mm;
    if ((mm = /^\*\s+as\s+([A-Za-z_$][\w$]*)$/.exec(what))) imports.push(`const ${mm[1]} = __req(${JSON.stringify(dep)});`);
    else if ((mm = /^\{([\s\S]*)\}$/.exec(what))) {
      const names = mm[1].split(',').map((x) => x.trim()).filter(Boolean).map((x) => {
        const r = /^([A-Za-z_$][\w$]*)(?:\s+as\s+([A-Za-z_$][\w$]*))?$/.exec(x);
        if (!r) fail(`${id}: cannot parse import name ${x}`);
        return r[2] ? `${r[1]}: ${r[2]}` : r[1];
      });
      imports.push(`const { ${names.join(', ')} } = __req(${JSON.stringify(dep)});`);
    } else fail(`${id}: unsupported import ${what}`);
    return '';
  });
  src = src.replace(/^export\s+((?:async\s+)?function\*?)\s+([A-Za-z_$][\w$]*)/gm, (m, kw, name) => { fnExports.push(name); return `${kw} ${name}`; });
  src = src.replace(/^export\s+(const|let|class)\s+([A-Za-z_$][\w$]*)/gm, (m, kw, name) => { valExports.push(name); return `${kw} ${name}`; });
  src = src.replace(/^export\s*\{([^}]*)\};?[ \t]*$/gm, (m, list) => {     // export { a, b }
    for (const x of list.split(',').map((t) => t.trim()).filter(Boolean)) {
      if (!/^[A-Za-z_$][\w$]*$/.test(x)) fail(`${id}: cannot parse export ${x}`);
      valExports.push(x);
    }
    return '';
  });
  if (/^\s*(import|export)\b/m.test(src)) fail(`${id}: an import/export form the bundler does not know is left`);
  if (/import\.meta/.test(src)) fail(`${id}: import.meta must be patched before bundling`);
  const head = fnExports.map((n) => `exports.${n} = ${n};`)
    .concat(valExports.map((n) => `Object.defineProperty(exports, ${JSON.stringify(n)}, { get: () => ${n}, enumerable: true });`));
  return { imports, body: head.join('\n') + '\n' + imports.join('\n') + '\n' + src };
}

function collect(entry, patches = {}) {
  const mods = new Map(), order = [];
  const visit = (id) => {
    if (mods.has(id)) return;
    let src = read(id);
    for (const [from, to] of patches[id] || []) {
      if (!src.includes(from)) fail(`${id}: patch target moved: ${from.slice(0, 60)}`);
      src = src.replace(from, to);
    }
    const t = transform(id, src);
    mods.set(id, t);
    for (const line of t.imports) visit(/__req\("([^"]+)"\)/.exec(line)[1]);
    order.push(id);
  };
  visit(entry);
  return { mods, order };
}

/** A classic script that defines every module and runs `entry`. */
export function bundle(entry, { patches = {}, prelude = '', run = true } = {}) {
  const { mods, order } = collect(entry, patches);
  let out = '(() => {\n"use strict";\n' + prelude + '\nconst __defs = {}, __cache = {};\n'
    + 'const __req = (id) => { let e = __cache[id]; if (e) return e; e = __cache[id] = {}; __defs[id](e); return e; };\n';
  for (const id of order) out += `__defs[${JSON.stringify(id)}] = (exports) => {\n${mods.get(id).body}\n};\n`;
  if (run) out += `__req(${JSON.stringify(entry)});\n`;
  return out + '})();\n';
}

// fetch() answered from inlined JSON (keys are the URLs the scripts ask for)
const fetchShim = (table) => `const __DATA = ${table};
const fetch = (u) => (u in __DATA
  ? Promise.resolve({ ok: true, status: 200, json: () => Promise.resolve(__DATA[u]) })
  : Promise.reject(new Error('offline build: no ' + u)));`;

export function workerSource() {
  const data = `{ "../data/coeffs.json": ${read('data/coeffs.json')}, "../data/antennas.json": ${read('data/antennas.json')} }`;
  return bundle('web/worker.js', { prelude: fetchShim(data) });
}

export function build() {
  const worker = workerSource();
  const pageData = `{ "land.json": ${read('web/land.json')}, "ham/dxcc.json": ${read('web/ham/dxcc.json')}, "ham/itu.json": ${read('web/ham/itu.json')}, "ham/cty.json": ${read('web/ham/cty.json')} }`;
  // the engine in a Blob worker, or in the page when that is refused
  const workerShim = `
function __makeWorker() {
  const src = document.getElementById('voa-worker').textContent;
  let w = null, inpage = null, failed = false, queue = [], dead = false;
  const api = { onmessage: null, onerror: null,
    postMessage(m) { if (dead) return; if (inpage) inpage(m); else { queue.push(m); if (w) w.postMessage(m); } },
    terminate() { dead = true; queue = []; if (w) w.terminate(); w = null; } };   // the page's Cancel
  const fallback = () => {
    if (inpage || dead) return;
    const fakeSelf = { onmessage: null, postMessage: (d) => setTimeout(() => !dead && api.onmessage && api.onmessage({ data: d }), 0) };
    new Function('self', src)(fakeSelf);
    inpage = (m) => setTimeout(() => !dead && fakeSelf.onmessage({ data: m }), 0);
    const q = queue; queue = []; for (const m of q) inpage(m);
  };
  if (/[?&]inpage=1/.test(location.search)) { fallback(); return api; }   // force the in-page engine (tests)
  try {
    w = new Worker(URL.createObjectURL(new Blob([src], { type: 'text/javascript' })));
    w.onmessage = (e) => { queue = []; if (api.onmessage) api.onmessage(e); };
    w.onerror = () => { w = null; fallback(); };
  } catch (e) { fallback(); }
  return api;
}`;
  const app = bundle('web/app.js', {
    prelude: fetchShim(pageData) + workerShim,
    patches: { 'web/app.js': [["new Worker(new URL('./worker.js', import.meta.url), { type: 'module' })", '__makeWorker()']] },
  });
  let html = read('web/index.html');
  // the "download it as one file" link, in the file itself
  const link = /<!--offline-link-->[\s\S]*?<!--\/offline-link-->/;
  if (!link.test(html)) fail('index.html: offline-link markers moved');
  html = html.replace(link, 'This is the one-file copy: it needs no server and no network.');
  const tag = '<script type="module" src="app.js"></script>';
  if (!html.includes(tag)) fail('index.html: app.js script tag moved');
  const safe = (s) => { if (/<\/script/i.test(s)) fail('a script contains </script'); return s; };
  html = html.replace(tag, () => `<script type="text/plain" id="voa-worker">${safe(worker)}</script>\n<script>${safe(app)}</script>`);
  html = html.replace('<title>VOACAP in JS</title>', '<title>VOACAP in JS (offline)</title>');
  mkdirSync(path.join(ROOT, 'dist'), { recursive: true });
  const out = path.join(ROOT, 'dist', 'voacap.html');
  writeFileSync(out, html);
  return { out, bytes: Buffer.byteLength(html) };
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  const r = build();
  console.log(`${path.relative(ROOT, r.out)}: ${(r.bytes / 1e6).toFixed(2)} MB`);
}
