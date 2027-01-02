/* Older messages. The helper sends the newest lines of a chat by itself, and the ones before them when you scroll up to the top.
   o is an agent or a sub-agent: o.live is what the helper sends, o.older what the page has read or kept before that, o.top where it goes on reading back. */
import { call } from './api.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x) e.textContent = x; return e; }, KEEP = 1500;

/* new lines from the helper. What drops out of its list stays here, so the chat has no gap. reading: you are looking at older ones now */
export function take(o, d, clean, reading) {
  const was = o.live ?? [], now = d.log.map(clean), i = now[0]?.n === undefined ? -1 : was.findIndex(e => e.n === now[0].n);
  if (i < 0 && was.length) { o.older = []; o.top = undefined; o.olderWrong = ''; }  // another conversation, or the page was away for too long
  else if (i > 0) { if (!o.older?.length) { o.older = []; o.top = o.before ?? null; } o.older.push(...was.slice(0, i)); }
  if (o.older?.length > KEEP && !reading) { o.older = []; o.top = undefined; }
  o.live = now; o.before = d.before ?? null; o.log = o.older?.length ? [...o.older, ...now] : now;
}
const next = o => o.older?.length ? o.top : o.before ?? null;

/* clean: what happens to each line first. box: what scrolls. line: the place above the chat. open(): [the chat you look at, its address]. show(): draw it again, with more above */
export function older({ box, line, open, show, clean }) {
  async function load() {
    const [o, path] = open() ?? []; if (!o || o.olderOn || next(o) == null) return; o.olderOn = true; o.olderWrong = ''; paint();
    const at = next(o); let again = false;
    try {
      const r = await call('GET', `${path[0]}/earlier?at=${at}${path[1] ? `&sub=${encodeURIComponent(path[1])}` : ''}`);
      if (next(o) === at) { const have = new Set(o.log.map(e => e.n)); const come = r.lines.filter(e => !have.has(e.n)).map(clean); again = !come.length && r.before != null; o.older = [...come, ...(o.older ?? [])]; if (o.older.length) o.top = r.before; else o.before = r.before; o.log = [...o.older, ...o.live]; o.rev = (o.rev || 0) + 1; o.above = true; }
    } catch (e) { o.olderWrong = e.message; }
    o.olderOn = false; if (open()?.[0] === o) { show(o); paint(); if (again) return load(); }
  }
  function paint() {
    const o = open()?.[0], more = o && next(o) != null, key = !o ? '' : o.olderOn ? 'on' : o.olderWrong ? 'bad' + o.olderWrong : more ? 'more' : o.older?.length ? 'end' : ''; line.hidden = !key; if (line.dataset.k === key) return; line.dataset.k = key;
    const had = line.contains(document.activeElement), b = t => { const x = el('button', 'btn', t); x.type = 'button'; x.onclick = load; return x; };
    line.replaceChildren(...(key === 'on' ? [el('span', '', 'Loading older messages…')] : key === 'more' ? [b('Show older messages')] : key === 'end' ? [el('span', '', 'This is the start of this chat.')] : key ? [el('span', '', o.olderWrong), b('Try again')] : []));
    if (had) box.focus({ preventScroll:true });
  }
  let last = 0;
  box.addEventListener('scroll', () => { const y = box.scrollTop, up = y < last; last = y; const o = open()?.[0]; if (up && y < 400 && o && !o.olderWrong) load(); }, { passive:true });
  return { load, paint, more:o => next(o) != null };
}
