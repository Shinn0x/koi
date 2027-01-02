// One sent message is one bubble. A real helper and page in front of a stand-in that saves messages the way Claude Code does.
import { test } from 'node:test'; import assert from 'node:assert/strict'; import fs from 'node:fs'; import { spawn } from 'node:child_process'; import { fileURLToPath } from 'node:url';
import { open, sleep } from './browser.mjs';
export const q = s => `document.querySelector(${JSON.stringify(s)})`, slow = process.env.CI ? 4 : 1;

async function koi() {
  const p = spawn('python3', [fileURLToPath(new URL('koi_server.py', import.meta.url))], { stdio: ['pipe', 'pipe', 'inherit'] }), over = new Promise(d => p.once('exit', d));
  const at = JSON.parse(await new Promise((d, no) => { p.stdout.once('data', x => d(String(x))); over.then(() => no(new Error('Koi didn’t start'))); })); return { ...at, stop: () => { p.stdin.end(); return over; } };
}
export const part = (name, run) => test(name, { timeout: 55000 * slow }, async () => {
  const k = await koi(); let t; try {
    t = await open([]); t.k = k; t.enter = async () => { await t.c('Page.navigate', { url: `http://localhost:${k.port}/?key=${k.key}` }); await t.is('page', `!!window.app && location.port==='${k.port}' && app.agents.some(a=>a.state==='rest' && a.conversation)`, 15000); await t.ev('app.select(app.agents[0])'); }; await t.enter();
    t.type = v => t.ev(`(()=>{const m=${q('#msg')};m.focus();m.value=${JSON.stringify(v)};m.dispatchEvent(new Event('input',{bubbles:true}))})()`); t.send = async v => { await t.type(v); await t.click('.say .send'); };
    t.paste = async (...colours) => { await t.ev(`(async()=>{const d=new DataTransfer();for(const x of ${JSON.stringify(colours)}){const c=document.createElement('canvas');c.width=60;c.height=40;const g=c.getContext('2d');g.fillStyle=x;g.fillRect(0,0,60,40);d.items.add(new File([await new Promise(r=>c.toBlob(r))],x+'.png',{type:'image/png'}))}${q('#msg')}.dispatchEvent(new ClipboardEvent('paste',{clipboardData:d,bubbles:true,cancelable:true}))})()`); await t.is('picture is ready', `document.querySelectorAll('.pics img').length===${colours.length} && !${q('.pics .wait')}`); };
    /* every bubble of yours: its text without the note, and how many pictures really show */
    t.mine = `JSON.stringify([...document.querySelectorAll('.log > .you')].map(l=>{const c=l.cloneNode(true);const times=c.querySelectorAll('time').length;c.querySelectorAll('.note,.acts,.shots,time').forEach(x=>x.remove());return [c.textContent+(times===1?'':' with '+times+' times'),[...l.querySelectorAll('.shots img')].filter(i=>i.naturalWidth>0).length]}))`;
    t.shows = (name, ...want) => t.is(name, `(()=>{const s=${t.mine};return s===${JSON.stringify(JSON.stringify(want))}&&!${q('.log .note')}||s+${`(${q('.log .note')}?.textContent??'')`}})()`, 9000);
    /* what the agent itself got */
    t.got = () => fs.readdirSync(`${k.home}/projects/slug`).flatMap(f => fs.readFileSync(`${k.home}/projects/slug/${f}`, 'utf8').trim().split('\n').map(l => JSON.parse(l))).filter(r => r.origin?.kind === 'human').length;
    t.sees = c => t.ev(c); await run(t); assert.deepEqual(t.noise, [], 'errors in the page');
  } finally { await t?.close(); await k.stop(); }
});
