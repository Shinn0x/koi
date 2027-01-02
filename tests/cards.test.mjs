// A question that wants a yes: you can say yes once you have seen all of it, and there is always a way out.
import { describe, test } from 'node:test'; import assert from 'node:assert/strict';
import { open, agent, sleep } from './browser.mjs';
const q = s => `document.querySelector(${JSON.stringify(s)})`, text = s => `(${q(s)}?.textContent??'')`, seen = s => `(()=>{const e=${q(s)};return !!e&&e.checkVisibility({visibilityProperty:true})})()`;
const part = (name, list, run) => test(name, { timeout: process.env.KOI_WINDOWS_NODE ? 400000 : process.env.CI ? 170000 : 55000 }, async () => { const t = await open(list); t.pick = i => t.ev(`app.select(app.agents[${i}])`); try { await run(t); assert.deepEqual(t.noise, [], 'errors in the page'); } finally { await t.close(); } });
const perm = (id, more = {}) => ({ id, sub: null, from: null, tool: 'Bash', kind: 'permission', text: 'Can I run this command?', detail: 'npm install', about: '', folder: '/home/me/work/a1', change: null, always: false, rules: [], odd: [], rtl: false, ...more }), need = (...asks) => ({ state: 'need', ask: asks[0], asks });
const DESK = '/home/me/.local/state/koi/desk', trust = (detail = DESK, id = 'trust-koi-9') => ({ id, tool: null, kind: 'trust', text: 'Do you trust the files in this folder?', detail });
const draft = (state, more = {}) => ({ id: 'd-1', state, idea: 'A shop', kind: 'website', model: null, ask: true, agent: 'koi-9', said: null, step: null, plan: null, at: 1, ...more }), planner = ask => ({ name: 'Planning', draft: 'd-1', folder: ask?.detail ?? DESK, ...(ask ? need(ask) : { state: 'work', ask: null, asks: [] }) });
const plans = async (t, ask) => { t.replies['/projects'] = { body: { projects: [], drafts: [draft('asking')], copies: [], trouble: [], place: '~/Projects' } }; await t.go(); t.put('koi-9', planner(ask)); await t.is('known', `!!app.agents.find(a=>a.sid==='koi-9')?.ask`); t.tell('draft', draft('asking')); for (let i = 0; i < 100 && !await t.ev(`${q('#planBox')}.open`); i++) { await t.ev(`app.plans.show('d-1')`); await sleep(50); } };
const lines = n => Array.from({ length: n }, (_, i) => `echo line ${i}`).join('\n'), YES = `${seen('#yes')} && !${q('#yes')}.disabled`, GREY = `${seen('#yes')} && ${q('#yes')}.disabled`, HINT = seen('.ask .far');
/* every grey Yes has its reason in view, and the reason is true: the box or the card hides some of the text */
const inView = s => `(()=>{const e=${q(s)};if(!e?.checkVisibility())return false;const r=e.getBoundingClientRect(),h=document.elementFromPoint(r.x+4,r.y+r.height/2);return !!h&&(h===e||e.contains(h))})()`;
const cut = `(()=>{const c=${q('.ask code')},k=c.closest('.ask');return c.scrollHeight>c.clientHeight+8||k.scrollHeight>k.clientHeight+8&&c.getBoundingClientRect().bottom>Math.min(${q('.ask .acts')}.getBoundingClientRect().top,k.getBoundingClientRect().bottom)+8})()`;
const honest = `(()=>{const y=${q('#yes')};return y.disabled?${inView('.ask .far')}&&${cut}:!${HINT}})()`;

describe('cards', { concurrency: process.env.CI ? 2 : 4 }, () => {
part('the folder question when you plan a project', [agent(1), agent(9, planner(trust()))], async t => {
  await plans(t, trust()); await t.is('yes at once, nothing to scroll', `${YES} && !${HINT}`); await t.is('the whole path', `${text('#planBox .ask code')}===${JSON.stringify(DESK)}`); await t.shot('trust'); t.calls.length = 0;
  let done; t.replies['/answer'] = { wait: new Promise(r => { done = r; }), status: 200, body: {} }; await t.click('#planBox #yes'); await t.is('says it was sent', `/sent/i.test(${text('#planBox h3')}) && !${seen('#planBox .ask')}`); await sleep(150); await t.shot('trust-sent'); done(); assert.deepEqual(t.calls.find(c => c[0].endsWith('/answer')), ['/agents/koi-9/answer', { ask: 'trust-koi-9', yes: true }]);
  t.put('koi-9', planner(null)); t.tell('draft', draft('thinking')); await t.is('the next step', `/Working on your idea/.test(${text('#planT')})`);
});
part('the folder didn’t arrive', [agent(1), agent(9, planner(trust('')))], async t => {
  await plans(t, trust('')); await t.is('says so', `/couldn’t read which folder/.test(${text('#planBox .ask')})`); assert.ok(!await t.ev(seen('#yes')), 'no yes to an unknown folder'); assert.ok(!await t.ev(HINT), 'nothing to scroll'); assert.deepEqual(await t.ev(`[...document.querySelectorAll('#planBox .ask button')].filter(b=>b.checkVisibility()).map(b=>b.textContent+(b.disabled?' off':''))`), ['Try again', 'Open Terminal', 'No, close it']); await t.shot('trust-lost');
  await t.click('#planBox #tryAgain'); await t.is('still nothing', `/still/i.test(${text('#planBox .ask .far')}) && !${q('#tryAgain')}.disabled`); t.put('koi-9', planner(trust())); await t.is('now it is there', `${YES} && ${text('#planBox .ask code')}===${JSON.stringify(DESK)}`);
  t.put('koi-9', planner(trust(''))); await t.is('gone again', seen('#tryAgain')); await t.click('#planBox #openTerm'); await t.is('the terminal', `!${q('#planBox')}.open && app.sel?.sid==='koi-9' && ${q('#tTerm')}.ariaSelected==='true'`);
});
part('any question without its text', [agent(1, need(perm('e1', { detail: '' })))], async t => {
  await t.pick(0); await t.is('a way out', `${seen('#tryAgain')} && ${seen('#openTerm')} && ${seen('#no')} && !${seen('#yes')}`); await sleep(200); await t.shot('text-lost'); t.put('koi-1', need(perm('e1', { detail: '  \n ' }))); await sleep(200); assert.ok(await t.ev(seen('#tryAgain')), 'only spaces is no text'); t.put('koi-1', need(perm('e1', { detail: 'ls' }))); await t.is('there', YES);
  t.put('koi-1', need({ ...trust('', 'trust-koi-1') })); await t.is('trust in the panel', `/couldn’t read which folder/.test(${text('.chatCol .ask, .ask')})`); t.put('koi-1', need(trust('/home/me/work/a1', 'trust-koi-1'))); await t.is('yes', YES); await t.click('#yes'); await t.is('sent', `/Sent: Yes, I trust it/.test(${text('.after')})`);
  const empty = { file: '/x/new.txt', text: '', parts: [] }; t.put('koi-1', need(perm('e2', { tool: 'Write', detail: '/x/new.txt', change: empty }))); await t.is('an empty new file is fine', YES);
});
for (const [name, sizes] of [['100% and 125%', [[1440, 860, 1], [1152, 688, 1.25]]], ['150% and zoomed in', [[960, 573, 1.5], [1309, 782, 1.1]]], ['a phone, and a very small window', [[411, 731, 2.625], [320, 568, 1.5]]]]) part('long texts at ' + name, [agent(1, need(perm('s0')))], async t => {
  await t.pick(0); let n = 0; const ask = async (detail, w, h, scale) => { await t.size(w, h, false, scale); await sleep(120); t.put('koi-1', need(perm(`s${++n}`, { detail }))); await t.is(`question ${n} at ${w}x${h}, ${scale}`, `app.agents[0].ask.id==='s${n}' && !!${q('#yes')}`); await sleep(650); };
  /* 125% and 150% in the system, and the same again by zooming: to a page both are fewer, larger points */
  for (const [w, h, scale] of sizes) {
    await ask('npm test', w, h, scale); await t.is(`short at ${w}, ${scale}`, `${YES} && !${HINT}`);
    await ask(lines(300), w, h, scale); await t.is(`long at ${w}, ${scale}`, `${GREY} && ${inView('.ask .far')}`); await t.ev(`${q('.ask code')}.scrollTop=200`); await sleep(80); assert.ok(await t.ev(GREY), 'half way is not the end');
    await t.ev(`(()=>{const c=${q('.ask code')};c.scrollTop=c.scrollHeight-c.clientHeight-3.4})()`); await t.is(`a few points before the end at ${w}, ${scale}`, `${YES} && !${HINT}`);
    for (let k = 1; k < 16; k += 2) { await ask(lines(k), w, h, scale); await t.is(`${k} lines at ${w}, ${scale}`, honest); }
  }
});
part('a full card in a low window', [agent(1, need(perm('f0')))], async t => {
  const full = id => perm(id, { detail: 'cd shop &&\n  rm -rf build && echo hi', about: 'Clean the build', always: true, rules: ['Bash(rm:*)'], odd: ['U+202E RIGHT-TO-LEFT OVERRIDE'] }); await t.pick(0); let n = 0;
  for (const [w, h] of [[1440, 860], [1280, 720], [1152, 560], [900, 420], [390, 640]]) { await t.size(w, h); t.put('koi-1', need(full(`f${++n}`))); await t.is(`card ${n}`, `app.agents[0].ask.id==='f${n}'`); await sleep(700); await t.shot(`full-${w}`); await t.is(`${w}x${h}`, honest); /* Yes waits half a second after a new question, longer on a slow computer */ if (h > 800) assert.ok(await t.ev(YES), 'two lines show whole'); assert.ok(await t.ev(`!!(${q('.ask .odd')}.compareDocumentPosition(${q('.ask code')})&4)`), 'the warning comes before the text');
    await t.ev(`${q('.ask .t')}.focus()`); await t.key('Tab', 9); await t.key('End', 35); await t.is(`only the keyboard at ${w}x${h}`, YES); }
});
part('wheel, keys and a new size', [agent(1, need(perm('w0')))], async t => {
  await t.pick(0); let n = 0; const long = async () => { t.put('koi-1', need(perm(`w${++n}`, { detail: lines(60) }))); await t.is(`long ${n}`, `app.agents[0].ask.id==='w${n}' && ${GREY} && ${HINT}`); await sleep(600); }, at = () => t.ev(`(()=>{const r=${q('.ask code')}.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})()`);
  await long(); let [x, y] = await at(); for (let i = 0; i < 40 && await t.ev(GREY); i++) { await t.c('Input.dispatchMouseEvent', { type: 'mouseWheel', x, y, deltaX: 0, deltaY: 120 }); await sleep(40); } await t.is('mouse wheel', YES);
  await long(); for (let i = 0; i < 400 && await t.ev(GREY); i++) await t.c('Input.dispatchMouseEvent', { type: 'mouseWheel', x, y, deltaX: 0, deltaY: 7.3 }); await t.is('touchpad, in small steps', YES);
  await long(); await t.ev(`${q('.ask .t')}.focus()`); await t.key('Tab', 9); await t.is('the text takes the keys', `document.activeElement===${q('.ask code')}`); await t.key('End', 35); await t.is('only the keyboard', YES); await t.key('Tab', 9); await t.is('then Yes', `document.activeElement===${q('#yes')}`); t.calls.length = 0; await t.key('Enter', 13, { text: '\r' }); await sleep(200); assert.deepEqual(t.calls.at(-1), ['/agents/koi-1/answer', { ask: `w${n}`, yes: true }]);
  await t.size(900, 420); t.put('koi-1', need(perm('r1', { detail: lines(7) }))); await t.is('small window', `app.agents[0].ask.id==='r1' && ${GREY} && ${HINT}`); await t.size(1440, 1000); await t.is('larger: all of it shows, so yes', `${YES} && !${HINT}`); await t.size(900, 420); await sleep(200); assert.ok(await t.ev(YES), 'what you have read stays read');
  t.put('koi-1', need(perm('r1', { detail: lines(80) }))); await t.is('another text under the same number is not read yet', `${GREY} && ${HINT}`);
});
});
