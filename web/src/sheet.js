/* Small windows and menus that every part of the page can use. */
import { clock, exact } from './words.js';
export const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
/* a time: short to read, and exact when you point at it */
export const timeOf = (ms, text = clock(ms)) => { const t = el('time', '', text); t.dateTime = new Date(ms).toISOString(); t.title = exact(ms); return t; };
export const but = (t, f, c = 'btn') => { const b = el('button', c, t); b.type = 'button'; b.onclick = f; return b; };
export const icon = (d, label, f) => { const b = but('', f, 'icon'); b.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`; b.setAttribute('aria-label', label); b.title = label; return b; };
const X = 'M6 6l12 12M18 6L6 18', kept = k => { try { return JSON.parse(sessionStorage.getItem(k)); } catch { return null; } }, keep = (k, v) => { try { v ? sessionStorage.setItem(k, JSON.stringify(v)) : sessionStorage.removeItem(k); } catch { /* private window */ } };

/* One question. fields: [{ name, label, value, rows, placeholder, need, tip }]. yes and no are buttons: [text, run]. run(values) can refuse by throwing:
   its sentence is shown beside the field named in error.field, or above the buttons. draft: what was typed is kept under this name until it was sent */
export function sheet({ title, text, parts = [], fields = [], more = [], yes, no = ['Cancel'], draft, wide, wrong:bad }) {
  const box = el('dialog', 'sheetBox' + (wide ? ' wide' : '')), form = el('form'), head = el('header'), h = el('h2', '', title), body = el('div', 'body'), foot = el('footer'), said = el('p', 'err'), from = document.activeElement, old = draft && kept(draft) || {}, inputs = {}, errs = {}; let busy = false;
  h.id = 'sheetT'; h.tabIndex = -1; box.setAttribute('aria-labelledby', 'sheetT'); form.noValidate = true; said.setAttribute('role', 'alert'); said.hidden = true; head.append(h, icon(X, 'Close', () => box.close()));
  if (text) body.append(...[text].flat().map(t => el('p', bad ? 'copyable' : '', t))); /* what went wrong can be copied */ body.append(...parts);
  for (const f of fields) { const w = el('div', 'field'), l = el('label', '', f.label), i = el(f.rows ? 'textarea' : 'input'), e = el('p', 'err'); i.id = 'sheet-' + f.name; l.htmlFor = i.id; if (f.rows) i.rows = f.rows; else { i.type = 'text'; i.autocomplete = 'off'; i.spellcheck = false; } i.value = old[f.name] ?? f.value ?? ''; i.placeholder = f.placeholder ?? ''; if (f.most) i.maxLength = f.most; e.id = i.id + '-e'; e.hidden = true; i.setAttribute('aria-describedby', e.id); inputs[f.name] = i; errs[f.name] = e; w.append(l, i); if (f.tip) w.append(el('p', 'tip', f.tip)); w.append(e); body.append(w);
    i.oninput = () => { wrong(f.name, ''); if (draft) keep(draft, values()); }; if (f.rows) i.onkeydown = e => { if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing) { e.preventDefault(); form.requestSubmit(); } }; }
  const values = () => Object.fromEntries(Object.entries(inputs).map(([k, i]) => [k, i.value.trim()])), wrong = (k, t) => { errs[k].textContent = t; errs[k].hidden = !t; inputs[k].toggleAttribute('aria-invalid', !!t); if (t) inputs[k].setAttribute('aria-invalid', 'true'); };
  const run = async (b, f, checked) => { if (busy) return; said.hidden = true; const v = values(); if (checked) { const bad = fields.filter(x => x.need && !v[x.name]); for (const x of bad) wrong(x.name, x.need); if (bad.length) return inputs[bad[0].name].focus(); } if (!f) return box.close(); busy = true; b.setAttribute('aria-disabled', 'true'); try { await f(v); if (draft) keep(draft); box.close(); } catch (e) { const k = errs[e.field] ? e.field : null; if (k) { wrong(k, e.message); inputs[k].focus(); } else { said.textContent = e.message; said.hidden = false; } } busy = false; b.removeAttribute('aria-disabled'); };
  const ok = el('button', 'btn primary', yes[0]), other = no && but(no[0], () => run(other, no[1])); form.onsubmit = e => { e.preventDefault(); run(ok, yes[1], true); }; body.append(...more, said); foot.append(...(other ? [other] : []), ok); form.append(head, body, foot); box.append(form); document.body.append(box);
  box.addEventListener('close', () => { box.remove(); if (from?.isConnected && (!document.activeElement || document.activeElement === document.body)) from.focus({ preventScroll:true }); }); box.showModal(); const first = Object.values(inputs)[0]; first ? (first.focus(), first.setSelectionRange?.(first.value.length, first.value.length)) : h.focus(); return box;
}

/* what goes and what stays, for a question before something is removed */
export const goes = (go, stay) => { const l = el('dl', 'goes'); for (const [t, x] of [['Goes', go], ['Stays', stay]]) l.append(el('dt', '', t), ...x.filter(Boolean).map(y => el('dd', '', y))); return l; };

/* A menu beside a button. items: [{ name, about, on, off, go, tick }]. tick: it can be on or off by itself. foot: small print below them.
   While a window is open nothing outside it can be clicked, so its menu opens inside it */
const list = el('div', 'pick'); let owner = null; list.popover = 'auto'; list.id = 'pop'; list.setAttribute('role', 'menu'); document.body.append(list);
export function menu(b, items, title, foot) {
  if (owner === b && list.matches(':popover-open')) return list.hidePopover(); const host = b.closest('dialog') ?? document.body; if (list.parentNode !== host) host.append(list); owner = b; list.replaceChildren(...(title ? [el('h4', '', title)] : []), ...items.map(x => { const i = but('', () => { if (x.off) return; list.hidePopover(); x.go(); }, ''); i.setAttribute('role', x.on === undefined ? 'menuitem' : x.tick ? 'menuitemcheckbox' : 'menuitemradio'); if (x.on !== undefined) i.setAttribute('aria-checked', !!x.on); if (x.off) i.setAttribute('aria-disabled', 'true'); const name = el('strong', '', x.name); if (x.icon) name.append(x.icon.cloneNode(true)); i.append(name); if (x.about) i.append(el('small', '', x.about)); return i; }), ...(foot ? [el('p', 'foot', foot)] : []));
  list.showPopover(); const r = b.getBoundingClientRect(), under = r.bottom + 6 + list.offsetHeight < innerHeight - 8, at = r.right - list.offsetWidth, edge = host === document.body ? 0 : host.getBoundingClientRect().left; list.style.left = Math.max(8, Math.min(innerWidth - list.offsetWidth - 8, at < edge ? r.left : at)) + 'px'; list.style.top = Math.max(8, under ? r.bottom + 6 : r.top - list.offsetHeight - 6) + 'px'; b.setAttribute('aria-expanded', 'true'); list.querySelector('button')?.focus();
}
list.addEventListener('toggle', e => { if (e.newState === 'closed') { owner?.setAttribute('aria-expanded', 'false'); if (owner?.isConnected && (document.activeElement === document.body || list.contains(document.activeElement))) owner.focus({ preventScroll:true }); owner = null; } });
export const menuKeys = e => { const l = [...e.currentTarget.querySelectorAll('button')].filter(b => b.checkVisibility()), i = l.indexOf(document.activeElement), to = { ArrowDown:i + 1, ArrowUp:i - 1, Home:0, End:-1 }[e.key]; if (to === undefined || !l.length) return; e.preventDefault(); l.at(to % l.length).focus(); };
/* Esc closes only the menu, never the window below it */
list.addEventListener('keydown', e => { if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); return list.hidePopover(); } menuKeys(e); });
export const menuOpen = () => list.matches(':popover-open');
