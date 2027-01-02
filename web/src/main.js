import './one.js'; import './marks.js'; // first: another Koi page may hand over to this one
import * as THREE from 'three';
import { makeViewer } from './viewer.js';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import * as M from './models.js';
import { call, connect } from './api.js';
import { resizable, follow } from './panel.js';
import { copiesWindow } from './copies.js';
import { finishWindow } from './finish.js';
import { makeReview } from './review.js';
import { setupRules, openRules, nameRules } from './rules.js';
import { markdown, copyButton, plain, untag } from './md.js';
import { tips } from './tips.js';
import { search } from './search.js'; import { hello as helloWindow } from './hello.js'; import { drawingsIn, fileAt, showDrawings } from './drawings.js';
import { alerts as makeAlerts, BELL } from './alerts.js';
import { askCard } from './ask.js';
import { sayBox } from './say.js';
import { outbox } from './sent.js';
import { older, take } from './older.js';
import { resultCard, worth } from './result.js';
import { signIn } from './signin.js';
import { quizCard } from './quiz.js';
import { replies } from './reply.js';
import { projectStore } from './projects.js';
import { board as taskBoard } from './board.js';
import { planWindow } from './plan.js';
import { githubWindow } from './github.js';
import { usageRing } from './usage.js';
import { nature } from './nature.js';
import { menuKeys, menu as choices, sheet, goes, timeOf } from './sheet.js'; import { askSub, arrived, soon, HEARD } from './helper.js';
import { projectList } from './list.js';
import { islandMenu } from './isle.js';
import { has, isBy, places as placesOf } from './places.js';
import { aboutTab } from './about.js';
import { count, day, exact, first as upper, lastStep, long, testing } from './words.js';
import * as nap from './asleep.js';
import { PROJECTS } from './ideas.js';
import { lesson, over as learned, part as partOf } from './lesson.js';
import newAgent from './fresh.js'; import { free as noYes, MODES, modelName, isModel } from './modes.js';
import makeExtra from 'extra-island';
import { garden as makeGarden } from './garden.js'; import { homes, arrange, crosses } from './layout.js';
const { C, rnd } = M, $ = q => document.querySelector(q), calm = matchMedia('(prefers-reduced-motion: reduce)');
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };

/* ================= what this browser remembers: which island each agent got, and the look ================= */
const memory = (() => { try { const m = JSON.parse(localStorage.getItem('koi')); return m?.agents ? m : { agents:{} }; } catch { return { agents:{} }; } })();
function remember() { const ids = Object.keys(memory.agents); for (const id of ids.slice(0, Math.max(0, ids.length - 200))) if (!agents.some(a => a.sid === id)) delete memory.agents[id]; try { localStorage.setItem('koi', JSON.stringify(memory)); } catch { /* private window: islands may change after a reload */ } }

/* what the helper says about an agent, kept on the robot's side: work, need or rest decides where it stands */
const KIND = { doc:'Document', sheet:'Spreadsheet', image:'Image', page:'Web page', file:'File', link:'Link' }, bytes = n => n == null ? '' : n < 1024 ? `, ${n} byte${n === 1 ? '' : 's'}` : n < 1048576 ? `, ${(n/1024).toFixed(1)} KB` : `, ${(n/1048576).toFixed(1)} MB`;
const kindOf = n => /\.(png|jpe?g|gif|webp|svg)$/i.test(n) ? 'image' : /\.(csv|tsv|xlsx)$/i.test(n) ? 'sheet' : /\.html$/i.test(n) ? 'page' : /\.(md|txt|pdf|docx|pptx)$/i.test(n) ? 'doc' : 'file'; /* the same as in the helper */
const makeFile = (a, d) => ({ pop:0, ...d, href:d.url ?? `/api/agents/${a.sid}/files/${d.id}`, meta:KIND[d.kind] + bytes(d.size) });
/* tests that Koi itself runs for a project: its id → { agent, at } */
const trials = new Map(), testsOf = d => d.asleep || d.state === 'need' ? null : d.testing ?? [...trials.values()].find(x => x.agent === d.id)?.at ?? null;
/* an agent that waits for its tests stays at its desk, although it has finished talking */
const stands = d => d.state === 'unknown' || d.state === 'rest' && testsOf(d) ? 'work' : d.state;
/* the status people see: need, test, work or rest */
const KINDS = ['need','test','work','rest'], seenAs = a => a.testing && a.s === 'work' ? 'test' : a.s;
let pane = null, agents = [], sel = null, selSub = null, paused = false, ready = false;

/* ================= stage ================= */
const v = new THREE.Vector3(), w = new THREE.Vector3();
let gl; const world = $('#world');
try { gl = new THREE.WebGLRenderer({ antialias:true, alpha:true, powerPreference:'high-performance' }); } catch { world.innerHTML = '<div id="noGl"><p>This browser can’t show 3D. Turn on hardware acceleration in its settings, then reload.</p></div>'; throw new Error('No WebGL'); }
gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFShadowMap; gl.setClearColor(0, 0); world.append(gl.domElement);
const cv = gl.domElement; cv.setAttribute('role','img'); cv.setAttribute('aria-label','3D islands with your agents. Use the agent list to pick one with the keyboard.');
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 1, .5, 700), ctl = new OrbitControls(cam, cv);
Object.assign(ctl, { enableDamping:true, dampingFactor:.08, minDistance:7, maxDistance:235, minPolarAngle:.35, maxPolarAngle:1.36, screenSpacePanning:false, zoomToCursor:true, zoomSpeed:1.3,
  mouseButtons:{ LEFT:THREE.MOUSE.PAN, MIDDLE:THREE.MOUSE.ROTATE, RIGHT:THREE.MOUSE.ROTATE }, touches:{ ONE:THREE.TOUCH.PAN, TWO:THREE.TOUCH.DOLLY_ROTATE } }); // like a map: drag to move, scroll to go where you point, the right button turns
{ const pan = ctl._pan.bind(ctl); ctl._pan = (x, y) => pan(x, y/Math.max(.34, Math.cos(ctl.getPolarAngle()))); } // the ground stays under your finger, also when you look at it from low
const hemi = new THREE.HemisphereLight(0xffffff, C.glacier, 2), sun = new THREE.DirectionalLight(0xffffff, 2), fill = new THREE.DirectionalLight(C.peach, .4); sun.castShadow = true; sun.shadow.mapSize.set(2048,2048); sun.shadow.bias = -.0006; sun.shadow.normalBias = .035; scene.add(hemi, sun, sun.target, fill);
const isles = new THREE.Group(), bots = new THREE.Group(), sky = new THREE.Group(); scene.add(isles, bots, sky);

/* soft light blobs and z letters */
const tex = draw => { const c = document.createElement('canvas'); c.width = c.height = 128; draw(c.getContext('2d')); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; };
const halo = tex(x => { const g = x.createRadialGradient(64,64,0,64,64,64); g.addColorStop(0,'rgba(255,255,255,.95)'); g.addColorStop(.3,'rgba(255,255,255,.35)'); g.addColorStop(1,'rgba(255,255,255,0)'); x.fillStyle = g; x.fillRect(0,0,128,128); });
const zTex = tex(x => { x.font = '800 96px "Plus Jakarta Sans",sans-serif'; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillStyle = '#fff'; x.fillText('z',64,60); });
const haloMat = c => new THREE.SpriteMaterial({ map:halo, color:c, transparent:true, depthWrite:false, depthTest:false, blending:THREE.AdditiveBlending, opacity:.0 });
const hOrange = haloMat(C.orange), hBlue = haloMat(C.glacier), hWarm = haloMat(C.peach); const halos = [hOrange,hBlue,hWarm];
const blob = (m, s) => { const p = new THREE.Sprite(m); p.scale.setScalar(s); p.raycast = () => {}; return p; };
const ringMat = c => new THREE.MeshBasicMaterial({ color:c, transparent:true });
const selRing = new THREE.Mesh(new THREE.TorusGeometry(1,.012,8,96), ringMat(C.deep)); selRing.rotation.x = Math.PI/2; selRing.visible = false; scene.add(selRing);

/* the shared resting island */
const hub = { r:0, pos:new THREE.Vector3(), g:new THREE.Group() }; isles.add(hub.g); const garden = makeGarden({ hub, blob, glow:hWarm }); Object.assign(hub, { k:0, garden, to:hub.pos, agents:[] }); const hubs = [hub], homeOf = b => b.a.home ?? hub, seatOf = b => { const h = homeOf(b), p = h.garden.place(b); return { ...p, x:p.x + h.to.x, y:p.y + h.to.y, z:p.z + h.to.z }; };
/* the way over the island in the middle of its group, to its own place */
const stroll = (b, from) => { const { garden:g, to } = homeOf(b); return g.way([from[0] - to.x, from[1] - to.y, from[2] - to.z], g.place(b)).map(p => [p[0] + to.x, p[1] + to.y, p[2] + to.z]); };
for (let i = 0; i < 12; i++) { const c = M.cloud(i); c.userData.mist = true; c.material = M.mist.clay; sky.add(c); }
const skyKoi = [0,1,2,3].map(i => { const k = M.koi(i); k.scale.setScalar(1.6 + rnd(i)*.5); scene.add(k); return k; });

/* one more island, only when this copy of Koi has web/extra (see build.mjs) */
const extra = makeExtra?.({ M, blob, glow:hWarm, isles, calm, cam }) ?? null;

const mail = outbox({ call, agents:() => agents, kept:key => kept(key), open:f => view(f), toast:(...x) => toast(...x), show:(a, k) => select(a, k), paint:() => paintPanel(), away:(a, k) => sel !== a || selSub !== k, chat:() => chat, edit:(a, text, pics) => a ? giveBack(a, text, pics) : $('#msg').focus({ preventScroll:true }), terminal:() => $('#tTerm').click(), took:(a, r) => giveBack(a, r.draft, mail.give(a, r.pictures ?? [])) });

/* ================= robots ================= */
function newBot(a, sub, hat, scale) {
  const b = { ...M.robot(hat, scale), a, sub, scale, hat, s:sub ? sub.s : a.s, path:null, t:rnd(a.id*9 + a.subs.length)*9, face:0, mode:null }; b.g.userData.bot = b; b.hits.forEach(h => { h.userData.bot = b; });
  b.z = [0,1].map(i => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map:zTex, color:C.deep, transparent:true, depthWrite:false })); s.raycast = () => {}; s.visible = false; bots.add(s); return s; });
  if (!sub && a.kind) { b.hammer = M.hammer(); b.hammer.visible = false; b.aL.add(b.hammer); } bots.add(b.g); return b;
}
const drop = b => { b.g.removeFromParent(); b.z.forEach(z => { z.material.dispose(); z.removeFromParent(); }); };
const clean = e => e.k === 'bot' ? { ...e, t:untag(e.t) } : e, readLog = (o, d) => { const raw = JSON.stringify([d.log, d.before]); if (raw !== o.raw) { o.raw = raw; take(o, d, clean, !!sel && o === (selSub ?? sel) && !chat.following); o.rev = (o.rev || 0) + 1; } mail.read(o, d.sending); };
const readSub = (k, d) => { Object.assign(k, { name:d.name, job:d.job, stopped:d.stopped, canMsg:d.canMsg, end:d.end, quiet:d.quiet, asked:d.asked, words:d.words }); readLog(k, d); };
function addSub(a, d) { const sub = { id:d.id, s:d.state, sent:mail.restore(`${a.sid}/${d.id}`), log:[] }; readSub(sub, d); a.subs.push(sub); sub.bot = newBot(a, sub, 'none', .64); return sub; }
/* the robot and the island the next new agent gets, also shown in the New agent form */
const nextLook = (m = {}) => { const id = Number.isInteger(m.n) && !agents.some(a => a.id === m.n) ? m.n : 1 + Math.max(-1, ...agents.map(a => a.id), ...Object.values(memory.agents).map(x => x.n | 0)), env = M.ENVS.find(e => e.key === m.env) ?? M.ENVS.map((e,k) => [agents.filter(x => x.env === e).length, k, e]).sort((x,y) => x[0]-y[0] || x[1]-y[1])[0][2]; return { id, env, hat:M.HATS.includes(m.hat) ? m.hat : M.HATS[id%5] }; };
function addAgent(d) {
  const { id, env, hat } = nextLook(memory.agents[d.id]), a = { id, sid:d.id, env, hat, s:stands(d), kind:PROJECTS[d.kind] ? d.kind : null, subs:[], files:[], log:[], sent:mail.restore(d.id), pos:new THREE.Vector3(), g:new THREE.Group(), pop:0 }; memory.agents[d.id] = { ...memory.agents[d.id], n:id, env:env.key, hat:a.hat };
  a.bot = newBot(a, null, a.hat, 1.16); isles.add(a.g); agents.push(a); agents.sort((x,y) => x.id - y.id);
  a.tag = el('button','tag'); a.tag.tabIndex = -1; { const words = el('span'); words.append(el('b','',d.name), el('em')); a.tag.append(img(a.hat,'work'), words); } a.tag.onclick = e => { const two = e.detail && twice(e, a); two ? goTo(two, atHome === a ? null : a.bot) : pick(a); }; a.ftag = el('button','tag files'); a.ftag.tabIndex = -1; a.ftag.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6zM14 3v4h4"/></svg><b></b>'; a.ftag.onclick = () => openFiles(a); $('.tags').append(a.tag, a.ftag); return a;
}

/* ================= live updates ================= */
let shape = false, moves = []; const leaving = new Map();
/* a choice that waited and is gone now: did it happen? If not, you hear it */
function waited(a, d) {
  for (const [next, now, is, name, where] of [[a.modeNext, () => a.mode, (x, y) => x === y, m => MODES[m]?.[0], 'modeNext'], [a.modelNext, () => a.model, (x, y) => isModel(x, y, a.effort), modelName, 'modelNext']]) if (next && !d[where]) setTimeout(() => { if (agents.includes(a) && !a[where] && now() && !is(now(), next)) toast(`${a.name} couldn’t change to “${name(next)}”. Choose it again under its chat.`); }, 2500);
}
function apply(d) {
  const away = leaving.get(d.id); if (away) { away.data = d; return; }
  let a = agents.find(x => x.sid === d.id); const isNew = !a; if (isNew) { a = addAgent(d); shape = true; } const was = a.s; waited(a, d);
  Object.assign(a, { data:d, name:d.name, folder:d.folder, doing:d.doing, lesson:d.lesson ?? null, managed:d.managed, attach:d.attach, asleep:d.asleep ?? null, ask:d.ask, asks:d.asks ?? (d.ask ? [d.ask] : []), answered:d.answered ?? {}, queue:d.queue ?? [], held:d.held, result:d.result && { ...d.result, text:untag(d.result.text ?? '') }, conversation:d.conversation, mode:d.mode, modeNext:d.modeNext ?? null, testingOn:d.testing ? d.testingOn ?? 'here' : 'here', modelNext:d.modelNext ?? null, model:d.model, effort:d.effort ?? null, draft:d.draft ?? null, project:d.project, rules:d.rules ?? null, task:d.task ?? null, copy:d.copy ?? null, changed:d.changed ?? null, context:d.context, since:d.since, step:d.step ?? null, background:d.background, state:d.state, steps:d.steps, done:a.saving ? a.done : !!d.done, testing:testsOf(d), s:stands(d) }); readLog(a, d);
  if (a.files.map(f => f.id).join() !== d.files.map(f => f.id).join()) { const old = a.files; a.files = d.files.map(f => old.find(o => o.id === f.id) ?? Object.assign(makeFile(a, f), { fresh:!isNew })); shape = true; const f = a.files.findLast(x => !old.includes(x)); if (f && !isNew) $('#live').textContent = `${a.name} made ${f.name}.`; }
  for (const f of a.files) { const n = d.files.find(x => x.id === f.id); f.size = n.size; f.meta = KIND[n.kind] + bytes(n.size); }
  for (const k of [...a.subs]) if (!d.subs.some(x => x.id === k.id)) { drop(k.bot); a.subs.splice(a.subs.indexOf(k), 1); shape = true; if (selSub === k) leaveSub(a, `${k.name} left the page.`); }
  d.subs.forEach((x,i) => { const k = a.subs.find(y => y.id === x.id); if (!k) { addSub(a, x); shape = true; return; } if (k.stopping && x.state === 'rest') { k.stopping = false; toast(`${x.name} stopped.`, 'Hide it', () => removeSub(a, k)); } if (k.s !== x.state) { k.s = x.state; moves.push([k.bot, x.state, .3*i]); if (x.end && x.end !== 'stopped') $('#live').textContent = `${x.name} ${x.end === 'failed' ? 'failed' : 'is done'}.`; } readSub(k, x); });
  if (hubs.some(h => h.garden.short(h.agents))) shape = true;
  if (a.s !== was) { moves.push([a.bot, a.s, 0]); if (a.s === 'need') $('#live').textContent = `${a.name} needs you.`; }
  if (a.stopping && a.s === 'rest') { a.stopping = false; toast(`${a.name} stopped.`, 'Remove it…', () => remove(a)); }
  if (wanted === d.id) { wanted = null; then = () => land(a); }
}
let wanted = null, then = null;
/* an agent you just started: its robot drops onto the island and its chat opens */
function land(a) { if (!calm.matches) a.bot.fall = 1; select(a); }
function fall(a, dt) { const b = a.bot; if (b.path || b.s === 'rest') b.fall = 0; else if (a.pop > .8) b.fall = Math.max(0, b.fall - dt/.42); b.g.position.y = spot(b)[1] + 6*(1 - (1 - b.fall)**2); }
function gone(id) { const l = leaving.get(id); if (l) { clearTimeout(l.timer); leaving.delete(id); if (!l.sent) l.seen?.(); return; } const a = agents.find(x => x.sid === id); if (a) { removeAgent(a); shape = true; } }
function settle(first) { if (shape || first) { layout(first); remember(); } else { paintList(); paintPanel(); } shape = false; const turned = hubs.flatMap(h => h.garden.tuck(h.agents.filter(a => agents.includes(a)))); moves.splice(0).forEach(m => m[0].g.parent && send(...m)); turned.forEach(a => swap(a.bot, first)); mail.check(); then?.(); then = null; bell.count(agents.filter(a => a.s === 'need').length); }
function takeAll(list) { const first = !ready; ready = true; const last = first && lastOpen(); for (const id of [...agents.map(a => a.sid), ...leaving.keys()]) if (!list.some(d => d.id === id)) gone(id); [...list].sort((x,y) => (memory.agents[x.id]?.n ?? 1e9) - (memory.agents[y.id]?.n ?? 1e9) || x.since - y.since).forEach(apply); settle(first); const again = last && agents.find(a => a.sid === last); if (again && !sel) select(again, null, false); }
/* a list that changes between press and release would swallow the click, so updates wait until the button is up */
const inbox = []; let pressing = false; const drain = () => { while (inbox.length) inbox.shift()(); }, receive = f => { inbox.push(f); if (!pressing) drain(); };
addEventListener('pointerdown', e => { pressing = e.target !== cv; }, true); for (const k of ['pointerup','pointercancel','blur']) addEventListener(k, e => { if (k !== 'blur' || e.target === window) setTimeout(() => { pressing = false; drain(); }); }, true);
const status = why => { const b = $('p.banner'); b.hidden = !why; b.textContent = why === 'key' ? 'Koi’s key has changed. In a terminal, run koi url and open the address it shows.' : why ? 'Koi’s helper isn’t answering. Trying again…' : ''; };

const ghosts = [];
function removeAgent(a) { [a.bot, ...a.subs.map(s => s.bot)].forEach(drop); if (calm.matches) a.g.removeFromParent(); else ghosts.push({ g:a.g, k:1 }); a.bridge?.removeFromParent(); a.tag.remove(); a.ftag.remove(); agents.splice(agents.indexOf(a),1); if (sel === a) select(null); for (const m of [drafts, places]) for (const key of [...m.keys()]) if (key === a.sid || key.startsWith(a.sid + '/')) m.delete(key); saveDrafts(); }

/* ================= islands: each one sized to its team, packed around the hub ================= */
const seat = (i, n) => { let k = 0, base = 0; while (i - base >= 5 + k*4) { base += 5 + k*4; k++; } const c = Math.min(5 + k*4, n - base), R = 2.05 + k*1.3, a = c === 1 ? .95 : (-1 + 2*(i - base + .5)/c)*(k ? 2.15 : 1.75); return { x:Math.sin(a)*R, z:Math.cos(a)*R - .25, k }; };
const size = a => a.subs.length ? 2.05 + seat(a.subs.length-1, a.subs.length).k*1.3 + 1.1 : 2.65;
function furnish(a) {
  const key = a.subs.length + '|' + a.r; if (a.key === key) return; a.key = key; a.g.clear();
  const deck = M.rock(a.r, a.env, a.id); deck.userData.agent = a; a.g.add(deck, M.edge(a.r, a.env)); a.deck = deck;
  if (a.kind) { a.site ??= M.site(a.kind); a.site.position.set(.42,0,-.45); a.site.rotation.y = .12; a.g.add(a.site); } else { const d = M.desk(), sc = M.screen(); d.position.set(0,0,.28); sc.position.copy(d.position); a.g.add(d, sc); const lg = blob(hBlue, 1.8); lg.position.set(0,1,.1); a.g.add(lg); }
  a.subs.forEach((s,i) => { const p = seat(i, a.subs.length); s.seat = p; const e = M.desk(), f = M.screen(); for (const m of [e,f]) { m.scale.setScalar(.56); m.position.set(p.x,0,p.z+.44); a.g.add(m); } });
  for (const [k, deg, inset, size] of a.env.props) { const t = deg*Math.PI/180, p = M.prop(k), R = a.r - inset - .12; p.position.set(Math.sin(t)*R, .01, Math.cos(t)*R); p.rotation.y = (t > Math.PI ? .35 : -.35); p.scale.setScalar(size); a.g.add(p); if (k === 'lamp' || k === 'campfire') { const l = blob(hWarm, k === 'lamp' ? 2.6 : 2.2); l.position.copy(p.position).setY(k === 'lamp' ? 1.5 : .45); a.g.add(l); } }
  a.g.traverse(o => { if (o.isMesh && !o.userData.hull) o.userData.agent = a; });
  a.beam = new THREE.Mesh(new THREE.TorusGeometry(a.r+.02,.05,8,96), ringMat(C.orange)); a.beam.rotation.x = Math.PI/2; a.beam.position.y = -.12; a.beam.raycast = () => {}; a.g.add(a.beam);
  a.bang = M.bang(); a.bang.position.set(0,2.45,-.5); a.g.add(a.bang); const bl = blob(hOrange, 3.2); a.bang.add(bl);
}
/* a little island beside the main one, for what the agent made */
const SLOTS = { 1:[[0,.05]], 2:[[-.36,.05],[.36,.05]], 3:[[0,-.32],[-.4,.3],[.4,.3]], 4:[[-.42,-.36],[.42,-.36],[-.42,.42],[.42,.42]], 5:[[-.62,-.36],[0,-.5],[.62,-.36],[-.36,.45],[.36,.45]] };
const shelfSize = a => a.files.length ? a.files.length > 3 ? 1.5 : 1.2 : 0;
function furnishShelf(a) { const R = shelfSize(a), list = a.files.slice(-5), key = `${R}|${a.r}|${list.map(f => f.id)}`; if (a.shelf && a.shelf.parent !== a.g) a.g.add(a.shelf); if (a.shelfKey === key) return; a.shelfKey = key; a.shelf?.removeFromParent(); a.shelf = null; if (!R) return;
  const s = a.shelf = new THREE.Group(), top = s.userData.top = new THREE.Group(); top.add(M.rock(R, a.env, a.id + 1), M.edge(R, a.env)); s.userData.items = list.map((f,i) => { const m = M.file(f.kind), [x,z] = SLOTS[list.length][i], c = Math.cos(.45), n = Math.sin(.45); m.position.set(x*c + z*n, .01, z*c - x*n); m.rotation.y = .45; m.userData.f = f; top.add(m); return m; });
  const b = s.userData.plank = M.bridge(1.2); s.add(top, b); s.traverse(o => { if (o.isMesh && !o.userData.hull) { o.userData.agent = a; o.userData.files = true; } }); a.g.add(s); }
function shelfStep(a, dt) { const s = a.shelf; if (!s || !a.nook) return; const t = a.nook, u = s.userData; if (u.t == null || calm.matches) { u.t = t.t; u.d = t.d; } u.t += Math.atan2(Math.sin(t.t-u.t), Math.cos(t.t-u.t))*(1 - Math.exp(-6*dt)); u.d = damp(u.d, t.d, 6, dt); const nx = Math.sin(u.t), nz = Math.cos(u.t); u.top.position.set(nx*u.d, 0, nz*u.d); u.plank.position.set(nx*(a.r-.25), 0, nz*(a.r-.25)); u.plank.rotation.y = u.t; u.plank.scale.set(.55, 1, u.d - a.r - shelfSize(a) + .5);
  for (const m of u.items) { const f = m.userData.f; f.pop = calm.matches ? 1 : Math.min(1, f.pop + dt*1.6); m.scale.setScalar(Math.max(.001, (1 - (1-f.pop)**3) + Math.sin(f.pop*Math.PI)*.35)); m.position.y = .01 + Math.sin(f.pop*Math.PI)*.5; } }
/* the build grows with the work really done, and its last piece goes up when the agent finishes */
const pieces = a => a.done ? 5 : a.kind === 'learn' ? Math.round(partOf(a)*5) : [0,2,6,14].filter(n => a.steps >= n).length;
function siteStep(a, dt) { if (!a.site) return; if (a.cheer > 0) { a.cheer = Math.max(0, a.cheer - dt); a.site.position.y = calm.matches ? 0 : Math.abs(Math.sin(a.cheer*Math.PI*2))*.22*a.cheer; } const n = pieces(a), k = calm.matches ? 1 : 1 - Math.exp(-7*dt); a.bot.hammer.visible = a.s === 'work' && !a.bot.path; for (const m of a.site.children) { const p = m.userData.piece, up = m.userData.up = p == null ? n < 5 : p < n, s = m.scale.x + ((up ? 1 : .001) - m.scale.x)*k; m.scale.setScalar(s); m.visible = s > .01; } }
let bound = { c:new THREE.Vector3(), r:10 };
const tall = () => innerWidth < innerHeight*.8; let wasTall = tall();
function layout(first) {
  const none = ready && !agents.length; $('.empty').hidden = !none; $('#newBtn').hidden = none; $('.roster').hidden = !agents.length;
  /* who lives where: the main island first, and a garden island for every nine more */
  agents.forEach(a => { a.r = size(a); furnish(a); furnishShelf(a); }); const keep = a => memory.agents[a.sid], count = homes(agents, keep);
  for (const h of hubs.slice(1)) if (!count[h.k]) { hubs.splice(hubs.indexOf(h), 1); h.bridge?.removeFromParent(); if (calm.matches) h.g.removeFromParent(); else ghosts.push({ g:h.g, k:1 }); h.garden.end(); }
  count.forEach((n, k) => { if (k && n && !hubs.some(h => h.k === k)) { const h = { k, r:0, pos:new THREE.Vector3(), to:new THREE.Vector3(), g:new THREE.Group(), pop:0 }; h.garden = makeGarden({ hub:h, blob, glow:hWarm, k }); isles.add(h.g); hubs.push(h); } }); hubs.sort((a, b) => a.k - b.k);
  for (const h of hubs) { h.agents = agents.filter(a => keep(a).hub === h.k); for (const a of h.agents) a.home = h; } /* all main islands have the same size, and are bigger than every agent's island */ const big = Math.max(...hubs.map(h => h.garden.need(h.agents)), ...[extra?.r ?? 0, ...agents.map(size)].map(r => r + .5)); for (const h of hubs) h.garden.plan(h.agents, big);
  const put = arrange({ hubs, extra, up:wasTall, keep, memory, shelf:shelfSize }), lift = (o, n) => { o.to = new THREE.Vector3(n.x, n.y, n.z); if (!o.pop || first) { o.pos.copy(o.to); if (first || calm.matches) o.pop = 1; } };
  for (const h of hubs.slice(1)) { lift(h, h.node); h.bridge?.removeFromParent(); h.bridge = M.grand(h.d - h.r - hub.r + .5); h.bridge.userData.len = h.d; h.bridge.traverse(o => { o.raycast = () => {}; }); isles.add(h.bridge); }
  [...(extra ? [extra] : []), ...agents].forEach(a => { a.up = a.node.up.a || null; const to = new THREE.Vector3(a.node.x,a.node.y,a.node.z); if (a.pop === 0 || first || a === extra && !extra.bridge) { a.pos.copy(to); if (first || calm.matches) a.pop = 1; } a.to = to; a.bridge?.removeFromParent(); const p = a.node.up, len = Math.hypot(p.x-to.x,p.z-to.z) - p.r - a.r + .5; a.bridge = M.bridge(len); a.bridge.userData.len = len; isles.add(a.bridge); });
  /* nothing on the edge in front of a bridge */ for (const h of hubs) { const at = h.node ?? put[0]; h.garden.crown(put.filter(p => p !== at && (p.up === at || p.hub && (!h.k || p === put[0]))).map(p => Math.atan2(p.x - at.x, p.z - at.z))); }
  let x0 = -hub.r, x1 = hub.r, z0 = -hub.r, z1 = hub.r; put.forEach(p => { x0 = Math.min(x0,p.x-p.r); x1 = Math.max(x1,p.x+p.r); z0 = Math.min(z0,p.z-p.r); z1 = Math.max(z1,p.z+p.r); }); bound = { c:new THREE.Vector3((x0+x1)/2,0,(z0+z1)/2), r:Math.hypot(x1-x0,z1-z0)/2, w:x1-x0, h:z1-z0 };
  const R = bound.r + 3; Object.assign(sun.shadow.camera, { left:-R, right:R, top:R, bottom:-R, near:1, far:R*5 }); sun.shadow.camera.updateProjectionMatrix(); sun.target.position.copy(bound.c); sun.position.copy(bound.c).add(new THREE.Vector3(-.75,1.55,.95).multiplyScalar(R*1.4)); fill.position.set(8,4,-6);
  sky.children.forEach((c,i) => { const a = i/12*6.283 + rnd(i)*.4, d = bound.r*(1 + rnd(i+9)*.7) + 5; c.userData.base = [bound.c.x + Math.sin(a)*d, -7 - rnd(i+4)*6, bound.c.z + Math.cos(a)*d]; c.scale.setScalar(.8 + rnd(i+2)*1.1); });
  for (const a of agents) for (const b of [a.bot, ...a.subs.map(s => s.bot)]) if (first || !b.path && b.s !== 'walk') place(b, first);
  M.setLook(isles, M.state.look); paintList(); paintPanel(); if (first) overview(true); else if (!sel && !user) overview();
}

/* where a robot belongs, in world space. Builders stand beside their build and face it */
const post = a => a.kind ? [a.to.x - .95, a.to.y, a.to.z + .25] : [a.to.x, a.to.y, a.to.z - .5], facing = b => b.s === 'rest' ? homeOf(b).garden.place(b).yaw : !b.sub && b.a.kind && b.s === 'work' ? 1.15 : 0;
function spot(b) { const a = b.a; if (b.s === 'rest') { const p = seatOf(b); return [p.x, p.y, p.z]; }
  if (b.sub) return [a.to.x + b.sub.seat.x, a.to.y, a.to.z + b.sub.seat.z]; return post(a); }
function place(b, now) { const p = spot(b); if (now || calm.matches || b.mode === null) { b.g.position.set(...p); b.slide = null; } else b.slide = p; b.mode = b.s; b.face = facing(b); }

/* walk along the rim and over the bridges, so nobody floats across a gap */
const rim = (c, r, from, to) => { let d = Math.atan2(Math.sin(to-from), Math.cos(to-from)); const n = Math.max(1, Math.ceil(Math.abs(d)/.3)), out = []; for (let i = 0; i <= n; i++) { const t = from + d*i/n; out.push([c.x + Math.sin(t)*r, c.y, c.z + Math.cos(t)*r]); } return out; };
const ang = (c, x, z) => Math.atan2(x - c.x, z - c.z);
function route(b, toRest) { // always built from desk to hub, then flipped if needed
  const a = b.a, home = b.sub ? [a.to.x + b.sub.seat.x, a.to.y, a.to.z + b.sub.seat.z] : post(a);
  const pts = [home]; let n = a.node, at = b.sub ? ang(n, home[0], home[2] - .2) : (a.kind || a.id%2 ? -1 : 1)*Math.PI*.5; if (!b.sub) pts.push([home[0] + Math.sin(at)*1.05, home[1], home[2] - .1]);
  while (!n.hub) { const p = n.up, out = ang(n, p.x, p.z); pts.push(...rim(n, n.r - .5, at, out)); const len = Math.hypot(p.x-n.x,p.z-n.z), A = [n.x + Math.sin(out)*(n.r-.25), n.y, n.z + Math.cos(out)*(n.r-.25)], B = [p.x - Math.sin(out)*(p.r-.25), p.y, p.z - Math.cos(out)*(p.r-.25)]; for (let i = 0; i <= 8; i++) { const t = i/8; pts.push([A[0]+(B[0]-A[0])*t, A[1]+(B[1]-A[1])*t + M.arch(t), A[2]+(B[2]-A[2])*t]); } at = ang(p, B[0], B[2]); n = p; }
  pts.push(...stroll(b, pts.at(-1)).slice(1)); return toRest ? pts : pts.reverse();
}
function send(b, s, wait = 0) { const was = b.s; b.s = s; if ((was === 'rest') === (s === 'rest')) { if (!b.path) { b.mode = s; b.face = facing(b); } return; } if (calm.matches) return place(b, true);
  go(b, route(b, s === 'rest'), wait); }
function go(b, way, wait = 0) { const pts = way.map(p => new THREE.Vector3(...p)), here = b.g.position.clone(); if (b.path) { let k = 0, m = 1e9; pts.forEach((p,i) => { const d = p.distanceTo(here); if (d < m) { m = d; k = i; } }); pts.splice(0, k); wait = 0; } pts.unshift(here); let total = 0; const cum = [0]; for (let i = 1; i < pts.length; i++) cum.push(total += pts[i].distanceTo(pts[i-1])); b.path = { pts, cum, total, go:-wait, v:Math.max(2.6, total/7) }; b.slide = null; }

/* it rests, and its place is another one now: it walks there */
function swap(b, now) { if (b.s !== 'rest') return; if (now || calm.matches) place(b, true); else if (b.path) go(b, route(b, true)); else go(b, stroll(b, b.g.position.toArray())); }

/* ================= words ================= */
const WORDS = { work:'Working', need:'Needs you', rest:'Resting', unknown:'Starting' }, busy = a => a.state === 'work' || a.state === 'need';

/* ================= camera ================= */
const goal = { t:new THREE.Vector3(), d:30, on:false, follow:false }, shift = { x:0, y:0, gx:0, gy:0 }; let user = false, noteOpen = false, whole = 0; // whole: how far away the camera is when it shows all islands
const free = () => { const w = innerWidth, h = innerHeight, small = w <= 704, open = sel && pane && pane.size !== 'min', R = !small && open ? pane.width + 16 : 0, L = !small && !boarding && w > 960 && agents.length && !document.body.classList.contains('noRoom') && !$('.roster').classList.contains('closed') ? Math.min(376, w*.26) + 24 : 0, B = tasks?.height ? tasks.height + 24 : noteOpen ? $('#note').offsetHeight + 24 : sel && !open ? (small ? 100 : 80) : ready && !agents.length ? $('.empty').offsetHeight + 100 : 70; return { w, h, L, R, T:72, B, fw:w-L-R, fh:h-72-B }; };
function aim(snap) { const f = free(); shift.gx = (f.R - f.L)/2; shift.gy = (f.B - f.T)/2; if (snap || calm.matches) { shift.x = shift.gx; shift.y = shift.gy; } }
function fly(t, d, snap) { aim(snap); goal.t.copy(t); goal.d = d; goal.on = true; if (snap || calm.matches) { const v = cam.position.clone().sub(ctl.target).normalize(); ctl.target.copy(t); cam.position.copy(t).addScaledVector(v, d); goal.on = false; } }
const dist = (w, h) => { const f = free(), t = Math.tan(cam.fov*Math.PI/360); return Math.max(h/(2*t*Math.max(.2, f.fh/f.h)), w/(2*t*cam.aspect*Math.max(.2, f.fw/f.w))); };
function overview(snap, team = boarding ? tasks?.team ?? [] : []) { // fit every island, or those of one project, into the space the panels leave free
  goal.follow = false; aim(snap); const f = free(), back = cam.position.clone().sub(ctl.target).normalize(), right = new THREE.Vector3(0,1,0).cross(back).normalize(), up = back.clone().cross(right), ty = Math.tan(cam.fov*Math.PI/360), tx = ty*cam.aspect*f.fw/f.w*.93, tv = ty*f.fh/f.h*(team.length ? .86 : .9), pts = [];
  for (const [x,y,z,r,top = 3] of team.length ? team.map(a => { if (a.s !== 'rest') return [a.to.x,a.to.y,a.to.z,a.r]; const p = spot(a.bot); return [p[0],p[1],p[2],2.2,3.6]; }) : [...hubs.map(h => [h.to.x,h.to.y,h.to.z,h.r]), ...(extra ? [[extra.to.x,extra.to.y,extra.to.z,extra.r,4.6]] : []), ...agents.map(a => [a.to.x,a.to.y,a.to.z,a.r]), ...agents.filter(a => a.nook).map(a => [a.nook.x,a.nook.y,a.nook.z,a.nook.r,1.2])]) for (let i = 0; i < 12; i++) { const t = i/12*Math.PI*2, X = x + Math.sin(t)*r, Z = z + Math.cos(t)*r; pts.push(new THREE.Vector3(X, y - 1.3, Z), new THREE.Vector3(X*.5 + x*.5, y + top, Z*.5 + z*.5)); }
  const t = team.length ? pts.reduce((m, p) => m.add(p), new THREE.Vector3()).divideScalar(pts.length) : bound.c.clone(); let d = 20; for (let k = 0; k < 14; k++) { let l = 1e9, R = -1e9, b = 1e9, T = -1e9, need = 0; for (const p of pts) { const q = p.clone().sub(t), z = q.dot(back), s = d - z, X = q.dot(right), Y = q.dot(up); l = Math.min(l, X/s); R = Math.max(R, X/s); b = Math.min(b, Y/s); T = Math.max(T, Y/s); need = Math.max(need, z + Math.abs(X)/tx, z + Math.abs(Y)/tv); } t.addScaledVector(right, (l+R)/2*d).addScaledVector(up, (b+T)/2*d); d = need; }
  whole = Math.min(230, Math.max(team.length ? 13 : 16, d)); hand = false; fly(t, whole, snap); }
const clickAway = d => { if (!('closedBy' in HTMLDialogElement.prototype)) d.addEventListener('click', e => { if (e.target !== d) return; const b = d.getBoundingClientRect(); if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) d.close(); }); }; clickAway($('#viewer')); function openNote() { if (boarding) islands(); if (sel) select(null); extra.note.showModal(); noteOpen = true; user = false; goal.follow = false; fly(v.copy(extra.to).setY(extra.to.y + 1.9).clone(), Math.max(9, dist(extra.r*2 + .8, extra.r*2 + .6))); }
if (extra) { clickAway(extra.note); extra.note.addEventListener('close', () => { noteOpen = false; if (!sel) overview(); }); extra.button.onclick = openNote; }
function focus(b) { goal.follow = true; user = false; const rests = b.s === 'rest' && atHome !== b.a, r = b.sub ? 2.4 : rests ? 3 : b.a.r; aim(); const more = !b.sub && !rests && b.a.nook ? 3 : 0; goal.d = Math.max(9, dist(r*2 + 1.4 + more, r*2 + 2 + more)); goal.on = true; }
/* While you hold the world, the camera waits. Only a real move makes the view yours: a click leaves the camera to whatever the click did. */
let grip = null, hand = false; /* hand: you went here yourself, so a click on empty space leaves the view alone */ const release = () => { if (grip && cam.position.distanceTo(grip) > .05) { user = hand = true; goal.on = goal.follow = false; } grip = null; };
/* what you look at is on the ground, not below it: then moving and zooming are as fast as they look */
const GROUND = .6; function settleView() { const d = w.subVectors(ctl.target, cam.position).normalize(); if (d.y > -.1) return; const far = (GROUND - cam.position.y)/d.y; if (far > ctl.minDistance && far < ctl.maxDistance) { whole += far - ctl.target.distanceTo(cam.position); /* the camera stays where it is, so this isn't zooming in */ ctl.target.copy(cam.position).addScaledVector(d, far); } }
/* you can go to every island, and not get lost beyond the last one */
function fence() { const x = ctl.target.x - bound.c.x, z = ctl.target.z - bound.c.z, far = Math.hypot(x, z), R = bound.r + 2; if (far <= R) return; const k = R/far - 1; for (const p of [ctl.target, cam.position]) { p.x += x*k; p.z += z*k; } }
/* a name that lies over the world is no wall: scrolling and dragging go through it, a click is still its own */
const names = $('.tags'); let held = null; names.addEventListener('wheel', e => { e.preventDefault(); cv.dispatchEvent(new WheelEvent('wheel', e)); }, { passive:false });
names.addEventListener('pointerdown', e => { held = e.isPrimary || e.pointerType === 'touch' ? e : null; }); names.addEventListener('contextmenu', e => e.preventDefault());
names.addEventListener('pointermove', e => { if (!held || e.pointerId !== held.pointerId || !e.buttons || Math.hypot(e.clientX - held.clientX, e.clientY - held.clientY) <= 6) return; cv.dispatchEvent(new PointerEvent('pointerdown', held)); cv.dispatchEvent(new PointerEvent('pointermove', e)); held = null; });
/* walking: hold the arrow keys or W A S D. Q and E turn, plus and minus go nearer and farther */
const WAYS = { ArrowLeft:[-1,0], ArrowRight:[1,0], ArrowUp:[0,-1], ArrowDown:[0,1], KeyA:[-1,0], KeyD:[1,0], KeyW:[0,-1], KeyS:[0,1] }, NEAR = { Equal:-1, NumpadAdd:-1, Minus:1, NumpadSubtract:1 }, TURN = { KeyQ:-1, KeyE:1 }, keys = new Set(), walk = { x:0, z:0, turn:0, near:0 }, UP = new THREE.Vector3(0,1,0);
addEventListener('keydown', e => { if (!(e.code in WAYS || e.code in NEAR || e.code in TURN) || e.ctrlKey || e.metaKey || e.altKey || !agents.length || boarding && !wide() || ![document.body, cv].includes(document.activeElement) || document.querySelector(':popover-open:not(#tip),dialog[open]')) return; e.preventDefault(); keys.add(e.code); });
addEventListener('keyup', e => keys.delete(e.code)); addEventListener('blur', () => keys.clear()); addEventListener('focusin', () => keys.clear());
function stride(dt) { const way = { x:0, z:0, turn:0, near:0 }; for (const k of keys) { way.x += WAYS[k]?.[0] ?? 0; way.z += WAYS[k]?.[1] ?? 0; way.turn += TURN[k] ?? 0; way.near += NEAR[k] ?? 0; } for (const k in walk) { walk[k] = damp(walk[k], way[k], 9, dt); if (!keys.size && Math.abs(walk[k]) < .004) walk[k] = 0; }
  if (!walk.x && !walk.z && !walk.turn && !walk.near) return false; if (keys.size) { if (goal.on) settleView(); user = hand = true; goal.on = goal.follow = false; touched = performance.now(); }
  const off = w.subVectors(cam.position, ctl.target), d = off.length(), back = { x:off.x/Math.hypot(off.x, off.z), z:off.z/Math.hypot(off.x, off.z) }, go = Math.min(60, 4 + d*.55)*dt; off.applyAxisAngle(UP, walk.turn*1.3*dt).setLength(Math.max(ctl.minDistance, Math.min(ctl.maxDistance, d*Math.exp(walk.near*1.5*dt))));
  ctl.target.x += (back.z*walk.x + back.x*walk.z)*go; ctl.target.z += (-back.x*walk.x + back.z*walk.z)*go; cam.position.copy(ctl.target).add(off); return true; }
ctl.addEventListener('start', () => { grip = cam.position.clone(); settleView(); }); ctl.addEventListener('end', release);
cam.position.set(...(innerWidth < innerHeight*.8 ? [7,20,19] : [12,15.5,25]));
function resize() { const w = innerWidth, h = innerHeight; cam.aspect = w/h; gl.setPixelRatio(Math.min(devicePixelRatio, quality)); gl.setSize(w, h); aim(true); if (tall() !== wasTall) { wasTall = tall(); cam.position.copy(ctl.target).add(wasTall ? v.set(7,20,19) : v.set(12,15.5,25)); if (agents.length) layout(true); } if (sel) focus(selSub ? selSub.bot : sel.bot); else if (!hand) overview(true); }

/* ================= picking ================= */
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(); let down = null, hover = null;
function hit(e) { mouse.set(e.clientX/innerWidth*2-1, -(e.clientY/innerHeight)*2+1); ray.setFromCamera(mouse, cam); const h = ray.intersectObjects([isles, bots], true).find(x => (x.object.userData.bot || x.object.userData.agent || x.object.userData.extra || x.object.userData.home) && onShow(x.object)); return h?.object.userData; }
const onShow = o => { for (; o; o = o.parent) if (!o.visible) return false; return true; }; // a ray also meets what is hidden
/* something small is open: the first click or Escape only closes that */
const small = () => !!document.querySelector(':popover-open:not(#tip)') || !$('#usage').hidden || !wide() && ros.classList.contains('open'); let wasSmall = false; addEventListener('pointerdown', () => { wasSmall = small(); }, true);
cv.addEventListener('pointerdown', e => { down = e.isPrimary ? [e.clientX, e.clientY] : null; }); cv.addEventListener('pointermove', e => { if (down && Math.hypot(e.clientX-down[0], e.clientY-down[1]) > 6) down = null; }); // a drag, also when it comes back to where it began
/* one step back: the small menu of an island, then the panel together with the view, then only the view */
function back(click) { if (mark) return pick(mark); if (sel) return select(null); if (user && !(click && hand)) { user = false; return overview(); } if (!click) showOnly(null); }
cv.addEventListener('pointerup', e => { const click = down; down = null; release(); if (!click || Math.hypot(e.clientX-click[0], e.clientY-click[1]) > 6) return; const h = hit(e), two = twice(e, h?.agent ?? h?.bot?.a ?? h?.home); if (two) goTo(two, h?.bot); else if (h?.bot?.sub) select(h.bot.a, h.bot.sub); else if (h?.files) openFiles(h.agent); else if (h?.agent || h?.bot) { const a = h.agent ?? h.bot.a, at = h.bot ? null : a; if (mark === a && atHome !== at) atHome = at; else { atHome = at; pick(a); } } else if (h?.extra && !mark) setTimeout(openNote); /* after this click: newer browsers count it as a click outside the note and close it again */ else if (wasSmall) { if (!wide()) showList(false); } else back(true); });
/* a click on an island opens its small menu. While a chat is open it goes to the other chat, and a question is shown at once */
let only = null; const out = a => !!only && seenAs(a) !== only && a !== sel; /* only: the status you want to see */
let mark = null, lit = null, first = null, atHome = null; /* atHome: you clicked the island of this agent, so its name and menu show there, also when its robot rests in the middle */
/* the second of two quick clicks: what the first one was on. The camera may have moved in between, so the second is never a click on something else */
function twice(e, on) { const was = first, quick = was && e.timeStamp - was.t < 400 && Math.hypot(e.clientX - was.x, e.clientY - was.y) < 12; first = quick || !on ? null : { on, t:e.timeStamp, x:e.clientX, y:e.clientY }; return quick ? was.on : null; }
/* a double click goes to an island and opens its panel. The one in the middle has none */
function goTo(a, bot) {
  if (!hubs.includes(a)) { if (sel === a) return; if (!bot) atHome = a; return select(a); }
  if (sel) return; goal.follow = false; user = true; hand = false; fly(v.copy(a.to).setY(a.to.y + .6).clone(), Math.max(9, dist(a.r*2 + 1.4, a.r*2 + 2))); }
function pick(a) { if (a && (sel || a.s === 'need' || a.draft || a.rules)) return select(a); mark = a === mark ? null : a; if (mark !== atHome) atHome = null; peekAt(null); if (boarding) { tasks.find(mark); } paintList(); isle.paint(mark); }
/* a card over a robot: how it is, and the last thing it said */
let peekWait, peekOn = null; const peek = $('#peek');
function peekAt(a, k, e) { if (a && a === mark && !k) a = null; const o = k ?? a; if (o !== peekOn) { clearTimeout(peekWait); peek.hidden = true; peekOn = o; if (o) peekWait = setTimeout(() => { if (!agents.includes(a)) return; const s = o.s, said = o.log.findLast(l => l.k === 'bot'); peek.querySelector('.dot').className = k ? 'dot ' + s : nap.dot(a); peek.querySelector('strong').textContent = o.name; peek.querySelector('span').textContent = k ? pill(end(k)).textContent : stateWords(a); peek.querySelector('small').textContent = s === 'need' ? a.ask?.questions?.[0]?.question || a.ask?.text || 'Waiting for your answer' : said ? plain(said.t) : k ? k.job : line(a); peek.hidden = false; put(); }, 200); }
  const put = () => { const w = peek.offsetWidth, h = peek.offsetHeight; peek.style.transform = `translate(${Math.round(Math.max(8, Math.min(innerWidth - w - 8, e.clientX + 16)))}px,${Math.round(e.clientY - h - 14 > 78 ? e.clientY - h - 14 : e.clientY + 20)}px)`; }; if (o && !peek.hidden) put(); }
for (const k of ['pointerleave','pointerdown']) cv.addEventListener(k, () => { hover = null; peekAt(null); });
let moved = 0; cv.addEventListener('pointermove', e => { if (e.buttons || e.pointerType === 'touch' || e.timeStamp - moved < 60) return; moved = e.timeStamp; const h = hit(e); { const was = hover; hover = h?.agent || h?.bot?.a || null; if (boarding && was !== hover) tasks.glow(hover ?? mark); } peekAt(hover, h?.bot?.sub, e); cv.classList.toggle('hit', !!hover || !!h?.extra); });

/* ================= panels ================= */
const pics = {};
function portraits() { // small renders of the real 3D robots
  const s = new THREE.Scene(), c = new THREE.PerspectiveCamera(24, 1, .1, 20); c.position.set(1.15,1.6,4.2); c.lookAt(0,1.06,0); s.add(new THREE.HemisphereLight(0xffffff, C.glacier, 2.1)); const d = new THREE.DirectionalLight(0xffffff, 2); d.position.set(-2,4,4); s.add(d); gl.setPixelRatio(1); gl.setSize(176,176);
  for (const h of [...M.HATS,'none']) for (const st of ['work','rest','need']) { const b = M.robot(h, 1); b.shut.visible = st === 'rest'; b.eyes.visible = st !== 'rest'; if (st === 'need') { b.aR.rotation.z = 2.6; b.headG.rotation.z = -.08; } if (st === 'rest') b.headG.rotation.z = .12; s.add(b.g); gl.render(s, c); pics[h+st] = cv.toDataURL('image/png'); b.g.removeFromParent(); }
  c.position.set(1.9,2.1,6.2); c.lookAt(0,.98,0); for (const k of M.KINDS) { const g = M.site(k); g.children.forEach(m => m.scale.setScalar(m.userData.piece == null ? .001 : 1)); s.add(g); gl.render(s, c); pics['build-' + k] = cv.toDataURL('image/png'); g.removeFromParent(); }
  gl.setSize(480,480); c.position.set(3.5,4.7,11.6); c.lookAt(0,0,0); // whole islands, for the welcome
  for (const [k, hat] of [['garden','phones'],['beach','leaf'],['moon','antenna']]) { const r = 2.35, env = M.ENVS.find(e => e.key === k), g = new THREE.Group(), b = M.robot(hat, 1), d = M.desk(), f = M.screen(); b.shut.visible = false; b.g.position.z = -.5; d.position.z = f.position.z = .28; g.add(M.rock(r, env, 1), M.edge(r, env), d, f, b.g); for (const [name, deg, inset, size] of env.props) { const t = deg*Math.PI/180, p = M.prop(name), R = r - inset - .12; p.position.set(Math.sin(t)*R, .01, Math.cos(t)*R); p.rotation.y = t > Math.PI ? .35 : -.35; p.scale.setScalar(size); g.add(p); } s.add(g); gl.render(s, c); pics['isle-' + k] = cv.toDataURL('image/png'); g.removeFromParent(); }
}
const img = (h, s) => { const i = new Image(); i.src = pics[h+s]; i.alt = ''; return i; };
/* what an agent does, in two parts: what, and since when */
const says = a => a.asleep ? [nap.word(a)] : a.ask?.kind === 'limit' ? [a.ask.text] : a.state === 'unknown' ? ['Starting'] : a.s === 'need' ? [a.ask?.kind === 'terminal' ? 'Has a question in its terminal' : 'Waiting for your answer'] : a.testing ? [testing(a), a.task?.title] : a.s === 'work' ? [a.task?.title || a.doing || 'Working', lastStep(a)] : a.background ? ['Finished, a command still runs'] : [Date.now() - a.since < 6e4 ? 'Resting' : `Resting for ${long(Date.now() - a.since)}`, a.files.length ? count(a.files.length, 'result') : ''], line = a => says(a).filter(Boolean).join(', ');
const stateWords = a => nap.word(a) || (a.testing && a.s === 'work' ? `Testing for ${long(Date.now() - a.testing)}` /* where is said above the message box */ : ['work','rest'].includes(a.state) ? [Date.now() - a.since < 6e4 ? WORDS[a.state] : `${WORDS[a.state]} for ${long(Date.now() - a.since)}`, a.state === 'work' ? lastStep(a) : ''].filter(Boolean).join(', ') : WORDS[a.state]);
let groups = []; const placeOf = a => groups.find(g => g.agents.includes(a));
/* the name on an island: its task and its project while it works, else its own name */
function tagWords(a) { const [b, em] = a.tag.lastChild.children, t = a.s === 'work' && a.task?.title, p = t && placeOf(a), x = t || a.name, y = a.asleep ? nap.word(a) : a.s === 'need' ? 'Needs you' : a.s === 'work' ? upper([p && p.name, a.testing ? testing(a, '') : lastStep(a) || (t ? '' : a.doing)].filter(Boolean).join(', ')) || '' : ''; if (b.textContent !== x) { b.textContent = x; a.wide = 0; } if (em.textContent !== y) { if (em.textContent.length !== y.length) a.wide = 0; em.textContent = y; } }
function paintList() {
  groups = placesOf(store.projects, agents); for (const g of groups) if (trials.has(g.key) || g.agents.some(a => seenAs(a) === 'test')) g.says = 'Testing now'; agents.forEach(a => { const c = `tag ${seenAs(a)}${a === sel || a === mark || a === lit ? ' sel' : ''}`; if (a.look !== c) { a.look = c; a.tag.className = c; a.wide = 0; } const pic = a.tag.firstChild; if (pic.src !== pics[a.hat + a.s]) pic.src = pics[a.hat + a.s]; pic.style.background = a.env.tile; tagWords(a); });
  if (mark && (!agents.includes(mark) || out(mark))) mark = null; isle.paint(mark); roster.paint();
  const key = JSON.stringify([only, agents.map(a => [a.sid, a.name, seenAs(a), !!a.asleep])]); if (paintList.key === key) return; paintList.key = key;
  const by = s => agents.filter(a => seenAs(a) === s), chips = $('.chips'), had = document.activeElement?.dataset?.state; chips.replaceChildren(...KINDS.filter(s => by(s).length || s === only).map(s => { const n = by(s).length, on = s === only, b = el('button', 'chip' + (s === 'need' ? ' hot' : '')); b.setAttribute('aria-pressed', on); b.dataset.state = s; b.append(el('i','dot ' + s), el('b','',n), el('span','', s === 'need' ? (n === 1 ? 'needs you' : 'need you') : { test:'testing', work:'working', rest:'resting' }[s])); b.setAttribute('aria-label', `${n} ${b.lastChild.textContent}. ${on ? 'Show every agent again' : 'Show only these'}`); if (on) b.append(svg('close')); b.dataset.tip = by(s).slice(0, 4).map(a => a.name + (a.asleep ? ' (asleep)' : '')).join(', ') + (n > 4 ? ` and ${n - 4} more` : ''); b.onclick = () => showOnly(on ? null : s); return b; })); if (had) chips.querySelector(`[data-state=${had}]`)?.focus({ preventScroll:true });
}
/* only the agents with one status: the others are hidden, and every island keeps its place. The one you have open stays */
function showOnly(s) { if (only === s) return; only = s; if (mark && out(mark)) mark = null; paintList(); if (s && !sel && agents.some(a => !out(a)) && !agents.some(a => !out(a) && inView(a))) { user = false; overview(); } }
const inView = a => { const f = free(); v.copy(a.pos).project(cam); const x = (v.x + 1)/2*f.w, y = (1 - v.y)/2*f.h; return v.z < 1 && x > f.L && x < f.w - f.R && y > f.T && y < f.h - f.B; };
const roster = projectList({ box:$('.roster'), only:() => only, shown:a => !out(a), all:() => showOnly(null), agents:() => agents, groups:() => groups, says, /* when something last happened there */ seen:a => a.draft || a.state === 'unknown' ? null : a.state === 'work' ? a.step ?? a.since : a.since, selected:() => sel, select:a => select(a), hover:a => { hover = a; }, picture:a => img(a.hat, a.s), dot:nap.dot, tasks:key => toBoard(key) });
const isle = islandMenu({ say:a => { select(a); if (a.managed) $('#msg').focus({ preventScroll:true }); }, tasks:a => toBoard(placeOf(a)?.key), results:a => openFiles(a), stop:a => stop(a), noTasks:a => boarding || !has(placeOf(a)) });
/* the times go on, in place */
setInterval(() => { if (document.hidden || !ready) return; roster.fill(); agents.forEach(tagWords); if (sel && !selSub) { const e = $('.panel .state > span'), x = stateWords(sel); if (e && e.textContent !== x) e.textContent = x; if (tab === 'about') about.paint(sel); } tasks?.tick(); }, 5000);
/* the conversation: quiet work steps are grouped, long groups fold up. Lines that didn't change keep their place and their element */
const kept = key => { try { const l = JSON.parse(sessionStorage.getItem(key)); return Array.isArray(l) ? l.filter(x => Array.isArray(x) && Array.isArray(x[1])) : []; } catch { return []; } };
const unfolded = new Set(), draw = (tag, c, ...inside) => { const e = el(tag, c); e.append(...inside); return e; };
function entries(o, a, key) {
  const list = [...o.log.map((e, i) => ({ ...e, mid:e.id, id:e.id ? 'm' + e.id : e.n ?? i })), ...mail.waiting(o)], n = list.length, last = o.log.length - 1, out = [], today = day(Date.now()); let shown = null; const run = i => { const g = [], k = list[i].k; while (i < n && list[i].k === k) g.push(list[i++]); return g; };
  /* the last thing it says in a turn is its reply. What it says before that, while it works, belongs to the work */
  const reply = new Set(); let at = -1; list.forEach((e, i) => { if (e.k === 'bot') at = i; else if (e.k === 'you' || e.k === 'answer' || e.k === 'lead') { if (at >= 0 && (i <= last || (o.state ?? o.s) !== 'work')) reply.add(at); if (i <= last) at = -1; } }); if (at >= 0 && (o.state ?? o.s) !== 'work') reply.add(at);
  for (let i = 0; i < n; i++) { const e = list[i];
    /* a line for each new day, but not when all of it is from today */
    if (e.at) { const d = day(e.at); if (d !== shown && (shown || d !== today)) out.push({ id:'day-' + new Date(e.at).toDateString(), was:d, day:true, make:() => el('li', 'day', d) }); shown = d; }
    if (e.k === 'file') { const l = run(i), g = l.map(x => a.files.find(f => f.id === x.f) ?? { name:x.t, kind:'file' }); i += l.length - 1; out.push({ id:e.id, was:JSON.stringify(g.map(f => [f.name, f.kind])), make() { const b = el('button'); b.append(svg(g.length > 1 ? 'doc' : g[0].kind), g.length > 1 ? `Made ${howMany(g)}` : `Made ${g[0].name}`); b.onclick = () => { if (selSub) select(sel); setTab('files', true); }; const li = draw('li', 'made', b); if (e.at) li.title = exact(e.at); return li; } }); continue; }
    if (e.k === 'step') { const g = run(i); i += g.length - 1; out.push({ id:e.id, was:JSON.stringify(g.map(x => x.t)), make() { const l = g.map(x => x.t), li = el('li','step'); if (l.length === 1) { li.append(el('p','',l[0])); if (e.at) li.title = exact(e.at); } else { const at = key + ':' + e.id, sum = el('summary'), d = draw('details', '', sum, ...g.map(x => { const p = el('p','',x.t); if (x.at) p.append(timeOf(x.at)); return p; })); sum.innerHTML = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 5l7 7-7 7"/></svg>'; sum.append(el('b','',`${l.length} steps`), el('span','',l.at(-1))); d.open = unfolded.has(at); d.ontoggle = () => unfolded[d.open ? 'add' : 'delete'](at); li.append(d); } return li; } }); continue; }
    out.push({ id:e.id, ...(o === a && i === last && worth(a.result) && a.state === 'rest' && a.result.n === e.n && e.k === 'bot' ? { was:JSON.stringify([a.result, taken(a), noYes(a), drawnIn(a.result.text, a)]), make:() => outcome(a, e.at) } : { was:JSON.stringify([e.k, e.t, e.at, e.qa, e.pics, e.m?.state, e.m?.why, reply.has(i) && o.name, e.k === 'bot' && drawnIn(e.t, a), e.k === 'lead' && [o.words, a.name]]), make:e.k === 'you' ? () => mail.bubble(e, a, o === a ? null : o) : e.k === 'answer' ? () => draw('li', 'answer', ...(e.qa ?? []).flatMap(([q,t]) => [el('small','',q), el('strong','',t)]), ...(e.at ? [timeOf(e.at)] : [])) : () => { const li = say(e, reply.has(i) && o, a); if (e.k === 'lead' && HEARD[o.words]) li.append(el('small', `words ${o.words}`, HEARD[o.words](a.name))); return li; } }) }); }
  return out;
}
/* the result of the last turn. What you accepted is remembered in this browser */
const taken = a => memory.taken?.[a.sid] === a.result?.n, outcome = (a, at) => shownIn(a, a.result.text, a.result.n, resultCard(a.result, { at, done:taken(a), can:a.managed, free:noYes(a) }, { copy:copyCode, open:name => { const f = a.files.find(f => f.name === name || name.endsWith('/' + f.name)); return f && f.kind !== 'link' ? () => view(f) : null; },
  accept:() => { memory.taken = { ...memory.taken, [a.sid]:a.result.n }; remember(); paintPanel(); toast('Result accepted.', 'Undo', () => { delete memory.taken[a.sid]; remember(); paintPanel(); }); $('#msg').focus({ preventScroll:true }); }, change:() => { a.fixing = a.result.n; paintPanel(); $('#msg').focus({ preventScroll:true }); }, again:() => deliver(a, null, 'That isn’t right yet. Please try again, in a different way.') }));
const drawnIn = (t, a) => drawingsIn(t ?? '', a.files).map(([f]) => f.id), shownIn = (a, t, id, li) => { const box = li.querySelector('.md') ?? li; showDrawings(box, t, a.files, id, { view, row:fileRow }); for (const c of box.querySelectorAll('code')) if (inChat(c) && openable(a, c)) c.title = 'Click to open'; return li; }, openable = (a, c) => { const f = a && fileAt(a.files, c.textContent); return f?.kind === 'link' ? null : f; };
function putLines(log, want) { const have = new Map([...log.children].map(li => [li.dataset.id, li])); want.forEach((e, i) => { const id = String(e.id); let li = have.get(id); if (li?.was !== e.was) { const old = li; li = e.make(); li.dataset.id = id; li.was = e.was; old?.replaceWith(li); } have.delete(id); if (log.children[i] !== li) log.insertBefore(li, log.children[i] ?? null); }); for (const li of have.values()) li.remove(); }
const chat = follow($('#pChat'), $('.log'), { button:$('#latest'), onpaint() { const y = $('.log > .you'), o = selSub ?? sel; $('#yours').hidden = $('#latest').hidden || !(o && past.more(o) || y && y.getBoundingClientRect().top < $('#pChat').getBoundingClientRect().top - 4); } }), past = older({ box:$('#pChat'), line:$('#older'), clean, open:() => sel && [selSub ?? sel, [`/agents/${sel.sid}`, selSub?.id]], show:o => paintLog(o, sel) }), places = new Map(), drafts = new Map(kept('koi.drafts')), talk = () => sel && sel.sid + (selSub ? '/' + selSub.id : ''); let talkNow = null;
/* where you were in a conversation, and what you typed there */
$('#yours').onclick = async () => { if (!chat.yours()) { await past.load(); chat.yours(); } };
function keepDraft() { if (!talkNow) return; const m = $('#msg'); m.value ? drafts.set(talkNow, [m.value, m.selectionStart, m.selectionEnd]) : drafts.delete(talkNow); saveDrafts(); }
const saveDrafts = () => { try { sessionStorage.setItem('koi.drafts', JSON.stringify([...drafts])); } catch { /* private window */ } }, both = (a, b) => a && b ? `${a}\n\n${b}` : a || b;
$('#msg').addEventListener('input', keepDraft); addEventListener('pagehide', keepDraft);
/* the sub-agent you are looking at is gone: its agent shows instead, with the text you were typing. A minimized panel stays minimized */
function leaveSub(a, why) { const m = $('#msg'), text = m.value, on = document.activeElement === m; m.value = ''; select(a, null, false); if (text) { m.value = both(text, m.value); m.setSelectionRange(text.length, text.length); if (on) m.focus({ preventScroll:true }); keepDraft(); } if (why) toast(text ? `${why} Your text is still here, for ${a.name}.` : why); }
function leaveTalk() { if (!talkNow) return; places.set(talkNow, chat.save()); keepDraft(); talkNow = null; }
function paintLog(o, a) {
  const log = $('.log'), key = talk(), stamp = `${key}:${o.rev}:${(o.state ?? o.s) === 'work'}:${new Date().toDateString()}:${o.name}:${mail.stamp(o)}:${o === a && a.state === 'rest' && worth(a.result) ? a.result.n + taken(a) + noYes(a) + JSON.stringify(a.result).length : ''}:${a.files.map(f => f.id)}`; past.paint(); if (talkNow === key && log.dataset.k === stamp) return; log.dataset.k = stamp; const want = entries(o, a, key);
  if (talkNow !== key) { o.above = false; leaveTalk(); talkNow = key; log.replaceChildren(); putLines(log, want); const m = $('#msg'), d = drafts.get(key); m.value = d?.[0] ?? ''; if (d) m.setSelectionRange(d[1], d[2]); return chat.load(places.get(key)); }
  if (o.above) { o.above = false; return chat.above(() => putLines(log, want)); }
  const old = new Set([...log.children].map(li => li.dataset.id)); chat.update(() => putLines(log, want), want.filter(e => !e.day && !old.has(String(e.id))).length);
}
const howMany = l => { const n = l.length, k = l.filter(f => f.kind === 'link').length; return k && k < n ? `${n} files and links` : `${n} ${k ? 'link' : 'file'}${n > 1 ? 's' : ''}`; };
/* files and links */
const ICON = { close:'<path d="M7 7l10 10M17 7L7 17"/>', doc:'<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h4"/>', sheet:'<path d="M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14"/>', image:'<path d="M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.01"/>', page:'<path d="M4 5h16v14H4zM4 9h16M7 7h.01"/>', link:'<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 6 6l1-1"/>', file:'<path d="M4 8h16v12H4zM4 8l2-4h12l2 4M10 12h4"/>', folder:'<path d="M3 6h6l2 3h10v10H3z"/>', off:'<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>', down:'<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>', copy:'<path d="M9 9h11v11H9zM5 15H4V4h11v1"/>' };
const svg = k => { const x = el('span','ico'); x.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICON[k]}</svg>`; return x; };
function fileRow(f) { // open it by clicking the name, save or copy it with the button beside it
  const d = el('div','file'), isLink = f.kind === 'link', o = el(isLink ? 'a' : 'button','open'), t = el('span','what'); t.append(el('strong','',f.name), el('small','',f.meta)); o.append(svg(f.kind), t); if (f.fresh) o.append(el('span','new','New'));
  if (isLink) { o.href = f.href; o.target = '_blank'; o.rel = 'noopener noreferrer'; o.append(el('span','sr',' opens in a new tab')); } else o.onclick = () => view(f);
  const s = el(isLink ? 'button' : 'a','icon save'); s.append(svg(isLink ? 'copy' : 'down')); s.title = isLink ? 'Copy link' : 'Download'; s.setAttribute('aria-label', `${s.title}: ${f.name}`); if (isLink) s.onclick = () => navigator.clipboard.writeText(f.href).then(() => toast('Link copied.'), () => toast('Couldn’t copy the link. Open it and copy the address instead.')); else { s.href = f.href + '?download=1'; s.download = f.name; } d.append(o, s); return d; }
const TEXT = /\.(md|txt|csv|tsv)$/i, SHOWN = /\.(png|jpe?g|gif|webp|svg|pdf|html)$/i;
const cells = (text, by) => { const rows = [[]]; let q = false, c = ''; const end = () => { rows.at(-1).push(c); c = ''; }; for (let i = 0; i < text.length; i++) { const x = text[i]; if (q) { if (x !== '"') c += x; else if (text[i+1] === '"') { c += x; i++; } else q = false; } else if (x === '"' && !c) q = true; else if (x === by) end(); else if (x === '\n') { end(); rows.push([]); } else if (x !== '\r') c += x; } end(); return rows.filter(r => r.some(Boolean)); };
const viewer = makeViewer($('#viewer'));
async function view(f) {
  const d = $('#viewer'), box = d.querySelector('.sheet'), put = (x, ready) => { if (view.now !== f) return; box.replaceChildren(x); if (ready) viewer.show(x); }; view.now = f; viewer.begin(f.kind === 'page' ? 'page' : TEXT.test(f.name) || f.kind === 'sheet' ? 'text' : null, f.kind === 'image'); d.querySelector('h2').textContent = f.name; d.querySelector('p').textContent = f.meta; const s = d.querySelector('a'); s.href = f.href + '?download=1'; s.download = f.name; box.replaceChildren(el('p','','Opening…')); if (!d.open) d.showModal();
  if (f.kind !== 'image' && !TEXT.test(f.name) && !SHOWN.test(f.name) || TEXT.test(f.name) && f.size > 2e6) return put(el('p','','This file can’t be shown here. Download it to open it.'));
  try {
    const r = await fetch(f.href); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Koi couldn’t open this file.');
    if (!TEXT.test(f.name)) { r.body?.cancel(); let x; if (f.kind === 'image') { x = new Image(); x.alt = f.name; } else { x = el('iframe'); if (f.kind === 'page') x.setAttribute('sandbox','allow-scripts allow-forms') /* the helper sends the same rules with the file */; x.title = f.name; } x.src = f.href; return put(x, true); }
    const text = await r.text(); if (f.kind === 'sheet') { const t = el('table'); cells(text, /tsv$/i.test(f.name) ? '\t' : ',').slice(0,2000).forEach((l,i) => { const tr = el('tr'); l.forEach(c => tr.append(el(i ? 'td' : 'th','',c))); t.append(tr); }); return put(t, true); }
    const md = /\.md$/i.test(f.name), x = el(md ? 'div' : 'pre', md ? 'md page' : ''); x.append(...(md ? markdown(text, copyCode) : [text])); put(x, true);
  } catch (e) { put(el('p','', e instanceof TypeError ? 'Koi isn’t answering. Try again in a moment.' : e.message)); }
}
const inChat = c => !!c && !c.closest('pre,a') && !!c.closest('.md'); $('#pChat').addEventListener('click', e => { const c = e.target.closest('code'); const f = inChat(c) && openable(sel, c); if (f && getSelection().isCollapsed) return view(f); if (inChat(c) && getSelection().isCollapsed) navigator.clipboard.writeText(c.textContent).then(() => toast('Copied.'), () => toast('Couldn’t copy it. Select the text and copy it instead.')); });
const copyCode = (text, b) => navigator.clipboard.writeText(text).then(() => { b.textContent = 'Copied'; setTimeout(() => { b.textContent = 'Copy'; }, 1500); }, () => toast('Couldn’t copy it. Select the text and copy it instead.'));
const say = (e, by, a) => { const li = el('li', e.k); if (e.k === 'bot' || e.k === 'lead') { const t = by ? el('div', 'md') : li; if (by) { const h = el('header'), im = by === a ? img(a.hat, 'work') : img('none', 'work'); im.style.background = a.env.tile; h.append(im, el('strong', '', by.name), ...(e.at ? [timeOf(e.at)] : []), copyButton(() => e.t, copyCode, 'Copy this answer')); li.classList.add('reply'); li.append(h, t); } else li.classList.add('md'); t.append(...markdown(e.t, copyCode)); for (const c of t.querySelectorAll('code')) if (inChat(c)) c.title = 'Click to copy'; expand(t, e.t); if (e.k === 'bot') shownIn(a, e.t, e.id, li); if (!by && e.at) li.title = exact(e.at); } else li.append(e.t); return li; };
/* a long plan or long code opens in the review, where every line can get a comment */
const bigDoc = (doc, name) => { const b = el('button', 'btn expand', 'Expand'); b.type = 'button'; b.setAttribute('aria-label', `Expand ${name}`); b.onclick = () => review.show(sel, doc); return b; };
function expand(li, t) { if (selSub) return; for (const box of li.querySelectorAll('.codeBox:not(.quoteBox)')) { const c = box.querySelector('code').textContent, lang = box.dataset.lang.toLowerCase(); if (c.split('\n').length > 14) box.after(bigDoc({ title:lang ? `Code from the chat, ${lang}` : 'Code from the chat', kind:'code', body:c, lang }, 'this code')); } if (t.split('\n').length > 45) li.append(bigDoc({ title:/^#+ (.+)$/m.exec(t)?.[1].slice(0, 80) ?? 'Long message', kind:'plan', body:t }, 'this message')); }
function paintPin(a, k) { const c = a.changed, p = $('.pin'), b = p.querySelector('.btn'), bad = a.data?.failed; p.hidden = !!k || !c?.files && !bad; p.classList.toggle('bad', !!bad); if (p.hidden) return; b.textContent = bad ? 'Try again' : 'Review';
  if (bad) { p.firstElementChild.textContent = bad; p.querySelector('.num').replaceChildren(); b.onclick = async () => { b.disabled = true; try { await call('POST', `/agents/${a.sid}/restart`, {}); } catch (e) { toast(e.message); } b.disabled = false; }; return; }
  p.firstElementChild.textContent = { ok:'Reviewed', asked:'You asked for changes', changed:'Changed since your review' }[c.reviewed] ?? `${c.files} changed file${c.files === 1 ? '' : 's'}`; p.querySelector('.num').replaceChildren(el('span', 'a', '+' + c.add.toLocaleString('en')), ' ', el('span', 'd', '−' + c.cut.toLocaleString('en'))); b.onclick = () => review.show(a); }
function openFiles(a) { select(a); setTab('files'); }

/* two tabs: the conversation, and what came out of it */
let tab = 'chat';
const TABS = { about:['#tAbout','#pAbout'], chat:['#tChat','#pChat'], files:['#tFiles','#pFiles'], term:['#tTerm','#pTerm'] }, tabNames = Object.keys(TABS);
const split = () => pane?.size === 'wide' && !pane.phone && !selSub && innerWidth >= rem(62); // room for the chat and the results side by side
const pinned = a => memory.agents[a?.sid]?.term, pin = (a, on) => { memory.agents[a.sid] = { ...memory.agents[a.sid], term:on }; remember(); };
function setTab(k, focus) { tab = k; paintPanel(); if (focus) $(k === 'files' && split() ? '#pFiles' : TABS[k][0]).focus({ preventScroll:true }); }
function paintTabs(k) { const two = split(), on = k || two && tab === 'files' ? 'chat' : tab, files = $('#pFiles'); if ($('#res').hidden === two) { $('#res').hidden = !two; two ? $('#res').append(files) : $('#pChat').after(files); } $('#tFiles').hidden = two; $('.tabs').hidden = !!k; for (const [name, [t, p]] of Object.entries(TABS)) { $(t).setAttribute('aria-selected', name === on); $(t).tabIndex = name === on ? 0 : -1; $(p).hidden = name !== on && !(two && name === 'files'); } $('#latest').style.display = on === 'chat' ? '' : 'none'; $('#tTerm').hidden = on !== 'term' && !pinned(sel); /* once you open it, this agent keeps the tab until you remove it under More */ $('.panel').classList.toggle('terms', on === 'term'); $('.panel').classList.toggle('abouts', on === 'about'); if (on === 'about' && sel) about.paint(sel); }
const about = aboutTab($('#pAbout'), { place:placeOf, dot:nap.dot, line:a => line(a), open:(a, k) => select(a, k ?? null), tasks:key => toBoard(key), files:() => setTab('files', true), how:b => box.how(b) });
$('#tAbout').onclick = () => setTab('about'); $('#tChat').onclick = () => setTab('chat'); $('#tFiles').onclick = () => setTab('files'); $('#tTerm').onclick = () => { pin(sel, true); setTab('term'); term?.screen?.focus(); };
$('.tabs').addEventListener('keydown', e => { const names = tabNames.filter(k => !$(TABS[k][0]).hidden), step = { ArrowRight:1, ArrowLeft:-1 }[e.key], at = step ? (Math.max(0, names.indexOf(tab)) + step + names.length) % names.length : { Home:0, End:names.length - 1 }[e.key]; if (at === undefined) return; e.preventDefault(); setTab(names[at], true); });
/* ---- the Terminal tab: open only while you look at it */
let term = null; const SEND = { Escape:'\x1b', Tab:'\t', 'Ctrl+C':'\x03', ArrowUp:'\x1b[A', ArrowDown:'\x1b[B', ArrowRight:'\x1b[C', ArrowLeft:'\x1b[D' };
for (const b of $('.keysRow').children) { b.onpointerdown = e => e.preventDefault(); b.onclick = () => term?.screen?.send(SEND[b.dataset.k]); }
function keepTerm(a) { // the terminal that belongs on screen now, or none
  const want = a?.managed && !selSub && tab === 'term' ? a.sid : null; if (term?.sid !== want) { term?.screen?.close(); term = null; $('#term').replaceChildren(); if (want) openTerm(a); } if (a && tab === 'term') paintTerm(a); }
async function openTerm(a) {
  const me = term = { sid:a.sid, state:'wait', others:0, screen:null }, set = (state, others = 0) => { if (term !== me) return; if (state === 'open' && me.state !== 'open') me.screen?.focus(); me.state = state; me.others = others; if (sel) paintTerm(sel); };
  try { const { open } = await import('./terminal.js'); if (term !== me) return; const got = await open($('#term'), `/agents/${a.sid}/terminal`, { label:`Terminal of ${a.name}`, on:set, wanted: () => term === me, leave: () => $('#tTerm').focus({ preventScroll:true }), copied: () => toast('Copied.') }); if (!got) return; me.screen = got; if (me.state === 'open') got.focus(); } catch { set('broken'); }
}
function paintTerm(a) {
  const t = term, st = t?.state ?? 'none', live = st === 'open', key = JSON.stringify([a.sid, a.name, st, t?.others > 0, a.s]), top = $('#termTop'), box = $('#termActs'); $('#term').hidden = !t; $('#term').classList.toggle('off', !live); $('.keysRow').hidden = !live; $('#termHelp').hidden = !live; if (top.dataset.k === key) return; top.dataset.k = key;
  const word = (kind, w) => { const p = pill(kind); p.lastChild.textContent = w; return p; }, note = (cls, text, name, go, kind = 'btn') => { box.hidden = !text; box.className = 'note ' + cls; box.replaceChildren(el('p', '', text)); if (name) { const b = el('button', kind, name); b.onclick = go; box.append(b); } }, again = () => { if (t.screen) { t.state = 'wait'; paintTerm(a); t.screen.again(); } else { term = null; keepTerm(a); } };
  top.replaceChildren(...({ none:() => [], wait:() => [word('stop', 'Connecting')], open:() => [word('done', 'Connected'), el('p', '', `Your keys go straight to ${a.name}.`)], ended:() => [word('stop', 'Ended')] }[st] ?? (() => [word('fail', 'Not connected')]))());
  if (st === 'none') note('', `${a.name} was started outside Koi, so Koi can’t open its terminal. Use the terminal window it runs in.`);
  else if (live) a.s === 'need' ? note('bad', `${a.name} is waiting for an answer. Answer here with the keyboard, or use the buttons in Chat.`, 'Open Chat', () => setTab('chat', true)) : note('', t.others > 0 ? 'Another window has this terminal open too. Both show the same screen, and both can type.' : '');
  else if (st === 'wait') note('', ''); else if (st === 'ended') note('', `${a.name} has ended. This is its last screen.`);
  else note(st === 'left' ? '' : 'bad', { left:`You left the terminal. ${a.name} is still running.`, full:'Four terminals are already open. Close one, then connect again.', broken:'The terminal couldn’t be loaded. Try again.' }[st] ?? `The connection was lost. ${a.name} is still running, this is only the picture of its last screen.`, st === 'left' ? 'Open again' : 'Connect again', again, 'btn primary');
}
function paintResults(a) {
  const box = $('#pFiles'), n = a.files.length, c = $('#tFiles .count'); c.textContent = $('.resT .count').textContent = n || ''; c.classList.toggle('fresh', a.files.some(f => f.fresh)); const key = a.id + '|' + a.files.map(f => f.id + (f.fresh ? 'n' : '')); if (box.dataset.k === key) return; const same = box.dataset.k?.startsWith(a.id + '|'); box.dataset.k = key;
  const all = [...a.files].reverse(), groups = [['Files', all.filter(f => f.kind !== 'link')], ['Links', all.filter(f => f.kind === 'link')]].filter(g => g[1].length); box.replaceChildren(...groups.flatMap(([t, l]) => [el('h3','',t), ...l.map(fileRow)])); if (!n) box.append(el('p','none',`Nothing here yet. Files and links from ${a.name} will show up here.`)); if (!same) box.scrollTop = 0;
}

/* the way to its tasks, only when its project has some */
function itsTasks() { const g = sel && !selSub && placeOf(sel), b = $('#itsTasks'), no = !has(g); if (b.hidden !== no) b.hidden = no; if (!no) b.title = `${g.name}: ${g.says}`; }
function paintPanel() {
  nameRules(sel); const p = $('.panel'); p.classList.toggle('shut', !sel); document.body.classList.toggle('talking', !!sel); if (!sel) return keepTerm(null); const a = sel, k = selSub; $('.team').hidden = !!k; lessons.paint(a, k, tab === 'chat'); paintPin(a, k); paintTabs(k); keepTerm(a); p.classList.toggle('need', (k ?? a).s === 'need'); paintMini(a);
  $('.watch').hidden = a.managed || !!k || !a.conversation && a.conversation !== undefined || !!a.ask?.there; const why = !a.managed ? k ? 'You can only watch this one.' : '' : a.state === 'unknown' ? 'It’s still starting.' : a.s === 'need' && (k || a.conversation === null || ['trust', 'limit'].includes(a.ask?.kind)) ? k && !asksOf(a, k).length ? `Another question comes first. Go back to ${a.name} to answer it.` : 'Answer its question first, then you can send messages.' : k && !k.canMsg ? (k.stopped ? 'You stopped this one, so it can’t get messages.' : `${k.name} works once, then it’s done.`) : ''; box.paint(a, k, !why && a.managed); $('.via').hidden = !why && !k; $('.via').textContent = why || (k && (k.s === 'rest' ? `${a.name} will ask it to carry on with this.` : `${a.name} passes this on to it.`)) || '';
  $('#back').hidden = !k; $('#again').hidden = !k || !a.managed || k.canMsg; const to = (k ?? a).name; $('#msg').placeholder = !k && a.fixing && a.fixing === a.result?.n ? 'What should change?' : !k && a.managed && a.s === 'need' ? 'For after your answer' : !k && a.kind === 'learn' ? 'Ask your teacher anything' : `Message ${to.length > 17 ? to.slice(0, 16).trimEnd() + '…' : to}`;
  const im = p.querySelector('.ph img'), h = p.querySelector('h2'), path = p.querySelector('.path'), state = p.querySelector('.state'); im.style.background = a.env.tile; paintAsk(a, k); $('#copyCmd').hidden = $('#showTerm').hidden = !!k || !a.managed; $('#showTerm').textContent = pinned(a) ? 'Remove the Terminal tab' : 'Open its terminal'; $('#reopen').hidden = !!k || !a.done; $('#more').hidden = !a.managed && k?.s !== 'rest' && $('#rulesHere').hidden;
  if (k) { // one sub-agent
    itsTasks();
    im.src = pics['none' + k.s]; $('#back').setAttribute('aria-label', `Back to ${a.name}`); h.textContent = k.name; h.title = k.name; path.hidden = $('.ready').hidden = true; if (state.dataset.k !== end(k)) { state.dataset.k = end(k); state.replaceChildren(pill(end(k))); } $('#remove').hidden = k.s !== 'rest'; $('#remove').textContent = 'Hide this sub-agent'; $('#stop').hidden = true; paintLog(k, a); return; }
  im.src = pics[a.hat + a.s]; h.textContent = a.name; h.title = `${a.name}\n${a.folder}`; path.hidden = !a.kind; path.textContent = a.kind ? `${PROJECTS[a.kind].says ?? PROJECTS[a.kind].name}${a.done ? ', done' : PROJECTS[a.kind].says ? '' : ' project'}` : ''; $('.ready').hidden = !a.managed || !a.kind || a.task || a.done || a.state !== 'rest' || !a.steps || a.notYet === a.steps || a.kind === 'learn' && !learned(a); $('.ready p').textContent = a.kind === 'learn' ? 'Are you done with these lessons?' : 'Is this project done?';
  state.dataset.k = ''; state.replaceChildren(el('i', nap.dot(a)), el('span', '', stateWords(a))); $('#stop').hidden = !a.managed || !busy(a) || a.ask?.kind === 'trust'; $('#remove').hidden = !a.managed || busy(a); $('#remove').textContent = 'Remove agent…';
  $('.team').hidden = (!a.managed || a.kind === 'learn') && !a.subs.length; $('#addKid').hidden = !a.managed; itsTasks(); paintKids(a); paintResults(a); paintLog(a, a);
}
/* sub-agents: one line under the tabs, and a list behind it. Every status has a colour, a shape and a word */
const ST = { need:['needs you','<path d="M12 5v8M12 18v.01"/>'], fail:['failed','<path d="M6 6l12 12M18 6L6 18"/>'], work:['working','<circle cx="12" cy="12" r="6" fill="currentColor"/>'], done:['done','<path d="M5 13l4.500 4.500L19 7"/>'], stop:['stopped','<rect x="7" y="7" width="10" height="10" fill="currentColor"/>'] }, ORDER = Object.keys(ST);
const end = k => k.s !== 'rest' ? k.s : k.end === 'failed' ? 'fail' : k.end === 'stopped' || k.stopped ? 'stop' : 'done', doing = (a, k) => ({ need:() => asksOf(a, k)[0]?.text || 'Waiting for your answer', stop:() => k.quiet ? 'No news for an hour' : 'It was stopped', fail:() => k.log.at(-1)?.k === 'bot' ? plain(k.log.at(-1).t) : k.job })[end(k)]?.() ?? k.job;
const pill = (st, n) => { const p = el('span', 'st ' + st), w = ST[st][0]; p.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ST[st][1]}</svg>`; if (n) p.append(el('b', '', n), ' '); p.append(el('span', 'w', n ? n > 1 && st === 'need' ? 'need you' : w : w[0].toUpperCase() + w.slice(1))); return p; };
let kidsOpen = false; const kidRows = new Map();
function paintKids(a) {
  for (const k of arrived(a)) { kidsOpen = true; toast(`${k.name} started.${k.words === 'same' ? ' It got exactly your words.' : ''}`, 'Open it', () => a.subs.includes(k) && select(a, k)); } soon($('.soon'), a, () => sel && paintPanel());
  const l = [...a.subs].sort((x,y) => ORDER.indexOf(end(x)) - ORDER.indexOf(end(y))), n = l.length, fold = $('.fold'), kids = $('.kids'), list = kids.querySelector('ul'), sum = ORDER.map(s => [s, l.filter(k => end(k) === s).length]).filter(x => x[1]), had = document.activeElement, y = kids.scrollTop, key = JSON.stringify([a.sid, sum]);
  if (fold.dataset.k !== key) { fold.dataset.k = key; $('.headW').replaceChildren(...(n ? [`${n} `, el('span', 'subW', `sub-agent${n > 1 ? 's' : ''}:`)] : ['No sub-agents yet'])); $('.sum').replaceChildren(...sum.map(([s, c]) => pill(s, c))); fold.title = sum.map(([s, c]) => `${c} ${ST[s][0]}`).join(', '); fold.disabled = !n; fold.firstElementChild.style.display = n ? '' : 'none'; }
  fold.setAttribute('aria-expanded', kidsOpen && n > 0); list.hidden = !(kidsOpen && n); kids.hidden = list.hidden; $('#addKid').classList.toggle('first', !n);
  for (const [id, r] of kidRows) if (r.a !== a || !l.some(k => k.id === id)) { r.row.remove(); kidRows.delete(id); }
  l.forEach((k, i) => { let r = kidRows.get(k.id);
    if (!r) { const name = el('strong'), l1 = draw('span', 'l1', name), l2 = el('span', 'l2'), im = new Image(), b = draw('button', 'kid', im, draw('span', '', l1, l2)), x = draw('button', 'act kid-off', svg('off')); im.alt = ''; im.style.background = a.env.tile; b.dataset.sub = k.id; x.title = 'Hide'; r = { a, row:draw('li', 'kidRow', b, x), b, x, name, l1, l2, im }; kidRows.set(k.id, r); }
    const st = end(k), text = doing(a, k), was = JSON.stringify([k.name, st, text]); r.b.onclick = () => { select(a, k); $('#back').focus({ preventScroll:true }); }; r.x.onclick = async () => { await removeSub(a, k); if (document.activeElement === document.body) fold.focus({ preventScroll:true }); };
    if (r.was !== was) { r.was = was; r.name.textContent = r.name.title = k.name; r.l2.textContent = r.l2.title = text; r.l1.replaceChildren(r.name, pill(st)); r.im.src = pics['none' + k.s]; r.x.setAttribute('aria-label', `Hide ${k.name}`); r.x.hidden = k.s !== 'rest'; }
    if (list.children[i] !== r.row) list.insertBefore(r.row, list.children[i] ?? null); });
  if (list.contains(had) && document.activeElement !== had) had.focus({ preventScroll:true }); kids.scrollTop = y; tighten();
}
function tighten() { const l = $('.teamLine'), f = $('.fold'); if (f.clientWidth) for (let i = 0; i < 5; i++) { l.dataset.tight = i; if (f.scrollWidth <= f.clientWidth) break; } } // drops words only when the line is too narrow
$('.fold').onclick = () => { kidsOpen = !kidsOpen; paintPanel(); };

/* how wide the panel is, and the small bar it becomes */
const mini = $('.mini'), rem = v => v * parseFloat(getComputedStyle(document.documentElement).fontSize); let wasOn = null, fitted = '';
function paintMini(a) { const q = a.ask, need = a.s === 'need', im = mini.querySelector('img'), small = mini.querySelector('small'); mini.classList.toggle('need', need); im.src = pics[a.hat + a.s]; im.style.background = need ? '' : a.env.tile; mini.querySelector('strong').textContent = a.name; mini.querySelector('.l1 .st')?.remove(); if (need) mini.querySelector('.l1').append(pill('need')); small.textContent = need ? q?.questions?.[0]?.question || q?.text || line(a) : a.state === 'work' && a.doing && !a.testing ? `Working: ${a.doing}` : line(a); mini.setAttribute('aria-label', `${a.name}, ${need ? 'needs you: ' : ''}${small.textContent}. Open the panel`); }
pane = resizable($('#panel'), { edge:'left', key:'koi.panel', label:'Resize the agent panel', buttons:$('.sizes'), min:() => rem(20), normal:() => rem(25),
  max:() => Math.max(rem(25), Math.min(rem(45), innerWidth - rem(1) - rem(28))), // while you drag, the world keeps 28rem or more
  wide:() => innerWidth - rem(2), // everything under the top bar
  onchange });
let boarding = false, plans = null, tasks = null, review = null, finish = null, covered = false; // nobody sees the world, so it rests
function onchange(s) {
  const open = sel && s.size !== 'min', full = !!open && s.phone; mini.hidden = !sel || s.size !== 'min'; covered = !!open && (s.phone || s.size === 'wide'); document.body.classList.toggle('covered', covered); document.body.classList.toggle('talking', !!open && !s.phone); document.body.style.setProperty('--panel', (s.width ?? 400) + 'px'); if (pane && sel) paintTabs(selSub); $('#panel').inert = s.size === 'min'; for (const e of [$('.top'), $('.roster'), $('.dock')]) e.inert = full; document.body.classList.toggle('noRoom', !!open && !s.phone && innerWidth - s.width - rem(1) < rem(38)); if (!pane) return; aim(); tighten();
  const now = [!!sel, s.size, s.width, s.phone].join(); if (s.moving || now === fitted) return; const first = !fitted; fitted = now; if (!first && ready && !user) sel ? focus(selSub ? selSub.bot : sel.bot) : overview(); }
resizable($('#res'), { edge:'left', key:'koi.results', label:'Resize the results', full:'As wide as it can be', min:() => rem(16), normal:() => rem(24), max:() => innerWidth - rem(34), wide:() => innerWidth - rem(34) });
mini.onclick = () => { pane.set('open'); (wasOn?.checkVisibility() ? wasOn : $('#close')).focus({ preventScroll:true }); };
$('#panel').addEventListener('focusin', e => { if (e.target.dataset.to !== 'min') wasOn = e.target.closest('.cards') ? null : e.target; }); // never back on a Yes: the question may be a new one
 $('.sizes [data-to=min]').addEventListener('click', () => mini.focus({ preventScroll:true }));
document.fonts?.ready.then(tighten);
/* the agent that was open comes back after a reload, in this tab only */
const lastOpen = () => { try { return sessionStorage.getItem('koi.open'); } catch { return null; } }, keepOpen = () => { try { sel ? sessionStorage.setItem('koi.open', sel.sid) : sessionStorage.removeItem('koi.open'); } catch { /* private window */ } };
/* you say when a project is done: its building is finished at once, and the agent still takes messages */
async function setDone(a, on) { a.done = on; a.saving = true; if (on) a.cheer = 1; if (sel === a) paintPanel(); try { await call('POST', `/agents/${a.sid}/done`, { done:on }); if (on) toast(`${a.name} is done. You can still send messages.`, 'Undo', () => setDone(a, false)); } catch (e) { a.done = !on; toast(e.message); } a.saving = false; if (sel === a) paintPanel(); }
$('#doneYes').onclick = () => setDone(sel, true); $('#doneNo').onclick = () => { sel.notYet = sel.steps; paintPanel(); $('#msg').focus({ preventScroll:true }); };
const sleeper = nap.sleepCard({ call, toast, after:a => { if (sel === a) paintPanel(); tasks?.draw(); } }), reply = replies({ call, paint:() => { if (sel) paintPanel(); }, terminal:() => $('#tTerm').click() });
const quiz = quizCard($('.quiz'), (q, said, clear) => reply.send(sel, q, said ? { yes:true, answers:said } : { yes:false }, clear));
function paintQuiz(a, k = selSub) { const now = asking(a, k); now?.kind === 'question' && !now.there && !reply.out(a, now) ? quiz.paint(a.sid + now.id, now) : quiz.hide(); }
const card = askCard($('.ask'), { copyCode, terminal:() => $('#tTerm').click(), copy:() => $('#copyCmd').click(), bigger:() => pane.set('wide'), goHere:() => $('#goOnBtn').click(), again:() => askAll(), send:(q, body, clear) => reply.send(sel, q, body, clear) });
/* the questions that show here: a sub-agent's own ones in its own view, and the first one that has no answer yet */
const asksOf = (a, k) => a.asks.filter(q => !k || q.sub === k.id), asking = (a, k = selSub) => { const l = asksOf(a, k); return l.find(q => !reply.out(a, q)) ?? l[0]; };
function paintAsk(a, k = selSub) { sleeper.paint(k ? null : a); const q = asking(a, k), l = asksOf(a, k), from = q?.sub && a.subs.find(x => x.id === q.sub), out = !!q && reply.out(a, q); reply.paint(a, out ? null : q); paintQuiz(a, k); if (!q || out || q.kind === 'question' && !q.there || q.kind === 'limit') return card.hide(); card.paint(a.sid + q.id, q, { own:a.managed, from:!k && from?.name, at:l.indexOf(q) + 1, of:l.length, sent:false }); }
const addKid = (a, task) => askSub({ a, task, face:pics.nonework, go:b => call('POST', `/agents/${a.sid}/subs`, b), after:paintPanel });
/* an agent that plans a new project shows in the planning window. real: its chat, all the same */
function select(a, sub = null, show = true, real = false) { if (a?.draft && !real && show && plans) return plans.show(a.draft); if (a?.rules && !real && show) return openRules({ folder:a.rules }); if (a !== sel) { tab = 'chat'; sel?.files.forEach(f => { f.fresh = false; }); } if (a !== sel || sub !== selSub) leaveTalk(); sel = a; selSub = sub; mark = null; if (a !== atHome) atHome = null; keepOpen(); if (a && boarding) tasks.find(a); paintList(); paintPanel(); if (a && show && pane.size === 'min') pane.set('open'); else pane.redraw(); if (a) focus(sub ? sub.bot : a.bot); else { user = false; overview(); } }
$('#close').onclick = () => { const id = sel?.sid; select(null); $(`.row[data-id="${id}"]`)?.focus({ preventScroll:true }); }; addEventListener('keydown', e => { if (e.key !== 'Escape' || document.querySelector(':popover-open:not(#tip),dialog[open]')) return; selSub && !mark && pane.size !== 'min' ? $('#back').click() : back(); });
$('#back').onclick = () => { const id = selSub.id; select(sel); const b = $(`[data-sub="${id}"]`); (b?.checkVisibility() ? b : $('.fold')).focus({ preventScroll:true }); };
$('#itsTasks').onclick = () => toBoard(placeOf(sel)?.key); $('#again').onclick = () => { const k = selSub; select(sel); addKid(sel, k.asked ?? k.log.find(e => e.k === 'lead')?.t ?? k.name); };
$('#addKid').onclick = () => addKid(sel);
$('#home').onclick = () => { user = false; showOnly(null); if (mark) pick(mark); if (sel) select(null); else overview(); };
$('#showTerm').onclick = () => { if (!pinned(sel)) return $('#tTerm').click(); pin(sel, false); setTab(tab === 'term' ? 'chat' : tab); }; $('#copyCmd').onclick = () => navigator.clipboard.writeText(sel.attach).then(() => toast('Command copied. Paste it in a terminal.'), () => toast(`Couldn’t copy it. Type: ${sel?.attach}`));
/* what you sent */
const deliver = (a, k, t, pics) => mail.send(a, k, t, pics);
const lessons = lesson({ bar:$('.lesson'), helps:$('.helps'), send:(a, t) => deliver(a, null, t), ready:a => a.managed && a.state === 'rest' && !a.ask && !a.asleep });
function giveBack(a, text, pics = []) { const m = $('#msg'); if (sel === a) { if (text) { m.value = both(text, m.value); keepDraft(); } } else if (text) { drafts.set(a.sid, [both(text, drafts.get(a.sid)?.[0]), 0, 0]); saveDrafts(); } if (pics.length) a.pics = [...pics, ...(a.pics ?? [])].slice(0, 5); paintPanel(); m.focus({ preventScroll:true }); }
const box = sayBox({ call, toast, both, now:() => ({ a:sel, k:selSub }), deliver:(a, k, t, pics) => { if (tab !== 'chat') setTab('chat'); return deliver(a, k, t, pics); }, took:(a, r) => giveBack(a, r.draft, mail.give(a, r.pictures ?? [])), keep:keepDraft, draw:() => paintPanel(), stopSub });
$('#msg').addEventListener('keydown', e => { if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return; e.preventDefault(); $('.say').requestSubmit(); });
const ros = $('.roster'), showBtn = $('#showList'), wide = () => innerWidth > 960 && !document.body.classList.contains('noRoom'), listOpen = () => wide() ? !ros.classList.contains('closed') : ros.classList.contains('open'), sync = () => { const no = !agents.length || listOpen(); if (showBtn.hidden !== no) showBtn.hidden = no; }, showList = on => { ros.classList.toggle(wide() ? 'closed' : 'open', wide() ? !on : on); sync(); aim(); if (!sel && !user) overview(); (on ? $('.hideList') : showBtn).focus({ preventScroll:true }); }, topMenu = $('#topMenu');
showBtn.onclick = () => showList(true); $('.hideList').onclick = () => showList(false); new MutationObserver(sync).observe(document.body, { attributeFilter:['class'] }); addEventListener('resize', sync);
/* on a phone the top bar has no room for everything. The menu closes before its button does something, so a window that opens gives the focus back to what you can see */
topMenu.addEventListener('toggle', e => { if (e.newState !== 'open') return; const r = $('#topMore').getBoundingClientRect(); topMenu.style.top = `${r.bottom + 10}px`; topMenu.style.left = `${Math.max(8, Math.min(innerWidth - topMenu.offsetWidth - 8, r.right - topMenu.offsetWidth))}px`; [...topMenu.querySelectorAll('button')].find(b => b.checkVisibility()).focus(); }); $('#findRow').onclick = () => $('#findBtn').click(); $('#bellRow').onclick = () => bell.open(); $('#helpRow').onclick = () => welcome.open('help'); $('#helpBtn').onclick = () => welcome.open('help'); topMenu.addEventListener('click', e => { if (e.target.closest('button')) topMenu.hidePopover(); }, true); topMenu.addEventListener('keydown', menuKeys);
/* stop and remove: a busy agent has to be stopped first */
let toastT; function toast(text, label, act) { const t = $('.toast'); t.replaceChildren(el('span','',text)); if (label) { const b = el('button','',label); b.onclick = () => { t.hidden = true; act(); }; t.append(b); } t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, 7000); }
async function stop(a) { a.stopping = true; toast(`Stopping ${a.name}…`); try { const { draft } = await call('POST', `/agents/${a.sid}/stop`); if (draft) { const m = $('#msg'); if (sel === a && !selSub) { m.value = both(draft, m.value); keepDraft(); } else { const v = both(draft, drafts.get(a.sid)?.[0]); drafts.set(a.sid, [v, v.length, v.length]); saveDrafts(); } } } catch (e) { a.stopping = false; toast(e.message); } }
async function stopSub(a, k) { k.stopping = true; try { await call('POST', `/agents/${a.sid}/subs/${k.id}/stop`); toast(`Asked ${a.name} to stop ${k.name}.`); } catch (e) { k.stopping = false; toast(e.message); } }
/* leaves at once, but the helper only hears about it after the time to undo is over */
function leave(a, { tasks = [], project = null, only } = {}) { // only: when these are all its tasks
  const l = { data:a.data }, id = a.sid, seen = l.seen = store.hide([...tasks, ...(project ? [project] : [])]), back = text => { if (leaving.get(id) !== l) return; clearTimeout(l.timer); seen(); leaving.delete(id); apply(l.data); settle(); if (text) toast(text); };
  l.go = async more => { l.sent = true; try { await call('POST', `/agents/${id}/remove`, { tasks, project, ...(only && { only }) }, more); l.timer = setTimeout(back, 10000); } catch (e) { back(e.message); } }; l.timer = setTimeout(l.go, 7000); leaving.set(id, l); removeAgent(a); return () => { if (!l.sent) back(); };
}
/* a project and the agents that have nothing else leave together, with one time to undo. The helper looks again who may go, so one that got new work meanwhile comes back */
function removeProject(p, list) {
  const held = new Map(list.map(a => [a.sid, { data:a.data, go:more => go(more) }])), seen = store.hide([p.id]); let sent = false, timer;
  const home = ids => { for (const id of ids) { const l = held.get(id); if (leaving.get(id) === l) { leaving.delete(id); apply(l.data); } } settle(); }, back = text => { clearTimeout(timer); seen(); home([...held.keys()]); if (text) toast(text); };
  async function go(more) {
    if (sent) return; sent = true; clearTimeout(timer); held.forEach(l => { l.sent = true; }); const ids = [...held.keys()];
    try { const { removed = ids } = await call('POST', `/projects/${p.id}/forget`, { agents:ids }, more), stay = ids.filter(i => !removed.includes(i) && leaving.has(i)); store.projectGone(p.id); home(stay); if (stay.length) toast(`${new Intl.ListFormat('en').format(stay.map(i => held.get(i).data.name))} ${stay.length === 1 ? 'stays. It has' : 'stay. They have'} something else to do.`); setTimeout(() => home(removed), 10000); } catch (e) { back(e.message); }
  }
  held.forEach((l, id) => leaving.set(id, l)); list.forEach(removeAgent); timer = setTimeout(go, 7000); shape = true; settle(); toast(`${p.name} and ${list.length === 1 ? list[0].name : `${list.length} agents`} removed.`, 'Undo', () => { if (!sent) back(); });
}
/* the tasks this agent has or had. They go when it goes */
const tasksOf = a => (store.projects ?? []).filter(p => !p.archived && !p.trouble).flatMap(p => p.tasks.filter(t => isBy(a, t.agent)));
const titles = l => l.length < 4 ? new Intl.ListFormat('en').format(l.map(t => `“${t.title}”`)) : `“${l[0].title}”, “${l[1].title}” and ${l.length - 2} more`;
function remove(a) { if (!agents.includes(a)) return; if (busy(a)) return toast(`${a.name} is still working. Stop it before you remove it.`, 'Stop it', () => stop(a));
  const own = tasksOf(a), g = placesOf(store.projects, agents).find(g => g.agents.includes(a)), p = g?.project && !g.project.trouble && g.agents.length === 1 ? g.project : null, rest = p ? p.tasks.filter(t => !own.includes(t)) : [], tick = el('input'), also = el('label', 'alsoTasks'); tick.type = 'checkbox'; also.append(tick, el('span', '', `Also remove the ${rest.length === 1 ? 'other task' : `${rest.length} other tasks`} of ${p?.name}`));
  const n = a.changed?.files || 0, l = goes(['The robot and its island.', own.length && `Its ${own.length === 1 ? 'task' : `${own.length} tasks:`} ${titles(own)}.`, p && !rest.length && `${p.name} in your list of projects.`], [`All files in ${a.folder}.`, n && `Its ${count(n, 'changed file')} that ${n === 1 ? 'isn’t' : 'aren’t'} in your project yet. You find ${n === 1 ? 'it' : 'them'} in Tasks, under “Agents’ copies”.`, (a.conversation || a.log.some(e => e.k === 'you')) && 'The chat. You can open it again in New agent, under “Old conversations”.']);
  sheet({ title:`Remove the agent “${a.name}”?`, parts:rest.length ? [l, also] : [l], no:['Keep it'], yes:[own.length ? `Remove agent and ${own.length === 1 ? 'task' : 'tasks'}` : 'Remove the agent', async () => { const all = p && (!rest.length || tick.checked), go = { tasks:[...own, ...(all ? rest : [])].map(t => t.id), project:all && p.tasks.length ? p.id : null }; setTimeout(() => removeAll([a], () => go)); }] }); }
function removeAll(list, what = a => ({ tasks:tasksOf(a).map(t => t.id) })) { const l = list.filter(a => agents.includes(a) && !busy(a)), go = l.map(what), undo = l.map((a, i) => leave(a, go[i])), n = go.reduce((n, g) => n + g.tasks.length, 0), who = l.length === 1 ? l[0].name : `${l.length} agents`; if (!l.length) return; shape = true; settle(); toast(!n ? `${who} removed.` : go[0].project ? `${who}, its project and ${count(n, 'task')} removed.` : `${who} and ${l.length > 1 ? 'their' : 'its'} ${n === 1 ? 'task' : `${n} tasks`} removed.`, 'Undo', () => undo.forEach(f => f())); }
addEventListener('pagehide', () => leaving.forEach(l => { if (!l.sent) { clearTimeout(l.timer); l.go({ keepalive:true }); } }));
async function removeSub(a, k) { const at = a.subs.indexOf(k); if (at < 0) return; try { await call('POST', `/agents/${a.sid}/subs/${k.id}/remove`); } catch (e) { return toast(e.message); } if (!a.subs.includes(k)) return; if (selSub === k) leaveSub(a, ''); drop(k.bot); a.subs.splice(a.subs.indexOf(k), 1); shape = true; settle(); toast(`${k.name} is hidden. It comes back when it gets new work.`); }
$('#stop').onclick = () => stop(sel); $('#remove').onclick = () => { menu.hidePopover(); selSub ? removeSub(sel, selSub) : remove(sel); };
/* an agent from another window goes on here, once it is closed there. Never in two programs at the same time */
const goOn = $('#goOn'); let asked = null; goOn.querySelector('button').onclick = () => goOn.close(); goOn.onclose = () => { if (!goOn.open) asked = null; /* the news comes late, and it can be open again by then */ };
async function carryOn(id) { if (asked !== id) return; const p = goOn.querySelector('p'), w = goOn.querySelector('.wait'); try { const r = await call('POST', `/agents/${id}/continue`); if (asked !== id) return; goOn.close(); arrive(r.id); } catch (e) { if (asked !== id) return; p.textContent = e.message; const here = e.agent && e.agent !== id; w.hidden = !e.open || here; /* without here it is this one, still open in its window */ if (here) { goOn.close(); arrive(e.agent); } else if (e.open) setTimeout(carryOn, 2000, id); } }
$('#goOnBtn').onclick = () => { asked = sel.sid; goOn.querySelector('p').textContent = 'One moment…'; goOn.querySelector('.wait').hidden = true; goOn.showModal(); carryOn(asked); };
const arrive = id => { const a = agents.find(x => x.sid === id); if (a) land(a); else wanted = id; };
/* rare things */
const menu = $('#moreMenu'), more = $('#more'); more.onclick = () => { if (menu.matches(':popover-open')) return menu.hidePopover(); more.focus({ preventScroll:true }); menu.showPopover({ source:more }); const r = more.getBoundingClientRect(); menu.style.top = r.bottom + 6 + 'px'; menu.style.left = Math.max(8, Math.min(innerWidth - menu.offsetWidth - 8, r.right - menu.offsetWidth)) + 'px'; more.setAttribute('aria-expanded', true); [...menu.children].find(b => !b.hidden)?.focus({ preventScroll:true }); };
menu.addEventListener('toggle', e => { if (e.newState === 'closed') { more.setAttribute('aria-expanded', false); if (document.activeElement === document.body || menu.contains(document.activeElement)) more.focus({ preventScroll:true }); } }); menu.addEventListener('click', () => menu.hidePopover());
menu.addEventListener('keydown', e => { const l = [...menu.children].filter(b => !b.hidden), i = l.indexOf(document.activeElement), to = { ArrowDown:i + 1, ArrowUp:i - 1, Home:0, End:-1 }[e.key]; if (to === undefined) return; e.preventDefault(); l.at(to % l.length).focus(); });
$('#reopen').onclick = () => setDone(sel, false); tips();
/* everything Ctrl+K can do */
search(() => { const act = (icon, name, go, keys) => { const pic = el('span','ico'); pic.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${icon}"/></svg>`; return { name, go, pic, keys }; }, a = sel, full = pane.size === 'wide', sky = memory.sky !== false; return [
  ...KINDS.flatMap(s => agents.filter(x => seenAs(x) === s)).map(x => { const pic = img(x.hat, x.s); pic.style.background = x.env.tile; return { name:x.name, about:x.s === 'rest' || x.testing || x.state === 'unknown' ? line(x) : `${WORDS[x.state]}. ${line(x)}`, more:x.folder, pic, go:() => select(x) }; }),
  act('M12 5v14M5 12h14', 'New agent', () => form.open()), boarding ? act('M3 12c0-2 4-3.500 9-3.500s9 1.500 9 3.500-4 3.500-9 3.500S3 14 3 12M6 15l6 6 6-6', 'Show the islands', islands) : act('M4 5h4.500v14H4zM10.500 5H15v9h-4.500zM17 5h3.500v11H17z', 'Open Tasks', () => toBoard(null, true)), act('M8 4v9M8 13a3 3 0 1 0 0 6a3 3 0 0 0 0-6M17 4a2.500 2.500 0 1 0 0 5a2.500 2.500 0 0 0 0-5M17 9c0 4-4 4-7 5', 'Copy a project from a Git address', () => form.open(1)), ...(a ? [act('M5 6h14v10H9l-4 4z', `Write to ${a.name}`, () => { setTab('chat'); $('#msg').focus({ preventScroll:true }); }), ...(a.managed ? [act('M4 5h16v14H4zM7 9l3 3-3 3M12 15h5', `Open the terminal of ${a.name}`, () => $('#tTerm').click())] : []), act('M6 3h8l4 4v14H6z', `Results of ${a.name}`, () => setTab('files', true)), act('M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7', full ? 'Normal size' : 'Full page', () => pane.set(full ? 'normal' : 'wide'))] : []),
  ...(window.app.openRules ? [act('M5 4h11l3 3v13H5zM9 9h6M9 13h6M9 17h3', 'Rules for all projects', () => window.app.openRules()), ...(a && $('#rulesBtn').ariaLabel !== 'Rules for all projects' ? [act('M5 4h11l3 3v13H5zM9 9h6M9 13h6M9 17h3', $('#rulesBtn').ariaLabel, () => window.app.openRules(a))] : [])] : []),
  ...(ring.on ? [act('M12 3.500a8.500 8.500 0 1 0 8.500 8.500M12 7.500V12l3 2', 'Claude usage', () => ring.open())] : []), ...agents.filter(x => x.asleep && x.managed).map(x => x.asleep.wakes ? act('M19.500 14.500A8.500 8.500 0 1 1 10 4a7 7 0 0 0 9.500 10.500z', `Don’t continue ${x.name}`, () => sleeper.ask(x, 'stay')) : act('M19.500 14.500A8.500 8.500 0 1 1 10 4a7 7 0 0 0 9.500 10.500z', `Wake up ${x.name} at the reset`, () => sleeper.ask(x, 'wake'))),
  act(BELL, 'Alerts', () => bell.open()), act('M12 3.500a8.500 8.500 0 1 0 0 17a8.500 8.500 0 0 0 0-17M9.600 9.600a2.500 2.500 0 1 1 3.500 2.300c-.7.300-1.100.8-1.100 1.600M12 16.600h.01', 'Help and about Koi', () => welcome.open('help')), act('M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z', MODE(document.body.dataset.look === 'night'), dayOrNight), act('M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5', 'All islands', () => $('#home').click()), ...Object.entries(LOOKS).filter(([k]) => k !== 'night' && k !== document.body.dataset.look).map(([k, t]) => act('M12 4a8 8 0 1 0 0 16a8 8 0 0 0 0-16M12 4v16', `Look: ${t}`, () => wear(k))), act('M3 12c3-5 9-6 13-1l4-3.500v9L16 13c-4 5-10 4-13-1z', sky ? 'Hide the flying fish' : 'Show the flying fish', () => fish(!sky))]; }, $('#findBtn'));
$('#rulesHere').onclick = () => window.app.openRules?.(sel); matchMedia('(max-width:44rem)').addEventListener('change', paintPanel);

/* looks */
const MODE = dark => dark ? 'Light mode' : 'Dark mode', evening = matchMedia('(prefers-color-scheme:dark)'), LOOKS = { clay:'Clay', sketch:'Sketch', night:'Dark mode' }; /* the same words and the same moon as the button at the top */
const MOON = '#dcebf7'; function look(k) { const dark = k === 'night'; document.body.dataset.look = k; document.documentElement.dataset.theme = dark ? 'dark' : 'light'; $('#modeBtn').setAttribute('aria-label', MODE(dark)); $('#modeRow strong').textContent = MODE(dark); M.setLook(scene, k); extra?.night(k === 'night'); const n = k === 'night', s = k === 'sketch'; /* moonlight: nearly white, so every island keeps its own colours */ hemi.color.set(n ? MOON : C.white); hemi.groundColor.set(n ? C.deep : s ? C.white : C.glacier); hemi.intensity = n ? .85 : s ? 1.5 : 1.45; garden.light.intensity = n ? 6 : 0; sun.color.set(n ? MOON : C.white); sun.intensity = n ? 1.15 : s ? 2.1 : 1.85; fill.intensity = n ? .4 : s ? 0 : .45; halos.forEach(h => { h.opacity = n ? .5 : 0; h.visible = n; }); hWarm.opacity = n ? .16 : 0; hOrange.visible = k !== 'sketch'; if (!n) hOrange.opacity = .0; selRing.material.color.set(n ? C.glacier : C.deep); agents.forEach(a => [a.bot, ...a.subs.map(s => s.bot)].forEach(b => b.z.forEach(z => z.material.color.set(n ? C.glacier : C.deep)))); $('#lookBtn span').textContent = `Look: ${LOOKS[k]}`; }
const wear = k => { const was = document.body.dataset.look; memory.day = k !== 'night' ? k : was !== 'night' ? was : memory.day; look(k); memory.look = k; remember(); }, dayOrNight = () => wear(document.body.dataset.look !== 'night' ? 'night' : LOOKS[memory.day] ? memory.day : 'clay'), leaves = on => { memory.leaves = on; remember(); $('#nature').hidden = !on; }, flying = on => skyKoi.forEach(k => { k.visible = on; }), fish = on => { memory.sky = on; remember(); flying(on); };
$('#lookBtn').onclick = e => { const on = memory.sky !== false; choices(e.currentTarget, [...Object.entries(LOOKS).map(([k, t]) => ({ name:t, on:document.body.dataset.look === k, go:() => wear(k), icon:$(k === 'night' ? '#modeBtn .moon' : '#modeBtn .sun'), about:{ clay:'Light, with soft shapes.', sketch:'Light, like a drawing.', night:'The same as the moon button.' }[k] })), { name:'Flying fish', about:'Around the islands. The two in the pond stay.', tick:true, on, go:() => fish(!on) }, { name:'Leaves and wind', about:'A little nature in the air.', tick:true, on:memory.leaves !== false, go:() => leaves(memory.leaves === false) }], 'How the islands look'); }; flying(memory.sky !== false);
/* dark mode is the look Night. Until you choose, Koi does what your computer does */
$('#modeBtn').onclick = $('#modeRow').onclick = dayOrNight; evening.addEventListener('change', () => { if (!LOOKS[memory.look]) look(evening.matches ? 'night' : 'clay'); }); addEventListener('storage', e => { if (e.key !== 'koi' || !e.newValue) return; let n; try { n = JSON.parse(e.newValue); } catch { return; } /* chosen in another tab */ for (const k of ['look','day','leaves','sky']) memory[k] = n[k]; if (LOOKS[n.look] && n.look !== document.body.dataset.look) look(n.look); $('#nature').hidden = n.leaves === false; flying(n.sky !== false); }); $('#nature').innerHTML = nature(5, 2); $('#nature').hidden = memory.leaves === false;

setInterval(() => { if (sel && !document.hidden) paintPanel(); }, 30000);

/* ================= animation ================= */
const damp = (a, b, k, dt) => a + (b-a)*(1 - Math.exp(-k*dt)); let clock = 0;
function pose(b, dt) {
  const m = b.path && b.path.go >= 0 ? 'walk' : b.path ? (b.s === 'rest' ? 'work' : 'rest') : b.s, t = b.still ? b.t : (b.t += dt), k = 1 - Math.exp(-12*dt), set = (o, ax, val) => { o.rotation[ax] += (val - o.rotation[ax])*k; }; const live = !calm.matches && !paused;
  const rest = m === 'rest'; b.shut.visible = rest; b.eyes.visible = !rest; const T = live ? t : 0; let bob = 0;
  if (m === 'work' && b.hammer) { const q = (T*1.5) % 1, hit = q < .7 ? -1.1 - q*1.7 : -2.29 + (q - .7)*3.97; bob = q > .9 ? .02 : 0; set(b.aL,'x', live ? hit : -1.6); set(b.aR,'x',-.55); set(b.aR,'z',.3); set(b.aL,'z',.1); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',.06); set(b.headG,'y',Math.sin(T*.5)*.12); set(b.headG,'z',0); set(b.top,'x', q > .7 ? .12 : 0); }
  else if (m === 'work') { bob = Math.sin(T*3)*.015; set(b.aL,'x',-1.15 + Math.sin(T*17)*.16); set(b.aR,'x',-1.15 + Math.cos(T*17)*.16); set(b.aL,'z',.22); set(b.aR,'z',-.22); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',.1); set(b.headG,'y',Math.sin(T*.6)*.16); set(b.headG,'z',0); set(b.top,'x',0); }
  else if (rest) bob = homeOf(b).garden.pose(b, set, T);
  else if (m === 'need') { bob = Math.abs(Math.sin(T*4.5))*.12; set(b.aL,'x',0); set(b.aR,'x',0); set(b.aL,'z',-.3); set(b.aR,'z',2.55 + Math.sin(T*9)*.35); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',-.08); set(b.headG,'y',0); set(b.headG,'z',Math.sin(T*4.5)*.08); set(b.top,'x',0); }
  else { const s = Math.sin(T*11); bob = Math.abs(s)*.05; b.L.rotation.x = s*.7; b.R.rotation.x = -s*.7; b.aL.rotation.x = -s*.6; b.aR.rotation.x = s*.6; set(b.aL,'z',-.12); set(b.aR,'z',.12); set(b.headG,'x',0); set(b.headG,'y',0); set(b.headG,'z',s*.04); set(b.top,'x',.06); }
  if (!rest) set(b.g,'x',0); b.top.position.y = bob; if (m === 'need') { b.L.position.y = b.R.position.y = .31 + bob; } else b.L.position.y = b.R.position.y = .31; b.eyes.scale.y = live && (T % 4.3) > 4.18 ? .12 : 1; b.eyes.position.y = b.eyes.scale.y < 1 ? 1.0 : 0;
  const z = rest && live; b.z.forEach((s,i) => { s.visible = rest; const q = z ? ((T*.38 + i*.5) % 1) : .4 + i*.3; const lie = b.g.rotation.x, back = Math.sin(lie)*1.1*b.scale; s.position.copy(b.g.position).add(v.set((.55 + q*.4)*b.scale + Math.sin(b.g.rotation.y)*back, (.35 + 1.1*Math.cos(lie) + q*.8)*b.scale + .1, Math.cos(b.g.rotation.y)*back)); s.scale.setScalar((.22 + q*.26)*b.scale); s.material.opacity = Math.sin(q*Math.PI); });
}
function step(b, dt) { const p = b.path; if (p) { p.go += dt*(p.go < 0 ? 1 : p.v); if (p.go >= p.total) { b.path = null; b.g.position.set(...spot(b)); b.mode = b.s; b.face = facing(b); } else if (p.go >= 0) { let i = 1; while (i < p.cum.length-1 && p.cum[i] < p.go) i++; const A = p.pts[i-1], B = p.pts[i], f = (p.go - p.cum[i-1])/Math.max(1e-6, p.cum[i]-p.cum[i-1]); b.g.position.lerpVectors(A, B, f); if (Math.hypot(B.x-A.x,B.z-A.z) > .02) b.face = Math.atan2(B.x-A.x, B.z-A.z); } }
  else if (b.slide) { v.set(...b.slide); b.g.position.lerp(v, 1 - Math.exp(-7*dt)); if (b.g.position.distanceTo(v) < .01) { b.g.position.copy(v); b.slide = null; } }
  const d = Math.atan2(Math.sin(b.face - b.g.rotation.y), Math.cos(b.face - b.g.rotation.y)); b.g.rotation.y += d*(1 - Math.exp(-10*dt)); pose(b, dt); }
function span(a, e) { // stretch a bridge between two islands
  const up = a.up ? a.up.pos : hub.pos, ur = a.up ? a.up.r : hub.r, dir = v.subVectors(up, a.pos), full = Math.hypot(dir.x, dir.z), nx = dir.x/full, nz = dir.z/full; const L = Math.max(.2, full - ur - a.r + .5); a.bridge.position.set(a.pos.x + nx*(a.r-.25), a.pos.y, a.pos.z + nz*(a.r-.25)); a.bridge.rotation.set(-Math.atan2(dir.y, L), Math.atan2(nx, nz), 0, 'YXZ'); a.bridge.scale.set(1, 1, L*Math.max(.001, e));
}
let quality = 2, slow = 0, frames = 0;
function tick(dt) {
  clock += dt; const live = !calm.matches && !paused;
  for (const a of agents) { a.pos.lerp(a.to, 1 - Math.exp(-7*dt)); a.pop = Math.min(1, a.pop + dt*2.2); const e = 1 - (1-a.pop)**3, s = Math.max(.001, e + Math.sin(a.pop*Math.PI)*.08), gone = out(a); a.seen = calm.matches ? +!gone : damp(a.seen ?? 1, +!gone, 9, dt); if (Math.abs(a.seen - !gone) < .01) a.seen = +!gone; const there = a.seen > 0; a.g.position.copy(a.pos); a.g.scale.setScalar(Math.max(.001, s*a.seen)); a.g.visible = a.bot.g.visible = there; for (const x of a.subs) x.bot.g.visible = there; a.bridge.visible = there && !(a.up && a.up.seen === 0);
    span(a, e*a.seen); shelfStep(a, dt); siteStep(a, dt);
    const need = a.s === 'need'; a.bang.visible = a.beam.visible = need; if (need) { a.bang.position.y = 2.55 + (live ? Math.abs(Math.sin(clock*3))*.25 : 0); a.bang.rotation.y = live ? Math.sin(clock*1.6)*.5 : 0; const q = live ? (clock*.6) % 1 : 0; a.beam.scale.set(1 + q*.16, 1 + q*.16, 1); a.beam.material.opacity = 1 - q; }
    step(a.bot, dt); if (a.bot.fall) fall(a, dt); a.bot.g.scale.setScalar(Math.max(.001, e*a.seen)*a.bot.scale); for (const x of a.subs) step(x.bot, dt); if (!there) for (const b of [a.bot, ...a.subs.map(x => x.bot)]) for (const z of b.z) z.visible = false; }
  if (extra) { extra.step(dt, live ? clock : 0, live); span(extra, 1); }
  const h = [sel, mark, lit, hover].find(x => x && !out(x)); selRing.visible = !!h; if (h) { selRing.position.set(h.pos.x, h.pos.y + .03, h.pos.z); selRing.scale.set(h.r-.2, h.r-.2, 1); selRing.material.opacity = sel === h ? 1 : .45; }
  if (live) { sky.children.forEach((c,i) => { const b = c.userData.base; c.position.set(b[0] + Math.sin(clock*.05 + i)*3, b[1] + Math.sin(clock*.3 + i)*.25, b[2]); }); } else sky.children.forEach(c => c.position.set(...c.userData.base));
  for (const h of hubs) { if (h.k) { h.pos.lerp(h.to, 1 - Math.exp(-7*dt)); h.pop = Math.min(1, h.pop + dt*2.2); const e = Math.max(.001, 1 - (1-h.pop)**3); h.g.position.copy(h.pos); h.g.scale.setScalar(e); span(h, e); } h.garden.step(dt, live ? clock : 0, live, h.agents); }
  skyKoi.forEach((k,i) => { const t = (live ? clock : 0)*.045*(i%2 ? -1 : 1) + i*1.7, R = bound.r*(.95 + i*.12) + 3; k.position.set(bound.c.x + Math.sin(t)*R, -3.2 - i*.9 + (live ? Math.sin(clock*.5 + i)*.4 : 0), bound.c.z + Math.cos(t)*R); k.rotation.y = t + (i%2 ? -1 : 1)*Math.PI/2; M.swim(k, live ? clock*2.6 + i : i); });
  for (let i = ghosts.length; i--;) { const h = ghosts[i]; h.k -= dt*3; if (h.k <= 0) { h.g.removeFromParent(); ghosts.splice(i,1); } else h.g.scale.setScalar(h.k); }
  if (goal.follow && sel && !user && !grip) { const b = selSub ? selSub.bot : sel.bot; const isle1 = !selSub && (atHome === sel || b.s !== 'rest' && !b.path); goal.t.copy(isle1 ? sel.pos : b.g.position); if (isle1 && sel.nook) { goal.t.x += Math.sin(sel.nook.t)*1.7; goal.t.z += Math.cos(sel.nook.t)*1.7; } goal.t.y += selSub ? .4 : .6; goal.on = true; }
  gliding = false; if (goal.on && !grip) { const dir = v.subVectors(cam.position, ctl.target), d = dir.length(); ctl.target.lerp(goal.t, 1 - Math.exp(-4.2*dt)); gliding = ctl.target.distanceTo(goal.t) > .03 || Math.abs(d - goal.d) > .05; cam.position.copy(ctl.target).addScaledVector(dir.normalize(), damp(d, goal.d, 4.2, dt)); if (!goal.follow && ctl.target.distanceTo(goal.t) < .01 && Math.abs(d - goal.d) < .02) goal.on = false; }
  shift.x = damp(shift.x, shift.gx, 5, dt); shift.y = damp(shift.y, shift.gy, 5, dt); cam.setViewOffset(innerWidth, innerHeight, shift.x, shift.y, innerWidth, innerHeight); if (stride(dt)) gliding = true; if (user) fence(); ctl.update(); tags();
}
const homeBtn = $('#home');
function tags() { // names go with their islands, or with a robot that is away from it, and step aside when they would cover something
  const F = free(), low = innerHeight - (boarding ? F.B : 0), dir = w.subVectors(cam.position, ctl.target).setY(0).normalize(), used = [], K = innerHeight/2/Math.tan(cam.fov*Math.PI/360), heads = [], head = (a, up, r) => { v.y += up; const d = v.distanceTo(cam.position); v.project(cam); heads.push([(v.x+1)/2*innerWidth, (1-v.y)/2*innerHeight, a, r*K/d]); }, rank = a => a === mark ? 0 : a === sel ? 1 : a.s === 'need' ? 2 : a === hover || a === lit ? 3 : a.s === 'work' ? 4 : 5;
  const shown = agents.filter(a => !out(a)); if (only) for (const a of agents) if (out(a)) a.tag.style.visibility = a.ftag.style.visibility = 'hidden';
  for (const a of shown) { v.copy(a.bot.g.position); head(a, 1.25, .55); } if (extra) { v.copy(extra.pos); head(null, 2.1, 1.5); } for (const a of shown) if (a.shelf) { a.shelf.userData.top.getWorldPosition(v); head(null, .35, .5); }
  const zoomed = ready && agents.length > 0 && (!!only || !!sel || user || !goal.on && !noteOpen && cam.position.distanceTo(ctl.target) < whole*.93); if (homeBtn.hidden === zoomed) homeBtn.hidden = !zoomed;
  for (const a of [...shown].sort((x,y) => rank(x)-rank(y) || x.id-y.id)) {
    const away = (a.s === 'rest' || !!a.bot.path) && !(a === atHome && (a === mark || a === sel)), main = a === sel || a === hover || a === mark || a === lit || a.s === 'need'; v.copy(away ? a.bot.g.position : a.pos).addScaledVector(dir, away ? .6 : a.r + .15); v.y -= away ? .1 : .35; v.project(cam); const x = (v.x+1)/2*innerWidth, y = (1-v.y)/2*innerHeight;
    if (!a.wide) { a.tag.classList.remove('mid'); a.wide = [[a.tag.offsetWidth, a.tag.offsetHeight]]; a.tag.classList.add('mid'); a.wide.push([a.tag.offsetWidth, a.tag.offsetHeight]); }
    const off = v.z > 1 || y < 70 || x < F.L - 10 || x > innerWidth - F.R + 10 || y > low; let got = null, lv = (shown.length > 8 || sel) && !main ? 1 : 0;
    if (!off) for (; lv < 2 && !got; lv++) { const [W, H] = a.wide[lv]; for (const dy of [0, H*.55, H + 5]) { for (const dx of [0,-.3,.3,-.55,.55]) { const X = Math.min(innerWidth - F.R - W/2 - 8, Math.max(F.L + W/2 + 8, x + dx*W)), Y = Math.min(low - H/2 - 6, y - 4 + H/2 + dy); if (used.some(u => Math.abs(u[0]-X) < (u[2]+W)/2 + 4 && Math.abs(u[1]-Y) < (u[3]+H)/2 + 3) || heads.some(h => h[2] !== a && Math.abs(h[0]-X) < W/2 + h[3] && Math.abs(h[1]-Y) < H/2 + h[3])) continue; got = [X, Y, W, H, lv]; break; } if (got) break; } }
    if (!off && !got && main) { const [W, H] = a.wide[1]; got = [Math.min(innerWidth - F.R - W/2 - 8, Math.max(F.L + W/2 + 8, x)), Math.min(low - H/2 - 6, y - 4 + H/2), W, H, 1]; }
    if (got) { used.push(got); a.tag.classList.toggle('mid', got[4] === 1); a.tag.style.transform = `translate(${Math.round(got[0] - got[2]/2)}px,${Math.round(got[1] - got[3]/2)}px)`; } a.tag.style.visibility = got ? 'visible' : 'hidden';
    if (a === mark) { const [W, H] = isle.size, X = Math.min(innerWidth - F.R - W/2 - 8, Math.max(F.L + W/2 + 8, got?.[0] ?? x)), top = got ? got[1] + got[3]/2 + 8 : y, Y = top + H > low - 8 ? (got ? got[1] - got[3]/2 : y) - H - 8 : top; isle.put(X - W/2, Math.max(78, Y)); used.push([X, Math.max(78, Y) + H/2, W, H]); } }
  /* what an agent made has its own small island. Its label is there while you point at it, and when something is new */
  for (const a of shown) { const t = a.ftag, n = a.files.length, fresh = a.files.some(f => f.fresh); let show = !!a.shelf && (fresh && agents.length < 11 || a === hover); if (show) { const k = n + '|' + fresh; if (t.dataset.k !== k) { t.dataset.k = k; t.lastChild.textContent = count(n, 'result'); t.classList.toggle('fresh', fresh); t.title = `${howMany(a.files)} from ${a.name}`; a.fwide = t.offsetWidth; } a.shelf.userData.top.getWorldPosition(v); v.addScaledVector(dir, shelfSize(a) + .1); v.y -= .3; v.project(cam); const x = (v.x+1)/2*innerWidth, y = (1-v.y)/2*innerHeight + 10; show = v.z < 1 && y > 80 && y < low && x > F.L + 24 && x < innerWidth - F.R - 24 && !used.some(u => Math.abs(u[0]-x) < (u[2]+a.fwide)/2 && Math.abs(u[1]-y) < (u[3]+28)/2); if (show) { used.push([x,y,a.fwide,28]); t.style.transform = `translate(${Math.round(x)}px,${Math.round(y - 14)}px) translateX(-50%)`; } } t.style.visibility = show ? 'visible' : 'hidden'; }
}
gl.shadowMap.autoUpdate = false; let beat = 0; const casts = () => { gl.shadowMap.needsUpdate = beat++ % (agents.length > 10 ? 4 : agents.length > 5 ? 2 : 1) === 0; };
/* full speed only while you move something. Otherwise 30 pictures a second look the same and need half the work */
let last = 0, drawn = 0, touched = 0, gliding = false; // gliding: the camera is on its way
 for (const k of ['pointermove','pointerdown','wheel','keydown']) addEventListener(k, () => { touched = performance.now(); }, { passive:true });
function loop(t) { if (t - last < 30 && t - touched > 3000 && !gliding) return; const raw = (t - last)/1000; last = t; if (window.__hold || (covered || tasks?.whole || review?.open) && !$('#fresh').open && !$('#hello').open) return; drawn++; const dt = Math.min(.05, raw); tick(dt); form.draw(dt); welcome.draw(dt); casts(); gl.render(scene, cam); if (raw < .5 && ++frames > 30) { slow = slow*.95 + raw*.05; if (slow > .03 && quality > 1) { quality = 1; gl.setPixelRatio(1); gl.setSize(innerWidth, innerHeight); sun.shadow.mapSize.set(1024,1024); sun.shadow.map?.dispose(); sun.shadow.map = null; frames = 0; slow = 0; } } }

portraits();
/* to where it happened: its island, and the end of its chat with the question or the answer */
const visit = id => { const a = agents.find(x => x.sid === id); if (!a) return toast('That agent isn’t here any more.'); for (const d of document.querySelectorAll('dialog[open]:not(.sheetBox)')) d.close(); if (boarding) islands(); user = false; select(a); if (sel === a) { if (tab !== 'chat') setTab('chat'); if (pane.size === 'min') pane.set('open'); requestAnimationFrame(() => { if (sel === a && !$('#latest').hidden) $('#latest').click(); }); } }, bell = makeAlerts({ el, call, toast, clickAway, go:visit, front:id => document.hasFocus() && !document.hidden && sel?.sid === id && pane.size !== 'min', face:id => { const a = agents.find(x => x.sid === id); return a && pics[a.hat + a.s]; } }), store = projectStore(call), form = newAgent({ el, svg, call, pics, clickAway, calm, nextLook, agents:() => agents, started:id => { arrive(id); bell.first(); }, store, planned:(id, where) => { if (boarding) islands(); plans.show(id, where); }, goOn:id => plans.show(id), opened:id => toBoard(id), signIn:() => account.github(),
  render:toCanvas }); // the world is drawn over it in the same frame
function toCanvas(s, c, to) { const p = gl.getPixelRatio(), w = Math.min(to.width, cv.width), h = Math.min(to.height, cv.height), x = to.getContext('2d'); gl.setViewport(0, 0, w/p, h/p); gl.render(s, c); x.clearRect(0, 0, to.width, to.height); x.drawImage(cv, 0, cv.height - h, w, h, 0, 0, to.width, to.height); gl.setViewport(0, 0, innerWidth, innerHeight); }
const welcome = helloWindow({ pics, clickAway, agents:() => agents, start:() => form.open(), render:toCanvas, calm, toast });
$('#newBtn').onclick = $('#firstBtn').onclick = () => form.open(); $('.empty img').src = pics.antennaneed;
resize(); look(LOOKS[memory.look] ? memory.look : evening.matches ? 'night' : 'clay'); layout(true); resize(); addEventListener('resize', resize); document.fonts?.ready.then(() => { agents.forEach(a => { a.wide = 0; }); extra?.sign.userData.draw(); }); gl.setAnimationLoop(loop);
let greeted = false; const ring = usageRing({ call, agents:() => agents });
const askAll = connect({ ...bell.on, usage:ring.take, all:l => { receive(() => { takeAll(l); if (!greeted) { greeted = true; if (!location.hash) welcome.first(); } bell.link(); bell.load(); }); store.load(); ring.load(); }, agent:d => receive(() => { apply(d); settle(); tasks?.draw(); plans?.draw(); ring.look(); review?.news(agents.find(a => a.sid === d.id)); }), gone:id => receive(() => { review?.gone(id); gone(id); settle(); ring.look(); tasks?.draw(); }), down:why => { status(why); tasks?.away(!!why); }, draft:store.draft, copy:store.copy, project:store.project, projectGone:store.projectGone, changes:({ agent:id, changed }) => { const a = agents.find(x => x.sid === id); if (!a) return; a.changed = changed; if (sel === a) paintPanel(); tasks?.draw(); review?.news(a); }, runLine:x => { review?.line(x); finish?.line(x); }, runState:x => { review?.run(x); finish?.run(x); if (x.kind === 'test') { x.run?.result ? trials.delete(x.project) : trials.has(x.project) || trials.set(x.project, { agent:x.run?.agent ?? null, at:Date.now() }); receive(() => { agents.forEach(a => apply(a.data)); settle(); tasks?.draw(); }); } }, check:x => finish?.news(x) });
const account = signIn({ call, toast }), picture = a => a ? img(a.hat, a.s) : img('antenna', 'work');
/* islands or the board. The world rests while you look at the board */
const viewKept = on => { try { on ? sessionStorage.setItem('koi.board', '1') : sessionStorage.removeItem('koi.board'); } catch { /* private window */ } }, gh = githubWindow({ call, store, signIn:() => account.github(), openBoard:id => toBoard(id) });
const showCopies = id => copiesWindow({ call, toast, open:visit, started:arrive }, id);
tasks = taskBoard({ model:p => openRules({ folder:p.label ?? p.folder, name:p.name, now:p.model, model:true }), removeAll, removeProject, browse:form.choosePlace, openDoc:d => view(makeFile(null, { ...d, kind:d.kind ?? kindOf(d.name), url:`/api/projects/docs/${d.id}` })), review:a => review.show(a), complete:(...x) => review.complete(...x), gitOn:id => review.git(id, () => store.load()), nap, wake:a => sleeper.ask(a, 'wake'), call, toast, store, agents:() => agents, select, picture, github:gh.open, copies:showCopies, finish:(id, at) => finish.show(id, at), light:a => { if (lit === (a ?? null)) return; lit = a ?? null; paintList(); }, mark:a => { mark = a; paintList(); }, moved:(far) => { if (!boarding) return; aim(); if (!sel && (far || !user)) overview(); }, islands:() => islands(), newAgent:() => form.open(), remembered:() => memory.project, remember:id => { memory.project = id; remember(); } });
function views(on) { boarding = on; viewKept(on); document.body.classList.toggle('boarding', on); $('#toBoard').setAttribute('aria-pressed', on); $('#toIslands').setAttribute('aria-pressed', !on); }
/* fresh: from the top bar, so it opens what you have selected */
function toBoard(id, fresh) { const was = mark; /* the button at the top: the tasks of every project */ if (fresh) tasks.turn(null); views(true); user = false; tasks.show(id); if (was && fresh) isle.paint(was); else if (was) { mark = null; pick(was); } if (!sel) overview(); } function islands() { if (!boarding) return; const had = $('#board').contains(document.activeElement); views(false); tasks.hide(); user = false; paintList(); aim(); if (!sel) overview(); if (had) $('#toBoard').focus(); }
store.on(() => { if (ready) { paintList(); itsTasks(); } });
$('#toBoard').onclick = () => { toBoard(null, true); $('#toIslands').focus({ preventScroll:true }); if ($('#toBoard').checkVisibility()) $('#toBoard').focus({ preventScroll:true }); }; $('#toIslands').onclick = () => { islands(); if ($('#toIslands').checkVisibility()) $('#toIslands').focus({ preventScroll:true }); else $('#toBoard').focus({ preventScroll:true }); };
plans = planWindow({ call, toast, again:() => askAll(), store, agents:() => agents, picture, copyCode, browse:form.choosePlace, openBoard:toBoard, github:gh.open, idea:form.again, terminal:a => { if (a) { select(a, null, true, true); $('#tTerm').click(); } } });
try { if (sessionStorage.getItem('koi.board')) toBoard(); } catch { /* private window */ }
review = makeReview({ taskOf:a => tasks.inReview(a), call, toast, copyCode, copies:id => { review.close(); showCopies(id); }, latest:() => chat.hold(), deliver:(a, t) => deliver(a, null, t), onopen(on, a) { for (const e of ['.top', '.roster', '.dock', '#board']) $(e).inert = on; if (on) { if (sel !== a || selSub || pane.size === 'min' || tab !== 'chat') { tab = 'chat'; select(a, null, true, true); } } else { pane.redraw(); aim(); } } });
setupRules({ models:() => store.load(), call, toast, agents:() => agents, selected:() => sel, picture:a => img(a.hat, a.s), browse:form.choosePlace, terminal:a => { select(a, null, true, true); $('#tTerm').click(); } });
/* for the tests */
finish = finishWindow({ call, toast, store, picture, copies:showCopies, openBoard:toBoard, openAgent:visit, github:gh.open, signIn:() => account.github(), review:id => { const a = agents.find(x => x.sid === id); if (a) review.show(a); } });
window.app = { ctl, get welcome() { return welcome; }, finish, goTo, openRules, pick, islands, at:(x, y) => hit({ clientX:x, clientY:y }), get mark() { return mark; }, get agents() { return agents; }, get sel() { return sel; }, get sub() { return selSub; }, get ready() { return ready; }, hub, hubs, homeOf, seatOf, extra, cam, spot, crosses, select, openFiles, remove, size:pane, store, tasks, plans, sky:skyKoi, pond:garden.koi, garden, frames:() => drawn, newAgent:form, alerts:bell, review };
