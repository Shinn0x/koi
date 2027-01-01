/* One Koi page is enough. A notification of the computer can only open a new page, so that one takes over: it gets what you typed in the page that was open, and that one closes.
   This runs before everything else, so the rest of the page finds your words in their usual place. */
const LEFT = 'koi.left', me = Math.random().toString(36).slice(2), wait = ms => new Promise(r => setTimeout(r, ms)), read = k => { try { return sessionStorage.getItem(k); } catch { return null; } };
const line = 'BroadcastChannel' in window ? new BroadcastChannel('koi') : null; let used = Date.now(), gone = !!read(LEFT); for (const k of ['pointerdown', 'keydown', 'focus']) addEventListener(k, () => { used = Date.now(); }, { capture:true, passive:true });
/* a window with a question, or a picture you added, can't move to another page. Then both stay */
const busy = () => !!document.querySelector('dialog[open], .pics:not([hidden]) img, .say[aria-busy=true]');
line?.addEventListener('message', ({ data:d }) => {
  if (d?.to !== me && d?.ask !== 'who') return;
  if (d.ask === 'who') { if (!busy() || gone) line.postMessage({ to:d.from, from:me, used:gone ? 0 : used, gone, typed:gone ? [] : Object.entries(sessionStorage) }); }
  else if (d.ask === 'leave') { gone = true; try { sessionStorage.clear(); sessionStorage.setItem(LEFT, '1'); } catch { /* private window */ } window.close(); setTimeout(() => location.reload(), 200); /* a browser may keep a page that you opened yourself. Then it only says where Koi is */ }
});
async function takeOver() {
  if (!line) return; const found = [], hear = ({ data:d }) => { if (d?.to === me && d.typed) found.push(d); }; line.addEventListener('message', hear); line.postMessage({ ask:'who', from:me }); await wait(250); line.removeEventListener('message', hear);
  const last = found.filter(f => !f.gone).sort((a, b) => b.used - a.used)[0]; if (last) { try { for (const [k, v] of last.typed) if (k !== LEFT) sessionStorage.setItem(k, v); } catch { return; } } for (const f of found) if (f === last || f.gone) line.postMessage({ ask:'leave', to:f.from });
}
/* this page was left: nothing runs here until you want it back */
async function stay() {
  const box = document.createElement('main'), h = document.createElement('h1'), p = document.createElement('p'), b = document.createElement('button'); box.className = 'left'; h.textContent = 'Koi is open in another tab'; p.textContent = 'You can close this one.'; b.className = 'btn'; b.textContent = 'Use Koi here'; box.append(h, p, b); document.body.classList.add('leftPage'); document.body.append(box); document.title = 'Koi is in another tab';
  await new Promise(r => { b.onclick = r; }); box.remove(); document.body.classList.remove('leftPage'); document.title = 'Koi'; gone = false; try { sessionStorage.removeItem(LEFT); } catch { /* private window */ }
}
if (gone) { await stay(); await takeOver(); } else if (/^#agent=/.test(location.hash)) await takeOver();
