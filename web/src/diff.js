// The lines that changed between two texts: [{ k: ' ' | '-' | '+', t }]. Nothing is ever left out.
export function diff(before, after) {
  const a = before === '' ? [] : before.split('\n'), b = after === '' ? [] : after.split('\n'), out = [], same = t => out.push({ k:' ', t }); let i = 0, end = 0;
  while (i < a.length && i < b.length && a[i] === b[i]) same(a[i++]);
  while (end < a.length - i && end < b.length - i && a[a.length - 1 - end] === b[b.length - 1 - end]) end++;
  const x = a.slice(i, a.length - end), y = b.slice(i, b.length - end), n = x.length, m = y.length; let p = 0, r = 0;
  if (n * m <= 4e6) { // the longest run of lines both have. Bigger than that: all old lines, then all new ones
    const w = m + 1, best = new Uint32Array((n + 1) * w); for (let c = n - 1; c >= 0; c--) for (let d = m - 1; d >= 0; d--) best[c*w + d] = x[c] === y[d] ? best[(c+1)*w + d + 1] + 1 : Math.max(best[(c+1)*w + d], best[c*w + d + 1]);
    while (p < n && r < m) { if (x[p] === y[r]) { same(x[p]); p++; r++; } else if (best[(p+1)*w + r] >= best[p*w + r + 1]) out.push({ k:'-', t:x[p++] }); else out.push({ k:'+', t:y[r++] }); }
  }
  while (p < n) out.push({ k:'-', t:x[p++] }); while (r < m) out.push({ k:'+', t:y[r++] }); for (const t of a.slice(a.length - end)) same(t); return out;
}
