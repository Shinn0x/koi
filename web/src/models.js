import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';
import { mergeGeometries, mergeVertices } from 'three/examples/jsm/utils/BufferGeometryUtils.js';
export const C = { ink:'#1a1a1a', white:'#ffffff', stone:'#f5f5f4', line:'#d6d3d1', orange:'#ff5f1f', peach:'#ffb08a', cream:'#fff1e9', paper:'#fdf8f3', glacier:'#a8d4ec', wash:'#e6f3fa', deep:'#1d6a96', gold:'#e2a93b', hi:'#dd3a22', leaf:'#79b493', leafDeep:'#5b9a79' };
export const rnd = i => { const v = Math.sin(i * 127.1 + 11.7) * 43758.5; return v - Math.floor(v); };
const tmp = new THREE.Object3D();
/* paint a primitive and place it, ready to be merged */
export function part(geo, color, p = [0,0,0], r = [0,0,0], s = 1) {
  let g = geo.index ? geo.toNonIndexed() : geo.clone();
  for (const k of Object.keys(g.attributes)) if (k !== 'position' && k !== 'normal') g.deleteAttribute(k);
  tmp.position.set(...p); tmp.rotation.set(r[0], r[1], r[2], r[3] ?? 'XYZ'); Array.isArray(s) ? tmp.scale.set(...s) : tmp.scale.setScalar(s); tmp.updateMatrix(); g.applyMatrix4(tmp.matrix);
  const c = new THREE.Color(color), n = g.attributes.position.count, a = new Float32Array(n * 3); for (let i = 0; i < n; i++) c.toArray(a, i * 3);
  g.setAttribute('color', new THREE.BufferAttribute(a, 3)); return g;
}
export const rb = (w, h, d, r = .08) => new RoundedBoxGeometry(w, h, d, r > .12 ? 3 : 1, Math.min(r, w/2.01, h/2.01, d/2.01));
export const cyl = (a, b, h, n = 16) => new THREE.CylinderGeometry(a, b, h, n);
export const ball = (r, n = 18) => { const k = r < .13 ? 8 : Math.min(n, 18); return new THREE.SphereGeometry(r, k, Math.ceil(k * .66)); };
export const cap = (r, l) => new THREE.CapsuleGeometry(r, l, 3, 9);

/* rounded slab, curved fin and heart, all cut from flat shapes */
const slab = (w, h, d, r) => { const s = new THREE.Shape(), x = w/2, y = h/2; s.moveTo(-x+r,-y); s.lineTo(x-r,-y); s.quadraticCurveTo(x,-y,x,-y+r); s.lineTo(x,y-r); s.quadraticCurveTo(x,y,x-r,y); s.lineTo(-x+r,y); s.quadraticCurveTo(-x,y,-x,y-r); s.lineTo(-x,-y+r); s.quadraticCurveTo(-x,-y,-x+r,-y); return new THREE.ExtrudeGeometry(s, { depth:d, bevelEnabled:false, curveSegments:5 }).translate(0,0,-d/2); };
const fin = (l, w, notch = .8) => { const s = new THREE.Shape(); s.moveTo(0,0); s.bezierCurveTo(l*.25,w*.7,l*.7,w*1.05,l,w*.7); s.quadraticCurveTo(l*notch,0,l*.92,-w*.6); s.bezierCurveTo(l*.6,-w*.9,l*.25,-w*.5,0,0); return new THREE.ExtrudeGeometry(s, { depth:.024, bevelEnabled:false, curveSegments:6 }).translate(0,0,-.012); };
export const heartGeo = (size, d = .22) => { const s = new THREE.Shape(); s.moveTo(0,-.5); s.bezierCurveTo(-.2,-.28,-.55,-.08,-.55,.2); s.bezierCurveTo(-.55,.5,-.14,.56,0,.27); s.bezierCurveTo(.14,.56,.55,.5,.55,.2); s.bezierCurveTo(.55,-.08,.2,-.28,0,-.5); return new THREE.ExtrudeGeometry(s, { depth:d, bevelEnabled:true, bevelSize:.07, bevelThickness:.08, bevelSegments:3, curveSegments:8 }).translate(0,0,-d/2).scale(size,size,size); };

/* materials: one set per look, swapped in place */
const ramp = new THREE.DataTexture(new Uint8Array([165, 225, 255]), 3, 1, THREE.RedFormat); ramp.minFilter = ramp.magFilter = THREE.NearestFilter; ramp.needsUpdate = true;
export const paint = { clay: new THREE.MeshStandardMaterial({ vertexColors:true, roughness:.78 }), sketch: new THREE.MeshToonMaterial({ vertexColors:true, gradientMap:ramp }) }; paint.night = paint.clay;
const basic = c => new THREE.MeshBasicMaterial({ color:c });
export const glow = { white:basic(C.white), orange:basic(C.orange), glacier:basic(C.glacier), peach:basic(C.peach), gold:basic(C.gold) };
export const mist = { clay:new THREE.MeshStandardMaterial({ color:C.white, roughness:1 }), sketch:paint.sketch, night:new THREE.MeshStandardMaterial({ color:'#6d8fa6', roughness:1 }) };
export const hull = new THREE.MeshBasicMaterial({ color:C.ink, side:THREE.BackSide });
hull.onBeforeCompile = s => { s.vertexShader = s.vertexShader.replace('#include <begin_vertex>', 'vec3 transformed = position + normal * .028;'); };
export const state = { look:'clay' };
const cache = new Map();
export function mesh(key, make, { shadow = true, mat } = {}) {
  let e = cache.get(key);
  if (!e) { const g = mergeGeometries(make()); let o = null; if (!mat) { o = g.clone(); o.deleteAttribute('color'); o.deleteAttribute('normal'); o = mergeVertices(o, 1e-3); o.computeVertexNormals(); } cache.set(key, e = { g, o }); }
  const m = new THREE.Mesh(e.g, mat || paint[state.look]); m.userData.paint = !mat; m.castShadow = shadow && !mat; m.receiveShadow = !mat;
  if (e.o) { const h = new THREE.Mesh(e.o, hull); h.userData.hull = true; h.visible = state.look === 'sketch'; h.raycast = () => {}; m.add(h); }
  return m;
}
export function setLook(root, look) { state.look = look; root.traverse(o => { if (o.userData.paint) o.material = (o.userData.mist ? mist : paint)[look]; if (o.userData.hull) o.visible = look === 'sketch'; }); }

/* ---------- robot: about 1.5 tall, feet at the origin, facing +z ---------- */
const HAT = {
  antenna: () => [part(cyl(.025,.025,.2), C.ink, [0,1.52,0]), part(ball(.085), C.orange, [0,1.66,0])],
  phones: () => [part(new THREE.TorusGeometry(.5,.045,10,28,Math.PI), C.ink, [0,1.1,0]), part(cyl(.17,.17,.12), C.glacier, [-.53,1.08,0], [0,0,Math.PI/2]), part(cyl(.17,.17,.12), C.glacier, [.53,1.08,0], [0,0,Math.PI/2])],
  cap: () => [part(new THREE.SphereGeometry(.42,18,7,0,Math.PI*2,0,Math.PI/2), C.ink, [0,1.36,-.03], [0,0,0], [1.08,.62,.95]), part(rb(.5,.05,.34,.025), C.ink, [0,1.39,.42]), part(ball(.05,10), C.glacier, [0,1.63,-.03])],
  leaf: () => [part(cyl(.025,.03,.18), C.ink, [0,1.52,0]), part(ball(.17), C.glacier, [.13,1.68,0], [0,0,-.5], [1.25,.5,.75]), part(ball(.12), C.glacier, [-.11,1.64,0], [0,0,.6], [1.2,.5,.75])],
  beanie: () => [part(new THREE.SphereGeometry(.45,18,7,0,Math.PI*2,0,Math.PI/2), C.glacier, [0,1.34,0], [0,0,0], [1.04,.75,.88]), part(new THREE.TorusGeometry(.42,.07,10,28), C.white, [0,1.37,0], [Math.PI/2,0,0], [1.06,.9,1]), part(ball(.1), C.white, [0,1.71,0])],
  heart: () => [part(cyl(.022,.022,.2), C.ink, [0,1.54,0]), part(heartGeo(.24), C.orange, [0,1.74,0])],
  none: () => [part(cyl(.022,.022,.13), C.ink, [-.14,1.49,0]), part(cyl(.022,.022,.13), C.ink, [.14,1.49,0]), part(ball(.05), C.glacier, [-.14,1.57,0]), part(ball(.05), C.glacier, [.14,1.57,0])]
};
const SUIT = { antenna:C.orange, phones:C.glacier, cap:C.ink, leaf:C.deep, beanie:C.peach, heart:C.orange, none:C.glacier };
export const HATS = ['antenna','phones','cap','leaf','beanie'];
export function robot(hat, scale) {
  const g = new THREE.Group(), top = new THREE.Group(), headG = new THREE.Group(); g.scale.setScalar(scale);
  const torso = mesh('torso-' + hat, () => [part(rb(.6,.54,.46,.2), C.white, [0,.5,0]), part(slab(.3,.2,.05,.07), C.wash, [0,.47,.225]), part(ball(.045,10), SUIT[hat], [0,.47,.25], [0,0,0], [1,1,.4]), part(new THREE.TorusGeometry(.17,.05,8,22), SUIT[hat], [0,.755,0], [Math.PI/2,0,0])]);
  const head = mesh('head-' + hat, () => [part(rb(1.04,.74,.76,.31), C.white, [0,1.12,0]), part(slab(.8,.5,.24,.19), C.ink, [0,1.11,.28]), part(cyl(.1,.1,1.12,18), SUIT[hat], [0,1.09,0], [0,0,Math.PI/2]), part(new THREE.TorusGeometry(.062,.015,6,12,Math.PI), C.white, [0,1.02,.403], [0,0,Math.PI]), ...[-1,1].map(q => part(ball(.062,12), C.peach, [q*.28,1.01,.4], [0,0,0], [1,.72,.12])), ...HAT[hat]()]);
  const eyes = mesh('eyes', () => [-1,1].map(q => part(cap(.058,.085), C.white, [q*.155,1.15,.402], [0,0,0], [1,1,.35])), { mat:glow.white });
  const shut = mesh('shut', () => [-1,1].map(q => part(new THREE.TorusGeometry(.075,.02,6,12,Math.PI), C.white, [q*.165,1.16,.402], [0,0,Math.PI])), { mat:glow.glacier });
  const leg = s => { const m = mesh('leg', () => [part(cap(.085,.14), C.line, [0,-.13,0]), part(rb(.2,.12,.28,.055), C.ink, [0,-.25,.04])]); m.position.set(s*.16,.31,0); return m; };
  const arm = s => { const m = mesh('arm', () => [part(cap(.075,.22), C.line, [0,-.16,0]), part(ball(.115), C.white, [0,-.34,0])]); m.position.set(s*.39,.68,0); return m; };
  const L = leg(-1), R = leg(1), aL = arm(-1), aR = arm(1); eyes.position.y = 0; headG.add(head, eyes, shut); top.add(torso, headG, aL, aR); g.add(top, L, R);
  return { g, top, headG, eyes, shut, L, R, aL, aR, hits:[torso, head] };
}

/* ---------- furniture ---------- */
export const desk = () => mesh('desk', () => [part(rb(1.7,.1,.78,.04), C.white, [0,.62,0]), part(rb(1.5,.3,.05,.02), C.glacier, [0,.44,.3]), ...[[-1,-1],[1,-1],[-1,1],[1,1]].map(([x,z]) => part(cyl(.04,.035,.6,10), C.ink, [x*.74,.3,z*.29])),
  part(rb(.62,.4,.04,.02), C.ink, [0,.88,.12], [.22,0,0]), part(ball(.045), C.orange, [0,.88,.145]), part(rb(.62,.03,.36,.012), C.line, [0,.685,-.1]), part(cyl(.075,.065,.15,16), C.orange, [.6,.745,-.05]), part(rb(.26,.07,.32,.02), C.peach, [-.58,.705,-.02], [0,.25,0]), part(rb(.24,.05,.3,.02), C.white, [-.57,.76,-.02], [0,.05,0])]);
export const screen = () => { const m = mesh('screen', () => [part(rb(.54,.32,.01,.004), C.white, [0,.88,.09], [.22,0,0])], { mat:glow.glacier }); return m; };
const puff = (x,y,z,r,c) => part(ball(r, 16), c, [x,y,z]);

const cone = (r, h, n = 9) => new THREE.ConeGeometry(r, h, n), dome = (r, cut = Math.PI/2) => new THREE.SphereGeometry(r, 18, 8, 0, Math.PI*2, 0, cut), disc = (r, h = .03, n = 28) => cyl(r, r, h, n);
const GREY = '#78716c', DARK = '#333333', SOFT = '#ffe1d2';
export const PROPS = {
  /* garden */
  tree: () => [part(cyl(.09,.14,.9,10), C.ink, [0,.45,0]), puff(0,1.35,0,.6,C.glacier), puff(.38,1.1,.12,.38,C.glacier), puff(-.36,1.15,.1,.4,C.glacier), puff(.05,1.75,-.05,.38,C.wash), puff(.3,1.42,.42,.09,C.orange), puff(-.28,1.5,.44,.09,C.orange), puff(.02,1.1,.55,.08,C.orange)],
  bench: () => [part(rb(1,.08,.36,.03), C.peach, [0,.36,0]), part(rb(1,.3,.06,.03), C.peach, [0,.62,-.17], [-.15,0,0]), part(rb(.07,.36,.32,.02), C.ink, [-.4,.18,0]), part(rb(.07,.36,.32,.02), C.ink, [.4,.18,0])],
  flowers: () => [[0,0,C.orange],[.24,.1,C.white],[-.2,.14,C.peach],[.08,-.2,C.white],[-.14,-.12,C.orange]].flatMap(([x,z,c],i) => [part(cyl(.012,.012,.2,5), C.deep, [x,.1,z]), puff(x,.23 + i%2*.04,z,.075,c)]),
  /* beach */
  palm: () => [part(cyl(.07,.1,.8,8), C.peach, [0,.4,0], [0,0,-.1]), part(cyl(.055,.07,.8,8), C.peach, [.11,1.12,0], [0,0,-.17]), ...[0,1,2,3,4,5].map(i => part(ball(.5,14), i%2 ? C.glacier : C.deep, [.18 + Math.sin(i*1.047)*.42, 1.47, Math.cos(i*1.047)*.42], [Math.cos(i*1.047)*.42, i*1.047, 0], [.2,.07,1])), puff(.12,1.4,.12,.1,C.orange), puff(.28,1.4,.08,.1,C.orange)],
  parasol: () => [part(cyl(.03,.03,1.5,8), C.ink, [0,.75,0], [.12,0,0]), ...[0,1,2,3,4,5,6,7].map(i => part(new THREE.SphereGeometry(.85,4,5,i*Math.PI/4,Math.PI/4,0,.95), i%2 ? C.white : C.orange, [0,.92,.1], [.12,0,0])), part(rb(.5,.07,1.1,.03), C.glacier, [.55,.16,.2], [0,.2,0]), part(rb(.5,.07,.5,.03), C.glacier, [.42,.33,-.43], [.7,.2,0])],
  shells: () => [part(ball(.17,14), C.white, [0,.16,0]), part(new THREE.TorusGeometry(.165,.025,5,18), C.orange, [0,.16,0], [0,.4,0]), part(ball(.08,8), C.peach, [.35,.05,.12], [0,0,0], [1,.5,1]), part(ball(.07,8), C.white, [-.32,.04,.1], [0,0,0], [1,.5,1])],
  /* snow */
  pine: () => [part(cyl(.09,.11,.35,8), C.ink, [0,.17,0]), part(cone(.62,.75), C.glacier, [0,.65,0]), part(cone(.5,.65), C.glacier, [0,1.05,0]), part(cone(.36,.55), C.glacier, [0,1.42,0]), part(cone(.3,.3), C.white, [0,1.6,0]), part(cone(.42,.2), C.white, [0,1.27,0]), part(cone(.53,.2), C.white, [0,.93,0])],
  snowman: () => [puff(0,.27,0,.32,C.white), puff(0,.7,0,.23,C.white), puff(0,1.03,0,.17,C.white), part(cone(.035,.18,6), C.orange, [0,1.03,.22], [Math.PI/2,0,0]), puff(-.06,1.09,.145,.022,C.ink), puff(.06,1.09,.145,.022,C.ink), part(new THREE.TorusGeometry(.17,.05,6,16), C.orange, [0,.89,0], [Math.PI/2,0,0]), part(cyl(.13,.13,.18,12), C.ink, [0,1.26,0]), part(cyl(.21,.21,.03,14), C.ink, [0,1.17,0])],
  igloo: () => [part(dome(.85), C.white, [0,0,0]), part(new THREE.TorusGeometry(.32,.09,7,16,Math.PI), C.glacier, [0,.05,.82]), part(rb(.52,.5,.1,.04), C.ink, [0,.2,.76]), part(new THREE.TorusGeometry(.72,.018,5,28), C.glacier, [0,.45,0], [Math.PI/2,0,0]), part(new THREE.TorusGeometry(.42,.018,5,24), C.glacier, [0,.74,0], [Math.PI/2,0,0])],
  /* moon */
  rocket: () => [part(cyl(.3,.24,.95,18), C.white, [0,.85,0]), part(cone(.3,.55,18), C.orange, [0,1.6,0]), part(cyl(.13,.13,.05,14), C.glacier, [0,1.02,.27], [Math.PI/2,0,0]), part(new THREE.TorusGeometry(.13,.03,6,16), C.ink, [0,1.02,.29]), ...[0,1,2].map(i => part(rb(.07,.5,.34,.03), C.orange, [Math.sin(i*2.094)*.32,.42,Math.cos(i*2.094)*.32], [0,i*2.094,0])), part(cyl(.15,.2,.16,12), C.ink, [0,.31,0])],
  crater: () => [part(new THREE.TorusGeometry(.32,.07,6,22), C.stone, [0,.02,0], [Math.PI/2,0,0], [1,1,.7]), part(disc(.3,.02), GREY, [0,.012,0]), part(new THREE.TorusGeometry(.15,.045,6,16), C.stone, [.52,.015,.2], [Math.PI/2,0,0], [1,1,.7])],
  dish: () => [part(cyl(.05,.07,.9,10), C.ink, [0,.45,0]), part(new THREE.SphereGeometry(.6,20,8,0,Math.PI*2,0,1.05), C.white, [0,1.32,-.12], [2.15,0,0]), part(cyl(.02,.02,.5,8), C.ink, [0,1.15,.2], [1,0,0]), part(ball(.07,12), C.orange, [0,1.28,.4])],
  flag: () => [part(cyl(.02,.02,1.1,6), C.ink, [0,.55,0]), part(rb(.5,.3,.03,.01), C.orange, [.26,.92,0])],
  /* city */
  towers: () => [[-.42,1.5,.5,C.stone],[.12,2.1,.55,C.white],[.62,1.15,.42,C.glacier]].flatMap(([x,h,w,c],k) => [part(rb(w,h,w,.04), c, [x,h/2,0]), ...Array.from({ length:Math.floor(h/.32) }, (_,i) => [-1,1].map(q => part(rb(w*.26,.14,.03,.01), (i*3+q+k)%4 ? C.ink : C.orange, [x+q*w*.23,.24+i*.3,w/2+.005]))).flat()]).concat([part(cyl(.015,.015,.4,5), C.ink, [.12,2.28,0]), puff(.12,2.5,0,.05,C.orange)]),
  server: () => [part(rb(.8,1.5,.6,.07), C.white, [0,.75,0]), ...[.35,.7,1.05].flatMap((y,i) => [part(rb(.66,.24,.04,.02), C.ink, [0,y,.3]), part(ball(.035,8), C.orange, [-.22+i*.05,y,.325]), part(ball(.035,8), C.glacier, [-.1+i*.05,y,.325])]), part(cyl(.02,.02,.4,8), C.white, [.25,1.7,0]), part(ball(.06,10), C.orange, [.25,1.92,0])],
  lamp: () => [part(cyl(.14,.18,.08), C.white, [0,.04,0]), part(cyl(.03,.03,1.5,8), C.white, [0,.75,0]), part(rb(.32,.38,.32,.08), C.cream, [0,1.62,0]), part(cyl(.05,.23,.14,14), C.orange, [0,1.86,0])],
  crossing: () => [0,1,2,3].map(i => part(rb(.12,.015,.55,.005), C.white, [-.33+i*.22,.02,0])),
  /* woodland */
  mushrooms: () => [[0,0,1,C.orange],[.62,.18,.55,C.peach],[-.5,.22,.45,C.orange]].flatMap(([x,z,k,c]) => [part(cyl(.13*k,.19*k,.8*k,10), C.white, [x,.4*k,z]), part(dome(.6*k,1.75), c, [x,.72*k,z], [0,0,0], [1,.85,1]), ...[[0,.5,.12],[.3,.36,.3],[-.32,.32,.26],[.05,.24,.5]].map(([a,b,d]) => puff(x+a*k,(.72+b)*k,z+d*k,.1*k,C.white))]),
  campfire: () => [0,1,2,3,4,5].map(i => puff(Math.sin(i*1.047)*.33,.06,Math.cos(i*1.047)*.33,.1,C.stone)).concat([part(cyl(.05,.05,.55,7), C.ink, [0,.1,0], [0,.5,Math.PI/2]), part(cyl(.05,.05,.55,7), C.ink, [0,.13,0], [0,-.7,Math.PI/2]), part(cone(.19,.5,8), C.orange, [0,.38,0]), part(cone(.1,.28,7), C.cream, [.02,.3,.09])]),
  logs: () => [part(cyl(.17,.17,.85,12), C.ink, [0,.17,.1], [0,0,Math.PI/2]), part(disc(.13,.02,12), C.cream, [.43,.17,.1], [0,0,Math.PI/2]), part(cyl(.17,.17,.85,12), C.ink, [.05,.45,.02], [0,.1,Math.PI/2]), part(disc(.13,.02,12), C.cream, [.48,.45,-.02], [0,.1,Math.PI/2]), puff(-.2,.66,.05,.1,C.orange)],
  stump: () => [part(cyl(.24,.3,.3,12), C.ink, [0,.15,0]), part(disc(.21,.02,14), C.cream, [0,.31,0]), puff(.35,.08,.1,.09,C.orange)]
};
export const prop = k => mesh('p-' + k, PROPS[k]);
/* name, colours, then props: [model, angle from the front in degrees, distance in from the edge, size] */
export const ENVS = [
  { key:'garden', name:'Garden', floor:C.wash, rock:C.glacier, rim:'glacier', tile:C.wash, props:[['tree',150,.95,1],['tree',212,.8,.72],['bench',182,.75,.85],['flowers',122,.6,1],['flowers',238,.6,1.1]] },
  { key:'beach', name:'Beach', floor:C.cream, rock:C.peach, rim:'glacier', tile:C.cream, props:[['palm',205,.9,1.1],['palm',230,.75,.8],['parasol',148,1,.9],['shells',118,.6,1]] },
  { key:'snow', name:'Snow', floor:C.white, rock:C.wash, lip:C.wash, rim:'white', tile:C.white, props:[['pine',146,.85,1],['pine',166,.65,.7],['igloo',208,1.05,.85],['snowman',238,.65,.8]] },
  { key:'moon', name:'Moon', floor:C.line, rock:GREY, rim:'white', tile:C.line, props:[['rocket',150,.9,1.05],['dish',212,.9,.8],['flag',182,.65,.9],['crater',240,.75,1],['crater',118,.65,.8]] },
  { key:'city', name:'City', floor:DARK, rock:C.ink, lip:C.stone, rim:'glacier', tile:C.glacier, props:[['towers',208,.95,.9],['server',150,.85,.85],['lamp',122,.55,.9],['crossing',242,.65,1]] },
  { key:'woodland', name:'Woodland', floor:SOFT, rock:'#c2410c', rim:'peach', tile:C.peach, props:[['mushrooms',150,1,1.05],['campfire',214,.85,1],['logs',184,.7,.8],['stump',240,.6,.9]] }
];
/* the main islands: all the same size, each with a look of its own. The seventh looks like the first again, but only the first has the gate.
   edge: what stands along the edge, and how big */
export const VIBES = [
  { key:'koi', name:'Koi garden', floor:C.paper, rock:C.deep, rim:'gold', mid:'pond', stones:[C.white, C.stone], plant:'tree', edge:[] },
  { key:'beach', name:'Beach', floor:C.cream, rock:C.peach, rim:'glacier', mid:'lagoon', stones:[C.white, C.peach], plant:'palm', edge:[['palm',.95],['shells',.8],['parasol',.8],['palm',.75],['shells',.65]] },
  { key:'snow', name:'Snow', floor:C.white, rock:C.wash, lip:C.wash, rim:'glacier', mid:'ice', stones:[C.wash, C.glacier], plant:'pine', edge:[['pine',.85],['igloo',.6],['pine',.65],['snowman',.75],['pine',.95]] },
  { key:'camp', name:'Camp', floor:SOFT, rock:'#c2410c', rim:'peach', mid:'fire', stones:[C.cream, C.ink], plant:'tree', edge:[['tree',.8],['mushrooms',.75],['logs',.75],['tree',.65],['stump',.9]] },
  { key:'moon', name:'Moon', floor:C.line, rock:GREY, rim:'white', mid:'launch', stones:[C.white, C.stone], plant:'flag', edge:[['dish',.75],['crater',.9],['flag',.9],['crater',.7],['dish',.6]] },
  { key:'city', name:'City', floor:DARK, rock:C.ink, lip:C.stone, rim:'glacier', mid:'plaza', stones:[C.white, C.glacier], plant:'lamp', edge:[['towers',.6],['lamp',.9],['server',.55],['lamp',.9],['towers',.5]] }
];
export const plant = () => mesh('plant', () => [part(cyl(.17,.12,.26,14), C.white, [0,.13,0]), part(ball(.2,14), C.glacier, [-.1,.42,0], [0,0,.5], [.6,1.15,.6]), part(ball(.2,14), C.glacier, [.1,.46,0], [0,0,-.45], [.6,1.25,.6])]);
/* a petal that stands up from the origin: turn it around x to open the flower */
export const petal = l => new THREE.SphereGeometry(.5, 8, 8).scale(l*.48, l, l*.16).translate(0, l*.5, 0);
/* the koi that swim in the pond (sun and moon) and in the sky */
const KOI = [
  { base:C.white, fin:C.white, spots:[[.4,.02,.2,.2,C.hi],[-.02,-.1,.2,.17,C.hi],[-.1,.12,.13,.12,C.hi],[-.46,.02,.13,.2,C.hi]] },
  { base:C.white, fin:C.white, spots:[[.5,0,.13,.12,C.hi],[.14,.12,.17,.14,C.ink],[-.08,-.12,.14,.12,C.ink],[-.34,.05,.14,.16,C.hi],[-.56,0,.08,.2,C.ink]] },
  { base:C.orange, fin:C.peach, belly:C.cream, spots:[[.5,0,.16,.1,C.peach],[-.05,0,.5,.035,C.peach]] }
];
/* two real kinds. Kohaku, white with red, was the first koi bred for its beauty. Shiro Utsuri is black with white, like ink on paper */
KOI.sun = { base:C.white, fin:C.white, back:.04, belly:C.white, spots:[[-.57,0,.075,9,C.hi]] };
KOI.moon = { base:C.ink, fin:C.white, back:.04, belly:C.white, spots:[[.66,0,.13,9,C.white],[-.54,0,.075,9,C.white]] };
const girth = t => t < .34 ? .3*Math.pow(t/.34, .5) : .3 - .235*Math.pow((t-.34)/.66, 1.15);
/* a mark that lies on the back of a koi: f turns a small grid into places on it */
function mark(n, m, f, color) {
  const g = new THREE.PlaneGeometry(1, 1, n, m), p = g.attributes.position; for (let i = 0; i < p.count; i++) { const [X, z] = f(p.getX(i) + .5, p.getY(i) + .5), R = girth((.72 - z)/1.44), x = Math.max(-.87*R, Math.min(.87*R, X)); p.setXYZ(i, x*1.03, .95*R*Math.sqrt(Math.max(.02, 1 - (x/(.9*R))**2)) + .014, z); }
  g.computeVertexNormals(); if (g.attributes.normal.getY(p.count >> 1) < 0) { g.index.array.reverse(); g.computeVertexNormals(); } return part(g, color);
}
/* a patch with a soft, uneven edge: where its middle is, and how long and wide */
const patch = (z, x, l, w, color, turn = 0) => mark(40, 6, (u, v) => { const a = u*6.2832, q = v*(1 + .1*Math.sin(3*a + turn) + .06*Math.sin(5*a + 2*turn)); return [x + Math.sin(a)*q*w, z + Math.cos(a)*q*l]; }, color);
const MARKS = {
  /* a round red sun */
  sun: () => [mark(32, 4, (u, v) => [Math.sin(u*6.2832)*v*.165, .29 + Math.cos(u*6.2832)*v*.165], C.hi), patch(-.14, .09, .17, .17, C.hi, 1), patch(-.3, -.06, .13, .13, C.hi, 3)],
  /* a crescent, open to the front: between two round edges */
  moon: () => { const white = [patch(-.1, -.17, .17, .12, C.white, 2), patch(-.27, .1, .12, .11, C.white, 4)], r = .18, d = .085, q = .137, a = Math.acos((r*r + d*d - q*q)/(2*r*d)), b = Math.acos((r*Math.cos(a) - d)/q); return [...white, mark(24, 4, (u, v) => { const A = a + u*(6.2832 - 2*a), B = b + u*(6.2832 - 2*b); return [r*Math.sin(A)*(1-v) + q*Math.sin(B)*v, .25 + r*Math.cos(A)*(1-v) + (d + q*Math.cos(B))*v]; }, C.white)]; }
};
function koiBody(k) {
  const raw = new THREE.SphereGeometry(1, 28, 40); raw.rotateX(Math.PI/2); raw.deleteAttribute('uv'); raw.deleteAttribute('normal'); const g = mergeVertices(raw, 1e-4), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), t = (1 - p.getZ(i))/2, q = Math.hypot(x,y), R = q < 1e-3 ? 0 : girth(t); p.setXYZ(i, q ? x/q*R*.9 : 0, q ? y/q*R*(y > 0 ? .95 : .85) : 0, .72 - t*1.44); }
  g.computeVertexNormals(); const out = part(g, KOI[k].base), a = out.attributes.position, c = out.attributes.color, col = new THREE.Color();
  for (let i = 0; i < a.count; i++) { const x = a.getX(i), y = a.getY(i), z = a.getZ(i); if (y < -.12) { col.set(KOI[k].belly ?? C.wash).toArray(c.array, i*3); continue; } if (y > -.03) for (const [Z,X,rz,rx,h] of KOI[k].spots) if (((z-Z)/rz)**2 + ((x-X)/rx)**2 < 1) col.set(h).toArray(c.array, i*3); }
  return out;
}
export function koi(i = 0) {
  const g = new THREE.Group(), k = typeof i === 'string' ? i : i % 3, F = KOI[k].fin, side = (l, w) => fin(l, w).rotateX(Math.PI/2);
  const body = mesh('koi-b' + k, () => [koiBody(k), ...[-1,1].flatMap(q => [part(ball(.042,10), C.ink, [q*.168,.07,.52]), part(ball(.014,6), C.white, [q*.196,.092,.54]), part(cyl(.007,.004,.17,5), C.ink, [q*.1,-.1,.7], [.9,0,q*.7]), part(side(.42,.2), F, [q*.17,-.09,.3], [0, q > 0 ? .62 : Math.PI-.62, q*-.12]), part(side(.2,.1), F, [q*.1,-.12,-.18], [0, q > 0 ? .9 : Math.PI-.9, 0])]), part(fin(.5,.17).rotateY(Math.PI/2), F, [0,.235,KOI[k].back ?? .2], [-.2,0,0]), ...(MARKS[k]?.() ?? [])]);
  const tail = mesh('koi-t' + k, () => [-1,1].map(q => part(fin(.62,.17,.88).rotateZ(q*.42).rotateY(Math.PI/2), F, [0,0,.06], [0,0,.75])).concat(part(ball(.075,10), KOI[k].base, [0,0,.02], [0,0,0], [.8,.9,1.3]))); tail.position.z = -.68;
  g.add(body, tail); g.userData.tail = tail; g.userData.kind = k; return g;
}
export function swim(k, t, amount = 1) { k.userData.tail.rotation.y = Math.sin(t)*.5*amount; k.rotation.y -= Math.sin(t + .9)*.09*amount; }

/* floating rock: smooth deck on faceted stone. r changes with the number of sub-agents */
export function rock(r, env, seed) {
  const key = `rock-${r.toFixed(2)}-${env.key}-${seed % 4}`;
  return mesh(key, () => {
    const prof = [[0,0],[r-.12,0],[r-.03,-.04],[r,-.13],[r-.02,-.3],[r-.14,-.38],[0,-.38]].map(p => new THREE.Vector2(...p)).reverse();
    const deck = part(new THREE.LatheGeometry(prof, 64), env.lip || C.white), floor = part(cyl(r-.4, r-.4, .02, 64), env.floor, [0,.005,0]);
    const h = 1 + r * .55, cone = new THREE.ConeGeometry(r-.12, h, 13, 5).toNonIndexed(), p = cone.attributes.position, s = seed % 4 * 31;
    for (let i = 0; i < p.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), k = Math.round(x*50)*7 + Math.round(y*50)*13 + Math.round(z*50)*29 + s, edge = y < -h/2 + .01, m = edge ? 1 : .86 + rnd(k)*.38; p.setXYZ(i, x*m*(edge?1:1.12), y + (edge ? 0 : (rnd(k+5)-.5)*.3), z*m*(edge?1:1.12)); }
    cone.computeVertexNormals(); const stone = part(cone, env.rock, [0,-.36-h/2,0], [Math.PI,0,0]); return [deck, floor, stone];
  });
}
const rims = new Map(); export function edge(r, env) { const k = r.toFixed(2); if (!rims.has(k)) rims.set(k, new THREE.TorusGeometry(r-.4,.028,5,72)); const m = new THREE.Mesh(rims.get(k), glow[env.rim]); m.rotation.x = Math.PI/2; m.position.y = .02; m.scale.z = .6; m.raycast = () => {}; return m; }
export const bridge = len => { const n = Math.max(3, Math.round(len / .3)); return mesh('bridge' + n, () => { const out = []; for (let i = 0; i < n; i++) { const t = (i+.5)/n; out.push(part(rb(.92,.07,.72/n,.012), i % 2 ? C.white : C.stone, [0, arch(t) - .035, t])); } for (const s of [-1,1]) for (let i = 0; i <= 2; i++) { const t = i/2*.96+.02; out.push(part(cyl(.035,.035,.42,8), C.ink, [s*.46, arch(t)+.17, t], [0,0,0], [1,1,1/len])); } return out; }); };
export const arch = t => Math.sin(Math.PI * t) * .22;
/* the wide bridge between the main island and a garden island: curved, with black rails, gold posts and a lantern at each corner */
export const grand = len => { const n = Math.max(8, Math.round(len/.34)), up = t => Math.sin(Math.PI*t)*Math.min(1.1, len*.11), flat = [1, 1, 1/len]; return mesh('grand' + n, () => { const out = []; for (let i = 0; i < n; i++) { const t = (i+.5)/n; out.push(part(rb(1.9,.1,.8/n,.02), i % 2 ? C.white : C.cream, [0, up(t) - .05, t])); for (const s of [-1,1]) out.push(part(rb(.1,.2,1.12/n,.02), C.gold, [s*.97, up(t) - .06, t]), part(rb(.1,.1,1.12/n,.02), C.ink, [s*.9, up(t) + .58, t])); }
  const posts = Math.max(3, Math.round(len/1.7)); for (const s of [-1,1]) { for (let i = 0; i <= posts; i++) { const t = .02 + i/posts*.96; out.push(part(cyl(.05,.05,.66,8), C.ink, [s*.9, up(t) + .28, t], [0,0,0], flat), part(ball(.085,10), C.gold, [s*.9, up(t) + .68, t], [0,0,0], flat)); } for (const t of [.02,.98]) out.push(part(cyl(.06,.07,1.3,8), C.ink, [s*.9, .6, t], [0,0,0], flat), part(rb(.3,.34,.3,.06), C.gold, [s*.9, 1.38, t], [0,0,0], flat), part(rb(.42,.07,.42,.03), C.ink, [s*.9, 1.58, t], [0,0,0], flat)); } return out; }); };
/* only on the main island: its gate, and the lanterns along its edge */
export const gate = () => mesh('gate', () => [...[-1,1].flatMap(s => [part(cyl(.13,.16,2.3,12), C.orange, [s*1.05,1.15,0]), part(cyl(.2,.22,.24,12), C.ink, [s*1.05,.12,0]), part(rb(.5,.16,.34,.06), C.ink, [s*1.62,2.52,0], [0,0,s*.2])]), part(rb(2.9,.17,.34,.06), C.ink, [0,2.42,0]), part(rb(2.6,.12,.24,.04), C.gold, [0,2.28,0]), part(rb(2.5,.15,.18,.04), C.orange, [0,1.84,0]), part(rb(.46,.34,.12,.04), C.gold, [0,2.06,.06])]);
export const post = () => mesh('post', () => [part(cyl(.16,.2,.12,10), C.ink, [0,.06,0]), part(cyl(.05,.06,.9,8), C.ink, [0,.5,0]), part(rb(.28,.32,.28,.06), C.gold, [0,1.06,0]), part(rb(.42,.07,.42,.03), C.ink, [0,1.25,0]), part(ball(.05,8), C.gold, [0,1.32,0])]);
export const cloud = i => mesh('cloud' + i % 3, () => [puff(0,0,0,1,C.white), puff(1.1,-.15,.1,.75,C.white), puff(-1.1,-.2,0,.7,C.white), puff(.4,.35,-.2,.75,C.white), puff(1.9,-.35,0,.42,C.white)].slice(0, 3 + i % 3), { shadow:false });
export const bang = () => { const g = new THREE.Group(); g.add(mesh('bang', () => [part(rb(.7,.74,.26,.16), C.orange), part(new THREE.ConeGeometry(.15,.24,4), C.orange, [0,-.46,0], [Math.PI,0,0]), part(cap(.062,.2), C.ink, [0,.09,.14]), part(ball(.072,12), C.ink, [0,-.19,.14])])); return g; };

/* things agents hand back: each stands up like a little sign */
const card = (...inside) => [part(slab(.52,.66,.06,.07), C.white, [0,.45,0]), part(rb(.36,.08,.22,.03), C.ink, [0,.06,0]), ...inside];
const FILES = {
  doc: () => card(...[.62,.53,.44,.35].map((y,i) => part(rb(i === 3 ? .2 : .36,.035,.02,.008), i ? C.glacier : C.ink, [i === 3 ? -.08 : 0,y,.035]))),
  sheet: () => card(part(rb(.4,.09,.02,.008), C.deep, [0,.64,.035]), ...[.52,.41,.3].flatMap(y => [-.135,0,.135].map(x => part(rb(.11,.08,.02,.008), C.glacier, [x,y,.035])))),
  image: () => card(part(slab(.42,.42,.02,.04), C.glacier, [0,.48,.03]), part(ball(.06,12), C.orange, [.1,.58,.045], [0,0,0], [1,1,.3]), part(cone(.14,.2,4), C.deep, [-.07,.38,.045], [0,Math.PI/4,0], [1,1,.15]), part(cone(.1,.14,4), C.deep, [.09,.35,.045], [0,Math.PI/4,0], [1,1,.15])),
  page: () => card(part(slab(.52,.13,.02,.05), C.ink, [0,.715,.03]), ...[-.18,-.11,-.04].map(x => part(ball(.02,8), C.white, [x,.715,.045])), part(rb(.38,.16,.02,.02), C.peach, [0,.54,.035]), part(rb(.38,.035,.02,.008), C.line, [0,.4,.035]), part(rb(.26,.035,.02,.008), C.line, [-.06,.32,.035])),
  link: () => [part(rb(.36,.08,.22,.03), C.ink, [0,.06,0]), part(cyl(.03,.03,.2,8), C.ink, [0,.16,0]), part(ball(.27,18), C.glacier, [0,.52,0]), part(new THREE.TorusGeometry(.275,.018,6,26), C.white, [0,.52,0]), part(new THREE.TorusGeometry(.275,.018,6,26), C.white, [0,.52,0], [0,Math.PI/2,0]), part(new THREE.TorusGeometry(.275,.018,6,26), C.white, [0,.52,0], [Math.PI/2,0,0])]
};
FILES.file = () => [part(rb(.52,.42,.4,.04), C.peach, [0,.24,0]), part(rb(.1,.44,.42,.02), C.orange, [0,.24,0]), part(rb(.16,.1,.02,.02), C.white, [.14,.3,.205])];
export const file = kind => mesh('file-' + (FILES[kind] ? kind : 'file'), FILES[kind] ?? FILES.file);

/* what a robot builds on its island: five pieces each, put up in this order */
const base = (w = 1.6, d = .7, c = C.stone) => [part(rb(w,.12,d,.05), c, [0,.06,0])];
const BUILDS = {
  website: [() => [...base(), ...[-.55,.55].map(x => part(cyl(.045,.045,.4,8), C.ink, [x,.3,0]))], () => [part(rb(1.6,1.15,.12,.06), C.white, [0,1.05,0])], () => [part(rb(1.6,.22,.15,.05), C.ink, [0,1.56,0]), ...[C.orange,C.peach,C.glacier].map((c,i) => part(ball(.045,10), c, [-.66+i*.13,1.56,.08]))],
    () => [part(slab(.62,.62,.05,.06), C.glacier, [-.38,1.05,.07]), part(ball(.1,12), C.orange, [-.24,1.2,.1], [0,0,0], [1,1,.3]), part(cone(.2,.28,4), C.deep, [-.44,.9,.1], [0,Math.PI/4,0], [1,1,.15])], () => [part(rb(.56,.09,.04,.02), C.ink, [.38,1.26,.07]), part(rb(.56,.05,.04,.015), C.line, [.38,1.12,.07]), part(rb(.42,.05,.04,.015), C.line, [.31,1.02,.07]), part(slab(.36,.16,.06,.07), C.orange, [.28,.83,.07])]],
  app: [() => [...base(1.2), part(rb(.5,.2,.4,.05), C.ink, [0,.2,0])], () => [part(slab(.96,1.62,.16,.17), C.ink, [0,1.08,0])], () => [part(slab(.82,1.44,.03,.12), C.wash, [0,1.08,.085])], () => [0,1,2,3,4,5].map(i => part(slab(.2,.2,.04,.05), [C.orange,C.glacier,C.peach,C.deep,C.white,C.orange][i], [-.25+i%3*.25,1.52-(i/3|0)*.28,.11])), () => [part(slab(.66,.34,.04,.07), C.white, [0,.92,.11]), part(rb(.4,.05,.02,.015), C.line, [-.06,.96,.135]), part(slab(.5,.18,.05,.08), C.orange, [0,.58,.11]), part(slab(.24,.05,.03,.02), C.ink, [0,1.74,.1])]],
  fullapp:[() => [...base(1.7,.8), part(rb(.7,.2,.4,.05), C.ink, [-.12,.2,-.05])], () => [part(slab(1.6,1.24,.14,.14), C.ink, [-.12,.92,-.05])], () => [part(slab(1.46,1.1,.03,.1), C.wash, [-.12,.92,.03]), part(ball(.13,14), C.deep, [-.12,1.27,.06], [0,0,0], [1,1,.35]), part(slab(.4,.17,.05,.085), C.deep, [-.12,1.07,.055])],
    () => [...[.88,.7].map(y => part(slab(.86,.13,.03,.05), C.white, [-.12,y,.06])), ...[-.42,-.33,-.24].map(x => part(ball(.024,8), C.ink, [x,.7,.08])), part(slab(.86,.14,.05,.06), C.orange, [-.12,.51,.065])],
    () => [part(slab(.56,.48,.26,.1), C.orange, [.68,.38,.34]), part(new THREE.TorusGeometry(.17,.05,8,20,Math.PI), C.ink, [.68,.66,.34]), ...[-1,1].map(q => part(cyl(.05,.05,.12,10), C.ink, [.68+q*.17,.62,.34])), part(ball(.06,12), C.ink, [.68,.42,.47], [0,0,0], [1,1,.5]), part(rb(.05,.15,.05,.015), C.ink, [.68,.33,.47])]],
  api:[() => [...base(1.7,.76,C.ink)], () => [part(rb(.78,.7,.6,.1), C.white, [0,.47,0]), part(slab(.52,.4,.03,.07), C.ink, [0,.47,.3])], () => [-1,1].flatMap(q => [part(cyl(.055,.055,.34,10), C.ink, [q*.52,.42,.06], [0,0,Math.PI/2]), part(cyl(.11,.11,.08,14), C.line, [q*.42,.42,.06], [0,0,Math.PI/2])]),
    () => [part(rb(.36,.36,.36,.07), C.glacier, [-.76,.42,.06]), part(rb(.36,.36,.36,.07), C.peach, [.76,.42,.06]), ...[-.13,0,.13].map((x,i) => part(ball(.045,10), [C.orange,C.white,C.glacier][i], [x,.47,.32]))],
    () => [part(cyl(.035,.035,.3,8), C.ink, [0,.92,0]), ...[-1,1].flatMap(q => [part(rb(.12,.4,.13,.04), C.orange, [q*.42,1.7,0]), part(rb(.12,.4,.13,.04), C.orange, [q*.42,1.27,0]), part(rb(.2,.11,.13,.05), C.orange, [q*.35,1.85,0]), part(rb(.2,.11,.13,.05), C.orange, [q*.35,1.13,0]), part(rb(.2,.14,.13,.04), C.orange, [q*.5,1.48,0])]), ...[-.17,0,.17].map(x => part(ball(.062,12), C.deep, [x,1.3,0])), part(rb(.98,.07,.2,.03), C.ink, [0,1.04,0])]],
  game: [() => [part(rb(1,.24,.86,.06), C.ink, [0,.12,0])], () => [part(rb(.9,.78,.72,.07), C.white, [0,.6,0])], () => [part(rb(.9,.86,.42,.07), C.orange, [0,1.38,-.13], [-.1,0,0]), part(slab(.7,.56,.04,.06), C.ink, [0,1.38,.09], [-.1,0,0])], () => [part(rb(.96,.1,.46,.04), C.glacier, [0,1.02,.26], [.18,0,0]), part(cyl(.022,.022,.2,8), C.ink, [-.22,1.15,.28]), part(ball(.065,12), C.orange, [-.22,1.27,.28]), ...[0,1,2].map(i => part(cyl(.05,.05,.05,12), [C.orange,C.white,C.deep][i], [.06+i*.14,1.09,.27]))],
    () => [part(rb(1,.26,.5,.07), C.ink, [0,1.9,-.1]), part(heartGeo(.15,.08), C.orange, [-.26,1.9,.18]), part(heartGeo(.15,.08), C.orange, [0,1.9,.18]), part(heartGeo(.15,.08), C.peach, [.26,1.9,.18]), ...[[0,3],[-1,2],[0,2],[1,2],[-1,1],[1,1],[-1,0],[0,0],[1,0]].map(([x,y]) => part(rb(.085,.085,.03,.01), C.glacier, [x*.09,1.24+y*.09,.115-y*.009]))]],
  data: [() => base(1.7), ...[[.5,C.glacier],[.85,C.deep],[1.2,C.peach]].map(([h,c],i) => () => [part(rb(.36,h,.36,.05), c, [-.52+i*.42,.12+h/2,0])]), () => [part(rb(.36,1.55,.36,.05), C.orange, [.74-.0,.9,0]), ...[[-.52,.85],[-.1,1.2],[.32,1.55]].map(([x,y]) => part(ball(.07,10), C.ink, [x,y,.12]))]],
  cloud: [() => [part(rb(1.05,.14,.78,.05), C.ink, [0,.07,0])], () => [part(rb(.9,.6,.64,.06), C.white, [0,.45,0]), ...[.32,.58].map(y => part(rb(.76,.17,.04,.02), C.ink, [0,y,.32]))], () => [part(rb(.9,.6,.64,.06), C.white, [0,1.06,0]), ...[.93,1.19].map(y => part(rb(.76,.17,.04,.02), C.ink, [0,y,.32]))], () => [.32,.58,.93,1.19].flatMap((y,i) => [part(ball(.035,8), C.orange, [-.28,y,.35]), part(ball(.035,8), C.glacier, [-.17,y,.35]), part(rb(.2+i%2*.1,.035,.02,.01), C.glacier, [.18,y,.345])]), () => [part(cyl(.03,.03,.3,8), C.ink, [0,1.5,0]), puff(0,1.84,0,.27,C.glacier), puff(.28,1.76,.02,.2,C.glacier), puff(-.28,1.76,.02,.21,C.glacier), puff(.06,1.98,-.02,.17,C.wash)]],
  writing: [() => [...base(1.5), part(rb(.9,.34,.4,.05), C.ink, [0,.28,-.02])], () => [part(rb(1.62,1.1,.09,.04), C.orange, [0,.98,-.08], [-.3,0,0])], () => [-1,1].map(q => part(rb(.76,1.02,.1,.04), C.white, [q*.385,.99,-.01], [-.3,q*.1,0])), () => [-1,1].flatMap(q => [0,1,2,3,4].map(i => part(rb(q > 0 && i === 4 ? .28 : .52,.045,.02,.01), i ? C.line : C.ink, [q*.385 - (q > 0 && i === 4 ? .12 : 0),1.3-i*.15,.02+i*.047], [-.3,q*.1,0]))), () => [part(cyl(.07,.07,.9,6), C.glacier, [.72,1.25,.42], [.25,0,-.5]), part(cone(.07,.18,6), C.peach, [.46,.78,.3], [.25,0,2.64]), part(cyl(.072,.072,.12,6), C.orange, [.96,1.69,.53], [.25,0,-.5])]],
  improve:[() => [...base(1.6,.76), part(rb(1.2,.56,.6,.05), GREY, [-.08,.4,-.04]), ...[[-.36,.52,.5],[-.28,.4,-.6],[-.38,.28,.4]].map(([x,y,r]) => part(rb(.035,.17,.02,.006), C.ink, [x,y,.265], [0,0,r]))], () => [part(rb(1.2,.66,.6,.06), C.white, [-.08,1.01,-.04])], () => [part(rb(1.36,.14,.74,.05), C.ink, [-.08,1.41,-.04]), part(cyl(.09,.09,.26,12), C.ink, [-.46,1.6,-.1]), part(cyl(.12,.12,.06,12), C.orange, [-.46,1.74,-.1])],
    () => [part(cyl(.23,.23,.1,20), C.glacier, [-.3,1.02,.29], [Math.PI/2,0,0]), ...Array.from({ length:8 }, (_,i) => part(rb(.1,.12,.1,.02), C.glacier, [-.3 + Math.sin(i*.7854)*.26,1.02 + Math.cos(i*.7854)*.26,.29], [0,0,-i*.7854])), part(cyl(.08,.08,.13,14), C.ink, [-.3,1.02,.29], [Math.PI/2,0,0]), ...[.7,-.7].map((r,i) => part(slab(.42,.14,.03,.06), C.peach, [.2,.42,.275+i*.012], [0,0,r]))],
    () => [part(rb(.17,1.02,.12,.05), C.orange, [.62,.68,.42], [-.16,0,-.16]), ...[-1,1].map(q => part(rb(.12,.32,.13,.04), C.ink, [.73+q*.13,1.36+q*-.02,.31], [-.16,0,-.16 - q*.22])), part(rb(.36,.17,.13,.05), C.ink, [.705,1.2,.335], [-.16,0,-.16]), part(cyl(.14,.14,.12,16), C.ink, [.54,.2,.5], [Math.PI/2-.16,0,0])]],
  learn:  [() => [...base(1.7,.76), ...[-.62,.62].map(x => part(cyl(.05,.05,.62,8), C.ink, [x,.4,-.1]))], () => [part(rb(1.62,1.06,.1,.05), C.orange, [0,1.12,-.1]), part(slab(1.44,.88,.04,.04), C.deep, [0,1.12,-.04])], () => [part(rb(.62,.06,.02,.01), C.white, [-.3,1.4,-.01]), part(rb(.9,.035,.02,.01), C.glacier, [-.16,1.24,-.01]), part(rb(.72,.035,.02,.01), C.glacier, [-.25,1.13,-.01]), ...[[.34,.95,C.peach],[.5,1.02,C.orange],[.34,1.2,C.white]].map(([x,y,c]) => part(ball(.055,10), c, [x,y,0], [0,0,0], [1,1,.4])), part(rb(.3,.05,.14,.02), C.ink, [0,.6,.02])],
    () => [...[[.66,C.glacier,.1],[.58,C.peach,-.12],[.5,C.orange,.16]].map(([w,c,r],i) => part(rb(w,.13,.42,.03), c, [.5,.185+i*.13,.42], [0,r,0])), part(cyl(.05,.05,.42,6), C.orange, [-.45,.17,.42], [0,.4,Math.PI/2]), part(cone(.05,.13,6), C.cream, [-.21,.17,.31], [0,.4,-Math.PI/2])], () => [part(cyl(.2,.24,.18,16), C.ink, [.5,.66,.42]), part(rb(.66,.05,.66,.02), C.ink, [.5,.77,.42], [0,.5,0]), part(ball(.04,8), C.orange, [.5,.81,.42]), part(cyl(.014,.014,.26,6), C.orange, [.76,.66,.56])]]
};
export const KINDS = Object.keys(BUILDS);
const scaffold = () => mesh('scaffold', () => [...[-1,1].flatMap(x => [-1,1].map(z => part(cyl(.028,.028,1.9,7), C.ink, [x*.98,.95,z*.42-.1]))), ...[.75,1.45].flatMap(y => [part(cyl(.022,.022,1.96,6), C.ink, [0,y,-.52], [0,0,Math.PI/2]), ...[-1,1].map(x => part(rb(.07,.05,.86,.015), C.peach, [x*.98,y,-.1]))]), part(rb(.3,.24,.3,.03), C.peach, [1.02,.12,.62]), part(rb(.24,.2,.24,.03), C.white, [1.05,.34,.62], [0,.4,0])]);
export function site(kind) { const g = new THREE.Group(); BUILDS[kind].forEach((make, i) => { const m = mesh(`build-${kind}-${i}`, make); m.userData.piece = i; m.scale.setScalar(.001); g.add(m); }); const s = scaffold(); s.scale.setScalar(.001); g.add(s); g.userData.scaffold = s; return g; }
export const hammer = () => mesh('hammer', () => [part(cyl(.026,.026,.46,8), C.peach, [0,-.36,.16], [Math.PI/2,0,0]), part(rb(.13,.3,.13,.03), C.ink, [0,-.36,.38])]);
