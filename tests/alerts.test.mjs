// Alerts on the page: the bell, its window, and one alert however many tabs are open. The helper and the browser's own alerts are stand-ins.
import { describe, test } from 'node:test'; import assert from 'node:assert/strict';
import { open, agent, sleep } from './browser.mjs';
const q = s => `document.querySelector(${JSON.stringify(s)})`, text = s => `${q(s)}.textContent`, seen = s => `(()=>{const e=${q(s)};return !!e&&e.checkVisibility()})()`, hidden = s => `!${seen(s)}`;
const base = { on: false, need: true, done: true, failed: true, computer: true, name: true, sound: false, offered: true, paused: 0, can: true };
const part = (name, list, run, o = {}) => test(name, { timeout: process.env.CI ? 170000 : 55000 }, async () => { const t = await open(list, { ...o, alerts: { ...base, ...o.alerts } }); try { await run(t); assert.deepEqual(t.noise, [], 'errors in the page'); } finally { await t.close(); } });
/* a stand-in for the browser's alerts: window.shown has what would appear, asked how often the browser asked */
const fake = (w, permission, answer = permission) => `(()=>{const w=${w},to=window;to.shown??=[];to.asked??=0;w.Notification=class{static permission=${JSON.stringify(permission)};static async requestPermission(){to.asked++;return this.permission=${JSON.stringify(answer)}}constructor(title,o){Object.assign(this,{title,...o});to.shown.push(this)}close(){this.closed=true}};return true})()`;
const sent = (t, end) => t.calls.filter(([u]) => u.endsWith(end)).map(([, b]) => b), until = async (t, end, n = 1) => { for (let i = 0; i < (process.env.CI ? 600 : 60) && sent(t, end).length < n; i++) await sleep(50); assert.equal(sent(t, end).length, n, end); return sent(t, end).at(-1); };
const crew = [agent(1, { name: 'my-shop' }), agent(2, { name: 'blog', state: 'rest' })], first = t => { let n = 0; t.replies['/claim'] = { status: 200, get body() { return { yours: n++ === 0 }; } }; }, alert = (t, id = 'a1', more = {}) => t.tell('alert', { id, agent: 'koi-1', kind: 'need', title: 'my-shop needs you', text: '', ...more });
const fits = `(()=>{const r=${q('#alerts')}.getBoundingClientRect(),b=${q('#alerts')};return r.left>=0&&r.top>=0&&r.right<=innerWidth&&r.bottom<=innerHeight&&b.scrollWidth<=b.clientWidth})()`;

describe('alerts', { concurrency: process.env.CI ? 2 : 3 }, () => {
part('off, then on after a click', crew, async t => {
  await t.ev(fake('window', 'default', 'granted')); await t.is('says it is off', `${q('#bell')}.getAttribute('aria-label')==='Alerts, off' && ${seen('#bell .off')}`); await t.click('#bell'); await t.is('opens', `${q('#alerts')}.open && ${seen('#alertsOn')} && ${hidden('#alerts [type=checkbox]')} && ${q('#bell')}.getAttribute('aria-expanded')==='true'`); await sleep(300); await t.shot('alerts-off');
  assert.equal(await t.ev('asked'), 0, 'the browser asks nothing before a click'); assert.equal(t.calls.length, 0); await t.click('#alertsOn'); assert.deepEqual(await until(t, '/alerts'), { on: true }); assert.equal(await t.ev('asked'), 1);
  await t.is('on', `${hidden('#alertsOn')} && [...document.querySelectorAll('#alerts [type=checkbox]')].map(c=>c.checked).join()==='true,true,true,true,true,false' && ${q('#bell')}.getAttribute('aria-label')==='Alerts, on' && ${hidden('#bell .off')} && ${q('#alerts')}.contains(document.activeElement)`); await sleep(200); await t.shot('alerts-on'); assert.ok(await t.ev(fits));
  await t.click('#alerts [name=sound]'); assert.deepEqual(await until(t, '/alerts', 2), { sound: true }); await t.click('#alerts [name=name]'); assert.deepEqual(await until(t, '/alerts', 3), { name: false });
  await t.click('#alertsPause'); assert.deepEqual(await until(t, '/alerts', 4), { pause: true }); await t.is('paused', `/Paused until \\d/.test(${text('#alerts .note')}) && ${text('#alertsPause')}==='Resume' && ${q('#bell')}.getAttribute('aria-label')==='Alerts, paused'`); await sleep(100); await t.shot('alerts-paused'); await t.click('#alertsPause'); assert.deepEqual(await until(t, '/alerts', 5), { pause: false }); await t.is('goes on', `${text('#alertsPause')}==='Pause 1 hour'`);
  await t.click('#alertsTest'); await until(t, '/alerts/test'); await t.is('says what to do when nothing shows', `/Sent/.test(${text('#alerts [role=status]')})`); t.tell('unshown', { id: 'x' }); await t.is('or that it failed', `/couldn’t show it/.test(${text('#alerts [role=status]')})`);
  await t.key('Escape', 27); await t.is('Escape closes it and goes back', `!${q('#alerts')}.open && document.activeElement.id==='bell'`); await t.click('#bell'); await t.click('#alertsOff'); assert.deepEqual(await until(t, '/alerts', 6), { on: false }); await t.is('off again, with a way back', `!${q('#alerts')}.open && /Alerts are off/.test(${text('.toast')}) && ${q('#bell')}.getAttribute('aria-label')==='Alerts, off'`); await t.click('.toast button'); assert.deepEqual(await until(t, '/alerts', 7), { on: true });
});
part('blocked by the browser', crew, async t => {
  await t.ev(fake('window', 'default', 'denied')); await t.click('#bell'); await t.click('#alertsOn'); await t.is('says how to undo it', `/blocks alerts/.test(${text('#alerts .note')}) && /left of the address/.test(${text('#alerts .note')}) && ${seen('#alertsComputer')} && ${hidden('#alertsOn')}`); assert.equal(t.calls.length, 0); await sleep(200); await t.shot('alerts-blocked');
  await t.click('#alertsComputer'); assert.deepEqual(await until(t, '/alerts'), { on: true, computer: true }); await t.is('only the computer', `/Your computer shows/.test(${text('#alerts .note')}) && ${seen('#alerts [name=need]')}`); await sleep(100); await t.shot('alerts-computer'); first(t); alert(t); await sleep(500); assert.equal(sent(t, '/claim').length, 0, 'a page that may not show it leaves it to the computer'); assert.equal(await t.ev('shown.length'), 0);
});
part('a question you closed, and a computer that can’t', crew, async t => {
  await t.ev(fake('window', 'default', 'default')); await t.click('#bell'); await t.click('#alertsOn'); await t.is('says so and stays off', `/didn’t get an answer/.test(${text('#alerts [role=status]')}) && ${seen('#alertsOn')}`); assert.equal(t.calls.length, 0); await t.key('Escape', 27); await t.is('closes', `!${q('#alerts')}.open`);
  t.tell('alerts', { ...base, can: false }); await t.ev(fake('window', 'denied')); await t.click('#bell'); await t.is('no empty promise', `${hidden('#alertsComputer')} && /koi doctor/.test(${text('#alerts')}) && /blocks alerts/.test(${text('#alerts .note')})`);
});
part('one alert for three tabs, and a click opens the agent', crew, async t => {
  first(t); await t.ev(fake('window', 'granted')); await t.ev('window.tabs=[]');
  for (let i = 0; i < 2; i++) { await t.c('Runtime.evaluate', { expression: `tabs.push(window.open('/'))`, userGesture: true }); await t.is('another tab', `!!tabs[${i}]?.app?.ready`, 15000); await t.ev(fake(`tabs[${i}]`, 'granted')); }
  for (let i = 0; i < 400 && t.streams.size < 3; i++) await sleep(50); /* every tab is connected */
  alert(t); await until(t, '/claim', 3); await sleep(200); assert.deepEqual(await t.ev(`shown.map(n=>[n.title,n.body,n.tag,n.silent,n.icon.startsWith('data:image/png')])`), [['my-shop needs you', 'Click to open it in Koi', 'koi-koi-1', true, true]]);
  await t.ev('shown[0].onclick()'); await t.is('that tab goes to the agent', `[window,...tabs].filter(w=>w.app.sel?.name==='my-shop').length===1 && shown[0].closed`); await t.ev('tabs.forEach(w=>w.close())');
}, { alerts: { on: true } });
part('quiet when you are already there', crew, async t => {
  await t.ev(fake('window', 'granted')); t.replies['/claim'] = { status: 200, body: { yours: true } }; await t.ev(`document.hasFocus=()=>true`); await t.ev(`app.select(app.agents[0])`); alert(t); await until(t, '/claim'); await sleep(300); assert.equal(await t.ev('shown.length'), 0);
  await t.ev(`app.select(null)`); alert(t, 'a2', { kind: 'failed', title: 'my-shop failed', text: 'Claude’s limit is reached.' }); await until(t, '/claim', 2); await t.is('else it shows', `shown.length===1 && shown[0].body==='Claude’s limit is reached.'`); alert(t, 'a3'); await t.is('and the question', 'shown.length===2'); t.tell('quiet', { agent: 'koi-1' }); await t.is('an answer closes it', 'shown[1].closed && !shown[0].closed');
}, { alerts: { on: true } });
part('the tab says who waits, also without permission', crew, async t => {
  await t.is('nobody', `document.title==='Koi'`); t.put('koi-1', { state: 'need', ask: { id: 'q', tool: 'Bash', text: 'Can I run this command?', detail: 'ls', kind: 'permission' } }); await t.is('one', `document.title==='(1) Koi'`); t.put('koi-2', { state: 'need' }); await t.is('two', `document.title==='(2) Koi'`); t.put('koi-1', { state: 'work', ask: null }); t.gone('koi-2'); await t.is('nobody again', `document.title==='Koi'`);
});
part('a link opens its agent', crew, async t => {
  await t.ev(`location.hash='agent=koi-2'`); await t.is('while open', `app.sel?.name==='blog' && location.hash===''`); await t.ev(`location.hash='agent=koi-gone'`); await t.is('an unknown one changes nothing', `app.sel?.name==='blog' && location.hash===''`); await t.ev('app.select(null)');
  await t.c('Page.navigate', { url: 'about:blank' }); await t.c('Page.navigate', { url: `${t.home}/#agent=koi-1` }); await t.is('from the start', `window.app?.ready && app.sel?.name==='my-shop'`, 12000);
});
part('an alert of the computer opens no second Koi: the new tab takes over', crew, async t => {
  const tab = async (name, path) => { await t.c('Runtime.evaluate', { expression: `window.${name}=window.open('${path}','_blank','noopener=no')`, userGesture: true }); await t.is(name, `!!${name}?.app?.ready`, 15000); }; const typed = `JSON.stringify([['koi-1',['Half a thought',14,14]]])`;
  await tab('old', '/'); await t.ev(`old.app.select(old.app.agents.find(a=>a.sid==='koi-1'));old.document.querySelector('#msg').value='Half a thought';old.document.querySelector('#msg').dispatchEvent(new Event('input'));old.dispatchEvent(new KeyboardEvent('keydown',{key:'x'}))`); await t.ev(`sessionStorage.clear()`);
  await tab('fresh', '/#agent=koi-2'); await t.is('at the agent that said something', `fresh.app.sel?.name==='blog' && fresh.location.hash===''`); await t.is('the other one closed', 'old.closed'); await t.ev(`fresh.app.select(fresh.app.agents.find(a=>a.sid==='koi-1'))`); await t.is('what you typed came along', `fresh.document.querySelector('#msg').value==='Half a thought'`); assert.ok(await t.ev('!!window.app.ready'), 'a third one that you opened yourself stays');
  await t.ev(`fresh.document.querySelector('#newBtn').click();fresh.dispatchEvent(new KeyboardEvent('keydown',{key:'x'}));document.querySelector('#newBtn').click()`); await tab('next', '/#agent=koi-2'); await sleep(500); assert.ok(await t.ev('!fresh.closed'), 'not while a window with your words is open'); await t.ev('fresh.close();next.close()');
  await t.key('Escape', 27); await tab('last', '/#agent=koi-2'); await t.is('a tab that the browser keeps only says where Koi is', `/open in another tab/.test(document.querySelector('.left')?.textContent) && !window.app`, 8000); await t.shot('left'); await t.click('.left button'); await t.is('and comes back when you want it', `!!window.app?.ready && !document.querySelector('.left')`, 12000); for (let i = 0; i < 60 && t.streams.size > 1; i++) await sleep(50); assert.equal(t.streams.size, 1, 'and the other one closed');
});
part('an alert leads to the chat of its agent', crew, async t => {
  await t.ev(`app.select(app.agents[0])`); await t.ev(`[...document.querySelectorAll('.panel [role=tab]')].find(b=>b.textContent.trim()==='About').click()`); await t.ev(`app.size.set('min');location.hash='agent=koi-1'`); await t.is('open, at its chat', `app.sel?.name==='my-shop' && app.size.size!=='min' && ${seen('#pChat')}`); await t.ev(`document.querySelector('#toBoard').click()`); await sleep(300); await t.ev(`location.hash='agent=koi-2'`); await t.is('also from the tasks', `app.sel?.name==='blog' && ${seen('#pChat')} && !${seen('#board')}`);
});
part('asks once, after the first agent', [], async t => {
  await t.ev(fake('window', 'default', 'granted')); const start = async () => { await t.ev('app.newAgent.open()'); await t.c('Input.insertText', { text: 'A page for my dog' }); await t.is('ready', `${q('#fresh .go')}.ariaDisabled!=='true'`); await t.click('#fresh .go'); };
  await start(); t.put('koi-new', { name: 'dog' }); await t.is('asks', `${seen('.offer')} && /needs you/.test(${text('.offer')})`); assert.deepEqual(await until(t, '/alerts'), { offered: true }); assert.equal(await t.ev('asked'), 0); await sleep(500); await t.shot('alerts-offer'); await t.size(320, 640); await sleep(300); await t.is('fits a phone', `(()=>{const r=${q('.offer')}.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth})()`); await t.shot('alerts-offer-320'); await t.size(1440, 860);
  await t.click('.offer button'); await t.is('leads to the window', `${hidden('.offer')} && ${q('#alerts')}.open && ${seen('#alertsOn')}`); await t.key('Escape', 27); await start(); await sleep(2000); assert.ok(await t.ev(hidden('.offer')), 'never again');
}, { alerts: { offered: false } });
part('keyboard, small screens and night', crew, async t => {
  await t.ev(fake('window', 'granted')); await t.ev(`${q('#bell')}.focus()`); await t.key('Enter', 13, { text: '\r' }); await t.is('opens and takes the focus', `${q('#alerts')}.open && ${q('#alerts')}.contains(document.activeElement)`); for (let i = 0; i < 14; i++) { await t.key('Tab', 9); assert.ok(await t.ev(`document.activeElement===document.body||${q('#alerts')}.contains(document.activeElement)`), 'the focus stays in'); } await t.key('Escape', 27);
  for (const [w, h] of [[1280, 720], [960, 700], [900, 700], [720, 700], [390, 844], [320, 640]]) {
    await t.size(w, h); await sleep(300); await t.is(`top bar fits ${w}`, `(()=>{const b=${q('.top')};return b.scrollWidth<=b.clientWidth&&[...b.children].filter(e=>e.checkVisibility()).every((e,i,l)=>!i||e.getBoundingClientRect().left>=l[i-1].getBoundingClientRect().right-1)})()`);
    await t.c('Input.dispatchKeyEvent', { type: 'keyDown', key: 'k', code: 'KeyK', modifiers: 2, windowsVirtualKeyCode: 75 }); await t.c('Input.insertText', { text: 'alerts' }); await t.key('Enter', 13, { text: '\r' }); await t.is(`opens from the search ${w}`, `${q('#alerts')}.open && ${fits}`); await sleep(250); await t.shot(`alerts-${w}`); await t.key('Escape', 27);
  }
  await t.size(1280, 720); await t.look('Dark mode'); await t.click('#bell'); await sleep(500); await t.shot('alerts-night'); await t.press(200, 400); await t.is('a click beside it closes it', `!${q('#alerts')}.open`);
}, { alerts: { on: true } });
part('a slow answer never hides newer news', crew, async t => {
  await t.ev(`(()=>{const f=window.fetch;window.fetch=async(u,o)=>{const r=await f(u,o);if(u==='/api/alerts')await new Promise(d=>{window.letGo=d});return r}})()`); await t.ev('app.alerts.load();0'); await t.is('under way', '!!window.letGo'); t.tell('alerts', { ...base, on: true }); await t.is('news', `${q('#bell')}.dataset.state==='on'`); await t.ev('letGo()'); await sleep(200); assert.equal(await t.ev(`${q('#bell')}.dataset.state`), 'on');
});
part('two quick changes, and the first answer comes last', crew, async t => {
  await t.ev(`(()=>{const f=window.fetch;let n=0;window.fetch=async(u,o)=>{const r=await f(u,o);if(u==='/api/alerts'&&o?.method==='POST'&&!n++)await new Promise(d=>setTimeout(d,700));return r}})()`);
  await t.click('#bell'); await t.click('#alerts [name=sound]'); await t.click('#alertsPause'); await until(t, '/alerts', 2); await sleep(900); assert.ok(await t.ev(`${q('#bell')}.dataset.state==='paused' && ${q('#alerts [name=sound]')}.checked`), 'the page shows what was saved');
}, { alerts: { on: true } });
part('a helper that doesn’t answer', crew, async t => {
  await t.away(); await t.click('#bell'); await t.ev('app.alerts.load()'); await t.is('says so, with a way to try again', `/isn’t running|isn’t answering/.test(${text('#alerts')}) && ${seen('#alertsAgain')}`); await sleep(100); await t.shot('alerts-error'); await t.back(); await t.click('#alertsAgain'); await t.is('and it is back', `${seen('#alertsOn')} && ${hidden('#alertsAgain')}`);
});
});
