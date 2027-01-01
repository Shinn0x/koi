/* The agents' own copies of a project: who works in which, what is still in there, and removing one that isn't needed any more. */
import { el, but, sheet } from './sheet.js';
import { checks } from './change.js';

/* open(id) shows an agent. started(id) is called when a closed one was opened again */
export async function copiesWindow({ call, toast, open, started }, project) {
  const path = (...x) => `/projects/${project}/${x.join('/')}`; let got; try { got = await call('GET', path('copies')); } catch (e) { return toast(e.message); }
  const body = el('div', 'copies'), many = (n, one) => `${n.toLocaleString('en')} ${one}${n === 1 ? '' : 's'}`;
  const about = c => [c.gone ? 'Only its branch is left' : c.dirty === null ? 'Koi can’t tell what is open here' : c.dirty ? `${many(c.dirty, 'file')} not committed` : '', c.merged === 'no' ? 'Not merged yet' : c.merged === 'undone' ? 'You undid the merge' : c.dirty ? '' : 'Nothing left to merge'].filter(Boolean).join('. ');
  function row(c) {
    const li = el('li'), words = el('div'), acts = el('div', 'acts'); words.append(el('strong', '', c.name || c.copy), el('span', 'state', c.agent ? c.running ? 'Its agent is open' : 'Its agent is closed' : 'Its agent is closed'), el('small', '', about(c)), el('code', '', c.branch ?? c.path)); li.append(words, acts);
    if (c.agent) acts.append(but('Open', () => { win.close(); open(c.agent); })); else if (c.sid && !c.gone) acts.append(but('Go on', async e => { e.target.disabled = true; try { const { id } = await call('POST', '/agents', { resume:c.sid }); win.close(); started(id); } catch (x) { e.target.disabled = false; toast(x.message); } }));
    if (!c.running) acts.append(but('Remove…', () => remove(c))); return li;
  }
  function draw() {
    const out = []; if (got.copies.length) { const l = el('ul'); l.append(...got.copies.map(row)); out.push(l); } else out.push(el('p', 'none', 'No agent has its own copy here yet. A new agent gets one when the project uses Git and has a first commit.'));
    if (got.private.length || got.include) { const w = el('label', 'giveKeys'), i = el('input'), x = el('span'); i.type = 'checkbox'; i.checked = got.include; x.append(el('strong', '', 'Give new copies the private files'), el('small', '', `${got.private.slice(0, 5).join(', ') || 'Files that Git ignores'}. Many apps need them to start, but then the copy holds your keys too.`)); w.append(i, x); i.onchange = async () => { i.disabled = true; try { await call('POST', path('include'), { on:i.checked }); got.include = i.checked; } catch (e) { i.checked = !i.checked; toast(e.message); } i.disabled = false; }; out.push(w); }
    body.replaceChildren(...out);
  }
  async function again() { try { got = await call('GET', path('copies')); draw(); } catch (e) { toast(e.message); } }
  async function remove(c, fresh, told) {
    let l = fresh; if (!l) try { l = await call('POST', path('copies', c.copy, 'look'), {}); } catch (e) { return toast(e.message); }
    const f = l.facts, some = f.ignored.slice(0, 6).join(', '), rest = Math.max(0, f.ignored.length - 6) + (f.more ?? 0);
    const box = sheet({ title:`Remove the copy of ${c.name || c.copy}?`, parts:[...(told ? [el('p', 'note warn', told)] : []), ...(l.stop ? [el('p', 'note warn', l.stop)] : [checks([[true, 'Its work is merged, so nothing of it gets lost'], [true, 'The conversation stays under Continue a session'], ...(f.ignored.length ? [[false, `These files are only in the copy and go away: ${some}${rest > 0 ? ` and ${rest} more` : ''}`, 'Git ignores them, so they aren’t saved anywhere else.']] : [])])])],
      yes:l.stop ? ['OK'] : ['Remove', async () => { try { await call('POST', path('copies', c.copy, 'go'), { seen:l.seen }); toast('The copy is removed.'); again(); } catch (e) { if (e.why !== 'changed' || !e.facts) throw e; setTimeout(() => remove(c, e, 'Something changed while you were looking, so nothing was removed.')); } }], no:l.stop ? null : undefined }); return box;
  }
  draw(); const win = sheet({ title:'Agents’ copies', text:'Each agent works in its own copy of the project, so nobody gets in the way of anybody. Your folder changes only when you merge.', parts:[body], yes:['Done'], no:null, wide:true }); return win;
}
