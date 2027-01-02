// A real browser and the real page server, in front of a stand-in helper that tests can script.
import http from 'node:http'; import readline from 'node:readline'; import crypto from 'node:crypto'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import { fileURLToPath } from 'node:url'; import { spawn, execFileSync } from 'node:child_process'; import assert from 'node:assert/strict';
import { start } from './page_server.mjs';
export const sleep = ms => new Promise(r => setTimeout(r, ms));
const web = fileURLToPath(new URL('../web/dist', import.meta.url)), KEY = 'test-key-'.repeat(5);
const WINDOWS = process.env.KOI_WINDOWS_NODE; // inside WSL: node.exe, which opens the Chrome of Windows
const chrome = WINDOWS ?? process.env.KOI_CHROME ?? execFileSync('sh', ['-c', 'find ~/.cache/ms-playwright -type f -name chrome 2>/dev/null | sort | tail -1; command -v google-chrome chromium chromium-browser; ls "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" 2>/dev/null; true']).toString().split('\n').find(Boolean);

const T0 = 1_760_000_000_000;
export const MODELS = [['opus', 'Opus 5.6', 'For complex work and everyday tasks'], ['sonnet', 'Sonnet 5.6', 'Most efficient for simpler tasks'], ['haiku', 'Haiku 5.5', 'Fastest for quick answers'], ['claude-opus-5-5', 'Opus 5.5', 'For complex work and everyday tasks', true]].map(([id, name, about, old = false]) => ({ id, name, about, old, full: 'claude-' + name.toLowerCase().replace(/[ .]/g, '-'), efforts: id === 'haiku' ? [] : ['low', 'medium', 'high', ...(old ? [] : ['xhigh', 'max'])] }));
export const agent = (n, more = {}) => ({ id: `koi-${n}`, name: `Agent ${n}`, folder: `/home/me/work/a${n}`, state: 'work', since: Date.now() - 60000, doing: 'Run the tests', managed: true, attach: `koi attach koi-${n}`, ask: null, kind: null, done: false, steps: 0, subs: [], files: [], log: [{ k: 'you', t: 'Please get the tests passing.' }, { k: 'step', t: 'Read a.py' }, { k: 'bot', t: 'Working on it now.' }], ...more });
export const sub = (id, more = {}) => ({ id, name: `Helper ${id}`, job: 'Reading files', state: 'work', end: null, quiet: false, stopped: false, canMsg: true, log: [{ k: 'lead', t: 'Look at the menu' }], ...more });
export const file = (id, name, kind, more = {}) => ({ id, name, kind, size: kind === 'link' ? null : 1200, url: null, at: T0, ...more });

/* a small pretend home: ~/work holds two projects */
/* every text you can see, against what is really behind it. Pictures and the islands are left out */
/* first, everything that opens or fades has to be finished: a half faded text has other colours */
export const hard = `(async()=>{for(let i=0;i<100&&document.getAnimations().some(a=>a.playState==='running'&&isFinite(a.effect.getComputedTiming().endTime));i++)await new Promise(r=>setTimeout(r,50));const C=document.createElement('canvas').getContext('2d',{willReadFrequently:true}),rgba=c=>{C.clearRect(0,0,1,1);C.fillStyle='#000';C.fillStyle=c;C.fillRect(0,0,1,1);const d=C.getImageData(0,0,1,1).data;return [d[0],d[1],d[2],d[3]/255]},lum=c=>{const f=c.slice(0,3).map(v=>(v/=255)<=.03928?v/12.92:((v+.055)/1.055)**2.4);return .2126*f[0]+.7152*f[1]+.0722*f[2]},over=(a,b)=>[0,1,2].map(i=>a[i]*a[3]+b[i]*(1-a[3])).concat(1);
 const night=document.documentElement.dataset.theme==='dark',base=night?[23,28,33,1]:[255,255,255,1],top=[...document.querySelectorAll('dialog[open]')].at(-1),out=new Set();
 for(const e of (top??document.body).querySelectorAll('*')){if(!e.checkVisibility({opacityProperty:true,visibilityProperty:true})||e.closest('#world,.sr,canvas,svg,[aria-disabled=true],:disabled,.term'))continue;const own=[...e.childNodes].some(n=>n.nodeType===3&&n.textContent.trim());if(!own)continue;const r=e.getBoundingClientRect();if(r.width<2||r.height<2||r.bottom<0||r.top>innerHeight)continue;
  const stack=[];let fade=1,pic=false;for(let x=e;x;x=x.parentElement){const s=getComputedStyle(x);fade*=+s.opacity;const b=rgba(s.backgroundColor);if(s.backgroundImage!=='none')pic=true;if(b[3])stack.push(b);if(b[3]===1)break;if(x===top)break;}if(pic)continue;let bg=base;for(const b of stack.reverse())bg=over(b,bg);const c=rgba(getComputedStyle(e).color);c[3]*=fade;const a=lum(over(c,bg)),z=lum(bg),k=(Math.max(a,z)+.05)/(Math.min(a,z)+.05);if(k<4.45)out.add(k.toFixed(1)+' '+e.tagName.toLowerCase()+'.'+String(e.className?.baseVal??e.className).replace(/ /g,'.')+'#'+(e.closest('[id]')?.id??'')+' '+e.textContent.trim().slice(0,24));}return [...out].join(' | ')})()`;
const LIGHT = { name: 'prefers-color-scheme', value: 'light' };
export function look({ at = '', name = '', make = false, files = false, recent = false }) {
  const places = ['Home', 'Documents', 'Music'].map((n, i) => ({ name: n, label: i ? `~/${n}` : '~' })), DAY = 864e5;
  if (recent) return { state: 'recent', label: 'Recent', folders: [{ name: 'blog', label: '~/work/blog', at: Date.now() - 4 * DAY, items: 1 }], files: [], places, target: null, why: '' };
  const p = at.trim().replace(/(.)\/$/, '$1'), r = { state: 'missing', label: p, folders: [], target: null, why: '' }, kids = { '~': ['Documents', 'Music', 'work'], '~/Documents': [], '~/Music': [], '~/work': ['blog', 'shop'], '~/work/blog': [], '~/work/shop': [] }, list = (d, part = '') => kids[d].filter(n => n.includes(part)).map(n => ({ name: n, label: `${d}/${n}`, ...(files && { at: Date.now() - (n === 'shop' ? 4 : 65) * DAY, items: n === 'shop' ? 1 : 14 }) })), up = p.slice(0, p.lastIndexOf('/')), last = p.slice(up.length + 1);
  if (p.includes('/.')) return { ...r, state: 'blocked', why: 'The page can use folders inside your home, but not hidden ones.' };
  if (!kids[p]) return kids[up] ? { ...r, state: 'new', folders: list(up, last), target: { label: p, exists: false } } : { ...r, why: `${up} doesn’t exist.` };
  const own = { label: p, exists: true }, to = make ? name && (name === last ? own : { label: `${p}/${name}`, exists: !!kids[`${p}/${name}`] }) : p !== '~' && own;
  return { ...r, state: 'folder', folders: list(p), target: to || null, why: to ? '' : make ? 'Give the new project a name.' : 'Choose a folder inside your home, or create a new project folder here.', ...(files && { files: p === '~/work' ? [{ name: 'all.zip', at: Date.now() - DAY, size: 69700000 }, { name: 'notes.md', at: Date.now() - 1000, size: 1700 }] : [], places }) };
}

/* a start that fails leaves nothing running, or the whole test run would never end */
import { SKIP, skip } from './skip.mjs'; export { SKIP };
export async function open(list, o) { const undo = []; try { return await begin(undo, list, o); } catch (e) { for (const f of undo.reverse()) await f(); throw e; } }

async function begin(undo, list = [], { w = 1440, h = 860, first = true, hello = false, alerts = { on: false, need: true, done: true, failed: true, computer: true, name: true, sound: false, offered: true, paused: 0, can: true } } = {}) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-page-')), run = path.join(dir, 'run'); fs.mkdirSync(run); fs.writeFileSync(path.join(run, 'key'), KEY);
  const agents = new Map(list.map(a => [a.id, a])), streams = new Set(), calls = [], ids = [], files = {}, replies = {}, noise = [];
  const helper = http.createServer(async (q, r) => {
    let body = ''; for await (const c of q) body += c; if (q.url.startsWith('/projects/docs?')) { const name = decodeURIComponent(q.url.split('name=')[1]), id = `d-${String(calls.filter(c => c[0] === 'doc').length).padStart(12, '0')}`, no = replies['/projects/docs']; calls.push(['doc', name]); files[id] = [name, body]; if (no?.wait) await no.wait; r.writeHead(no?.status ?? 201, { 'Content-Type': 'application/json' }); return r.end(JSON.stringify(no?.body ?? { id, name, size: body.length, kind: /\.md$/.test(name) ? 'doc' : 'file' })); }
    if (q.url.endsWith('/pictures')) body = JSON.stringify({ png: /PNG/.test(body.slice(0, 8)) });
    if (q.url === '/events') { r.writeHead(200, { 'Content-Type': 'text/event-stream' }); r.write(`event: all\ndata: ${JSON.stringify([...agents.values()])}\n\n`); streams.add(r); r.on('close', () => streams.delete(r)); return; }
    const json = (s, d) => { r.writeHead(s, { 'Content-Type': 'application/json' }); r.end(JSON.stringify(d)); };
    if (q.url === '/folders' && q.method === 'POST') return json(200, look(JSON.parse(body)));
    if (q.url === '/folders') return json(200, replies.folders ?? [{ path: '/home/me/work/blog', label: '~/work/blog' }]);
    if (q.url === '/alerts') { const c = q.method === 'POST' ? JSON.parse(body) : {}; if (q.method === 'POST') calls.push([q.url, c]); const { pause, ...rest } = c; Object.assign(alerts, rest, pause !== undefined && { paused: pause ? Date.now() + 36e5 : 0 }); return json(200, alerts); }
    if (q.method === 'GET' && q.url === '/model' && typeof (replies['/model/list'] ?? {}) === 'object') { const x = replies['/model/list'] ?? { body: { usual: null, own: 'Opus 5.6', projects: [], models: MODELS } }; return json(x.status ?? 200, x.body); }
    if (q.method === 'GET' && replies[q.url.split('?')[0]]) { const x = replies[q.url.split('?')[0]]; calls.push([q.url, null]); if (x.wait) await x.wait; return json(x.status ?? 200, x.body); }
    if (q.method === 'GET' && /^\/projects\/[\w-]+\/agents$/.test(q.url)) return json(200, { agents: [], best: null });
    if (q.method === 'GET') { const f = files[q.url.split('/').pop()]; if (!f) return json(410, { error: 'That file was moved or deleted.' }); r.writeHead(200, { 'Content-Disposition': `attachment; filename*=UTF-8''${encodeURIComponent(f[0])}`, 'Content-Length': Buffer.byteLength(f[1]) }); return r.end(f[1]); }
    const told = JSON.parse(body || '{}'); if (q.url.endsWith('/send')) { if (!/^[\w-]{8,64}$/.test(told.id)) noise.push('a message without an id'); ids.push(told.id); delete told.id; } calls.push([q.url, told]); let said = Object.entries(replies).filter(([k]) => q.url.endsWith(k)).sort((x, y) => y[0].length - x[0].length)[0]?.[1]; if (typeof said === 'function') said = await said(JSON.parse(body || '{}'), q.url); if (said?.wait) await said.wait; said?.status ? json(said.status, said.body) : json(q.url === '/agents' ? 201 : 200, q.url === '/agents' ? { id: 'koi-new' } : {});
  });
  /* the helper's side of a terminal: what the page typed is in got, sizes in sizes */
  const terms = [], shut = { full: false, refuse: false };
  helper.on('upgrade', (q, s) => {
    if (shut.refuse) return s.end('HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n');
    s.write(`HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: ${crypto.createHash('sha1').update(q.headers['sec-websocket-key'] + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').digest('base64')}\r\n\r\n`);
    const put = (kind, d) => { const b = Buffer.from(d), h = b.length < 126 ? [0x80 | kind, b.length] : [0x80 | kind, 126, b.length >> 8, b.length & 255]; s.write(Buffer.concat([Buffer.from(h), b])); };
    const one = { url: q.url, got: '', sizes: [], open: true, show: text => put(2, text), state: (state, others = 0) => put(1, JSON.stringify({ state, others })), drop: () => s.destroy(), bye: () => { put(8, [3, 232]); } }; terms.push(one); let data = Buffer.alloc(0); s.on('error', () => {}); s.on('close', () => { one.open = false; });
    if (shut.full) { one.state('full'); return one.bye(); }
    s.on('data', d => { data = Buffer.concat([data, d]); for (;;) { if (data.length < 2) return; let n = data[1] & 127, at = 2; if (n === 126) { if (data.length < 4) return; n = data.readUInt16BE(2); at = 4; } if (data.length < at + 4 + n) return; const kind = data[0] & 15, mask = data.subarray(at, at + 4), text = Buffer.from(data.subarray(at + 4, at + 4 + n).map((b, i) => b ^ mask[i % 4])); data = data.subarray(at + 4 + n);
      if (kind === 1) { one.sizes.push(JSON.parse(text).size); if (one.sizes.length === 1) { one.state('open'); one.show('\x1b[31mRED\x1b[0m \x1b[1mbold\x1b[0m ready\r\n> '); } } else if (kind === 2) one.got += text; else if (kind === 8) s.end(); } });
  });
  const listen = () => new Promise(d => { fs.rmSync(path.join(run, 'koi.sock'), { force: true }); helper.listen(path.join(run, 'koi.sock'), d); }); await listen(); undo.push(() => { helper.closeAllConnections(); helper.close(); });
  const page = await start({ run, web }), home = `http://localhost:${page.port}`; undo.push(() => page.close());
  /* A small shell stands between: when this test ends in any way, its line to us closes, and it ends the browser and removes the folder. */
  const GUARD = 'd=$1; shift; "$@" >/dev/null 2>&1 3<&- & b=$!; (cat <&3 >/dev/null; kill -9 $b 2>/dev/null; n=0; while [ -e "$d" ] && [ $n -lt 50 ]; do rm -rf "$d" 2>/dev/null; n=$((n+1)); sleep .1; done) & wait $b; c=$?; [ -e "$d" ] || exit 0; exit $c';
  const flags = ['--headless=new', '--no-sandbox', '--hide-scrollbars', '--window-size=1600,1100', ...(process.env.CI ? ['--use-angle=swiftshader', '--enable-unsafe-swiftshader'] : ['--use-angle=gl']), '--ignore-gpu-blocklist', '--no-first-run'];
  const b = WINDOWS ? spawn(WINDOWS, [execFileSync('wslpath', ['-w', process.env.KOI_WINDOWS_RELAY]).toString().trim(), ...flags], { stdio: ['pipe', 'pipe', 'inherit', 'pipe'] }) : spawn('sh', ['-c', GUARD, 'sh', dir, chrome, ...flags, '--remote-debugging-port=0', `--user-data-dir=${dir}/chrome`, 'about:blank'], { stdio: ['ignore', 'ignore', 'ignore', 'pipe'] }); b.stdio[3].on('error', () => {}); b.once('exit', () => b.stdio[3].destroy());
  undo.push(() => { if (b.exitCode !== null || b.signalCode) return; const over = new Promise(d => b.once('exit', d)); b.stdio[3].end(); return over; });
  let ws; if (WINDOWS) { ws = { send: x => b.stdin.write(x + '\n'), close: () => b.stdin.end() }; b.stdin.on('error', () => {}); readline.createInterface({ input: b.stdout }).on('line', data => ws.onmessage({ data })); undo.push(() => ws.close()); } else {
  const portFile = path.join(dir, 'chrome/DevToolsActivePort'); for (let i = 0; i < (process.env.CI ? 800 : 200) && b.exitCode === null && !(fs.existsSync(portFile) && fs.readFileSync(portFile, 'utf8').includes('\n')); i++) await sleep(50);
  if (!fs.existsSync(portFile)) assert.fail(`Chrome didn’t start (exit code ${b.exitCode})`);
  const port = fs.readFileSync(portFile, 'utf8').split('\n')[0], tab = await (await fetch(`http://127.0.0.1:${port}/json/new?about:blank`, { method: 'PUT' })).json(); ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => { ws.onopen = r; }); undo.push(() => ws.close()); }
  let id = 0; const waiting = {}; const c = (method, params = {}) => new Promise(r => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  ws.onmessage = e => { const m = JSON.parse(e.data); waiting[m.id]?.(m); if (m.method === 'Runtime.exceptionThrown') noise.push(m.params.exceptionDetails.exception?.description ?? 'exception'); if (m.method === 'Log.entryAdded' && /Content Security|violat/i.test(m.params.entry.text)) noise.push(m.params.entry.text); };
  for (const d of ['Runtime', 'Page', 'Log']) await c(`${d}.enable`); await c('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: false });
  await c('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'no-preference' }, LIGHT] });  // not whatever this computer is set to
  /* Without a graphics card every frame takes long, so there most frames move things but skip the drawing. A test about pictures sets window.everyFrame. */
  if (process.env.CI) await c('Page.addScriptToEvaluateOnNewDocument', { source: WINDOWS ? skip(1000) : SKIP });  // GitHub’s Windows computers are the slowest
  /* The leaves move all the time. That is too much for GitHub's Macs, which have no graphics card. The tests on Linux keep them. */
  const ev = async x => { const r = await c('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(`${x}\n${r.result.exceptionDetails.exception?.description}`); return r.result?.result?.value; };
  /* waits until the expression is true, and fails with its last value */
  const is = async (name, x, ms = 5000) => { const end = Date.now() + ms * (process.env.CI ? 4 : 1); let v; do { v = await ev(x).catch(e => e.message); if (v === true) return; await sleep(60); } while (Date.now() < end); assert.fail(`${name}: ${JSON.stringify(v)}`); };
  /* waits until the camera and the islands stop moving, so a click lands where it was aimed */
  const still = () => is('comes to rest', `new Promise(r=>{const at=()=>JSON.stringify([app.cam.position,...app.agents.map(a=>a.pos)].map(p=>p.toArray().map(n=>n.toFixed(2)))),was=at();let n=0;const next=()=>++n<8?requestAnimationFrame(next):r(at()===was);setTimeout(()=>r('no frames'),3000);next()})`, 12000);
  if (!hello) await c('Page.addScriptToEvaluateOnNewDocument', { source: `try{localStorage.setItem('koi.hello','1')}catch{}` }); // the welcome would lie over everything
  const go = async () => { await c('Page.navigate', { url: `${home}/?key=${KEY}` }); await is('page starts', `!!window.app${first ? ' && app.ready' : ''}`, 12000); };
  const tell = (kind, data) => { for (const s of streams) s.write(`event: ${kind}\ndata: ${JSON.stringify(data)}\n\n`); };
  const key = async (k, code, more = {}) => { for (const type of ['keyDown', 'keyUp']) await c('Input.dispatchKeyEvent', { type, key: k, code: k, windowsVirtualKeyCode: code, ...(type === 'keyDown' ? more : {}) }); };
  const mouse = async (type, x, y) => c('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
  await go();
  return { dir, ev, is, still, c, tell, go, key, mouse, hover: (x, y) => c('Input.dispatchMouseEvent', { type: 'mouseMoved', x, y, button: 'none' }), calls, ids, files, replies, noise, streams, home, terms, shut,
    put: (id2, more) => { const a = { ...agents.get(id2) ?? agent(id2.replace('koi-', '')), ...more }; agents.set(id2, a); tell('agent', a); return a; }, gone: i => { agents.delete(i); tell('gone', i); },
    click: q => ev(`(()=>{const e=document.querySelector(${JSON.stringify(q)});if(!e)throw new Error('missing ${q.replace(/['"\\]/g, '')}');e.click()})()`), press: async (x, y) => { await mouse('mousePressed', x, y); await mouse('mouseReleased', x, y); },
    look: async name => { if (!await ev(`document.querySelector('#pop').matches(':popover-open')`)) await ev(`document.querySelector('#lookBtn').click()`); await ev(`[...document.querySelectorAll('#pop button')].find(b=>b.querySelector('strong').textContent===${JSON.stringify(name)}).click()`); },
    size: (width, height, mobile = false, scale = 1) => c('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: scale, mobile }), shot: async f => { if (process.env.KOI_SHOTS) { fs.mkdirSync(process.env.KOI_SHOTS, { recursive: true }); fs.writeFileSync(`${process.env.KOI_SHOTS}/${f}.png`, Buffer.from((await c('Page.captureScreenshot')).result.data, 'base64')); } },
    away: () => { streams.forEach(s => s.destroy()); helper.closeAllConnections(); return new Promise(d => helper.close(d)); }, back: listen,
    close: async () => { const over = new Promise(d => b.once('exit', d)); c('Browser.close'); const late = setTimeout(() => b.kill('SIGKILL'), 3000); await over; clearTimeout(late); ws.close(); page.close(); helper.closeAllConnections(); helper.close(); await fs.promises.rm(dir, { recursive: true, force: true, maxRetries: 20, retryDelay: 100 }); } };
}
