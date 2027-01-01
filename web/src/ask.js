/* A question from Claude: may I run this, may I change that, is this plan good. Everything is shown whole, or it can't get a yes here. */
import { diff } from './diff.js';
import { markdown } from './md.js';
import { about, unsent } from './reply.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; };
const HOW = [['default', 'Ask me before each change'], ['acceptEdits', 'Change files without asking']];

function changes(c) { // red and green lines, with their signs
  const box = el('div', 'diff'); box.tabIndex = 0; box.setAttribute('role', 'region'); box.setAttribute('aria-label', 'The change');
  const line = (k, t) => { const e = el('div', { '-':'cut', '+':'add', ' ':'same' }[k]); e.append(el('i', '', k), t); box.append(e); };
  if (c.text != null) for (const t of c.text.split('\n')) line('+', t); c.parts.forEach((p, i) => { if (i) box.append(el('hr')); for (const l of diff(p.before, p.after)) line(l.k, l.t); }); return box;
}

/* send(q, body) answers it. bigger() makes the panel large */
export function askCard(box, { send, terminal, copy, bigger, copyCode, goHere }) {
  let on = null, last = 0, read = new Set();
  const button = (id, cls, t, f) => { const b = el('button', cls, t); b.type = 'button'; if (id) b.id = id; b.onclick = f; return b; };
  function build(key, q, own) {
    const mine = about(key, q), acts = el('div', 'acts'), title = el('p', 't'), parts = [el('p', 'n'), title], yes = { trust:'Yes, I trust it', plan:'Start building' }[q.kind] ?? 'Yes, go ahead', no = { trust:'No, close it', plan:'Keep planning' }[q.kind] ?? 'No, stop'; let must = null; title.tabIndex = -1;
    title.textContent = q.kind !== 'terminal' ? q.text : own ? q.text && !/needs its terminal/.test(q.text) ? q.text : 'It has a question to answer in its terminal.' : 'It has a question. Answer it in the terminal where it runs.';
    if (q.about) parts.push(el('p', 'about', q.about));
    if (q.kind === 'plan') { const p = el('div', 'plan md'); p.tabIndex = 0; p.setAttribute('role', 'region'); p.setAttribute('aria-label', 'The plan'); p.append(...markdown(q.plan, copyCode)); parts.push(must = p); }
    else if (q.change) { const w = el('p', 'where', q.change.file); w.title = q.change.file; parts.push(w, must = changes(q.change)); const more = [q.change.text != null && !q.change.how && 'This is the whole new file.', q.change.parts.some(p => p.all) && 'It changes every place where this text is.', q.change.how === 'delete' && 'It deletes this part of the notebook.'].filter(Boolean); if (more.length) parts.push(el('p', 'about', more.join(' '))); }
    else if (q.questions) for (const x of q.questions) { const u = el('ul', 'could'); u.append(...x.options.map(o => { const l = el('li', '', o.label); if (o.description) l.append(el('small', '', o.description)); return l; })); parts.push(el('p', 'about said', x.question), u); }
    else if (q.detail) { const c = el('code', '', q.detail); c.tabIndex = 0; parts.push(must = c); if (q.folder && q.kind === 'permission') { const w = el('p', 'where', `In ${q.folder}`); w.title = q.folder; parts.push(w); } }
    if (q.odd?.length || q.rtl) { const p = el('p', 'odd', q.odd?.length ? `Look closely: it has hidden characters, shown as ⟦ ⟧ here (${q.odd.join(', ')}).` : 'Look closely: it has text that reads from right to left, so its order can look different from what runs.'); parts.push(p); }
    if (q.there) { parts.push(el('p', 'rule', 'Only its own window can answer this. Answer it there, or go on with it here.')); acts.append(button('goHere', 'btn primary', 'Continue in Koi', goHere)); must = null; }
    else if (q.kind === 'plan') { const f = el('fieldset', 'how'); f.append(el('legend', 'sr', 'How should it work?')); for (const [v, t] of HOW) { const l = el('label'), i = el('input'); i.type = 'radio'; i.name = 'how'; i.value = v; i.checked = v === 'default'; l.append(i, t); f.append(l); } parts.push(f); }
    if (q.there) { /* only looking */ }
    else if (q.kind === 'terminal') { if (own) acts.append(button('openTerm', 'btn primary', 'Open Terminal', terminal), button('copy', 'btn', 'Copy command', copy)); }
    else {
      const go = more => { send(q, more, () => unsent.set(mine)); }, y = button('yes', 'btn primary', yes, () => go({ yes:true, ...(q.kind === 'plan' && { mode:box.querySelector('.how input:checked').value }) }));
      acts.append(y); if (q.always) acts.append(button('always', 'btn', 'Yes, don’t ask again', () => go({ yes:true, always:true })));
      const why = el('form', 'why'), text = el('textarea'), row = el('div', 'acts'), cancel = button('', 'btn', 'Cancel', () => { why.hidden = true; acts.hidden = false; unsent.set(mine); box.querySelector('#noWhy').focus(); }), ok = el('button', 'btn primary', 'Send'); const had = unsent.get(mine); why.hidden = typeof had !== 'string'; acts.hidden = !why.hidden; if (!why.hidden) text.value = had; text.oninput = () => unsent.set(mine, text.value); ok.id = 'noSend'; text.rows = 2; text.setAttribute('aria-label', q.kind === 'plan' ? 'What should change in the plan?' : 'What should it do instead?'); text.placeholder = q.kind === 'plan' ? 'What should change?' : 'What should it do instead?';
      why.onsubmit = e => { e.preventDefault(); if (text.value.trim()) go({ yes:false, why:text.value.trim() }); else text.focus(); }; text.onkeydown = e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) { e.preventDefault(); why.requestSubmit(); } else if (e.key === 'Escape') { e.stopPropagation(); cancel.click(); } }; row.append(ok, cancel); why.append(text, row);
      const tell = () => { acts.hidden = true; why.hidden = false; text.focus(); }; if (q.kind === 'plan') acts.append(button('noWhy', 'btn', no, tell), button('bigger', 'link', 'Show it large', bigger)); else { acts.append(button('no', 'btn', no, () => go({ yes:false }))); if (q.kind === 'permission') acts.append(button('noWhy', 'link', 'No, and say why', tell)); }
      if (q.always) parts.push(el('p', 'rule', `“Don’t ask again” is only for this conversation: ${q.rules.join(', ')}`)); parts.push(el('p', 'far', `Scroll to the end to say yes.`)); parts.push(why);
    }
    const had = box.contains(document.activeElement); box.replaceChildren(...parts, acts); if (had && on) title.focus({ preventScroll:true }); // never on a button: Enter must not answer the next question
    if (must) must.onscroll = () => far(); on = { key, q, must }; last = Date.now();
  }
  function far() { const m = on.must; if (m?.clientHeight && (m.scrollHeight < m.clientHeight*3 || m.scrollTop + m.clientHeight > m.scrollHeight - 24)) read.add(on.key); state(); }
  let done = false, early = false;
  function state() { const y = box.querySelector('#yes'), f = box.querySelector('.far'), a = box.querySelector('#always'); if (!y) return; const wait = !read.has(on.key); f.hidden = !wait; y.disabled = done || early || wait; if (a) a.disabled = y.disabled; for (const b of box.querySelectorAll('#no,#noWhy,#noSend')) b.disabled = done; }
  return { hide() { box.hidden = true; }, paint(key, q, { own, from, at, of, sent }) {
    const next = on && !box.hidden && on.key !== key; box.hidden = false; if (on?.key !== key || on.q.kind !== q.kind || on.q.detail !== q.detail) { build(key, q, own); if (next) { early = true; setTimeout(() => { early = false; if (on) state(); }, 500); } } // a double click must not answer the next one
    const n = box.querySelector('.n'); n.textContent = [from && `${from} asks`, of > 1 && `Question ${at} of ${of}`].filter(Boolean).join('. '); n.hidden = !n.textContent; done = sent; far();
  } };
}
