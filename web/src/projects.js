/* Projects, unfinished plans and copies: what the helper says, for every window that shows them. */
export function projectStore(call) {
  let turn = 0, real = null, shown; const away = new Set(), s = { get projects() { return shown ??= real && real.filter(p => !away.has(p.id)).map(p => p.tasks.some(t => away.has(t.id)) ? { ...p, tasks:p.tasks.filter(t => !away.has(t.id)) } : p); }, drafts:[], copies:[], place:'~/Projects', usual:null, trouble:'', notes:[], made:{} }, hear = new Set(), tell = () => hear.forEach(f => f()), keep = l => { real = l; shown = undefined; };
  const put = (list, x, newer = () => true) => { const i = list.findIndex(y => y.id === x.id); return i < 0 ? [x, ...list] : newer(list[i]) ? list.map(y => y.id === x.id ? x : y) : list; }, off = (list, id) => list.filter(y => y.id !== id);
  return Object.assign(s, { on(f) { hear.add(f); }, tell,
    async load() { const me = ++turn; try { const r = await call('GET', '/projects'); if (!Array.isArray(r.projects)) throw new Error('Koi’s helper is older than this page. Update Koi.'); if (me !== turn) return; const newer = list => p => { const old = list?.find(x => x.id === p.id); return old && old.rev > p.rev ? old : p; }; keep(r.projects.map(newer(real))); // a change can be faster than this answer
      Object.assign(s, { drafts:r.drafts.map(newer(s.drafts)), copies:r.copies.map(newer(s.copies)), place:r.place, usual:r.usual ?? null, notes:r.trouble ?? [], trouble:'' }); } catch (e) { if (me !== turn) return; s.trouble = e.message; } tell(); },
    draft(d) { if (d.state === 'gone') { s.drafts = off(s.drafts, d.id); if (d.project) s.made[d.id] = d.project; } else s.drafts = put(s.drafts, d, old => !(old.rev > d.rev)); tell(); },
    copy(c) { s.copies = c.state === 'gone' ? off(s.copies, c.id) : put(s.copies, c, old => !(old.rev > c.rev)); tell(); },
    project(p) { keep(put(real ?? [], p, old => p.rev >= old.rev || p.trouble?.why !== old.trouble?.why)); tell(); },
    projectGone(id) { keep(off(real ?? [], id)); tell(); },
    /* what leaves with a removed agent is out of sight at once, and comes back with Undo */
    hide(ids) { ids.forEach(i => away.add(i)); shown = undefined; tell(); return () => { ids.forEach(i => away.delete(i)); shown = undefined; tell(); }; } });
}
