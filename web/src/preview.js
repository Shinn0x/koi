/* The picture beside the New agent form: the robot and the island this agent will get. It is drawn only while something moves,
   with the renderer the page already has, so an open form costs nothing. */
import * as THREE from 'three';
import * as M from './models.js';
const GROW = .4, LAG = .06; // seconds
export function preview(canvas, { render, calm }) {
  const s = new THREE.Scene(), cam = new THREE.PerspectiveCamera(26, 1, .5, 60), sun = new THREE.DirectionalLight(0xffffff, 2.1), low = new THREE.DirectionalLight(M.C.peach, .5); sun.position.set(-3,6,5); low.position.set(6,2,-4); s.add(new THREE.HemisphereLight(0xffffff, M.C.glacier, 1.7), sun, low);
  let isle = null, build = null, bot = null, kind, clock = 9, stale = false, off = null;
  const size = () => { const r = canvas.getBoundingClientRect(), p = Math.min(2, devicePixelRatio); if (!r.width) { canvas.width = 0; return; } canvas.width = Math.round(r.width*p); canvas.height = Math.round(r.height*p); cam.aspect = r.width/r.height; const d = 13.2*Math.max(1, 1/cam.aspect); cam.position.set(.3*d,.42*d,.85*d); cam.lookAt(0,-.1,0); cam.updateProjectionMatrix(); stale = true; };
  return {
    get moving() { return stale; }, get shown() { return isle && (kind || 'general'); },
    open({ env, hat, id }, k) {
      isle = new THREE.Group(); isle.add(M.rock(2.65, env, id), M.edge(2.65, env)); for (const [name, deg, inset, scale] of env.props) { const t = deg*Math.PI/180, p = M.prop(name), R = 2.65 - inset - .12; p.position.set(Math.sin(t)*R, .01, Math.cos(t)*R); p.rotation.y = t > Math.PI ? .35 : -.35; p.scale.setScalar(scale); isle.add(p); }
      bot = M.robot(hat, 1.16); bot.shut.visible = false; isle.add(bot.g); s.add(isle); off = new ResizeObserver(size); off.observe(canvas); size(); kind = undefined; this.show(k); clock = 9; },
    show(k) {
      if (!isle || k === kind) return; kind = k; build?.removeFromParent();
      if (k) { build = M.site(k); build.userData.scaffold.visible = false; build.position.set(.42,0,-.45); build.rotation.y = .12; } else { const d = M.desk(), x = M.screen(); build = new THREE.Group(); build.add(d, x); build.position.set(0,0,.28); }
      isle.add(build); clock = calm.matches ? 9 : 0; stale = true; },
    /* true while it still moves */
    draw(dt) {
      if (!isle || !stale || !canvas.width) return false; clock += dt; const t = Math.min(1, clock/GROW), wave = Math.sin(t*Math.PI);
      build.children.forEach((m, i) => { const q = Math.max(0, Math.min(1, (clock - i*LAG)/(GROW - 4*LAG))); m.scale.setScalar(Math.max(.001, 1 - (1 - q)**3 + Math.sin(q*Math.PI)*.08)); });
      if (kind) { bot.g.position.set(-.95,0,.25); bot.g.rotation.y = .55; bot.aL.rotation.set(-.3,0,.1); bot.aR.rotation.set(0,0,2.5 - wave*.5); } else { bot.g.position.set(0,0,-.5); bot.g.rotation.y = 0; bot.aL.rotation.set(-1.15,0,.22); bot.aR.rotation.set(-1.15,0,-.22); }
      bot.top.position.y = wave*.14; bot.headG.rotation.z = kind ? -.06 : 0; render(s, cam, canvas); this.frames = (this.frames ?? 0) + 1; stale = clock < GROW + .1; return stale; },
    close() { off?.disconnect(); off = null; isle?.removeFromParent(); isle = build = bot = null; canvas.width = canvas.height = 0; } // the shapes belong to the page's own robots and islands
  };
}
