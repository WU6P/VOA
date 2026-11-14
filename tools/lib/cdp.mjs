// cdp.mjs — launch headless Chrome and talk the DevTools Protocol to it.
//
// Vendored from ../clickthrough/lib/cdp.mjs so tools/web_check.mjs runs from a
// plain clone (and in CI).  Local changes: Chrome is also looked for on Linux,
// and --no-sandbox is passed under CI (Ubuntu 24.04's AppArmor blocks the
// unprivileged user namespaces Chrome's sandbox needs).
//
// No dependencies: Node 22+ has a global WebSocket.  One browser-level socket,
// flattened sessions per page, so several pages could share a browser.
//
// Deliberately NOT passed: --disable-gpu.  Every older test_page.mjs in this
// directory uses it, and it switches WebGL2 off entirely, which would read as
// "blank canvas" on chaos and game_life.

import { spawn } from 'node:child_process';
import { mkdtempSync, rmSync, readFileSync, existsSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';

export const CHROME = process.env.CHROME
  || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
    '/usr/bin/google-chrome', '/usr/bin/google-chrome-stable', '/usr/bin/chromium', '/usr/bin/chromium-browser']
    .find((p) => existsSync(p))
  || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export class Browser {
  static async launch({ headless = true } = {}) {
    const profile = mkdtempSync(path.join(tmpdir(), 'clickthrough-'));
    const args = [
      headless ? '--headless=new' : '',
      process.env.CI ? '--no-sandbox' : '',
      '--remote-debugging-port=0', `--user-data-dir=${profile}`,
      '--no-first-run', '--no-default-browser-check', '--mute-audio',
      '--autoplay-policy=no-user-gesture-required',
      '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
      '--disable-backgrounding-occluded-windows',
      '--disable-features=Translate,MediaRouter,OptimizationHints',
      'about:blank',
    ].filter(Boolean);
    const proc = spawn(CHROME, args, { stdio: 'ignore' });
    let wsPath = null;
    for (let i = 0; i < 80 && !wsPath; i++) {
      await sleep(150);
      try {
        const [port, p] = readFileSync(path.join(profile, 'DevToolsActivePort'), 'utf8').split('\n');
        if (port && p) wsPath = `ws://127.0.0.1:${port.trim()}${p.trim()}`;
      } catch { /* not yet */ }
    }
    if (!wsPath) {
      proc.kill();
      throw new Error(`Chrome did not start (${CHROME}) — set CHROME to its path`);
    }
    const b = new Browser(proc, profile);
    await b.connect(wsPath);
    return b;
  }

  constructor(proc, profile) {
    this.proc = proc;
    this.profile = profile;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = new Map();      // sessionId -> Set(fn(method, params))
    this.closed = false;
  }

  connect(url) {
    this.ws = new WebSocket(url);
    this.ws.onmessage = (ev) => {
      const msg = JSON.parse(ev.data);
      if (msg.id !== undefined) {
        const p = this.pending.get(msg.id);
        if (!p) return;
        this.pending.delete(msg.id);
        clearTimeout(p.timer);
        msg.error ? p.reject(new Error(`${p.method}: ${msg.error.message}`)) : p.resolve(msg.result);
      } else {
        const set = this.listeners.get(msg.sessionId || '');
        if (set) for (const fn of set) fn(msg.method, msg.params);
      }
    };
    this.ws.onclose = () => {
      this.closed = true;
      for (const p of this.pending.values()) p.reject(new Error('browser connection closed'));
      this.pending.clear();
    };
    return new Promise((res, rej) => { this.ws.onopen = res; this.ws.onerror = rej; });
  }

  send(method, params = {}, sessionId, timeoutMs = 30000) {
    if (this.closed) return Promise.reject(new Error('browser connection closed'));
    const id = this.nextId++;
    const msg = { id, method, params };
    if (sessionId) msg.sessionId = sessionId;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        if (this.pending.has(id)) {
          this.pending.delete(id);
          reject(new Error(`${method} timed out after ${timeoutMs} ms`));
        }
      }, timeoutMs);
      this.pending.set(id, { resolve, reject, timer, method });
      this.ws.send(JSON.stringify(msg));
    });
  }

  async newPage() {
    const { targetId } = await this.send('Target.createTarget', { url: 'about:blank' });
    const { sessionId } = await this.send('Target.attachToTarget', { targetId, flatten: true });
    return new Page(this, sessionId, targetId);
  }

  async close() {
    try { await this.send('Browser.close', {}, undefined, 3000); } catch { /* already gone */ }
    try { this.ws.close(); } catch { /* */ }
    try { this.proc.kill(); } catch { /* */ }
    await sleep(200);
    // Chrome can still be flushing its profile as it exits (ENOTEMPTY).  A
    // leftover temp folder is harmless; a throw here would end the whole run.
    try {
      rmSync(this.profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    } catch { /* left in the temp dir */ }
  }
}

export class Page {
  constructor(browser, sessionId, targetId) {
    this.browser = browser;
    this.sessionId = sessionId;
    this.targetId = targetId;
    this.handlers = new Set();
    browser.listeners.set(sessionId, this.handlers);
  }

  send(method, params, timeoutMs) {
    return this.browser.send(method, params, this.sessionId, timeoutMs);
  }

  on(fn) { this.handlers.add(fn); }

  /** Evaluate an async function body in the page and return its value. */
  async eval(body, timeoutMs = 30000) {
    const r = await this.send('Runtime.evaluate', {
      expression: `(async () => { ${body} })()`,
      returnByValue: true, awaitPromise: true, userGesture: true,
    }, timeoutMs);
    if (r.exceptionDetails) {
      const d = r.exceptionDetails;
      throw new Error(d.exception?.description || d.text);
    }
    return r.result.value;
  }
}
