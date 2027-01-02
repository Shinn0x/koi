// Talks to Koi's helper through the page server.
const AWAY = 'Koi isn’t answering. In a terminal, run: koi up';

export async function call(method, path, body = {}, more) {
  let r; try { r = await fetch('/api' + path, { method, ...(method === 'POST' && { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) }), ...more }); } catch { throw new Error(AWAY); }
  const data = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(data.error || 'Koi couldn’t do that.'), data, { status: r.status, data }); return data;
}

/* live updates. down(reason) runs when they stop, down(null) when they are back */
export function connect({ all, agent, gone, down, ...more }) {
  let tries = 0, now, later;
  function open() {
    clearTimeout(later); const es = now = new EventSource('/api/events'), on = (kind, f) => es.addEventListener(kind, e => f(JSON.parse(e.data)));
    on('all', list => { tries = 0; down(null); all(list); }); on('agent', agent); on('gone', gone); for (const [k, f] of Object.entries(more)) on(k, f);
    es.onerror = async () => { es.close(); const why = await call('GET', '/folders').then(() => null, e => e); if (es !== now) return; down(why?.status === 401 ? 'key' : 'away'); later = setTimeout(open, Math.min(8000, 800 * 2 ** tries++)); };
  }
  open(); return () => { now.close(); open(); }; // asks for everything once more
}
