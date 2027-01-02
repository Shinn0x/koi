"""The task boards. Koi keeps them in its own folder, and only Koi writes them. Tasks get agents here, and move to Review by themselves when their agent has finished."""
import concurrent.futures, copy, json, os, re, secrets, shutil, threading, time, uuid
from refused import Refused
import copies, repo

VERSION, TASKS, TITLE, DETAIL, ROOM = 1, 500, 200, 5000, 60  # ROOM: a chat that is fuller than this (in percent) is only suggested when no other agent is free
COLUMNS = ('todo', 'doing', 'review', 'done')
HOW = ('default', 'acceptEdits', 'auto')  # what agents of a project may do without asking. Never a mode that skips the checks
SHOWN = ('name', 'mode', 'kind', 'folder', 'github', 'tasks', 'restored', 'archived')  # what the board shows. rev only goes up when one of these changed
ANY = object()  # Koi's own changes don't wait for a rev
EARLIER = 'Koi opened an earlier save. The newest one was damaged. Check the last thing you changed.'
BROKEN = 'These tasks can’t be opened. Their saved file is damaged.'
NEWER = 'These tasks were saved by a newer Koi. Update Koi to change them.'
MOVED = 'There is no folder here any more. Your tasks are safe.'
ARCHIVED = 'This project is in the archive. Reopen it first.'
now = lambda: int(time.time() * 1000)


# ---------------------------------------------------------------- files that survive a crash
def put(path, words):
    """A whole new file first, then it takes the place of the old one."""
    new = path.with_name(path.name + '.new')
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write(words); f.flush(); os.fsync(f.fileno())
    os.replace(new, path)


def save(path, data):
    """Keeps the last save as .bak. The file itself is there and whole at every moment."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700); back = path.with_name(path.name + '.bak')
    if path.exists(): old = back.with_name(back.name + '.new'); shutil.copyfile(path, old); old.chmod(0o600); os.replace(old, back)
    put(path, json.dumps({**data, 'v': VERSION}))


def load(path, good):
    """(data, None), or with 'earlier' when only the last save could be read, 'newer', or 'broken' without data. A broken file is kept beside it, never deleted."""
    back = path.with_name(path.name + '.bak')
    for p in (path, back):
        try: data = json.loads(p.read_text())
        except FileNotFoundError: continue
        except OSError: return None, 'broken'  # not the file's fault, so it stays where it is
        except ValueError: data = None
        if isinstance(data, dict) and isinstance(data.get('v'), int) and data['v'] > VERSION: return data, 'newer'
        if isinstance(data, dict) and data.get('v') == VERSION and good(data):
            if p is path: return data, None
            put(path, json.dumps(data)); return data, 'earlier'
        p.replace(p.with_name(f'{p.name}.broken-{now()}'))
    return None, 'broken'


def how(d): return d.get('mode') if d.get('mode') in HOW else None
def cleaned(task): return {'detail': '', 'docs': [], 'agent': None, 'wait': None, 'from': None, 'turns': 0, 'note': '', 'at': 0, **task}
def good_board(d):
    a_text = lambda t, *keys: all(isinstance(t.get(k), str) for k in keys)
    return a_text(d, 'id', 'name', 'folder') and type(d.get('rev')) is int and isinstance(d.get('tasks'), list) and all(isinstance(t, dict) and a_text(t, 'id', 'title') and t.get('col') in COLUMNS and isinstance(t.get('detail', ''), str) and isinstance(t.get('docs', []), list) and all(isinstance(x, dict) and a_text(x, 'id', 'name') for x in t.get('docs', [])) and (t.get('agent') is None or isinstance(t['agent'], dict) and a_text(t['agent'], 'sid', 'name')) and (t.get('wait') is None or isinstance(t['wait'], dict) and a_text(t['wait'], 'id', 'sid', 'name')) for t in d['tasks'])


def a_task(title, detail='', col='todo', docs=()):
    title, detail = ' '.join(title.split()) if isinstance(title, str) else '', detail.strip() if isinstance(detail, str) else ''
    if not title: raise Refused(400, 'Give the task a title.', field='title')
    if len(title) > TITLE: raise Refused(400, 'That title is too long.', field='title')
    if len(detail) > DETAIL: raise Refused(400, 'That text is too long.', field='detail')
    return cleaned({'id': f't-{secrets.token_hex(3)}', 'title': title, 'detail': detail, 'docs': list(docs), 'col': col, 'at': now()})


class Boards:
    """Every board, read once and then kept in memory. where is a small file beside each one, so a damaged board still knows its name and folder."""
    ID = re.compile(r'p-[0-9a-f]{8}')
    def __init__(self, folder, view): self.folder, self.view, self.found, self.ready, self.reading = folder, view, None, False, threading.Lock()

    def all(self):
        if self.ready: return self.found
        with self.reading:  # whoever comes meanwhile waits, and never gets half of them
            if self.ready: return self.found
            self.found = {}
            for id in sorted({p.name[:10] for p in self.folder.glob('p-*') if self.ID.fullmatch(p.name[:10]) and p.name[10:] in ('.json', '.json.bak', '.where')} if self.folder.is_dir() else ()): self.read(id)
            self.ready = True
        return self.found

    def file(self, id, end='.json'): return self.folder / f'{id}{end}'
    def read(self, id):
        d, trouble = load(self.file(id), good_board)
        if trouble == 'newer' and not good_board(d): d = {'rev': 0, 'name': 'A newer board', 'folder': '', **{k: v for k, v in d.items() if k in ('name', 'folder') and isinstance(v, str)}, 'tasks': []}
        if trouble == 'broken':
            try: w = json.loads(self.file(id, '.where').read_text()); w = {k: w[k] for k in ('name', 'folder', 'kind', 'at')}
            except (OSError, ValueError, KeyError, TypeError): w = {'name': 'A damaged board', 'folder': '', 'kind': None, 'at': now()}; put(self.file(id, '.where'), json.dumps(w))  # or it would be gone after the next start
            d = {**w, 'rev': 0, 'tasks': []}
        d = {'kind': None, 'github': None, 'at': 0, **d, 'id': id, 'tasks': [cleaned(t) for t in d['tasks']]}
        if trouble == 'earlier': d['restored'] = True; trouble = None; d = self.kept(d)
        self.found[id] = (d, trouble)

    def kept(self, d):
        try: self.write(d)
        except Refused: pass  # it is in memory, and the next change saves it
        return d

    def write(self, d):
        try:
            self.folder.mkdir(parents=True, exist_ok=True, mode=0o700); place = {k: d[k] for k in ('name', 'folder', 'kind', 'at')}; had = self.found.get(d['id'])
            if not had or {k: had[0].get(k) for k in place} != place: put(self.file(d['id'], '.where'), json.dumps(place))
            save(self.file(d['id']), d)
        except OSError: raise Refused(507, 'Koi couldn’t save that. Is the disk full?') from None

    def get(self, id):
        if id not in self.all(): raise Refused(404, 'Koi doesn’t know that project.')
        return self.found[id]

    def at(self, folder):
        """The board of a folder, or None."""
        real = os.path.realpath(folder); return next((id for id, (d, _) in list(self.all().items()) if d['folder'] and os.path.realpath(d['folder']) == real), None)

    def add(self, name, folder, kind=None, tasks=(), id=None):
        d = {'id': id or f'p-{secrets.token_hex(4)}', 'rev': 1, 'name': name, 'kind': kind, 'folder': str(folder), 'github': None, 'tasks': [a_task(t['title'][:TITLE], t['detail'][:DETAIL]) for t in tasks], 'at': now()}
        self.all(); self.write(d); self.found[d['id']] = (d, None); return d['id']

    def change(self, id, rev, how):
        """how(board) changes a copy, and only when that is saved it counts."""
        d, trouble = self.get(id)
        if trouble: raise Refused(409, {'broken': BROKEN, 'newer': NEWER}[trouble], why=trouble, project=self.view(id))
        if rev is not ANY and (type(rev) is not int or rev != d['rev']): raise Refused(409, 'The board changed in the meantime. Look at it, then try again.', why='rev', project=self.view(id))
        if rev is not ANY and d.get('archived'): raise Refused(409, ARCHIVED, why='archived', project=self.view(id))  # a click on an old page
        new = copy.deepcopy(d); out = how(new)
        if any(new.get(k) != d.get(k) for k in SHOWN): new['rev'] = d['rev'] + 1
        if new != d: self.write(new); self.found[id] = (new, None)
        return out

    def rebuild(self, id, folder, tasks):
        d = {**self.get(id)[0], 'folder': str(folder)}
        if d['name'] == 'A damaged board': d['name'] = os.path.basename(str(folder))
        self.add(d['name'], folder, d['kind'], tasks, id)

    def forget(self, id):
        """Off the page. The file is put aside, not deleted."""
        self.get(id); aside = self.folder / 'forgotten'; aside.mkdir(exist_ok=True, mode=0o700)
        for p in self.folder.glob(f'{id}.*'): p.replace(aside / p.name)
        del self.found[id]

    def erase(self, id):
        """Only for one that Koi made a moment ago, when the step after it failed."""
        for end in ('.json', '.json.bak', '.where'): self.file(id, end).unlink(missing_ok=True)
        self.found.pop(id, None)


# ---------------------------------------------------------------- tasks and their agents
def came_out(result):
    """One line about a result."""
    files = [f['name'] for f in result['files']]; rest = len(files) - 1
    if files: return f"Changed {files[0]}" + (f" and {rest} more file{'s' if rest > 1 else ''}" if rest else '')
    return next((l.strip().lstrip('#*->• ').replace('**', '').replace('`', '') for l in result['text'].splitlines() if l.strip()), '')[:200]


def still(a):
    """Whether an agent isn't finished: it works, asks, starts, or sleeps until a usage limit is over."""
    return a['state'] != 'rest' or bool(a.get('asleep') and a['asleep']['wakes'])


def agent_name(title): return ''.join(c if c.isprintable() else ' ' for c in title).strip().lstrip('- ')[:80] or 'Task'


class Work:
    """Koi's lock is held for everything here, except while Koi types into an agent."""
    def __init__(self, koi, boards): self.koi, self.boards, self.live, self.removed, self.due, self.going = koi, boards, {}, {}, [], False  # removed: where a task was, for Undo. due: tasks that waited, and whose agent is free now

    # ---- every second
    def follow(self, agents):
        """Looks how the agents of all tasks are doing, and moves the tasks that are finished."""
        by, talks = {a['id']: a for a in agents}, {a['conversation']: a for a in agents if a['managed'] and a.get('conversation')}; self.live, self.due = {}, []; waits = []
        for id, (d, trouble) in list(self.boards.all().items()):
            if trouble: continue
            changes, failed = {}, []
            for t in d['tasks']:
                who, wait = t['agent'], t.get('wait')
                if wait and not d.get('archived'):
                    if a := by.get(wait['id']) or talks.get(wait['sid']): waits.append((id, t['id'], a))
                    else: changes[t['id']] = {'wait': None, 'note': f"{wait['name']} has closed. Choose another agent for this task."}
                if not who: continue
                a = by.get(who.get('id')) or talks.get(who['sid']); state, new = self.step(t, who, a); self.live[t['id']] = state
                if a and who.get('now') and t['col'] in ('doing', 'review'): a['task'] = {'project': id, 'id': t['id'], 'title': t['title']}
                if new: changes[t['id']] = new
                if a and a.get('failed'): failed.append(a['id'])
            if changes:
                def move(board):
                    for t in board['tasks']: t.update(changes.get(t['id'], {}))
                try: self.boards.change(id, ANY, move); [self.koi.tmux.kill(i) for i in failed]
                except Refused: pass  # the disk is full: next second again
        taken = set()
        for id, tid, a in waits:
            if a['id'] not in taken and self.ready(a): taken.add(a['id']); self.due.append((id, tid, a['id']))

    def asks(self, a):
        """Whether its last answer ends with a question to you. A task isn't an answer to that. It is settled when you write to it, or mark that work as done."""
        r = a.get('result'); return bool(r and r['asks']) and a['state'] == 'rest' and self.koi.settled.get(a['id']) != r['n']

    def ready(self, a):
        """Whether it can take a task now. One that you stopped in the middle of a task isn't done with it."""
        mine = a.get('task'); return a['managed'] and a['state'] == 'rest' and not a['asleep'] and not a['queue'] and not self.asks(a) and not (mine and self.task(mine['project'], mine['id'])['col'] == 'doing')

    def go_on(self):
        """Starts the tasks that waited. Typing to an agent takes a moment, so nobody waits for it."""
        if self.due and not self.going and self.koi.starts.act: self.going = True; threading.Thread(target=self.begin_due, args=(self.due,), daemon=True).start()

    def begin_due(self, due):
        try:
            for id, tid, agent in due:
                try: self.start(id, tid, ANY, agent)
                except Refused as e:
                    with self.koi.lock:
                        if (t := self.task(id, tid))['col'] == 'todo' and not t.get('wait'): self.set(id, tid, note=str(e))  # it was tried. Otherwise something else was faster, and it waits on
        except Refused: pass  # the task or its board is gone
        finally: self.going = False

    def step(self, t, who, a):
        """(how its agent is, what changes in the saved task). A task is finished when its agent rests with an answer that it didn't have before."""
        agent = dict(who); new = {}; doing = t['col'] == 'doing'
        if a and doing and a.get('failed'):  # it never started. The reason stays on the task
            if a['again']: return 'closed', {'note': a['failed'], 'agent': {**agent, 'left': True}}
            return 'closed', {'col': 'todo', 'agent': None, 'from': None, 'turns': 0, 'note': a['failed'], 'at': now()}
        if not a:
            if doing and who.get('id') and not who.get('left'): agent['left'] = True; new['note'] = self.koi.last_step(who['sid']) or t['note']
            state = 'closed'
        else:
            agent.pop('left', None); agent['id'] = a['id']; agent['sid'] = a.get('conversation') or who['sid']
            s = (self.koi.known.get(a['id']) or (None, None))[1]; result, state = a.get('result'), {'unknown': 'starting'}.get(a['state'], a['state'])
            if nap := a.get('asleep'): state = 'asleep' if nap['wakes'] else 'limit'  # it goes on where it stopped, so nobody has to say so
            elif state == 'rest' and s and not result and (s.story.cut or s.story.broke): state = 'stopped'
            fresh = state == 'rest' and result and result['n'] != who.get('mark') and not a.get('queue') and not a.get('testing')  # its tests still run, so it isn't finished
            if who.get('now') and t['col'] in ('doing', 'review'):
                if fresh: agent['mark'] = result['n']; new.update(turns=t['turns'] + 1, note=came_out(result)); new.update({'col': 'review', 'at': now()} if doing else {})
                elif not doing and state in ('work', 'need') and s and not s.facts.end: new.update(col='doing', at=now())  # you wrote to it, so it works on it again
        if agent != who: new['agent'] = agent
        return state, new

    def waiting(self):
        """Whether anything has to be looked at while no page is open. What happens to the others can still be seen later."""
        return any(t.get('wait') or t['col'] == 'doing' and t['agent'] and not t['agent'].get('left') for d, trouble in self.boards.all().values() if not trouble for t in d['tasks'])

    def shown(self, t):
        who = t['agent']; return {**{k: t[k] for k in ('id', 'title', 'detail', 'docs', 'col', 'from', 'turns', 'note', 'at')}, 'agent': who and {'id': who.get('id'), 'sid': who['sid'], 'name': who['name'], 'state': self.live.get(t['id'], 'starting' if t['col'] == 'doing' else 'closed'), 'now': bool(who.get('now'))}, 'wait': t.get('wait') and {k: t['wait'][k] for k in ('id', 'name')}}

    # ---- helpers for what the page asks
    def task(self, id, tid):
        t = next((t for t in self.boards.get(id)[0]['tasks'] if t['id'] == tid), None)
        if not t: raise Refused(404, 'That task isn’t on the board any more.', project=self.boards.view(id))
        return t

    def begin(self, id, tid, rev):
        """Fresh news about all agents, then the task as it is now. The rev is checked first: news of this very moment isn't the page's fault."""
        self.boards.change(id, rev, lambda d: None); agents = self.koi.agents(); self.follow(agents); return self.task(id, tid), {a['id']: a for a in agents}

    def set(self, id, tid, **new):
        if new.get('col', 'todo') != 'todo': new['wait'] = None
        def how(d):
            t = next(t for t in d['tasks'] if t['id'] == tid)
            if (sid := (new.get('agent') or {}).get('sid')) and new['agent'].get('now'):  # an agent has one task at a time
                for other in d['tasks']:
                    if other['agent'] and other['agent']['sid'] == sid: other['agent']['now'] = False
            t.update(new)
        self.boards.change(id, ANY, how)

    def folder(self, id):
        d = self.boards.get(id)[0]
        if not os.path.isdir(d['folder']): raise Refused(404, MOVED, why='moved')
        return d['folder']

    def clash(self, folder, agents, but=None):
        """Agents that work in this folder itself right now. One in its own copy disturbs nobody."""
        real = os.path.realpath(folder); return [{'id': a['id'], 'name': a['name'], 'task': (a.get('task') or {}).get('id')} for a in agents.values() if a['id'] != but and not a['copy'] and (a['state'] != 'rest' or a.get('asleep') and a['asleep']['wakes']) and os.path.realpath(a['folder']) == real]

    def free_for(self, t, agents, at):
        """The agent of this task has no other work."""
        a = agents.get(t['agent'].get('id')); other = a and a.get('task')
        if other and other['id'] != t['id'] and self.task(at, other['id'])['col'] == 'doing': raise Refused(409, f"Its agent works on {other['title']} now. Wait until that is finished.")
        return a

    def words(self, t, folder):
        read = [f for f in ('CLAUDE.md', 'docs/PLAN.md') if os.path.isfile(os.path.join(folder, f))]
        return f"Task: {t['title']}\n" + (f"\n{t['detail']}\n" if t['detail'] else '') + self.koi.documents.told(t['docs']) + '\n' + (f"Read {' and '.join(read)}. " if read else '') + 'Do only this task. Don’t commit or push. When you are done, say what you did and how to check it.'

    def tell(self, id, before, agent, text, first=None):
        """Types to an agent, without Koi's lock. When that doesn't work, the task goes back to where it was."""
        try: self.koi.send(agent, text + (first() if first else ''))
        except Refused:
            with self.koi.lock: self.set(id, before['id'], **{k: before[k] for k in ('col', 'agent', 'from', 'at', 'note')})
            raise

    # ---- what the page asks
    def add(self, id, rev, title, detail, docs=None):
        def how(d):
            if len(d['tasks']) >= TASKS: raise Refused(409, f'There are already {TASKS} tasks on this board.')
            d['tasks'].append(new)
        new = a_task(title, detail, docs=self.koi.documents.chosen(docs))
        with self.koi.lock: self.boards.change(id, rev, how); return new['id']

    def edit(self, id, tid, rev, title, detail, docs=None):  # docs None: they stay as they are
        new = a_task(title, detail, docs=self.koi.documents.chosen(docs))
        with self.koi.lock: self.boards.change(id, rev, lambda d: None); self.task(id, tid); self.set(id, tid, title=new['title'], detail=new['detail'], **({} if docs is None else {'docs': new['docs']}))

    def start(self, id, tid, rev, agent=None, together=False, mode=None, model=None, own=True):
        with self.koi.lock:
            t, agents = self.begin(id, tid, rev); folder = self.folder(id); before = copy.deepcopy(t)
            if t['col'] != 'todo': raise Refused(409, 'This task isn’t in To do any more.', project=self.boards.view(id))
            if agent is not None:
                a = agents.get(agent) if isinstance(agent, str) else None
                if not a: raise Refused(404, 'That agent has closed.')
                if os.path.realpath(a['folder']) != os.path.realpath(folder): raise Refused(409, 'That agent works in another folder.')
                if a['asleep']: raise Refused(409, 'That agent is asleep because of a usage limit. Choose another one.')
                if self.asks(a): raise Refused(409, f"{a['name']} asked you something. Answer it first, or choose another agent.", why='asks')
                if not self.ready(a): raise Refused(409, 'That agent isn’t free. Choose one that rests, or start a new one.')
            alone = a['copy'] if agent else own and self.koi.can_copy(folder)
            if not together and not alone and (others := self.clash(folder, agents, agent)): raise Refused(409, f"{others[0]['name']} is still being worked on in this folder. Two agents can overwrite each other’s files." if others[0]['task'] else f"{others[0]['name']} is still working in this folder. Two agents can overwrite each other’s files.", why='together', agents=others)
            who = {'id': agent, 'sid': a['conversation'], 'name': a['name'], 'mark': (a['result'] or {}).get('n'), 'now': True} if agent else {'id': None, 'sid': str(uuid.uuid4()), 'name': agent_name(t['title']), 'mark': None, 'now': True}
            head = repo.run(['rev-parse', '-q', '--verify', 'HEAD'], a['copy']['path'] if agent and a['copy'] else folder).stdout.strip() or None; text = self.words(t, folder)
            self.set(id, tid, col='doing', agent=who, at=now(), note='', turns=0, **{'from': head})  # written down first, so a second click finds it taken
            if not agent: return self.open(id, before, who, lambda: self.koi.start(folder, text, self.boards.get(id)[0]['kind'], mode=mode or how(self.boards.get(id)[0]) or 'default', model=model, name=who['name'], sid=who['sid'], copy=own))
        self.tell(id, before, agent, text, a['copy'] and (lambda: self.newest(id, tid, a['copy']['path'])))

    def newest(self, id, tid, path):
        if not copies.catch_up(self.koi.reviews.project(id), path): return ''
        with self.koi.lock: self.set(id, tid, **{'from': copies.head(path)})
        return '\n\nYour copy of the project has newer files now, so read them again before you change them.'

    def wait(self, id, tid, rev, agent):
        """The task starts by itself when this agent is free. None: it doesn't wait any more."""
        with self.koi.lock:
            t, agents = self.begin(id, tid, rev)
            if t['col'] != 'todo': raise Refused(409, 'This task isn’t in To do any more.', project=self.boards.view(id))
            if agent is None: return self.set(id, tid, wait=None)
            a = agents.get(agent) if isinstance(agent, str) else None
            if not a or not a['managed']: raise Refused(404, 'That agent has closed.')
            if os.path.realpath(a['folder']) != os.path.realpath(self.folder(id)): raise Refused(409, 'That agent works in another folder.')
            sid = a.get('conversation') or next((x['agent']['sid'] for x in self.boards.get(id)[0]['tasks'] if x['agent'] and x['agent'].get('id') == a['id']), '')  # one that just started hasn't said its conversation yet
            self.set(id, tid, wait={'id': a['id'], 'sid': sid, 'name': a['name']}, note='')

    def rule(self, id, rev, mode):
        """What the agents of this project may do without asking, for those that are here and for new ones. None: nothing was chosen, and every agent keeps what it has.
        One that only plans goes on planning. changed: what they had before. later: those that get it when their terminal is free."""
        if mode is not None and mode not in HOW: raise Refused(400, 'Koi doesn’t offer that choice.')
        with self.koi.lock:
            self.boards.change(id, rev, lambda d: d.update(mode=mode)); folder = self.boards.get(id)[0]['folder']; real = os.path.realpath(folder)
            mine = [a for a in self.koi.crew(real) if mode and a.get('mode') != 'plan']
        def one(a):
            try: return a, self.koi.choose_mode(a['id'], mode), None
            except Refused as e: return a, None, str(e)
        with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, mine))  # every agent has its own terminal
        return {'changed': [{'id': a['id'], 'was': a.get('modeNext') or a['mode']} for a, r, _ in done if r and mode != (a.get('modeNext') or a['mode'])], 'later': [a['id'] for a, r, _ in done if r and r['next']], 'failed': [{'id': a['id'], 'name': a['name'], 'why': why} for a, r, why in done if not r]}

    def who(self, id):
        """The agents of this project, for its next task. free: it can begin now. left: something of it waits for you, 'review' or 'changes'. tidy: all its tasks are done and nothing is left.
        asks: its last answer ends with a question to you.
        best: one that is free. First those with nothing left and room in their chat, but any of them before a new agent. None: nobody is free. Koi's lock isn't held while git runs."""
        with self.koi.lock:
            real = os.path.realpath(self.folder(id)); agents = self.koi.agents(); self.follow(agents); tasks = copy.deepcopy(self.boards.get(id)[0]['tasks']); free = {a['id'] for a in agents if self.ready(a)}; asks = {a['id'] for a in agents if self.asks(a)}
        out = []; waited = {t['wait']['id'] for t in tasks if t.get('wait')}; project = None
        for a in agents:
            if not a['managed'] or a.get('draft') or os.path.realpath(a['folder']) != real: continue
            mine = [t for t in tasks if t['agent'] and t['agent']['sid'] == a.get('conversation')]; left = 'review' if any(t['col'] == 'review' for t in mine) else None
            if not left and a['copy'] and a['id'] in free: project = project or self.koi.reviews.project(id); left = 'changes' if copies.holds(project, a['copy']['path']) else None
            out.append({'id': a['id'], 'name': a['name'], 'free': a['id'] in free, 'asks': a['id'] in asks, 'left': left, 'percent': (a.get('context') or {}).get('percent'), 'task': (a.get('task') or {}).get('title') if a['id'] not in free else None,
                        'tidy': a['id'] in free and not left and a['id'] not in waited and bool(mine) and all(t['col'] == 'done' for t in mine)})
        good = [a for a in out if a['free'] and a['id'] not in waited]; rank = lambda a: (a['left'] is not None, (a['percent'] or 0) >= ROOM, a['percent'] or 0)
        return {'agents': out, 'best': min(good, key=rank)['id'] if good else None}

    def open(self, id, before, who, start):
        """Starts the agent of a task, and puts the task back if that doesn't work."""
        try: name = start()
        except BaseException: self.set(id, before['id'], **{k: before[k] for k in ('col', 'agent', 'from', 'at', 'note', 'turns')}); raise
        who = {k: v for k, v in who.items() if k != 'left'}; self.set(id, before['id'], agent={**who, 'id': name}); self.live[before['id']] = 'starting'; return name

    def again(self, id, before, who, folder, text):
        """Opens the conversation of a closed agent, with something to say. If nothing was ever said in it, it begins anew."""
        def start():
            try: return self.koi.resume(who['sid'], task=text)
            except Refused as e:
                if e.status != 404 or not os.path.isdir(folder): raise
            who['sid'], who['mark'] = str(uuid.uuid4()), None; t = self.task(id, before['id'])
            return self.koi.start(folder, self.words(t, folder) + ('' if text == GO else f'\n\n{text}'), self.boards.get(id)[0]['kind'], name=who['name'], sid=who['sid'])
        return self.open(id, before, who, start)

    def go(self, id, tid, rev):
        with self.koi.lock:
            t, agents = self.begin(id, tid, rev); folder = self.folder(id); before = copy.deepcopy(t)
            if t['col'] != 'doing': raise Refused(409, 'This task isn’t in Doing any more.', project=self.boards.view(id))
            if self.live[tid] not in ('stopped', 'closed'): raise Refused(409, 'Its agent is still there.')
            a = self.free_for(t, agents, id); who = {**t['agent'], 'now': True}
            if not a: return self.again(id, before, who, folder, GO)
            self.set(id, tid, agent=who)
        self.tell(id, before, a['id'], GO)

    def back(self, id, tid, rev, text):
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write what should change first.', field='text')
        with self.koi.lock:
            text = self.koi.message(text); t, agents = self.begin(id, tid, rev); folder = self.folder(id); before = copy.deepcopy(t)
            if t['col'] != 'review' or not t['agent']: raise Refused(409, 'This task isn’t in Review any more.', project=self.boards.view(id))
            a = self.free_for(t, agents, id); who = {**t['agent'], 'now': True}
            if a and a['result']: who['mark'] = a['result']['n']
            self.set(id, tid, col='doing', agent=who, at=now())
            if not a: return self.again(id, before, who, folder, text)
        self.tell(id, before, a['id'], text)

    def idle(self, tid):
        if self.live.get(tid) == 'asleep': raise Refused(409, 'Its agent is asleep and goes on later. Choose “Don’t continue” first.', why='asleep')
        if self.live.get(tid) in ('work', 'need', 'starting'): raise Refused(409, 'Its agent is still working. Stop it first.', why='working')

    def move(self, id, tid, rev, to):
        if to not in ('todo', 'review', 'done'): raise Refused(400, 'Koi doesn’t know that column.')
        with self.koi.lock:
            t, agents = self.begin(id, tid, rev)
            if t['agent'] and t['agent'].get('now'): self.idle(tid)
            if to == 'review' and not t['agent']: raise Refused(409, 'This task has no agent yet. Start it first.')
            if to == t['col']: return
            if to == 'todo': return self.set(id, tid, col=to, at=now(), agent=None, note='', turns=0, **{'from': None})
            who = t['agent']; a = who and agents.get(who.get('id')); self.set(id, tid, col=to, at=now(), **({'agent': {**who, 'mark': a['result']['n']}} if a and a['result'] else {}))
            if a and a['result']: self.koi.tmux.settle(a['id'], to == 'done' and a['result']['n'])

    def order(self, id, tid, rev, before):
        """Your own order. before: the task that comes after it, or None for the end."""
        def how(d):
            t = self.task(id, tid); rest = [x for x in d['tasks'] if x['id'] != tid]
            if before == tid: return
            if before is not None and not any(x['id'] == before for x in rest): raise Refused(404, 'That task isn’t on the board any more.', project=self.boards.view(id))
            at = next((n for n, x in enumerate(rest) if x['id'] == before), len(rest)); d['tasks'] = [*rest[:at], next(x for x in d['tasks'] if x['id'] == t['id']), *rest[at:]]
        with self.koi.lock: self.boards.change(id, rev, how)

    def adopt(self, id, rev, agent):
        """Puts an agent that is already there on the board, with what it is doing. Nothing is typed. When it has finished, its task goes to Review by itself."""
        with self.koi.lock:
            self.boards.change(id, rev, lambda d: None); folder = self.folder(id); agents = self.koi.agents(); self.follow(agents); a = next((a for a in agents if a['id'] == agent), None)
            if not a: raise Refused(404, 'That agent has closed.')
            if os.path.realpath(a['folder']) != os.path.realpath(folder): raise Refused(409, 'That agent works in another folder.')
            if a.get('task'): raise Refused(409, 'That agent already has a task on a board.')
            if not self.take_in(id, [a]): raise Refused(409, 'Koi can’t add that agent’s work to Tasks yet. Wait until it has started.')
            self.follow(self.koi.agents())

    def take_in(self, id, agents):
        new = [cleaned({**a_task(agent_name(a['name']), col='doing'), 'agent': {'id': a['id'], 'sid': a['conversation'], 'name': a['name'], 'mark': None, 'now': True}}) for a in agents if a['managed'] and a.get('conversation') and not a.get('task') and not a.get('draft')]
        if new: self.boards.change(id, ANY, lambda d: d['tasks'].extend(new[:max(0, TASKS - len(d['tasks']))]))
        return new

    def remove(self, id, tid, rev):
        with self.koi.lock:
            t, _ = self.begin(id, tid, rev)
            if t['agent'] and t['agent'].get('now'): self.idle(tid)
            at = next(n for n, x in enumerate(self.boards.get(id)[0]['tasks']) if x['id'] == tid); kept = copy.deepcopy(t); self.boards.change(id, ANY, lambda d: d.update(tasks=[t for t in d['tasks'] if t['id'] != tid])); self.removed[id, tid] = at, kept

    def has_more(self, a, but):
        """Whether an agent has a task besides these, in any project: one it did, one it does, or one that waits for it."""
        its = lambda w: bool(w) and (w.get('id') == a['id'] or bool(w.get('sid')) and w['sid'] == a.get('conversation'))
        return any(t['id'] not in but and (its(t['agent']) or its(t.get('wait'))) for d, _ in self.boards.all().values() for t in d['tasks'])

    def remove_with(self, agent, tasks):
        """Tasks were removed, and their agent goes along, because they were all it had. The page asked a moment ago, so this looks again. When it has more to do, everything stays."""
        named = {x for x in tasks if isinstance(x, str)} if isinstance(tasks, list) else set()
        with self.koi.lock:
            agents = self.koi.agents(); self.follow(agents); a = next((a for a in agents if a['id'] == agent), None)
            if not a: raise Refused(404, 'That agent has closed.')
            if still(a): raise Refused(409, f"{a['name']} is still working. Stop it before you remove it.")
            if self.has_more(a, named): raise Refused(409, f"{a['name']} has another task now, so nothing was removed.")
            self.koi.remove(agent); self.let_go(a, tasks, None)

    def let_go(self, a, tasks, project):
        """An agent was removed, and its tasks go along: only the ones that the question on the page named. project: its last agent left, so the rest of them may go too."""
        named = {x for x in tasks if isinstance(x, str)} if isinstance(tasks, list) else set()
        if not named: return
        with self.koi.lock:
            self.follow(self.koi.agents()); mine = lambda t: bool(w := t['agent']) and (w.get('id') == a['id'] or w['sid'] == a.get('conversation')); busy = lambda t: self.live.get(t['id']) in ('work', 'need', 'starting', 'asleep')
            for id, (d, trouble) in list(self.boards.all().items()):
                if trouble or d.get('archived'): continue
                gone = {t['id'] for t in d['tasks'] if t['id'] in named and (mine(t) or id == project and not busy(t))}
                if not gone: continue
                if id == project and len(gone) == len(d['tasks']): self.boards.forget(id)
                else: self.boards.change(id, ANY, lambda d: d.update(tasks=[t for t in d['tasks'] if t['id'] not in gone]))

    def restore(self, id, tid, rev):
        with self.koi.lock:
            if (id, tid) not in self.removed: raise Refused(404, 'Koi can’t bring that task back any more.')
            at, t = self.removed[id, tid]; self.boards.change(id, rev, lambda d: d['tasks'].insert(at, t)); del self.removed[id, tid]; self.follow(self.koi.agents())


GO = 'Go on with this task.'
