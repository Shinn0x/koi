/* Every project, with the agents that work on it: first the ones with saved tasks, then folders where your agents work, then folders you can only watch. */
import { count } from './words.js';
export const base = f => String(f).split(/[\\/]/).filter(Boolean).pop() ?? f;
export const doneOf = p => p.tasks.filter(t => t.col === 'done').length;
/* whether a task is, was or will be done by this agent */
export const isBy = (a, w) => !!w && (w.id === a.sid || !!a.conversation && w.sid === a.conversation);
/* whether an agent has a task besides these, in any project */
export const hasMore = (projects, a, but) => (projects ?? []).some(p => p.tasks.some(t => !but.includes(t.id) && (isBy(a, t.agent) || isBy(a, t.wait))));
/* not finished: it works, asks, starts, or sleeps until a usage limit is over */
export const still = a => a.state !== 'rest' || !!a.asleep?.wakes;
/* a project has tasks to show when some are saved, or when Koi has to say what is wrong with them */
export const has = g => !!g?.project && (g.project.tasks.length > 0 || !!g.project.trouble);
export function places(projects, agents) {
  const open = (projects ?? []).filter(p => !p.archived), all = open.map(p => ({ key:p.id, name:p.name, folder:p.folder, label:p.label, project:p, agents:[] })), more = new Map(), plans = [];
  for (const a of agents) { if (a.draft) { plans.push(a); continue; } const own = all.find(x => x.key === a.task?.project) ?? all.find(x => x.folder && x.folder === a.folder); if (own) { own.agents.push(a); continue; } if (!more.has(a.folder)) more.set(a.folder, { key:a.folder, name:base(a.folder), folder:a.folder, label:a.folder, project:null, agents:[] }); more.get(a.folder).agents.push(a); }
  for (const x of more.values()) x.watch = x.agents.every(a => !a.managed);
  for (const x of [...all, ...more.values()]) x.says = x.project?.tasks.length ? `${doneOf(x.project)} of ${count(x.project.tasks.length, 'task')} done` : x.watch ? 'Watch only' : 'No tasks';
  const rest = [...more.values()]; return [...all, ...rest.filter(x => !x.watch), ...rest.filter(x => x.watch), ...(plans.length ? [{ key:'plans', name:plans.length > 1 ? 'New plans' : 'New plan', folder:null, label:null, project:null, agents:plans, plans:true, says:'Not a project yet' }] : [])];
}
