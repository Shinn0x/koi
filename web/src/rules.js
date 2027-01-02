/* Claude's rules: the window for the two CLAUDE.md files that Koi may open. The helper does the reading and saving.
   openRules() shows all projects. openRules(agent) or openRules({ folder }) shows that project. */
import { chooser } from './choose.js';
import { modelName, ownName, loadModels, after } from './modes.js'; import { modelList } from './pickmodel.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const btn = (text, act, c = 'btn') => { const b = el('button', c, text); b.type = 'button'; b.onclick = act; return b; };
/* a paragraph from texts and ['b' or 'code', text]. Names and paths can hold anything, so they only ever become text */
const say = (c, ...parts) => { const p = el('p', c); p.append(...parts.map(x => Array.isArray(x) ? el(x[0], '', x[1]) : x)); return p; };
const SVG = 'http://www.w3.org/2000/svg', icon = d => { const s = document.createElementNS(SVG, 'svg'), p = document.createElementNS(SVG, 'path'); s.setAttribute('viewBox', '0 0 24 24'); s.setAttribute('class', 'i'); s.setAttribute('aria-hidden', 'true'); p.setAttribute('d', d); s.append(p); return s; };
const PLUS = 'M12 5v14M5 12h14', CHECK = 'M5 13l4.500 4.500L19 7', CROSS = 'M6 6l12 12M18 6L6 18', PEN = 'M4 20l1-4L16.500 4.500l3 3L8 19zM14 7l3 3';
const MOST = 200, many = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`, base = p => p.replace(/\/+$/, '').split('/').at(-1) || p;
/* an agent in its own copy of a project belongs to that project */
const mainOf = p => p.replace(/\/\.claude\/worktrees\/.*$/, ''), placeOf = a => a.draft ? null : a.project !== undefined ? a.project : a.folder ? mainOf(a.folder) : null;

/* ================= the parts without a page, so that tests can call them ================= */
export const lines = t => t ? t.replace(/\n$/, '').split('\n').length : 0;

/* line by line: [['same' | 'del' | 'add', text]] */
export function diff(a, b) {
  const A = a ? a.replace(/\n$/, '').split('\n') : [], B = b ? b.replace(/\n$/, '').split('\n') : [], head = [], tail = [];
  while (A.length && B.length && A[0] === B[0]) { head.push(['same', A.shift()]); B.shift(); }
  while (A.length && B.length && A.at(-1) === B.at(-1)) { tail.unshift(['same', A.pop()]); B.pop(); }
  const n = A.length, m = B.length, all = t => x => [t, x]; if (!n || !m || n * m > 4e6) return [...head, ...A.map(all('del')), ...B.map(all('add')), ...tail];
  const T = Array.from({ length:n + 1 }, () => new Uint16Array(m + 1)), out = []; let i = 0, j = 0;
  for (let i = n - 1; i >= 0; i--) for (let j = m - 1; j >= 0; j--) T[i][j] = A[i] === B[j] ? T[i+1][j+1] + 1 : Math.max(T[i+1][j], T[i][j+1]);
  while (i < n || j < m) if (i < n && j < m && A[i] === B[j]) { out.push(['same', A[i++]]); j++; } else if (i < n && (j >= m || T[i+1][j] >= T[i][j+1])) out.push(['del', A[i++]]); else out.push(['add', B[j++]]);
  return [...head, ...out, ...tail];
}
export const tally = rows => { const n = t => rows.filter(r => r[0] === t).length, add = n('add'), del = n('del'); return [add && `${many(add, 'line')} added`, del && `${many(del, 'line')} removed`].filter(Boolean).join(', ') || 'Only empty space at the end changes'; };

export const QUICK = [['Explain simply', '- Explain things in simple words. Say what a technical term means the first time.'], ['Run tests before saying done', '- Run the tests before saying the work is done. If a test fails, show it.'], ['Ask before deleting', '- Ask before deleting files or throwing away changes.'], ['Keep changes small', '- Make the smallest change that solves the task. Leave other code alone.'], ['Ask before adding packages', '- Ask before adding a new package or tool.'], ['Ask when unsure', '- If something is unclear, ask one short question instead of guessing.']];
/* where a quick rule goes: at the end of "How to work" when there is such a part, or else at the end. [from, to, text] */
export function spot(text, rule) {
  const m = /^#+ .*\bhow to work\b.*$/im.exec(text); if (!m) { const t = text.replace(/\s+$/, ''), last = t.split('\n').at(-1); return [t.length, text.length, (t ? /^\s*[-*] /.test(last) ? '\n' : '\n\n' : '') + rule + '\n']; }
  const from = m.index + m[0].length, rest = text.slice(from), next = rest.search(/\n#+ /), part = (next < 0 ? rest : rest.slice(0, next)).replace(/\s+$/, ''), at = from + part.length; return [at, at, (part ? '\n' : '\n\n') + rule];
}
/* about: what the helper saw in the project's folder. Only what is really there */
const FILL = '(write one sentence)';
export function starter(which, name, agentsMd, about) {
  if (which === 'all') return `# My rules\n\n${[0, 2, 5].map(i => QUICK[i][1]).join('\n')}\n`;
  const part = (title, l) => l?.length ? `## ${title}\n${l.join('\n')}\n\n` : '';
  return `# ${name}\n\n${agentsMd ? '@AGENTS.md\n\n' : ''}What this project is: ${about?.what ? `${about.what}. ` : ''}${FILL}\n\n${part('Commands', about?.commands?.map(c => `- ${c.does}: \`${c.run}\``))}${part('Folders', about?.folders?.map(f => `- \`${f.name}/\`: ${f.is}`))}## How to work\n${[1, 4].map(i => QUICK[i][1]).join('\n')}\n`;
}

/* which quick rules are in the text, as { number: the line as it is now }. One that you changed is still yours, so it isn't added twice or taken out */
export function trace(before, text, marks) {
  const A = before.split('\n'), B = text.split('\n'), out = {}, near = (a, b) => { let i = 0, j = 0; while (i < a.length && a[i] === b[i]) i++; while (j < a.length - i && j < b.length - i && a.at(-1 - j) === b.at(-1 - j)) j++; return i + j >= Math.max(a.length, b.length) / 2; };
  QUICK.forEach(([, rule], i) => { if (B.some(l => l.trimEnd() === rule)) out[i] = rule; else if (marks[i] != null) { const was = marks[i], now = B.includes(was) ? was : B.length < A.length ? '' : B[A.findIndex(l => l.trimEnd() === was.trimEnd())] ?? ''; if (now.trim() && near(was, now)) out[i] = now; } }); return out;
}

/* ================= what this browser keeps: text you didn't save yet, text that was set aside, and which projects Claude writes a draft for ================= */
const KEY = 'koi-rules', kept = { drafts:{}, aside:{}, writing:{} }; let stored = true;
const keep = () => { try { localStorage.setItem(KEY, JSON.stringify(kept)); stored = true; } catch { stored = false; } };

/* ================= the window ================= */
let on, box, pane, foot, more, pick, from = null, pop = null, now = null, folder = null, lone = null, tab = 'all', modelsFor = null, modelsOf = null, wanted = null, ticking, polling, told = false;
const $ = q => box.querySelector(q), live = t => { const l = $('#rLive'); l.textContent = ''; setTimeout(() => { l.textContent = t; }, 60); }, fine = () => !matchMedia('(pointer:coarse)').matches, narrow = () => matchMedia('(max-width:44rem)').matches;

/* on: call, toast, agents() with the page's own agents, picture(agent), selected(), browse(at, done), terminal(agent) */
export function setupRules(o) {
  on = o; try { const s = JSON.parse(localStorage.getItem(KEY)); for (const k of ['drafts','aside','writing']) if (s?.[k] && typeof s[k] === 'object') kept[k] = s[k]; } catch { /* old or broken data */ }
  addEventListener('beforeunload', e => { if (!stored && Object.keys(kept.drafts).length) e.preventDefault(); });
  document.querySelector('#rulesBtn').onclick = document.querySelector('#rulesRow').onclick = () => openRules(on.selected()); nameRules(on.selected()); poll();
}

/* the Rules button says whose rules it opens. On a phone the panel covers it, so there the panel's own menu has it */
export function nameRules(a) {
  if (!on) return; const p = a && placeOf(a), t = p ? `Rules for ${base(p)}` : 'Rules for all projects', b = document.querySelector('#rulesBtn'), m = document.querySelector('#rulesHere');
  if (b.getAttribute('aria-label') !== t) { b.setAttribute('aria-label', t); b.dataset.tip = t; document.querySelector('#rulesRow small').textContent = t.replace('Rules for', 'For'); } if (m) { m.hidden = !narrow(); if (m.textContent !== t) m.textContent = t; }
}

function build() {
  box = el('dialog'); box.id = 'rules'; box.setAttribute('aria-labelledby', 'rulesT');
  const h = el('header'), t = el('div'), line = el('div', 'rtitle'), scope = el('span', 'scope sr'), title = el('h2', '', 'Claude’s rules'), x = btn('', () => box.close(), 'icon'), tabs = el('div', 'tabs'); title.id = 'rulesT'; x.setAttribute('aria-label', 'Close'); x.title = 'Close'; x.append(icon(CROSS)); scope.id = 'rScope'; line.append(title, scope); t.append(line); h.append(t, x);
  tabs.setAttribute('role', 'tablist'); tabs.setAttribute('aria-label', 'Which rules'); for (const [k, id] of [['all', 'rAll'], ['project', 'rOne'], ['model', 'rModels']]) { const b = btn('', () => { show(k); if (k === 'project' && !folder && fine() && pick.list?.length !== 1) pick.open(); }, ''); b.id = id; b.setAttribute('role', 'tab'); b.setAttribute('aria-controls', 'rPane'); tabs.append(b); }
  tabs.onkeydown = e => { const all = ['all','project','model'], i = all.indexOf(tab), to = { ArrowRight:all[(i + 1) % 3], ArrowLeft:all[(i + 2) % 3], Home:'all', End:'model' }[e.key]; if (!to) return; e.preventDefault(); show(to); tabOf(to).focus(); };
  pane = el('div', 'rpane'); pane.id = 'rPane'; pane.setAttribute('role', 'tabpanel'); foot = el('footer', 'rfoot');
  more = el('div'); more.id = 'rMore'; more.popover = 'auto'; more.setAttribute('role', 'group'); more.setAttribute('aria-label', 'More'); const l = el('p', 'sr'); l.id = 'rLive'; l.setAttribute('role', 'status'); box.append(h, tabs, pane, foot, more, l); document.body.append(box);
  more.addEventListener('toggle', e => { const b = $('#rMoreBtn'), open = e.newState === 'open'; if (!b) return; b.setAttribute('aria-expanded', open); if (!open) return; more.children[1].disabled = !dirty(now); const r = b.getBoundingClientRect(); more.style.left = Math.max(8, Math.min(r.left, innerWidth - more.offsetWidth - 8)) + 'px'; more.style.top = Math.max(8, r.top - more.offsetHeight - 6) + 'px'; more.firstChild.focus(); });
  more.onkeydown = e => { const s = { ArrowDown:1, ArrowUp:-1 }[e.key]; if (!s) return; e.preventDefault(); const all = [...more.children].filter(b => !b.disabled); all[(all.indexOf(document.activeElement) + s + all.length) % all.length].focus(); };
  pick = chooser({ projects:() => on.call('POST', '/rules/projects', {}), picked:leave, browse:() => on.browse(folder ? folder.replace(/\/[^/]+\/?$/, '') : '~', leave) });
  /* Esc goes one step back first, and nothing you wrote is ever thrown away */
  const stepBack = e => { if (!['review','conflict','older'].includes(now?.view)) return; e.preventDefault(); back(now); };
  box.addEventListener('keydown', e => { if (e.key === 'Escape') stepBack(e); }); box.addEventListener('cancel', e => { if (e.target === box) stepBack(e); }); // a phone's back button only sends cancel
  box.addEventListener('close', () => { if (box.open) return; /* it was opened again right away */ clearInterval(ticking); const d = now, k = d?.key, news = told; now = null; told = false; pop?.isConnected && pop.showPopover(); pop = null; [from, document.querySelector('#more'), document.querySelector('#topMore')].find(b => b?.isConnected && b !== document.body && b.checkVisibility({ visibilityProperty:true }))?.focus({ preventScroll:true }); poll(); if (d && kept.drafts[k] && !news) on.toast('Your unsaved rules are kept.', 'Open', () => openRules(d.which === 'all' ? undefined : { folder:d.info.project })); });
  addEventListener('focus', () => { if (box.open && now?.view === 'edit') look(now); });
}

export function openRules(target) {
  if (!box) build(); const who = target?.sid ? target : null, toModel = target?.model, sel = who ?? on.selected(), place = who ? placeOf(who) : target?.folder ? mainOf(target.folder) : null;
  lone = who && !place ? who : null; tab = toModel ? 'model' : place ? 'project' : 'all'; wanted = toModel ? { project:target.folder, name:target.name ?? base(target.folder), model:target.now ?? null } : null; folder = place ?? (sel ? placeOf(sel) : null);
  if (!box.open) { from = document.activeElement; pop = from?.closest?.('#moreMenu') ? null : from?.closest?.(':popover-open') ?? null; box.showModal(); } docs.clear(); same.clear(); show(tab); tabOf(tab).focus({ preventScroll:true }); if (now) now.fresh = true; pick.load(); poll(0);
}

/* ================= one file, while the window is open. Its text box stays alive, so its cursor and its undo do too ================= */
/* base: the text on the disk, or null. seed: what the editor started with, which for a new file is the starter. same: other names for a project's folder */
const docs = new Map(), same = new Map(), idOf = t => t === 'all' ? 'all' : folder && (same.get(folder) ?? folder), tabOf = t => $(t === 'all' ? '#rAll' : t === 'model' ? '#rModels' : '#rOne'), dirty = d => !!d?.ta && d.ta.value !== d.seed && !(d.base == null && !d.ta.value.trim()), ready = d => !!d.ta && (d.base == null ? !!d.ta.value.trim() : d.ta.value !== d.base), ask = (d, what, more) => on.call('POST', `/rules/${what}`, { which:d.which, ...(d.which === 'project' && { project:d.info?.project ?? d.folder }), ...more });
const nameOf = d => base(d.info?.project ?? d.folder ?? ''), pathOf = d => d.info?.label ?? 'CLAUDE.md', fileOf = d => base(pathOf(d));
function show(t) {
  tab = t; if (t === 'model') { now = null; return draw(); } const id = idOf(t); now = id == null ? null : docs.get(id) ?? null; if (id != null && !now) { now = { which:t, folder:t === 'all' ? null : folder, view:'loading' }; docs.set(id, now); load(now); } draw(); if (!now) only();
}
/* nothing picked, and there is just one project: then it is that one */
async function only() { const l = await pick.load(); if (box.open && tab === 'project' && !folder && l.length === 1) { pick.close(false); go(l[0].project); } }
function go(to, said) { folder = to; lone = null; show('project'); if (said) { now.said = { ...said, stay:true }; if (now.view === 'edit') paint(now); } if (!box.contains(document.activeElement) || document.activeElement === box) pane.querySelector('#rPick')?.focus({ preventScroll:true }); }
/* tells you something while the window is open, where a toast would be behind it */
function tell(text, act) { if (!box?.open) return on.toast(text, ...(act ?? [])); live(text); if (now?.view === 'edit') { now.said = { text, act }; paint(now); } }

/* another project was chosen. Words that aren't saved are asked about first */
function leave(to) {
  to = same.get(to) ?? to; if (to === idOf('project')) return; const d = now; if (d?.which !== 'project' || !dirty(d)) return go(to);
  const ask = el('dialog', 'sheetBox leaveBox'), head = el('header'), h = el('h2', '', 'Save your changes first?'), body = el('div', 'body'), end = el('footer'), shut = () => { ask.close(); ask.remove(); }, rows = diff(d.base, d.ta.value);
  h.id = 'leaveT'; ask.setAttribute('aria-labelledby', 'leaveT'); head.append(h); body.append(say('', 'The rules for ', ['b', nameOf(d)], ` aren’t saved. ${tally(rows)}.`), drawDiff(d.base, d.ta.value, 'Changes'));
  const save1 = btn('Save', async () => { d.next = to; for (const b of end.children) b.disabled = true; await save(d, save1); shut(); }, 'btn primary');
  end.append(btn('Stay', () => { shut(); pane.querySelector('#rPick')?.focus({ preventScroll:true }); }), btn('Discard', () => { const mine = d.ta.value, at = d.folder; shut(); delete kept.drafts[d.key]; keep(); docs.delete(d.key); go(to, { text:`Your changes to ${nameOf(d)} are gone.`, act:['Undo', () => { kept.drafts[d.key] = { text:mine, base:d.base, stamp:d.stamp }; keep(); go(at); }] }); }), save1);
  ask.append(head, body, end); ask.addEventListener('cancel', e => { e.stopPropagation(); if (save1.disabled) e.preventDefault(); }); ask.addEventListener('keydown', e => { if (e.key !== 'Escape') return; e.preventDefault(); e.stopPropagation(); if (!save1.disabled) end.firstChild.click(); }); ask.addEventListener('close', () => ask.remove()); box.append(ask); ask.showModal(); save1.focus();
}

async function load(d) {
  let r; try { r = await ask(d, 'read'); } catch (e) { d.view = e.status === 404 && !e.data?.label && d.which === 'project' ? 'notyet' : 'noread'; d.why = e.message; d.at = e.data?.label; if (d === now) draw(); return; }
  d.info = r; d.key = d.which === 'all' ? r.label : r.project;
  if (d.which === 'project' && d.folder !== r.project) { const had = docs.get(r.project); docs.delete(d.folder); same.set(d.folder, r.project); d.folder = r.project; if (had) { if (d === now) { now = had; draw(); } return; } docs.set(r.project, d); }
  const draft = kept.drafts[d.key], ta = d.ta = el('textarea'); ta.id = 'rText'; ta.spellcheck = false; ta.setAttribute('autocapitalize', 'off'); ta.setAttribute('aria-describedby', 'rNew rCount rWarn');
  start(d, r); ta.value = d.seed; d.draft = r.draft; if (r.draft?.state === 'reading') { kept.writing[d.key] = 1; keep(); poll(); }
  if (draft && draft.text !== d.seed) { ta.value = draft.text; d.back = true; if (draft.stamp !== r.stamp) { d.disk = r; d.base = draft.base; d.stamp = draft.stamp; } } else if (draft) { delete kept.drafts[d.key]; keep(); }
  /* what is said goes away as you type: its Undo would take your new words too */
  d.last = ta.value; d.marks = trace('', ta.value, {}); d.added = {}; ta.oninput = () => { if (!d.said?.stay) d.said = null; changed(d); }; d.view = 'edit'; if (d !== now) return; draw();
  if (d.fresh && fine() && document.activeElement === tabOf(tab)) type(d); d.fresh = false;
}
/* ready to type: in a new file on the sentence that only you can write */
function type(d) { const ta = d.ta, at = ta.value.indexOf(FILL); ta.focus({ preventScroll:true }); if (d.base == null && at >= 0) ta.setSelectionRange(at, at + FILL.length); else ta.setSelectionRange(0, 0); ta.scrollTop = 0; }
function changed(d) { d.marks = trace(d.last, d.ta.value, d.marks); d.last = d.ta.value; if (dirty(d)) kept.drafts[d.key] = { text:d.ta.value, base:d.base, stamp:d.stamp }; else { delete kept.drafts[d.key]; d.back = false; } keep(); paint(d); drawTabs(); }
/* typed in for you, so that Ctrl+Z takes it out again */
function put(d, text, start = 0, end = d.ta.value.length) { const ta = d.ta, was = document.activeElement; if (!ta.isConnected) { ta.setRangeText(text, start, end, 'end'); return changed(d); } ta.focus({ preventScroll:true }); ta.setSelectionRange(start, end); if (!document.execCommand(text ? 'insertText' : 'delete', false, text)) ta.setRangeText(text, start, end, 'end'); if (was !== ta && was?.isConnected) was.focus({ preventScroll:true }); changed(d); }
const aside = (d, t) => { if (t == null) delete kept.aside[d.key]; else kept.aside[d.key] = t; keep(); };
/* what is on the disk now becomes the starting point */
const start = (d, r) => { d.base = r.state === 'missing' ? null : r.text; d.stamp = r.stamp; d.disk = null; if (r.about) d.info.about = r.about; d.seed = d.base ?? starter(d.which, nameOf(d), d.info.agentsMd, d.info.about); };
/* has another program changed the file? true when it did and you have text of your own */
async function look(d) {
  let r; try { r = await ask(d, 'read'); } catch { return false; } if (r.stamp === d.stamp) { d.disk = null; return false; }
  if (dirty(d)) { d.disk = r; if (d === now && d.view === 'edit' && !$('.moved')) draw(); return true; }
  start(d, r); d.ta.value = d.seed; changed(d); d.said = { text:'Another program changed this file. This is the new text.' }; if (d === now && d.view === 'edit') draw(); return false;
}

/* ================= drawing ================= */
function drawTabs() {
  for (const t of ['all','project']) { const b = tabOf(t), id = idOf(t), d = docs.get(id), me = tab === t, name = t === 'all' ? 'All projects' : folder ? d ? nameOf(d) : base(folder) : 'One project', s = el('span', 'tname', name), more = dirty(d) ? 'Not saved' : d?.draft?.state === 'ready' && d !== now ? 'Draft ready' : ''; b.replaceChildren(s); if (more) b.append(el('em', '', more)); b.title = t === 'project' && folder ? d?.info?.project ?? folder : ''; b.setAttribute('aria-selected', me); b.tabIndex = me ? 0 : -1; if (me) pane.setAttribute('aria-labelledby', b.id); }
  const m = $('#rModels'), on3 = tab === 'model'; m.textContent = 'Model'; m.setAttribute('aria-selected', on3); m.tabIndex = on3 ? 0 : -1; if (on3) pane.setAttribute('aria-labelledby', m.id);
  const s = $('#rScope'), all = tab === 'all'; s.hidden = on3 || !all && !folder; s.classList.toggle('every', all); s.replaceChildren(...(all ? ['Every project'] : ['Only ', el('b', '', now ? nameOf(now) : folder ? base(folder) : '')]));
}
function draw(focus) {
  clearInterval(ticking); if (more.matches(':popover-open')) more.hidePopover(); drawTabs(); pane.scrollTop = 0; foot.hidden = false; pane.classList.toggle('editing', now?.view === 'edit'); tab === 'model' ? models() : now ? VIEWS[now.view](now) : choose();
  if (focus) (pane.querySelector('h3[tabindex]') ?? (now?.ta?.isConnected ? now.ta : pane.querySelector('button')))?.focus({ preventScroll:true });
}
const goTo = (d, view) => { d.view = view; if (d === now) draw(true); }, feet = (text, ...b) => foot.replaceChildren(el('p', 'now', text), ...b);
function back(d, focus = true) { d.failed = d.next = null; d.view = 'edit'; if (d !== now) return; draw(); if (focus) (d.ta.isConnected ? d.ta : pane.querySelector('pre'))?.focus({ preventScroll:true }); }
function step(title, ...rest) { const s = el('section', 'step'), h = el('h3', '', title); h.tabIndex = -1; s.append(h, ...rest); return s; }
function note(kind, title, text, ...acts) { const n = el('div', 'rnote ' + kind); if (title) n.append(el('strong', '', title)); if (text) n.append(typeof text === 'string' ? el('p', '', text) : text); n.append(...acts); return n; }
const whole = (text, label) => { const p = el('pre', 'whole', text); p.tabIndex = 0; p.setAttribute('role', 'region'); p.setAttribute('aria-label', label); return p; };
const names = ids => ids.map(i => on.agents().find(a => a.sid === i)?.name).filter(Boolean).join(', ');

/* the model that new agents start with: one for all projects, and one for each project that wants another. Only setting, no rules */
async function models() {
  foot.hidden = true; if (!modelsOf) { const w = el('div', 'wait'); w.append(el('p', '', 'Asking Claude Code what it offers…'), el('i'), el('i')); pane.replaceChildren(w); } let r; try { r = await loadModels(on.call); } catch (e) { if (tab === 'model') pane.replaceChildren(step('Koi can’t read the models', el('p', 'err', e.message), btn('Try again', models))); return; }
  modelsOf = r; if (tab !== 'model') return; const all = { project:null, name:'All projects', model:r.usual }, places = [all, ...r.projects, ...(wanted && !r.projects.some(p => p.project === wanted.project) ? [wanted] : [])], list = el('div', 'mplaces'), right = el('div', 'mright'), said = el('p', 'msaid'); said.setAttribute('role', 'status'); list.setAttribute('role', 'group'); list.setAttribute('aria-label', 'For which projects');
  let at = places.find(p => wanted ? p.project === wanted.project : p.project === modelsFor) ?? all; const straight = !!wanted; wanted = null; const body = el('div', 'mtwo'); body.append(list, right); pane.replaceChildren(body); draw(); if (straight) list.querySelector('[aria-pressed=true]')?.focus();
  function draw(focus) {
    modelsFor = at.project; list.replaceChildren(...places.map(p => { const b = btn('', () => { at = p; said.textContent = ''; draw(); list.querySelector('[aria-pressed=true]').focus({ preventScroll:true }); }, ''); b.setAttribute('aria-pressed', p === at); if (p.project) b.dataset.project = p.project; b.append(el('strong', '', p.name), el('small', '', p.model ? modelName(p.model) : p.project ? 'Same as all projects' : modelName(null))); return b; }));
    const open = right.querySelector('details')?.open, top = pane.scrollTop, picks = modelList(at.model, at.project ? { name:'Same as all projects', about:`${modelName(all.model)} now.` } : { name:'Claude’s own choice', about:ownName() ? `${ownName()} now. Claude Code picks it, and its usual effort.` : 'Claude Code picks the model and its effort.' }, m => set(m));
    right.replaceChildren(el('p', 'small mfor', at.project ? `For agents in ${at.project}. Those that are here already change too.` : 'For new agents, in every project without a choice of its own.'), picks, said, el('p', 'small', 'To change one agent, use the model under its chat.')); if (open) right.querySelector('details').open = true; pane.scrollTop = top; if (focus) right.querySelector(focus)?.focus({ preventScroll:true });
  }
  async function set(m, quiet) {
    const p = at, old = p.model ?? null; if (m === old || right.getAttribute('aria-busy')) return; right.setAttribute('aria-busy', 'true'); const key = m?.includes('@') || old?.split('@')[0] === m ? `.levels [aria-pressed=true]` : '[data-model][aria-pressed=true]';
    try { const x = await on.call('POST', '/model', { project:p.project, model:m }); p.model = m; if (!p.project) modelsOf.usual = m; on.models?.(); said.replaceChildren(...(quiet ? [] : [[p.project ? m ? `${p.name} uses ${modelName(m)}.` : `${p.name} uses the same model as all projects.` : `New agents start with ${modelName(m)}.`, after(x, on.agents())].filter(Boolean).join(' ') + ' ', btn('Undo', () => set(old, true), 'link')])); }
    catch (e) { said.textContent = e.message; } right.removeAttribute('aria-busy'); if (right.isConnected && at === p) draw(key);
  }
}

/* the picker, and what these rules are for. In all projects there is nothing to pick */
function head(d) {
  const t = el('div', 'rtop'), i = d?.info;
  if (d?.which === 'all') {
    if (lone) t.append(note('row1 lone', '', say('', ['b', lone.name], lone.draft ? ' plans a new project that has no folder yet, so these are the rules for all projects.' : ' doesn’t work in a project folder, so these are the rules for all projects.')));
    const who = say('who', i?.config ? 'Every agent that uses this settings folder follows these rules.' : 'Every agent on this computer follows these rules.'); t.append(who); return t;
  }
  pick.set(d ? i?.project ?? d.folder : null, d && nameOf(d)); t.append(pick.root); if (!d) return t;
  const p = say('who', 'Only agents in this project follow these rules. '), n = i?.every, also = el('span', 'also', n === 0 ? 'There are no rules for all projects yet. ' : `Rules for all projects also apply${n ? ` (${many(n, 'line')})` : ''}. `), see = btn(n === 0 ? 'Write some' : 'View them', () => { show('all'); tabOf('all').focus({ preventScroll:true }); }, 'link'); see.setAttribute('aria-label', n === 0 ? 'Write rules for all projects' : 'View the rules for all projects'); also.append(see); p.append(also); if (i) t.append(p);
  if (i?.elsewhere?.length) t.append(el('p', 'small', `This project also has rules in ${i.elsewhere.join(', ')}. Koi doesn’t open those.`)); return t;
}
/* no project picked yet */
function choose() { const l = pick.list, s = el('div', 'nothing'); s.append(el('p', '', l && !l.length ? 'There are no projects yet. Start an agent in one, or browse for its folder.' : 'Choose a project to see its rules.')); pane.replaceChildren(head(null), s); foot.hidden = true; }
const copies = d => { const who = names(d.info.copies ?? []); return who ? note('', '', say('', ['b', `${who}: works in a separate copy of this project.`], ' New rules reach that copy only after they are committed and merged.')) : ''; };

function drawDiff(a, b, label) {
  const rows = diff(a, b), near = rows.map((_, i) => rows.slice(Math.max(0, i - 2), i + 3).some(r => r[0] !== 'same')), ul = el('ul', 'rdiff'); let gap = 0; ul.setAttribute('aria-label', label); near.forEach((v, i) => { if (!v && near[i-1] !== false && near[i+1] !== false) near[i] = true; });
  const close = () => { if (gap) ul.append(el('li', 'gap', gap === 1 ? '1 line stays the same' : `${gap} lines stay the same`)); gap = 0; };
  rows.forEach(([t, x], i) => { if (!near[i]) return void gap++; close(); const li = el('li', t), s = el('i', '', { add:'+', del:'−', same:'' }[t]), c = el('span'); s.ariaHidden = 'true'; if (t !== 'same') c.append(el('span', 'sr', t === 'add' ? 'Added: ' : 'Removed: ')); c.append(x || (t === 'same' ? ' ' : '(empty line)')); li.append(s, c); ul.append(li); }); close(); return ul;
}

const VIEWS = {
  loading(d) { const w = el('div', 'wait'); w.append(el('p', '', 'Opening the rules…'), el('i'), el('i'), el('i')); pane.replaceChildren(head(d), w); foot.hidden = true; },
  noread(d) { const again = () => { docs.delete(idOf(tab)); show(tab); }; pane.replaceChildren(d.which === 'project' ? head(d) : '', step('Koi couldn’t open these rules', el('p', '', d.why), d.at ? say('', ['code', d.at]) : '', el('p', '', 'Nothing was changed. The other tab still works.'))); feet('', btn('Try again', again, 'btn primary')); },
  notyet(d) { pane.replaceChildren(head(d), step('This project doesn’t exist yet', say('', 'Koi creates ', ['b', nameOf(d)], ' when you start the agent. You can write its rules then. The rules for all projects already apply to it.'))); feet('', btn('See the rules for all projects', () => { show('all'); tabOf('all').focus(); }, 'btn primary')); },
  edit(d) {
    const e = el('div', 'edit'), t = head(d), g = el('div', 'quick'), j = el('div', 'job'), f = el('div', 'field'), c = el('div', 'counts'), l = el('label', '', fileOf(d)), nw = el('span', 'newFile'), n = el('span', 'n'), w = el('span', 'warn'), said = el('span', 'said'), link = (x, act) => btn(x, act, 'link'), mine = kept.aside[d.key], stay = () => d.ta.focus({ preventScroll:true });
    l.htmlFor = 'rText'; l.title = pathOf(d); l.prepend(el('span', 'sr', 'Rules, ')); nw.id = 'rNew'; n.id = 'rCount'; w.id = 'rWarn'; w.setAttribute('role', 'status'); j.id = 'rJob';
    const clear = link('Clear', () => { const was = d.ta.value; put(d, ''); tell('The editor is empty.', ['Undo', () => { put(d, was); d.said = null; paint(d); stay(); }]); stay(); }); clear.id = 'rClear'; const tools = el('span', 'tools'), add = btn('', null, 'btn write'); tools.append(clear, add); add.id = 'rAddBtn'; add.append(icon(PLUS), 'Add a rule'); add.setAttribute('aria-expanded', 'false'); if (d.which === 'project') { const b = btn('', () => { d.want = true; drawJob(d); $('#rJob button.go')?.focus({ preventScroll:true }); }, 'btn write'); b.id = 'rWrite'; b.append(icon(PEN), 'Write it from my code'); tools.append(b); } c.append(l, nw, n, tools, w, said); f.append(c, d.ta);
    if (d.disk) t.append(note('hot row1 moved', '', say('', ['b', 'This file changed on disk'], ' while you were editing. Both versions are safe.'), link('Look at both', () => goTo(d, 'conflict'))));
    else if (mine != null) t.append(note('row1', '', say('', ['b', 'Your other text is kept.'], ' Koi set it aside.'), link('Bring it back', () => { aside(d, dirty(d) ? d.ta.value : null); draw(); put(d, mine); stay(); }), link('Forget it', () => { aside(d, null); draw(); stay(); })));
    else if (d.back) t.append(note('row1', '', say('', ['b', 'Your unsaved text is back.'], ' Koi kept it in this browser.'), link(d.base == null ? 'Start again' : 'Use the saved file instead', () => reset(d))));
    if (d.which === 'project') { t.append(copies(d)); if (d.base == null && d.info.agentsMd) t.append(note('row1', '', say('', 'Keep the line ', ['code', '@AGENTS.md'], ', or Claude stops reading that file.'))); }
    g.setAttribute('role', 'group'); g.setAttribute('aria-label', 'Add a common rule'); g.append(...QUICK.map((_, i) => btn('', () => { if (g.matches(':popover-open')) g.hidePopover(); toggle(d, i); }, 'addBtn')));
    /* common rules, in a menu under its button */
    g.popover = 'auto'; g.id = 'rAddList'; add.popoverTargetElement = g; g.addEventListener('beforetoggle', x => { const r = add.getBoundingClientRect(); add.setAttribute('aria-expanded', x.newState === 'open'); g.style.top = `${r.bottom + 6}px`; g.style.right = `${Math.max(12, document.documentElement.clientWidth - r.right)}px`; }); e.append(t, g, j, f); pane.replaceChildren(e);
    const m = btn('More', null); m.id = 'rMoreBtn'; m.setAttribute('popovertarget', 'rMore'); m.setAttribute('aria-expanded', 'false'); const go = btn('Save', async () => { go.disabled = true; const moved = d.disk || await look(d); if (d === now && d.view === 'edit') { if (moved || ready(d)) goTo(d, moved ? 'conflict' : 'review'); else paint(d); } }, 'btn primary'); feet('', m, go);
    const item = (x, act) => btn(x, () => { more.hidePopover(); act(); }, ''); more.replaceChildren(item('Old versions', () => goTo(d, 'older')), item(d.base == null ? 'Go back to the starter text' : 'Go back to the saved file', () => reset(d)), item('Copy all the text', () => copy(d))); drawJob(d); paint(d);
  },
  review(d) {
    const rows = diff(d.base, d.ta.value), s = step(d.base == null ? 'Koi will create this file' : 'This is what will change', d.which === 'all' ? note('hot', '', say('', ['b', 'This affects every project on this computer.'], ' All your Claude Code agents follow these rules.')) : d.info.git ? el('p', '', 'The file is part of the project, so people who get a copy of the project get these rules too.') : '', say('', ['b', tally(rows)], ' in ', ['code', pathOf(d)]), drawDiff(d.base, d.ta.value, 'Changes')), go = btn(d.failed ? 'Try again' : 'Save', () => save(d, go), 'btn primary');
    if (d.failed) { const n = note('err', 'Koi couldn’t save the file', `${d.failed} Your text is still here.`, btn('Copy my text', e => copy(d, e.currentTarget), 'link')); n.setAttribute('role', 'alert'); s.firstChild.after(n); }
    pane.replaceChildren(s); feet(d.base == null ? '' : 'Koi keeps the old version.', btn('Keep editing', () => back(d)), go);
  },
  conflict(d) {
    const disk = d.disk.state === 'missing' ? null : d.disk.text, s = step(disk == null ? 'This file was deleted while you were editing' : 'This file changed while you were editing', el('p', '', 'An agent or another program did that. Koi hasn’t changed anything. Choose which text to go on with.')), seg = el('div', 'seg'), at = el('div'), fs = el('fieldset', 'pickOne'), bad = el('p', 'bad'), o = el('div', 'opts');
    const looks = [['What changed', () => drawDiff(d.base, disk, 'What changed on disk')], ['Against mine', () => drawDiff(disk, d.ta.value, 'From the version on disk to mine')]], see = i => { [...seg.children].forEach((b, j) => b.setAttribute('aria-pressed', i === j)); at.replaceChildren(looks[i][1]()); };
    seg.setAttribute('role', 'group'); seg.setAttribute('aria-label', 'Compare'); looks.forEach(([t], i) => seg.append(btn(t, () => see(i), ''))); see(0); bad.setAttribute('role', 'alert'); fs.append(el('legend', '', 'Which text do you want?'), o, bad);
    for (const [v, t, x] of [['mine', 'Keep mine', 'You see the changes once more before you save. The version on disk is kept as an old version.'], ['disk', 'Take the version on disk', 'Your own text is set aside, and you can bring it back.']]) { const l = el('label'), i = el('input'); i.type = 'radio'; i.name = 'rWhich'; i.value = v; i.onchange = () => { bad.textContent = ''; }; l.append(i, el('strong', '', t), el('small', '', x)); o.append(l); }
    s.append(seg, at, fs); pane.replaceChildren(s); feet('', btn('Decide later', () => back(d)), btn('Continue', () => { const v = fs.querySelector(':checked')?.value; if (!v) { bad.textContent = 'Choose one of the two first.'; return fs.querySelector('input').focus(); } start(d, d.disk); d.back = false; if (v === 'disk') { aside(d, d.ta.value); d.ta.value = d.seed; } changed(d); dirty(d) ? goTo(d, 'review') : back(d); }, 'btn primary'));
  },
  older(d) {
    const s = step('Old versions'), w = el('div', 'wait'); w.append(el('p', '', 'Looking for old versions…'), el('i'), el('i')); s.append(w); pane.replaceChildren(s); feet('', btn('Back', () => back(d))); const still = () => d === now && d.view === 'older' && s.isConnected;
    ask(d, 'old').then(list => { if (!still()) return; if (!list.length) return w.replaceWith(el('p', '', 'There are none yet. Koi keeps the old text each time you save.'));
      const pre = whole('', 'What it says'), o = el('div', 'opts'), fs = el('fieldset', 'pickOne'), use = btn('Put it in the editor', () => { if (dirty(d)) aside(d, d.ta.value); d.view = 'edit'; draw(); put(d, pre.textContent); draw(); d.ta.focus({ preventScroll:true }); }, 'btn primary'); let last;
      const see = async v => { last = v; use.disabled = true; pre.textContent = 'Opening…'; try { const r = await ask(d, 'old/text', { id:v.id }); if (last === v) { pre.textContent = r.text; use.disabled = false; } } catch (e) { if (last === v) pre.textContent = e.message; } };
      list.forEach((v, i) => { const l = el('label'), r = el('input'); r.type = 'radio'; r.name = 'rOld'; r.checked = !i; r.onchange = () => see(v); l.append(r, el('strong', '', new Date(v.at).toLocaleString([], { day:'numeric', month:'long', hour:'2-digit', minute:'2-digit' })), el('small', '', many(v.lines, 'line'))); o.append(l); }); fs.append(el('legend', 'sr', 'Old versions'), o);
      w.replaceWith(el('p', '', 'Choose one to put back in the editor. Nothing changes on disk until you save.'), fs, pre); foot.append(use); see(list[0]);
    }, e => { if (still()) w.replaceWith(note('err', 'Koi couldn’t look for old versions', e.message)); });
  },
  saved(d) {
    const s = step('Saved', say('', 'The rules for ', ['b', d.which === 'all' ? 'all projects' : nameOf(d)], ' are in ', ['code', pathOf(d)], d.first ? '. The file is new.' : '. Koi kept the old version.')), acts = el('div', 'links'); s.firstChild.prepend(icon(CHECK)); acts.append(btn('Undo', () => undo(d), 'link'), ...(d.first ? [] : [btn('See old versions', () => goTo(d, 'older'), 'link')])); s.append(acts);
    if (d.late) s.append(note('hot', 'Another program saved at the same moment', 'Your text is in the file now. The other text is in Old versions.')); if (d.which === 'project') s.append(copies(d));
    const fs = el('section', 'again'), g = el('ul'), all = btn('', () => restartAll(d)); fs.append(el('h4', '', 'Running agents may need a restart'), el('p', '', 'Claude reads its rules when it starts. New agents already get them. A restart closes an agent and opens it again with the same conversation. Nothing restarts unless you choose it.'), all, g); if (d.agents.length) s.append(fs); else s.append(el('p', '', 'No agents are running here, so there is nothing to restart.')); pane.replaceChildren(s);
    feet('', btn('Keep editing', () => back(d)), d.next ? btn(`Go to ${base(d.next)}`, () => { const to = d.next; back(d, false); go(to); }, 'btn primary') : btn('Done', () => box.close(), 'btn primary')); let was = '';
    const paintRows = () => { const list = d.agents.map(x => ({ ...x, a:on.agents().find(a => a.sid === x.id) })).filter(x => x.a).map(x => ({ ...x, r:d.restarts.get(x.id), why:whyNot(d, x) })), free = list.filter(x => !x.why && !x.r), sign = JSON.stringify(list.map(x => [x.id, x.a.name, x.a.s, x.r, x.why])); all.hidden = free.length < 2; all.textContent = `Restart all ${free.length} resting`; if (sign === was) return; was = sign;
      const had = document.activeElement?.closest?.('.again li')?.dataset.id; g.replaceChildren(...list.map(x => { const li = el('li'), t = el('div'), bad = x.r?.bad, b = btn(bad ? 'Try again' : 'Restart', () => restart(d, x.id)); li.dataset.id = x.id; b.setAttribute('aria-label', `${b.textContent}: ${x.a.name}`); t.append(el('strong', '', x.a.name), el('small', bad ? 'bad' : '', bad ?? (x.r?.done ? 'Restarted' : x.r ? 'Restarting…' : x.why || 'Resting'))); li.append(on.picture(x.a), t); if (bad || !x.r && !x.why) li.append(b); else if (x.r?.done) { const c = icon(CHECK); li.append(c); } return li; }));
      if (had) (g.querySelector(`[data-id="${CSS.escape(had)}"] button`) ?? foot.querySelector('.primary')).focus({ preventScroll:true }); };
    d.paint = paintRows; paintRows(); ticking = setInterval(paintRows, 700);
  }
};
const whyNot = (d, { a, copy }) => copy && d.which === 'project' ? 'Works in a separate copy. The rules must be merged first.' : !a.managed ? 'Started outside Koi. Restart it in its own terminal.' : a.s === 'need' ? 'Has a question for you. Answer it first.' : a.state === 'unknown' ? 'Still starting.' : a.state !== 'rest' ? 'Working now. You can restart it when it rests.' : a.background ? 'A command it started is still running, so it stays open.' : '';
async function restart(d, id) {
  const name = on.agents().find(a => a.sid === id)?.name ?? 'The agent', shown = () => box.open && now === d && d.view === 'saved'; d.restarts.set(id, {}); if (shown()) d.paint();
  try { await on.call('POST', `/agents/${id}/restart`); d.restarts.set(id, { done:true }); shown() ? live(`${name} restarted.`) : tell(`${name} restarted.`); } catch (e) { d.restarts.set(id, { bad:e.message }); shown() ? live(e.message) : tell(e.message); } if (shown()) d.paint();
}
/* one after the other, so the computer isn't busy with all of them */
async function restartAll(d) { const ids = d.agents.filter(x => { const a = on.agents().find(a => a.sid === x.id); return a && !d.restarts.get(x.id) && !whyNot(d, { ...x, a }); }).map(x => x.id); foot.querySelector('.primary').focus(); for (const id of ids) await restart(d, id); }

function paint(d) {
  if (d !== now || d.view !== 'edit' || !d.ta.isConnected) return; const n = lines(d.ta.value), w = $('#rWarn'), said = $('.said'), over = n > MOST ? `That is a lot. Above ${MOST} lines, Claude follows rules less well. Take out what you don’t need.` : ''; $('#rCount').replaceChildren(el('b', '', n), n === 1 ? ' line' : ' lines'); if (w.textContent !== over) w.textContent = over; d.ta.classList.toggle('long', !!over);
  said.replaceChildren(); if (d.said) { said.append(d.said.text); if (d.said.act) said.append(btn(d.said.act[0], d.said.act[1], 'link')); }
  [...pane.querySelectorAll('.addBtn')].forEach((b, i) => { const has = d.marks[i] != null, k = String(has); if (b.dataset.k !== k) { b.dataset.k = k; b.setAttribute('aria-pressed', has); b.replaceChildren(icon(has ? CHECK : PLUS), QUICK[i][0]); } });
  const nw = $('#rNew'), isNew = d.base == null ? 'New file, not saved yet' : ''; if (nw.textContent !== isNew) nw.textContent = isNew; $('#rClear').disabled = !d.ta.value;
  const yes = ready(d); foot.querySelector('.now').textContent = d.base == null ? 'Nothing is created until you save.' : yes ? 'Not saved yet' : 'Nothing changed yet'; foot.querySelector('.primary').disabled = !yes;
}
/* the first click adds the line, the second takes it out again, unless you made it your own */
function toggle(d, i) {
  const ta = d.ta, [name, rule] = QUICK[i], has = d.marks[i], line = () => lines(ta.value.slice(0, ta.value.indexOf(rule) + rule.length));
  if (has != null && has !== rule) return tell(`You changed the line “${name}”, so Koi left it alone.`);
  if (has == null) { const [a, b, t] = spot(ta.value, rule); d.added[i] = { t, was:ta.value.slice(a, b) }; put(d, t, a, b); return tell(`Added on line ${line()}.`); }
  const { t, was } = d.added[i] ?? {}, at = t ? ta.value.indexOf(t) : -1, rest = at < 0 ? '' : ta.value[at + t.length] ?? '\n'; delete d.added[i];
  if (at >= 0 && (t.endsWith('\n') || rest === '\n')) put(d, was, at, at + t.length); else { const all = ta.value.split('\n'), n = all.findIndex(l => l.trimEnd() === rule), a = all.slice(0, n).join('\n').length + (n ? 1 : 0), b = a + all[n].length; n < all.length - 1 ? put(d, '', a, b + 1) : put(d, '', Math.max(0, a - 1), b); }
  tell(`“${name}” is out again.`);
}

/* ================= Write it from my code: an agent that can only read drafts the rules. Nothing is saved by it ================= */
function poll(ms) { clearTimeout(polling); if (Object.keys(kept.writing).length) polling = setTimeout(check, ms ?? (box?.open ? 1000 : 3000)); }
async function check() { for (const p of Object.keys(kept.writing)) { try { const r = (await on.call('POST', '/rules/write/look', { project:p })).draft; if (kept.writing[p]) heard(p, r); } catch (e) { if ([403, 404].includes(e.status)) { delete kept.writing[p]; keep(); } } } poll(); }
function heard(p, r) {
  if (r?.state !== 'reading') { delete kept.writing[p]; keep(); } const d = docs.get(p), here = box?.open && d === now && d; if (d) d.draft = r; if (here) return d.view === 'edit' && drawJob(d); if (!r || r.state === 'reading') return;
  if (box?.open) drawTabs(); else told = !!now; /* closed, but the page hasn't heard of it yet: that message mustn't take the place of this one */
  tell(r.state === 'ready' ? `Claude’s draft of the rules for ${base(p)} is ready.` : `Claude couldn’t draft the rules for ${base(p)}.`, ['Open', () => box?.open ? leave(p) : openRules({ folder:p })]);
}
function drawJob(d) {
  if (d !== now || d.view !== 'edit') return; const j = $('#rJob'), r = d.draft, q = r?.ask, call = (what, x) => on.call('POST', `/rules/write${what}`, { project:d.key, ...x }), end = () => { d.draft = null; d.want = false; delete kept.writing[d.key]; keep(); call('/stop').catch(() => {}); drawJob(d); $('#rWrite').focus({ preventScroll:true }); };
  const key = JSON.stringify([d.want, r && [r.state, r.files, r.step, r.why, q?.kind, q?.id]]); $('#rWrite')?.toggleAttribute('disabled', !!r || !!d.want); if (r?.state === 'ready' && !dirty(d) && d.base == null) return take(d); if (j.dataset.k === key) return; j.dataset.k = key;
  const begin = async b => { b.disabled = true; try { d.draft = (await call('')).draft; d.want = false; kept.writing[d.key] = 1; keep(); poll(); } catch (e) { d.want = false; d.draft = { state:'failed', why:e.message }; } drawJob(d); j.querySelector('button')?.focus({ preventScroll:true }); }, b = (t, f, c = 'btn') => { const x = btn(t, () => f(x), c); return x; }, had = j.contains(document.activeElement);
  const put = (kind, text, ...acts) => { const n = note(`row1 ${kind}`, '', text), a = el('span', 'acts'); a.append(...acts); n.append(a); j.replaceChildren(n); if (had) acts[0].focus({ preventScroll:true }); };
  if (d.want && !r) return put('', say('', 'Claude reads ', ['b', nameOf(d)], ' and writes a draft here. It uses a little of your Claude usage.'), b('Not now', () => { d.want = false; drawJob(d); $('#rWrite').focus({ preventScroll:true }); }), b('Start', begin, 'btn go'));
  if (!r) return j.replaceChildren();
  if (r.state === 'failed') return put('err', say('', ['b', 'No draft this time.'], ` ${r.why}`), b('Close', end), b('Try again', begin));
  if (r.state === 'ready') return put('', say('', ['b', 'Claude’s draft is ready.'], ' It takes the place of the text in the editor. Undo brings yours back.'), b('Throw it away', end), b('Put it in the editor', () => take(d)));
  if (q?.kind === 'trust') return put('hot', say('', ['b', 'Claude Code asks: do you trust the files in this folder?'], ' Only say yes if you know where they come from. ', ['code', d.key]), b('No', end), b('Yes, I trust them', async x => { x.disabled = true; try { await on.call('POST', `/agents/${r.agent}/answer`, { ask:q.id, yes:true }); d.draft = { ...r, ask:null }; drawJob(d); } catch (e) { x.disabled = false; tell(e.message); } }));
  if (q) return put('hot', say('', ['b', 'Claude Code asks something first.'], ` ${q.text}`), b('Cancel', end), b('Open its terminal', () => { const a = on.agents().find(a => a.sid === r.agent); if (a) { box.close(); on.terminal(a); } }));
  put('reads', say('', el('i', 'spin'), ['b', 'Claude is reading your project.'], ` ${r.files ? `${many(r.files, 'file')} so far. ` : ''}${r.step ? `${r.step}. ` : ''}You can go on typing, or close this window.`), b('Cancel', end));
}
/* the draft goes into the editor, and only there */
function take(d) {
  const { text } = d.draft, was = d.ta.value, mine = dirty(d); d.draft = null; d.want = false; if (text === was) tell('Claude found nothing to change.'); else { put(d, text); if (mine) aside(d, was); d.ta.scrollTop = 0; tell('Claude’s draft is in the editor. Check it before you save.', ['Undo', () => { put(d, was); if (mine) aside(d, null); d.said = null; paint(d); d.ta.focus({ preventScroll:true }); }]); }
  if (stored) on.call('POST', '/rules/write/stop', { project:d.key }).catch(() => {}); drawJob(d);
}
function reset(d) { if (!dirty(d)) return; aside(d, d.ta.value); d.back = false; d.said = null; if (d.disk) start(d, d.disk); put(d, d.seed); draw(); d.ta.focus({ preventScroll:true }); }
const copy = (d, b) => navigator.clipboard.writeText(d.ta.value).then(() => { live('Copied'); if (b) b.textContent = 'Copied'; else { d.said = { text:'Copied.' }; paint(d); } }, () => { d.said = { text:'Couldn’t copy it. Select the text and copy it yourself.' }; paint(d); if (d.ta.isConnected) d.ta.select(); });

/* the helper compares the file with the one you started from, and refuses if it changed */
async function save(d, go) {
  go.disabled = true; go.textContent = 'Saving…'; const was = d.base; let r;
  try { r = await ask(d, 'save', { text:d.ta.value, stamp:d.stamp }); }
  catch (e) { if (e.status === 409) { d.failed = null; d.disk = e.data?.now ?? await ask(d, 'read').catch(() => null); if (d.disk) return goTo(d, 'conflict'); } d.failed = e.message; return goTo(d, 'review'); }
  Object.assign(d, { base:r.text, seed:r.text, stamp:r.stamp, first:was == null, late:r.late, agents:r.agents.filter(x => on.agents().some(a => a.sid === x.id)), restarts:new Map(), failed:null, back:false, disk:null, said:null }); d.info = { ...d.info, state:'file', label:r.label, copies:r.agents.filter(x => x.copy).map(x => x.id) }; d.ta.value = r.text; changed(d);
  if (d.which === 'all') for (const x of docs.values()) if (x !== d && x.info) x.info.every = lines(r.text);
  if (d !== now || !box.open) return tell(`Rules for ${d.which === 'all' ? 'all projects' : nameOf(d)} saved.`, ['Undo', () => undo(d)]); if (d.next && !d.agents.length && !d.late) { const to = d.next; back(d, false); return go(to, { text:`Rules for ${nameOf(d)} saved.`, act:['Undo', () => undo(d)] }); }
  goTo(d, 'saved'); live('Saved');
}
/* the helper puts the old text back, or takes a new file away again, if the file is still what Koi saved. The newer text is kept */
async function undo(d) {
  const mine = d.ta.value, here = box.open && d === now; let r; try { r = await ask(d, 'undo', { stamp:d.stamp }); } catch (e) { if (!here) return tell(e.message); $('.err')?.remove(); const n = note('err', 'Koi couldn’t undo that', e.message); n.setAttribute('role', 'alert'); return ($('.links') ?? pane.firstChild).after(n); }
  start(d, r); const gone = d.base == null, late = [...d.restarts.values()].some(x => x.done) ? ' Agents you just restarted may still use the newer ones.' : ''; d.ta.value = gone ? mine : d.base; if (!gone) aside(d, mine); changed(d); d.next = null; if (d.which === 'all') for (const x of docs.values()) if (x !== d && x.info) x.info.every = lines(d.base ?? '');
  const t = (gone ? 'The new file is gone again. Your text is still here, not saved.' : 'The old rules are back in the file.') + late; if (here) back(d); tell(t);
}
