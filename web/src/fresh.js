/* The New agent window: your idea first, then its type, its name and its folder. It keeps what you typed until the agent has started.
   Beside it is a picture of the island the agent will get. The folder window is at the end. */
import { PROJECTS, EXAMPLES, suggestKind, suggestName, freeName, brief } from './ideas.js';
import { preview } from './preview.js';
import { oldOnes } from './old.js';
import { gitPane } from './git.js';
import { sheet } from './sheet.js';

const X = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6L6 18"/></svg>';
const FORM = `<dialog id="fresh" aria-labelledby="freshT">
  <header><h2 id="freshT">New agent</h2><button type="button" class="icon" data-shut aria-label="Close" title="Close">${X}</button></header>
  <div class="tabs" role="tablist" aria-label="New agent"><button type="button" role="tab" id="fNew" aria-controls="paneNew" aria-selected="true">New project or task</button><button type="button" role="tab" id="fGit" aria-controls="paneGit" aria-selected="false" tabindex="-1">Git address</button><button type="button" role="tab" id="fOld" aria-controls="paneOld" aria-selected="false" tabindex="-1">Old conversations</button></div>
  <form novalidate id="paneNew" role="tabpanel" aria-labelledby="fNew"><div class="cols"><div class="fields">
    <div class="drafts" hidden></div>
    <div class="field"><label for="idea" class="big">What do you want to make?</label><textarea id="idea" name="task" rows="3" aria-describedby="ideaTip ideaErr"></textarea>
      <div class="eg" role="group" aria-label="Examples"><span>Examples</span></div><p id="ideaTip"></p><p class="err" id="ideaErr" hidden></p></div>
    <fieldset class="kinds"><legend>What kind of project?</legend></fieldset>
    <fieldset class="picks" hidden><legend></legend><div></div></fieldset>
    <label class="tick" hidden><input type="checkbox" name="ask" checked><span>Let Claude ask me a few questions first</span></label>
    <div class="field"><label for="pname">Name</label><input id="pname" name="pname" type="text" maxlength="80" autocomplete="off" autocapitalize="off" spellcheck="false" aria-describedby="nameErr" placeholder="my-project"><p class="err" id="nameErr" hidden></p></div>
    <fieldset class="field where"><legend>Folder</legend><div class="make"><label><input type="radio" name="make" value="yes" checked>New folder</label><label><input type="radio" name="make" value="no">Existing folder</label></div>
      <label for="dir"></label><div class="dirbox"><input id="dir" name="dir" type="text" role="combobox" aria-expanded="false" aria-controls="dirs" aria-autocomplete="list" aria-describedby="plan dirErr" autocomplete="off" autocapitalize="off" spellcheck="false" placeholder="~/Documents"><button type="button" class="btn" id="browse">Browse</button></div>
      <ul id="dirs" role="listbox" aria-label="Folders" hidden></ul>
      <div class="recent" role="group" aria-label="Recent folders" hidden></div>
      <p class="err" id="dirErr" hidden></p></fieldset>
    <details class="more"><summary>More options<span class="now"></span></summary><div>
      <div class="field"><label for="model">Model</label><select id="model" name="model"></select></div>
      <div class="field" hidden><label for="effort">Effort</label><select id="effort" name="effort"></select></div>
      <fieldset class="modes"><legend>What may Claude do without asking?</legend></fieldset>
      <label class="tick own" hidden><input type="checkbox" name="own" checked><span><strong>Work in its own copy</strong><small>In a Git project, your folder and other agents stay undisturbed until you merge. Without Git it works in the folder itself.</small></span></label>
      <div class="rules" hidden><p></p><button type="button" class="btn">Open project rules</button></div></div></details>
  </div><aside class="view" aria-hidden="true"><canvas></canvas><b></b><p></p></aside></div>
  <footer><div><p id="plan"></p><p id="why" role="status"></p></div><button type="button" class="btn" data-shut>Cancel</button><button class="btn primary go" aria-describedby="why" >Start agent</button><button class="btn primary planIt" aria-describedby="why">Plan it first</button></footer></form>
  <section id="paneGit" class="git" role="tabpanel" aria-labelledby="fGit" hidden></section>
  <section id="paneOld" class="old" role="tabpanel" aria-labelledby="fOld" hidden></section></dialog>
<dialog id="picker" closedby="any" aria-labelledby="pickT"><div class="side"><h2 id="pickT">Choose a folder</h2><ul class="places" aria-label="Places"></ul></div>
    <div class="main"><div class="bar"><button class="icon" id="pickBack" aria-label="Back" title="Back"><svg class="i" viewBox="0 0 24 24"><path d="M19 12H5M11 6l-6 6 6 6"/></svg></button><button class="icon" id="pickFwd" aria-label="Forward" title="Forward"><svg class="i" viewBox="0 0 24 24"><path d="M5 12h14M13 6l6 6-6 6"/></svg></button><nav class="crumbs" aria-label="Path"><ol></ol></nav><button class="icon" id="pickFind" aria-label="Search this folder" title="Search this folder" aria-expanded="false" aria-controls="pickQ"><svg class="i" viewBox="0 0 24 24"><path d="M10.500 4a6.500 6.500 0 1 0 0 13a6.500 6.500 0 0 0 0-13M15.500 15.500L20 20"/></svg></button><button class="icon" id="pickX" aria-label="Close" title="Close"><svg class="i" viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></button></div>
      <input type="search" id="pickQ" placeholder="Search this folder" aria-label="Search this folder" autocomplete="off" spellcheck="false" hidden>
      <div class="head" role="group" aria-label="Sort by"><button data-by="name">Name</button><button data-by="size">Size</button><button data-by="at">Modified</button></div>
      <ul id="rows" role="listbox" tabindex="0" aria-label="Folders and files" autofocus></ul><p class="none" hidden></p>
      <footer><p id="pickOn" aria-live="polite"></p><button class="btn" id="pickNo">Cancel</button><button class="btn primary" id="pickYes">Choose folder</button></footer></div></dialog>`;

import { MODES as HOW, modelName, fill, loadModels, find as modelOf, split, LEVELS } from './modes.js';
const MODES = Object.entries(HOW).map(([m, [t, about]]) => [m, t, about]);
const above = p => p.startsWith('~/') ? p.slice(0, p.lastIndexOf('/')) : null, last = p => p.slice(p.lastIndexOf('/') + 1);

export default function newAgent({ el, svg, call, pics, clickAway, calm, nextLook, agents, started, render, store, planned, opened, goOn, signIn }) {
  document.body.insertAdjacentHTML('beforeend', FORM); const $ = q => document.querySelector(q), box = $('#fresh'), form = box.querySelector('form'), { task, pname, dir, ask, model } = form, go = form.querySelector('.go'), planIt = form.querySelector('.planIt'), dirs = $('#dirs'), view = preview(box.querySelector('canvas'), { render, calm });
  const radio = (name, value, ...inside) => { const l = el('label'), i = el('input'); i.type = 'radio'; i.name = name; i.value = value; l.append(i, ...inside); return l; };
  box.querySelector('.kinds').append(...[['', 'General', pics.antennawork], ...Object.entries(PROJECTS).map(([k, p]) => [k, p.name, pics['build-' + k]])].map(([k, name, src]) => { const m = new Image(); m.src = src; m.alt = ''; return radio('kind', k, m, name); }));
  const effort = form.effort, chosen = () => model.value ? model.value + (effort.value ? '@' + effort.value : '') : null;
  function efforts(level = effort.value) { const l = modelOf(model.value)?.efforts ?? []; effort.replaceChildren(...['', ...l].map(v => { const o = el('option', '', v ? LEVELS[v] : 'Usual for this model'); o.value = v; return o; })); effort.value = l.includes(level) ? level : ''; effort.closest('.field').hidden = !l.length; }
  function put(m) { const [id, level] = split(m); fill(model, '', id); efforts(level ?? ''); }
  let wish = null; put(null); loadModels(call).then(() => { put(wish ?? chosen()); paint(); }, () => {});
  box.querySelector('.modes').append(...MODES.map(([v, t, why]) => { const x = el('span'); x.append(el('strong', '', t), el('small', '', why)); return radio('mode', v, x); }));

  /* ---- what you chose yourself is in mine, and Koi never changes it */
  let mine = {}, detail = null, places = { yes:'', no:'' }, known = null, found = null, asked = 0, pause = 0, seen = {}, failed = null, busy = false, onDir = -1, instead = null, noIdea = '';
  const kind = () => form.kind.value, choose = k => { for (const i of form.kind) i.checked = i.value === k; }, makes = () => form.make.value === 'yes', key = () => JSON.stringify([dir.value.trim(), makes() && pname.value.trim(), makes()]);
  const kept = (where, k) => { try { return where.getItem(k); } catch { return null; } }, keep = (where, k, v) => { try { v == null ? where.removeItem(k) : where.setItem(k, v); } catch { /* private window */ } };
  const save = () => { places[form.make.value] = dir.value; keep(sessionStorage, 'koi.fresh', JSON.stringify({ task:task.value, kind:kind(), pick:detail, ask:ask.checked, name:pname.value, make:form.make.value, places, model:chosen(), mode:form.mode.value, own:form.own.checked, mine })); };
  function clean() { form.reset(); mine = {}; detail = null; places = { yes:'', no:'' }; found = failed = null; seen = {}; choose(''); form.mode.value = start0(); }
  const start0 = () => { const m = kept(localStorage, 'koi.mode'); return MODES.some(x => x[0] === m) ? m : 'default'; };
  function restore() {
    clean(); let d; try { d = JSON.parse(kept(sessionStorage, 'koi.fresh')); } catch { /* old data */ } if (!d || typeof d !== 'object') return; const text = v => typeof v === 'string' ? v : '';
    task.value = text(d.task); choose(PROJECTS[d.kind] ? d.kind : ''); detail = text(d.pick) || null; ask.checked = d.ask !== false; pname.value = text(d.name); form.make.value = d.make === 'no' ? 'no' : 'yes'; places = { yes:text(d.places?.yes), no:text(d.places?.no) }; dir.value = places[form.make.value]; put(wish = text(d.model) || null); form.own.checked = d.own !== false; mine = { ...d.mine }; if (mine.mode && MODES.some(x => x[0] === d.mode)) form.mode.value = d.mode;
  }

  /* ---- the type and the name follow the idea until you change them */
  function suggest() {
    if (!mine.kind) { const k = suggestKind(task.value); if (k !== kind()) { choose(k); detail = null; } }
    if (!mine.make) turn(PROJECTS[kind()]?.old ? 'no' : 'yes');
    if (!mine.name) { const inside = found?.state === 'folder' && found.at === dir.value.trim() ? found.folders.map(f => f.name) : []; pname.value = makes() ? freeName(suggestName(task.value), inside) : freeName(found?.target?.exists && found.key === key() ? last(found.target.label) : '', agents().map(a => a.name)); }
  }
  function turn(to) { if (form.make.value === to) return; places[form.make.value] = dir.value; form.make.value = to; dir.value = places[to]; seen.dir = false; showDirs(false); }

  /* ---- the folder: the helper says what each path means */
  function showDirs(open) { const list = open ? found?.folders ?? [] : []; dirs.hidden = !list.length; dir.setAttribute('aria-expanded', !dirs.hidden); onDir = -1; dir.removeAttribute('aria-activedescendant');
    dirs.replaceChildren(...list.map((f,i) => { const li = el('li'); li.id = 'dir' + i; li.role = 'option'; li.ariaSelected = 'false'; li.append(svg('folder'), f.name); li.onpointerdown = e => e.preventDefault(); li.onclick = () => useFolder(f.label); return li; })); dirs.scrollTop = 0; }
  function markRow(list, box, i) { [...list.children].forEach((li,k) => { li.ariaSelected = String(k === i); if (k === i) { li.scrollIntoView({ block:'nearest' }); box.setAttribute('aria-activedescendant', li.id); } }); if (i < 0) box.removeAttribute('aria-activedescendant'); }
  async function lookAt(open = false) {
    clearTimeout(pause); pause = 0; const me = ++asked, k = key(), at = dir.value.trim(); let r = null; if (at) try { r = await call('POST','/folders', { at, name:makes() ? pname.value : '', make:makes() }); } catch (x) { r = { state:'down', folders:[], target:null, why:x.message }; }
    if (me !== asked) return; found = r && { ...r, at, key:k }; suggest(); if (r && r.state !== 'down' && k !== key()) return lookAt(open); if (open !== null) showDirs(open); paint(); save(); }
  function useFolder(path) { dir.value = path; seen.dir = true; showDirs(false); return lookAt(); }
  const soon = open => { asked++; clearTimeout(pause); pause = setTimeout(lookAt, 180, open); };
  async function recents() { // the first time: beside the project you started last
    try { known = await call('GET','/folders'); } catch { known = null; } if (!mine.dir && !dir.value && makes()) dir.value = above(known?.[0]?.label ?? '') ?? '~'; if (!mine.dir && !places.yes) places.yes = above(known?.[0]?.label ?? '') ?? '~'; }

  /* ---- what still has to change before it can start: which field, and one sentence */
  function trouble() {
    const at = dir.value.trim(), name = pname.value.trim(), r = found; if (makes() && !name) return ['name', 'Give it a name first.']; if (!at) return ['dir', makes() ? 'Choose where to create the folder.' : 'Choose a folder first.'];
    if (r?.key !== key()) return ['', 'Checking the folder…']; if (r.state === 'down') return ['', r.why];
    if (!makes()) { if (r.state === 'new') return ['dir', 'This folder doesn’t exist. Check the path, or choose New folder.']; if (!r.target) return ['dir', r.state === 'folder' ? 'An agent can’t work in your whole home folder. Choose a folder inside it.' : r.why];
      if (name.startsWith('-')) return ['name', 'A name can’t start with a dash.']; return agents().some(a => a.name.toLowerCase() === name.toLowerCase()) ? ['name', `Another agent is already called ${name}. Choose another name.`] : null; }
    if (r.state !== 'folder') return ['dir', r.state === 'new' ? 'This folder doesn’t exist. Choose one that does.' : r.why]; if (!r.target) return ['name', r.why];
    return !r.target.exists ? null : ['name', r.target.label === r.label ? `The folder it goes in is already called ${last(r.label)}. Choose another name.` : `There is already a folder called ${last(r.target.label)}. Choose another name.`, r.target.label]; }
  function paint() {
    const p = PROJECTS[kind()], learn = kind() === 'learn', own = task.value && !EXAMPLES.some(x => x.idea === task.value), bad = trouble(), at = dir.value.trim().replace(/(.)\/$/, '$1'), name = pname.value.trim(), t = found?.key === key() ? found.target : null;
    box.querySelector('label[for=idea]').textContent = learn ? 'What do you want to learn?' : 'What do you want to make?'; if (p?.first && !detail) detail = p.picks[0];
    task.placeholder = p?.eg ?? 'A website for my photo prints. Or: fix the login page.'; $('.eg').hidden = !!own; $('#ideaTip').hidden = !own; $('#ideaTip').textContent = 'Koi suggests a type and a name. You can change both.';
    const picks = box.querySelector('.picks'); picks.hidden = $('#fresh .tick').hidden = !p; if (picks.dataset.k !== kind()) { picks.dataset.k = kind(); picks.querySelector('legend').textContent = p?.ask ?? ''; picks.querySelector('div').replaceChildren(...(p?.picks ?? []).map(t => radio('pick', t, t))); } for (const i of picks.querySelectorAll('input')) i.checked = i.value === detail;
    box.querySelector('.where label[for=dir]').textContent = makes() ? 'Create it in' : 'Use this folder'; dir.placeholder = makes() ? '~/Documents' : '~/Documents/my-project'; paintRecent();
    for (const [f, input, err] of [['name', pname, $('#nameErr')], ['dir', dir, $('#dirErr')]]) { const said = failed?.[0] === f ? failed : bad?.[0] === f && seen[f] ? bad : null; err.hidden = !said; input.setAttribute('aria-invalid', !!said); if (err.dataset.k === (said?.[1] ?? '')) continue; err.dataset.k = said?.[1] ?? ''; err.replaceChildren(said?.[1] ?? '');
      if (said?.[2]) { const b = el('button', '', 'Use that folder'); b.type = 'button'; b.onclick = () => { mine.make = true; turn('no'); if (!mine.name || pname.value.trim() === last(said[2])) mine.name = false; useFolder(said[2]); dir.focus(); }; err.append(' ', b); } }
    const path = t?.label ?? (!at ? '' : makes() ? `${at}/${name || '…'}` : at); $('#plan').replaceChildren(...(path ? [bad?.[0] ? makes() ? 'New folder: ' : 'Folder: ' : makes() ? 'Koi will create ' : 'The agent will work in ', el('b', '', path)] : ['No folder chosen yet.']));
    planIt.hidden = !makes() || learn; planIt.textContent = busy === 'plan' ? 'Starting…' : 'Plan it first'; planIt.setAttribute('aria-disabled', !!busy || !task.value.trim()); go.type = makes() && !learn ? 'button' : 'submit'; go.classList.toggle('primary', !makes() || learn); $('#ideaErr').hidden = !noIdea; $('#ideaErr').textContent = noIdea; task.setAttribute('aria-invalid', !!noIdea);
    const why = busy ? '' : makes() && !failed && !task.value.trim() && !name && !seen.name ? learn ? 'Write what you want to learn first.' : 'Describe your idea first.' : failed && !failed[0] ? failed[1] : bad ? bad[0] && seen[bad[0]] ? bad[0] === 'name' ? 'The name needs a change.' : 'The folder needs a change.' : bad[1] : ''; $('#why').textContent = why; $('#why').classList.toggle('wrong', !!failed && !failed[0] || found?.state === 'down'); go.setAttribute('aria-disabled', !!busy || !!bad); go.textContent = busy === 'go' ? 'Starting…' : learn ? 'Start learning' : makes() ? 'Start without a plan' : 'Start agent';
    form.own.closest('label').hidden = makes() || learn; const mine1 = !makes() && t ? store?.projects?.find(p => p.folder && p.label === t.label) : null, usual = mine1?.model ?? store?.usual; model.options[0].textContent = usual ? `${modelName(usual)}, ${mine1?.model ? 'as in this project' : 'as in all projects'}` : modelName(null); if (!mine.mode) form.mode.value = mine1?.mode ?? start0(); const m = MODES.find(x => x[0] === form.mode.value); box.querySelector('.now').textContent = `${m[1]}, ${model.value || usual ? modelName(chosen() || usual) : 'usual model'}`;
    const rules = box.querySelector('.rules'), can = typeof window.app?.openRules === 'function'; rules.hidden = !can; if (can) { const ready = !makes() && t; rules.querySelector('p').textContent = ready ? 'Rules are notes Claude reads before it works on this project.' : makes() ? 'A new folder has no rules yet. You can write them when it is there.' : 'Choose the folder first, then you can open its rules.'; rules.querySelector('button').hidden = !ready; }
    box.querySelector('.view b').textContent = name || 'New agent'; box.querySelector('.view p').textContent = learn ? 'Its island grows with every step you finish' : p ? 'Its island, when the work is done' : 'Its island'; view.show(kind()); }
  function paintRecent() { const list = [...new Set((known ?? []).map(f => makes() ? above(f.label) : f.label).filter(Boolean))].slice(0, 4), b = box.querySelector('.recent'), k = JSON.stringify([list, dir.value]); b.hidden = !list.length; if (b.dataset.k === k) return; b.dataset.k = k;
    b.replaceChildren(el('span', '', 'Recent'), ...list.map(l => { const x = el('button', '', makes() ? l : last(l)); x.type = 'button'; x.title = l; x.setAttribute('aria-pressed', l === dir.value.trim()); x.onclick = () => { mine.dir = true; useFolder(l); }; return x; })); }

  $('.eg').append(...EXAMPLES.map(x => { const b = el('button', '', x.name); b.type = 'button'; b.onclick = () => { task.value = x.idea; noIdea = ''; changed(); task.focus(); task.setSelectionRange(x.idea.length, x.idea.length); }; return b; }));
  function changed() { failed = null; const was = key(); suggest(); paint(); save(); if (key() !== was) soon(false); }
  task.oninput = () => { noIdea = ''; changed(); }; ask.onchange = effort.onchange = form.own.onchange = () => { paint(); save(); }; model.onchange = () => { wish = null; efforts(); paint(); save(); };
  box.querySelector('.kinds').onchange = () => { mine.kind = true; detail = null; changed(); }; box.querySelector('.picks').onchange = e => { mine.kind = true; detail = e.target.value; save(); }; box.querySelector('.modes').onchange = () => { mine.mode = true; if (form.mode.value !== 'auto') keep(localStorage, 'koi.mode', form.mode.value); paint(); save(); };
  box.querySelector('.make').onchange = () => { const to = form.make.value; mine.make = true; places[to === 'yes' ? 'no' : 'yes'] = dir.value; dir.value = places[to]; seen = {}; failed = null; showDirs(false); suggest(); paint(); lookAt(); };
  pname.oninput = () => { mine.name = true; failed = null; paint(); save(); soon(false); }; pname.onchange = () => { if (!pname.value.trim()) { mine.name = false; return changed(); } seen.name = true; paint(); };
  dir.oninput = () => { mine.dir = true; failed = null; seen.dir = false; paint(); save(); soon(true); }; dir.onchange = async () => { if (pause) await lookAt(); showDirs(false); seen.dir = !!dir.value.trim(); paint(); };
  dir.onkeydown = e => { const n = dirs.children.length, step = { ArrowDown:1, ArrowUp:-1 }[e.key]; if (step && dirs.hidden) { e.preventDefault(); showDirs(true); } else if (step) { e.preventDefault(); onDir = (onDir + step + n + (onDir < 0 && step < 0 ? 1 : 0)) % n; markRow(dirs, dir, onDir); } else if (e.key === 'Enter' && onDir >= 0) { e.preventDefault(); e.stopPropagation(); dirs.children[onDir].click(); } else if (e.key === 'Escape' && !dirs.hidden) { e.preventDefault(); e.stopPropagation(); showDirs(false); } };
  box.querySelector('.rules button').onclick = () => window.app.openRules({ folder:found.target.label });

  /* ---- the two tabs */
  const old = oldOnes($('#paneOld'), { call, started:id => { box.close(); started(id); } }), git = gitPane($('#paneGit'), { call, store, browse:(at, done) => choosePlace(at, done), shut:() => box.close(), opened, signIn }), tabs = [$('#fNew'), $('#fGit'), $('#fOld')], panes = [form, $('#paneGit'), $('#paneOld')];
  function tab(i) { tabs.forEach((b, n) => { b.setAttribute('aria-selected', n === i); b.tabIndex = n === i ? 0 : -1; }); panes.forEach((p, n) => { p.hidden = n !== i; }); box.dataset.tab = ['new', 'git', 'old'][i]; if (i === 1) git.open(); if (i === 2) old.open(); }
  tabs.forEach((b, i) => { b.onclick = () => { if (b.ariaSelected !== 'true') tab(i); }; b.onkeydown = e => { if (['ArrowLeft', 'ArrowRight'].includes(e.key)) { e.preventDefault(); const to = (i + (e.key === 'ArrowRight' ? 1 : 2)) % 3; tab(to); tabs[to].focus(); } }; });

  /* ---- open, close and start */
  async function open(first = 0) { if (box.open) return; tab(typeof first === 'number' ? first : 0); paintDrafts(); box.showModal(); form.querySelector('.cols').scrollTop = form.querySelector('.fields').scrollTop = 0; view.open(nextLook(), kind()); paint(); task.focus(); task.setSelectionRange(task.value.length, task.value.length); await recents(); suggest(); paint(); await lookAt(null); }
  box.addEventListener('close', () => { if (box.open) return; instead = null; noIdea = ''; showDirs(false); view.close(); save(); if (document.activeElement === document.body || box.contains(document.activeElement)) [$('#newBtn'), $('#firstBtn')].find(b => b.checkVisibility())?.focus({ preventScroll:true }); }); for (const b of box.querySelectorAll('[data-shut]')) b.onclick = () => box.close();
  box.addEventListener('keydown', e => {
    if (e.key === 'Enter' && (e.ctrlKey || e.metaKey) && !e.isComposing && !form.hidden) { e.preventDefault(); form.requestSubmit(); return; } if (e.key !== 'Tab') return;
    const all = [...box.querySelectorAll('button,input,textarea,select,summary')].filter(x => !x.disabled && x.tabIndex >= 0 && x.checkVisibility() && !(x.type === 'radio' && !x.checked && box.querySelector(`[name="${x.name}"]:checked`))), end = e.shiftKey ? all[0] : all.at(-1); if (document.activeElement === end) { e.preventDefault(); (e.shiftKey ? all.at(-1) : all[0]).focus(); } });
  /* an idea that an agent plans with you. The name and the place wait for the last step, so they can still be wrong here */
  form.onsubmit = e => { e.preventDefault(); makes() && kind() !== 'learn' ? plan() : start(); }; go.onclick = () => { if (makes() && kind() !== 'learn') start(); };
  async function plan() {
    if (busy) return; failed = null; if (!task.value.trim()) { noIdea = 'Write a sentence or two about your idea first.'; paint(); return task.focus(); } busy = 'plan'; paint(); const k = kind() || null, sent = task.value.trim();
    try { const { draft } = await call('POST', '/projects/plan', { idea:detail && PROJECTS[k]?.ask ? `${sent}\n\n${PROJECTS[k].ask} ${detail}` : sent, kind:k, model:chosen(), ask:!k || ask.checked, ...(instead && { replace:instead }) }); busy = false; instead = null; const where = { name:mine.name ? pname.value.trim() : '', folder:dir.value.trim() }; store.draft(draft); if (task.value.trim() === sent) { clean(); known = null; } if (box.open) box.close(); else save(); paint(); planned(draft.id, where); }
    catch (x) { busy = false; if (x.field === 'idea') noIdea = x.message; else failed = ['', x.message]; paint(); if (noIdea) task.focus(); } }
  const short = d => d.plan?.name || (d.idea.length > 60 ? d.idea.slice(0, 57).trimEnd() + '…' : d.idea);
  function paintDrafts() { const b = box.querySelector('.drafts'), l = store.drafts.filter(d => d.id !== instead).slice(0, 3); b.hidden = !l.length; const text = (t, f) => { const x = el('button', 'link', t); x.type = 'button'; x.onclick = f; return x; };
    b.replaceChildren(...l.map(d => { const r = el('p'), s = el('span'); s.append(el('b', '', 'You have an unfinished project'), short(d)); r.append(s, text('Go on with it', () => { box.close(); goOn(d.id); }), text('Throw it away', () => sheet({ title:'Throw this idea away?', text:[short(d), 'Its agent closes. The idea, your answers and the plan are gone.'], no:['Keep it'], yes:['Throw it away', async () => { await call('POST', `/projects/drafts/${d.id}/drop`, {}); store.draft({ id:d.id, state:'gone', project:null }); }] }))); return r; })); }
  store.on(paintDrafts);
  /* back to the idea of a draft: a new plan takes its place, but only when it has started */
  function again(d) { clean(); task.value = d.idea; mine = { kind:true, make:true }; choose(PROJECTS[d.kind] ? d.kind : ''); ask.checked = d.ask !== false; put(wish = d.model); instead = d.id; save(); open(); }
  async function start() {
    if (busy) return; failed = null; if (kind() === 'learn' && !task.value.trim()) { noIdea = 'Write what you want to learn first.'; paint(); return task.focus(); } for (let i = 0; i < 5 && dir.value.trim() && (pause || found?.key !== key() || !i && found.state === 'down'); i++) await lookAt(null); // another look can overtake this one
    const bad = trouble(); if (bad) { seen = { name:true, dir:true }; paint(); return bad[0] ? (bad[0] === 'name' ? pname : dir).focus() : undefined; }
    busy = 'go'; paint(); const t = found.target, k = kind() || null, name = pname.value.trim(), sent = JSON.stringify([task.value, k, name, dir.value]);
    try { const { id } = await call('POST','/agents', { folder:t.label, create:makes(), task:brief(task.value.trim(), k, detail, ask.checked), kind:k, mode:form.mode.value, ...(model.value && { model:chosen() }), ...(!makes() && name && name !== last(t.label) && { name }), ...(!makes() && !form.own.checked && { copy:false }) });
      busy = false; if (sent === JSON.stringify([task.value, kind() || null, pname.value.trim(), dir.value])) { clean(); known = null; } if (box.open) box.close(); else save(); paint(); started(id); // changed meanwhile: that is a new draft
    } catch (x) { busy = false; found = null; failed = [[403, 404, 409].includes(x.status) ? 'dir' : '', x.message]; paint(); lookAt(null); if (failed[0] && box.open) dir.focus(); } }

  /* the folder window, like a file manager: one click selects, two open (one tap opens on touch) */
  const picker = $('#picker'), rows = $('#rows'), find = $('#pickQ'), RECENT = Symbol('recent'), sort = { by:'name', dir:1 }; let here = null, shown = [], picked = -1, went = 0, trail = [], ahead = []; clickAway(picker);
  const whereIs = h => h.state === 'recent' ? RECENT : h.label;
  const GLYPH = { Home:'M4 11l8-7 8 7M6 9.500V20h12V9.500M10 20v-6h4v6', Recent:'M12 4a8 8 0 1 0 0 16a8 8 0 0 0 0-16M12 8v4.500l3 2', Documents:'M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h4', Music:'M9 18V6l10-2v12M9 18a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0M19 16a2.500 2.500 0 1 1-5 0a2.500 2.500 0 0 1 5 0', Pictures:'M4 5h16v14H4zM4 16l5-5 4 4 3-3 4 4M15.500 9h.01', Videos:'M3 7h12v10H3zM15 11l6-4v10l-6-4', Downloads:'M12 4v11M7 11l5 5 5-5M5 20h14', Desktop:'M3 5h18v11H3zM9 20h6M12 16v4', Projects:'M8 7l-5 5 5 5M16 7l5 5-5 5' };
  const glyph = n => { const x = el('span','ico'); x.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${GLYPH[n] ?? 'M3 6h6l2 3h10v10H3z'}"/></svg>`; return x; };
  const TYPE = [['pic', /\.(png|jpe?g|gif|webp|svg|ico|bmp|heic|mp4|mov|mkv|webm)$/i], ['zip', /\.(zip|gz|tgz|xz|bz2|7z|rar|tar|rpm|deb|iso|jar)$/i], ['code', /\.(m?js|ts|jsx|tsx|py|sh|go|rs|java|c|cpp|h|cs|rb|php|html|css|json|ya?ml|toml|tf|sql|ino)$/i]], MARK = { pic:'M9 21l4-5 3 3 2-2 4 4M19.500 13h.01', zip:'M15 5v2M17 8v2M15 11v2M17 14v2M14.500 19h3v3h-3z', code:'M13 14l-3 3.500 3 3.500M19 14l3 3.500-3 3.500', doc:'M11 15h10M11 19h10M11 23h6' };
  const art = f => { const x = el('span','art'), k = f.label ? 'folder' : TYPE.find(([,r]) => r.test(f.name))?.[0] ?? 'doc'; x.classList.add(k); x.innerHTML = f.label ? '<svg viewBox="0 0 32 28" aria-hidden="true"><path class="behind" d="M2 12V5.500A3 3 0 0 1 5 2.500h6.500l3 3.200H27a3 3 0 0 1 3 3V12z"/><path class="front" d="M2 10h28v12.500a3 3 0 0 1-3 3H5a3 3 0 0 1-3-3z"/></svg>' : `<svg viewBox="0 0 32 32" aria-hidden="true"><path class="front" d="M7 3h12l7 7v19H7z"/><path class="fold" d="M19 3v7h7"/><path class="fold" d="${MARK[k]}"/></svg>`; return x; };
  const rtf = new Intl.RelativeTimeFormat('en', { numeric:'auto' }), when = at => { const m = (Date.now() - at)/6e4, d = Math.floor(m/1440), [n,u] = m < 60 ? [m,'minute'] : m < 1440 ? [m/60,'hour'] : d < 7 ? [d,'day'] : d < 30 ? [d/7,'week'] : d < 365 ? [d/30,'month'] : [d/365,'year'], t = m < 1 ? 'just now' : rtf.format(-Math.floor(n), u); return t[0].toUpperCase() + t.slice(1); };
  const weigh = f => { if (f.label) return f.items == null ? '' : `${f.items} item${f.items === 1 ? '' : 's'}`; let n = f.size, u = 0; while (n >= 1000 && u < 4) { n /= 1000; u++; } return `${u && n < 100 ? +n.toFixed(1) : Math.round(n)} ${['bytes','kB','MB','GB','TB'][u]}`; };
  function pick(i) { picked = i; markRow(rows, rows, i); const to = shown[i]?.label ?? (here.state === 'recent' ? '' : here.label); $('#pickOn').textContent = to; $('#pickYes').disabled = !to; }
  function drawRows(mark) { const q = find.value.trim().toLowerCase(), f = { name:x => x.name.toLowerCase(), size:x => x.items ?? x.size ?? 0, at:x => -x.at }[sort.by], order = l => { const out = l.filter(x => x.name.toLowerCase().includes(q)); return sort.by === 'name' && sort.dir > 0 || here.state === 'recent' && sort.by === 'name' ? out : out.sort((x,y) => sort.dir*(f(x) < f(y) ? -1 : f(x) > f(y) ? 1 : 0)); }; shown = order(here.folders); const files = order(here.files);
    for (const b of document.querySelectorAll('.head button')) { const on = b.dataset.by === sort.by; b.setAttribute('aria-pressed', on); b.classList.toggle('down', on && sort.dir < 0); }
    rows.replaceChildren(...[...shown, ...files].map((f,i) => { const li = el('li'), t = el('span','when',when(f.at)); li.id = 'row' + i; li.role = 'option'; li.title = f.name; t.title = new Date(f.at).toLocaleString(); li.append(art(f), el('span','name',f.name), el('span','size',weigh(f)), t); if (!f.label) { li.ariaDisabled = 'true'; return li; } li.onclick = e => e.pointerType === 'touch' ? browse(f.label) : pick(i); li.ondblclick = () => browse(f.label); return li; }));
    const none = $('.main .none'); none.hidden = rows.children.length > 0; none.textContent = q ? 'Nothing here has that name.' : here.state === 'recent' ? 'Folders you use will show up here.' : 'This folder is empty.'; rows.scrollTop = 0; pick(mark ? shown.findIndex(f => f.label === mark) : -1); }
  async function browse(to, { mark, step } = {}) { const me = ++went; let r; try { r = await call('POST','/folders', to === RECENT ? { recent:true } : { at:to, files:true }); } catch (x) { r = { why:x.message }; } if (me !== went) return; if (!r.files) { if (!here && to !== '~') return browse('~'); $('#pickOn').textContent = r.why; return; }
    if (here && !step && whereIs(here) !== whereIs(r)) { trail.push(whereIs(here)); ahead = []; } else if (step && here) { (step < 0 ? trail : ahead).pop(); (step < 0 ? ahead : trail).push(whereIs(here)); }
    if (!mark && here?.label.startsWith(r.label + '/')) mark = r.label + '/' + here.label.slice(r.label.length + 1).split('/')[0]; here = r; findOpen(false); const recent = r.state === 'recent', steps = r.label.split('/'), path = !recent && r.label[0] === '~' ? steps.map((n,i) => [i ? n : 'Home', steps.slice(0, i + 1).join('/')]) : [[r.label, whereIs(r)]];
    const button = (name, at, on, icon) => { const b = el('button'), li = el('li'); b.type = 'button'; if (icon) b.append(glyph(name)); b.append(el('span','',name)); if (on) b.setAttribute('aria-current', 'true'); b.onclick = () => browse(at); li.append(b); return li; };
    $('.crumbs ol').replaceChildren(...path.map(([n,at],i) => button(n, at, i === path.length - 1, !i))); $('.crumbs ol').scrollLeft = 1e5; const [home, ...rest] = r.places; $('.places').replaceChildren(...[home, { name:'Recent', label:RECENT }, ...rest].map(p => button(p.name, p.label, p.label === whereIs(r), true)));
    $('#pickBack').disabled = !trail.length; $('#pickFwd').disabled = !ahead.length; drawRows(mark); }
  function findOpen(on) { find.hidden = !on; find.value = ''; $('#pickFind').setAttribute('aria-expanded', on); }
  find.oninput = () => drawRows(); find.onkeydown = e => { if (e.key === 'Escape') { findOpen(false); drawRows(); rows.focus(); } else if (e.key === 'Enter') { if (shown.length) browse(shown[0].label).then(() => rows.focus()); } else if (e.key === 'ArrowDown') { rows.focus(); if (shown.length) pick(0); } else return; e.preventDefault(); e.stopPropagation(); };
  $('#pickFind').onclick = () => { findOpen(find.hidden); drawRows(); (find.hidden ? rows : find).focus(); }; $('.head').onclick = e => { const by = e.target.dataset.by; if (!by) return; sort.dir = sort.by === by ? -sort.dir : 1; sort.by = by; drawRows(shown[picked]?.label); };
  rows.onkeydown = e => { if (!here) return; const n = shown.length, step = { ArrowDown:1, ArrowUp:-1 }[e.key], up = above(here.label); if (e.key.length === 1 && e.key !== ' ' && !e.ctrlKey && !e.metaKey && !e.altKey) { findOpen(true); find.focus(); return; } if (step && n) pick(picked < 0 ? step > 0 ? 0 : n - 1 : Math.max(0, Math.min(n - 1, picked + step))); else if (e.key === 'Enter') { if (picked >= 0) browse(shown[picked].label); else $('#pickYes').click(); } else if (e.key === 'Backspace' && up) browse(up); else if (!step) return; e.preventDefault(); };
  $('#pickBack').onclick = () => browse(trail.at(-1), { step:-1 }); $('#pickFwd').onclick = () => browse(ahead.at(-1), { step:1 }); $('#pickX').onclick = $('#pickNo').onclick = () => picker.close(); $('#pickYes').onclick = () => { const to = here && $('#pickOn').textContent; if (!to) return; const path = shown[picked]?.label ?? here.label; picker.close(); if (other) return other(path); mine.dir = true; useFolder(path); };
  /* the same window for another field */
  let other = null; picker.addEventListener('close', () => { setTimeout(() => { other = null; }); }); function choosePlace(at, done) { other = done; here = null; trail = []; ahead = []; findOpen(false); rows.replaceChildren(); picker.showModal(); browse(at || '~'); }
  $('#browse').onclick = async () => { showDirs(false); here = null; trail = []; ahead = []; findOpen(false); rows.replaceChildren(); picker.showModal(); if (dir.value.trim() && found?.key !== key()) await lookAt(null); if (found?.state === 'folder' && makes()) return browse(found.label); if (found?.state === 'folder') { const up = above(found.label); return browse(up ?? found.label, { mark:up && found.label }); } const last = await call('GET','/folders').catch(() => []); browse(above(last[0]?.label ?? '') ?? '~'); };

  restore(); paint(); addEventListener('pagehide', () => { if (box.open) save(); });
  return { open, again, choosePlace, draw:dt => view.draw(dt), view };
}
