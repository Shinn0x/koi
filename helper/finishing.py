"""Finishing a project: the five checks, publishing, the summary and the archive, each under its own address. Nothing in the project's folder changes here."""
import copy, os, re, threading, time
import board, change, check, copies, publish, repo, review, reviewing, run
from repo import Refused

PAST = 20  # old summaries that are kept
now = lambda: int(time.time() * 1000)
s = check.s


class Finishing:
    """Koi's lock is never held here while git or a command runs."""
    def __init__(self, koi): self.koi, self.lock, self.jobs, self.why = koi, threading.Lock(), {}, {}

    def board(self, id):
        with self.koi.lock:
            d, trouble = self.koi.projects.boards.get(id)
            if trouble: raise Refused(409, {'broken': board.BROKEN, 'newer': board.NEWER}[trouble], why=trouble)
            return copy.deepcopy(d)
    def open(self, id):
        """The board, when it isn't in the archive."""
        if (d := self.board(id)).get('archived'): raise Refused(409, board.ARCHIVED, why='archived')
        return d
    def both(self, id): d = self.board(id); return d, self.koi.reviews.project(id)
    def tell(self, id):
        try: self.koi.reviews.tell and self.koi.reviews.tell('check', self.view(id))
        except Refused: pass  # the board is gone, and the page hears of that anyway

    # ---- the checks
    def view(self, id):
        """What Koi knows right now. Looking runs nothing of the project."""
        d, p = self.both(id); saved, agents, job = p.read(), self.koi.reviews.workers(p), self.jobs.get(id); at = {a['copy']['branch']: a for a in agents if a['copy']}
        names = {**{f'worktree-{n}': x['name'] for n, x in (saved.get('copies') or {}).items() if x.get('name')}, **{b: a['name'] for b, a in at.items()}}; checks = []
        for key, look in (('tasks', lambda: check.tasks(d['tasks'])), ('tests', lambda: check.tests(p)), ('secrets', lambda: check.secrets(p)), ('readme', lambda: check.readme(p)), ('committed', lambda: check.committed(p, names))):
            try: checks.append(look())
            except Refused as e: checks.append(check.out(key, 'huh', str(e)))
        if (b := checks[-1].get('branch')) in at: checks[-1]['agent'] = at[b]['id']
        return {'project': id, 'checks': checks, 'now': job and job['now'], 'why': self.why.get(id), 'review': p.id, 'deploy': self.deployed(p), 'sent': saved.get('sent') or {}, 'runs': {k: reviewing.seen(run.latest(p.id, k)) for k in ('test', 'deploy')}}

    def deployed(self, p):
        """The deploy command, and how it ended. One that Koi lost sight of never counts as done."""
        d = copy.deepcopy(p.read().get('deploy'))
        if d and d['last'] and d['last']['is'] == 'started' and not run.running(p.id, 'deploy'): d['last']['is'] = 'unknown'
        return d

    def check(self, id, only=None):
        """Runs your tests, and then looks for keys, because tests can leave files behind."""
        self.open(id); p = self.koi.reviews.project(id); want = [k for k in ('tests', 'secrets') if not only or k in only]
        with self.lock:
            if id in self.jobs: return
            job = self.jobs[id] = {'now': want[0] if want else None, 'stop': threading.Event()}; self.why.pop(id, None)
        threading.Thread(target=self.work, args=(id, p, job, want), daemon=True).start()

    def work(self, id, p, job, want):
        try:
            for key in want:
                if job['stop'].is_set(): break
                job['now'] = key; self.tell(id)
                if key == 'secrets': check.search(p, job['stop'].is_set)
                elif run.command(p, 'test'): self.test(p, job)
        except Refused as e: self.why[id] = str(e)
        except Exception as e: self.why[id] = 'Koi couldn’t finish the check.'; print('koi: check:', repr(e))
        finally: self.jobs.pop(id, None); self.tell(id)

    def test(self, p, job):
        """In the project's folder. A test that already runs for an agent's copy says nothing about it, so that one goes first."""
        while not job['stop'].is_set():
            ear, over = reviewing.Ear(self.koi.reviews, p.id, 'test', None), threading.Event()
            def end(r, last=None): ear.end(r, last); over.set()
            r = run.test(p, review.folder(p), line=ear, end=end, hide=reviewing.masked(p.folder)); mine = r.tell is ear; mine and ear.news(r); wait = over if mine else r.ended
            while not wait.wait(.1):
                if mine and job['stop'].is_set(): r.stop(); wait.wait(10); return
                if not mine and job['stop'].is_set(): return
            if mine: return

    def stop(self, id):
        if job := self.jobs.get(id): job['stop'].set()

    def message(self, id, key): title, text = check.message(self.both(id)[1], key); return {'title': title, 'text': text}
    def fix(self, id, key, text, agent=None, together=False):
        """Your message becomes a task on the board, with your review like every other one. When no agent can start now, the task waits in To do."""
        self.open(id); title = self.message(id, key)['title']; work = self.koi.projects
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write what the agent should do.', field='text')
        with self.koi.lock:
            same = [t for t in self.board(id)['tasks'] if t['title'] == title and t['col'] in ('todo', 'doing')]
            if any(t['col'] == 'doing' for t in same): raise Refused(409, f'An agent already works on “{title}”.', why='there')
            if same: tid = same[0]['id']; work.edit(id, tid, board.ANY, title, text.strip())
            else: tid = work.add(id, board.ANY, title, text.strip())
        why = None
        try: work.start(id, tid, board.ANY, agent, together)
        except Refused as e: why = str(e)
        return {**work.one(id), 'task': tid, 'agent': (work.task(id, tid)['agent'] or {}).get('id'), 'why': why}

    # ---- the summary
    def agents(self, p): return [a for a in self.koi.reviews.workers(p) if a['managed']]
    def leaving(self, p):
        """What closes and what stays when the project goes to the archive."""
        open = repo.status(p.folder); there = []
        try: there = [{'name': c['name'], 'copy': c['copy'], 'dirty': c['dirty'], 'merged': c['merged']} for c in copies.listed(p, self.koi.reviews.workers(p)) if not c['gone']]
        except Refused: pass  # no git, so no copies
        return {'agents': sorted(({'id': a['id'], 'name': a['name']} for a in self.agents(p)), key=lambda a: a['id']), 'files': len(open['files']) if open['ok'] else None, 'copies': there}

    def summary(self, id):
        """Only from the board, git, the README and your clicks. No agent writes any of it."""
        d, p = self.both(id); v = self.view(id); by = {c['key']: c for c in v['checks']}; done = [t['title'] for t in d['tasks'] if t['col'] == 'done']; links = []
        try: readme = check.readme(p); about = check.intro(p)
        except (OSError, Refused): readme, about = {}, ''
        hub = d['github'] and d['github'].get('sent') and d['github']['url'] or self.hub(p)
        if hub: links.append({'name': 'GitHub', 'url': hub})
        if (pr := v['sent'].get('pr')) and pr.get('url'): links.append({'name': 'Pull request', 'url': pr['url']})
        if v['deploy'] and v['deploy']['url'] and v['deploy']['last']: links.append({'name': 'Website', 'url': v['deploy']['url']})
        try: head = repo.Reading(p.folder).head
        except Refused: head = None
        out = {'name': d['name'], 'kind': d['kind'], 'about': about, 'done': done, 'left': len(d['tasks']) - len(done), 'steps': readme.get('steps', ''), 'title': readme.get('title', ''), 'folder': self.koi.tidy(d['folder']), 'links': links, 'commit': head, 'checks': [{x: by[k][x] for x in ('key', 'is', 'text')} for k in check.KEYS]}
        leave = self.leaving(p); return {**out, 'text': words(out), 'leave': leave, 'seen': change.digest(leave), 'archived': d.get('archived')}

    def hub(self, p):
        """The page of the project on GitHub, from where it is sent to."""
        done = repo.run(['config', '--get', 'remote.origin.url'], p.folder); m = re.fullmatch(r'(?:https://(?:[^/@\s]+@)?github\.com/|git@github\.com:|ssh://git@github\.com/)([\w.-]+/[\w.-]+?)(?:\.git)?/?', done.stdout.strip())
        return m and f'https://github.com/{m[1]}'

    # ---- the archive
    def archive(self, id, rev, seen):
        """The mark is saved first, and then the resting agents close. Nothing in the project moves."""
        self.open(id); sum = self.summary(id); p = self.koi.reviews.project(id)
        if run.running(p.id, 'deploy'): raise Refused(409, 'Your deploy command still runs. Wait for it or stop it first.', why='deploy')
        if sum['seen'] != seen: raise Refused(409, 'Something changed while you were looking. Look again.', why='changed', summary=sum)
        self.stop(id); keep = {k: sum[k] for k in ('about', 'done', 'left', 'steps', 'title', 'links', 'checks', 'text')}
        with self.koi.lock:
            agents = self.agents(p)
            if busy := [a for a in agents if a['state'] != 'rest']: raise Refused(409, f"{busy[0]['name']} {dict(need='waits for you', unknown='is just starting').get(busy[0]['state'], 'is still working')}.", why='busy', agent=busy[0]['id'])
            if nap := [a for a in agents if a['asleep'] and a['asleep']['wakes']]: raise Refused(409, f"{nap[0]['name']} is asleep and goes on later. Choose “Don’t continue” first.", why='asleep', agent=nap[0]['id'])
            if {a['id'] for a in agents} != {a['id'] for a in sum['leave']['agents']}: raise Refused(409, 'Something changed while you were looking. Look again.', why='changed', summary=sum)
            self.koi.projects.boards.change(id, rev, lambda d: d.update(archived={'at': now(), 'commit': sum['commit'], 'summary': keep}))
        for kind in ('test', 'preview'):
            if r := run.running(p.id, kind): r.stop()
        still = []
        for a in agents:
            try: self.koi.remove(a['id'])
            except Refused: still.append({'id': a['id'], 'name': a['name']})
        return {**self.koi.projects.one(id), 'still': still}

    def reopen(self, id, rev):
        """The board as you left it. No agent starts by itself."""
        def how(d):
            if not (old := d.pop('archived', None)): raise Refused(409, 'This project is already open.')
            d['past'] = [*d.get('past', []), old][-PAST:]
        with self.koi.lock:
            if rev is not board.ANY and rev != self.board(id)['rev']: raise Refused(409, 'The board changed in the meantime. Look at it, then try again.', why='rev', project=self.koi.projects.boards.view(id))
            self.koi.projects.boards.change(id, board.ANY, how)

    # ---- the addresses
    def get(self, path):
        match path:
            case ['projects', i, 'check'] if board.Boards.ID.fullmatch(i): return 200, self.view(i)
            case ['projects', i, 'check', key, 'message']: return 200, self.message(i, key)
            case ['projects', i, 'summary']: return 200, self.summary(i)
        return None

    def post(self, path, b):
        """(status, answer), or None when it is an address of someone else."""
        get = b.get; bare = {k: v for k, v in b.items() if k not in ('seen', 'line', 'end')}; words = lambda k: get(k) if isinstance(get(k), str) else ''
        match path:
            case ['projects', i, 'check']: only = get('only'); self.check(i, only if isinstance(only, list) else None); return 202, self.view(i)
            case ['projects', i, 'check', 'stop']: self.stop(i); return 200, {}
            case ['projects', i, 'check', key, 'mark']: check.mark(self.both(i)[1], key, get('place'), get('as')); return 200, self.view(i)
            case ['projects', i, 'check', key, 'fix']: return 200, self.fix(i, key, get('text'), get('agent'), get('together') is True)
            case ['projects', i, 'push' | 'pr' | 'deploy' as what, 'look']: self.open(i); return 200, publish.look(self.koi.reviews.project(i), what, bare)
            case ['projects', i, 'push' | 'pr' | 'deploy' as what, 'go']:
                self.open(i); p = self.koi.reviews.project(i)
                if what != 'deploy': return 200, publish.go(p, what, bare, words('seen'))
                ear = reviewing.Ear(self.koi.reviews, p.id, 'deploy', None); id = publish.go(p, what, {**bare, 'line': ear, 'end': ear.end}, words('seen'))['run']; r = run.find(id)
                if r.tell is ear: ear.news(r)
                return 202, {'run': reviewing.seen(r)}
            case ['projects', i, 'deploy']: self.open(i); publish.save_deploy(self.koi.reviews.project(i), get('cmd'), get('url') or ''); return 200, self.view(i)
            case ['projects', i, 'archive']: return 200, self.archive(i, get('rev'), words('seen'))
            case ['projects', i, 'reopen']: self.reopen(i, get('rev')); return 200, self.koi.projects.one(i)
        return None


SIGN = {'ok': '✓', 'you': '✓', 'fix': '!', 'huh': '?', 'old': '?'}
NAMES = {'tasks': 'Tasks are done', 'tests': 'Tests pass', 'secrets': 'No known secrets in git', 'readme': 'README has setup steps', 'committed': 'Everything is committed'}
def words(d):
    """The summary as Markdown, to copy."""
    parts = [f"# {d['name']}", d['about'], '## What was built\n\n' + '\n'.join(f'- {t}' for t in d['done']) if d['done'] else '', f"## How to run it\n\n{d['steps']}" if d['steps'] else '', '## Links\n\n' + '\n'.join(f"- {l['name']}: {l['url']}" for l in d['links']) if d['links'] else '', '## Checks\n\n' + '\n'.join(f"- {SIGN[c['is']]} {NAMES[c['key']]}: {c['text']}" for c in d['checks'])]
    return '\n\n'.join(p for p in parts if p) + '\n'
