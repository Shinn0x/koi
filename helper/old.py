"""Conversations from before: the list, and going on with one of them in Koi.
One conversation is never open in two programs, because both would write to the same file."""
import json, os, re, time
from pathlib import Path
import copies, message
from refused import Refused
from talk import MODES
from writer import FIRST

ID = re.compile(r'[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}')
HEAD, END, MOST, LOOKED, SEEN = 65536, 131072, 100, 3000, 300
OPEN = 'This conversation is still open in another window. Close it there first: type /exit, or close that window. Then it can go on in Koi.'
FACTS = {'ai-title': 'aiTitle', 'custom-title': 'customTitle', 'last-prompt': 'lastPrompt', 'permission-mode': 'permissionMode'}


def rows(data):
    for line in data.split(b'\n'):
        try: r = json.loads(line)
        except ValueError: continue  # also the halves at both ends
        if isinstance(r, dict): yield r


def read(path):
    """What the list needs, from the start and the end of a conversation's file. None when it isn't one you had yourself."""
    with open(path, 'rb') as f: head = f.read(HEAD); size = os.fstat(f.fileno()).st_size; f.seek(max(0, size - END)); end = f.read(END)
    folder = kind = None; got = {}; asked = ''
    for part in (head, end):
        for r in rows(part):
            if isinstance(r.get('cwd'), str): folder = folder or r['cwd']  # where it began. That is where Claude Code keeps it
            kind = kind or r.get('entrypoint')
            if (k := FACTS.get(r.get('type'))) and isinstance(r.get(k), str): got[k] = r[k]
            if not asked and r.get('type') == 'user' and not r.get('isSidechain') and (said := message.read(r)) and not said['command'] and not said['text'].startswith('[Request interrupted'): asked = said['text']
    if not folder or kind not in (None, 'cli') or not (asked or got.get('lastPrompt')) or asked.startswith(FIRST): return None
    line = lambda text, n: ' '.join(text.split())[:n]; last = line(got.get('lastPrompt') or asked, 300)
    return {'title': line(got.get('customTitle') or got.get('aiTitle') or asked or last, 120), 'last': last, 'folder': folder, 'mode': got.get('permissionMode')}


class Old:
    def set_shelf(self): self.pages, self.watched = {}, {}

    def papers(self):
        """Every conversation's file, newest first."""
        out = []
        for p in (self.home / 'projects').glob('*/*.jsonl'):
            try: ID.fullmatch(p.stem) and out.append((p.stat().st_mtime, p))
            except OSError: pass
        return sorted(out, reverse=True)[:LOOKED]

    def paper(self, path, at):
        have = self.pages.get(path)
        if not have or have[0] != at:
            try: have = self.pages[path] = (at, read(path))
            except OSError: return None
        return have[1]

    def open_now(self):
        """Which conversations are open: {conversation: agent's id}. Also one that Koi is just opening, which has no session yet."""
        with self.lock:
            live = self.scan(); panes = self.tmux.panes(); mine = {pid: p['name'] for pid, p in panes.items()}
            out = {p['conversation']: p['name'] for pid, p in panes.items() if p['conversation'] and pid not in {i['pid'] for i in live.values()}}
            return {**out, **{i['sessionId']: mine.get(i['pid'], key) for key, i in live.items()}}

    def why_not(self, folder):
        if not os.path.isdir(folder): return 'Its folder is gone.'
        return '' if self.permitted(os.path.realpath(folder)) else 'The page can’t use its folder. To allow it, type koi allow in it.'

    def conversations(self, folder=None, text=None):
        real = os.path.realpath(self.where(folder)) if isinstance(folder, str) and folder.strip() else None; words = text.casefold().split() if isinstance(text, str) else []; there = self.open_now(); waiting = self.waiting_for(); desk = os.path.realpath(self.projects.drafts.desk); out = []; papers = self.papers()
        self.pages = {p: v for p, v in self.pages.items() if p in {q for _, q in papers}}
        for at, p in papers:
            c = self.paper(p, at)
            if not c or os.path.realpath(c['folder']) == desk: continue  # also when your home folder is behind a link
            home = (copies.split(c['folder']) or (c['folder'],))[0]; label = self.tidy(home)  # one in an agent's own copy belongs to the project
            if real and os.path.realpath(home) != real: continue
            if not all(w in f"{c['title']} {c['last']} {label}".casefold() for w in words): continue
            agent = there.get(p.stem); out.append({'id': p.stem, 'title': c['title'], 'last': c['last'], 'folder': home, 'label': label, 'at': int(at * 1000), 'open': bool(agent), 'agent': agent, 'waiting': 0 if agent else waiting.get(p.stem, (0,))[0], 'why': 'It is still open. Close it there first.' if agent and not agent.startswith('koi-') else 'It is open in Koi.' if agent else self.why_not(c['folder'])})
            if len(out) == MOST: break
        return {'conversations': out}

    def resume(self, sid, mode=None, model=None, task=''):
        """Goes on with a conversation. It looks and starts in one step, so a second click finds the first one."""
        if not isinstance(sid, str) or not ID.fullmatch(sid): raise Refused(404, 'Koi can’t find that conversation.')
        with self.lock:
            if agent := self.open_now().get(sid):
                if agent.startswith('koi-'): raise Refused(409, 'This conversation is already open in Koi.', open=True, agent=agent, conversation=sid)
                raise Refused(409, OPEN, open=True, agent=agent, conversation=sid)
            path = next(iter((self.home / 'projects').glob(f'*/{sid}.jsonl')), None); c = path and self.paper(path, path.stat().st_mtime)
            if not c: raise Refused(404, 'Koi can’t find that conversation.')
            if not os.path.isdir(c['folder']): raise Refused(404, 'Its folder is gone, so it can’t go on.')
            at = copies.known(c['folder']); return self.start(at[0] if at else c['folder'], task, copy=False, into=at and at[1], model=model, mode=mode or (c['mode'] if c['mode'] in MODES else 'default'), resume=sid)

    def remember(self, a, s):
        """An agent that Koi only watches can leave before you press the button again."""
        self.watched.pop(a['id'], None); self.watched[a['id']] = s.sid
        while len(self.watched) > SEEN: self.watched.pop(next(iter(self.watched)))

    def take_over(self, agent_id):
        """Continue in Koi: only when the window it came from is closed."""
        self.agents()
        if agent_id in self.known and self.known[agent_id][0]['managed']: raise Refused(409, 'This conversation is already open in Koi.', open=True, agent=agent_id)
        if agent_id not in self.watched: raise Refused(404, 'That agent has closed.')
        return self.resume(self.watched[agent_id])
