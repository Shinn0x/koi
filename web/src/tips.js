/* What an icon does, in words, after a short wait or as soon as the keyboard is on it. One small box for all of them, always on top. */
export function tips(where = 'button.icon, a.icon, .act, [data-tip]') {
  const tip = document.createElement('div'); tip.id = 'tip'; tip.popover = 'manual'; tip.setAttribute('aria-hidden', 'true'); document.body.append(tip); let wait, on = null; // hidden for screen readers: they have the button's name
  const words = b => { if (b.title) { b.dataset.tip = b.title; b.removeAttribute('title'); } return b.dataset.tip || b.getAttribute('aria-label'); };
  const hide = () => { clearTimeout(wait); on = null; if (tip.matches(':popover-open')) tip.hidePopover(); };
  const show = b => { const t = words(b); if (!t || !b.isConnected || b.getAttribute('aria-expanded') === 'true') return; on = b; tip.textContent = t; if (tip.matches(':popover-open')) tip.hidePopover(); tip.showPopover(); const r = b.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight, under = r.bottom + 6 + h < innerHeight; tip.style.left = Math.max(6, Math.min(innerWidth - w - 6, r.left + r.width/2 - w/2)) + 'px'; tip.style.top = (under ? r.bottom + 6 : r.top - h - 6) + 'px'; };
  const of = e => e.target instanceof Element ? e.target.closest(where) : null;
  addEventListener('pointerover', e => { if (e.pointerType === 'touch') return; const b = of(e); if (b === on) return; const warm = !!on; hide(); if (b) { words(b); wait = setTimeout(show, warm ? 60 : 350, b); } });
  addEventListener('focusin', e => { const b = of(e); if (b && b.matches(':focus-visible')) { on = b; wait = setTimeout(show, 0, b); } else hide(); }); // a little later: while a menu opens, the browser refuses a second one
  for (const k of ['pointerdown', 'keydown', 'wheel', 'blur']) addEventListener(k, hide, { capture:true, passive:true });
  document.addEventListener('focusout', hide); document.documentElement.addEventListener('pointerleave', hide);
}
