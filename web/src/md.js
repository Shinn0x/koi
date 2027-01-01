/* Markdown, as agents write it. blocks() and inline() read it into a small tree, markdown() draws the tree with text nodes only.
   HTML inside a message stays visible text, and only web and mail addresses become links. */
const FENCE = /^ {0,3}(`{3,}|~{3,})\s*([^`\s]*)[^`]*$/, HEAD = /^ {0,3}(#{1,6})\s+(.*)$/, RULE = /^ {0,3}([-*_])(?: *\1){2,} *$/, ITEM = /^( *)([-*+]|\d{1,9}[.)])(?: +(.*)|)$/, QUOTE = /^ {0,3}> ?/, BAR = /^ *\|?(?: *:?-+:? *\|)* *:?-+:? *\|? *$/, DEEP = 8;

const cut = line => { // cells of a table row. A pipe in `code` or after \ is no border
  const out = ['']; let code = false; for (let i = 0; i < line.length; i++) { const c = line[i]; if (c === '\\' && line[i+1] === '|') { out[out.length-1] += '|'; i++; } else if (c === '|' && !code) out.push(''); else { if (c === '`') code = !code && line.indexOf('`', i + 1) > 0; out[out.length-1] += c; } }
  if (!out[0].trim()) out.shift(); if (out.length && !out.at(-1).trim()) out.pop(); return out.map(x => x.trim()); };
const isTable = (a, b) => a?.includes('|') && b?.includes('-') && b.includes('|') && BAR.test(b) && cut(a).length === cut(b).length;
const starts = l => FENCE.test(l) || HEAD.test(l) || RULE.test(l) || QUOTE.test(l) || (m => m && m[3] && (!/\d/.test(m[2]) || parseInt(m[2]) === 1))(ITEM.exec(l));

export function blocks(text, deep = 0) {
  const L = text.replace(/\r\n?/g, '\n').replace(/\t/g, '    ').split('\n'), out = []; let i = 0, m;
  if (deep > DEEP) return [{ t:'p', in:[text] }];
  while (i < L.length) { const l = L[i];
    if (!l.trim()) { i++; continue; }
    if (m = FENCE.exec(l)) { const mark = m[1], gap = /^ */.exec(l)[0].length, body = []; i++; while (i < L.length && !(L[i].trim().startsWith(mark) && !L[i].trim().replaceAll(mark[0], ''))) body.push(L[i++].replace(new RegExp(`^ {0,${gap}}`), '')); i++; const code = body.join('\n').replace(/\s+$/, ''); if (code) out.push({ t:'code', lang:m[2], text:code }); continue; }
    if (m = HEAD.exec(l)) { out.push({ t:'h', n:m[1].length, in:inline(m[2].replace(/\s+#+\s*$/, '').trim()) }); i++; continue; }
    if (RULE.test(l)) { out.push({ t:'hr' }); i++; continue; }
    if (QUOTE.test(l)) { const body = []; while (i < L.length && QUOTE.test(L[i])) body.push(L[i++].replace(QUOTE, '')); out.push({ t:'quote', kids:blocks(body.join('\n'), deep + 1) }); continue; }
    if (isTable(l, L[i+1])) { const head = cut(l), side = cut(L[i+1]).map(c => c.endsWith(':') ? c[0] === ':' ? 'center' : 'right' : c[0] === ':' ? 'left' : ''), rows = []; i += 2; while (i < L.length && L[i].includes('|') && L[i].trim()) { const c = cut(L[i++]); rows.push(head.map((_, n) => inline(c[n] ?? ''))); } out.push({ t:'table', side, head:head.map(c => inline(c)), rows }); continue; }
    if (m = ITEM.exec(l)) { const kind = m[2].at(-1), at = m[1].length, list = { t:'list', ...(/\d/.test(m[2]) ? { from:parseInt(m[2]) } : {}), items:[] };
      while (i < L.length && (m = ITEM.exec(L[i])) && m[1].length <= at + 1 && m[2].at(-1) === kind && !RULE.test(L[i])) { const inner = m[1].length, body = [m[3] ?? ''], pad = new RegExp(`^ {0,${inner + m[2].length + 1}}`); let blank = false; i++;
        while (i < L.length) { const x = L[i]; if (!x.trim()) { blank = true; body.push(''); i++; continue; } const gap = /^ */.exec(x)[0].length; if (gap <= inner && (blank || starts(x) || ITEM.test(x))) break; if (gap === inner + 1 && ITEM.test(x) && !/\d/.test(m[2]) && at === inner) break; body.push(x.replace(pad, '')); blank = false; i++; }
        const box = /^\[([ xX])\] +/.exec(body[0]); if (box) body[0] = body[0].slice(box[0].length); list.items.push({ ...(box ? { done:box[1] !== ' ' } : {}), kids:blocks(body.join('\n'), deep + 1) }); }
      out.push(list); continue; }
    const body = [l.trim()]; i++; while (i < L.length && L[i].trim() && !starts(L[i]) && !isTable(L[i], L[i+1])) body.push(L[i++].trim()); out.push({ t:'p', in:inline(body.join('\n')) }); }
  return out;
}

const safe = u => { try { return /^(https?|mailto):/i.test(u) && !/[\s\x00-\x1f]/.test(u) && new URL(u) ? u : null; } catch { return null; } }, word = c => !!c && /[\p{L}\p{N}_]/u.test(c);
const URL_ = /https?:\/\/[^\s<>"`]+/y, LINK = /!?\[((?:[^[\]\n]|\[[^[\]\n]{0,200}\]){1,500})\]\((<[^>\n]{0,2000}>|[^\s()]{0,2000}(?:\([^\s()]{0,500}\)[^\s()]{0,500}){0,5})(?:\s+"[^"\n]{0,300}")?\)/y;
export function inline(s, deep = 0) {
  const out = [], none = new Set(); let text = '', i = 0; const push = n => { if (text) out.push(text); text = ''; out.push(n); }, at = (re, p) => { re.lastIndex = p; return re.exec(s); };
  const pair = (mark, from) => { if (none.has(mark)) return -1; let e = from; while ((e = s.indexOf(mark, e)) > 0) { if (/\S/.test(s[e-1]) && (mark[0] !== '_' || !word(s[e + mark.length]))) { while (mark === '**' && s[e+2] === '*') e++; if (mark !== '*' || s[e+1] !== '*' && s[e-1] !== '*') return e; e++; } e += mark.length; } none.add(mark); return -1; };
  while (i < s.length) { const c = s[i]; let m;
    if (c === '\\' && /[\\`*_{}[\]()#+\-.!|~<>]/.test(s[i+1] ?? '')) { text += s[i+1]; i += 2; continue; }
    if (c === '`') { const n = /^`+/.exec(s.slice(i, i + 40))[0], e = none.has(n) ? -1 : s.indexOf(n, i + n.length); if (e > 0 && s[e + n.length] !== '`') { push({ t:'c', x:s.slice(i + n.length, e).replace(/^ (.*) $/s, '$1') }); i = e + n.length; continue; } if (e < 0) none.add(n); text += n; i += n.length; continue; }
    if ((c === '[' || c === '!' && s[i+1] === '[') && deep < DEEP && (m = at(LINK, i))) { const u = m[2].replace(/^<|>$/g, ''), href = safe(u), inside = inline(m[1], DEEP); push(href ? { t:'a', href, in:inside } : { t:'at', x:u, in:inside }); i += m[0].length; continue; }
    if (c === '<' && (m = /^<(https?:\/\/[^\s<>]{1,2000})>/.exec(s.slice(i, i + 2010))) && safe(m[1])) { push({ t:'a', href:m[1], in:[m[1]] }); i += m[0].length; continue; }
    if (c === 'h' && !word(s[i-1]) && (m = at(URL_, i))) { let u = m[0].replace(/(\*\*|~~|[_*])+[.,;:!?)\]]*$/, '').replace(/[.,;:!?'\]]+$/, ''); while (u.endsWith(')') && u.split('(').length < u.split(')').length) u = u.slice(0, -1); if (safe(u)) { push({ t:'a', href:u, in:[u] }); i += u.length; continue; } }
    if (deep < DEEP && (c === '*' || c === '_' || c === '~')) { const two = s[i+1] === c, mark = two ? c + c : c, next = s[i + mark.length]; if ((c !== '~' || two) && next && /\S/.test(next) && !(word(s[i-1]) && (c === '_' || !two))) { const e = pair(mark, i + mark.length); if (e > i + mark.length) { push({ t:c === '~' ? 's' : two ? 'b' : 'i', in:inline(s.slice(i + mark.length, e), deep + 1) }); i = e + mark.length; continue; } } text += mark; i += mark.length; continue; }
    text += c; i++; }
  if (text) out.push(text); return out;
}
const flat = l => l.map(n => typeof n === 'string' ? n : n.x && n.t === 'c' ? n.x : flat(n.in)).join('');
/* the first line without its marks, for lists and labels */
export const plain = s => flat(inline(s.trimStart().split('\n')[0].replace(/^(#{1,6}|>|[-*+]|\d+[.)])\s+/, ''))).trim();

/* ---- drawing */
const el = (t, c, ...inside) => { const e = document.createElement(t); if (c) e.className = c; e.append(...inside); return e; };
/* `get` gives the text when you press it. copy(text, label) writes it and says so in the label */
export const copyButton = (get, copy, name) => { const b = el('button', 'copy'), t = el('span', '', 'Copy'); b.type = 'button'; b.innerHTML = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M9 9h11v11H9zM5 15H4V4h11v1"/></svg>'; b.append(t); b.setAttribute('aria-label', name); b.onclick = () => copy(get(), t); return b; };
const SHELL = /^((ba|z|fi|k)?sh|shell|shell-?session|console|terminal|powershell|pwsh|ps1|cmd|bat)$/i, bare = t => { const l = t.split('\n'); return l.every(x => !x.trim() || x.startsWith('$ ')) ? l.map(x => x.replace(/^\$ /, '')).join('\n') : t; }; // without the $ of the prompt
const line = l => l.map(n => { if (typeof n === 'string') return n; if (n.t === 'c') return el('code', '', n.x); if (n.t === 'at') { const e = el('span', 'at', ...line(n.in)); e.title = n.x; return e; } if (n.t === 'a') { const a = el('a', '', ...line(n.in)); a.href = n.href; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a; } return el({ b:'strong', i:'em', s:'s' }[n.t], '', ...line(n.in)); });
const node = (b, copy) => { switch (b.t) {
  case 'p': return el('p', '', ...line(b.in)); case 'h': return el('h' + Math.min(6, b.n + 2), 'h' + Math.min(4, b.n), ...line(b.in)); case 'hr': return el('hr'); case 'quote': { const kids = b.kids.map(k => node(k)), e = el('blockquote', '', ...kids); return copy ? el('div', 'codeBox quoteBox', el('div', 'codeTop', el('span', '', 'Text'), copyButton(() => kids.map(k => k.textContent).join('\n\n'), copy, 'Copy this text')), e) : e; }
  case 'list': { const l = el('from' in b ? 'ol' : 'ul'); if (b.from > 1) l.start = b.from; l.append(...b.items.map(i => { const kids = i.kids.map(k => node(k, copy)), li = el('li'); if ('done' in i) { li.className = i.done ? 'yes' : 'no'; li.append(el('span', 'sr', i.done ? 'Done: ' : 'Not done: ')); } li.append(...kids); return li; })); return l; }
  case 'table': { const row = (cells, tag) => el('tr', '', ...cells.map((c, n) => { const e = el(tag, b.side[n], ...line(c)); if (tag === 'th') e.scope = 'col'; return e; })), box = el('div', 'tableBox', el('table', '', el('thead', '', row(b.head, 'th')), el('tbody', '', ...b.rows.map(r => row(r, 'td'))))); box.tabIndex = 0; box.setAttribute('role', 'region'); box.setAttribute('aria-label', 'Table'); return box; }
  case 'code': { const pre = el('pre', '', el('code', '', b.text)), cmd = SHELL.test(b.lang), box = el('div', 'codeBox', el('div', 'codeTop', el('span', '', cmd ? 'Command' : b.lang || 'Text'), ...(copy ? [copyButton(() => cmd ? bare(b.text) : b.text, copy, cmd ? 'Copy this command' : 'Copy this code')] : [])), pre); pre.tabIndex = 0; box.dataset.lang = b.lang; return box; } } };
/* The number Koi gives a review comment. An agent writes it before its answer, and you don't need to see it */
export const untag = t => t.replace(/^([ \t]*(?:[-*+][ \t]+|\d+[.)][ \t]+)?)([*_`]{0,3})\[?koi-[0-9a-f]{4}(?![\w-])\]?[:.,]?\2[:.,]?[ \t]*/gm, '$1');
export function markdown(text, copy) { return blocks(text).map(b => node(b, copy)); }
