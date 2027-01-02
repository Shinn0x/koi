/* What an agent shows you: a picture or a page it names in a message appears right there, so nobody has to copy a path. */
const WORD = '[\\p{L}\\p{N}_@.+-]+', NAMES = new RegExp(`(?<![\\p{L}\\p{N}_/.~-])(?:~?/|\\./)?${WORD}(?:/${WORD})*\\.(?:png|jpe?g|gif|webp|svg|html)(?![\\p{L}\\p{N}_])`, 'giu'), MOST = 6;
const el = (t, c, ...x) => { const e = document.createElement(t); if (c) e.className = c; e.append(...x); return e; };

/* the file an agent means with a name or a path, the newest first */
export function fileAt(files, name) { const p = name.trim().replace(/^(~|\.)\//, ''), end = p[0] === '/' ? p : '/' + p; return p ? files.findLast(f => f.path && (f.path === p || f.path.endsWith(end))) : undefined; }
/* [[file, the words it is named with]], each file once */
export function drawingsIn(text, files) {
  if (!files.some(f => f.path && (f.kind === 'image' || f.kind === 'page'))) return [];
  const out = new Map(); for (const [name] of text.replace(/https?:\/\/\S+/g, ' ').matchAll(NAMES)) { const f = fileAt(files, name); if (f && (f.kind === 'image' || f.kind === 'page') && !out.has(f)) out.set(f, name); }
  return [...out].slice(0, MOST); }

/* view(f) opens it large. row(f) is the line of a file in Results. `id` is the message: a new message shows the picture as it is now */
export function showDrawings(box, text, files, id, { view, row }) {
  const kids = [...box.children], after = new Map();
  for (const [f, name] of drawingsIn(text, files)) {
    const home = kids.find(k => k.textContent.includes(name) || [...k.querySelectorAll('.at')].some(x => x.title === name)) ?? kids.at(-1); let e;
    if (f.kind === 'image') { const im = new Image(); im.alt = ''; im.draggable = false; im.decoding = 'async'; e = el('button', 'drawing', im, el('span', '', f.name)); e.type = 'button'; e.setAttribute('aria-label', `Open the picture ${f.name}`); e.onclick = () => view(f); im.onerror = () => e.replaceWith(el('p', 'tip', `${f.name} was moved or deleted.`)); im.src = `${f.href}?in=${encodeURIComponent(id ?? '')}`; }
    else e = row(f);
    const last = after.get(home) ?? home; last ? last.after(e) : box.append(e); after.set(home, e); }
}
