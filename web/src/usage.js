/* The usage ring in the top bar, and its card. The numbers come from the helper, which has them from Claude Code's own status line. Nothing here ever guesses one. */
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const RING = '<svg viewBox="0 0 24 24" aria-hidden="true"><circle class="track" cx="12" cy="12" r="9" pathLength="100"/><circle class="arc" cx="12" cy="12" r="9" pathLength="100"/><path class="mark" d="M12 7.800v4.600M12 15.900v.1"/><g class="stopped"><circle cx="12" cy="12" r="10.500"/><path d="M9.700 9v6M14.300 9v6"/></g></svg><span class="pct"></span>';
import { clock, date, resets } from './words.js';
const DAY = 864e5;

/* "tonight at 3:45 AM" in a sentence. small: as short as possible, with the day only when it is further away */
export const moment = (ms, small) => { const far = Math.abs(ms - Date.now()) >= DAY; return small ? far ? `${ms - Date.now() < 6*DAY ? new Date(ms).toLocaleDateString('en-US', { weekday:'short' }) : date(ms)} ${clock(ms)}` : clock(ms) : resets(ms); };
const left = ms => { const m = Math.max(1, Math.round((ms - Date.now())/6e4)), h = m/60 | 0; return h ? `${h} h${m % 60 ? ` ${m % 60} min` : ''}` : `${m} min`; };
const ago = ms => { const m = Math.max(0, Math.floor((Date.now() - ms)/6e4)); return m < 1 ? 'Updated just now' : m < 60 ? `Updated ${m} min ago` : m < 1440 ? `Updated ${m/60 | 0} h ago` : `Updated ${m/1440 | 0} d ago`; };

export function usageRing({ call, agents }) {
  const b = el('button', 'use'), card = el('section', 'glass'), top = document.querySelector('.top'); b.type = 'button'; b.id = 'use'; b.hidden = true; b.innerHTML = RING; b.setAttribute('aria-controls', 'usage'); b.setAttribute('aria-expanded', false); card.id = 'usage'; card.hidden = true; card.setAttribute('aria-label', 'Claude usage'); document.querySelector('#bell').before(b); top.after(card);
  let data = null, pinned = false, wait, next, busy = null, said = null;
  /* a number is only true until its reset, also when no news comes */
  const now = w => w && w.percent != null && w.resets > Date.now() ? w.percent : null, level = n => n == null ? 'none' : n >= 100 ? 'full' : n >= 80 ? 'high' : n >= 50 ? 'mid' : 'low';

  function part(name, w) {
    const n = now(w), box = el('section', level(n)), l = el('p', 'l'), m = el('div', 'meter'), i = el('i'); i.style.setProperty('--n', n ?? 0); m.append(i); m.setAttribute('aria-hidden', true);
    l.append(el('b', '', name), el('span', 'how', { full:'Limit reached', high:'Almost full' }[level(n)] ?? ''), el('b', 'n', n == null ? 'No data yet' : `${n}%`)); box.append(l, m, el('small', '', n != null ? `Resets ${resets(w.resets)}${w.resets - Date.now() < DAY ? `, in ${left(w.resets)}` : ''}` : w ? `Started again ${resets(w.resets)}. The new number comes with an agent’s next answer.` : '')); return box;
  }
  function paint() {
    clearTimeout(next); b.hidden = !data || data.key; if (b.hidden) return show(false);
    /* the session is what you work with now. The week only takes its place when it is almost full, or when there is no number for the session */
    const s = now(data.session), w = now(data.week), week = w != null && (s == null || w >= 80 && w > s), name = week ? 'week' : 'session', n = week ? w : s, arc = b.querySelector('.arc'); b.className = `use ${level(n)}`; arc.setAttribute('stroke-dasharray', `${n ?? 0} 100`); arc.style.visibility = n ? '' : 'hidden';
    b.querySelector('.pct').replaceChildren(...(n == null ? [el('span', 'wide', 'No data yet')] : [...(week ? [el('span', 'wide', 'Week ')] : []), String(n), el('i', '', '%'), ...(week ? [] : [el('span', 'wide', ' used')])])); b.setAttribute('aria-label', n == null ? 'Claude usage: no data yet' : `Claude usage: ${name} ${n} percent${n >= 100 ? ', limit reached' : n >= 80 ? ', almost full' : ''}`);
    if (!card.hidden) fill(); const soon = [data.session, data.week].filter(w => now(w) != null).map(w => w.resets - Date.now() + 500); next = setTimeout(paint, Math.min(3e4, ...soon));
  }
  /* why there are no numbers, and what to do. Claude Code sends them with an agent's answer, and only an agent that Koi started since it can show them passes them on */
  function why() {
    const box = el('div', 'why'), mine = agents().filter(a => a.managed), old = mine.filter(a => a.data.counts === false), rest = old.find(a => a.data.state === 'rest'), p = t => box.append(el('p', '', t)); if (said?.bad) { const e = el('p', 'err', said.bad); e.setAttribute('role', 'alert'); box.append(e); }
    if (said?.done) p(`${said.done} restarted. Send ${said.done} a message, and the numbers come with the answer.`);
    else if (!mine.length) p('The numbers come from agents you start in Koi. Start one with New, and they come with its first answer.');
    else if (old.length < mine.length) p('Send one of your agents a message. The numbers come with its answer.');
    else if (!rest && !busy) p(`${old.length > 1 ? 'Your agents' : old[0].name} started before Koi could show this. You can restart ${old.length > 1 ? 'one' : 'it'} here when it rests.`);
    else { const a = busy ?? rest, b = el('button', 'btn', busy ? 'Restarting…' : `Restart ${a.name}`); p(`${old.length > 1 ? 'Your agents' : a.name} started before Koi could show this. A restart fixes it, and the conversation stays.`); b.type = 'button'; b.ariaDisabled = !!busy; b.onclick = () => again(a); box.append(b); }
    return box;
  }
  async function again(a) { if (busy) return; busy = a; said = null; pinned = true; fill(); try { await call('POST', `/agents/${a.sid}/restart`, {}); said = { done:a.name }; } catch (e) { said = { bad:e.message }; } busy = null; if (!card.hidden) fill(); }
  function fill() { const none = !data.session && !data.week, held = card.contains(document.activeElement); card.replaceChildren(el('h2', '', 'Claude usage'), part('Session', data.session), part('Week', data.week), ...(none ? [why()] : []), ...(data.at && (now(data.session) ?? now(data.week)) != null ? [el('small', 'when', ago(data.at))] : [])); if (held) (card.querySelector('.why .btn') ?? b).focus({ preventScroll:true }); }
  function show(on) {
    clearTimeout(wait); on &&= !b.hidden; if (!on) { pinned = false; said = null; } b.setAttribute('aria-expanded', on); if (card.hidden === !on) return; card.hidden = !on; if (!on) return;
    fill(); const r = b.getBoundingClientRect(); card.style.top = `${top.getBoundingClientRect().bottom + 8}px`; card.style.left = `${Math.max(8, Math.min(innerWidth - card.offsetWidth - 16, r.left + r.width/2 - card.offsetWidth/2))}px`;
  }
  const later = (on, ms) => { clearTimeout(wait); wait = setTimeout(() => { if (on || !pinned) show(on); }, ms); }, mouse = f => e => { if (e.pointerType !== 'touch') f(); };
  b.onpointerenter = mouse(() => later(true, 120)); b.onpointerleave = card.onpointerleave = mouse(() => later(false, 200)); card.onpointerenter = () => clearTimeout(wait);
  b.onclick = () => { const was = pinned; show(!was); pinned = !was; }; b.onfocus = () => { if (b.matches(':focus-visible')) show(true); }; b.onblur = () => { if (!pinned) show(false); };
  addEventListener('keydown', e => { if (e.key === 'Escape' && !card.hidden) { e.stopImmediatePropagation(); show(false); } }, true); document.addEventListener('pointerdown', e => { if (!e.target.closest?.('#usage,#use')) show(false); }, true); addEventListener('resize', () => show(false)); document.addEventListener('visibilitychange', () => { if (!document.hidden) paint(); });

  const take = d => { data = d; paint(); };
  return { take, load:() => call('GET', '/usage').then(d => { if ('session' in d) take(d); }, () => {}), look() { if (!card.hidden && !data?.session && !data?.week) fill(); }, open() { b.focus({ preventScroll:true }); show(true); pinned = true; }, get on() { return !b.hidden; } };
}
