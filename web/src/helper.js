/* Adding a sub-agent: a small window of its own, and a line in the panel until the sub-agent is there. */
import { el, sheet } from './sheet.js';
const TYPES = [['', 'Let Claude choose', 'The best one for your task'], ['Explore', 'Look around', 'Finds things, changes nothing'], ['Plan', 'Make a plan', 'Thinks first, changes nothing'], ['general-purpose', 'Do the work', 'Can change files too']], LATE = 9e4;
export const HEARD = { same:() => 'It got exactly your words', more:n => `${n} added something to your words`, changed:n => `${n} changed your words` };

/* a: its main agent. task: to start with. go(body) asks for it, and throws when that fails */
export function askSub({ a, task, face, go, after }) {
  const who = el('div', 'subWho'), im = new Image(), kinds = el('fieldset', 'subTypes'), n = a.name; im.src = face; im.alt = ''; who.append(im, el('p', '', `${n} starts it, and gets the result back.${a.s === 'work' ? ' You don’t have to wait until it has finished its own work.' : ''}`)); kinds.append(el('legend', '', 'What kind of helper?'));
  TYPES.forEach(([id, name, about], i) => { const l = el('label'), r = el('input'), t = el('span'); r.type = 'radio'; r.name = 'subType'; r.value = id; r.checked = !i; t.append(el('b', '', name), el('small', '', about)); l.append(r, t); kinds.append(l); });
  sheet({ title:'Add a sub-agent', parts:[who], fields:[{ name:'task', label:'What should it do?', rows:4, value:task, placeholder:'Check the login page for bugs, and tell me what you find', need:'Write what it should do first.', tip:'It gets exactly your words, so say everything it needs to know.' }], more:[kinds], draft:task ? null : `koi.sub.${a.sid}`,
    yes:['Add sub-agent', async v => { const type = kinds.querySelector(':checked').value || null; await go({ task:v.task, type }); (a.soon ??= []).push({ task:v.task, at:Date.now(), had:new Set(a.subs.map(k => k.id)) }); after(); }] });
}

/* which of the ones you asked for are there now: gives the sub-agents that are new since then */
export function arrived(a) {
  const here = []; a.soon = (a.soon ?? []).filter(s => { const k = a.subs.find(k => !s.had.has(k.id) && k.asked === s.task) ?? a.subs.find(k => !s.had.has(k.id) && !k.asked && !a.soon.some(x => x !== s && !x.had.has(k.id))); if (!k) return true; for (const x of a.soon) x.had.add(k.id); here.push(k); return false; }); return here;
}

/* the line in the panel for each one that is still on its way */
export function soon(box, a, redraw) {
  const l = a.soon ?? [], late = s => a.s === 'rest' && Date.now() - s.at > LATE, key = JSON.stringify([a.sid, a.name, l.map(s => [s.at, late(s)])]); box.hidden = !l.length; if (box.dataset.k === key) return; box.dataset.k = key;
  box.replaceChildren(...l.map(s => { const li = el('li'), t = el('span'); t.append(el('b', '', late(s) ? 'It hasn’t started yet' : 'Starting'), el('span', '', late(s) ? `Look in the chat for what ${a.name} says about it.` : s.task)); li.append(el('i', `dot ${late(s) ? 'stop' : 'work'}`), t); if (late(s)) { const x = el('button', 'link', 'OK'); x.type = 'button'; x.onclick = () => { a.soon = a.soon.filter(y => y !== s); redraw(); }; li.append(x); } else setTimeout(redraw, Math.max(1000, s.at + LATE + 500 - Date.now())); return li; }));
}
