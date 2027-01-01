/* The small menu of an island you clicked: what you can do right here. It moves with the island. */
import { el, but } from './sheet.js'; import { count } from './words.js';
const svg = d => { const s = el('span'); s.innerHTML = `<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`; return s.firstChild; };
const PIC = { say:'M4 5h16v11H10l-4.500 3.500V16H4z', tasks:'M4 6l1.500 1.500L8 5M4 12l1.500 1.500L8 11M4 18l1.500 1.500L8 17M11.500 6.500H20M11.500 12.500H20M11.500 18.500H20', files:'M6 3h8l4 4v14H6zM14 3v4h4', stop:'M7.500 7.500h9v9h-9z' };
export function islandMenu({ say, tasks, results, stop, noTasks }) {
  const box = document.querySelector('#isle'); let was = '', on = null, size = [0, 0];
  const b = (pic, t, f, c = 'btn') => { const x = but('', () => f(on), c); x.append(svg(PIC[pic]), t); return x; };
  return { get size() { return size; },
    paint(a) { on = a; const busy = a && a.managed && ['work', 'need'].includes(a.state), key = a ? [a.sid, a.name, a.managed, busy, a.files.length, noTasks(a)].join('|') : ''; if (key === was) return; was = key; box.hidden = !a; if (!a) return box.replaceChildren(); box.setAttribute('aria-label', a.name);
      box.replaceChildren(b('say', a.managed ? 'Message' : 'Watch', say, 'btn primary'), ...(noTasks(a) ? [] : [b('tasks', 'Tasks', tasks)]), ...(a.files.length ? [b('files', count(a.files.length, 'result'), results)] : []), ...(busy ? [b('stop', 'Stop', stop)] : [])); size = [box.offsetWidth, box.offsetHeight]; },
    put(x, y) { box.style.transform = `translate(${Math.round(x)}px,${Math.round(y)}px)`; } };
}
