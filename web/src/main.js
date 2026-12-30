import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import * as M from './models.js';
import { call, connect } from './api.js';
import makeExtra from 'extra-island';
const { C, rnd } = M, $ = q => document.querySelector(q), calm = matchMedia('(prefers-reduced-motion: reduce)');
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };

/* ================= what this browser remembers: which island each agent got, and the look ================= */
const memory = (() => { try { const m = JSON.parse(localStorage.getItem('koi')); return m?.agents ? m : { agents:{} }; } catch { return { agents:{} }; } })();
function remember() { const ids = Object.keys(memory.agents); for (const id of ids.slice(0, Math.max(0, ids.length - 200))) if (!agents.some(a => a.sid === id)) delete memory.agents[id]; try { localStorage.setItem('koi', JSON.stringify(memory)); } catch { /* private window: islands may change after a reload */ } }

/* what the helper says about an agent, kept on the robot's side: work, need or rest decides where it stands */
const KIND = { doc:'Document', sheet:'Spreadsheet', image:'Image', page:'Web page', file:'File', link:'Link' }, bytes = n => n == null ? '' : n < 1024 ? `, ${n} byte${n === 1 ? '' : 's'}` : n < 1048576 ? `, ${(n/1024).toFixed(1)} KB` : `, ${(n/1048576).toFixed(1)} MB`;
const makeFile = (a, d) => ({ pop:0, ...d, href:d.url ?? `/api/agents/${a.sid}/files/${d.id}`, meta:KIND[d.kind] + bytes(d.size) });
const stands = s => s === 'unknown' ? 'work' : s;
let agents = [], sel = null, selSub = null, paused = false, ready = false;

/* the kinds of project the new agent form asks about, and what their robots build */
const PROJECTS = {
  website:{ name:'Website', ask:'What is it for?', picks:['Portfolio','Shop','Landing page','Blog'], thing:'website', eg:'A home page for my photo prints, with a contact form' },
  app:{ name:'App', ask:'Where will it run?', picks:['Phone','Browser','Computer','Terminal'], thing:'app', eg:'A small app to track my daily habits' },
  game:{ name:'Game', ask:'What style of game?', picks:['Puzzle','Platformer','Arcade','Story'], thing:'game', eg:'A puzzle game with sliding tiles' },
  data:{ name:'Data', ask:'What do you need?', picks:['Clean it up','Charts','Spreadsheet','Report'], thing:'data project', eg:'Turn my bank exports into a monthly summary' },
  cloud:{ name:'Cloud', ask:'What is it about?', picks:['Docker','Servers','Deploying','Backups'], thing:'cloud setup', eg:'Put my app in a container and deploy it' },
  writing:{ name:'Writing', ask:'What are you writing?', picks:['Guide','Report','CV or letter','Notes'], thing:'piece of writing', eg:'A beginner guide to my project' }
};
function brief(task, kind, pick, askFirst) { const p = PROJECTS[kind]; return p ? [task || `Help me start a new ${p.thing}.`, `Kind of project: ${p.name}${pick ? ` (${pick})` : ''}.`, askFirst && 'Before you build anything, ask me up to three short questions with your question tool, AskUserQuestion. Give each one two to four choices, with your suggestion first.'].filter(Boolean).join('\n\n') : task; }

/* ================= stage ================= */
const v = new THREE.Vector3(), w = new THREE.Vector3();
let gl; const world = $('#world');
try { gl = new THREE.WebGLRenderer({ antialias:true, alpha:true, powerPreference:'high-performance' }); } catch { world.innerHTML = '<div id="noGl"><p>This browser can’t show 3D. Turn on hardware acceleration in its settings, then reload.</p></div>'; throw new Error('No WebGL'); }
gl.shadowMap.enabled = true; gl.shadowMap.type = THREE.PCFShadowMap; gl.setClearColor(0, 0); world.append(gl.domElement);
const cv = gl.domElement; cv.setAttribute('role','img'); cv.setAttribute('aria-label','3D islands with your agents. Use the agent list to pick one with the keyboard.');
const scene = new THREE.Scene(), cam = new THREE.PerspectiveCamera(30, 1, .5, 400), ctl = new OrbitControls(cam, cv);
Object.assign(ctl, { enableDamping:true, dampingFactor:.08, minDistance:7, maxDistance:150, minPolarAngle:.35, maxPolarAngle:1.36, screenSpacePanning:false, zoomToCursor:false });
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
const hub = { r:3.2, pos:new THREE.Vector3(), g:new THREE.Group(), bags:[] }; isles.add(hub.g);
hub.g.add(M.pond()); const lantern = new THREE.PointLight(C.peach, 0, 16, 1.4); lantern.position.set(0,1.7,0); hub.g.add(lantern); const hubGlow = blob(hWarm, 6); hubGlow.position.y = .7; hub.g.add(hubGlow); const pondKoi = [0,1,2].map(i => { const k = M.koi(i); k.scale.setScalar(.46); hub.g.add(k); return k; });
function restSpot(i) { let k = 0, base = 0; while (i - base >= 6 + k*6) { base += 6 + k*6; k++; } const n = 6 + k*6, a = (i - base)/n*Math.PI*2 + .52 + k*.26, R = 2.15 + k*1.45; return [Math.sin(a)*R, Math.cos(a)*R, k]; }
function drawHub(n) { let r = 0; for (let i = 0; i < Math.max(n,4); i++) r = Math.max(r, 2.15 + restSpot(i)[2]*1.45 + 1.15); if (hub.rock && hub.r === r) { /* same size */ } else { hub.rock?.removeFromParent(); hub.r = r; hub.rock = M.rock(r, M.HUB, 1); hub.rock.userData.home = true; hub.g.add(hub.rock); hub.edge?.removeFromParent(); hub.g.add(hub.edge = M.edge(r, M.HUB)); }
  while (hub.bags.length > n) hub.bags.pop().removeFromParent(); while (hub.bags.length < n) { const i = hub.bags.length, [x,z] = restSpot(i), b = M.bag(i); b.position.set(x,0,z); b.rotation.y = Math.atan2(x,z)*.45; hub.g.add(b); hub.bags.push(b); } }
for (let i = 0; i < 12; i++) { const c = M.cloud(i); c.userData.mist = true; c.material = M.mist.clay; sky.add(c); }
const skyKoi = [0,1,2,3].map(i => { const k = M.koi(i); k.scale.setScalar(1.6 + rnd(i)*.5); scene.add(k); return k; });

/* one more island, only when this copy of Koi has web/extra (see build.mjs) */
const extra = makeExtra?.({ M, blob, glow:hWarm, isles, calm, cam }) ?? null;

/* ================= robots ================= */
function newBot(a, sub, hat, scale) {
  const b = { ...M.robot(hat, scale), a, sub, scale, hat, s:sub ? sub.s : a.s, path:null, t:rnd(a.id*9 + a.subs.length)*9, face:0, mode:null }; b.g.userData.bot = b; b.hits.forEach(h => { h.userData.bot = b; });
  b.z = [0,1].map(i => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map:zTex, color:C.deep, transparent:true, depthWrite:false })); s.raycast = () => {}; s.visible = false; bots.add(s); return s; });
  if (!sub && a.kind) { b.hammer = M.hammer(); b.hammer.visible = false; b.aL.add(b.hammer); } bots.add(b.g); return b;
}
const drop = b => { b.g.removeFromParent(); b.z.forEach(z => { z.material.dispose(); z.removeFromParent(); }); };
const readLog = (o, log) => { const raw = JSON.stringify(log); if (raw !== o.raw) { o.raw = raw; o.log = log; o.rev = (o.rev || 0) + 1; } const now = o.sent.filter(m => Date.now() - m.at < 3e5 && times(o.log, m.t) <= m.seen); if (now.length !== o.sent.length) o.sent = now; };
const times = (log, t) => log.filter(e => e.k === 'you' && e.t === t.slice(0,4000)).length;
const readSub = (k, d) => { Object.assign(k, { name:d.name, job:d.job, stopped:d.stopped, canMsg:d.canMsg }); readLog(k, d.log); };
function addSub(a, d) { const sub = { id:d.id, s:d.state, sent:[], log:[] }; readSub(sub, d); a.subs.push(sub); sub.bot = newBot(a, sub, 'none', .64); return sub; }
function addAgent(d) {
  const m = memory.agents[d.id] ?? {}, id = Number.isInteger(m.n) && !agents.some(a => a.id === m.n) ? m.n : 1 + Math.max(-1, ...agents.map(a => a.id), ...Object.values(memory.agents).map(x => x.n | 0)), env = M.ENVS.find(e => e.key === m.env) ?? M.ENVS.map((e,k) => [agents.filter(x => x.env === e).length, k, e]).sort((x,y) => x[0]-y[0] || x[1]-y[1])[0][2];
  const a = { id, sid:d.id, env, hat:M.HATS.includes(m.hat) ? m.hat : M.HATS[id%5], s:stands(d.state), kind:PROJECTS[d.kind] ? d.kind : null, subs:[], files:[], log:[], sent:[], pos:new THREE.Vector3(), g:new THREE.Group(), pop:0 }; memory.agents[d.id] = { n:id, env:env.key, hat:a.hat };
  a.bot = newBot(a, null, a.hat, 1.16); isles.add(a.g); agents.push(a); agents.sort((x,y) => x.id - y.id);
  a.tag = el('button','tag'); a.tag.tabIndex = -1; a.tag.append(el('i','dot'), img(a.hat,'work'), el('b','',d.name), el('em')); a.tag.onclick = () => select(a); a.ftag = el('button','tag files'); a.ftag.tabIndex = -1; a.ftag.innerHTML = '<svg class="i" viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6zM14 3v4h4"/></svg><b></b>'; a.ftag.onclick = () => openFiles(a); $('.tags').append(a.tag, a.ftag); return a;
}

/* ================= live updates ================= */
let shape = false, moves = []; const leaving = new Map();
function apply(d) {
  const away = leaving.get(d.id); if (away) { away.data = d; return; }
  let a = agents.find(x => x.sid === d.id); const isNew = !a; if (isNew) { a = addAgent(d); shape = true; } const was = a.s;
  Object.assign(a, { data:d, name:d.name, folder:d.folder, doing:d.doing, managed:d.managed, attach:d.attach, ask:d.ask, since:d.since, state:d.state, steps:d.steps, done:a.saving ? a.done : !!d.done, s:stands(d.state) }); a.tag.children[2].textContent = d.name; readLog(a, d.log);
  if (a.files.map(f => f.id).join() !== d.files.map(f => f.id).join()) { const old = a.files; a.files = d.files.map(f => old.find(o => o.id === f.id) ?? Object.assign(makeFile(a, f), { fresh:!isNew })); shape = true; const f = a.files.findLast(x => !old.includes(x)); if (f && !isNew) $('#live').textContent = `${a.name} made ${f.name}.`; }
  for (const f of a.files) { const n = d.files.find(x => x.id === f.id); f.size = n.size; f.meta = KIND[n.kind] + bytes(n.size); }
  for (const k of [...a.subs]) if (!d.subs.some(x => x.id === k.id)) { drop(k.bot); a.subs.splice(a.subs.indexOf(k), 1); shape = true; if (selSub === k) { selSub = null; if (sel === a) focus(a.bot); } }
  d.subs.forEach((x,i) => { const k = a.subs.find(y => y.id === x.id); if (!k) { addSub(a, x); shape = true; return; } if (k.stopping && x.state === 'rest') { k.stopping = false; toast(`${x.name} stopped.`, 'Remove it', () => removeSub(a, k)); } if (k.s !== x.state) { k.s = x.state; moves.push([k.bot, x.state, .3*i]); } readSub(k, x); });
  if (a.s !== was) { moves.push([a.bot, a.s, 0]); if (a.s === 'need') $('#live').textContent = `${a.name} needs you.`; }
  if (a.stopping && a.s === 'rest') { a.stopping = false; toast(`${a.name} stopped.`, 'Remove it', () => remove(a)); }
  if (wanted === d.id) { wanted = null; then = () => select(a); }
}
let wanted = null, then = null;
function gone(id) { const l = leaving.get(id); if (l) { clearTimeout(l.timer); leaving.delete(id); return; } const a = agents.find(x => x.sid === id); if (a) { removeAgent(a); shape = true; } }
function settle(first) { if (shape || first) { layout(first); remember(); } else { paintList(); paintPanel(); } shape = false; moves.splice(0).forEach(m => m[0].g.parent && send(...m)); then?.(); then = null; }
function takeAll(list) { const first = !ready; ready = true; for (const id of [...agents.map(a => a.sid), ...leaving.keys()]) if (!list.some(d => d.id === id)) gone(id); [...list].sort((x,y) => (memory.agents[x.id]?.n ?? 1e9) - (memory.agents[y.id]?.n ?? 1e9) || x.since - y.since).forEach(apply); settle(first); }
/* a list that changes between press and release would swallow the click, so updates wait until the button is up */
const inbox = []; let pressing = false; const drain = () => { while (inbox.length) inbox.shift()(); }, receive = f => { inbox.push(f); if (!pressing) drain(); };
addEventListener('pointerdown', e => { pressing = e.target !== cv; }, true); for (const k of ['pointerup','pointercancel','blur']) addEventListener(k, e => { if (k !== 'blur' || e.target === window) setTimeout(() => { pressing = false; drain(); }); }, true);
const status = why => { const b = $('.banner'); b.hidden = !why; b.textContent = why === 'key' ? 'Koi’s key has changed. In a terminal, run koi url and open the address it shows.' : why ? 'Koi’s helper isn’t answering. Trying again…' : ''; };

const ghosts = [];
function removeAgent(a) { [a.bot, ...a.subs.map(s => s.bot)].forEach(drop); if (calm.matches) a.g.removeFromParent(); else ghosts.push({ g:a.g, k:1 }); a.bridge?.removeFromParent(); a.tag.remove(); a.ftag.remove(); agents.splice(agents.indexOf(a),1); if (sel === a) select(null); }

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
const pieces = a => a.done ? 5 : [0,2,6,14].filter(n => a.steps >= n).length;
function siteStep(a, dt) { if (!a.site) return; if (a.cheer > 0) { a.cheer = Math.max(0, a.cheer - dt); a.site.position.y = calm.matches ? 0 : Math.abs(Math.sin(a.cheer*Math.PI*2))*.22*a.cheer; } const n = pieces(a), k = calm.matches ? 1 : 1 - Math.exp(-7*dt); a.bot.hammer.visible = a.s === 'work' && !a.bot.path; for (const m of a.site.children) { const p = m.userData.piece, up = m.userData.up = p == null ? n < 5 : p < n, s = m.scale.x + ((up ? 1 : .001) - m.scale.x)*k; m.scale.setScalar(s); m.visible = s > .01; } }
let bound = { c:new THREE.Vector3(), r:10 };
const tall = () => innerWidth < innerHeight*.8; let wasTall = tall();
/* does the bridge between p and q run over island c? */
const crosses = (p, q, c) => { const dx = q.x-p.x, dz = q.z-p.z, t = Math.max(0, Math.min(1, ((c.x-p.x)*dx + (c.z-p.z)*dz)/(dx*dx + dz*dz))); return Math.hypot(p.x + dx*t - c.x, p.z + dz*t - c.z) < c.r + .5; };
const blocked = (p, q, put) => put.some(c => c !== p && c !== q && crosses(p, q, c));
function layout(first) {
  const none = ready && !agents.length; $('.empty').hidden = !none; $('.roster').hidden = !agents.length;
  drawHub(agents.length); const put = [{ x:0, z:0, r:hub.r, y:0, hub:true }], la = Math.PI + .3; if (extra) { const ld = hub.r + extra.r + 1.45; put.push({ x:Math.sin(la)*ld, z:Math.cos(la)*ld, y:.35, r:extra.r, a:extra, up:put[0] }); extra.node = put[1]; }
  agents.forEach((a,i) => { a.r = size(a); furnish(a); furnishShelf(a); const up = wasTall, ax = up ? .62 : 1.2, az = up ? 1.35 : .9, a0 = i*Math.PI/2 + .78 + (i/4|0)*.4; let best;
    for (let d = (hub.r + a.r + 1.4)/Math.max(ax,az); !best; d += .5) for (let k = 0; k < 36; k++) { const t = a0 + (k%2 ? 1 : -1)*Math.ceil(k/2)*Math.PI/18, x = Math.sin(t)*d*ax, z = Math.cos(t)*d*az; if (put.every(p => Math.hypot(p.x-x,p.z-z) >= p.r + a.r + (p.islet ? .8 : 1.45))) { best = { x, z, r:a.r, y:(rnd(a.id+40)-.5)*.9, a }; break; } }
    best.up = put.reduce((m,p) => { if (p.islet) return m; const g = (blocked(p, best, put) ? 60 : 0) + Math.hypot(p.x-best.x,p.z-best.z) - p.r - a.r + (p.hub ? -.6 : extra && p.a === extra ? 1.2 : 0); return !m || g < m.g ? { g, p } : m; }, null).p; put.push(best); a.node = best; a.nook = null; const R = shelfSize(a);
    if (R) { const away = Math.atan2(best.up.x-best.x, best.up.z-best.z), want = i%2 ? -.75 : 1.65; for (let d = a.r + R + .75; !a.nook; d += .5) for (let k = 0; k < 36; k++) { const t = want + (k%2 ? 1 : -1)*Math.ceil(k/2)*Math.PI/18, x = best.x + Math.sin(t)*d, z = best.z + Math.cos(t)*d; if (Math.abs(Math.atan2(Math.sin(t-away), Math.cos(t-away))) < .85) continue; const spot = { x, z, y:best.y, r:R, islet:true, a }; if (put.every(p => p === best || Math.hypot(p.x-x,p.z-z) >= p.r + R + .8) && agents.slice(0,i).every(o => !crosses(o.node, o.node.up, spot))) { a.nook = { t, d, x, z, y:best.y, r:R }; put.push(spot); break; } } } });
  [...(extra ? [extra] : []), ...agents].forEach(a => { a.up = a.node.up.a || null; const to = new THREE.Vector3(a.node.x,a.node.y,a.node.z); if (a.pop === 0 || first || a === extra && !extra.bridge) { a.pos.copy(to); if (first || calm.matches) a.pop = 1; } a.to = to; a.bridge?.removeFromParent(); const p = a.node.up, len = Math.hypot(p.x-to.x,p.z-to.z) - p.r - a.r + .5; a.bridge = M.bridge(len); a.bridge.userData.len = len; isles.add(a.bridge); });
  let x0 = -hub.r, x1 = hub.r, z0 = -hub.r, z1 = hub.r; put.forEach(p => { x0 = Math.min(x0,p.x-p.r); x1 = Math.max(x1,p.x+p.r); z0 = Math.min(z0,p.z-p.r); z1 = Math.max(z1,p.z+p.r); }); bound = { c:new THREE.Vector3((x0+x1)/2,0,(z0+z1)/2), r:Math.hypot(x1-x0,z1-z0)/2, w:x1-x0, h:z1-z0 };
  const R = bound.r + 3; Object.assign(sun.shadow.camera, { left:-R, right:R, top:R, bottom:-R, near:1, far:R*5 }); sun.shadow.camera.updateProjectionMatrix(); sun.target.position.copy(bound.c); sun.position.copy(bound.c).add(new THREE.Vector3(-.75,1.55,.95).multiplyScalar(R*1.4)); fill.position.set(8,4,-6);
  sky.children.forEach((c,i) => { const a = i/12*6.283 + rnd(i)*.4, d = bound.r*(1 + rnd(i+9)*.7) + 5; c.userData.base = [bound.c.x + Math.sin(a)*d, -7 - rnd(i+4)*6, bound.c.z + Math.cos(a)*d]; c.scale.setScalar(.8 + rnd(i+2)*1.1); });
  for (const a of agents) for (const b of [a.bot, ...a.subs.map(s => s.bot)]) if (first || !b.path && b.s !== 'walk') place(b, first);
  M.setLook(isles, M.state.look); paintList(); paintPanel(); if (first) overview(true); else if (!sel && !user) overview();
}

/* where a robot belongs, in world space. Builders stand beside their build and face it */
const post = a => a.kind ? [a.to.x - .95, a.to.y, a.to.z + .25] : [a.to.x, a.to.y, a.to.z - .5], facing = b => !b.sub && b.a.kind && b.s === 'work' ? 1.15 : 0;
function spot(b) { const a = b.a; if (b.s === 'rest') { const i = agents.indexOf(a), [x,z] = restSpot(i); if (!b.sub) return [x,.3,z]; const k = a.subs.indexOf(b.sub), side = k%2 ? -1 : 1; return [x + side*(.72 + (k>>2)*.32), 0, z + .3 + (k>>1&1)*.42]; }
  if (b.sub) return [a.to.x + b.sub.seat.x, a.to.y, a.to.z + b.sub.seat.z]; return post(a); }
function place(b, now) { const p = spot(b); if (now || calm.matches || b.mode === null) { b.g.position.set(...p); b.slide = null; } else b.slide = p; b.mode = b.s; b.face = facing(b); }

/* walk along the rim and over the bridges, so nobody floats across a gap */
const rim = (c, r, from, to) => { let d = Math.atan2(Math.sin(to-from), Math.cos(to-from)); const n = Math.max(1, Math.ceil(Math.abs(d)/.3)), out = []; for (let i = 0; i <= n; i++) { const t = from + d*i/n; out.push([c.x + Math.sin(t)*r, c.y, c.z + Math.cos(t)*r]); } return out; };
const ang = (c, x, z) => Math.atan2(x - c.x, z - c.z);
function route(b, toRest) { // always built from desk to hub, then flipped if needed
  const a = b.a, home = b.sub ? [a.to.x + b.sub.seat.x, a.to.y, a.to.z + b.sub.seat.z] : post(a), [rx,rz] = restSpot(agents.indexOf(a)); const save = b.s; b.s = 'rest'; const end = spot(b); b.s = save;
  const pts = [home]; let n = a.node, at = b.sub ? ang(n, home[0], home[2] - .2) : (a.kind || a.id%2 ? -1 : 1)*Math.PI*.5; if (!b.sub) pts.push([home[0] + Math.sin(at)*1.05, home[1], home[2] - .1]);
  while (!n.hub) { const p = n.up, out = ang(n, p.x, p.z); pts.push(...rim(n, n.r - .5, at, out)); const len = Math.hypot(p.x-n.x,p.z-n.z), A = [n.x + Math.sin(out)*(n.r-.25), n.y, n.z + Math.cos(out)*(n.r-.25)], B = [p.x - Math.sin(out)*(p.r-.25), p.y, p.z - Math.cos(out)*(p.r-.25)]; for (let i = 0; i <= 8; i++) { const t = i/8; pts.push([A[0]+(B[0]-A[0])*t, A[1]+(B[1]-A[1])*t + M.arch(t), A[2]+(B[2]-A[2])*t]); } at = ang(p, B[0], B[2]); n = p; }
  pts.push(...rim(hub.pos.clone().setY(0), hub.r - .5, at, Math.atan2(rx,rz))); pts.push(end); return toRest ? pts : pts.reverse();
}
function send(b, s, wait = 0) { const was = b.s; b.s = s; if ((was === 'rest') === (s === 'rest')) { if (!b.path) { b.mode = s; b.face = facing(b); } return; } if (calm.matches) return place(b, true);
  const pts = route(b, s === 'rest').map(p => new THREE.Vector3(...p)), here = b.g.position.clone(); if (b.path) { let k = 0, m = 1e9; pts.forEach((p,i) => { const d = p.distanceTo(here); if (d < m) { m = d; k = i; } }); pts.splice(0, k); wait = 0; } pts.unshift(here); let total = 0; const cum = [0]; for (let i = 1; i < pts.length; i++) cum.push(total += pts[i].distanceTo(pts[i-1])); b.path = { pts, cum, total, go:-wait, v:Math.max(2.6, total/7) }; b.slide = null; }

/* ================= words ================= */
const WORDS = { work:'Working', need:'Needs you', rest:'Resting', unknown:'Starting' }, busy = a => a.state === 'work' || a.state === 'need';

/* ================= camera ================= */
const goal = { t:new THREE.Vector3(), d:30, on:false, follow:false }, shift = { x:0, y:0, gx:0, gy:0 }; let user = false, noteOpen = false;
const free = () => { const w = innerWidth, h = innerHeight, small = w <= 704, L = !small && w > 960 && agents.length && !$('.roster').classList.contains('closed') ? 322 : 0, R = !small && sel ? Math.min(400, w-32) + 16 : 0, B = noteOpen ? $('#note').offsetHeight + 24 : small && sel ? h*.58 : ready && !agents.length ? 210 : 70; return { w, h, L, R, T:72, B, fw:w-L-R, fh:h-72-B }; };
function aim(snap) { const f = free(); shift.gx = (f.R - f.L)/2; shift.gy = (f.B - f.T)/2; if (snap || calm.matches) { shift.x = shift.gx; shift.y = shift.gy; } }
function fly(t, d, snap) { aim(snap); goal.t.copy(t); goal.d = d; goal.on = true; if (snap || calm.matches) { const v = cam.position.clone().sub(ctl.target).normalize(); ctl.target.copy(t); cam.position.copy(t).addScaledVector(v, d); goal.on = false; } }
const dist = (w, h) => { const f = free(), t = Math.tan(cam.fov*Math.PI/360); return Math.max(h/(2*t*Math.max(.2, f.fh/f.h)), w/(2*t*cam.aspect*Math.max(.2, f.fw/f.w))); };
function overview(snap) { // fit every island into the space the panels leave free
  goal.follow = false; aim(snap); const f = free(), back = cam.position.clone().sub(ctl.target).normalize(), right = new THREE.Vector3(0,1,0).cross(back).normalize(), up = back.clone().cross(right), ty = Math.tan(cam.fov*Math.PI/360), tx = ty*cam.aspect*f.fw/f.w*.93, tv = ty*f.fh/f.h*.9, pts = [];
  for (const [x,y,z,r,top = 3] of [[0,0,0,hub.r], ...(extra ? [[extra.to.x,extra.to.y,extra.to.z,extra.r,4.6]] : []), ...agents.map(a => [a.to.x,a.to.y,a.to.z,a.r]), ...agents.filter(a => a.nook).map(a => [a.nook.x,a.nook.y,a.nook.z,a.nook.r,1.2])]) for (let i = 0; i < 12; i++) { const t = i/12*Math.PI*2, X = x + Math.sin(t)*r, Z = z + Math.cos(t)*r; pts.push(new THREE.Vector3(X, y - 1.3, Z), new THREE.Vector3(X*.5 + x*.5, y + top, Z*.5 + z*.5)); }
  const t = bound.c.clone(); let d = 20; for (let k = 0; k < 14; k++) { let l = 1e9, R = -1e9, b = 1e9, T = -1e9, need = 0; for (const p of pts) { const q = p.clone().sub(t), z = q.dot(back), s = d - z, X = q.dot(right), Y = q.dot(up); l = Math.min(l, X/s); R = Math.max(R, X/s); b = Math.min(b, Y/s); T = Math.max(T, Y/s); need = Math.max(need, z + Math.abs(X)/tx, z + Math.abs(Y)/tv); } t.addScaledVector(right, (l+R)/2*d).addScaledVector(up, (b+T)/2*d); d = need; }
  fly(t, Math.min(148, Math.max(16, d)), snap); }
const clickAway = d => { if (!('closedBy' in HTMLDialogElement.prototype)) d.addEventListener('click', e => { if (e.target !== d) return; const b = d.getBoundingClientRect(); if (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom) d.close(); }); }; clickAway($('#viewer')); function openNote() { if (sel) select(null); extra.note.showModal(); noteOpen = true; user = false; goal.follow = false; fly(v.copy(extra.to).setY(extra.to.y + 1.9).clone(), Math.max(9, dist(extra.r*2 + .8, extra.r*2 + .6))); }
if (extra) { clickAway(extra.note); extra.note.addEventListener('close', () => { noteOpen = false; if (!sel) overview(); }); extra.button.onclick = openNote; }
function focus(b) { goal.follow = true; user = false; const r = b.sub ? 2.4 : b.s === 'rest' ? 3 : b.a.r; aim(); const more = !b.sub && b.s !== 'rest' && b.a.nook ? 3 : 0; goal.d = Math.max(9, dist(r*2 + 1.4 + more, r*2 + 2 + more)); goal.on = true; }
ctl.addEventListener('start', () => { user = true; goal.on = false; goal.follow = false; });
cam.position.set(...(innerWidth < innerHeight*.8 ? [7,20,19] : [12,15.5,25]));
function resize() { const w = innerWidth, h = innerHeight; cam.aspect = w/h; gl.setPixelRatio(Math.min(devicePixelRatio, quality)); gl.setSize(w, h); aim(true); if (tall() !== wasTall) { wasTall = tall(); cam.position.copy(ctl.target).add(wasTall ? v.set(7,20,19) : v.set(12,15.5,25)); if (agents.length) layout(true); } if (sel) focus(selSub ? selSub.bot : sel.bot); else overview(true); }

/* ================= picking ================= */
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(); let down = null, hover = null;
function hit(e) { mouse.set(e.clientX/innerWidth*2-1, -(e.clientY/innerHeight)*2+1); ray.setFromCamera(mouse, cam); const h = ray.intersectObjects([isles, bots], true).find(x => x.object.userData.bot || x.object.userData.agent || x.object.userData.extra || x.object.userData.home); return h?.object.userData; }
cv.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
cv.addEventListener('pointerup', e => { if (!down || Math.hypot(e.clientX-down[0], e.clientY-down[1]) > 6) return; const h = hit(e); if (h?.bot) select(h.bot.a, h.bot.sub); else if (h?.files) openFiles(h.agent); else if (h?.agent) select(h.agent); else if (h?.extra) openNote(); else if (sel) select(null); });
let moved = 0; cv.addEventListener('pointermove', e => { if (e.buttons || e.pointerType === 'touch' || e.timeStamp - moved < 60) return; moved = e.timeStamp; const h = hit(e); hover = h?.agent || h?.bot?.a || null; cv.classList.toggle('hit', !!hover || !!h?.extra); });

/* ================= panels ================= */
const pics = {};
function portraits() { // small renders of the real 3D robots
  const s = new THREE.Scene(), c = new THREE.PerspectiveCamera(24, 1, .1, 20); c.position.set(1.15,1.6,4.2); c.lookAt(0,1.06,0); s.add(new THREE.HemisphereLight(0xffffff, C.glacier, 2.1)); const d = new THREE.DirectionalLight(0xffffff, 2); d.position.set(-2,4,4); s.add(d); gl.setPixelRatio(1); gl.setSize(176,176);
  for (const h of [...M.HATS,'none']) for (const st of ['work','rest','need']) { const b = M.robot(h, 1); b.shut.visible = st === 'rest'; b.eyes.visible = st !== 'rest'; if (st === 'need') { b.aR.rotation.z = 2.6; b.headG.rotation.z = -.08; } if (st === 'rest') b.headG.rotation.z = .12; s.add(b.g); gl.render(s, c); pics[h+st] = cv.toDataURL('image/png'); b.g.removeFromParent(); }
  c.position.set(1.9,2.1,6.2); c.lookAt(0,.98,0); for (const k of M.KINDS) { const g = M.site(k); g.children.forEach(m => m.scale.setScalar(m.userData.piece == null ? .001 : 1)); s.add(g); gl.render(s, c); pics['build-' + k] = cv.toDataURL('image/png'); g.removeFromParent(); }
}
const img = (h, s) => { const i = new Image(); i.src = pics[h+s]; i.alt = ''; return i; };
const line = a => a.state === 'unknown' ? 'Starting' : a.s === 'work' ? a.doing || 'Working' : a.s === 'need' ? (a.ask?.kind === 'terminal' ? 'Has a question in its terminal' : 'Waiting for your answer') : 'Finished, resting';
function paintList() {
  agents.forEach(a => { a.tag.className = 'tag ' + a.s + (a === sel ? ' sel' : ''); a.tag.firstChild.className = 'dot ' + a.s; a.tag.lastChild.textContent = a.s === 'need' ? 'needs you' : a.s === 'work' ? line(a) : ''; a.tag.children[1].src = pics[a.hat + a.s]; a.tag.children[1].style.background = a.env.tile; a.wide = 0; });
  const key = JSON.stringify([sel?.sid, $('.roster input').value, ...agents.map(a => [a.sid, a.name, a.s, line(a), a.subs.length, a.managed, a.state])]); if (paintList.key === key) return; paintList.key = key;
  const by = s => agents.filter(a => a.s === s), chips = $('.chips'), hadChip = [...chips.children].indexOf(document.activeElement); chips.replaceChildren(...['need','work','rest'].map(s => { const n = by(s).length, b = el('button', 'chip' + (s === 'need' && n ? ' hot' : '')); b.append(el('i','dot ' + s), el('b','',n), el('span','', s === 'need' ? (n === 1 ? 'needs you' : 'need you') : s === 'work' ? 'working' : 'resting')); b.setAttribute('aria-label', `${n} ${b.lastChild.textContent}. Go to the next one`); b.disabled = !n; b.onclick = () => { const l = by(s); select(l[(l.indexOf(sel)+1) % l.length]); }; return b; })); chips.children[hadChip]?.focus({ preventScroll:true });
  const q = $('.roster input'); q.hidden = agents.length < 9; const f = q.hidden ? '' : q.value.toLowerCase(), was = document.activeElement, had = was?.dataset?.id, hadAct = was?.classList.contains('act');
  $('.roster ul').replaceChildren(...['need','work','rest'].flatMap(by).filter(a => a.name.toLowerCase().includes(f)).map(a => { const li = el('li'), b = el('button','row ' + a.s), t = el('span'); b.dataset.id = a.sid; b.setAttribute('aria-current', a === sel); t.append(el('strong','',a.name), el('small','',line(a))); const pic = img(a.hat,a.s); pic.style.background = a.env.tile; b.append(pic, el('i','dot ' + a.s), t); if (a.subs.length) { const n = el('span','kidsN', a.subs.length); n.title = `${a.subs.length} sub-agent${a.subs.length > 1 ? 's' : ''}`; n.append(el('span','sr',' sub-agents')); b.append(n); } b.onclick = () => { select(a); $('.roster').classList.remove('open'); };
    b.onpointerenter = () => { hover = a; }; b.onpointerleave = () => { hover = null; }; if (!a.managed) { li.append(b); return li; } const x = el('button','act'), rest = !busy(a); x.dataset.id = a.sid; x.setAttribute('aria-label', `${rest ? 'Remove' : 'Stop'} ${a.name}`); x.title = rest ? 'Remove' : 'Stop'; x.innerHTML = rest ? '<svg class="i" viewBox="0 0 24 24"><path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/></svg>' : '<svg class="i" viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="1.5" fill="currentColor"/></svg>'; x.onclick = () => rest ? remove(a) : stop(a); li.append(b, x); return li; }));
  if (had != null) $(`.${hadAct ? 'act' : 'row'}[data-id="${had}"]`)?.focus({ preventScroll:true });
}
const ago = a => { const m = Math.floor((Date.now() - a.since)/6e4); return m < 1 ? 'just now' : m < 60 ? `${m} min` : m < 1440 ? `${m/60|0} h` : `${m/1440|0} d`; };
/* the conversation: quiet work steps are grouped, long groups fold up */
const unfolded = new Set();
const low = () => { const s = $('#pChat'); return s.scrollHeight - s.scrollTop - s.clientHeight < 40; }, late = () => { $('#latest').hidden = $('#pChat').hidden || low(); };
function pinned(log, key, o, a, top) {
  const stamp = `${key}:${o.rev}:${o.sent.map(m => m.note)}`; if (log.dataset.k === stamp) return late(); const same = log.dataset.k?.startsWith(key + ':'), stay = same && !low(), sc = $('#pChat'), list = [...o.log, ...o.sent.map(m => ({ k:'you', t:m.t, note:m.note }))], n = list.length, out = [];
  for (let i = 0; i < n; i++) { const e = list[i];
    if (e.k === 'file') { const g = []; while (i < n && list[i].k === 'file') { const l = list[i++]; g.push(a.files.find(f => f.id === l.f) ?? { name:l.t, kind:'file' }); } i--; const li = el('li','made'), b = el('button'); b.append(svg(g.length > 1 ? 'doc' : g[0].kind), g.length > 1 ? `Made ${howMany(g)}` : `Made ${g[0].name}`); b.onclick = () => { if (selSub) select(sel); setTab('files', true); }; li.append(b); out.push(li); continue; }
    if (e.k === 'answer') { const li = el('li','answer'); for (const [q,t] of e.qa ?? []) li.append(el('small','',q), el('strong','',t)); out.push(li); continue; }
    if (e.k !== 'step') { out.push(say(e)); continue; }
    const g = []; while (i < n && list[i].k === 'step') g.push(list[i++].t); i--; const li = el('li','step'); if (g.length > 3) { const d = el('details'), old = g.splice(0, g.length - 2), at = key + ':' + old[0]; d.open = unfolded.has(at); d.ontoggle = () => unfolded[d.open ? 'add' : 'delete'](at); d.append(el('summary','',`${old.length} earlier steps`), ...old.map(t => el('p','',t))); li.append(d); } li.append(...g.map(t => el('p','',t))); out.push(li); }
  log.replaceChildren(...out); log.dataset.k = stamp; if (same ? !stay : !top) sc.scrollTop = sc.scrollHeight; else if (!same) sc.scrollTop = 0; late();
}
$('#pChat').addEventListener('scroll', late, { passive:true }); $('#latest').onclick = () => { const s = $('#pChat'); s.scrollTop = s.scrollHeight; late(); };
const howMany = l => { const n = l.length, k = l.filter(f => f.kind === 'link').length; return k && k < n ? `${n} files and links` : `${n} ${k ? 'link' : 'file'}${n > 1 ? 's' : ''}`; };
let allKids = false; const FEW = 4;
/* files and links */
const ICON = { doc:'<path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h4"/>', sheet:'<path d="M4 5h16v14H4zM4 10h16M4 14.500h16M10 5v14"/>', image:'<path d="M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.01"/>', page:'<path d="M4 5h16v14H4zM4 9h16M7 7h.01"/>', link:'<path d="M10 14a4 4 0 0 0 6 .5l3-3a4 4 0 0 0-6-6l-1 1M14 10a4 4 0 0 0-6-.5l-3 3a4 4 0 0 0 6 6l1-1"/>', file:'<path d="M4 8h16v12H4zM4 8l2-4h12l2 4M10 12h4"/>', folder:'<path d="M3 6h6l2 3h10v10H3z"/>', off:'<path d="M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"/>', down:'<path d="M12 4v11M7 11l5 5 5-5M5 20h14"/>', copy:'<path d="M9 9h11v11H9zM5 15H4V4h11v1"/>' };
const svg = k => { const x = el('span','ico'); x.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${ICON[k]}</svg>`; return x; };
function fileRow(f) { // open it by clicking the name, save or copy it with the button beside it
  const d = el('div','file'), isLink = f.kind === 'link', o = el(isLink ? 'a' : 'button','open'), t = el('span','what'); t.append(el('strong','',f.name), el('small','',f.meta)); o.append(svg(f.kind), t); if (f.fresh) o.append(el('span','new','New'));
  if (isLink) { o.href = f.href; o.target = '_blank'; o.rel = 'noopener noreferrer'; o.append(el('span','sr',' opens in a new tab')); } else o.onclick = () => view(f);
  const s = el(isLink ? 'button' : 'a','icon save'); s.append(svg(isLink ? 'copy' : 'down')); s.title = isLink ? 'Copy link' : 'Download'; s.setAttribute('aria-label', `${s.title}: ${f.name}`); if (isLink) s.onclick = () => navigator.clipboard.writeText(f.href).then(() => toast('Link copied.'), () => toast('Couldn’t copy the link. Open it and copy the address instead.')); else { s.href = f.href + '?download=1'; s.download = f.name; } d.append(o, s); return d; }
const TEXT = /\.(md|txt|csv|tsv)$/i, SHOWN = /\.(png|jpe?g|gif|webp|svg|pdf|html)$/i;
const cells = (text, by) => { const rows = [[]]; let q = false, c = ''; const end = () => { rows.at(-1).push(c); c = ''; }; for (let i = 0; i < text.length; i++) { const x = text[i]; if (q) { if (x !== '"') c += x; else if (text[i+1] === '"') { c += x; i++; } else q = false; } else if (x === '"' && !c) q = true; else if (x === by) end(); else if (x === '\n') { end(); rows.push([]); } else if (x !== '\r') c += x; } end(); return rows.filter(r => r.some(Boolean)); };
async function view(f) {
  const d = $('#viewer'), box = d.querySelector('.sheet'), put = x => { if (view.now === f) box.replaceChildren(x); }; view.now = f; d.querySelector('h2').textContent = f.name; d.querySelector('p').textContent = f.meta; const s = d.querySelector('a'); s.href = f.href + '?download=1'; s.download = f.name; box.replaceChildren(el('p','','Opening…')); if (!d.open) d.showModal();
  if (!TEXT.test(f.name) && !SHOWN.test(f.name) || TEXT.test(f.name) && f.size > 2e6) return put(el('p','','This file can’t be shown here. Download it to open it.'));
  try {
    const r = await fetch(f.href); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).error || 'Koi couldn’t open this file.');
    if (!TEXT.test(f.name)) { r.body?.cancel(); let x; if (f.kind === 'image') { x = new Image(); x.alt = f.name; } else { x = el('iframe'); if (f.kind === 'page') x.setAttribute('sandbox',''); x.title = f.name; } x.src = f.href; return put(x); }
    const text = await r.text(); if (f.kind === 'sheet') { const t = el('table'); cells(text, /tsv$/i.test(f.name) ? '\t' : ',').slice(0,2000).forEach((l,i) => { const tr = el('tr'); l.forEach(c => tr.append(el(i ? 'td' : 'th','',c))); t.append(tr); }); return put(t); }
    const x = el('pre'); /\.md$/i.test(f.name) ? rich(x, text) : x.append(text); put(x);
  } catch (e) { put(el('p','', e instanceof TypeError ? 'Koi isn’t answering. Try again in a moment.' : e.message)); }
}
/* the little formatting Claude uses: links, bold, code and headings. Everything else stays plain text */
function rich(box, text) { for (const x of text.split(/(```[\s\S]*?(?:```|$)|`[^`\n]+`|\*\*[^*\n]+\*\*|^#{1,4} .+$|https?:\/\/[^\s<>"')*`]*[^\s<>"').,!?*`])/m)) {
  if (x.startsWith('```')) box.append(el('code','block', x.replace(/^```.*\n?/, '').replace(/\n?```$/, ''))); else if (/^`.+`$/.test(x)) box.append(el('code','',x.slice(1,-1))); else if (/^\*\*.+\*\*$/.test(x)) box.append(el('strong','',x.slice(2,-2))); else if (/^#{1,4} /.test(x)) box.append(el('strong','',x.replace(/^#+ /, '').replace(/\*\*/g, '')));
  else if (/^https?:\/\//.test(x)) { const a = el('a','',x); a.href = x; a.target = '_blank'; a.rel = 'noopener noreferrer'; box.append(a); } else box.append(x); } }
const say = e => { const li = el('li', e.k); e.k === 'bot' ? rich(li, e.t) : li.append(e.t); if (e.note) li.append(el('small','note',e.note)); return li; };
function openFiles(a) { select(a); setTab('files'); }

/* two tabs: the conversation, and what came out of it */
let tab = 'chat';
function setTab(k, focus) { tab = k; paintPanel(); if (focus) $(k === 'files' ? '#tFiles' : '#tChat').focus({ preventScroll:true }); }
$('#tChat').onclick = () => setTab('chat'); $('#tFiles').onclick = () => setTab('files');
$('.tabs').addEventListener('keydown', e => { if (!['ArrowLeft','ArrowRight','Home','End'].includes(e.key)) return; e.preventDefault(); setTab(e.key === 'Home' ? 'chat' : e.key === 'End' ? 'files' : tab === 'chat' ? 'files' : 'chat', true); });
function paintResults(a) {
  const box = $('#pFiles'), n = a.files.length, c = $('#tFiles .count'); c.textContent = n || ''; c.classList.toggle('fresh', a.files.some(f => f.fresh)); const key = a.id + '|' + a.files.map(f => f.id + (f.fresh ? 'n' : '')); if (box.dataset.k === key) return; const same = box.dataset.k?.startsWith(a.id + '|'); box.dataset.k = key;
  const all = [...a.files].reverse(), groups = [['Files', all.filter(f => f.kind !== 'link')], ['Links', all.filter(f => f.kind === 'link')]].filter(g => g[1].length); box.replaceChildren(...groups.flatMap(([t, l]) => [el('h3','',t), ...l.map(fileRow)])); if (!n) box.append(el('p','none',`Nothing here yet. Files and links from ${a.name} will show up here.`)); if (!same) box.scrollTop = 0;
}

function paintPanel() {
  const p = $('.panel'); p.classList.toggle('shut', !sel); document.body.classList.toggle('talking', !!sel); if (!sel) return; const a = sel, k = selSub, res = tab === 'files' && !k; $('.tabs').hidden = !!k; $('#pChat').hidden = res; $('#pFiles').hidden = !res; $('#tChat').setAttribute('aria-selected', !res); $('#tFiles').setAttribute('aria-selected', res); $('#tChat').tabIndex = res ? -1 : 0; $('#tFiles').tabIndex = res ? 0 : -1; p.classList.toggle('need', a.s === 'need' && !k);
  const why = !a.managed ? 'You can only watch this one, because it was started with claude. Start agents with koi to control them.' : a.state === 'unknown' ? 'It’s still starting.' : a.s === 'need' ? 'Answer its question first, then you can send messages.' : k && !k.canMsg ? (k.stopped ? 'You stopped this one, so it can’t get messages.' : `${k.name} works once, then it’s done.`) : ''; $('.say').hidden = !!why; $('.via').hidden = !why && !k; $('.via').textContent = why || (k && (k.s === 'rest' ? `${a.name} will ask it to carry on with this.` : `${a.name} passes this on to it.`)) || '';
  $('#back').hidden = !k; $('#again').hidden = !k || !a.managed || k.canMsg; $('#msg').placeholder = `Message ${k ? k.name : a.name}`;
  if (k) { // one sub-agent
    const im = p.querySelector('.ph img'); im.src = pics['none' + k.s]; im.style.background = a.env.tile; $('#back span').textContent = a.name; p.querySelector('h2').textContent = k.name; p.querySelector('.path').hidden = false; p.querySelector('h2').title = ''; p.querySelector('.path').textContent = k.s === 'rest' ? (k.stopped ? 'Task stopped' : 'Task finished') : k.job; p.querySelector('.state').replaceChildren(el('i','dot ' + k.s), document.createTextNode(k.s === 'rest' ? (k.stopped ? 'Stopped' : 'Finished') : 'Working')); p.querySelector('.ask').hidden = p.querySelector('.quiz').hidden = $('.ready').hidden = true; p.querySelector('.kidsBox').hidden = true; $('#remove').hidden = k.s !== 'rest'; $('#stop').hidden = k.s === 'rest'; $('.acts').hidden = !a.managed;
    pinned(p.querySelector('.log'), 's' + k.id, k, a); return; }
  $('.acts').hidden = !a.managed;
  const im = p.querySelector('.ph img'); im.src = pics[a.hat + a.s]; p.querySelector('h2').textContent = a.name; const path = p.querySelector('.path'); path.hidden = !a.kind; path.textContent = a.kind ? `${PROJECTS[a.kind].name}${a.done ? ', done' : ' project'}` : ''; $('.ready').hidden = !a.managed || !a.kind || a.done || a.state !== 'rest' || !a.steps || a.notYet === a.steps; p.querySelector('h2').title = a.folder; p.querySelector('.state').replaceChildren(el('i','dot ' + a.s), document.createTextNode(`${WORDS[a.state]}, ${ago(a)}`));
  im.style.background = a.env.tile; paintAsk(a); $('#stop').hidden = !busy(a) || a.ask?.kind === 'trust'; $('#remove').hidden = busy(a);
  const box = p.querySelector('.kidsBox'); box.hidden = !a.managed && !a.subs.length; $('#addKid').hidden = !a.managed; box.querySelector('h3').textContent = a.subs.length ? `${a.subs.length} sub-agent${a.subs.length === 1 ? '' : 's'}` : 'No sub-agents yet'; box.querySelector('.kidForm p').textContent = `${a.name} starts it and gets the result back.`; paintKids(a, box);
  paintResults(a);
  const more = $('#moreKids'); more.hidden = a.subs.length <= FEW + 1; more.textContent = allKids ? 'Show fewer' : `Show all ${a.subs.length}`; more.setAttribute('aria-expanded', allKids);
  pinned(p.querySelector('.log'), 'a' + a.id, a, a, a.subs.length > 0);
}
function paintKids(a, box) {
  const list = [...a.subs].sort((x,y) => (x.s === 'rest') - (y.s === 'rest')).slice(0, allKids || a.subs.length <= FEW + 1 ? 99 : FEW), key = JSON.stringify([a.sid, a.managed, list.map(s => [s.id, s.name, s.s, s.stopped, s.job])]), kids = box.querySelector('.kids'); if (kids.dataset.k === key) return; kids.dataset.k = key; const had = document.activeElement?.dataset?.sub;
  kids.replaceChildren(...list.map(s => { const row = el('div','kidRow'), b = el('button','kid'), d = el('div'), rest = s.s === 'rest'; b.dataset.sub = s.id; d.append(el('strong','',s.name), ' ', el('span','', rest ? (s.stopped ? 'Stopped' : 'Finished') : s.job)); b.append(img('none', s.s), el('i','dot ' + s.s), d); b.onclick = () => { select(a, s); $('#back').focus({ preventScroll:true }); }; row.append(b);
    if (rest && a.managed) { const x = el('button','act kid-off'); x.title = 'Remove'; x.setAttribute('aria-label', `Remove ${s.name}`); x.append(svg('off')); x.onclick = () => removeSub(a, s); row.append(x); } return row; })); if (had) box.querySelector(`[data-sub="${had}"]`)?.focus({ preventScroll:true });
}
let answered = null;
/* you say when a project is done: its building is finished at once, and the agent still takes messages */
async function setDone(a, on) { a.done = on; a.saving = true; if (on) a.cheer = 1; if (sel === a) paintPanel(); try { await call('POST', `/agents/${a.sid}/done`, { done:on }); if (on) toast(`${a.name} is done. You can still send messages.`, 'Undo', () => setDone(a, false)); } catch (e) { a.done = !on; toast(e.message); } a.saving = false; if (sel === a) paintPanel(); }
$('#doneYes').onclick = () => setDone(sel, true); $('#doneNo').onclick = () => { sel.notYet = sel.steps; paintPanel(); $('#msg').focus({ preventScroll:true }); };
/* Claude's questions with choices, one at a time */
let quiz = null; const quizBox = $('.quiz'), quizSaid = (c, q) => { const own = c.own.trim(), all = [...c.on].map(i => q.options[i]?.label ?? own); return all.length && all.every(Boolean) ? q.multi ? all : all[0] : null; };
function paintQuiz(a) { const q = a.ask?.kind === 'question' ? a.ask : null; quizBox.hidden = !q || answered === a.sid + q.id; if (q && quiz?.id !== a.sid + q.id) { quiz = { id:a.sid + q.id, q, at:0, said:q.questions.map(() => ({ on:new Set(), own:'' })) }; drawQuiz(); } }
function drawQuiz(focus) { const { q, at, said } = quiz, x = q.questions[at], c = said[at], n = q.questions.length, last = at === n - 1, box = el('fieldset'), opts = el('div','opts'), foot = el('div','acts2'), text = el('input'), button = (cls, t, f) => { const b = el('button', cls, t); b.type = 'button'; b.onclick = f; return b; };
  const back = button('btn prev', 'Back', () => { quiz.at--; drawQuiz(true); }), go = el('button','btn primary go', last ? n > 1 ? 'Send answers' : 'Send answer' : 'Next'), ready = () => { go.disabled = !quizSaid(c, x); }; back.hidden = !at; text.type = 'text'; text.placeholder = 'Type your own answer'; text.setAttribute('aria-label', 'Your own answer'); text.value = c.own; text.maxLength = 2000; text.oninput = () => { c.own = text.value; ready(); };
  opts.append(...[...x.options, { label:'Something else', description:'', own:true }].map((o,i) => { const l = el('label'), pick = el('input'), t = el('span'); pick.type = x.multi ? 'checkbox' : 'radio'; pick.name = 'choice'; pick.checked = c.on.has(i); t.append(el('strong','',o.label)); if (o.description) t.append(el('small','',o.description)); l.append(pick, t);
    pick.onchange = () => { if (!x.multi) c.on.clear(); pick.checked ? c.on.add(i) : c.on.delete(i); text.hidden = !c.on.has(x.options.length); ready(); if (o.own && pick.checked) { text.focus(); opts.scrollTop = opts.scrollHeight; } }; if (!x.multi && !o.own && !last) pick.onclick = e => { if (e.detail) setTimeout(() => { if (quiz?.q === q && quiz.at === at) next(); }, 160); }; return l; }));
  text.hidden = !c.on.has(x.options.length); opts.append(text); foot.append(back, go, button('link skip', n > 1 ? 'Skip questions' : 'Skip question', () => sendQuiz(false))); box.append(el('legend','',x.question), opts); quizBox.replaceChildren(el('p','n', n > 1 ? `Question ${at + 1} of ${n}` : 'Claude has a question'), box, foot); ready(); if (focus) (opts.querySelector(':checked') ?? opts.querySelector('input')).focus({ preventScroll:true }); }
function next() { const { q, at, said } = quiz; if (!quizSaid(said[at], q.questions[at])) return; if (at < q.questions.length - 1) { quiz.at++; drawQuiz(true); } else sendQuiz(true); }
async function sendQuiz(yes) { const a = sel, { id, q, said } = quiz; answered = id; paintQuiz(a); try { await call('POST', `/agents/${a.sid}/answer`, yes ? { ask:q.id, yes, answers:Object.fromEntries(q.questions.map((x,i) => [x.question, quizSaid(said[i], x)])) } : { ask:q.id, yes }); } catch (e) { answered = null; toast(e.message); if (sel === a) paintQuiz(a); } }
quizBox.onsubmit = e => { e.preventDefault(); next(); };
function paintAsk(a) { const q = a.ask, box = $('.ask'); paintQuiz(a); box.hidden = !q || q.kind === 'question'; if (box.hidden) return; const term = q.kind === 'terminal', trust = q.kind === 'trust', done = answered === a.sid + q.id;
  box.querySelector('p').textContent = !term ? q.text : a.managed ? 'It has a question to answer in its terminal.' : 'It has a question. Answer it in the terminal where it runs.'; box.querySelector('code').textContent = q.detail; $('#yes').hidden = $('#no').hidden = term; $('#copy').hidden = !term || !a.managed; $('#yes').textContent = trust ? 'Yes, I trust it' : 'Yes, go ahead'; $('#no').textContent = trust ? 'No, close it' : 'No, stop'; $('#yes').disabled = $('#no').disabled = done; }
async function answer(yes) { const a = sel, q = a.ask; answered = a.sid + q.id; paintAsk(a); try { await call('POST', `/agents/${a.sid}/answer`, { ask:q.id, yes }); } catch (e) { answered = null; toast(e.message); if (sel === a) paintAsk(a); } }
const kidForm = open => { $('.kidForm').hidden = !open; $('#addKid').setAttribute('aria-expanded', open); if (open) $('.kidForm textarea').focus({ preventScroll:true }); };
$('#moreKids').onclick = () => { allKids = !allKids; paintPanel(); };
function select(a, sub = null) { if (a !== sel) { allKids = false; tab = 'chat'; sel?.files.forEach(f => { f.fresh = false; }); } if (a !== sel || sub) kidForm(false); if (a !== sel || sub !== selSub) $('#msg').value = ''; sel = a; selSub = sub; paintList(); paintPanel(); if (a) focus(sub ? sub.bot : a.bot); else { user = false; overview(); } }
$('#close').onclick = () => { const id = sel?.sid; select(null); $(`.row[data-id="${id}"]`)?.focus({ preventScroll:true }); }; addEventListener('keydown', e => { if (e.key === 'Escape' && sel && !document.querySelector(':popover-open,dialog[open]')) select(null); });
$('#back').onclick = () => { const id = selSub.id; select(sel); $(`[data-sub="${id}"]`)?.focus({ preventScroll:true }); };
$('#again').onclick = () => { const k = selSub, f = $('.kidForm'); select(sel); kidForm(true); f.task.value = k.log.find(e => e.k === 'lead')?.t ?? k.name; };
$('#addKid').onclick = () => kidForm($('.kidForm').hidden); $('#kidCancel').onclick = () => { kidForm(false); $('#addKid').focus(); };
$('.kidForm').onsubmit = async e => { e.preventDefault(); const f = e.target, a = sel, task = f.task.value.trim(), go = f.querySelector('.primary'); if (!task) return f.task.focus(); go.disabled = true; try { await call('POST', `/agents/${a.sid}/subs`, { task, type:f.type.value || null }); f.reset(); kidForm(false); toast(`Asked ${a.name} to start it.`); } catch (x) { toast(x.message); } go.disabled = false; };
$('#home').onclick = () => { user = false; if (sel) select(null); else overview(); };
$('#yes').onclick = () => answer(true); $('#no').onclick = () => answer(false); $('#copy').onclick = () => navigator.clipboard.writeText(sel.attach).then(() => toast('Command copied. Paste it in a terminal.'), () => toast(`Couldn’t copy it. Type: ${sel?.attach}`));
/* a message shows at once, and gives way to the real one when it is in the conversation */
$('.say').onsubmit = async e => { e.preventDefault(); const m = $('#msg'), t = m.value.trim(), a = sel, k = selSub, o = k ?? a; if (!t) return m.focus(); m.value = ''; if (tab !== 'chat') setTab('chat'); const mine = { t, note:'Sending…', at:Date.now(), seen:times(o.log, t) }; o.sent = [...o.sent, mine]; paintPanel(); $('#latest').click();
  try { await call('POST', `/agents/${a.sid}${k ? `/subs/${k.id}` : ''}/send`, { text:t }); mine.note = 'Sent'; } catch (x) { o.sent = o.sent.filter(y => y !== mine); toast(x.message); if ((selSub ?? sel) === o && !m.value) m.value = t; } if ((selSub ?? sel) === o) paintPanel(); };
$('#msg').addEventListener('keydown', e => { if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.keyCode === 229) return; e.preventDefault(); $('.say').requestSubmit(); });
$('.roster input').oninput = paintList; const ros = $('.roster'), lb = $('#listBtn'), wide = () => innerWidth > 960, sync = () => lb.setAttribute('aria-expanded', wide() ? !ros.classList.contains('closed') : ros.classList.contains('open')); lb.onclick = () => { ros.classList.toggle(wide() ? 'closed' : 'open'); sync(); aim(); if (!sel) overview(); }; sync();
/* new agent: what kind of project, one follow-up, the task, and where */
const fresh = $('#fresh form'), pickKind = () => { const p = PROJECTS[fresh.kind.value], box = $('.picks'); box.hidden = $('.tick').hidden = !p; fresh.task.placeholder = p ? p.eg : 'Fix the login page'; box.querySelector('legend').textContent = p?.ask ?? ''; box.querySelector('div').replaceChildren(...(p?.picks ?? []).map(t => { const l = el('label'), i = el('input'); i.type = 'radio'; i.name = 'pick'; i.value = t; l.append(i, t); return l; })); };
function kinds() { $('.kinds').append(...[['', 'General', pics.antennawork], ...Object.entries(PROJECTS).map(([k,p]) => [k, p.name, pics['build-' + k]])].map(([k, name, src]) => { const l = el('label'), i = el('input'), m = new Image(); i.type = 'radio'; i.name = 'kind'; i.value = k; i.defaultChecked = !k; m.src = src; m.alt = ''; l.append(i, m, name); return l; })); $('.kinds').onchange = pickKind; pickKind(); }
/* where the new agent works: type a path or browse. The helper says what each path means */
const dir = fresh.dir, dirs = $('#dirs'), makeBox = $('.make'), makes = () => fresh.make.value === 'yes', pname = fresh.pname, plan = $('#plan'); let found = null, asked = 0, done = false, onDir = -1, pause;
function showDirs(open) { const list = open ? found?.folders ?? [] : []; dirs.hidden = !list.length; dir.setAttribute('aria-expanded', !dirs.hidden); onDir = -1; dir.removeAttribute('aria-activedescendant');
  dirs.replaceChildren(...list.map((f,i) => { const li = el('li'); li.id = 'dir' + i; li.role = 'option'; li.ariaSelected = 'false'; li.append(svg('folder'), f.name); li.onpointerdown = e => e.preventDefault(); li.onclick = () => useFolder(f.label); return li; })); dirs.scrollTop = 0; }
function markRow(list, box, i) { [...list.children].forEach((li,k) => { li.ariaSelected = String(k === i); if (k === i) { li.scrollIntoView({ block:'nearest' }); box.setAttribute('aria-activedescendant', li.id); } }); if (i < 0) box.removeAttribute('aria-activedescendant'); }
async function lookAt(open = false) { clearTimeout(pause); pause = 0; const me = ++asked; let r = null; if (dir.value.trim()) try { r = await call('POST','/folders', { at:dir.value, name:pname.value, make:makes() }); } catch (x) { r = { state:'missing', folders:[], target:null, why:x.message }; }
  if (me !== asked) return; found = r; showDirs(open); paintPlan(); }
function useFolder(path) { dir.value = path; done = false; return lookAt(); }
const unsaid = () => found?.state === 'folder' && !fresh.make.value, target = () => unsaid() ? null : found?.target;
function paintPlan() { const r = found, t = target(), here = r?.state === 'folder', named = here && makes(); makeBox.hidden = !here; $('.pname').hidden = !named;
  const bad = done && !t; plan.classList.toggle('wrong', bad); for (const i of [dir, pname]) i.setAttribute('aria-invalid', bad && !unsaid() && i === (named ? pname : dir));
  plan.textContent = !t ? bad ? unsaid() ? 'Choose Yes or No first.' : r?.why ?? 'Choose a folder first.' : here && !named && !unsaid() ? r.why : '' : !t.exists ? `Koi will create ${t.label}` : !named ? `The agent will work in ${t.label}` : t.label === r.label ? `This folder already has that name, so the agent will work in ${t.label}` : `${t.label} is already there. The agent will work in it.`;
  fresh.querySelector('.go').textContent = t && !t.exists ? 'Create folder and start' : 'Start agent'; }
const soon = open => { asked++; clearTimeout(pause); pause = setTimeout(lookAt, 180, open); };
dir.oninput = () => { done = false; soon(true); }; pname.oninput = () => { done = false; soon(false); }; makeBox.onchange = async () => { done = false; await lookAt(); if (makes()) pname.focus(); };
dir.onchange = pname.onchange = async () => { if (pause) await lookAt(); showDirs(false); if (dir.value.trim() && !unsaid() && (!makes() || pname.value)) { done = true; paintPlan(); } };
dir.onkeydown = e => { const n = dirs.children.length, step = { ArrowDown:1, ArrowUp:-1 }[e.key]; if (step && dirs.hidden) { e.preventDefault(); showDirs(true); } else if (step) { e.preventDefault(); onDir = (onDir + step + n + (onDir < 0 && step < 0 ? 1 : 0)) % n; markRow(dirs, dir, onDir); } else if (e.key === 'Enter' && onDir >= 0) { e.preventDefault(); dirs.children[onDir].click(); } else if (e.key === 'Escape' && !dirs.hidden) { e.preventDefault(); e.stopPropagation(); showDirs(false); } };
$('#fresh').addEventListener('toggle', e => { if (e.newState !== 'open') showDirs(false); else if (dir.value) lookAt(); });
fresh.onsubmit = async e => { e.preventDefault(); const go = fresh.querySelector('.go'), kind = fresh.kind.value || null; go.disabled = true;
  try { if (pause || dir.value.trim() && !found) await lookAt(); const t = target(); if (!t) { done = true; paintPlan(); (unsaid() ? fresh.make[0] : $('.pname').hidden ? dir : pname).focus(); return; }
    const { id } = await call('POST','/agents', { folder:t.label, create:!t.exists, task:brief(fresh.task.value.trim(), kind, fresh.pick && new FormData(fresh).get('pick'), fresh.ask.checked), kind }); fresh.reset(); found = null; done = false; paintPlan(); pickKind(); $('#fresh').hidePopover(); const a = agents.find(x => x.sid === id); if (a) select(a); else wanted = id; } catch (x) { toast(x.message); } finally { go.disabled = false; } };

/* the folder window, like a file manager: one click selects, two open (one tap opens on touch) */
const picker = $('#picker'), rows = $('#rows'), find = $('#pickQ'), RECENT = Symbol('recent'), sort = { by:'name', dir:1 }; let here = null, shown = [], picked = -1, went = 0, trail = [], ahead = []; clickAway(picker);
const above = p => p.startsWith('~/') ? p.slice(0, p.lastIndexOf('/')) : null, whereIs = h => h.state === 'recent' ? RECENT : h.label;
const GLYPH = { Home:'M4 11l8-7 8 7M6 9.500V20h12V9.500M10 20v-6h4v6', Recent:'M12 4a8 8 0 1 0 0 16a8 8 0 0 0 0-16M12 8v4.500l3 2', Documents:'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h4', Music:'M9 18V6l10-2v12M9 18a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0M19 16a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0', Pictures:'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.01', Videos:'M3 7h12v10H3zM15 11l6-4v10l-6-4', Downloads:'M12 4v11M7 11l5 5 5-5M5 20h14', Desktop:'M3 5h18v11H3zM9 20h6M12 16v4', Projects:'M8 7l-5 5 5 5M16 7l5 5-5 5' };
const glyph = n => { const x = el('span','ico'); x.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${GLYPH[n] ?? 'M3 6h6l2 3h10v10H3z'}"/></svg>`; return x; };
const TYPE = [['pic', /\.(png|jpe?g|gif|webp|svg|ico|bmp|heic|mp4|mov|mkv|webm)$/i], ['zip', /\.(zip|gz|tgz|xz|bz2|7z|rar|tar|rpm|deb|iso|jar)$/i], ['code', /\.(m?js|ts|jsx|tsx|py|sh|go|rs|java|c|cpp|h|cs|rb|php|html|css|json|ya?ml|toml|tf|sql|ino)$/i]], MARK = { pic:'M9 21l4-5 3 3 2-2 4 4M19.500 13h.01', zip:'M15 5v2M17 8v2M15 11v2M17 14v2M14.500 19h3v3h-3z', code:'M13 14l-3 3.500 3 3.500M19 14l3 3.500-3 3.500', doc:'M11 15h10M11 19h10M11 23h6' };
const art = f => { const x = el('span','art'), k = f.label ? 'folder' : TYPE.find(([,r]) => r.test(f.name))?.[0] ?? 'doc'; x.classList.add(k); x.innerHTML = f.label ? '<svg viewBox="0 0 32 28" aria-hidden="true"><path class="behind" d="M2 12V5.500A3 3 0 0 1 5 2.500h6.500l3 3.200H27a3 3 0 0 1 3 3V12z"/><path class="front" d="M2 10h28v12.500a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3z"/></svg>' : `<svg viewBox="0 0 32 32" aria-hidden="true"><path class="front" d="M7 3h12l7 7v19H7z"/><path class="fold" d="M19 3v7h7"/><path class="fold" d="${MARK[k]}"/></svg>`; return x; };
const rtf = new Intl.RelativeTimeFormat('en', { numeric:'auto' }), when = at => { const m = (Date.now() - at)/6e4, d = Math.floor(m/1440), [n,u] = m < 60 ? [m,'minute'] : m < 1440 ? [m/60,'hour'] : d < 7 ? [d,'day'] : d < 30 ? [d/7,'week'] : d < 365 ? [d/30,'month'] : [d/365,'year'], t = m < 1 ? 'just now' : rtf.format(-Math.floor(n), u); return t[0].toUpperCase() + t.slice(1); };
const weigh = f => { if (f.label) return f.items == null ? '' : `${f.items} item${f.items === 1 ? '' : 's'}`; let n = f.size, u = 0; while (n >= 1000 && u < 4) { n /= 1000; u++; } return `${u && n < 100 ? +n.toFixed(1) : Math.round(n)} ${['bytes','kB','MB','GB','TB'][u]}`; };
function pick(i) { picked = i; markRow(rows, rows, i); const to = shown[i]?.label ?? (here.state === 'recent' ? '' : here.label); $('#pickOn').textContent = to; $('#pickYes').disabled = !to; }
function drawRows(mark) { const q = find.value.trim().toLowerCase(), f = { name:x => x.name.toLowerCase(), size:x => x.items ?? x.size ?? 0, at:x => -x.at }[sort.by], order = l => { const out = l.filter(x => x.name.toLowerCase().includes(q)); return sort.by === 'name' && sort.dir > 0 || here.state === 'recent' && sort.by === 'name' ? out : out.sort((x,y) => sort.dir*(f(x) < f(y) ? -1 : f(x) > f(y) ? 1 : 0)); }; shown = order(here.folders); const files = order(here.files);
  for (const b of document.querySelectorAll('.head button')) { const on = b.dataset.by === sort.by; b.setAttribute('aria-pressed', on); b.classList.toggle('down', on && sort.dir < 0); }
  rows.replaceChildren(...[...shown, ...files].map((f,i) => { const li = el('li'), t = el('span','when',when(f.at)); li.id = 'row' + i; li.role = 'option'; li.title = f.name; t.title = new Date(f.at).toLocaleString(); li.append(art(f), el('span','name',f.name), el('span','size',weigh(f)), t); if (!f.label) { li.ariaDisabled = 'true'; return li; } li.onclick = e => e.pointerType === 'touch' ? browse(f.label) : pick(i); li.ondblclick = () => browse(f.label); return li; }));
  const none = $('.main .none'); none.hidden = rows.children.length > 0; none.textContent = q ? 'Nothing here has that name.' : here.state === 'recent' ? 'Folders you use will show up here.' : 'This folder is empty.'; rows.scrollTop = 0; pick(mark ? shown.findIndex(f => f.label === mark) : -1); }
async function browse(to, { mark, step } = {}) { const me = ++went; let r; try { r = await call('POST','/folders', to === RECENT ? { recent:true } : { at:to, files:true }); } catch (x) { r = { why:x.message }; } if (me !== went) return; if (!r.files) { if (!here && to !== '~') return browse('~'); $('#pickOn').textContent = r.why; return; }
  if (here && !step && whereIs(here) !== whereIs(r)) { trail.push(whereIs(here)); ahead = []; } else if (step && here) { (step < 0 ? trail : ahead).pop(); (step < 0 ? ahead : trail).push(whereIs(here)); }
  if (!mark && here?.label.startsWith(r.label + '/')) mark = r.label + '/' + here.label.slice(r.label.length + 1).split('/')[0]; here = r; findOpen(false); const recent = r.state === 'recent', steps = r.label.split('/'), path = !recent && r.label[0] === '~' ? steps.map((n,i) => [i ? n : 'Home', steps.slice(0, i + 1).join('/')]) : [[r.label, whereIs(r)]];
  const button = (name, at, on, icon) => { const b = el('button'), li = el('li'); b.type = 'button'; if (icon) b.append(glyph(name)); b.append(el('span','',name)); if (on) b.setAttribute('aria-current', 'true'); b.onclick = () => browse(at); li.append(b); return li; };
  $('.crumbs ol').replaceChildren(...path.map(([n,at],i) => button(n, at, i === path.length - 1, !i))); $('.crumbs ol').scrollLeft = 1e5; const [home, ...rest] = r.places; $('.places').replaceChildren(...[home, { name:'Recent', label:RECENT }, ...rest].map(p => button(p.name, p.label, p.label === whereIs(r), true)));
  $('#pickBack').disabled = !trail.length; $('#pickFwd').disabled = !ahead.length; drawRows(mark); }
function findOpen(on) { find.hidden = !on; find.value = ''; $('#pickFind').setAttribute('aria-expanded', on); }
find.oninput = () => drawRows(); find.onkeydown = e => { if (e.key === 'Escape') { findOpen(false); drawRows(); rows.focus(); } else if (e.key === 'Enter') { if (shown.length) browse(shown[0].label).then(() => rows.focus()); } else if (e.key === 'ArrowDown') { rows.focus(); if (shown.length) pick(0); } else return; e.preventDefault(); e.stopPropagation(); };
$('#pickFind').onclick = () => { findOpen(find.hidden); drawRows(); (find.hidden ? rows : find).focus(); }; $('.head').onclick = e => { const by = e.target.dataset.by; if (!by) return; sort.dir = sort.by === by ? -sort.dir : 1; sort.by = by; drawRows(shown[picked]?.label); };
rows.onkeydown = e => { if (!here) return; const n = shown.length, step = { ArrowDown:1, ArrowUp:-1 }[e.key], up = above(here.label); if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) { findOpen(true); find.focus(); return; } if (step && n) pick(picked < 0 ? step > 0 ? 0 : n - 1 : Math.max(0, Math.min(n - 1, picked + step))); else if (e.key === 'Enter') { if (picked >= 0) browse(shown[picked].label); else $('#pickYes').click(); } else if (e.key === 'Backspace' && up) browse(up); else if (!step) return; e.preventDefault(); };
$('#pickBack').onclick = () => browse(trail.at(-1), { step:-1 }); $('#pickFwd').onclick = () => browse(ahead.at(-1), { step:1 }); $('#pickX').onclick = $('#pickNo').onclick = () => picker.close(); $('#pickYes').onclick = () => { const to = here && $('#pickOn').textContent; if (!to) return; picker.close(); useFolder(shown[picked]?.label ?? here.label); };
$('#browse').onclick = async () => { showDirs(false); here = null; trail = []; ahead = []; findOpen(false); rows.replaceChildren(); picker.showModal(); if (dir.value.trim() && (!found || pause)) await lookAt(); if (found?.state === 'folder') { const up = above(found.label); return browse(up ?? found.label, { mark:up && found.label }); } const last = await call('GET','/folders').catch(() => []); browse(above(last[0]?.label ?? '') ?? '~'); };

/* stop and remove: a busy agent has to be stopped first */
let toastT; function toast(text, label, act) { const t = $('.toast'); t.replaceChildren(el('span','',text)); if (label) { const b = el('button','',label); b.onclick = () => { t.hidden = true; act(); }; t.append(b); } t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => { t.hidden = true; }, 7000); }
async function stop(a) { a.stopping = true; toast(`Stopping ${a.name}…`); try { await call('POST', `/agents/${a.sid}/stop`); } catch (e) { a.stopping = false; toast(e.message); } }
async function stopSub(a, k) { k.stopping = true; try { await call('POST', `/agents/${a.sid}/subs/${k.id}/stop`); toast(`Asked ${a.name} to stop ${k.name}.`); } catch (e) { k.stopping = false; toast(e.message); } }
/* leaves at once, but the helper only hears about it after the time to undo is over */
function remove(a) {
  if (!agents.includes(a)) return; if (busy(a)) return toast(`${a.name} is still working. Stop it before you remove it.`, 'Stop it', () => stop(a));
  const l = { data:a.data }, id = a.sid, back = text => { if (leaving.get(id) !== l) return; clearTimeout(l.timer); leaving.delete(id); apply(l.data); settle(); if (text) toast(text); };
  l.go = async more => { l.sent = true; try { await call('POST', `/agents/${id}/remove`, {}, more); l.timer = setTimeout(back, 10000); } catch (e) { back(e.message); } }; l.timer = setTimeout(l.go, 7000); leaving.set(id, l); removeAgent(a); shape = true; settle(); toast(`${a.name} removed.`, 'Undo', () => { if (!l.sent) back(); });
}
addEventListener('pagehide', () => leaving.forEach(l => { if (!l.sent) { clearTimeout(l.timer); l.go({ keepalive:true }); } }));
async function removeSub(a, k) { const at = a.subs.indexOf(k); if (at < 0) return; try { await call('POST', `/agents/${a.sid}/subs/${k.id}/remove`); } catch (e) { return toast(e.message); } if (!a.subs.includes(k)) return; if (selSub === k) select(a); drop(k.bot); a.subs.splice(a.subs.indexOf(k), 1); shape = true; settle(); toast(`${k.name} removed.`); }
$('#stop').onclick = () => selSub ? stopSub(sel, selSub) : stop(sel); $('#remove').onclick = () => selSub ? removeSub(sel, selSub) : remove(sel);

/* looks */
const LOOKS = { clay:'Clay', sketch:'Sketch', night:'Night' };
function look(k) { document.body.dataset.look = k; M.setLook(scene, k); const n = k === 'night', s = k === 'sketch'; hemi.color.set(n ? C.glacier : C.white); hemi.groundColor.set(n ? C.ink : s ? C.white : C.glacier); hemi.intensity = n ? .34 : s ? 1.5 : 1.45; lantern.intensity = n ? 9 : 0; sun.color.set(n ? C.glacier : C.white); sun.intensity = n ? .8 : s ? 2.1 : 1.85; fill.intensity = n ? .3 : s ? 0 : .45; halos.forEach(h => { h.opacity = n ? .5 : 0; h.visible = n; }); hWarm.opacity = n ? .16 : 0; hOrange.visible = k !== 'sketch'; if (!n) hOrange.opacity = .0; selRing.material.color.set(n ? C.glacier : C.deep); agents.forEach(a => [a.bot, ...a.subs.map(s => s.bot)].forEach(b => b.z.forEach(z => z.material.color.set(n ? C.glacier : C.deep)))); document.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.choice === k)); }
Object.entries(LOOKS).forEach(([k,t]) => { const b = el('button','',t); b.dataset.choice = k; b.onclick = () => { look(k); memory.look = k; remember(); }; $('.seg').append(b); });

setInterval(() => { if (sel && !document.hidden) paintPanel(); }, 30000);

/* ================= animation ================= */
const damp = (a, b, k, dt) => a + (b-a)*(1 - Math.exp(-k*dt)); let clock = 0;
function pose(b, dt) {
  const m = b.path && b.path.go >= 0 ? 'walk' : b.path ? (b.s === 'rest' ? 'work' : 'rest') : b.s, t = b.still ? b.t : (b.t += dt), k = 1 - Math.exp(-12*dt), set = (o, ax, val) => { o.rotation[ax] += (val - o.rotation[ax])*k; }; const live = !calm.matches && !paused;
  const rest = m === 'rest'; b.shut.visible = rest; b.eyes.visible = !rest; const T = live ? t : 0; let bob = 0;
  if (m === 'work' && b.hammer) { const q = (T*1.5) % 1, hit = q < .7 ? -1.1 - q*1.7 : -2.29 + (q - .7)*3.97; bob = q > .9 ? .02 : 0; set(b.aL,'x', live ? hit : -1.6); set(b.aR,'x',-.55); set(b.aR,'z',.3); set(b.aL,'z',.1); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',.06); set(b.headG,'y',Math.sin(T*.5)*.12); set(b.headG,'z',0); set(b.top,'x', q > .7 ? .12 : 0); }
  else if (m === 'work') { bob = Math.sin(T*3)*.015; set(b.aL,'x',-1.15 + Math.sin(T*17)*.16); set(b.aR,'x',-1.15 + Math.cos(T*17)*.16); set(b.aL,'z',.22); set(b.aR,'z',-.22); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',.1); set(b.headG,'y',Math.sin(T*.6)*.16); set(b.headG,'z',0); set(b.top,'x',0); }
  else if (rest) { bob = Math.sin(T*1.5)*.02; set(b.aL,'x',-.3); set(b.aR,'x',-.3); set(b.aL,'z',-.25); set(b.aR,'z',.25); set(b.L,'x',-1.4); set(b.R,'x',-1.4); set(b.headG,'x',.12); set(b.headG,'y',0); set(b.headG,'z',.2); set(b.top,'x',-.22); }
  else if (m === 'need') { bob = Math.abs(Math.sin(T*4.5))*.12; set(b.aL,'x',0); set(b.aR,'x',0); set(b.aL,'z',-.3); set(b.aR,'z',2.55 + Math.sin(T*9)*.35); set(b.L,'x',0); set(b.R,'x',0); set(b.headG,'x',-.08); set(b.headG,'y',0); set(b.headG,'z',Math.sin(T*4.5)*.08); set(b.top,'x',0); }
  else { const s = Math.sin(T*11); bob = Math.abs(s)*.05; b.L.rotation.x = s*.7; b.R.rotation.x = -s*.7; b.aL.rotation.x = -s*.6; b.aR.rotation.x = s*.6; set(b.aL,'z',-.12); set(b.aR,'z',.12); set(b.headG,'x',0); set(b.headG,'y',0); set(b.headG,'z',s*.04); set(b.top,'x',.06); }
  b.top.position.y = bob; if (m === 'need') { b.L.position.y = b.R.position.y = .31 + bob; } else b.L.position.y = b.R.position.y = .31; b.eyes.scale.y = live && (T % 4.3) > 4.18 ? .12 : 1; b.eyes.position.y = b.eyes.scale.y < 1 ? 1.0 : 0;
  const z = rest && live; b.z.forEach((s,i) => { s.visible = rest; const q = z ? ((T*.38 + i*.5) % 1) : .4 + i*.3; s.position.copy(b.g.position).add(v.set((.55 + q*.4)*b.scale, (1.45 + q*.8)*b.scale + .1, 0)); s.scale.setScalar((.22 + q*.26)*b.scale); s.material.opacity = Math.sin(q*Math.PI); });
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
  for (const a of agents) { a.pos.lerp(a.to, 1 - Math.exp(-7*dt)); a.pop = Math.min(1, a.pop + dt*1.7); const e = 1 - (1-a.pop)**3, s = Math.max(.001, e + Math.sin(a.pop*Math.PI)*.08); a.g.position.copy(a.pos); a.g.scale.setScalar(s);
    span(a, e); shelfStep(a, dt); siteStep(a, dt);
    const need = a.s === 'need'; a.bang.visible = a.beam.visible = need; if (need) { a.bang.position.y = 2.55 + (live ? Math.abs(Math.sin(clock*3))*.25 : 0); a.bang.rotation.y = live ? Math.sin(clock*1.6)*.5 : 0; const q = live ? (clock*.6) % 1 : 0; a.beam.scale.set(1 + q*.16, 1 + q*.16, 1); a.beam.material.opacity = 1 - q; }
    step(a.bot, dt); a.bot.g.scale.setScalar(Math.max(.001, e)*a.bot.scale); for (const x of a.subs) step(x.bot, dt); }
  if (extra) { extra.step(dt, live ? clock : 0, live); span(extra, 1); }
  const h = sel || hover; selRing.visible = !!h; if (h) { selRing.position.set(h.pos.x, h.pos.y + .03, h.pos.z); selRing.scale.set(h.r-.2, h.r-.2, 1); selRing.material.opacity = sel === h ? 1 : .45; }
  if (live) { sky.children.forEach((c,i) => { const b = c.userData.base; c.position.set(b[0] + Math.sin(clock*.05 + i)*3, b[1] + Math.sin(clock*.3 + i)*.25, b[2]); }); } else sky.children.forEach(c => c.position.set(...c.userData.base));
  pondKoi.forEach((k,i) => { const t = (live ? clock : 0)*(.42 + i*.07) + i*2.1, R = .72 + i*.14; k.position.set(Math.sin(t)*R, .14, Math.cos(t)*R); k.rotation.y = t + Math.PI/2; M.swim(k, live ? clock*6 + i : i); });
  skyKoi.forEach((k,i) => { const t = (live ? clock : 0)*.045*(i%2 ? -1 : 1) + i*1.7, R = bound.r*(.95 + i*.12) + 3; k.position.set(bound.c.x + Math.sin(t)*R, -3.2 - i*.9 + (live ? Math.sin(clock*.5 + i)*.4 : 0), bound.c.z + Math.cos(t)*R); k.rotation.y = t + (i%2 ? -1 : 1)*Math.PI/2; M.swim(k, live ? clock*2.6 + i : i); });
  for (let i = ghosts.length; i--;) { const h = ghosts[i]; h.k -= dt*3; if (h.k <= 0) { h.g.removeFromParent(); ghosts.splice(i,1); } else h.g.scale.setScalar(h.k); }
  if (goal.follow && sel && !user) { const b = selSub ? selSub.bot : sel.bot; goal.t.copy(!selSub && b.s !== 'rest' && !b.path ? sel.pos : b.g.position); if (!selSub && b.s !== 'rest' && !b.path && sel.nook) { goal.t.x += Math.sin(sel.nook.t)*1.7; goal.t.z += Math.cos(sel.nook.t)*1.7; } goal.t.y += selSub ? .4 : .6; goal.on = true; }
  if (goal.on) { const dir = v.subVectors(cam.position, ctl.target), d = dir.length(); ctl.target.lerp(goal.t, 1 - Math.exp(-4.2*dt)); cam.position.copy(ctl.target).addScaledVector(dir.normalize(), damp(d, goal.d, 4.2, dt)); if (!goal.follow && ctl.target.distanceTo(goal.t) < .01 && Math.abs(d - goal.d) < .02) goal.on = false; }
  shift.x = damp(shift.x, shift.gx, 5, dt); shift.y = damp(shift.y, shift.gy, 5, dt); cam.setViewOffset(innerWidth, innerHeight, shift.x, shift.y, innerWidth, innerHeight); ctl.update(); tags();
}
function tags() { // names follow their islands and step aside when they would overlap
  const F = free(), dir = w.subVectors(cam.position, ctl.target).setY(0).normalize(), used = [], heads = agents.map(a => { v.copy(a.bot.g.position); v.y += 1.25; const d = v.distanceTo(cam.position); v.project(cam); return [(v.x+1)/2*innerWidth, (1-v.y)/2*innerHeight, a, .55/(d*Math.tan(cam.fov*Math.PI/360))*innerHeight/2]; }); { if (extra) { v.copy(extra.pos); v.y += 2.1; const d = v.distanceTo(cam.position), k = innerHeight/2/(d*Math.tan(cam.fov*Math.PI/360)); v.project(cam); heads.push([(v.x+1)/2*innerWidth, (1-v.y)/2*innerHeight, null, 1.5*k]); } for (const a of agents) if (a.shelf) { a.shelf.userData.top.getWorldPosition(v); v.y += .35; const D = v.distanceTo(cam.position); v.project(cam); heads.push([(v.x+1)/2*innerWidth, (1-v.y)/2*innerHeight, null, .5*innerHeight/2/(D*Math.tan(cam.fov*Math.PI/360))]); } } const rank = a => a === sel ? 0 : a.s === 'need' ? 1 : a === hover ? 2 : a.s === 'work' ? 3 : 4;
  for (const a of [...agents].sort((x,y) => rank(x)-rank(y) || x.id-y.id)) { v.copy(a.pos).addScaledVector(dir, a.r + .15); v.y -= .35; v.project(cam); let x = (v.x+1)/2*innerWidth; const y = (1-v.y)/2*innerHeight; if (!a.wide) { a.tag.classList.remove('min','mid'); a.wide = [a.tag.offsetWidth]; a.tag.classList.add('mid'); a.wide.push(a.tag.offsetWidth, 24); }
    const off = x < F.L - 10 || x > innerWidth - F.R + 10, far = (agents.length > 8 || sel) && a !== sel && a !== hover && a.s !== 'need'; let lv = far ? 1 : 0, ww, X; const bump = pad => used.some(u => Math.abs(u[0]-X) < (u[2]+ww)/2 + pad && Math.abs(u[1]-y) < 34);
    const face = pad => heads.some(h => h[2] !== a && Math.abs(h[0]-X) < ww/2 + h[3] + pad && Math.abs(h[1]-y-8) < h[3] + 14);
    find: for (;; lv++) { ww = a.wide[lv]; for (const nudge of lv === 2 ? [0] : [0,-.3,.3,-.55,.55]) { X = Math.min(innerWidth - F.R - ww/2 - 8, Math.max(F.L + ww/2 + 8, x + nudge*ww)); if (lv === 2 || !bump(4) && !face(0)) break find; } } x = X; const clash = lv === 2 && (bump(2) || face(0)); a.tag.classList.toggle('mid', lv === 1); a.tag.classList.toggle('min', lv === 2); if (!clash && !off) used.push([x, y, ww]); a.tag.dataset.lv = lv; a.tag.style.transform = `translate(${Math.round(x - ww/2)}px,${Math.round(y - 4)}px)`; a.tag.style.visibility = v.z > 1 || y < 70 || off || clash ? 'hidden' : 'visible'; a.xy = [x, y, ww]; }
  for (const a of agents) { const t = a.ftag, n = a.files.length, busy = agents.length > 10 && a !== sel && a !== hover; let show = !!a.shelf && !busy; if (show) { a.shelf.userData.top.getWorldPosition(v); v.addScaledVector(dir, shelfSize(a) + .1); v.y -= .3; v.project(cam); const x = (v.x+1)/2*innerWidth, y = (1-v.y)/2*innerHeight; show = v.z < 1 && y > 70 && x > F.L + 24 && x < innerWidth - F.R - 24 && !used.some(u => Math.abs(u[0]-x) < (u[2]+52)/2 && Math.abs(u[1]-y) < 32); if (show) { used.push([x,y,52]); t.style.transform = `translate(${Math.round(x)}px,${Math.round(y - 4)}px) translateX(-50%)`; const fresh = a.files.some(f => f.fresh), k = n + '|' + fresh; if (t.dataset.k !== k) { t.dataset.k = k; t.lastChild.textContent = n; t.classList.toggle('fresh', fresh); t.title = `${howMany(a.files)} from ${a.name}`; } } } t.style.visibility = show ? 'visible' : 'hidden'; }
}
gl.shadowMap.autoUpdate = false; let beat = 0; const casts = () => { gl.shadowMap.needsUpdate = beat++ % (agents.length > 10 ? 4 : agents.length > 5 ? 2 : 1) === 0; };
let last = 0; function loop(t) { const raw = (t - last)/1000; last = t; if (window.__hold) return; const dt = Math.min(.05, raw); tick(dt); casts(); gl.render(scene, cam); if (raw < .5 && ++frames > 30) { slow = slow*.95 + raw*.05; if (slow > .03 && quality > 1) { quality = 1; gl.setPixelRatio(1); gl.setSize(innerWidth, innerHeight); sun.shadow.mapSize.set(1024,1024); sun.shadow.map?.dispose(); sun.shadow.map = null; frames = 0; slow = 0; } } }

portraits(); kinds(); resize(); look(LOOKS[memory.look] ? memory.look : 'clay'); layout(true); resize(); addEventListener('resize', resize); document.fonts?.ready.then(() => { agents.forEach(a => { a.wide = 0; }); extra?.sign.userData.draw(); }); gl.setAnimationLoop(loop);
connect({ all:l => receive(() => takeAll(l)), agent:d => receive(() => { apply(d); settle(); }), gone:id => receive(() => { gone(id); settle(); }), down:status });
/* for the tests */
window.app = { get agents() { return agents; }, get sel() { return sel; }, get sub() { return selSub; }, get ready() { return ready; }, hub, extra, cam, spot, crosses, select, openFiles, remove };
