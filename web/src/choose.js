/* The project picker: a button with the project's name and path, and a list under it with search. Works with the mouse, the keyboard and a screen reader.
   projects() gives [{ project, name, agents, rules }], those with running agents first. picked(project) and browse() say what you chose. */
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const SVG = 'http://www.w3.org/2000/svg', FOLDER = 'M3.500 6.500h6l2 2.500h9v9.500h-17z', DOWN = 'M6 9l6 6 6-6', TICK = 'M5 13l4.500 4.500L19 7', OPEN = 'M3 7h6l2 2.500h10M3 7v11h15l3-8.500M12 13v3M10.500 14.500h3';
const icon = (d, c = 'i') => { const s = document.createElementNS(SVG, 'svg'), p = document.createElementNS(SVG, 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', c); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
const many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;

/* the rows to show for what you typed: every word must be in the name or the path. A better place in the name comes first */
export function found(list, typed) {
  const words = typed.toLowerCase().split(/\s+/).filter(Boolean); if (!words.length) return list;
  const score = p => { const n = p.name.toLowerCase(); return n === words[0] ? 0 : n.startsWith(words[0]) ? 1 : n.includes(words[0]) ? 2 : 3; };
  return list.filter(p => words.every(w => `${p.name} ${p.project}`.toLowerCase().includes(w))).map((p, i) => [score(p), i, p]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map(x => x[2]);
}

export function chooser({ projects, picked, browse }) {
  const root = el('div', 'choose'), b = el('button', 'chosen'), words = el('span', 'words'), name = el('strong'), path = el('small'), drop = el('div', 'chooseList'), look = el('div', 'chooseFind'), find = el('input'), list = el('div', 'chooseRows'), said = el('p', 'sr');
  let rows = [], at = -1, all = null, now = null, turn = 0, wrong = '';
  words.append(name, path); b.append(icon(FOLDER, 'i ico'), words, icon(DOWN, 'i down')); b.type = 'button'; b.id = 'rPick'; b.setAttribute('aria-haspopup', 'listbox'); b.setAttribute('aria-expanded', 'false');
  drop.id = 'rPickList'; drop.popover = 'auto'; b.popoverTargetElement = drop; list.id = 'rPickRows'; list.setAttribute('role', 'listbox'); list.setAttribute('aria-label', 'Projects'); said.setAttribute('role', 'status');
  Object.assign(find, { type:'text', placeholder:'Search projects', autocomplete:'off', spellcheck:false, id:'rPickFind' }); for (const [k, v] of Object.entries({ role:'combobox', 'aria-label':'Search projects', 'aria-expanded':'true', 'aria-controls':'rPickRows', 'aria-autocomplete':'list', autocapitalize:'off' })) find.setAttribute(k, v);
  look.append(icon('M11 4a7 7 0 1 0 0 14a7 7 0 0 0 0-14M16.500 16.500L21 21'), find); drop.append(look, list, said); root.append(b, drop);

  const mark = i => { rows[at]?.classList.remove('on'); at = rows.length ? (i + rows.length) % rows.length : -1; const r = rows[at]; r?.classList.add('on'); r ? find.setAttribute('aria-activedescendant', r.id) : find.removeAttribute('aria-activedescendant'); r?.scrollIntoView({ block:'nearest' }); };
  const close = (back = true) => { if (!drop.matches(':popover-open')) return; drop.hidePopover(); if (back) b.focus({ preventScroll:true }); };
  function option(pic, title, small, go, on) { const o = el('div', 'opt'), w = el('span', 'words'); o.id = 'rPickRow' + rows.length; o.setAttribute('role', 'option'); o.setAttribute('aria-selected', !!on); w.append(el('strong', '', title)); if (small) w.append(el('small', '', small)); o.append(icon(pic, 'i ico'), w); o.onclick = () => { close(); go(); }; o.onpointermove = () => { if (rows[at] !== o) mark(rows.indexOf(o)); }; rows.push(o); return o; }
  function draw() {
    const typed = find.value.trim(), got = found(all ?? [], typed), parts = [], group = (title, l) => { if (!l.length) return; const g = el('div', 'group'), h = el('div', 'gh', title); h.id = 'rPickG' + parts.length; g.setAttribute('role', 'group'); g.setAttribute('aria-labelledby', h.id); g.append(h, ...l.map(p => { const o = option(FOLDER, p.name, p.project, () => picked(p.project), p.project === now), t = el('span', 'marks'); if (p.agents) { const a = el('span', 'live'); a.append(el('i', 'dot work'), many(p.agents, 'agent')); t.append(a); } if (p.rules) { const r = el('span', 'hasRules'); r.append(icon(TICK), 'Has rules'); t.append(r); } o.append(t); return o; })); parts.push(g); };
    rows = []; group('Agents running', got.filter(p => p.agents)); group('Recent', got.filter(p => !p.agents));
    if (!all) parts.push(el('p', wrong ? 'none copyable' : 'none', wrong || 'Looking for your projects…')); else if (!got.length) parts.push(el('p', 'none', typed ? 'No project has that name.' : 'There are no projects yet.'));
    const more = el('div', 'group last'); more.setAttribute('role', 'group'); more.setAttribute('aria-label', 'Another folder'); more.append(option(OPEN, 'Browse for a folder', '', browse)); parts.push(more); list.replaceChildren(...parts); list.scrollTop = 0; at = -1; const mine = rows.findIndex(o => o.getAttribute('aria-selected') === 'true'); mark(typed || mine < 0 ? 0 : mine);
    if (all) said.textContent = typed ? got.length ? many(got.length, 'project') : 'No project has that name.' : '';
  }
  const place = () => { const r = b.getBoundingClientRect(), under = innerHeight - r.bottom - 14; drop.style.left = r.left + 'px'; drop.style.width = r.width + 'px'; drop.style.top = r.bottom + 6 + 'px'; drop.style.maxHeight = Math.max(200, Math.min(under, 480)) + 'px'; };
  async function load() { const me = ++turn; wrong = ''; try { const l = await projects(); if (me === turn) all = l; } catch (e) { if (me === turn) wrong = e.message; } if (me === turn && drop.matches(':popover-open')) draw(); return all ?? []; }
  drop.addEventListener('beforetoggle', e => { if (e.newState === 'open') { find.value = ''; place(); } });
  drop.addEventListener('toggle', e => { const open = e.newState === 'open'; b.setAttribute('aria-expanded', open); if (!open) return; place(); draw(); find.focus({ preventScroll:true }); load(); });
  addEventListener('resize', () => { if (drop.matches(':popover-open')) place(); });
  b.onkeydown = e => { if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); open(); } else if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) { e.preventDefault(); open(e.key); } };
  function open(typed = '') { if (drop.matches(':popover-open')) return; drop.showPopover({ source:b }); draw(); find.focus({ preventScroll:true }); if (typed) { find.value = typed; draw(); } }
  find.oninput = draw;
  find.onkeydown = e => { const to = { ArrowDown:at + 1, ArrowUp:at - 1, PageDown:Math.min(at + 6, rows.length - 1), PageUp:Math.max(at - 6, 0) }[e.key]; if (to !== undefined) { e.preventDefault(); mark(to); } else if (e.key === 'Enter' && !e.isComposing) { e.preventDefault(); rows[at]?.click(); } else if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); close(); } else if (e.key === 'Tab') { e.preventDefault(); close(); } };
  return { root, open, close, load, get list() { return all; },
    set(project, title) { now = project; name.textContent = project ? title : 'Choose a project'; path.textContent = project ?? 'Its rules open here'; path.title = project ?? ''; b.setAttribute('aria-label', project ? `Project: ${title}, ${project}. Change it` : 'Choose a project'); } };
}
