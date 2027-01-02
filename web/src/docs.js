/* Documents for a task: a place to add them, and the list of those it has. Every file goes to Koi at once, so only its id travels with the task. */
import { el, but, icon } from './sheet.js';
const MOST = 10, LARGEST = 10*1024*1024, X = 'M6 6l12 12M18 6L6 18';
export const CLIP = '<svg class="i" viewBox="0 0 24 24" aria-hidden="true"><path d="M19 11.500l-7.300 7.300a4.500 4.500 0 0 1-6.400-6.400l7.900-7.900a3 3 0 0 1 4.300 4.300l-7.800 7.800a1.500 1.500 0 0 1-2.200-2.200l7-7"/></svg>';
const size = n => n < 1024 ? `${n} byte${n === 1 ? '' : 's'}` : n < 1048576 ? `${Math.round(n/1024)} KB` : `${(n/1048576).toFixed(1)} MB`, kept = k => { try { const l = JSON.parse(sessionStorage.getItem(k)); return Array.isArray(l) ? l.filter(d => d && typeof d.id === 'string' && typeof d.name === 'string') : null; } catch { return null; } };
const end = n => { const e = /\.([a-z0-9]{1,5})$/i.exec(n); return e ? e[1].toUpperCase() : 'FILE'; };

/* one document: what it is, its name, its size. open(d) shows it */
function row(d, open, off) {
  const li = el('li', d.wait ? 'wait' : ''), b = el(open && !d.wait ? 'button' : 'div', 'name'), words = el('span'); b.append(el('i', '', end(d.name)), words); words.append(el('strong', '', d.name), el('small', '', d.wait ? 'Adding…' : size(d.size ?? 0)));
  if (b.localName === 'button') { b.type = 'button'; b.title = `Open ${d.name}`; b.onclick = () => open(d); } li.append(b); if (off) li.append(icon(X, `Take out ${d.name}`, off)); return li; }
export function docList(docs, open) { const ul = el('ul', 'docs'); ul.append(...docs.map(d => row(d, open))); return ul; }

/* The place to add them, for a window. call and open: how the page does that. key: what is added stays under this name until the window was sent.
   Gives back { node, take(window), ids(), changed(), sent() } */
export function docBox({ call, open, key, docs = [] }) {
  let list = kept(key) ?? docs.map(d => ({ ...d })), bad = '', depth = 0; const node = el('div', 'field docBox'), name = el('p', 'lab', 'Documents, if it needs any'), zone = el('div', 'zone'), pick = el('input'), ul = el('ul', 'docs'), err = el('p', 'err'), tip = el('p', 'tip', `PDF, Word, text, tables or pictures. Up to ${MOST} files, 10 MB each.`), add = but('Add documents', () => pick.click());
  name.id = 'docsL'; node.setAttribute('role', 'group'); node.setAttribute('aria-labelledby', 'docsL'); pick.type = 'file'; pick.multiple = true; pick.hidden = true; pick.onchange = () => { take([...pick.files]); pick.value = ''; }; err.setAttribute('role', 'alert'); add.insertAdjacentHTML('afterbegin', CLIP); zone.append(add, el('span', '', 'or drop them here'), pick); node.append(name, ul, zone, tip, err);
  const save = () => { try { sessionStorage.setItem(key, JSON.stringify(list.filter(d => d.id).map(({ id, name, size, kind }) => ({ id, name, size, kind })))); } catch { /* private window */ } };
  function draw() { ul.hidden = !list.length; ul.replaceChildren(...list.map(d => row(d, open, () => { const at = list.indexOf(d); list = list.filter(x => x !== d); bad = ''; save(); draw(); (ul.querySelectorAll('.icon')[Math.min(at, list.length - 1)] ?? add).focus(); }))); err.textContent = bad; err.hidden = !bad; }
  function take(files) { bad = '';
    for (const f of files) {
      if (list.length >= MOST) { bad = `A task can have up to ${MOST} documents. ${f.name} was left out.`; break; } if (!f.size) { bad = `${f.name} is empty, or it is a folder. Add single files.`; continue; } if (f.size > LARGEST) { bad = `${f.name} is too big. The limit is 10 MB.`; continue; } if (list.some(d => d.name === f.name && d.size === f.size)) continue;
      const d = { name:f.name, size:f.size }; list.push(d); d.wait = call('POST', `/projects/docs?name=${encodeURIComponent(f.name)}`, null, { headers:{ 'Content-Type':'application/octet-stream' }, body:f }).then(r => Object.assign(d, r), e => { list = list.filter(x => x !== d); bad = `${f.name} wasn’t added. ${e.message}`; }).finally(() => { d.wait = null; save(); draw(); }); }
    draw(); }
  draw();
  return { node, changed:() => list.map(d => d.id).join() !== docs.map(d => d.id).join(), sent() { try { sessionStorage.removeItem(key); } catch { /* private window */ } },
    /* waits until every file has arrived. One that didn't arrive is said beside the list, and nothing is sent */
    async ids() { await Promise.all(list.map(d => d.wait)); if (bad) throw new Error('Look at the documents first. One of them wasn’t added.'); return list.map(d => d.id); },
    /* files can be dropped anywhere on the window, and pasted */
    take(box) { const files = e => [...e.dataTransfer?.types ?? []].includes('Files'), calm = () => { depth = 0; node.classList.remove('drop'); };
      box.addEventListener('dragenter', e => { if (files(e)) { depth++; node.classList.add('drop'); } }); box.addEventListener('dragleave', e => { if (files(e) && --depth <= 0) calm(); }); box.addEventListener('dragover', e => { if (files(e)) { e.preventDefault(); e.dataTransfer.dropEffect = 'copy'; } });
      box.addEventListener('drop', e => { if (!files(e)) return; e.preventDefault(); calm(); take([...e.dataTransfer.files]); node.scrollIntoView({ block:'nearest' }); });
      box.addEventListener('paste', e => { const l = [...e.clipboardData?.files ?? []]; if (l.length) { e.preventDefault(); take(l); } }); return box; } };
}
