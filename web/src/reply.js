/* Answers: what you started to write, and what became of it after you sent it. Only what the helper has seen is said here. */
import { el, but } from './sheet.js';
const KEY = 'koi.answers', MOST = 30, all = () => { try { const m = JSON.parse(sessionStorage.getItem(KEY)); return m && typeof m === 'object' ? m : {}; } catch { return {}; } };
/* unfinished answers survive a reload. The key is what was asked, not its number: that changes when the helper starts again */
export const unsent = { get:k => all()[k], set(k, v) { const m = all(); delete m[k]; if (v) m[k] = v; try { sessionStorage.setItem(KEY, JSON.stringify(Object.fromEntries(Object.entries(m).slice(-MOST)))); } catch { /* private window */ } } };
export const about = (key, q) => `${q.id && key.endsWith(q.id) ? key.slice(0, -q.id.length) : key}|${q.questions ? q.questions.map(x => x.question).join('|') : `${q.tool}|${q.detail}|${q.plan ?? ''}`}`.slice(0, 600);

/* the card goes away under the mouse: a second quick click marks no words of the chat below it */
const no = e => e.preventDefault(), calm = () => { addEventListener('selectstart', no, true); setTimeout(() => removeEventListener('selectstart', no, true), 600); };
const WAIT = 10000, STAY = 5000, short = t => t.length > 70 ? t.slice(0, 69).trimEnd() + '…' : t;
export const words = (body, q) => body.answers ? Object.values(body.answers).flat().join(', ') : body.yes ? body.always ? 'Yes, don’t ask again' : q?.kind === 'trust' ? 'Yes, I trust it' : 'Yes, go ahead' : body.why ? `No. ${body.why}` : 'No';
export function replies({ call, paint, terminal }) {
  const box = document.querySelector('.after'), sent = new Map(), asked = new Map(), keyOf = (a, q) => a.sid + q.id;
  const quiet = e => { if (e.until) return; e.until = Date.now() + STAY; setTimeout(paint, STAY + 50); };
  async function send(a, q, body, clear) {
    const key = keyOf(a, q), e = sent.get(key) ?? { sid:a.sid, id:q.id, tries:0 }; if (e.state && e.state !== 'failed') return false; Object.assign(e, { q, body, clear:clear ?? e.clear, state:'sending', why:'' }); e.tries++; calm(); sent.delete(key); sent.set(key, e); paint();
    try { await call('POST', `/agents/${a.sid}/answer`, { ask:q.id, ...body }, { signal:AbortSignal.timeout(WAIT) }); e.state = 'sent'; }
    catch (x) { if (x.why === 'answered') e.state = e.tries > 1 ? 'sent' : 'there'; else Object.assign(e, { state:'failed', why:x.message }); }
    if (e.state === 'there') quiet(e); if (e.state !== 'failed') e.clear?.(); paint(); return e.state === 'sent'; }
  /* what the helper says about every answer */
  function read(a) {
    for (const [id, how] of Object.entries(a.answered ?? {})) { const key = a.sid + id; let e = sent.get(key); if (!e) { if (!['there', 'cut'].includes(how) || asked.get(a.sid) !== id) continue; sent.set(key, e = { sid:a.sid, id, tries:0 }); } if (e.state === how) continue; if (how === 'sent' && e.state === 'on') continue; e.state = how; if (how !== 'sent' && how !== 'stuck') quiet(e); }
    for (const [k, e] of sent) if (e.until && Date.now() > e.until && !a.asks?.some(q => a.sid + q.id === k)) sent.delete(k); }
  return { send, out:(a, q) => { const e = q.id && sent.get(keyOf(a, q)); return !!e && e.state !== 'failed'; },
    /* q: the question on the screen now, if there is one */
    paint(a, q) {
      if (!a) return; if (q?.id) asked.set(a.sid, q.id); read(a); const e = [...sent.values()].filter(e => e.sid === a.sid).at(-1), stuck = e?.state === 'stuck', show = e && (e.state === 'failed' ? !!q && q.id === e.id : stuck ? q?.kind === 'terminal' : !q) ? e : null, key = show ? [a.sid, e.id, e.state, e.why, e.tries].join('|') : ''; if (box.dataset.k === key) return; box.dataset.k = key; box.hidden = !show; if (!show) return box.replaceChildren(); box.className = 'after ' + e.state;
      const said = e.body && short(words(e.body, e.q)), p = (...x) => { const n = el('p'); n.append(...x); return n; }, name = a.name;
      box.replaceChildren(...({ sending:() => [p(`Sending: ${said}`)], sent:() => [p(`Sent: ${said}`)], on:() => [p(`Sent. ${name} goes on.`)], there:() => [p(e.tries ? 'It was already answered in its terminal, so yours wasn’t sent.' : 'It was answered in its terminal.')], cut:() => [p('You interrupted it, so its question is closed.')], stuck:() => [p('You answered: ', el('b', '', said))],
        failed:() => { const d = el('div', 'acts'); d.append(but('Retry', () => send(a, e.q, e.body), 'btn primary'), but('Open Terminal', terminal)); return [p(el('b', '', 'Your answer wasn’t sent. '), e.why), d]; } })[e.state]()); } };
}
