/* What came out of a turn, in place of its last answer: files, tests, links, and what it needs from you. */
import { markdown, copyButton } from './md.js'; import { timeOf } from './sheet.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }, many = (n, x) => `${n} ${x}${n === 1 ? '' : 's'}`, FEW = 8;
/* only changed files are something to accept. Without them it is a normal reply: its links and questions are in its text */
export const worth = r => !!r?.files?.length;
const tests = t => t.passed == null && t.failed == null ? t.ok ? 'passed' : 'failed' : [t.failed && `${t.failed} failed`, t.passed != null && `${t.passed} passed`].filter(Boolean).join(', ');
const web = u => { try { return /^https?:$/.test(new URL(u).protocol); } catch { return false; } };

function since(r) { const s = r.since; if (!s) return ''; const l = [s.files.length && many(s.files.length, 'new file'), s.again.length && `${s.again.length} changed again`, s.links.length && many(s.links.length, 'new link'), s.tests && r.tests && tests(s.tests) !== tests(r.tests) && `tests were: ${tests(s.tests)}`].filter(Boolean); return `Since the last result: ${l.join(', ') || 'no files changed'}.`; }

/* free: you said it may do everything, so there is nothing to say yes to.
   on: { accept, change, again, copy, open(name) → a function or null }. done: accepted, can: messages can be sent */
export function resultCard(r, { at, done, can, free }, on) {
  const li = el('li', 'result' + (done || free ? ' ok' : '')), head = el('header'), text = el('div', 'md'), dl = el('dl'), add = (t, ...x) => { const d = el('dd'); d.append(...x); dl.append(el('dt', '', t), d); };
  head.append(el('h3', '', 'Result')); if (at) head.append(timeOf(at)); if (done) head.append(el('span', 'good', '✓ Accepted')); head.append(copyButton(() => r.text, on.copy, 'Copy this answer')); text.append(...markdown(r.text, on.copy)); li.append(head, text);
  if (r.files?.length) { const row = f => { const d = el('div'), go = on.open(f.name), n = el(go ? 'button' : 'span', go ? 'link' : '', f.name); if (go) { n.type = 'button'; n.onclick = go; } d.append(n); if (f.added != null) d.append(el('span', 'plus', `+${f.added}`), el('span', 'minus', `−${f.removed}`)); if (r.since?.again.includes(f.name)) d.append(el('span', 'again', 'changed again')); return d; }, l = r.files.map(row), rest = l.splice(l.length > FEW + 1 ? FEW : l.length); if (rest.length) { const d = el('details'); d.append(el('summary', '', `${rest.length} more`), ...rest); l.push(d); } add(many(r.files.length, 'file'), ...l); if (r.whole === false) dl.lastChild.append(el('small', '', 'There can be more. This turn was too long to read from its start.')); }
  if (r.tests) { const s = el('span', r.tests.ok ? 'good' : 'bad', `${r.tests.ok ? '✓' : '✗'} ${tests(r.tests)}`); s.title = r.tests.command; add('Tests', s); }
  const links = (r.links ?? []).filter(web); if (links.length) add(links.length === 1 ? 'Link' : 'Links', ...links.slice(0, 12).map(u => { const d = el('div'), a = el('a', '', u); a.href = u; a.target = '_blank'; a.rel = 'noopener noreferrer'; d.append(a); return d; }));
  const facts = el('div', 'facts'); if (dl.children.length) facts.append(dl); if (r.since) facts.append(el('p', 'about', since(r))); if (facts.children.length) li.append(facts); if (r.needs) { const p = el('p', 'wants'); p.append(el('b', '', 'It needs an answer from you'), r.needs); li.append(p); }
  if (!done && !free) { const acts = el('div', 'acts'), but = (c, t, f) => { const b = el('button', c, t); b.type = 'button'; b.onclick = f; acts.append(b); }; but('btn primary accept', 'Accept', on.accept); if (can) { but('btn change', r.needs ? 'Answer or ask for changes' : 'Ask for changes', on.change); but('btn retry2', 'Try again', on.again); } li.append(acts); }
  return li;
}
