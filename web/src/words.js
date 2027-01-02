/* Times and amounts, said the same way everywhere. */
export const count = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
export const long = ms => { const s = Math.max(0, Math.round(ms/1000)), m = s/60 | 0; return s < 60 ? `${s} s` : m < 60 ? `${m} min` : m < 1440 ? `${m/60 | 0} h` : `${m/1440 | 0} d`; };
/* Is a working agent getting on? After ten minutes without a step it says so. It may still be busy with one long command */
export const QUIET = 6e5;
export const lastStep = (a, now = Date.now()) => { if (!a.step) return ''; const n = now - a.step; return n >= QUIET ? `no step for ${long(n)}` : n < 4500 ? 'last step just now' : `last step ${long(n)} ago`; };
/* tests that run now, where, and for how long */
export const testsAt = (a, near = 'on this computer') => ({ github:'on GitHub', both:'here and on GitHub' })[a.testingOn] ?? near;
export const testing = (a, near) => `Testing ${testsAt(a, near)} for ${long(Date.now() - a.testing)}`.replace('  ', ' ');
export const first = t => t && t[0].toUpperCase() + t.slice(1);

/* in your own time zone, always with AM or PM */
export const clock = ms => new Date(ms).toLocaleTimeString('en-US', { hour:'numeric', minute:'2-digit' });
export const date = ms => new Date(ms).toLocaleDateString('en-US', { weekday:'short', month:'short', day:'numeric' });
/* when something was. exact: to the second, for a title. brief: as short as in a list of chats. past: in a line of its own */
const days = (ms, now) => Math.round((new Date(now).setHours(0, 0, 0, 0) - new Date(ms).setHours(0, 0, 0, 0))/864e5), far = (ms, now) => new Date(ms).toLocaleDateString('en-US', { month:'short', day:'numeric', ...(new Date(ms).getFullYear() !== new Date(now).getFullYear() && { year:'numeric' }) });
export const exact = ms => new Date(ms).toLocaleString('en-US', { weekday:'short', month:'short', day:'numeric', year:'numeric', hour:'numeric', minute:'2-digit', second:'2-digit' });
export const day = (ms, now = Date.now()) => { const n = days(ms, now); return n === 0 ? 'Today' : n === 1 ? 'Yesterday' : n > 1 && n < 7 ? new Date(ms).toLocaleDateString('en-US', { weekday:'long' }) : far(ms, now); };
export const brief = (ms, now = Date.now()) => { const n = days(ms, now); return n === 0 ? clock(ms) : n > 1 && n < 7 ? new Date(ms).toLocaleDateString('en-US', { weekday:'short' }) : day(ms, now); };
export const past = (ms, now = Date.now()) => { const n = days(ms, now); return n === 0 ? clock(ms) : n === 1 ? `yesterday, ${clock(ms)}` : `${far(ms, now)}, ${clock(ms)}`; };
/* "tonight at 1:21 AM", "tomorrow at 9:50 AM" or "Mon, Jan 4 at 8:50 PM" */
export function resets(ms, now = Date.now()) {
  const t = new Date(ms), n = new Date(now), days = Math.round((new Date(t).setHours(0, 0, 0, 0) - new Date(n).setHours(0, 0, 0, 0))/864e5), h = t.getHours();
  return `${days === 0 ? h >= 18 ? 'tonight' : 'today' : days === 1 ? h < 5 && n.getHours() >= 12 ? 'tonight' : 'tomorrow' : date(ms)} at ${clock(ms)}`; }
