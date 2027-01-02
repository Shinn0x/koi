// On a real Windows, with Koi inside WSL: the folder question while you plan a project, in a real Chrome window, with the real mouse, touchpad steps and keys of Windows.
// node tests/windows.mjs <old|new> <folder for pictures>: old shows the fault of Koi 1.1.0, new proves that it is gone. Only for GitHub's throwaway machines: it moves the mouse and types.
import { spawn, spawnSync, execFileSync } from 'node:child_process'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import os from 'node:os'; import path from 'node:path'; import readline from 'node:readline';
import { SKIP } from './skip.mjs';
if (process.platform !== 'win32' || process.env.GITHUB_ACTIONS !== 'true') { console.error('This only runs on GitHub’s own machines.'); process.exit(2); }
const [what, out] = process.argv.slice(2), sleep = ms => new Promise(r => setTimeout(r, ms)), DISTRO = 'Ubuntu-22.04', CHROME = 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe', DESK = '/home/me/.local/state/koi/desk';
fs.mkdirSync(out, { recursive: true }); for (const k of ['log', 'error']) { const real = console[k]; console[k] = (...x) => { real(...x); fs.appendFileSync(path.join(out, `${what}.txt`), x.join(' ') + '\n'); }; } const key = execFileSync('wsl', ['-d', DISTRO, '-u', 'me', '--', 'cat', '/home/me/.local/state/koi/run/key']).toString().trim(), q = s => `document.querySelector(${JSON.stringify(s)})`, text = s => `(${q(s)}?.textContent??'')`;

/* the real input of Windows */
const HAND = `
Add-Type -AssemblyName System.Windows.Forms
Add-Type -Namespace U -Name I -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware(); [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y); [DllImport("user32.dll")] public static extern void mouse_event(uint f, uint x, uint y, int d, IntPtr e);'
[void][U.I]::SetProcessDPIAware(); $s = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds; "$($s.Width) $($s.Height)"
while ($null -ne ($l = [Console]::In.ReadLine())) { $w = $l.Split(' ', 2)
  if ($w[0] -eq 'move') { $to = $w[1].Split(' '); $p = [System.Windows.Forms.Cursor]::Position; 1..12 | % { [void][U.I]::SetCursorPos([int]($p.X + ([int]$to[0] - $p.X) * $_ / 12), [int]($p.Y + ([int]$to[1] - $p.Y) * $_ / 12)); Start-Sleep -Milliseconds 25 } }
  if ($w[0] -eq 'click') { [U.I]::mouse_event(2, 0, 0, 0, [IntPtr]::Zero); Start-Sleep -Milliseconds 60; [U.I]::mouse_event(4, 0, 0, 0, [IntPtr]::Zero) }
  if ($w[0] -eq 'wheel') { [U.I]::mouse_event(0x800, 0, 0, [int]$w[1], [IntPtr]::Zero) }
  if ($w[0] -eq 'keys') { [System.Windows.Forms.SendKeys]::SendWait($w[1]) }
  'ok' }`;
const hand = spawn('powershell', ['-NoProfile', '-EncodedCommand', Buffer.from(HAND, 'utf16le').toString('base64')], { stdio: ['pipe', 'pipe', 'inherit'] }), said = []; let heard; readline.createInterface({ input: hand.stdout }).on('line', l => { said.push(l); heard?.(); });
const hear = async () => { while (!said.length) await new Promise(r => { heard = r; }); return said.shift(); }, os_ = async x => { hand.stdin.write(x + '\n'); return hear(); }, screen = (await hear()).split(' ').map(Number); console.log('screen', screen.join('x'));

/* a visible Chrome, as large as the screen. scale is what you set in the display settings of Windows */
async function browser(scale) {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'koi-')), b = spawn(CHROME, ['--no-sandbox', '--no-first-run', '--no-default-browser-check', '--disable-features=Translate', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist', `--force-device-scale-factor=${scale}`, '--window-position=0,0', `--window-size=${Math.floor(screen[0] / scale)},${Math.floor((screen[1] - 40) / scale)}`, '--remote-debugging-port=0', `--user-data-dir=${dir}`, 'about:blank'], { stdio: 'ignore' });
  const file = path.join(dir, 'DevToolsActivePort'); while (!(fs.existsSync(file) && fs.readFileSync(file, 'utf8').includes('\n'))) await sleep(50);
  const port = fs.readFileSync(file, 'utf8').split('\n')[0]; let tab; while (!(tab = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find(t => t.type === 'page'))) await sleep(50);
  const ws = new WebSocket(tab.webSocketDebuggerUrl); await new Promise(r => { ws.onopen = r; }); let id = 0; const waiting = {}; ws.onmessage = e => { const m = JSON.parse(e.data); waiting[m.id]?.(m); }; const c = (method, params = {}) => new Promise(r => { waiting[++id] = r; ws.send(JSON.stringify({ id, method, params })); });
  await c('Page.enable'); await c('Page.addScriptToEvaluateOnNewDocument', { source: `try{localStorage.setItem('koi.hello','1')}catch{};addEventListener('mousemove',e=>{window.lastMouse=[e.clientX,e.clientY]},true);${SKIP}` });
  const ev = async x => { const r = await c('Runtime.evaluate', { expression: x, awaitPromise: true, returnByValue: true }); if (r.result?.exceptionDetails) throw new Error(`${x}\n${r.result.exceptionDetails.exception?.description}`); return r.result?.result?.value; };
  const shot = async name => fs.writeFileSync(path.join(out, `${what}-${name}.png`), Buffer.from((await c('Page.captureScreenshot')).result.data, 'base64'));
  const is = async (name, x, ms = 30000) => { const end = Date.now() + ms; let v; do { v = await ev(x).catch(e => e.message); if (v === true) { console.log('ok  ', `${scale * 100}%`, name); return; } await sleep(80); } while (Date.now() < end); await shot('failed'); throw new Error(`${name}: ${JSON.stringify(v)}\n${await ev(text('dialog[open]'))}`); };
  await c('Page.navigate', { url: `http://localhost:4747/?key=${key}` }); await is('Koi opens', '!!window.app', 60000); await c('Page.bringToFront');
  /* where the page lies on the screen: the mouse itself tells */
  let off; const place = async () => { const at = [screen[0] / 2, screen[1] / 2].map(Math.round); await os_(`move ${at[0] - 9} ${at[1] - 9}`); await ev('window.lastMouse=null'); for (let i = 0; i < 20; i++) { await os_(`move ${at.join(' ')}`); await sleep(150); const m = await ev('window.lastMouse&&[...window.lastMouse,devicePixelRatio]'); if (m) { off = [at[0] - m[0] * m[2], at[1] - m[1] * m[2]]; return; } await os_(`move ${at[0] - 9} ${at[1] - 9}`); } throw new Error('the mouse never reached the page'); };
  const point = async s => { const [x, y, d] = await ev(`(()=>{const r=${q(s)}.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2,devicePixelRatio]})()`); await os_(`move ${Math.round(off[0] + x * d)} ${Math.round(off[1] + y * d)}`); await sleep(350); };
  await place(); return { ev, is, shot, place, point, click: async s => { await point(s); await os_('click'); await sleep(200); }, close: async () => { c('Browser.close'); await new Promise(r => { b.once('exit', r); setTimeout(() => { spawnSync('taskkill', ['/T', '/F', '/PID', String(b.pid)], { stdio: 'ignore' }); r(); }, 5000); }); } };
}
const CARD = '#planBox .ask', yes = `(()=>{const e=${q(CARD + ' #yes')};return !!e&&e.checkVisibility()&&!e.disabled})()`, grey = `!!${q(CARD + ' #yes')}?.disabled`, hint = `!!${q(CARD + ' .far')}?.checkVisibility()`;
const ASKS = `/Do you trust the files/.test(${text(CARD)})`;
/* Koi 1.1.0 has a second fault: an answer that arrives after newer news replaces it, and the window stays on "Reading your idea" until you load the page again. Koi 1.1.1 must never need that */
const late = async t => { for (let i = 0; i < 100; i++) { if (await t.ev(ASKS)) return; await sleep(150); } const both = await t.ev(`fetch('/api/projects').then(r=>r.json()).then(r=>[app.store.drafts[0]?.state,r.drafts[0]?.state].join(' '))`); console.log('the second fault of 1.1.0. The page believes, and Koi says:', both); assert.equal(both, 'thinking asking');
  await t.shot('late'); await t.ev('setTimeout(()=>location.reload(),50),window.old=1'); await t.is('loaded again', '!window.old && !!window.app?.agents.find(a=>a.draft)', 60000); await t.ev('app.select(app.agents.find(a=>a.draft))'); };
const idea = async (t, words) => { const see = s => `!!${q(s)}?.checkVisibility()`; await t.is('a button for a new agent', `${see('#newBtn')}||${see('#firstBtn')}`); await t.click(await t.ev(see('#newBtn')) ? '#newBtn' : '#firstBtn');  /* without agents there is only one, in the middle */ await t.is('New agent', `${q('#fresh')}.open`); await t.click('#idea'); await os_(`keys ${words}`); await t.is('typed', `${q('#idea')}.value===${JSON.stringify(words)}`); await sleep(500); await t.click('#fresh .planIt'); if (what === 'old') await late(t); await t.is('the folder question', ASKS); await sleep(1200); };
const film = spawn('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'gdigrab', '-framerate', '12', '-i', 'desktop', '-c:v', 'libx264', '-preset', 'ultrafast', '-pix_fmt', 'yuv420p', path.join(out, `${what}.mp4`)], { stdio: ['pipe', 'ignore', 'inherit'] }); film.on('error', e => console.log('no recording:', e.message));
const keep = spawn('wsl', ['-d', DISTRO, '-u', 'me', '--', 'sleep', '1200'], { stdio: 'ignore' }); let bad = 0;
try {
  if (what === 'old') {
    const t = await browser(1); await idea(t, 'A shop for my harbor photos ask me first'); await t.is('the fault: Yes is grey and asks to scroll', `${grey} && /Scroll to the end/.test(${text(CARD)})`); await t.is('the fault: no folder', `!${q(CARD + ' code')}`); await t.point(CARD); for (let i = 0; i < 8; i++) { await os_('wheel -120'); await sleep(200); } await t.click(CARD + ' #yes'); await sleep(800); await t.is('the fault: scrolling changes nothing', grey); await t.shot('stuck'); await sleep(1200); await t.close();
  } else {
    /* the question that was stuck before the update */
    let t = await browser(1); await t.ev(`app.select(app.agents.find(a=>a.draft))`); await t.is('the same question, after the update', `/Do you trust the files/.test(${text(CARD)})`); await sleep(1200); await t.is('the whole folder', `${text(CARD + ' code')}===${JSON.stringify(DESK)}`); await t.is('Yes at once, without a word about scrolling', `${yes} && !${hint}`); await t.shot('folder'); await sleep(1500);
    await t.click(CARD + ' #yes'); await t.is('it was sent, or already the next step', `/sent/i.test(${text('#planBox h3')}) || !/Do you trust/.test(${text('#planBox')})`); await t.shot('sent'); await t.is('the next step', `${q('#planBox')}.open && !/Do you trust|was sent/.test(${text('#planBox')}) && !${q(CARD)}?.checkVisibility()`, 60000); await sleep(2000); await t.shot('next'); await t.close();
    /* the display settings of Windows, and only the keyboard */
    for (const scale of [1.25, 1.5]) {
      t = await browser(scale); await idea(t, `Another shop at ${scale * 100} percent`); await t.is('the whole folder', `${text(CARD + ' code')}===${JSON.stringify(DESK)}`); await t.is('Yes at once', `${yes} && !${hint}`); await t.shot(`scale-${scale * 100}`); const was = await t.ev('devicePixelRatio');
      await os_('keys ^{ADD}'); await os_('keys ^{ADD}'); await t.is('zoomed in with Ctrl and +', `devicePixelRatio>${was + .1}`); await sleep(500); await t.is('still Yes', `${yes} && !${hint}`); await t.shot(`scale-${scale * 100}-zoomed`); await os_('keys ^0'); await t.is('back', `Math.abs(devicePixelRatio-${was})<.01`);
      for (let i = 0; i < 12 && await t.ev(`document.activeElement?.id!=='yes'`); i++) { await os_('keys {TAB}'); await sleep(150); } await t.is('Tab reaches Yes', `document.activeElement?.id==='yes'`); await os_('keys {ENTER}'); await t.is('Enter says yes', `!/Do you trust/.test(${text('#planBox')})`); await t.close();
    }
  }
} catch (e) { bad = 1; console.error('FAIL', e.message); }
hand.stdin.end(); keep.kill(); if (film.pid) { film.stdin.on('error', () => {}); film.stdin.write('q'); await new Promise(r => { film.once('exit', r); setTimeout(r, 15000); }); } if (!bad) console.log('ALL PASS'); process.exit(bad);
