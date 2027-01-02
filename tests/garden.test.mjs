// The resting island: its size, enough places for everyone, clean ways, and the two koi in the pond.
import { describe, test } from 'node:test'; import assert from 'node:assert/strict';
import { open, agent, sub } from './browser.mjs'; import { garden, lilies } from '../web/src/garden.js'; import * as M from '../web/src/models.js'; const { Color } = (await import('../web/node_modules/three/build/three.module.js'));
const part = (name, list, run, o) => test(name, { timeout: process.env.CI ? 170000 : 55000 }, async () => { const t = await open(list, o); try { await run(t); assert.deepEqual(t.noise, [], 'errors in the page'); } finally { await t.close(); } });
const rest = (n, more = {}) => agent(n, { state: 'rest', ...more }), resting = n => Array.from({ length: n }, (_, i) => rest(i + 1)), team = (n, state = 'rest') => Array.from({ length: n }, (_, i) => sub(`s${i}`, { state }));
const there = `app.agents.every(a=>[a.bot,...a.subs.map(s=>s.bot)].every(b=>{const p=app.spot(b);return !b.path&&Math.hypot(b.g.position.x-p[0],b.g.position.z-p[2])<.06}))`;
/* the island before this change, for the same number of agents */
const was = n => { let r = 0; for (let i = 0; i < Math.max(n, 4); i++) { let k = 0, base = 0; while (i - base >= 6 + k * 6) { base += 6 + k * 6; k++; } r = Math.max(r, 3.3 + k * 1.45); } return r; };
const biggest = `app.agents.every(a=>a.r<app.hub.r)&&(!app.extra||app.extra.r<app.hub.r)`;
/* how far a point is from the nearest thing on the island that isn't its own */
/* on every main island */
const each = `(f=>{for(const h of app.hubs){const r=f(h);if(r!==true)return r}return true})`;
const clear = `((x,z,own)=>Math.min(...h.garden.things().filter(b=>!own||b.of!==own).map(b=>h.garden.gap(b,x,z))))`;
/* everybody is on the island, dry, beside each other and only on their own furniture */
const tidy = `${each}(h=>(()=>{const L=app.agents.filter(a=>a.home===h).flatMap(a=>[a.bot,...a.subs.map(s=>s.bot)]).filter(b=>b.s==='rest').map(b=>({b,p:h.garden.place(b),w:b.sub?.33:.55})),bad=[];
  L.forEach((q,i)=>{const [x,z]=q.p.mid,d=Math.hypot(x,z);if(d>h.r-.6)bad.push('edge '+i);if(d-h.garden.water<(q.b.sub?.2:.6))bad.push('wet '+i);if(${clear}(x,z,q.p.of)<q.w-.12)bad.push('on furniture '+i);L.slice(i+1).forEach((o,j)=>{if(Math.hypot(x-o.p.mid[0],z-o.p.mid[1])<q.w+o.w)bad.push('touch '+i+' '+(i+1+j))})});
  const T=h.garden.things();T.forEach((a,i)=>T.slice(i+1).forEach(b=>{if(a.of!==b.of&&h.garden.meet(a,b))bad.push('furniture '+i+' '+(i+1))}));return bad.length===0||bad.slice(0,8)})())`;
const more = `(n=>n>app.agents.length||n)(app.hubs.reduce((n,h)=>n+h.garden.places().length,0))`;
/* every place can be reached from a bridge on any side, around the pond and the furniture */
const ways = `${each}(h=>(()=>{const bad=[];for(const p of [...h.garden.places(),...h.garden.seats()])for(let k=0;k<8;k++){const t=k*.785+.2,R=h.r-.25,w=h.garden.way([Math.sin(t)*R,0,Math.cos(t)*R],p);if(Math.hypot(w.at(-1)[0]-p.x,w.at(-1)[2]-p.z)>.01)bad.push('not there '+p.of);if(Math.hypot(w.at(-1)[0]-w.at(-2)[0],w.at(-1)[2]-w.at(-2)[2])>1.9)bad.push('jump '+p.of);
  for(let i=1;i<w.length;i++)for(let q=0;q<=1;q+=.1){const x=w[i-1][0]+(w[i][0]-w[i-1][0])*q,z=w[i-1][2]+(w[i][2]-w[i-1][2])*q;if(Math.hypot(x,z)<h.garden.water+.15)bad.push('pond '+p.of);if(${clear}(x,z,p.of)<(p.small?.2:.3))bad.push('through '+p.of+' '+k)}}return bad.length===0||[...new Set(bad)].slice(0,12)})())`;

test('for every number of agents: bigger, more places than agents, nothing overlaps, every place can be reached', () => {
  const hub = { r: 0, g: M.koi('sun') }, g = garden({ hub, blob: () => M.koi(0), glow: null }), team = [];
  for (let n = 1; n <= 62; n++) { team.push({ id: n, subs: Array.from({ length: n % 9 === 0 ? 3 : 0 }, () => ({ s: 'rest' })), bot: {} }); g.plan(team, Math.max(g.need(team), 4.95));
    assert.ok(hub.r >= was(n) * 1.3, `${n}: size`); assert.ok(g.places().length > n, `${n}: places`); const beds = g.places().filter(p => p.pose === 'sleep').length; assert.ok(beds >= Math.min(2, n), `${n}: beds`); if (n > 8 && n % 6) continue;
    const T = g.things(); T.forEach((a, i) => T.slice(i + 1).forEach(b => assert.ok(a.of === b.of || !g.meet(a, b), `${n}: ${a.of} on ${b.of}`)));
    const all = [...g.places(), ...g.seats()], got = team.map(a => g.restPlace(a)); assert.equal(new Set(got).size, n, 'one place each'); for (const s of team.flatMap(a => a.subs)) assert.ok(g.place({ sub: s }));
    for (const p of all) for (const t of [.3, 1.9, 3.4, 5]) { const R = hub.r - .25, w = g.way([Math.sin(t) * R, 0, Math.cos(t) * R], p), [a, b] = w.slice(-2); assert.ok(Math.hypot(a[0] - b[0], a[2] - b[2]) < 1.9 && b[0] === p.x, `${n}: no way to ${p.of}`); } }
});
test('whoever sleeps because of a limit wins a bed', () => {
  const g = garden({ hub: { r: 0, g: M.koi('sun') }, blob: () => M.koi(0), glow: null }), team = Array.from({ length: 12 }, (_, i) => ({ id: i, subs: [], bot: { s: i % 2 ? 'rest' : 'work' } })), bed = a => g.restPlace(a).pose === 'sleep', all = () => new Set(team.map(a => g.restPlace(a))).size;
  g.plan(team, Math.max(g.need(team), 4.95)); team.forEach(a => g.restPlace(a)); const beds = g.places().filter(p => p.pose === 'sleep').length, had = team.filter(bed); assert.ok(beds >= 2 && beds < team.length); assert.deepEqual(g.tuck(team), [], 'nobody sleeps, nobody moves');
  /* free beds first, then those of agents that work, then those of agents that only rest */
  const poor = team.filter(a => !bed(a)), first = poor[0], keep = had.filter(a => a.bot.s === 'rest'); first.asleep = {}; const moved = g.tuck(team); assert.ok(bed(first) && moved.includes(first)); assert.equal(all(), 12); if (had.length === beds && keep.length < had.length) assert.ok(keep.every(bed), 'the bed of one that works goes first');
  for (const a of poor.slice(0, beds)) { a.asleep = {}; g.tuck(team); assert.equal(all(), 12, 'one place each'); } assert.ok(poor.slice(0, beds).every(bed), 'every bed has a sleeper'); assert.ok(had.every(a => !bed(a)));
  const late = poor[beds]; late.asleep = {}; assert.deepEqual(g.tuck(team), [], 'no sleeper loses its bed to another'); assert.ok(!bed(late)); first.asleep = null; g.tuck(team); assert.ok(bed(late) && !bed(first), 'the next one gets it when it is free');
});
describe('the resting island', { concurrency: process.env.CI ? 2 : 4 }, () => {
for (const n of [1, 4, 8, 30]) part(`${n} resting`, resting(n), async t => {
  assert.ok(await t.ev('app.hub.r') >= was(n) * 1.3, `at least 30% bigger: ${await t.ev('app.hub.r')} and ${was(n)}`); assert.equal(await t.ev(biggest), true); assert.equal(await t.ev(more), true, 'more places than agents');
  assert.equal(await t.ev(tidy), true); assert.equal(await t.ev(ways), true); assert.equal(await t.ev('app.pond.length'), 2);
  assert.deepEqual(await t.ev(`[...new Set(app.garden.places().map(p=>p.pose))].sort()`), ['floor', 'lean', 'sit', 'sleep']);
  /* spread over the whole island: every half has places */
  assert.equal(await t.ev(`[[1,0],[-1,0],[0,1],[0,-1]].every(([x,z])=>app.garden.places().some(p=>p.x*x+p.z*z>1))`), true); await t.shot(`garden-${n}`);
});
part('bigger than an agent with nine sub-agents, who all find a seat', [rest(1, { subs: team(9) }), rest(2, { subs: team(9) }), agent(3, { subs: team(9, 'work') })], async t => {
  assert.equal(await t.ev(biggest), true); assert.equal(await t.ev(tidy), true); assert.equal(await t.ev(ways), true); const r = await t.ev('app.hub.r');
  t.put('koi-3', { subs: team(9) }); await t.is('they come too', there, 20000); assert.equal(await t.ev(tidy), true); assert.ok(await t.ev('app.hub.r') >= r); await t.shot('garden-teams');
});
/* real koi: Kohaku, the first kind people bred for its beauty, is white with red. Shiro Utsuri is black with white, like ink */
const paints = m => { const n = new Map(); m.traverse(x => { const c = x.geometry?.attributes.color; if (!x.userData.hull && c) for (let i = 0; i < c.count; i++) { const k = '#' + new Color(c.getX(i), c.getY(i), c.getZ(i)).getHexString(); n.set(k, (n.get(k) ?? 0) + 1); } }); const all = [...n.values()].reduce((a, b) => a + b, 0); return c => (n.get(c) ?? 0)/all; };
test('the sun is a Kohaku, the moon a Shiro Utsuri', () => {
  const sun = paints(M.koi('sun')), moon = paints(M.koi('moon')); assert.ok(sun(M.C.white) > .35 && sun(M.C.hi) > .1, `sun ${sun(M.C.white)} ${sun(M.C.hi)}`); assert.ok(moon(M.C.ink) > .3 && moon(M.C.white) > .2, `moon ${moon(M.C.ink)} ${moon(M.C.white)}`);
  for (const f of [sun, moon]) assert.equal(f(M.C.glacier) + f(M.C.deep) + f(M.C.orange), 0, 'no blue or orange fish');
});
test('water lilies at the edge, out of the way of the koi', () => {
  const l = lilies(); assert.ok(l.filter(x => x.flower).length >= 2 && l.length >= 5); for (const { x, z, r } of l) { const d = Math.hypot(x, z); assert.ok(d + r <= 1.5 && d - r >= 1.02, `${x} ${z}`); }
  l.forEach((a, i) => l.slice(i + 1).forEach(b => assert.ok(Math.hypot(a.x - b.x, a.z - b.z) >= (a.r + b.r)*.9, 'side by side')));
});
part('two koi, the moon and the sun', resting(2), async t => {
  assert.deepEqual(await t.ev('app.pond.map(k=>k.userData.kind)'), ['sun', 'moon']);
  /* always across from each other, in the water, and clear of the lantern */
  for (let i = 0; i < 4; i++) { await t.is('across', `(()=>{const [a,b]=app.pond.map(k=>k.position);return Math.hypot(a.x+b.x,a.z+b.z)<.01&&Math.hypot(a.x,a.z)>.4&&Math.hypot(a.x,a.z)+.4<app.garden.water&&Math.hypot(app.garden.lantern.x,app.garden.lantern.z)>app.garden.water})()`); await new Promise(r => setTimeout(r, 200)); }
  const at = 'app.pond[0].position.toArray().join()', p = await t.ev(at); await t.is('they swim', `${at}!==${JSON.stringify(p)}`); await t.c('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-reduced-motion', value: 'reduce' }, { name: 'prefers-color-scheme', value: 'light' }] }); await t.go(); const q = await t.ev(at); await new Promise(r => setTimeout(r, 300)); assert.equal(await t.ev(at), q, 'still with reduced motion');
});
part('everybody keeps their place', [...resting(7), agent(8)], async t => {
  const where = id => t.ev(`(()=>{const p=app.garden.place(app.agents.find(a=>a.sid==='${id}').bot);return [p.x,p.z].join()})()`), was = {}; for (const i of [3, 5, 7]) was[i] = await where(`koi-${i}`);
  t.gone('koi-1'); t.gone('koi-2'); await t.is('two left', 'app.agents.length===6'); t.put('koi-9', { state: 'rest' }); t.put('koi-10', { state: 'rest' }); t.put('koi-4', { state: 'work' }); await t.is('two came', 'app.agents.length===8'); await t.is('all there', there, 20000); assert.equal(await t.ev(tidy), true);
  t.put('koi-4', { state: 'rest' }); await t.is('back again', there, 20000); for (const i of [3, 5, 7]) assert.equal(await where(`koi-${i}`), was[i]); assert.equal(await t.ev(tidy), true);
});
part('a wish for a bed', [...resting(3), agent(4)], async t => {
  assert.equal(await t.ev(`app.garden.restPlace(app.agents[3],'sleep').pose`), 'sleep'); assert.equal(await t.ev(`app.garden.restPlace(app.agents[3],'sleep')===app.garden.restPlace(app.agents[3],'sit')`), true, 'and it stays there');
});
part('sleepers take the beds, on foot', resting(8), async t => {
  const beds = `app.garden.places().filter(p=>p.pose==='sleep').length`, pose = `app.agents.map(a=>app.garden.place(a.bot).pose)`, n = await t.ev(beds), now = await t.ev(pose), who = now.flatMap((p, i) => p === 'sleep' ? [] : [i]).slice(-n); assert.ok(now.includes('sleep') && who.length === n);
  for (const i of who) t.put(`koi-${i + 1}`, { asleep: { name: 'session', until: Date.now() + 36e5, wakes: true, why: null } });
  await t.is('all in bed', `[${who}].every(i=>app.garden.place(app.agents[i].bot).pose==='sleep')`); assert.ok(await t.ev(`[${who}].every(i=>app.agents[i].bot.path)`), 'they walk'); for (let i = 0; i < 40 && await t.ev('app.agents.some(a=>a.bot.path)'); i++) { assert.equal(await t.ev(`app.agents.every(a=>Math.hypot(a.bot.g.position.x,a.bot.g.position.z)>app.garden.water+.1)`), true); await new Promise(r => setTimeout(r, 100)); }
  await t.is('there', there, 20000); assert.equal(await t.ev(tidy), true); await t.is('lying', `[${who}].every(i=>app.agents[i].bot.g.rotation.x<-1.2)`); await t.shot('garden-asleep'); await t.go(); await t.is('also after a reload', `[${who}].every(i=>app.garden.place(app.agents[i].bot).pose==='sleep')&&${there}`, 20000);
});
part('a robot walks to its place and back, and can be clicked there', [agent(1), agent(2), rest(3)], async t => {
  await t.still(); t.put('koi-1', { state: 'rest' }); await t.is('walks', '!!app.agents[0].bot.path'); const dry = `app.agents.every(a=>Math.hypot(a.bot.g.position.x,a.bot.g.position.z)>app.garden.water+.1)`; for (let i = 0; i < 60 && await t.ev('!!app.agents[0].bot.path'); i++) { assert.equal(await t.ev(dry), true); await new Promise(r => setTimeout(r, 100)); }
  await t.is('there', there, 20000); await t.is('lies or leans', `Math.abs(app.agents[0].bot.g.rotation.x-app.garden.tilt(app.agents[0].bot))<.05`); await t.ev('app.cam.updateMatrixWorld()');
  for (const i of [0, 2]) { const [x, y] = await t.ev(`(()=>{const b=app.agents[${i}].bot,p=app.cam.position.clone();b.hits[1].geometry.computeBoundingBox();b.hits[1].geometry.boundingBox.getCenter(p);b.hits[1].localToWorld(p);p.project(app.cam);return [(p.x+1)/2*innerWidth,(1-p.y)/2*innerHeight]})()`); await t.press(x, y); await t.is('its menu opens', `app.mark===app.agents[${i}] && ${`document.querySelector('#isle').checkVisibility()`}`); await t.key('Escape', 27); await t.still(); }
  t.put('koi-1', { state: 'work' }); await t.is('goes back', there, 20000); await t.is('and stands up', `Math.abs(app.agents[0].bot.g.rotation.x)<.02`);
});
part('on a phone', [...resting(5), agent(6)], async t => {
  assert.equal(await t.ev(biggest), true); assert.equal(await t.ev(tidy), true); await t.is('all of it is in view', `(()=>{for(let i=0;i<12;i++){const p=app.cam.position.clone().set(Math.sin(i*.52)*app.hub.r,0,Math.cos(i*.52)*app.hub.r).project(app.cam);if(Math.abs(p.x)>1||Math.abs(p.y)>1)return false}return true})()`); await t.shot('garden-phone');
}, { w: 390, h: 844 });
});
