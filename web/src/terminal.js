/* An agent's own screen. This file is big because of xterm.js, so it is only loaded when a terminal opens. */
import { Terminal } from '@xterm/xterm'; import { FitAddon } from '@xterm/addon-fit'; import look from '@xterm/xterm/css/xterm.css';
const sheet = css => { const s = new CSSStyleSheet(); s.replaceSync(css); document.adoptedStyleSheets = [...document.adoptedStyleSheets, s]; return s; };
sheet(look);

/* The page's rules allow no <style> made by a script, but a style sheet object is fine. So xterm gets a document that hands those out. */
const styled = () => { const mine = [], doc = new Proxy(document, { get: (d, k) => {
  if (k !== 'createElement') { const v = d[k]; return typeof v === 'function' ? v.bind(d) : v; }
  return (name, o) => { const e = Document.prototype.createElement.call(d, name === 'style' ? 'template' : name, o); // a real <style> is blocked as soon as it is on the page
    if (name !== 'style') { const set = e.setAttribute.bind(e); e.setAttribute = (a, v) => a === 'style' ? void (e.style.cssText = v) : set(a, v); return e; }
    const s = sheet(''); mine.push(s); Object.defineProperty(e, 'textContent', { set: t => s.replaceSync(t), get: () => '' }); Object.defineProperty(e, 'sheet', { get: () => s }); return e; }; } });
  return { doc, drop: () => { document.adoptedStyleSheets = document.adoptedStyleSheets.filter(s => !mine.includes(s)); } }; };

const COLORS = { background:'#1a1a1a', foreground:'#ffffff', cursor:'#ffb08a', cursorAccent:'#1a1a1a', selectionBackground:'#a8d4ec66' }, PART = 32768;

/* on(state, others) hears: open, left, ended, full, lost. leave() runs when F6 is pressed */
export async function open(frame, path, { label, on, leave, copied, wanted = () => true }) {
  await Promise.race([document.fonts?.load('13px "IBM Plex Mono"').catch(() => {}), new Promise(r => setTimeout(r, 800))]); // letters are measured once
  if (!wanted()) return null; // you left meanwhile, and perhaps came back to a newer one
  const box = document.createElement('div'); box.className = 'termIn'; frame.replaceChildren(box); // without padding of its own, or the last line is cut off
  const s = styled(), term = new Terminal({ documentOverride:s.doc, theme:COLORS, fontFamily:'"IBM Plex Mono", ui-monospace, Menlo, Consolas, monospace', fontSize:13, lineHeight:1.25, scrollback:0, cursorBlink:!matchMedia('(prefers-reduced-motion:reduce)').matches }), fit = new FitAddon(), bytes = new TextEncoder();
  term.loadAddon(fit); document.createElement = s.doc.createElement; try { term.open(box); } finally { delete document.createElement; } // its scrollbar asks the real document, once, right here
  term.textarea?.setAttribute('aria-label', label); term.textarea?.setAttribute('aria-describedby', 'termHelp');
  let ws, live = false, over = false, late, said = '';
  const measure = () => { if (box.clientWidth && box.clientHeight) try { fit.fit(); } catch { /* not on screen yet */ } return [Math.max(10, Math.min(500, term.cols)), Math.max(4, Math.min(300, term.rows))]; };
  const tell = () => { if (!box.checkVisibility({ visibilityProperty:true })) return; // minimized: the agent keeps its size
    const size = measure(), text = JSON.stringify({ size }); if (live && text !== said) { said = text; ws.send(text); } };
  const send = text => { if (!live) return; const d = bytes.encode(text); for (let i = 0; i < d.length; i += PART) ws.send(d.subarray(i, i + PART)); };
  const end = state => { live = false; if (over) return; term.options.disableStdin = true; term.options.cursorBlink = false; on(state); };
  function join() {
    let why = 'lost'; term.options.disableStdin = false; ws = new WebSocket(`${location.origin.replace(/^http/, 'ws')}/api${path}`); ws.binaryType = 'arraybuffer';
    ws.onopen = () => { live = true; said = JSON.stringify({ size:measure() }); ws.send(said); };
    ws.onmessage = e => { if (typeof e.data !== 'string') return term.write(new Uint8Array(e.data)); const m = JSON.parse(e.data); m.state === 'open' ? on('open', m.others) : why = m.state; };
    ws.onclose = () => end(why);
  }
  term.onData(send);
  term.attachCustomKeyEventHandler(e => {
    if (e.key === 'F6') { if (e.type === 'keydown') { e.preventDefault(); leave(); } return false; }
    return !(e.ctrlKey && e.shiftKey && e.key.toLowerCase() === 'v'); // the browser's own "paste as text"
  });
  /* tmux says what you marked with the mouse. It passes on only its own, never what an agent prints */
  term.parser.registerOscHandler(52, d => { const t = d.split(';')[1]; if (t && t !== '?') try { navigator.clipboard.writeText(new TextDecoder().decode(Uint8Array.from(atob(t), c => c.charCodeAt(0)))).then(copied, () => {}); } catch { /* not text */ } return true; });
  const seen = new ResizeObserver(() => { clearTimeout(late); late = setTimeout(tell, 120); }); seen.observe(box); join();
  /* the sign-in address on the screen, put together again when it runs over several lines */
  const address = () => { const b = term.buffer.active; let all = ''; for (let i = 0; i < b.length; i++) { const l = b.getLine(i), t = l.translateToString(true); all += (l.isWrapped || all.endsWith('\u0000') ? '' : '\n') + t; all = all.replaceAll('\u0000', ''); if (t.length >= term.cols) all += '\u0000'; } return all.replaceAll('\u0000', '').match(/https:\/\/(?:[\w-]+\.)*(?:claude\.ai|claude\.com|anthropic\.com)\/[^\s"'<>]+/)?.[0] ?? null; };
  return { send, address, focus: () => term.focus(), again: () => { term.reset(); join(); }, close: () => { over = true; clearTimeout(late); seen.disconnect(); ws.close(); term.dispose(); s.drop(); } };
}
