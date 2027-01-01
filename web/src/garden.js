// The resting island: a small garden around the pond, with places to sit, lean back and sleep. Everything here is measured from the middle of the island.
import * as THREE from 'three';
import { mergeGeometries } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
import * as M from './models.js';
const { C, mesh, part, rb, cyl, ball } = M, { sin, cos, hypot, PI } = Math, RAD = PI/180, WATER = 1.5, STONES = 1.82, FIRST = 3.05, NEXT = 2.15, EDGE = 2, CROWN = .9, WIDE = .36, SLIM = .28, SEATS = 14, LAMP = 205*RAD, TURN = PI/2;
const cone = (r, h, n) => new THREE.ConeGeometry(r, h, n), wrap = a => Math.atan2(sin(a), cos(a)), front = a => cos(a) < -1e-9 ? wrap(a + PI) : wrap(a);

/* ---------- models ---------- */
/* water lilies, in two groups at the edge of the pond: the koi swim past them */
export const lilies = () => [[143,1.24,.215,C.white],[126,1.29,.15],[160,1.31,.13],[318,1.25,.205,C.peach],[335,1.3,.15],[302,1.32,.12]].map(([a, d, r, flower], i) => ({ x:sin(a*RAD)*d, z:cos(a*RAD)*d, r, flower, turn:a*RAD + 2.4*i }));
function lily({ x, z, r, flower, turn }, i) {
  const pad = (R, h) => { const s = new THREE.Shape(); s.moveTo(R*.1, 0); s.absarc(0, 0, R, .3, 2*PI - .3, false); s.lineTo(R*.1, 0); return new THREE.ExtrudeGeometry(s, { depth:h, bevelEnabled:false, curveSegments:28 }); }, flat = [-PI/2, 0, turn];
  return [part(pad(r, .022), C.leafDeep, [x,.066,z], flat), part(pad(r*.88, .01), C.leaf, [x,.081,z], flat), ...(flower ? [[9,.07,1.12,1],[7,.045,.72,.85],[5,.02,.35,.65]].flatMap(([n, out, lean, k]) => Array.from({ length:n }, (_, j) => { const a = j/n*2*PI + out*9; return part(M.petal(.17*k), flower, [x + sin(a)*out*.6, .1, z + cos(a)*out*.5], [lean, a, 0, 'YXZ']); })).concat(part(ball(.036, 10), C.orange, [x,.15,z])) : [])];
}
const pool = c => part(cyl(WATER + .1, WATER + .1, .05, 48), c, [0,.03,0]);
const MODELS = {
  pond: () => [part(cyl(WATER + .1, WATER + .1, .05, 48), C.glacier, [0,.03,0]), 
    ...lilies().flatMap(lily)],
  lagoon: () => [pool(C.glacier), part(cyl(1.28, 1.28, .05, 40), '#c3e2f3', [0,.04,0]), part(ball(.62, 20), C.cream, [0,.02,0], [0,0,0], [1,.3,.86]), ...M.PROPS.palm().map(g => g.scale(.95, .95, .95).translate(-.05, .14, 0)), part(rb(.5, .07, .24, .03), C.orange, [.86,.1,.5], [0,.6,0]), part(rb(.06, .5, .06, .02), C.ink, [.86,.34,.5]), part(cone(.2, .44, 3), C.white, [.86,.42,.5])],
  ice: () => [pool('#c3e2f3'), part(cyl(1.42, 1.42, .05, 44), C.white, [0,.035,0]), part(cyl(1.3, 1.3, .05, 44), C.wash, [0,.045,0]), ...[[.5,.2,.9],[-.45,.5,.6],[-.2,-.7,.7]].map(([x, z, l], i) => part(rb(l, .012, .03, .005), C.white, [x,.074,z], [0,i*1.1,0])), ...M.PROPS.snowman().map(g => g.scale(1.05, 1.05, 1.05).translate(0, .05, -.1))],
  fire: () => [pool(C.cream), ...M.PROPS.campfire().map(g => g.scale(1.7, 1.7, 1.7).translate(0, .04, 0))],
  launch: () => [pool(C.stone), part(cyl(1.25, 1.35, .12, 40), C.white, [0,.08,0]), ...[0,1,2,3].map(i => part(rb(.5, .02, .12, .01), C.orange, [sin(i*TURN)*.95,.15,cos(i*TURN)*.95], [0,i*TURN + TURN,0])), ...M.PROPS.rocket().map(g => g.scale(1.25, 1.25, 1.25).translate(0, .1, 0))],
  plaza: () => [pool(C.glacier), part(cyl(1.3, 1.3, .05, 40), '#8cc3e0', [0,.04,0]), part(cyl(.5, .62, .3, 20), C.white, [0,.15,0]), part(cyl(.74, .5, .12, 24), C.white, [0,.72,0]), part(cyl(.12, .16, .7, 12), C.stone, [0,.45,0]), part(cyl(.66, .66, .03, 24), C.glacier, [0,.79,0]), part(cyl(.34, .22, .09, 18), C.white, [0,1.16,0]), part(cyl(.07, .1, .4, 10), C.stone, [0,.96,0]), part(ball(.13, 14), C.orange, [0,1.3,0])],
  /* light water for the moon, deep water for the sun: it turns with them */
  water: () => [half('#8cc3e0', 0), half('#c3e2f3', PI)],
  sand: () => [2.3, 2.42, 2.54].map(R => part(new THREE.TorusGeometry(R, .02, 5, 90), C.white, [0,.012,0], [PI/2,0,0], [1,1,.5])),
  lantern: () => [part(cyl(.2, .27, .16, 8), C.stone, [0,.08,0]), part(cyl(.09, .1, .5, 8), C.stone, [0,.4,0]), part(rb(.42, .3, .42, .04), C.cream, [0,.78,0]), part(cone(.46, .28, 4), C.ink, [0,1.07,0], [0, PI/4, 0]), part(ball(.065), C.orange, [0,1.24,0])],
  bed: () => [part(rb(1.52, .12, 2.5, .05), C.peach, [0,.07,0]), part(rb(1.4, .17, 2.36, .08), C.white, [0,.2,0]), part(rb(.96, .17, .5, .08), C.wash, [0,.33,-.82], [.12,0,0])],
  cover0: () => cover(C.glacier), cover1: () => cover(C.peach),
  chair: () => [part(rb(.86, .09, 1, .04), C.glacier, [0,.3,.33]), part(rb(.86, .09, 1.12, .04), C.glacier, [0,.72,-.42], [.85,0,0]), part(rb(.5, .12, .22, .05), C.white, [0,1.09,-.7], [.85,0,0]), ...[-1,1].flatMap(q => [part(cyl(.035, .035, .34, 8), C.ink, [q*.36,.15,.72]), part(cyl(.035, .035, .34, 8), C.ink, [q*.36,.15,-.02]), part(cyl(.03, .03, .86, 8), C.ink, [q*.36,.42,-.72], [-.28,0,0])])],
  parasol: () => [part(cyl(.2, .24, .07, 14), C.stone, [0,.035,0]), part(cyl(.032, .032, 2, 8), C.ink, [0,1,0]), ...Array.from({ length:8 }, (_, i) => part(new THREE.SphereGeometry(1.02, 4, 5, i*PI/4, PI/4, 0, .92), i % 2 ? C.white : C.orange, [0,1.12,0])), part(ball(.05), C.ink, [0,2.15,0])],
  tree: () => [...M.PROPS.tree(), ...[[.3,.12,C.orange],[.16,.32,C.white],[-.2,.28,C.peach]].flatMap(([x, z, c]) => [part(cyl(.012, .012, .2, 5), C.deep, [x,.1,z]), part(ball(.07), c, [x,.22,z])])],
  /* the paper of the lamps, bright at night */
  shine: () => [part(rb(.25, .36, .25, .05), C.peach, [0,.26,0])], shineBig: () => [part(rb(.43, .27, .43, .04), C.peach, [0,.78,0])],
  lamp: () => [part(rb(.28, .05, .28, .02), C.ink, [0,.03,0]), part(rb(.24, .4, .24, .05), C.cream, [0,.26,0]), part(rb(.29, .045, .29, .02), C.ink, [0,.48,0])],
  table: () => [part(cyl(.46, .46, .07, 26), C.white, [0,.33,0]), part(cyl(.1, .16, .28, 10), C.ink, [0,.15,0]), part(ball(.12, 12), C.orange, [.08,.45,-.06], [0,0,0], [1,.85,1]), part(cyl(.05, .04, .07, 10), C.glacier, [-.2,.4,.08]), part(cyl(.05, .04, .07, 10), C.glacier, [.2,.4,.2])],
  mat0: () => mat(C.glacier), mat1: () => mat(C.peach),
  rug: () => [part(rb(2.7, .04, 1.75, .02), C.cream, [0,.02,0]), part(rb(2.5, .045, 1.55, .02), C.white, [0,.022,0]), ...rugSpots.map(([x, z], i) => part(cyl(.29, .31, .1, 16), i % 2 ? C.peach : C.glacier, [x,.08,z]))]
};
[C.peach, C.glacier, C.white].forEach((c, i) => { MODELS['bag' + i] = () => [part(ball(.62, 24), c, [0,.2,0], [0,0,0], [1,.52,1]), part(ball(.5, 22), c, [0,.42,-.26], [.35,0,0], [1,.8,.5])]; });
const half = (c, turn) => { const s = new THREE.Shape(), R = 1.2; s.absarc(0, 0, R, 0, PI, false); s.absarc(-R/2, 0, R/2, PI, 0, false); s.absarc(R/2, 0, R/2, PI, 0, true); return part(new THREE.ShapeGeometry(s, 20), c, [0,.061,0], [-PI/2, 0, turn]); };
const cover = c => [part(rb(1.46, .1, 1.42, .05), c, [0,.285,.5]), part(rb(1.47, .11, .22, .05), C.white, [0,.295,-.2])], mat = c => [part(rb(.96, .16, .96, .08), c, [0,.09,0])];
/* the same cover, over a robot */
const over = c => mesh('over-' + c, () => [part(rb(1.44, .62, 1.3, .27), c, [0,.34,.36], [.17,0,0]), part(rb(1.45, .17, .24, .085), C.white, [0,.7,-.25], [.17,0,0])]);
const SHINE = { lamp:'shine', lantern:'shineBig' }, rugSpots = [-.86, 0, .86].flatMap(x => [[x,-.42],[x,.42]]);
/* flat stones around the water, with the lantern in the gap at the back. The first ones are at the back, so the pond stays easy to see */
const seatAngle = i => LAMP + (i % 2 ? -1 : 1)*((i >> 1) + 1)*2*PI/(SEATS + 1);

/* ---------- what stands where ---------- */
/* b a bean bag, B a bed, c a deck chair, P a low table for two. Seats: where a robot's feet are, how it rests, and the middle of its body */
const SETS = {
  b: { blocks:[[0,0,0,0,.6]], seats:[[0,.3,0,0,'sit',0]] },
  B: { blocks:[[0,0,.7,1.19,.06]], seats:[[0,.4,.6,0,'sleep',-.75]] },
  c: { blocks:[[0,-.05,.4,.85,.05]], seats:[[0,.28,.45,0,'lean',-.45]] },
  P: { blocks:[[0,0,1.48,.42,.06]], seats:[[-1.05,-.06,0,.3,'floor',0],[1.05,-.06,0,-.3,'floor',0]] }
};
const ring0 = [['b',335],['c',150],['B',95],['P',208],['b',50],['B',275]], kinds = k => ('PbBcb'.repeat(k) + (k > 1 ? 'PbBcb' : 'PbBcBb')).split('');
const world = (o, x, z) => [o.x + x*cos(o.yaw) + z*sin(o.yaw), o.z - x*sin(o.yaw) + z*cos(o.yaw)];
const gap = (b, x, z) => { const dx = x - b.x, dz = z - b.z, p = Math.abs(dx*cos(b.yaw) - dz*sin(b.yaw)) - b.hx, q = Math.abs(dx*sin(b.yaw) + dz*cos(b.yaw)) - b.hz; return hypot(Math.max(p,0), Math.max(q,0)) + Math.min(0, Math.max(p,q)) - b.r; };
const meet = (a, b) => { for (let i = -5; i <= 5; i++) for (let j = -5; j <= 5; j++) { const [x, z] = world(a, i/5*(a.hx + a.r*.7), j/5*(a.hz + a.r*.7)); if (gap(b, x, z) < 0) return true; } return false; };
const block = (o, x, z, hx, hz, r) => { const [X, Z] = world(o, x, z); return { x:X, z:Z, yaw:o.yaw, hx, hz, r, of:o.of }; };
let made = 0;
function unit(kind, a, R, n) {
  const yaw = kind === 'P' ? front(a) : kind === 'B' ? front(a - PI/2) : .25 - .5*sin(a), o = { kind, n, x:sin(a)*R, z:cos(a)*R, yaw }, out = sin(a - yaw) < 0 ? -1 : 1, S = SETS[kind], extra = [];
  o.models = { b:[['bag' + n % 3, 0, 0, 0]], B:[['bed', 0, 0, 0],['cover' + n % 2, 0, 0, 0],['lamp', out*.93, -.5, .2]], c:[['chair', 0, 0, 0]], P:[['table', 0, 0, 0],['mat0', -1.05, 0, .3],['mat1', 1.05, 0, -.3]] }[kind];
  if (kind === 'B') { extra.push([out*.93, -.5, 0, 0, .15]); o.lamp = world(o, out*.93, -.5); } if (kind === 'c') { const tree = n % 2, q = -out; o.models.push(tree ? ['tree', q*.8, -.85, 1] : ['parasol', q*.68, -.8, .3]); extra.push(tree ? [q*.8, -.85, 0, 0, .14] : [q*.68, -.8, 0, 0, .18]); }
  o.blocks = [...S.blocks, ...extra].map(b => block(o, ...b)); o.places = S.seats.map(([x, y, z, t, pose, m]) => { const [X, Z] = world(o, x, z), f = yaw + t; return { x:X, y, z:Z, yaw:f, pose, of:o.of, unit:o, mid:[X + sin(f)*m, Z + cos(f)*m] }; }); return o;
}
/* the same space between all neighbours of a ring, wide enough to walk through: from the angle each one takes up */
function spread(l, R) {
  const n = l.length; let at = l.map((_, i) => 200*RAD + i/n*2*PI); const side = (k, a, i) => { let lo = 0, hi = 0; for (const b of unit(k, a, R, i).blocks) for (const [p, q] of [[1,1],[1,-1],[-1,1],[-1,-1]]) { const [x, z] = world(b, p*(b.hx + b.r), q*(b.hz + b.r)), d = wrap(Math.atan2(x, z) - a); lo = Math.min(lo, d); hi = Math.max(hi, d); } return [lo, hi]; };
  for (let t = 0; t < 8; t++) { const w = at.map((a, i) => side(l[i], a, i)), space = (2*PI - w.reduce((s, [lo, hi]) => s + hi - lo, 0))/n; let a = at[0]; at = w.map(([, hi], i) => { const now = a; a += hi + space - w[(i + 1) % n][0]; return now; }); } return at;
}
/* rings of places around the pond, made once: a place never moves. Inside a ring they fill up from all sides */
const named = o => { o.of = o.kind + made++; for (const x of [...o.blocks, ...o.places]) x.of = o.of; return o; }, rings = [ring0.map(([k, a], i) => named(unit(k, a*RAD, FIRST, i)))];
const ring = k => { while (rings.length <= k) { const j = rings.length, l = kinds(j), n = l.length, step = n % 7 ? 7 : 9, R = FIRST + j*NEXT, at = spread(l, R); rings.push(l.map((_, i) => { const c = i*step % n; return named(unit(l[c], at[c], l[c] === 'c' ? R + .3*cos(at[c]) : R, c)); /* the tree behind a chair stays off the way along the edge */ })); } return rings[k]; };
const total = k => k ? 3*k*(k + 1) + 6*k + 8 : 7; // places in the rings 0 to k: 7, 20, 38, 62

M.VIBES.forEach((v, k) => { MODELS['plant-' + v.plant] = M.PROPS[v.plant]; MODELS['stones' + k] = () => Array.from({ length:SEATS }, (_, i) => { const a = seatAngle(i); return part(cyl(.3, .36, .17, 11), v.stones[i % 3 ? 1 : 0], [sin(a)*STONES, .075, cos(a)*STONES], [0, i*1.3, 0], [1.08 + M.rnd(i)*.12, 1, .95]); }); });

/* k: the number of the island. 0 is the first one, with the two koi, the gate, the lanterns and the gold edge */
export function garden({ hub, blob, glow, k:no = 0 }) {
  const main = !no, look = no % M.VIBES.length, env = M.VIBES[look], koiful = env.key === 'koi';
  const box = new THREE.Group(), held = new Map(), sat = new Map(), beds = new Map(); let fixed = null, paper = null, key = '', places = [], seats = [], things = [], grids = new Map(), lamps = [];
  hub.g.add(box); const lantern = new THREE.Vector3(sin(LAMP)*1.95, 0, cos(LAMP)*1.95), light = new THREE.PointLight(C.peach, 0, 16, 1.4); light.position.copy(lantern).setY(1.5).multiplyScalar(.8); if (main) hub.g.add(light);
  const water = mesh('g-water', MODELS.water, { shadow:false }); water.children[0].removeFromParent(); water.raycast = () => {}; if (koiful) hub.g.add(water);
  const koi = (koiful ? ['sun','moon'] : []).map(k => { const m = M.koi(k); m.scale.setScalar(.74); hub.g.add(m); return m; });

  const gate = main ? M.gate() : null, posts = Array.from({ length:koiful ? 9 : 15 }, (_, i) => { const e = env.edge[i % env.edge.length]; const m = e ? M.prop(e[0]) : M.post(); if (e) m.scale.setScalar(e[1]); m.traverse(o => { o.raycast = () => {}; }); return m; }), BACK = PI - .42; hub.g.add(...(gate ? [gate] : []), ...posts);
  /* what stands along the edge, but not in front of a bridge. ways: where the bridges are */
  function crown(ways) { const near = (a, b) => Math.abs(wrap(a - b)), room = a => Math.min(1, ...ways.map(w => near(a, w))); let GATE = BACK;
    if (gate) { let best = -1; for (let i = 0; i < 90; i++) { const a = BACK + (i % 2 ? 1 : -1)*Math.ceil(i/2)*PI/45, s = Math.min(.5, room(a)) - near(a, BACK)*.08; if (s > best + 1e-6) { best = s; GATE = a; } } gate.visible = room(GATE) > .27; gate.position.set(sin(GATE)*(hub.r - .6), 0, cos(GATE)*(hub.r - .6)); gate.rotation.y = GATE + PI; }
    posts.forEach((p, i) => { const a = .35 + i/posts.length*2*PI; p.position.set(sin(a)*(hub.r - .62), 0, cos(a)*(hub.r - .62)); p.rotation.y = a; p.visible = (!gate?.visible || near(a, GATE) > .3) && ways.every(w => near(a, w) > .24); }); }

  const join = (list, of) => { const at = new THREE.Object3D(); return mergeGeometries(list.map(([k, x, z, yaw, s = 1]) => { at.position.set(x, 0, z); at.rotation.y = yaw; at.scale.setScalar(s); at.updateMatrix(); return of(mesh('g-' + k, MODELS[k])).clone().applyMatrix4(at.matrix); })); };
  /* one mesh for everything that stands still, so 30 places cost as much to draw as one */
  function build(list) {
    for (const m of [fixed, paper]) { m?.removeFromParent(); m?.geometry.dispose(); m?.children[0]?.geometry.dispose(); }
    fixed = new THREE.Mesh(join(list, m => m.geometry), M.paint[M.state.look]); fixed.userData.paint = fixed.castShadow = fixed.receiveShadow = true; const h = new THREE.Mesh(join(list.filter(l => l[0] !== 'sand'), m => m.children[0].geometry), M.hull); h.userData.hull = true; h.visible = M.state.look === 'sketch'; fixed.raycast = h.raycast = () => {}; fixed.add(h); paper = new THREE.Mesh(join(list.filter(l => SHINE[l[0]]).map(([k, ...at]) => [SHINE[k], ...at]), m => m.geometry), M.glow.peach); paper.raycast = () => {}; box.add(fixed, paper);
  }
  const sitting = agents => agents.reduce((n, a) => n + a.subs.filter(s => s.s === 'rest' || sat.has(s)).length, 0);
  /* what stands on the island, and how big it has to be for that */
  function sums(agents) {
    for (const a of held.keys()) if (!agents.includes(a)) held.delete(a); for (const s of sat.keys()) if (!agents.some(a => a.subs.includes(s))) sat.delete(s);
    const n = agents.length, used = Math.max(-1, ...held.values()) + 1; let k = 0, rows = 0; while (3*(k + 1)*(k + 2) < n || total(k) < used) k++;
    const shown = Math.max(used, k ? Math.min(n + 8, total(k)) : 7), small = Math.max(sitting(agents), ...[...sat.values()].map(i => i + 1)), units = []; let c = 0;
    for (let j = 0; j <= k; j++) for (const u of ring(j)) if (c < shown) { units.push(u); c += u.places.length; }
    const rugs = []; for (; SEATS + rugs.length*6 < small; rows++) { const j = k + 1 + rows, m = Math.floor((5*j + 7)*.75); for (let i = 0; i < m && SEATS + rugs.length*6 < small; i++) { const a = 200*RAD + (i*7 % m)/m*2*PI, R = FIRST + j*NEXT; rugs.push({ of:`rug${j}-${i}`, x:sin(a)*R, z:cos(a)*R, yaw:front(a) }); } }
    return { units, rugs, r:FIRST + (k + rows)*NEXT + EDGE + CROWN };
  }
  function plan(agents, r) {
    const { units, rugs } = sums(agents), now = `${r}|${units.length}|${rugs.length}`; if (now === key) return; key = now; grids = new Map();
    if (hub.r !== r || !hub.rock) { hub.rock?.removeFromParent(); hub.edge?.removeFromParent(); hub.r = r; hub.rock = M.rock(r, env, 1); hub.rock.userData.home = hub; hub.g.add(hub.rock, hub.edge = M.edge(r, env)); if (main) { const gold = new THREE.Mesh(new THREE.TorusGeometry(r - .05, .085, 8, 96), M.glow.gold); gold.rotation.x = PI/2; gold.position.y = -.12; gold.raycast = () => {}; hub.edge = new THREE.Group().add(hub.edge, gold); hub.g.add(hub.edge); } }
    places = units.flatMap(u => u.places); things = [...units.flatMap(u => u.blocks), ...rugs.map(u => block(u, 0, 0, 1.3, .82, .05)), { x:lantern.x, z:lantern.z, yaw:0, hx:0, hz:0, r:.26, of:'lantern' }];
    seats = [...Array.from({ length:SEATS }, (_, i) => { const a = seatAngle(i), x = sin(a)*STONES, z = cos(a)*STONES; return { x, y:.05, z, yaw:.25 - .5*x/STONES, pose:'floor', of:'stone' + i, small:true, mid:[x, z] }; }), ...rugs.flatMap(u => rugSpots.map(([x, z]) => { const p = world(u, x, z); return { x:p[0], y:.02, z:p[1], yaw:u.yaw, pose:'floor', of:u.of, small:true, mid:p }; }))];
    build([[env.mid, 0, 0, 0], ['stones' + look, 0, 0, 0], ...(koiful ? [['sand', 0, 0, 0]] : []), ['lantern', lantern.x, lantern.z, .35], ...units.flatMap(u => u.models.map(([m, x, z, t]) => [m === 'tree' && env.plant !== 'tree' ? 'plant-' + env.plant : m, ...world(u, x, z), u.yaw + t])), ...rugs.map(u => ['rug', u.x, u.z, u.yaw])]);
    for (const [u, m] of beds) if (!units.includes(u)) { m.removeFromParent(); beds.delete(u); } for (const u of units) if (u.kind === 'B' && !beds.has(u)) { const m = over(u.n % 2 ? C.peach : C.glacier); m.position.set(u.x, .2, u.z); m.rotation.y = u.yaw; m.scale.y = .01; m.visible = false; m.raycast = () => {}; box.add(m); beds.set(u, m); }
    lamps.forEach(l => l.removeFromParent()); lamps = [[lantern.x, .8, lantern.z, 3.4], ...units.filter(u => u.lamp).map(u => [u.lamp[0], .3, u.lamp[1], 1.7])].map(([x, y, z, s]) => { const l = blob(glow, s); l.position.set(x, y, z); box.add(l); return l; });
  }
  /* the place of an agent, and it stays that until the agent leaves. Someone who wants to sleep gets a free bed, or else the bed of someone who isn't asleep because of a limit: first of one that isn't here right now */
  function restPlace(a, wish = 'sit') {
    const has = held.get(a), good = i => wish !== 'sleep' || places[i].pose === 'sleep'; if (has !== undefined && good(has)) return places[has];
    const taken = new Set(held.values()), free = places.map((_, i) => i).filter(i => !taken.has(i)); let i = free.find(good);
    if (i === undefined) { const up = [...held].filter(([x, k]) => x !== a && !x.asleep && good(k)).sort(([x], [y]) => (x.bot.s === 'rest') - (y.bot.s === 'rest'))[0]; if (up) { i = up[1]; held.set(up[0], has ?? free[0]); } }
    held.set(a, i ??= has ?? free[0] ?? 0); return places[i];
  }
  /* beds for all that sleep. Gives back who has another place now */
  function tuck(agents) { const was = new Map(held); if (places.length) for (const a of agents) if (a.asleep) restPlace(a, 'sleep'); return agents.filter(a => was.has(a) && was.get(a) !== held.get(a)); }
  function seat(s) { let i = sat.get(s); if (i === undefined) { const taken = new Set(sat.values()); i = 0; while (taken.has(i)) i++; sat.set(s, i); } return seats[Math.min(i, seats.length - 1)]; }
  const place = b => b.sub ? seat(b.sub) : restPlace(b.a);

  /* where a robot of this size can walk: not in the water, not through furniture, not over the edge */
  const STEP = .2; function grid(w, small) {
    let g = grids.get(w); if (g) return g; const n = Math.ceil(hub.r/STEP), W = 2*n + 1, ok = new Uint8Array(W*W), wet = small ? WATER + .25 : STONES + .3 + w; for (let j = 0; j < W; j++) for (let i = 0; i < W; i++) { const x = (i - n)*STEP, z = (j - n)*STEP, d = hypot(x, z); if (d <= hub.r - .3 - CROWN && d >= wet && things.every(b => gap(b, x, z) >= w)) ok[j*W + i] = 1; }
    grids.set(w, g = { n, W, ok }); return g;
  }
  /* the short way from a bridge to a place, as points to walk along */
  function way(from, p) {
    const w = p.small ? SLIM : WIDE, { n, W, ok } = grid(w, p.small), xz = c => [(c % W - n)*STEP, ((c/W | 0) - n)*STEP], clear = (x, z) => ok[Math.round(z/STEP + n)*W + Math.round(x/STEP + n)] === 1, sees = ([x, z], [X, Z]) => { const k = Math.ceil(hypot(X - x, Z - z)/.08); for (let i = 1; i < k; i++) if (!clear(x + (X - x)*i/k, z + (Z - z)*i/k)) return false; return true; };
    let start = -1, near = 1e9; for (let c = 0; c < ok.length; c++) if (ok[c]) { const [x, z] = xz(c), d = hypot(x - from[0], z - from[2]); if (d < near) { near = d; start = c; } }
    const cost = new Float32Array(ok.length).fill(1e9), prev = new Int32Array(ok.length).fill(-1), line = [start]; cost[start] = 0; for (let i = 0; i < line.length; i++) { const c = line[i]; for (const [s, d] of [[1,1],[-1,1],[W,1],[-W,1],[W+1,1.42],[W-1,1.42],[1-W,1.42],[-W-1,1.42]]) { const o = c + s; if (ok[o] && cost[c] + d < cost[o] - 1e-3) { cost[o] = cost[c] + d; prev[o] = c; line.push(o); } } }
    let end = start, best = 1e9; for (let c = 0; c < ok.length; c++) if (cost[c] < 1e9) { const [x, z] = xz(c), far = hypot(x - p.x, z - p.z); if (far > 1.9) continue; const d = far + cost[c]*.02; if (d >= best) continue; let free = true; for (let q = .1; q < 1 && free; q += .1) { const X = x + (p.x - x)*q, Z = z + (p.z - z)*q; free = hypot(X, Z) > WATER + .2 && things.every(b => b.of === p.of || gap(b, X, Z) >= w - .1); } if (free) { best = d; end = c; } }
    const cells = []; for (let c = end; c >= 0; c = prev[c]) cells.unshift(xz(c)); const out = [cells[0]]; for (let i = 0; i < cells.length - 1;) { let j = cells.length - 1; while (j > i + 1 && !sees(cells[i], cells[j])) j--; out.push(cells[j]); i = j; }
    return [from, ...out.map(([x, z]) => [x, hypot(x, z) < STONES + .4 ? .14 : 0, z]), [p.x, p.y, p.z]];
  }

  /* how a robot rests, by its place. set turns one joint a little closer to where it belongs */
  const TILT = { sit:0, floor:0, lean:-.72, sleep:-1.3 }, tilt = b => TILT[place(b).pose];
  function pose(b, set, T) {
    const k = place(b).pose, lie = k === 'sleep', lean = k === 'lean', low = k === 'floor'; b.g.rotation.order = 'YXZ'; set(b.g,'x', TILT[k]); const leg = lie ? 0 : lean ? -.68 : low ? -1.5 : -1.4; set(b.L,'x', leg); set(b.R,'x', leg);
    const arm = lie ? 0 : lean ? -.45 : low ? -.75 : -.3, out = lie ? .02 : lean ? .3 : low ? -.12 : .25; set(b.aL,'x', arm); set(b.aR,'x', arm); set(b.aL,'z', -out); set(b.aR,'z', out);
    set(b.headG,'x', lie ? .06 : lean ? .2 : .12); set(b.headG,'y',0); set(b.headG,'z', lie ? .1 : .2); set(b.top,'x', lie || lean ? 0 : low ? -.06 : -.22); return sin(T*1.5)*(lie ? .008 : .02);
  }
  function step(dt, clock, live, agents) {
    if (paper) paper.visible = M.state.look === 'night';
    const t = clock*.32; water.rotation.y = t + TURN; koi.forEach((k, i) => { const a = t + i*PI; k.position.set(sin(a)*.72, .15, cos(a)*.72); k.rotation.y = a + PI/2; M.swim(k, clock*4.5 + i*2); });
    const asleep = new Set(); for (const a of agents) if (a.bot.s === 'rest' && !a.bot.path && held.has(a)) asleep.add(places[held.get(a)]?.unit);
    for (const [u, m] of beds) { const to = asleep.has(u) ? 1 : 0; if (m.scale.y === to) continue; m.scale.y = live ? m.scale.y + (to - m.scale.y)*(1 - Math.exp(-9*dt)) : to; if (Math.abs(m.scale.y - to) < .01) m.scale.y = to; m.visible = m.scale.y > .15; }
  }
  return { gate, crown, need:a => sums(a).r, plan, restPlace, tuck, place, way, pose, tilt, step, light, lantern, koi, water:WATER, gap, meet, places:() => places, seats:() => seats, things:() => things,
    end() { for (const m of [fixed, paper]) { m?.geometry.dispose(); m?.children[0]?.geometry.dispose(); } },
    /* more sub-agents rest than there are seats: time to lay out more */
    short:agents => sitting(agents) > seats.length };
}
