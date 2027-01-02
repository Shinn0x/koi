/* The window that shows a file. The person chooses how large the window is, and how large what it shows is.
   Everything has limits, so the window never leaves the screen, its buttons always fit, and words never become too small to read. */
import { el, icon } from './sheet.js';
const LIMITS = { image:[100, 600], text:[80, 200], page:[50, 200] }, STEPS = [50, 67, 80, 90, 100, 110, 125, 150, 175, 200, 250, 300, 400, 500, 600], LEAST = [416, 320], KEY = 'koi.viewer';
const clamp = (v, [a, b]) => Math.min(b, Math.max(a, v)), FULL = 'M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7', LESS = 'M20 10h-6V4M14 10l7-7M4 14h6v6M10 14l-7 7';

export function makeViewer(d) {
  const sheet = d.querySelector('.sheet'), most = () => [innerWidth - 24, innerHeight - 24];
  let want = { pic:{ full:true }, doc:{}, text:100, page:100 }, kind = null, x = null, z = 100;   // want: what was asked for. x: what is shown now, z: how large, in percent
  try { const s = JSON.parse(localStorage.getItem(KEY)), size = (o, usual) => o && typeof o === 'object' ? { full:!!o.full, ...(Number.isFinite(o.w) && Number.isFinite(o.h) ? { w:o.w, h:o.h } : {}) } : usual; if (s) want = { pic:size(s.pic, want.pic), doc:size(s.doc, {}), ...Object.fromEntries(['text', 'page'].map(k => [k, Number.isFinite(s[k]) ? clamp(s[k], LIMITS[k]) : 100])) }; } catch { /* private window or old data */ }
  const save = () => { try { localStorage.setItem(KEY, JSON.stringify(want)); } catch { /* still works, only not after a reload */ } }, mine = () => want[kind === 'image' ? 'pic' : 'doc'];

  const less = icon('M6 12h12', 'Smaller', () => step(-1)), more = icon('M12 6v12M6 12h12', 'Larger', () => step(1)), now = el('button', 'percent'), zoom = el('div', 'zoom'), whole = icon(FULL, 'Full window', () => { mine().full = !mine().full; save(); size(); }), corner = el('button', 'corner');
  now.type = corner.type = 'button'; now.onclick = () => to(100); zoom.append(less, now, more); zoom.setAttribute('role', 'group'); zoom.setAttribute('aria-label', 'Size of what you see'); whole.classList.add('whole'); d.querySelector('header a').before(zoom, whole);
  corner.title = 'Drag to change the size. Double-click for the normal size.'; corner.setAttribute('aria-label', 'Size of this window. Drag it, or use the arrow keys. Enter brings back the normal size.'); corner.innerHTML = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19 9L9 19M19 15l-4 4"/></svg>'; d.append(corner);

  /* the window */
  function size() { const { w, h, full } = mine(); d.classList.toggle('full', !!full); for (const [k, v] of [['--vw', w], ['--vh', h]]) v ? d.style.setProperty(k, v + 'px') : d.style.removeProperty(k); const t = full ? 'Normal size' : 'Full window'; whole.setAttribute('aria-label', t); whole.title = t; whole.querySelector('path').setAttribute('d', full ? LESS : FULL); }
  const resize = (w, h) => { const [W, H] = most(); Object.assign(mine(), { w:Math.round(Math.min(W, Math.max(LEAST[0], w))), h:Math.round(Math.min(H, Math.max(LEAST[1], h))), full:false }); size(); }, usual = () => { const m = mine(); delete m.w; delete m.h; m.full = false; save(); size(); };
  let moving = null, moved = 0;   // the window stays in the middle, so it grows on both sides and the corner stays under the mouse
  corner.addEventListener('pointerdown', e => { if (e.button) return; moving = { x:e.clientX, y:e.clientY, w:d.offsetWidth, h:d.offsetHeight, was:{ ...mine() } }; corner.setPointerCapture(e.pointerId); d.classList.add('sizing'); });
  corner.addEventListener('pointermove', e => { if (!moving || !moving.far && Math.hypot(e.clientX - moving.x, e.clientY - moving.y) < 4) return; moving.far = true; resize(moving.w + 2*(e.clientX - moving.x), moving.h + 2*(e.clientY - moving.y)); });
  const drop = back => { if (!moving) return; if (back) { want[kind === 'image' ? 'pic' : 'doc'] = moving.was; size(); } else if (moving.far) { save(); moved = performance.now(); } moving = null; d.classList.remove('sizing'); };
  corner.addEventListener('pointerup', () => drop()); corner.addEventListener('lostpointercapture', () => drop()); corner.addEventListener('pointercancel', () => drop(true)); corner.addEventListener('dblclick', usual);
  addEventListener('click', e => { if (performance.now() - moved < 300 && e.target === d) e.stopImmediatePropagation(); }, true);   // the end of a drag beside the window doesn't close it
  corner.addEventListener('keydown', e => { const by = e.shiftKey ? 80 : 20, go = { ArrowRight:[by, 0], ArrowLeft:[-by, 0], ArrowDown:[0, by], ArrowUp:[0, -by] }[e.key]; if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); return usual(); } if (!go) return; e.preventDefault(); resize(d.offsetWidth + go[0], d.offsetHeight + go[1]); save(); });

  /* what it shows */
  function draw() {
    zoom.hidden = !kind || !x; if (zoom.hidden) return; const [a, b] = LIMITS[kind]; now.textContent = z + '%'; now.setAttribute('aria-label', `${z}%. Back to 100%`); now.title = 'Back to 100%'; less.setAttribute('aria-disabled', z <= a); more.setAttribute('aria-disabled', z >= b);
    if (kind === 'text') x.style.zoom = z/100;
    else if (kind === 'page') Object.assign(x.style, { width:`${1e4/z}%`, height:`${1e4/z}%`, transform:`scale(${z/100})` });
    else if (x.naturalWidth) { const c = getComputedStyle(sheet), W = sheet.offsetWidth - parseFloat(c.paddingLeft)*2, H = sheet.offsetHeight - parseFloat(c.paddingTop)*2, k = Math.min(W/x.naturalWidth, H/x.naturalHeight, 4)*z/100; x.style.width = Math.floor(x.naturalWidth*k) + 'px'; x.style.height = Math.floor(x.naturalHeight*k) + 'px'; sheet.classList.toggle('can', z > 100); }
  }
  function to(v, p) { // p: the point that stays where it is, usually the middle
    if (!kind || !x) return; const r = sheet.getBoundingClientRect(), [px, py] = p ?? [r.left + r.width/2, r.top + (kind === 'text' ? 0 : r.height/2)], b = x.getBoundingClientRect(), fx = (px - b.left)/b.width, fy = (py - b.top)/b.height;
    z = Math.round(clamp(v, LIMITS[kind])); if (kind !== 'image') { want[kind] = z; save(); } draw(); if (kind === 'page') return; const n = x.getBoundingClientRect(); sheet.scrollLeft += n.left + fx*n.width - px; sheet.scrollTop += n.top + fy*n.height - py;
  }
  function step(way) { const l = STEPS.filter(s => (way > 0 ? s > z : s < z) && !(kind === 'image' && s === 110)); to((way > 0 ? l[0] : l.at(-1)) ?? z); }
  d.addEventListener('keydown', e => { if (e.ctrlKey || e.metaKey || e.altKey || zoom.hidden) return; const go = { '+':() => step(1), '=':() => step(1), '-':() => step(-1), 0:() => to(100) }[e.key]; if (go) { e.preventDefault(); go(); } });
  sheet.addEventListener('wheel', e => { if (!e.ctrlKey && !e.metaKey || zoom.hidden) return; e.preventDefault(); to(z*Math.exp(-clamp(e.deltaY*(e.deltaMode ? 30 : 1), [-400, 400])*.002), [e.clientX, e.clientY]); }, { passive:false });   // also two fingers on a touchpad
  sheet.addEventListener('dblclick', e => { if (e.target === x && kind === 'image') to(z > 100 ? 100 : 250, [e.clientX, e.clientY]); });
  let held = null; sheet.addEventListener('pointerdown', e => { if (e.button || e.pointerType !== 'mouse' || kind !== 'image' || e.target !== x || z <= 100) return; held = [e.clientX, e.clientY, sheet.scrollLeft, sheet.scrollTop]; sheet.setPointerCapture(e.pointerId); sheet.classList.add('held'); });
  sheet.addEventListener('pointermove', e => { if (held) { sheet.scrollLeft = held[2] + held[0] - e.clientX; sheet.scrollTop = held[3] + held[1] - e.clientY; } }); for (const k of ['pointerup', 'pointercancel', 'lostpointercapture']) sheet.addEventListener(k, () => { held = null; sheet.classList.remove('held'); });
  new ResizeObserver(() => { if (kind === 'image') draw(); }).observe(sheet);

  return {
    /* before the file is there: the window has its size. what: 'image', 'text', 'page', or null for what has buttons of its own, like a PDF */
    begin(what, picture) { kind = picture ? 'image' : what; x = null; z = 100; d.classList.toggle('pic', kind === 'image'); sheet.classList.remove('can'); sheet.classList.toggle('web', what === 'page' || what === null); size(); draw(); },
    show(e) { x = e; if (kind === 'image') { e.draggable = false; e.addEventListener('load', draw); } else if (kind) z = want[kind]; draw(); sheet.scrollTo(0, 0); }
  };
}
