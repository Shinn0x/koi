/* A lesson in the chat: which step you are on, and three answers for your teacher, so you don't have to type them. */
import { sheet } from './sheet.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
export const over = a => !!a.lesson?.length && a.lesson.every(s => s.done), part = a => a.lesson?.length ? a.lesson.filter(s => s.done).length / a.lesson.length : 0;
const SAY = [['I did it', 'I did it. Please check my work.'], ['Give me a hint', 'Give me a hint. Don’t show me the answer yet.'], ['Explain it again', 'Please explain it again in other words, with a new example.']];

export function lesson({ bar, helps, send, ready }) {
  let now = null; const title = el('strong'), what = el('span'), all = el('button', 'link', 'All steps'), line = el('div', 'parts'), top = el('div'); all.type = 'button'; line.setAttribute('aria-hidden', 'true'); top.append(title, what, all); bar.append(top, line);
  helps.append(...SAY.map(([name, text], i) => { const b = el('button', i ? 'btn' : 'btn primary', name); b.type = 'button'; b.onclick = () => { if (now) send(now, text); }; return b; }));
  all.onclick = () => { const l = now?.lesson; if (!l) return; const at = l.findIndex(s => !s.done), list = el('ol', 'lessonSteps'); list.append(...l.map((s, i) => { const li = el('li', s.done ? 'done' : i === at ? 'now' : '', s.title); li.append(el('small', '', s.done ? 'Done' : i === at ? 'You are here' : 'Later')); return li; })); sheet({ title:'Your lesson', parts:[list], yes:['Close'], no:null }); };
  return { paint(a, k, chat) {
    const l = a?.kind === 'learn' && !k ? a.lesson : null, at = l ? l.findIndex(s => !s.done) : -1, done = l ? over(a) : false; now = l ? a : null; bar.hidden = !l || !chat; helps.hidden = !l || done || !chat || !ready(a); if (!l) return;
    const key = JSON.stringify(l); if (bar.dataset.k === key) return; bar.dataset.k = key; title.textContent = done ? `All ${l.length} steps done` : `Step ${at + 1} of ${l.length}`; what.textContent = what.title = done ? 'Well done!' : l[at].title; line.replaceChildren(...l.map((s, i) => el('i', s.done ? 'done' : i === at ? 'now' : '')));
  } };
}
