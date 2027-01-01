"""Connects the review to the page: which project an agent belongs to, its saved record, the addresses, and the news about changed files."""
import copy, hashlib, itertools, json, os, re, sys, threading, time
from pathlib import Path
import board, change, comments, copies, leaks, repo, review, run
from repo import Refused

EVERY, BEHIND, SPOKEN = 5, 20, 64 * 1024 * 1024  # seconds between two looks at one agent; names; bytes of a conversation that are read for answers
AGAIN, SHOWN = 10, 200  # seconds in which the same comments count as a second click; lines in one piece of news
ID = re.compile(r'f-[0-9a-f]{10}')
same = lambda a, b: os.path.realpath(a) == os.path.realpath(b)


class Reviewing:
    """Koi's lock is never held here while git runs."""
    def __init__(self, koi): self.koi, self.at, self.lock, self.kept, self.tell = koi, koi.folder / 'records', threading.RLock(), {}, None; self.live, self.states, self.looked, self.wanted, self.wake, self.just = {}, {}, {}, set(), threading.Condition(), {}

    # ---- the record of one folder: reviews, commands and undone commits. A folder without a board has one too
    def id(self, folder):
        """Letters made from the folder's path. A board that moved took its own along, so then the old place gets another one."""
        real = os.path.realpath(folder)
        if (b := self.koi.projects.boards.at(real)) and (mine := self.koi.projects.boards.get(b)[0].get('review')): return mine
        return self.made(real)

    def made(self, folder):
        real = os.path.realpath(folder)
        for n in itertools.count():
            id = 'f-' + hashlib.sha256(os.fsencode(real) + b'\0' * n).hexdigest()[:10]; have = self.read(id)
            if not have or have['folder'] == real: return id

    def file(self, id): return self.at / f'{id}.json'
    def read(self, id):
        """The saved record, or None."""
        with self.lock:
            if id not in self.kept:
                f = self.file(id)
                if not ID.fullmatch(id) or not (f.exists() or f.with_name(f.name + '.bak').exists()): return None
                d, trouble = board.load(f, lambda d: isinstance(d.get('folder'), str))
                if trouble == 'newer': raise Refused(409, 'This was saved by a newer Koi. Update Koi to go on.', why='newer')
                if d is None: return None
                self.kept[id] = d
            return self.kept[id]

    def change(self, id, how, folder=None):
        """how(record) changes a copy, and only when that is saved it counts."""
        with self.lock:
            have = self.read(id) or {'folder': folder}; new = copy.deepcopy(have); how(new)
            if new == have and id in self.kept: return
            try: board.save(self.file(id), new)
            except OSError: raise Refused(507, 'Koi couldn’t save that. Is the disk full?') from None
            self.kept[id] = new

    def moved(self, id, folder):
        """A board found its folder again."""
        if self.read(id): self.change(id, lambda d: d.update(folder=os.path.realpath(folder)))

    # ---- projects and agents
    def project(self, id, folder=None):
        """For the id of a record or of a board."""
        if board.Boards.ID.fullmatch(id):
            with self.koi.lock: folder = self.koi.projects.folder(id); id = self.id(folder)
        elif not folder:
            have = self.read(id)
            if not have: raise Refused(404, 'Koi doesn’t know that project.')
            folder = have['folder']
        if not self.read(id): self.change(id, lambda d: None, os.path.realpath(folder))
        return repo.Project(id, folder, self.koi.folder, lambda: self.read(id), lambda how: self.change(id, how), lambda agent: self.agent(agent, folder))

    def agent(self, id, folder=None):
        """One running agent as the review needs it, or None. folder: only when it belongs to this project."""
        try: a, s = self.koi.find(id, managed=False)
        except Refused: return None
        return None if folder and not same(a['folder'], folder) else self.worker(a, s)

    def worker(self, a, s): return repo.Agent(a['id'], (a['copy'] or {}).get('path') or a['folder'], s.sid if s else '', a['name'], None if a['copy'] else s and s.base or self.base(a['folder'], s and s.sid), a['state'] in ('work', 'need'))

    def both(self, id):
        """(the project, the agent) for an address below an agent."""
        a, s = self.koi.find(id, managed=False); return self.project(self.id(a['folder']), a['folder']), self.worker(a, s)

    def base(self, folder, sid):
        """Where the work of a conversation without its own copy began, if Koi wrote it down."""
        return sid and ((self.read(self.id(folder)) or {}).get('bases') or {}).get(sid)

    # ---- what the page asks
    def changes(self, id, since=None):
        p, a = self.both(id)
        try: out = review.changes(p, a, since)
        except Refused as e: e.more = {**e.more, 'project': p.id}; raise  # so that Git can be turned on
        saved = p.read(); test, preview = saved.get('test'), saved.get('preview'); state = out['state']; reviewed = review.reviewed(p, a, state)
        if not since: self.show(id, out, reviewed)
        return {**out, 'project': p.id, 'reviewed': reviewed, 'comments': comments.conversation(p, a, state, self.rows(a.sid)) if comments.kept(p, a) else [],
                'test': test and {'cmd': test['cmd'], 'last': run.tested(p, state)}, 'preview': preview and {'cmd': preview['cmd'], 'last': None}, 'scripts': run.scripts(a.folder), 'busy': a.busy, 'behind': self.behind(p, a) if out['own'] else []}

    def rows(self, sid):
        """The agent's own conversation, oldest first. Of a very long one only the last part."""
        path = next(iter((self.koi.home / 'projects').glob(f'*/{sid}.jsonl')), None) if sid else None; out = []
        if not path: return out
        with open(path, 'rb') as f:
            size = os.fstat(f.fileno()).st_size; f.seek(max(0, size - SPOKEN))
            for line in f:
                try: row = json.loads(line)
                except ValueError: continue
                if isinstance(row, dict): out.append(row)
        return out

    def behind(self, p, a):
        """Names of your open files that the agent's copy doesn't have like this."""
        now = repo.status(p.folder); out = []
        for f in now['files']:
            if f['is'] != 'gone' and alike(p.folder, a.folder, f['path']): continue
            out.append(f['path'])
            if len(out) == BEHIND: break
        return out

    def get(self, path, q):
        """(status, answer) for reading. A picture comes as (200, type, bytes)."""
        one = lambda k: q.get(k, [''])[0]
        match path:
            case ['projects', i, 'agents']: return 200, self.koi.projects.who(i)
            case ['projects', i, 'undone']: return 200, change.undone(self.project(i))
            case ['projects', i, 'copies']: p = self.project(i); return 200, {'copies': copies.listed(p, self.workers(p)), 'include': copies.included(p.folder), 'private': copies.private(p.folder)}
            case ['projects', i, 'runs']: p = self.project(i); return 200, {k: seen(run.latest(p.id, k)) for k in ('test', 'preview')}
            case ['agents', i, 'changes']: return 200, self.changes(i, one('since') or None)
            case ['agents', i, 'changes', 'file']: p, a = self.both(i); return 200, review.file(p, a, one('state'), one('path'), one('since') or None, one('long') == '1')
            case ['agents', i, 'changes', 'picture']: p, a = self.both(i); return 200, *review.picture(p, a, one('state'), one('path'), one('side') or 'new')
        return None

    # ---- what a click does
    def post(self, path, b):
        """(status, answer), or None when it is an address of someone else."""
        get = b.get; words = lambda k: str(get(k) or ''); bare = {k: v for k, v in b.items() if k != 'seen'}
        match path:
            case ['agents', i, 'viewed']: p, a = self.both(i); review.viewed(p, a, words('state'), words('path'), get('on') is True); return 200, {}
            case ['agents', i, 'reviewed']: p, a = self.both(i); review.mark(p, a, words('state'), 'ok'); self.want(i); return 200, {'reviewed': review.reviewed(p, a, words('state'))}
            case ['agents', i, 'comments']: return 202, self.comment(i, words('state'), get('comments'))
            case ['projects', i, 'commit' | 'merge' | 'undo' | 'git' as what, 'look']: return 200, change.look(self.project(i), what, bare)
            case ['projects', i, 'commit' | 'merge' | 'undo' | 'git' as what, 'go']:
                p = self.project(i)
                try: return 200, change.go(p, what, bare, words('seen'))
                finally: self.want(*(a['id'] for a in self.workers(p)))
            case ['projects', i, 'who']: repo.introduce(self.project(i).folder, words('name'), words('email')); return 200, {}
            case ['projects', i, 'copies', name, 'look']: p = self.project(i); return 200, copies.look(p, name, self.workers(p))
            case ['projects', i, 'copies', name, 'go']: p = self.project(i); return 200, copies.go(p, name, lambda: self.workers(p), words('seen'))
            case ['projects', i, 'include']: copies.include(self.project(i).folder, get('on') is True); return 200, {}
            case ['projects', i, 'commands']: run.save(self.project(i), get('kind'), get('cmd')); return 200, {}
            case ['projects', i, 'runs', 'test' | 'preview' as kind]:
                p = self.project(i); a = review.place(p, b); ear = Ear(self, p.id, kind, a.id or None); hide = masked(a.folder)
                r = run.test(p, a, line=ear, end=ear.end, hide=hide) if kind == 'test' else run.preview(p, a, line=ear, end=ear.end, ready=ear.news, hide=hide)
                if r.tell is ear: ear.news(r)  # other windows hear of it too
                return 202, {'run': seen(r)}
            case ['projects', i, 'runs', 'stop']:
                p = self.project(i); r = run.find(words('run'))
                if not r or r.project != p.id: raise Refused(404, 'Koi doesn’t know that run any more.')
                r.stop(); r.ended.wait(5); return 200, {'run': seen(r)}
        return None

    def comment(self, i, state, said):
        """Keeps your comments only after the message went out. A second click right after the first one sends nothing again."""
        p, a = self.both(i); same = json.dumps([state, said], sort_keys=True)
        with self.koi.hand(i):
            if self.just.get(i, ('', 0))[0] != same or time.monotonic() - self.just[i][1] > AGAIN:
                message, all = comments.prepare(p, a, state, said); self.koi.send(i, message); self.just[i] = same, time.monotonic()
                try: comments.sent(p, a, all)
                except Refused: raise Refused(507, 'The agent got your comments, but Koi couldn’t save them. Is the disk full?') from None
        self.want(i); return {'comments': comments.conversation(p, a, state, self.rows(a.sid)), 'reviewed': review.reviewed(p, a, state)}

    def workers(self, p): return [a for a in self.koi.agents() if same(a['folder'], p.folder)]
    def names(self, folder): return (self.read(self.id(folder)) or {}).get('copies') or {}

    # ---- the news: how much each agent changed
    def begin(self, tell): self.tell = tell; threading.Thread(target=self.keep_looking, daemon=True).start()
    def want(self, *ids):
        """Looks at these again soon."""
        with self.wake: self.wanted.update(ids); self.wake.notify()

    def follow(self, agents):
        """Every look at all agents: who is new, and whose turn ended. It only makes notes, so the news never wait."""
        ids = {a['id'] for a in agents}; soon = [a['id'] for a in agents if a['state'] != 'unknown' and (a['id'] not in self.states or a['state'] != 'work' == self.states[a['id']])]
        self.states = {a['id']: a['state'] for a in agents if a['state'] != 'unknown'}
        for kept in (self.live, self.looked, self.just): [kept.pop(i, None) for i in list(kept) if i not in ids]
        for a in agents: a['changed'] = self.live.get(a['id'])
        if soon and self.tell: self.want(*soon)

    def keep_looking(self):
        """One at a time, and each agent at most every few seconds."""
        while True:
            with self.wake:
                due = {i: self.looked.get(i, -EVERY) + EVERY - time.monotonic() for i in self.wanted}; first = min(due, key=due.get, default=None)
                if first is None or due[first] > 0: self.wake.wait(due.get(first)); continue
                self.wanted.discard(first); self.looked[first] = time.monotonic()
            try: self.look(first)
            except Refused: self.show(first)  # no git, or it has closed
            except Exception as e: print('koi: could not look at the changes:', repr(e), file=sys.stderr)

    def look(self, i):
        a, s = self.koi.find(i, managed=False)
        if not self.koi.permitted(a['folder']): return  # an agent from a terminal can be anywhere
        p, w = self.both(i); out = review.changes(p, w); self.remember(p, a, s, out['from']); self.show(i, out, review.reviewed(p, w, out['state']))

    def remember(self, p, a, s, start):
        """Where its work began and which conversation it was, for when it has closed."""
        def how(saved):
            if a['copy']: mine = saved.setdefault('copies', {}).setdefault(a['copy']['name'], {}); mine.update(name=a['name'], **({'sid': s.sid} if s and s.sid else {})); mine.setdefault('base', start)
            elif s and s.sid and s.base: saved.setdefault('bases', {}).setdefault(s.sid, s.base)
        p.change(how)

    def show(self, i, out=None, reviewed=None):
        now = out and out['files'] and {'state': out['state'], 'files': len(out['files']), 'add': out['add'], 'cut': out['cut'], 'reviewed': reviewed['is']} or None
        if self.live.get(i) == now: return
        self.live[i] = now; self.tell and self.tell('changes', {'agent': i, 'changed': now})


class Ear:
    """Tells the open pages about one run. Its lines go out together a few times a second, and none comes twice."""
    def __init__(self, reviews, project, kind, agent): self.reviews, self.about, self.agent, self.sent, self.waits, self.lock = reviews, {'project': project, 'kind': kind}, agent, 0, False, threading.RLock(); self.last = None
    def say(self, kind, data): self.reviews.tell and self.reviews.tell(kind, {**self.about, **data})
    def __call__(self, run, line):
        with self.lock:
            if not self.waits: self.waits = True; t = threading.Timer(.25, self.flush, (run,)); t.daemon = True; t.start()
    def flush(self, run):
        with self.lock:
            self.waits = False; lines, count = run.after(self.sent, SHOWN)
            if lines: self.sent = count; self.say('runLine', {'run': run.id, 'lines': lines, 'count': count})
    def news(self, run):
        with self.lock: view = seen(run); self.sent = view['count']; self.say('runState', {'run': view, 'last': self.last})
    def end(self, run, last=None): self.last = last; self.news(run)


def seen(r): return r and {**r.view(), 'agent': getattr(r.tell, 'agent', None)}


KEYS = re.compile(r'\b(sk-(?:ant-)?[A-Za-z0-9_-]{16,}|gh[opsu]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16}|xox[abpr]-[A-Za-z0-9-]{10,})')
NAMED = re.compile(r'(?:export\s+)?(\w*(?:KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH|DSN|URL|URI)\w*)\s*=\s*(.*)', re.I)
def masked(folder):
    """Hides keys in what a command prints: the values from the .env files of its folder, and words that look like a key."""
    values = set()
    for f in sorted(Path(folder).glob('*.env*')):
        if not repo.secret(f.name) or repo.at(folder, f.name) != 'file' or f.stat().st_size > 1 << 20: continue
        for line in f.read_text(errors='replace').splitlines():
            if m := NAMED.fullmatch(line.strip()): v = m[2].strip(); v = v[1:-1] if len(v) > 1 and v[0] == v[-1] in '\'"' else v.split(' #')[0].strip(); len(v) >= 8 and '//localhost' not in v and '//127.0.0.1' not in v and values.add(v)
    all = re.compile('|'.join(map(re.escape, sorted(values, key=len, reverse=True)))) if values else None
    known = leaks.Hider(); return lambda line: known(KEYS.sub('•••', repo.hide(all.sub('•••', line) if all else line)))


def stop():
    """Koi stops: tests and previews end with it. An update waits only five seconds for the old helper."""
    run.stop_all(wait=2)


def alike(one, other, path):
    """Whether both folders have the same file there. Links are never followed."""
    if repo.at(one, path) != 'file' or repo.at(other, path) != 'file': return False
    a, b = Path(one, path), Path(other, path)
    try: return a.stat().st_size == b.stat().st_size and a.read_bytes() == b.read_bytes()
    except OSError: return False
