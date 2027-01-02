/* An agent that a usage limit stopped: its words everywhere, and its card at the top of the chat. Claude Code waits and goes on by itself. Koi only shows it and asks for it. */
import { moment } from './usage.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const MOON = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M19.500 14.500A8.500 8.500 0 1 1 10 4a7 7 0 0 0 9.500 10.500z"/></svg>', AT = 'Wake up at reset';

export const dot = a => 'dot ' + (a.asleep ? 'nap' : a.testing && a.s === 'work' ? 'test' : a.s);
/* its status, or '' when it isn't asleep */
export const word = a => { const n = a.asleep; return !n ? '' : !n.wakes ? 'Limit reached' : n.until ? `Asleep until ${moment(n.until, true)}` : 'Asleep until the limit resets'; };
export const low = a => word(a).replace(/^./, c => c.toLowerCase());
const at = n => moment(n.until), resets = n => n.until ? `It resets ${at(n)}.` : 'Claude Code didn’t say when it resets.', limit = n => n.name === 'usage' ? 'usage limit' : `${n.name} limit`, big = t => t[0].toUpperCase() + t.slice(1);
export const about = a => a.asleep.wakes ? `The ${limit(a.asleep)} is reached. It goes on by itself.` : `It won’t go on by itself. ${resets(a.asleep)}`;

export function sleepCard({ call, toast, after }) {
  const box = el('div', 'napBox'); box.hidden = true; document.querySelector('.cards').prepend(box); const asking = new Set();
  /* what: wake, stay or go. The helper presses Claude Code's own keys and looks whether it worked */
  async function ask(a, what) { if (asking.has(a.sid)) return; asking.add(a.sid); after(a); try { await call('POST', `/agents/${a.sid}/limit/${what}`); } catch (e) { toast(e.message); } asking.delete(a.sid); after(a); }

  function words(a) {
    const n = a.asleep; if (!n) return a.ask?.kind === 'limit' && { need:true, title:a.ask.text, text:'Your computer was asleep at the reset, so Claude Code waits for you.', b:['Continue', 'go', true] };
    if (!a.managed) return { title:`${big(limit(n))} reached`, text:`${resets(n)} It was started outside Koi. Look in its own window whether it goes on by itself.` };
    if (n.wakes) return { title:word(a), text:`The ${limit(n)} is reached. It goes on by itself after the reset. ${n.until - Date.now() > 864e5 ? 'Leave this agent open and your computer on.' : 'Messages you write now wait until then.'}`, b:['Don’t continue', 'stay'] };
    if (n.why === 'you') return { title:'It won’t continue by itself', text:`The ${limit(n)} ${n.until ? `resets ${at(n)}` : 'resets later'}. After that, write to it when you want to go on.`, b:[AT, 'wake'] };
    return { title:`${big(limit(n))} reached`, text:`${resets(n)} ${{ far:'That is more than a day away, so it won’t start again by itself.', again:'It hit the limit again and again, so Claude Code stopped going on by itself.' }[n.why] ?? 'Claude Code doesn’t go on by itself here. You can still wake it up this one time.'}`, b:[AT, 'wake', n.why === 'far'] };
  }
  function paint(a) {
    const w = a && words(a), key = JSON.stringify([a?.sid, w, asking.has(a?.sid)]); if (box.dataset.k === key) return; const had = box.contains(document.activeElement), same = box.dataset.sid === a?.sid; box.dataset.k = key; box.dataset.sid = a?.sid ?? ''; box.hidden = !w; box.className = 'napBox ' + (w?.need ? 'ask' : 'nap'); if (!w) { box.replaceChildren(); if (had && same) document.querySelector('#msg').focus({ preventScroll:true }); return; }
    const acts = el('div', 'acts'), title = el(w.need ? 'p' : 'h3', w.need ? 't' : '', w.title); title.tabIndex = -1; box.innerHTML = w.need ? '' : MOON; box.append(title, el('p', w.need ? 'about' : '', w.text));
    if (w.b) { const [t, what, main] = w.b, wait = asking.has(a.sid), b = el('button', 'btn' + (main ? ' primary' : ''), wait ? 'One moment…' : t); b.type = 'button'; b.onclick = () => ask(a, what); if (wait) b.setAttribute('aria-disabled', true); acts.append(b); box.append(acts); if (had && same) (wait ? b : title).focus({ preventScroll:true }); } // never on a new button: a second Enter must not undo the first
  }
  return { paint, ask };
}
