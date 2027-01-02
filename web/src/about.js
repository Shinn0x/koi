/* The About tab: what this agent was asked, how it goes, who is on the project, and where it all is. Only what Koi really knows. */
import { el } from './sheet.js'; import { count, lastStep, long, first } from './words.js'; import { has, doneOf } from './places.js'; import { MODES, short } from './modes.js';
const DONE = { done:'finished', failed:'failed', stopped:'stopped' };

/* on: { place(a) its project, dot(a), line(a), open(a, sub), tasks(key), sub(k) 'work' or how it ended } */
export function aboutTab(box, on) {
  let was = '';
  const row = (name, value, small, go) => { const d = el(go ? 'button' : 'div', 'fact'), v = el('span', go ? 'v' : 'v copyable', value); if (go) { d.type = 'button'; d.onclick = go; } if (small) v.append(el('small', '', small)); d.append(el('span', 'n', name), v); return d; };
  const who = (dot, name, what, go) => { const d = el(go ? 'button' : 'div', 'who'), i = el('i', dot); if (go) { d.type = 'button'; d.onclick = go; } d.append(i, el('strong', '', name), el('span', '', what)); return d; };
  const part = (title, ...x) => { const s = el('section'); s.append(el('h3', '', title), ...x); return s; };
  const ended = k => k.s !== 'rest' ? k.s : k.end === 'failed' ? 'failed' : k.end === 'stopped' || k.stopped ? 'stopped' : 'done';
  return { forget() { was = ''; }, paint(a) {
    const g = on.place(a), team = g?.agents.length ? [a, ...g.agents.filter(x => x !== a)] : [a], subs = team.reduce((n, x) => n + x.subs.length, 0), asked = a.data.asked || a.log.find(e => e.k === 'you')?.t, now = Date.now(), ts = has(g) ? g.project.tasks : [], look = ts.filter(t => t.col === 'review').length;
    const state = { work:'Working for', need:'Waiting for you for', rest:'Resting for' }[a.testing ? '' : a.state], folder = a.data.project || (g?.label && g.folder === a.folder ? g.label : a.folder), many = [count(team.length, 'agent'), subs && count(subs, 'sub-agent')].filter(Boolean).join(', ');
    const facts = [['Doing', a.testing ? `Testing, for ${long(now - a.testing)}` : a.s === 'work' ? a.doing : a.s === 'need' ? 'Waiting for your answer' : a.state === 'unknown' ? 'Starting' : a.asleep ? on.line(a) : 'Nothing right now'], state && [state.replace(/ for$/, ''), long(now - a.since), a.s === 'work' ? first(lastStep(a)) : ''], a.task && ['Its task', a.task.title], ts.length && ['Tasks', `${doneOf(g.project)} of ${ts.length} done`, look ? `${look} to look at` : '', 'tasks'], a.files.length && ['Results', String(a.files.length), '', 'files'], a.managed && (a.modeNext || a.mode) && ['Without asking', MODES[a.modeNext ?? a.mode]?.[0] ?? short(a.mode), a.modeNext ? 'As soon as it can' : '', 'how']].filter(Boolean);
    const people = team.flatMap(x => [[on.dot(x), x.name, x === a ? 'this agent' : ['same project', x.subs.length && count(x.subs.length, 'sub-agent')].filter(Boolean).join(', '), x === a ? null : x], ...(x === a ? a.subs.map(k => ['dot ' + (ended(k) === 'done' ? 'gone' : ended(k) === 'work' || ended(k) === 'need' ? ended(k) : 'gone'), k.name, `sub-agent${DONE[ended(k)] ? ', ' + DONE[ended(k)] : ''}`, a, k]) : [])]);
    const where = [['Project', g?.name ?? a.name], ['Folder', folder], a.copy && ['Its own copy', a.copy.name], a.data.branch && ['Git branch', a.data.branch]].filter(Boolean);
    const key = JSON.stringify([a.sid, asked, facts, people.map(p => p.slice(0, 3)), where]); if (key === was) return; const same = was && JSON.parse(was)[0] === a.sid, at = [...box.querySelectorAll('button')].indexOf(document.activeElement), y = box.scrollTop; was = key;
    box.replaceChildren(...(asked ? [part('What it was asked', el('p', 'asked copyable', asked))] : []), part('Now', ...facts.map(([n, v, s, go]) => row(n, v, s, go && (go === 'how' ? e => on.how(e.currentTarget) : go === 'files' ? () => on.files() : () => on.tasks(g.key))))), part(many, ...people.map(([d, n, w, x, k]) => who(d, n, w, x && (() => on.open(x, k))))), part('Where', ...where.map(x => row(...x))));
    box.scrollTop = same ? y : 0; if (at >= 0) box.querySelectorAll('button')[at]?.focus({ preventScroll:true }); } };
}
