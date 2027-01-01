/* What can be marked and dragged, for the whole page. The rule itself is at the top of style.css: nothing can be marked, except what people copy.
   This adds the two things that styles alone can't do in every browser. */
/* a picture or a link never comes loose. Set when you press it, so a task card with a picture in it still moves as a whole */
const fixed = n => { for (const s of ['img', 'a']) { const e = n.closest?.(s); if (e && e.getAttribute('draggable') !== 'true') e.draggable = false; } };
/* the whole text around this place that can be marked: a chat, a file, a command */
function around(n) { let found = null; for (; n instanceof Element; n = n.parentElement) { const s = getComputedStyle(n).userSelect; if (s === 'none') break; if (s === 'text') found = n; } return found; }
let at = null; addEventListener('pointerdown', e => { fixed(e.target); at = around(e.target); }, true);
addEventListener('dragstart', e => { if (e.target.nodeName === 'IMG' && e.target.getAttribute('draggable') !== 'true') e.preventDefault(); }, true);
/* Ctrl+A marks the text you clicked in, never the whole page. In a text box it works as always */
addEventListener('keydown', e => { if (e.key.toLowerCase() !== 'a' || !(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || e.target.closest?.('input,textarea,[contenteditable],.xterm')) return; e.preventDefault(); if (at?.isConnected && at.checkVisibility()) getSelection().selectAllChildren(at); });
