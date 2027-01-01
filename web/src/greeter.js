/* The robot that says hello on the page about Shin: alive on a small island, with a koi around it. It waves, looks at your mouse, and jumps when you click it.
   It is drawn only while you can see it, with the renderer the page already has. */
import * as THREE from 'three';
import * as M from './models.js';
const LOOP = 9, JUMP = .95, ease = (a, b, k, dt) => a + (b - a)*(1 - Math.exp(-k*dt)), part = (t, from, to) => t < from || t > to ? 0 : Math.sin((t - from)/(to - from)*Math.PI);
export function greeter(button, { render, calm }) {
  const canvas = button.querySelector('canvas'); let s = null, cam, bot, fish, clock = 0, jump = 9, still = false, mouse = null, sees = 0; const look = { x:0, y:0 };
  function make() {
    s = new THREE.Scene(); cam = new THREE.PerspectiveCamera(24, 1, .5, 60); const sun = new THREE.DirectionalLight(0xffffff, 2.1), low = new THREE.DirectionalLight(M.C.peach, .5); sun.position.set(-3,6,5); low.position.set(6,2,-4); s.add(new THREE.HemisphereLight(0xffffff, M.C.glacier, 1.7), sun, low);
    const env = M.ENVS[0], isle = new THREE.Group(); isle.add(M.rock(1.5, env, 3), M.edge(1.5, env)); s.add(isle); bot = M.robot('cap', 1.1); bot.shut.visible = false; s.add(bot.g); fish = M.koi('sun'); fish.scale.setScalar(.62); s.add(fish); }
  const size = () => { const r = canvas.getBoundingClientRect(), p = Math.min(2, devicePixelRatio); if (!r.width || !s) return false; const w = Math.round(r.width*p), h = Math.round(r.height*p); if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; still = false; } cam.aspect = w/h; const d = 9.6*Math.max(1, 1/cam.aspect); cam.position.set(0, .26*d, .96*d); cam.lookAt(0, .55, 0); cam.updateProjectionMatrix(); return true; };
  addEventListener('pointermove', e => { mouse = [e.clientX, e.clientY]; sees = 2.5; }, { passive:true }); button.addEventListener('click', () => { if (!calm.matches && jump > JUMP) jump = 0; });
  return {
    get jumping() { return jump < JUMP; }, get frames() { return clock; }, get look() { return look.y; },
    draw(dt) {
      if (!button.checkVisibility()) return; if (!s) make(); if (!size()) return; const quiet = calm.matches; if (quiet && still) return; still = quiet; if (!quiet) { clock += dt; jump += dt; sees = Math.max(0, sees - dt); }
      const t = quiet ? 1.1 : clock % LOOP, j = jump < JUMP ? jump/JUMP : 0, up = Math.sin(j*Math.PI), hop = part(t, 6.3, 6.8) + part(t, 6.85, 7.25)*.6, wave = Math.min(1, part(t, 0, 2.6)*2.2), b = canvas.getBoundingClientRect();
      const to = mouse && sees ? [Math.max(-1, Math.min(1, (mouse[0] - b.x - b.width/2)/320)), Math.max(-1, Math.min(1, (mouse[1] - b.y - b.height/2)/320))] : [part(t, 3, 4.3)*-.9 + part(t, 4.6, 5.9)*.9, 0]; look.y = ease(look.y, to[0], 7, dt); look.x = ease(look.x, to[1], 7, dt);
      bot.g.position.y = up*.75 + hop*.2; bot.g.rotation.y = .12 + look.y*.25 + (1 - (1 - j)**2)*(j ? Math.PI*2 : 0); bot.headG.rotation.set(look.x*.22, look.y*.55, wave*-.1); bot.top.position.y = quiet ? 0 : Math.sin(clock*2.4)*.018;
      bot.aR.rotation.set(0, 0, j ? 2.7*Math.min(1, up*2) : .16 + wave*(2.35 + (quiet ? 0 : Math.sin(clock*11)*.28))); bot.aL.rotation.set(0, 0, j ? -2.7*Math.min(1, up*2) : -.16 - hop*.7); for (const l of [bot.L, bot.R]) l.rotation.x = up*-.5 + hop*-.25;
      const shut = !quiet && clock % 3.7 > 3.57; bot.eyes.scale.y = shut ? .12 : 1; bot.eyes.position.y = shut ? 1.01 : 0;
      const a = quiet ? .9 : clock*.75; fish.position.set(Math.sin(a)*2.05, .15 + (quiet ? 0 : Math.sin(clock*1.3)*.16), Math.cos(a)*2.05); fish.rotation.y = a + Math.PI/2; M.swim(fish, clock*5); render(s, cam, canvas); },
  };
}
