/* Two pieces the panel and the coming Review view share. No library. */
const el = (t, c) => { const e = document.createElement(t); if (c) e.className = c; return e; };

/* A box whose side edge can be dragged, with buttons for minimized, normal and full page. It sets --w and data-size on
   the box, and remembers in localStorage[key] what was asked for: a smaller window only limits what is shown.
   min, max, normal and wide are pixels, or functions that return them. The box must not clip, because the handle sticks out. */
export function resizable(box, { edge = 'left', key, label = 'Resize the panel', min, max, normal, wide, full = 'Full page', step = 16, leap = 80, phone = '(max-width:44rem)', buttons, onchange }) {
  const px = v => Math.round(typeof v === 'function' ? v() : v), small = matchMedia(phone), clamp = (v, a, b) => Math.min(b, Math.max(a, v));
  const top = () => Math.max(px(min), Math.min(px(max), px(wide)));
  let want = { size:'normal', back:'normal', width:null };            // what the person asked for, kept as asked
  try { const s = JSON.parse(localStorage.getItem(key)); if (s && ['normal','wide','min'].includes(s.size)) want = { size:s.size, back:s.back === 'wide' ? 'wide' : 'normal', width:Number.isFinite(s.width) ? s.width : null }; } catch { /* private window or old data */ }
  const save = () => { try { localStorage.setItem(key, JSON.stringify(want)); } catch { /* still works, only not after a reload */ } };
  const width = () => want.size === 'wide' ? px(wide) : clamp(want.width ?? px(normal), px(min), top());   // what fits right now

  const handle = el('div', 'handle'); handle.tabIndex = 0; handle.title = 'Drag to resize. Double-click to reset.';
  for (const [k, v] of Object.entries({ role:'separator', 'aria-orientation':'vertical', 'aria-label':label })) handle.setAttribute(k, v);
  if (box.id) handle.setAttribute('aria-controls', box.id); box.prepend(handle);

  let moving = null;
  function draw() {
    const w = width(); box.style.setProperty('--w', w + 'px'); box.dataset.size = want.size;
    handle.setAttribute('aria-valuemin', px(min)); handle.setAttribute('aria-valuemax', px(wide)); handle.setAttribute('aria-valuenow', w); handle.setAttribute('aria-valuetext', want.size === 'wide' ? full : `${w} pixels wide`);
    if (buttons) for (const b of buttons.children) b.setAttribute('aria-pressed', b.dataset.to === want.size);
    onchange?.({ size:want.size, width:w, phone:small.matches, moving:!!moving });
  }
  function set(size) { if (size === 'min' && want.size !== 'min') want.back = want.size; want.size = size === 'open' ? want.back : size; save(); draw(); }
  function to(w, keep = true) { // between the largest dragged size and full page it goes to the nearer one
    if (w > top() && w > (top() + px(wide)) / 2) want.size = 'wide'; else { want.size = 'normal'; want.width = clamp(w, px(min), top()); }
    if (keep) save(); draw();
  }
  function reset() { want = { size:'normal', back:'normal', width:null }; save(); draw(); }

  const out = edge === 'left' ? -1 : 1; // the direction that makes the box wider
  handle.addEventListener('pointerdown', e => { if (e.button) return; moving = { x:e.clientX, w:width(), was:{ ...want }, far:false }; handle.setPointerCapture(e.pointerId); box.classList.add('sizing'); });
  handle.addEventListener('mousedown', e => { e.preventDefault(); handle.focus({ preventScroll:true, focusVisible:false }); }); // no text selection, and no dragging of selected text
  handle.addEventListener('pointermove', e => { if (!moving) return; const d = (e.clientX - moving.x) * out; if (!moving.far && Math.abs(d) < 4) return; moving.far = true; to(moving.w + d, false); });
  const drop = cancel => { if (!moving) return; if (cancel) want = moving.was; else if (moving.far) save(); moving = null; box.classList.remove('sizing'); draw(); };
  handle.addEventListener('pointerup', () => drop()); handle.addEventListener('pointercancel', () => drop(true)); handle.addEventListener('lostpointercapture', () => drop());
  handle.addEventListener('dblclick', reset);
  handle.addEventListener('keydown', e => {
    if (e.key === 'Escape' && moving) { e.stopPropagation(); return drop(true); }
    const by = e.shiftKey ? leap : step, w = width(), go = { ArrowLeft:() => to(w - by*out), ArrowRight:() => to(w + by*out), PageUp:() => to(w + leap), PageDown:() => to(w - leap), Home:() => to(px(min)), End:() => set('wide'), Enter:reset }[e.key];
    if (!go || e.ctrlKey || e.metaKey || e.altKey) return; e.preventDefault();
    if (want.size === 'wide' && ['ArrowLeft','ArrowRight','PageDown'].includes(e.key) && (e.key === 'PageDown' || (e.key === 'ArrowRight') === (out < 0))) return to(top());
    if (want.size === 'normal' && w >= top() && (e.key === 'PageUp' || (e.key === 'ArrowLeft') === (out < 0) && e.key.startsWith('Arrow'))) return set('wide');
    go();
  });

  if (buttons) { buttons.setAttribute('role', 'group'); buttons.setAttribute('aria-label', 'Panel size');
    for (const [size, name, d] of [['min','Minimize','<path d="M6 18h12"/>'], ['normal','Normal size','<path d="M4 5h16v14H4z"/><path d="M14.5 5v14"/>'], ['wide','Full page','<path d="M14 4h6v6M20 4l-7 7M10 20H4v-6M4 20l7-7"/>']]) {
      const b = el('button', 'icon'); b.type = 'button'; b.dataset.to = size; b.setAttribute('aria-label', name); b.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${d}</svg>`; b.onclick = () => set(size); buttons.append(b); } }
  addEventListener('resize', draw); small.addEventListener('change', draw); draw();
  return { set, to, reset, get size() { return want.size; }, get width() { return width(); }, get phone() { return small.matches; }, redraw:draw };
}

/* A list that follows its newest line only while you are at the bottom. Otherwise it holds the message you are reading at the
   same height on screen, also when the width changes and every line wraps differently.
   Each child of the list needs a data-id that stays the same between updates. */
export function follow(box, list, { button, near = 40, onpaint }) {
  let at = null, fresh = 0, mine = -1, shape = '', hand = -1e9;          // at: the message being read, or null while following
  const left = () => box.scrollHeight - box.clientHeight - box.scrollTop;
  const now = () => [box.clientWidth, box.clientHeight, box.scrollHeight].join();
  const put = y => { box.scrollTop = y; mine = box.scrollTop; };
  const paint = () => { button.hidden = !at || left() < near; const c = button.querySelector('.count'); c.hidden = !fresh; c.textContent = `${fresh} new`; onpaint?.(); };
  function look() {
    if (left() < near) return null; const t = box.getBoundingClientRect().top; let cut = null;
    for (const li of list.children) { const r = li.getBoundingClientRect(); if (r.bottom <= t) continue; if (r.top >= t) { if (!cut || r.top - t < box.clientHeight * .6) return { id:li.dataset.id, px:r.top - t }; break; } cut = { id:li.dataset.id, part:(t - r.top) / r.height }; }
    return cut;
  }
  function hold() {
    if (!box.clientHeight) return;                          // hidden: keep everything for later
    shape = now(); if (!at) { put(box.scrollHeight); return paint(); }
    const li = [...list.children].find(x => x.dataset.id === at.id) ?? list.firstElementChild; if (!li) return;
    const r = li.getBoundingClientRect(), t = box.getBoundingClientRect().top; put(box.scrollTop + r.top - t + (at.part ? at.part * r.height : -(at.px ?? 0))); paint();
  }
  for (const k of ['wheel','touchmove','pointerdown','keydown']) box.addEventListener(k, () => { hand = performance.now(); }, { passive:true });
  box.addEventListener('scroll', () => { if (Math.abs(box.scrollTop - mine) < 1 || now() !== shape && performance.now() - hand > 300) return; // ours, or the layout moved and hold() comes next
     mine = -1; at = look(); if (!at) fresh = 0; paint(); }, { passive:true });
  const seen = new ResizeObserver(hold); seen.observe(box); seen.observe(list);
  const end = () => { at = null; fresh = 0; hold(); };
  button.onclick = () => { end(); box.focus({ preventScroll:true }); };
  /* something came in above. What you read stays where it is */
  const above = change => { if (!box.clientHeight) return change(); /* hidden: hold() finds the place again */ const y = box.scrollHeight - box.scrollTop; change(); if (!at) return hold(); put(box.scrollHeight - y); shape = now(); at = look(); paint(); };
  /* the message of yours above what you see. False when there is none in the list */
  function yours() { const t = box.getBoundingClientRect().top, l = [...list.querySelectorAll(':scope > .you')].filter(x => x.getBoundingClientRect().top < t - 4).at(-1); if (!l) return false; put(box.scrollTop + l.getBoundingClientRect().top - t - 12); at = look(); paint(); return true; }
  return { end, hold, above, yours, update(change, added = 0) { if (box.clientHeight && left() < near) at = null; change(); if (at) fresh += added; hold(); }, save:() => ({ at, fresh }), load(s) { at = s?.at ?? null; fresh = s?.fresh ?? 0; hold(); }, get following() { return !at; } };
}
