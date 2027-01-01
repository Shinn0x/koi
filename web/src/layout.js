/* Where every island goes. Only numbers, no drawing, so the tests can try any number of agents.
   1. The main island has nine places. Every agent there has its own bridge to it.
   2. When it is full, another main island comes, with nine places too. Then the next one. All have the same size and height.
   3. Every one of them has a wide bridge to the main island, never to another one.
   4. A new agent goes to the island of its project, if there is room. Else to the first free place.
   5. Nobody moves when someone comes or leaves. A garden island without agents goes away. */
export const PLACES = 9;
const { sin, cos, PI, hypot } = Math, rnd = i => { const x = sin(i*127.1 + 311.7)*43758.5453; return x - Math.floor(x); }, apart = (a, b) => Math.abs(Math.atan2(sin(a - b), cos(a - b)));
/* does the bridge between p and q run over island c? */
export const crosses = (p, q, c, more = .5) => { const dx = q.x-p.x, dz = q.z-p.z, t = Math.max(0, Math.min(1, ((c.x-p.x)*dx + (c.z-p.z)*dz)/(dx*dx + dz*dz))); return hypot(p.x + dx*t - c.x, p.z + dz*t - c.z) < c.r + more; };
const blocked = (p, q, put) => put.some(c => c !== p && c !== q && crosses(p, q, c));

/* which island each agent belongs to: a number, 0 is the main one. keep: what is remembered about an agent */
export function homes(agents, keep) {
  const count = [], room = k => (count[k] ?? 0) < PLACES, put = (a, k) => { count[k] = (count[k] ?? 0) + 1; keep(a).hub = k; }, fresh = [];
  for (const a of agents) { const k = keep(a).hub; Number.isInteger(k) && k >= 0 && room(k) ? put(a, k) : fresh.push(a); }
  const known = new Set(agents.filter(a => !fresh.includes(a)));
  for (const a of fresh) { const near = a.project ? [...known].find(b => b.project === a.project && room(keep(b).hub)) : null; let k = near ? keep(near).hub : 0; while (!room(k)) k++; put(a, k); known.add(a); }
  return count;
}

/* one middle island with its agents, around 0, 0. lanes: the directions of its wide bridges, which stay free. Gives back all islands, and how many have no bridge of their own */
function ring({ r, agents, extra, lanes, up, k, keep, shelf:shelfSize, ban = () => false }) {
  const hub = { x:0, z:0, y:0, r, hub:true }, put = [hub], done = [], ax = k ? 1 : up ? .62 : 1.2, az = k ? 1 : up ? 1.35 : .9;
  if (extra) { const t = PI + .3, d = r + extra.r + 1.45; put.push(extra.node = { x:sin(t)*d, z:cos(t)*d, y:.35, r:extra.r, a:extra, up:hub }); }
  const open = (x, z, R) => !ban(x, z, R) && lanes.every(t => x*sin(t) + z*cos(t) < 0 || Math.abs(x*cos(t) - z*sin(t)) >= R + 1.5), off = (p, x, z, R) => hypot(p.x-x, p.z-z) >= p.r + R + (p.islet ? .8 : 1.45);
  const fits = (x, z, R) => open(x, z, R) && put.every(p => off(p, x, z, R)) && done.every(o => !crosses(o.node, o.node.up, { x, z, r:R })), free = (x, z) => !blocked(hub, { x, z }, put);
  const stand = (a, x, z) => { x = +x.toFixed(3); z = +z.toFixed(3); const n = { x, z, r:a.r, y:(rnd(a.id+40)-.5)*.9, a }; n.up = free(x, z) ? hub : put.reduce((m, p) => { if (p.islet) return m; const g = (blocked(p, n, put) ? 60 : 0) + hypot(p.x-x, p.z-z) - p.r - a.r; return !m || g < m.g ? { g, p } : m; }, null).p; put.push(n); a.node = n; a.nook = null; done.push(a); keep(a).at = [x, z, up ? 1 : 0, k]; };
  /* the little island for what it made, on the side away from the middle */
  const shelf = a => { const R = shelfSize(a), n = a.node; if (!R) return; const back = Math.atan2(n.up.x-n.x, n.up.z-n.z), want = back + PI + (a.id%2 ? -.5 : .5), kept = keep(a).nook, near = a.r + R + .75;
    const test = (t, d) => { const x = n.x + sin(t)*d, z = n.z + cos(t)*d; if (apart(t, back) < .85 || !open(x, z, R)) return false; const spot = { x, z, y:n.y, r:R, islet:true, a }; if (!put.every(p => p === n || hypot(p.x-x, p.z-z) >= p.r + R + .8) || !done.every(o => !crosses(o.node, o.node.up, spot))) return false; a.nook = spot; spot.t = t; spot.d = d; put.push(spot); return true; };
    if (!(kept && kept[1] >= near - .01 && test(...kept))) for (let d = near; !a.nook; d += .5) for (let i = 0; i < 36 && !a.nook; i++) test(want + (i%2 ? 1 : -1)*Math.ceil(i/2)*PI/18, d); keep(a).nook = [a.nook.t, a.nook.d]; };
  const start = put.length, all = (kept, grow) => { put.length = start; done.length = 0; const late = []; let lost = 0;
    for (const a of agents) { if (!kept) keep(a).nook = null; const at = kept && keep(a).at; at && at[2] === (up ? 1 : 0) && (at[3] ?? 0) === k && fits(at[0], at[1], a.r) && free(at[0], at[1]) ? stand(a, at[0], at[1]) : late.push(a); } for (const a of done) shelf(a);
    for (const a of late) { const i = agents.indexOf(a), a0 = k ? lanes[0] + PI + i*2.4 : i*PI/2 + .78 + (i/4|0)*.4, near = (r + a.r + 1.4 + grow)/Math.max(ax, az); let found = null;
      const look = (ok, far) => { for (let d = near; !found && d < far; d += .5) for (let j = 0; j < 90 && !found; j++) { const t = a0 + (j%2 ? 1 : -1)*Math.ceil(j/2)*PI/45, x = sin(t)*d*ax, z = cos(t)*d*az; if (fits(x, z, a.r) && ok(x, z)) found = [x, z]; } };
      look(free, near + 20); if (!found) { lost++; look(() => true, Infinity); } stand(a, ...found); shelf(a); }
    return lost; };
  for (let grow = 3, lost = all(true, 0); lost && grow <= 24; grow += 3) lost = all(false, grow); // a full ring: everybody moves out a little, once
  return put;
}

/* hubs: [{ k, r, agents }], the main one first. Sets node and nook of every agent, and node, t and d of every garden island. Gives back all islands */
export function arrange({ hubs, extra, up, keep, memory, shelf }) {
  const [main, ...gardens] = hubs, kept = memory.hubs ??= {}, lanes = []; for (const k of Object.keys(kept)) if (!gardens.some(h => h.k === +k)) delete kept[k];
  const first = up ? [0, PI - .9] : [PI/2 + .45, -.3], held = h => kept[h.k]?.up === !!up, least = h => main.r + h.r + 6, moved = (list, t, d) => list.map(m => ({ ...m, x:m.x + sin(t)*d, z:m.z + cos(t)*d }));
  for (const h of gardens) if (held(h)) { h.t = kept[h.k].t; h.d = kept[h.k].d; lanes.push(h.t); }
  /* does the straight way out at angle t touch this circle? */
  const onWay = (t, c, more) => c.x*sin(t) + c.z*cos(t) > 0 && Math.abs(c.x*cos(t) - c.z*sin(t)) < c.r + more;
  /* from the third one on they also stay in a slice of their own, so there is room for more */
  const inside = (h, x, z, R) => { const far = hypot(x + sin(h.t)*h.d, z + cos(h.t)*h.d); return apart(Math.atan2(x*cos(h.t) - z*sin(h.t), x*sin(h.t) + z*cos(h.t) + h.d), 0) + Math.asin(Math.min(1, R/Math.max(far, .1))) < .46; };
  /* the agents of a garden island stay off the wide bridges of the others */
  const group = h => ring({ r:h.r, agents:h.agents, k:h.k, lanes:[h.t + PI], up, keep, shelf, ban:(x, z, R) => (h.k > 2 && !inside(h, x, z, R)) || lanes.some(t => t !== h.t && onWay(t, { x:x + sin(h.t)*h.d, z:z + cos(h.t)*h.d, r:R }, 1.5)) });
  const there = extra ? [{ x:sin(PI + .3)*(main.r + extra.r + 1.45), z:cos(PI + .3)*(main.r + extra.r + 1.45), r:extra.r }] : []; for (const h of gardens) if (held(h)) there.push(...moved(h.mine = group(h), h.t, h.d));
  /* a new one: the usual side, or else the way out that is free, has the most room, and has the fewest agents to move */
  for (const h of gardens) if (!held(h)) {
    const clear = t => !there.some(c => onWay(t, c, 1.5)), wide = t => Math.min(PI, ...lanes.map(l => apart(l, t)), extra ? apart(PI + .3, t) + .25 : PI), busy = t => main.agents.filter(a => a.node?.up?.hub && !a.node.up.a && onWay(t, a.node, 1.5)).length;
    let t = first.find(t => wide(t) > .8 && clear(t)); if (t === undefined) { let best = -1e9; for (let i = 0; i < 120; i++) { const q = i*PI/60, g = (clear(q) ? 0 : -9) + Math.min(1.2, wide(q)) - busy(q)*.35; if (wide(q) > .3 && g > best) { best = g; t = q; } } }
    h.t = t; h.d = least(h) + (h.k > 2 ? 10 : 0); lanes.push(t); there.push(...moved(h.mine = group(h), t, h.d)); }
  const put = ring({ ...main, k:0, extra, lanes:[...new Set([...lanes, ...first])], up, keep, shelf }), hub = put[0]; hub.a = null;
  for (const h of gardens) {
    const mine = h.mine, walks = [...put.filter(p => p.up), ...put.filter(p => p.hub && p !== hub).map(p => ({ ...p, up:hub, wide:true }))]; delete h.mine;
    const bad = d => { const x = sin(h.t)*d, z = cos(h.t)*d;
      for (const m of mine) { const c = { x:m.x + x, z:m.z + z, r:m.r }; if (put.some(p => hypot(p.x-c.x, p.z-c.z) < p.r + c.r + (m.hub || p.hub ? 2.4 : 1.6)) || walks.some(w => crosses(w, w.up, c, w.wide ? 1.4 : .5))) return true; if (m.up && put.some(p => crosses(c, { x:m.up.x + x, z:m.up.z + z }, p))) return true; }
      return put.some(p => p !== hub && crosses(hub, { x, z }, p, 1.3)); };
    const from = Math.max(least(h), h.d); let d = from; while (bad(d) && d < from + 150) d += .75;
    const x = sin(h.t)*d, z = cos(h.t)*d; for (const m of mine) { m.x += x; m.z += z; } h.node = mine[0]; h.node.a = h; h.d = d; kept[h.k] = { t:h.t, d, up:!!up }; put.push(...mine);
  }
  return put;
}
