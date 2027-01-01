/* Alerts: the bell, its window, and showing one when an agent needs you, finishes or fails. The helper decides when. Of all open pages the first to claim it shows it, and with none the computer does. */
export const BELL = 'M6 16V11a6 6 0 0 1 12 0v5l1.500 2h-15zM10 21h4';
const tick = (name, title, small = '') => `<label class="alertRow"><input type="checkbox" name="${name}"><span>${title}</span>${small && `<small>${small}</small>`}</label>`;
const WINDOW = `<h2 id="alertsT">Alerts</h2><p class="note" hidden><b></b> <span></span></p>
  <section id="alertsAsk"><p></p><button class="btn primary" id="alertsOn">Turn on alerts</button><p class="next">Your browser asks next. Choose <b>Allow</b>.</p><button class="btn primary" id="alertsComputer">Use my computer’s alerts</button><button class="btn primary" id="alertsAgain">Try again</button></section>
  <section id="alertsSet"><button class="btn" id="alertsHere">Show them in this browser</button><fieldset><legend>Tell me when an agent</legend>${tick('need', 'Needs me')}${tick('done', 'Finishes')}${tick('failed', 'Fails or closes by itself')}</fieldset>
    <hr><div>${tick('computer', 'Also when this page is closed', ' ')}${tick('name', 'Show the agent’s name', 'Others may see it on a locked screen. Commands, files and messages are never shown.')}${tick('sound', 'Play a sound')}</div>
    <hr><div class="ends"><button class="btn" id="alertsPause"></button><button class="btn" id="alertsTest">Send a test</button><button class="link" id="alertsOff">Turn off</button></div></section><p class="said" role="status"></p>`;

/* front(id): this agent's chat is in front of you now. go(id): shows it. face(id): its picture */
export function alerts({ el, call, toast, clickAway, front, go, face }) {
  const bell = document.querySelector('#bell'), box = el('dialog'), $ = q => box.querySelector(q); box.id = 'alerts'; box.innerHTML = WINDOW; box.setAttribute('aria-labelledby', 'alertsT'); box.setAttribute('closedby', 'any'); document.body.append(box); clickAway(box);
  let set = null, wrong = '', broken = false, testing = false, over; const shown = new Map(), ends = [...box.querySelectorAll('[type=checkbox]')];
  const may = () => broken || !('Notification' in window) ? 'none' : Notification.permission, show = (q, on) => { $(q).hidden = !on; }, say = t => { $('.said').textContent = t; };
  const UNBLOCK = 'Click the icon to the left of the address, allow notifications, then reload the page.', FIX = 'This computer can’t show alerts yet. In a terminal, koi doctor says how to fix it.';

  function paint() {
    const p = may(), on = !!set?.on, shut = p === 'denied' || p === 'none', paused = on && set.paused > Date.now(), state = !on ? 'off' : paused ? 'paused' : 'on', own = on && set.computer && set.can;
    bell.setAttribute('aria-label', `Alerts, ${state}`); bell.dataset.state = state; clearTimeout(over); if (paused) over = setTimeout(paint, set.paused - Date.now() + 200);
    show('#alertsAsk', !on); show('#alertsSet', on); show('#alertsOn', set && !shut); show('.next', set && !shut); show('#alertsComputer', set && shut && set.can); show('#alertsAgain', !set && wrong);
    $('#alertsAsk > p').textContent = !set ? wrong || 'Getting your settings…' : !shut ? 'Koi can tell you when an agent needs you, finishes or fails, also while you’re in another window.' : set.can ? 'Or let your computer show them. That works without the browser.' : FIX;
    const [b, t] = paused ? [`Paused until ${new Date(set.paused).toLocaleTimeString([], { hour:'2-digit', minute:'2-digit' })}.`, 'Agents keep working.'] : !set || p === 'granted' || !shut && !on ? [] : own ? ['Your computer shows the alerts.', 'This browser stays quiet.'] : p === 'denied' ? ['Your browser blocks alerts from Koi.', UNBLOCK] : p === 'none' ? ['This browser can’t show alerts.', ''] : ['Nothing shows alerts right now.', 'Let this browser do it.'];
    const n = $('.note'); n.hidden = !b; n.children[0].textContent = b ?? ''; n.children[1].textContent = t ?? ''; show('#alertsHere', on && p === 'default'); if (!on) return;
    for (const c of ends) c.checked = set[c.name]; const c = $('[name=computer]'); c.disabled = !set.can; c.checked &&= set.can; c.parentNode.lastChild.textContent = set.can ? 'Your computer shows the alert instead of the browser.' : FIX; $('#alertsPause').textContent = paused ? 'Resume' : 'Pause 1 hour';
  }
  let news = 0; const take = d => { news++; set = d; wrong = ''; paint(); };
  async function load() { const n = news; try { const d = await call('GET', '/alerts'); if (n === news) take(d); } catch (e) { set = null; wrong = e.message; paint(); } } // an update that came meanwhile is newer
  let line = Promise.resolve(); const save = change => line = line.then(() => send(change)); // one after the other, so an old answer never wins
  async function send(change) { say(''); try { const d = await call('POST', '/alerts', change); take(typeof d.on === 'boolean' ? d : { ...set, ...change }); return true; } catch (e) { paint(); say(e.message); return false; } }
  /* the browser only asks after a click, and only once */
  async function allow() { say(''); const said = await Notification.requestPermission(); paint(); if (said === 'default') say('Your browser didn’t get an answer. Try again and choose Allow.'); return said === 'granted'; }
  /* the button you pressed is gone now */
  const inside = () => { if (box.open) $('#alertsSet:not([hidden]) input')?.focus({ preventScroll:true }); };

  function open() { if (box.open) return box.close(); hideOffer(); say(''); paint(); if (!set) load(); box.showModal(); bell.setAttribute('aria-expanded', true); }
  box.addEventListener('close', () => bell.setAttribute('aria-expanded', false)); bell.onclick = () => { bell.focus({ preventScroll:true }); open(); };
  $('#alertsOn').onclick = async () => { if (await allow() && await save({ on:true })) inside(); }; $('#alertsComputer').onclick = async () => { if (await save({ on:true, computer:true })) inside(); }; $('#alertsHere').onclick = async () => { await allow(); inside(); }; $('#alertsAgain').onclick = load;
  for (const c of ends) c.onchange = () => save({ [c.name]:c.checked }); $('#alertsPause').onclick = () => save({ pause:!(set.paused > Date.now()) });
  $('#alertsTest').onclick = async () => { testing = true; try { await call('POST', '/alerts/test'); say('Sent. If nothing shows, your system may hide it, for example with Do Not Disturb.'); } catch (e) { say(e.message); } };
  $('#alertsOff').onclick = async () => { if (!await save({ on:false })) return; box.close(); toast('Alerts are off.', 'Undo', () => save({ on:true })); };

  /* one message after your first agent, never again */
  let offer; function hideOffer() { offer?.remove(); offer = null; }
  async function first() { if (!set) await load(); if (!set || set.offered || set.on) return; set.offered = true; await new Promise(r => setTimeout(r, 1000)); offer = el('div', 'toast offer'); offer.setAttribute('role', 'status'); const yes = el('button', '', 'Set up alerts'), no = el('button', 'no', 'No thanks'); yes.onclick = open; no.onclick = hideOffer; offer.append(el('span', '', 'Want to know when an agent needs you?'), yes, no); document.body.append(offer); setTimeout(hideOffer, 30000); call('POST', '/alerts', { offered:true }).catch(() => {}); }

  /* an alert from the helper */
  async function arrived(d) {
    const here = d.agent && front(d.agent); if (!here) { if (may() !== 'granted') return; await new Promise(r => setTimeout(r, 150)); } // the page you are looking at goes first
    const { yours } = await call('POST', `/alerts/${d.id}/claim`).catch(() => ({})); if (!yours || here) return;
    try { const n = new Notification(d.title, { body:d.text || 'Click to open it in Koi', tag:`koi-${d.agent ?? d.kind}`, renotify:true, silent:!set?.sound, icon:d.agent ? face(d.agent) : undefined }); n.onclick = () => { window.focus(); n.close(); if (d.agent) go(d.agent); }; if (d.kind === 'need') shown.set(d.agent, n); else shown.delete(d.agent); }
    catch { broken = true; paint(); toast(d.title + '.', ...(d.agent ? ['Show', () => go(d.agent)] : [])); } // some browsers only say yes, so from now on the computer shows them
  }
  const quiet = ({ agent }) => { shown.get(agent)?.close(); shown.delete(agent); }, unshown = () => { if (testing) say('Your computer couldn’t show it. In a terminal, koi doctor says more.'); testing = false; };
  /* an alert of the computer opens /#agent=<id> */
  function link() { const m = /^#agent=([\w-]+)$/.exec(location.hash); if (!m) return; history.replaceState(null, '', location.pathname); go(m[1]); } addEventListener('hashchange', link);
  let title = ''; const count = n => { const t = n ? `(${n}) Koi` : 'Koi'; if (t !== title) document.title = title = t; };
  paint(); return { open, load, first, link, count, on:{ alert:arrived, alerts:take, quiet, unshown } };
}
