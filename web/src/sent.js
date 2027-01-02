/* What you sent: one bubble for each message, from the moment you press Enter until it stands in the conversation. This page gives each message an id and the helper knows it too, so it never shows twice, in any tab, and Retry never sends twice. */
import { timeOf } from './sheet.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }, refOf = id => id.split('.')[0];
const NOWHERE = 'Koi didn’t answer, so it may not have arrived. Retry looks first.', NEVER = 'Koi never got it.';

/* o is an agent or a sub-agent: o.log is the conversation, o.sending what the helper says is on its way, o.sent what only this page knows. m is one message: { id, t, pics:[id of a picture], state, why, stuck } */
export function outbox({ call, agents, kept, open, toast, show, paint, away, chat, edit, terminal, took }) {
  const drawn = new Map(); // pictures that this page has itself: no need to ask for them
  const owners = () => agents().flatMap(a => [[a, null], ...a.subs.map(k => [a, k])]), keyOf = (a, k) => a.sid + (k ? '/' + k.id : '');
  const save = () => { try { sessionStorage.setItem('koi.unsent', JSON.stringify(owners().map(([a, k]) => [keyOf(a, k), (k ?? a).sent]).filter(x => x[1].length))); } catch { /* private window */ } };
  let old; /* what this page didn't know the end of before a reload */
  const restore = key => ((old ??= new Map(kept('koi.unsent'))).get(key) ?? []).filter(m => typeof m?.id === 'string' && typeof m.t === 'string' && Array.isArray(m.pics)).map(m => m.state === 'failed' ? m : { ...m, state:'unsure', why:NOWHERE, asked:false });
  const inLog = (o, id) => o.log.some(e => e.id === id), waits = (o, id) => !!o.queue?.some(x => x.id === id);

  /* new facts from the helper. It knows better than this page */
  function read(o, sending = []) {
    o.sending = sending; const n = o.sent.length; o.sent = o.sent.filter(m => !inLog(o, m.id) && !waits(o, m.id) && !sending.some(x => x.id === m.id && (m.state !== 'sending' || x.state === 'sent'))); if (o.sent.length !== n) save();
  }
  /* no answer came: ask what the helper knows, before you have to decide */
  async function check() {
    for (const a of agents()) { const all = [a, ...a.subs].flatMap(o => o.sent.filter(m => m.state === 'unsure' && !m.asked).map(m => [o, m])); if (!all.length || !a.managed) continue; all.forEach(([, m]) => { m.asked = true; });
      try { const { states } = await call('POST', `/agents/${a.sid}/sent`, { ids:all.map(([, m]) => m.id) }); for (const [o, m] of all) if (states?.[m.id] === 'arrived') o.sent = o.sent.filter(x => x !== m); else if (states && !states[m.id]) Object.assign(m, { state:'failed', why:NEVER }); save(); paint(); } catch { all.forEach(([, m]) => { m.asked = false; }); } }
  }
  /* the messages that aren't in the conversation, each once */
  function waiting(o) {
    const mine = o.sent.filter(m => !inLog(o, m.id) && !waits(o, m.id)), busy = new Set(mine.filter(m => m.state === 'sending').map(m => m.id)), theirs = (o.sending ?? []).filter(x => !inLog(o, x.id) && !busy.has(x.id)).map(x => ({ id:x.id, t:x.text, pics:x.pictures, state:x.state, why:x.why, stuck:x.stuck, known:true }));
    return [...theirs, ...mine.filter(m => !theirs.some(x => x.id === m.id))].map(m => ({ k:'you', t:m.t, pics:m.pics.map(refOf), mid:m.id, m, id:'m' + m.id }));
  }
  const stamp = o => JSON.stringify([(o.sending ?? []).map(m => [m.id, m.state, m.why]), o.sent.map(m => [m.id, m.state, m.why])]);

  async function send(a, k, t, pics = [], id = crypto.randomUUID()) {
    const o = k ?? a, m = { id, t, pics:pics.map(p => p.id), state:'sending' }; if (pics.some(p => p.src)) drawn.set(id, pics.map(p => p.src)); o.sent = [...o.sent.filter(x => x.id !== id), m]; save(); chat().end(); paint();
    let ok = false; try { const r = await call('POST', `/agents/${a.sid}${k ? `/subs/${k.id}` : ''}/send`, { id, text:t, ...(pics.length && { pictures:m.pics }) }); ok = true; o.sent = o.sent.filter(x => x !== m); o.sending = (o.sending ?? []).filter(x => x.id !== id);
      if (r.queued) { if (!waits(a, id)) a.queue = [...a.queue, { n:r.n, id, text:t, pictures:pics.length }]; } else if (r.state !== 'arrived' && !inLog(o, id)) o.sending = [...o.sending, { id, text:t, pictures:m.pics, state:r.state ?? 'sent', why:'' }];
    } catch (x) { const lost = !x.status || x.status === 503; Object.assign(m, lost ? { state:'unsure', why:NOWHERE } : { state:'failed', why:x.message, stuck:x.why }); if (lost) setTimeout(check, 1500); if (away(a, k)) toast(`Your message to ${a.name} ${lost ? 'may not have arrived' : 'wasn’t sent'}.`, 'Show', () => show(a, k)); }
    save(); paint(); return ok;
  }
  /* takes a message out of the chat, back into your hands */
  async function drop(a, o, m) { if (m.known) { try { await call('POST', `/agents/${a.sid}/sent/${m.id}/remove`); } catch (e) { toast(e.message); return false; } } o.sent = o.sent.filter(x => x.id !== m.id); o.sending = (o.sending ?? []).filter(x => x.id !== m.id); save(); return true; }

  const urlOf = (a, ref) => `/api/agents/${a.sid}/pictures/${ref}`;
  function shots(a, e) {
    const box = el('div', 'shots'), n = e.pics.length; e.pics.forEach((ref, i) => { const b = el('button', 'shot'), im = el('img'), name = n > 1 ? `Picture ${i + 1} of ${n}` : 'Picture'; b.type = 'button'; im.alt = `${name} in your message`; im.loading = 'lazy'; b.setAttribute('aria-label', `${name} in your message. Open it large`); b.append(im);
      im.onerror = () => { const had = document.activeElement === b, x = el('span', 'shot off'); x.innerHTML = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M4 5h16v14H4zM4 16l5-5 4 4M4 4l16 16"/></svg>'; x.append('Image not available'); if (had) { x.tabIndex = -1; b.replaceWith(x); x.focus({ preventScroll:true }); } else b.replaceWith(x); }; b.onclick = () => open({ name, meta:'From your message', kind:'image', href:urlOf(a, ref) }); im.src = drawn.get(e.mid)?.[i] ?? urlOf(a, ref); box.append(b); }); return box;
  }
  const give = (a, m) => m.pics.map((id, i) => ({ id, name:'Picture', src:drawn.get(m.id)?.[i] ?? urlOf(a, refOf(id)) }));
  /* a bubble. a, k: whose conversation it is in */
  function bubble(e, a, k) {
    const li = el('li', 'you'), m = e.m, o = k ?? a; if (e.pics?.length) li.append(shots(a, e)); if (e.t) li.append(el('span', 'words', e.t)); if (!m) { if (e.at) li.append(timeOf(e.at)); return li; }
    if (m.state === 'sending' || m.state === 'sent') { li.append(el('small', 'note', m.state === 'sending' ? 'Sending…' : `Sent${m.why ? `. ${m.why}` : ''}`)); return li; }
    li.classList.add('bad'); if (m.state === 'unsure') li.classList.add('maybe'); const row = el('div', 'acts'), but = (t, c, f) => { const b = el('button', 'btn ' + c, t); b.type = 'button'; b.onclick = f; row.append(b); return b; }; li.append(el('small', 'note', `${m.state === 'failed' ? 'Failed' : 'Not sure'}. ${m.why}`), row);
    but(m.known && m.state === 'unsure' ? 'Send again' : 'Retry', 'retry', () => { send(a, k, m.t, give(a, m), m.id); edit(null); }); but('Edit', 'edit', async e => { e.currentTarget.disabled = true; if (await drop(a, o, m)) edit(a, m.t, give(a, m)); paint(); });
    if (m.stuck === 'terminal' || m.known && m.state === 'unsure') but('Open Terminal', '', terminal); if (m.stuck === 'draft') but('Take it back', '', () => call('POST', `/agents/${a.sid}/interrupt`).then(r => took(a, r), x => toast(x.message))); return li;
  }
  return { send, read, restore, check, waiting, stamp, bubble, give:(a, ids) => give(a, { id:null, pics:ids }) };
}
