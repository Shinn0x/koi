/* Choosing a model and how hard it thinks. A choice is one word: "opus", or "opus@high" */
import { models, split, LEVELS } from './modes.js';
const el = (t, c, x) => { const e = document.createElement(t); if (c) e.className = c; if (x != null) e.textContent = x; return e; }, but = (t, f) => { const b = el('button', '', t); b.type = 'button'; b.onclick = f; return b; };

/* the efforts of one model. usual: the first one means that Claude Code chooses */
export function effortRow(efforts, level, pick, usual) {
  const row = el('div', 'effort'), set = el('div', 'levels'); set.setAttribute('role', 'group'); set.setAttribute('aria-label', 'Effort');
  for (const l of [...(usual ? [null] : []), ...efforts]) { const b = but(l ? LEVELS[l] : 'Usual', () => pick(l)); b.dataset.level = l ?? ''; b.setAttribute('aria-pressed', l === (level ?? null)); set.append(b); }
  row.append(el('span', 'small', 'Effort'), set); return row;
}

/* every model that your account has, with what it is for. have: the choice now. first: what no choice means, { name, about } */
export function modelList(have, first, pick) {
  const box = el('div', 'mpick'), [id, level] = split(have), all = models(), old = all.filter(x => x.old), lost = id && !all.some(x => x.id === id);
  const row = (x, on) => { const w = el('div', 'mrow' + (on ? ' on' : '')), b = but('', () => pick(x.id)), t = el('span', 'words'); b.dataset.model = x.id ?? ''; b.setAttribute('aria-pressed', on); t.append(el('strong', '', x.name)); if (x.about) t.append(el('small', '', x.about)); b.append(el('i', 'ring'), t); if (x.full) b.append(el('code', '', x.full)); w.append(b);
    if (on && x.efforts?.length) w.append(effortRow(x.efforts, level, l => pick(l ? `${x.id}@${l}` : x.id), true), el('p', 'small hint', 'More effort means longer thinking and better answers to hard tasks. It also uses more of your plan.')); else if (on && x.id && x.efforts) w.append(el('p', 'small hint', 'This model has no effort levels.')); return w; };
  box.append(row({ id:null, ...first }, !id), ...all.filter(x => !x.old).map(x => row(x, x.id === id))); if (lost) box.append(row({ id, name:id, about:'Claude Code doesn’t offer this one now, so new agents use the next best choice.' }, true));
  if (old.length) { const d = el('details'), s = el('summary', '', `Older models (${old.length})`); d.open = old.some(x => x.id === id); d.append(s, ...old.map(x => row(x, x.id === id))); box.append(d); } return box;
}
