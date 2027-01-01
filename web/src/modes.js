/* What an agent may do without asking. The same words everywhere. Plan is only for one agent, never for a whole project. */
export const MODES = {
  default:['Ask me first', 'Asks before each change. You accept the result.'],
  acceptEdits:['Change files, ask the rest', 'Changes project files by itself. Asks before most commands.', 'Change files'],
  auto:['Do it all', 'Doesn’t ask, and no Accept at the end. An automatic check stops risky steps. It can be wrong.'],
  plan:['Plan', 'Reads and writes a plan. Changes nothing until you say so.'] };
const OTHER = { bypassPermissions:'Never asks', dontAsk:'Never asks' };
export const PROJECT = ['default', 'acceptEdits', 'auto'], short = m => MODES[m]?.[2] ?? MODES[m]?.[0] ?? OTHER[m] ?? m;
/* you said it may do everything, so nothing waits for your yes */
export const free = a => a.mode === 'auto' || a.mode === 'bypassPermissions';

/* the models your account can use, as Claude Code itself lists them: { id, name, about, old, full, efforts }. Until that list is here, the short names that always work */
let list = [['opus', 'Opus'], ['sonnet', 'Sonnet'], ['haiku', 'Haiku'], ['fable', 'Fable']].map(([id, name]) => ({ id, name, about:'', old:false, efforts:[] })), own = null;
export const LEVELS = { low:'Low', medium:'Medium', high:'High', xhigh:'Extra high', max:'Max' }, split = m => { const [id, level] = (m ?? '').split('@'); return [id || null, level || null]; }; // opus@high: the model and its effort
export const models = () => list, find = m => { const [id] = split(m); return list.find(x => x.id === id || x.name === id); }, ownChoice = () => own ? `Claude’s own choice (${own})` : 'Claude’s own choice', ownName = () => own;
export const withEffort = (name, level) => level ? `${name}, ${(LEVELS[level] ?? level).toLowerCase()} effort` : name;
export const modelName = m => { const [id, level] = split(m); return id ? withEffort(find(m)?.name ?? id, level) : ownChoice(); };
/* does an agent with this model and effort have all of the choice m? */
export const isModel = (full, m, effort) => { const [id, level] = split(m), x = find(m); return !!full && !!id && (!level || level === effort) && (x?.about ? full === x.name || full.startsWith(x.name + ' ') : full.toLowerCase().startsWith(id.toLowerCase())); };
export async function loadModels(call) { const r = await call('GET', '/model'); if (Array.isArray(r.models) && r.models.length) { list = r.models; own = r.own ?? null; } return r; }
/* puts them in a list to choose from. first: what no choice means */
export function fill(select, first, have) {
  const one = (v, t) => { const o = document.createElement('option'); o.value = v; o.textContent = t; return o; }, old = document.createElement('optgroup'); old.label = 'Older models'; old.append(...list.filter(x => x.old).map(x => one(x.id, x.name)));
  select.replaceChildren(one('', first), ...list.filter(x => !x.old).map(x => one(x.id, x.name)), ...(old.childElementCount ? [old] : []), ...(have && !find(have) ? [one(have, `${have}, not offered now`)] : [])); select.value = have ?? '';
}
/* what happened to the agents that were here already, in one or two short sentences */
export function after(r, all) {
  const name = id => all.find(a => a.sid === id)?.name ?? 'One agent', some = l => l.length === 1 ? l[0] : `${l.length} agents`, later = r.later.map(name), bad = r.failed.map(x => x.name), one = l => l.length === 1;
  return [later.length && `${some(later)} ${one(later) ? 'gets' : 'get'} it when ${one(later) ? 'it is' : 'they are'} free.`, bad.length && `${some(bad)} ${one(bad) ? 'keeps' : 'keep'} what ${one(bad) ? 'it has' : 'they have'}. Change it in ${one(bad) ? 'its' : 'their'} chat.`].filter(Boolean).join(' ');
}
