/* The list beside the islands: every project with its agents, in words. Times go on in place, so the rows are only made again when agents come, go or change their state. */
import { el } from './sheet.js'; import { has } from './places.js'; import { first } from './words.js';
const ONLY = { need:'Only who needs you', work:'Only working', rest:'Only resting' }, NONE = { need:'Nobody needs you now', work:'Nobody is working now', rest:'Nobody is resting now' };
const RANK = { need:0, work:1, rest:2 }, set = (e, t) => { if (e.textContent !== t) e.textContent = t; };
export function projectList({ box, agents, groups, says, selected, select, hover, picture, dot, tasks, only, shown, all }) {
  const ul = box.querySelector('ul'), find = box.querySelector('input'), note = el('p', 'only'); let was = ''; note.hidden = true; note.setAttribute('role', 'status'); ul.before(note);
  function fill() { for (const s of ul.querySelectorAll('[data-says]')) { const a = agents().find(a => a.sid === s.dataset.says); if (!a) continue; const [x, y] = says(a); set(s.firstChild, x ?? ''); set(s.lastChild, !y ? '' : x ? `, ${y}` : first(y)); s.title = s.textContent; } }
  function row(a) {
    const li = el('li'), b = el('button', 'row ' + a.s), t = el('span'), s = el('small'), pic = picture(a); b.dataset.id = a.sid; b.setAttribute('aria-current', a === selected()); pic.style.background = a.env.tile; s.dataset.says = a.sid; s.append(el('span', 'what'), el('span', 'when')); t.append(el('strong', '', a.name), s);
    b.append(pic, el('i', dot(a)), t); b.onclick = () => { select(a); box.classList.remove('open'); }; b.onpointerenter = b.onfocus = () => hover(a); b.onpointerleave = b.onblur = () => hover(null); li.append(b); return li; }
  function paint() {
    const l = agents(), places = groups(), status = only(), q = find; q.hidden = l.length < 9; const f = q.hidden ? '' : q.value.trim().toLowerCase(), key = JSON.stringify([selected()?.sid, f, status, places.map(g => [g.key, g.name, g.says, has(g), g.agents.map(a => [a.sid, a.name, a.s, dot(a)])])]); if (key === was) return fill(); was = key;
    const had = document.activeElement?.dataset?.id, hadPlace = document.activeElement?.dataset?.place, fits = (g, a) => shown(a) && (!f || a.name.toLowerCase().includes(f) || g.name.toLowerCase().includes(f)), top = g => g.agents.some(a => a.s === 'need') ? 0 : 1;
    note.hidden = !status; if (status) { const n = l.filter(a => a.s === status).length, b = el('button', 'btn', 'Show all'); b.type = 'button'; b.onclick = () => { all(); box.querySelector('input:not([hidden]), .row')?.focus({ preventScroll:true }); }; note.replaceChildren(el('i', 'dot ' + status), el('span', '', n ? ONLY[status] : NONE[status]), b); }
    ul.replaceChildren(...places.filter(g => g.agents.some(a => fits(g, a))).sort((x, y) => top(x) - top(y)).map(g => { const li = el('li', 'group'), h = el(has(g) ? 'button' : 'div', 'proj'), u = el('ul'); h.append(el('strong', '', g.name), el('small', '', g.says)); if (has(g)) { h.type = 'button'; h.dataset.place = g.key; h.dataset.tip = `Open the tasks of ${g.name}`; h.onclick = () => tasks(g.key); } u.append(...g.agents.filter(a => fits(g, a)).sort((x, y) => RANK[x.s] - RANK[y.s] || x.id - y.id).map(row)); li.append(h, u); return li; }));
    fill(); if (had != null) ul.querySelector(`.row[data-id="${CSS.escape(had)}"]`)?.focus({ preventScroll:true }); else if (hadPlace != null) ul.querySelector(`[data-place="${CSS.escape(hadPlace)}"]`)?.focus({ preventScroll:true }); }
  find.oninput = paint; return { paint, fill };
}
