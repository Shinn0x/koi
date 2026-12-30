// A real browser and the real page server, in front of a stand-in helper that tests can script.
import http from 'node:http'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { spawn, execFileSync } from 'node:child_process'; import assert from 'node:assert/strict';
import { start } from '../server/server.mjs';
export const sleep = ms => new Promise(r => setTimeout(r, ms));
const web = new URL('../web/dist', import.meta.url).pathname, KEY = 'test-key-'.repeat(5);
const chrome = process.env.KOI_CHROME ?? execFileSync('sh', ['-c', 'find ~/.cache/ms-playwright -type f -name chrome 2>/dev/null | sort | tail -1; command -v google-chrome chromium chromium-browser; true']).toString().split('\n').find(Boolean);

const T0 = 1_760_000_000_000;
export const agent = (n, more = {}) => ({ id: `koi-${n}`, name: `Agent ${n}`, folder: `/home/me/work/a${n}`, state: 'work', since: Date.now() - 60000, doing: 'Run the tests', managed: true, attach: `koi attach koi-${n}`, ask: null, kind: null, done: false, steps: 0, subs: [], files: [], log: [{ k: 'you', t: 'Please get the tests passing.' }, { k: 'step', t: 'Read a.py' }, { k: 'bot', t: 'Working on it now.' }], ...more });
export const sub = (id, more = {}) => ({ id, name: `Helper ${id}`, job: 'Reading files', state: 'work', stopped: false, canMsg: true, log: [{ k: 'lead', t: 'Look at the menu' }], ...more });
export const file = (id, name, kind, more = {}) => ({ id, name, kind, size: kind === 'link' ? null : 1200, url: null, at: T0, ...more });

/* a small pretend home: ~/work holds two projects */
export function look({ at = '', name = '', make = false, files = false, recent = false }) {
  const places = ['Home', 'Documents', 'Music'].map((n, i) => ({ name: n, label: i ? `~/${n}` : '~' })), DAY = 864e5;
  if (recent) return { state: 'recent', label: 'Recent', folders: [{ name: 'blog', label: '~/work/blog', at: Date.now() - 4 * DAY, items: 1 }], files: [], places, target: null, why: '' };
  const p = at.trim().replace(/(.)\/$/, '$1'), r = { state: 'missing', label: p, folders: [], target: null, why: '' }, kids = { '~': ['Documents', 'Music', 'work'], '~/Documents': [], '~/Music': [], '~/work': ['blog', 'shop'], '~/work/blog': [], '~/work/shop': [] }, list = (d, part = '') => kids[d].filter(n => n.includes(part)).map(n => ({ name: n, label: `${d}/${n}`, ...(files && { at: Date.now() - (n === 'shop' ? 4 : 65) * DAY, items: n === 'shop' ? 1 : 14 }) })), up = p.slice(0, p.lastIndexOf('/')), last = p.slice(up.length + 1);
  if (p.includes('/.')) return { ...r, state: 'blocked', why: 'The page can use folders inside your home, but not hidden ones.' };
  if (!kids[p]) return kids[up] ? { ...r, state: 'new', folders: list(up, last), target: { label: p, exists: false } } : { ...r, why: `${up} doesn’t exist.` };
  const own = { label: p, exists: true }, to = make ? name && (name === last ? own : { label: `${p}/${name}`, exists: !!kids[`${p}/${name}`] }) : p !== '~' && own;
  return { ...r, state: 'folder', folders: list(p), target: to || null, why: to ? '' : make ? 'Give the new project a name.' : 'Choose a folder inside your home, or create a new project folder here.', ...(files && { files: p === '~/work' ? [{ name: 'all.zip', at: Date.now() - DAY, size: 69700000 }, { name: 'notes.md', at: Date.now() - 1000, size: 1700 }] : [], places }) };
}

export async function open(list = [], { w = 1440, h = 860, first = true } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-page-')), run = path.join(dir, 'run'); fs.mkdirSync(run); fs.writeFileSync(path.join(run, 'key'), KEY);
  const agents = new Map(list.map(a => [a.id, a])), streams = new Set(), calls = [], files = {}, replies = {}, noise = [];
  const helper = http.createServer(async (q, r) => {
    let body = ''; for await (const c of q) body += c;
    if (q.url === '/events') { r.writeHead(200, { 'Content-Type': 'text/event-stream' }); r.write(`event: all\ndata: ${JSON.stringify([...agents.values()])}\n\n`); streams.add(r); r.on('close', () => streams.delete(r)); return; }
    const json = (s, d) => { r.writeHead(s, { 'Content-Type': 'application/json' }); r.end(JSON.stringify(d)); };
    if (q.url === '/folders' && q.method === 'POST') return json(200, look(JSON.parse(body)));
    if (q.url === '/folders') return json(200, replies.folders ?? [{ path: '/home/me/work/blog', label: '~/work/blog' }]);
    if (q.method === 'GET') { const f = files[q.url.split('/').pop()]; if (!f) return json(410, { error: 'That file was moved or deleted.' }); r.writeHead(200, { 'Content-Disposition': `attachment; filename*=UTF-8''${encodeURIComponent(f[0])}`, 'Content-Length': Buffer.byteLength(f[1]) }); return r.end(f[1]); }
    calls.push([q.url, JSON.parse(body || '{}')]); const said = Object.entries(replies).find(([k]) => q.url.endsWith(k))?.[1]; if (said?.wait) await said.wait; said?.status ? json(said.status, said.body) : json(q.url === '/agents' ? 201 : 200, q.url === '/agents' ? { id: 'koi-new' } : {});
  });
  const listen = () => new Promise(d => { fs.rmSync(path.join(run, 'koi.sock'), { force: true }); helper.listen(path.join(run, 'koi.sock'), d); }); await listen();
  const page = await start({ run, web, port: 0, host: '127.0.0.1' }), home = `http://localhost:${page.address().port}`;
  const b = spawn(chrome, ['--headless=new', '--no-sandbox', '--hide-scrollbars', '--use-angle=gl', '--ignore-gpu-blocklist', '--no-first-run', '--remote-debugging-port=0', `--user-data-dir=${dir}/chrome`, 'about:blank'], { stdio: 'ignore' });
  const portFile = path.join(dir, 'chrome/DevToolsActivePort'); for (let i = 0; i < 100 && !(fs.existsSync(portFile) && fs.readFileSync(portFile, 'utf8').includes('\n')); i++) await sleep(50);
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0], tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json(), ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => { ws.onopen = r; });
  let id = 0; const waiting = {}; const c = (method, params = {}) => new Promise(r => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  ws.onmessage = e => { const m = JSON.parse(e.data); waiting[m.id]?.(m); if (m.method === 'Runtime.exceptionThrown') noise.push(m.params.exceptionDetails.exception?.description ?? 'exception'); if (m.method === 'Log.entryAdded' && /Content Security|violat/i.test(m.params.entry.text)) noise.push(m.params.entry.text); };
  for (const d of ['Runtime', 'Page', 'Log']) await c(`${d}.enable`); await c('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  const ev = async x => { const r = await c('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(`${x}\n${r.result.exceptionDetails.exception?.description}`); return r.result?.result?.value; };
  /* waits until the expression is true, and fails with its last value */
  const is = async (name, x, ms = 5000) => { const end = Date.now() + ms; let v; do { v = await ev(x).catch(e => e.message); if (v === true) return; await sleep(60); } while (Date.now() < end); assert.fail(`${name}: ${JSON.stringify(v)}`); };
  const go = async () => { await c('Page.navigate', { url: `${home}/?key=${KEY}` }); await is('page starts', `!!window.app${first ? ' && app.ready' : ''}`, 12000); };
  const tell = (kind, data) => { for (const s of streams) s.write(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`); };
  const key = async (k, code, more = {}) => { for (const type of ['keyDown', 'keyUp']) await c('Input.dispatchKeyEvent', { type, key: k, code: k, windowsVirtualKeyCode: code, ...(type === 'keyDown' ? more : {}) }); };
  const mouse = async (type, x, y) => c('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  await go();
  return { ev, is, c, go, key, mouse, calls, files, replies, noise, home,
    put: (id2, more) => { const a = { ...agents.get(id2) ?? agent(id2.replace('koi-', '')), ...more }; agents.set(id2, a); tell('agent', a); return a; }, gone: i => { agents.delete(i); tell('gone', i); },
    click: q => ev(`(()=>{const e=document.querySelector(${JSON.stringify(q)});if(!e)throw new Error('missing ${q.replace(/['"\\]/g, '')}');e.click()})()`), press: async (x, y) => { await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); },
    size: (width, height) => c('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false }), shot: async f => { if (process.env.KOI_SHOTS) { fs.mkdirSync(process.env.KOI_SHOTS, { recursive: true }); fs.writeFileSync(`${process.env.KOI_SHOTS}/${f}.png`, Buffer.from((await c('Page.captureScreenshot')).result.data, 'base64')); } },
    away: () => { streams.forEach(s => s.destroy()); helper.closeAllConnections(); return new Promise(d => helper.close(d)); }, back: listen,
    close: async () => { const over = new Promise(d => b.once('exit', d)); c('Browser.close'); const late = setTimeout(() => b.kill('SIGKILL'), 3000); await over; clearTimeout(late); ws.close(); page.closeAllConnections(); page.close(); helper.closeAllConnections(); helper.close(); await fs.promises.rm(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }); } };
}
