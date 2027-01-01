"""An agent's own copy of a project: a git worktree that Claude Code makes in .claude/worktrees, on a branch of its own. Koi only finds, shows and removes them."""
import json, os, re, secrets, stat, time
from pathlib import Path
import change, repo, review, run, system
from repo import Reading, Refused, secret

PLACE = '.claude/worktrees'
PATH = re.compile(rf'(/.+?)/{re.escape(PLACE)}/([^/]+)(?:/.*)?', re.S)
OURS = re.compile(r'koi-[0-9a-f]{6}')
LOCK = re.compile(r'claude (?:agent|session) .{1,255} \(pid (\d{1,10})(?: start .{1,255})?\)')  # what Claude Code writes on a copy that it uses
NAMES = 200  # ignored files that are named before a copy goes
LEAST = 2, 1, 133  # the first Claude Code that can start a copy from your last commit
_known = {}


# ---------------------------------------------------------------- which folder is a copy
def split(path):
    """(the project's folder, the copy's name) as the path says it, or None. It doesn't mean that there is such a copy."""
    m = PATH.fullmatch(str(path)); return (m[1], m[2]) if m else None


def trees(folder):
    """What git worktree list says: [{path, head, branch, locked}], the project's own folder first. Nothing from the folder runs."""
    out = []
    for part in repo.run(['-c', 'core.hooksPath=/dev/null', 'worktree', 'list', '--porcelain'], folder).stdout.split('\n\n'):
        t = dict((l.partition(' ')[::2]) for l in part.splitlines() if l)
        if 'worktree' in t: out.append({'path': t['worktree'], 'head': t.get('HEAD'), 'branch': t.get('branch', '').removeprefix('refs/heads/') or None, 'locked': t.get('locked')})
    return out


def known(path):
    """(the project's folder, the copy's name, its branch) when git itself names this copy, and it is no link. Otherwise None, so a made-up name can't open a hidden folder."""
    at = split(path)
    if not at: return None
    folder, name = at; root = f'{folder}/{PLACE}/{name}'; mark = f'{root}/.git'
    try:
        if os.path.realpath(root) != root or not stat.S_ISREG((s := os.lstat(mark)).st_mode): raise OSError
        with open(mark) as f: git = f.read(4096).removeprefix('gitdir: ').strip(); git = os.path.normpath(os.path.join(root, git))
        if os.path.dirname(git) != f'{folder}/.git/worktrees' or os.path.realpath(git) != git: raise OSError
        now = s.st_mtime_ns, s.st_ino, os.stat(git).st_ino, os.stat(os.path.dirname(git)).st_mtime_ns
        with open(f'{git}/HEAD') as f: branch = f.read(4096).strip()
    except (OSError, ValueError): _known.pop(root, None); return None
    if _known.get(root, (None,))[0] != now: all = [t['path'] for t in trees(folder)]; _known[root] = now, bool(all) and all[0] == folder and root in all
    return (folder, name, branch.removeprefix('ref: refs/heads/') if branch.startswith('ref: refs/heads/') else None) if _known[root][1] else None


def branch(path):
    """The branch of the project an agent works in, straight from .git/HEAD. None without Git, or when it is on no branch."""
    top = os.path.expanduser('~')
    while path and path != top and path != os.path.dirname(path):
        try:
            with open(f'{path}/.git/HEAD') as f: return (m := re.match(r'ref: refs/heads/(.+)', f.read(4096))) and m[1].strip()[:200]
        except (OSError, ValueError): path = os.path.dirname(path)
    return None


def home(path):
    """The project's folder of a folder where an agent works, and its copy as the page sees it."""
    if at := known(path): return at[0], {'name': at[1], 'branch': at[2], 'path': f'{at[0]}/{PLACE}/{at[1]}'}
    return path, None


# ---------------------------------------------------------------- a new copy
def ready(folder):
    """The commit that a new copy would start from, or None when this folder can't have one: no git, no commit yet, or not a project's main folder."""
    if not os.path.isdir(os.path.join(folder, '.git')) or os.path.islink(os.path.join(folder, '.git')): return None  # also a file there means a copy, or a part of another project
    try: return Reading(folder).head
    except Refused: return None


def head(folder): return repo.run(['rev-parse', '-q', '--verify', 'HEAD^{commit}'], folder).stdout.strip()


def fresh(folder, taken=()):
    """A name that was never used here. Claude Code would write over the branch of an old one."""
    old = {b.removeprefix('worktree-') for b in repo.run(['for-each-ref', '--format=%(refname:short)', 'refs/heads/worktree-koi-*'], folder).stdout.split()}
    return next(n for n in iter(lambda: f'koi-{secrets.token_hex(3)}', None) if n not in old and n not in taken and not os.path.lexists(f'{folder}/{PLACE}/{n}'))


def exclude(folder):
    """Without this line in git's private list, git add -A in the project's folder would take the copies in."""
    file = Path(folder, '.git/info/exclude')
    try:
        if file.is_symlink() or file.parent.is_symlink(): raise OSError(0, 'it is a link')
        have = file.read_bytes() if file.exists() else b''
        if f'{PLACE}/'.encode() in (l.strip().lstrip(b'/') for l in have.splitlines()): return
        file.parent.mkdir(exist_ok=True)
        with open(file, 'ab') as f: f.write((b'\n' if have and not have.endswith(b'\n') else b'') + f'{PLACE}/\n'.encode())
    except OSError as e: raise Refused(409, f'Koi couldn’t prepare this project for separate copies: {e.strerror}.') from None


UNTRUSTED = 'Workspace trust not yet accepted'
class Starts:
    """Agents that are just starting in their own copy. Claude Code makes the copy only in a folder you trust, and otherwise ends at once. Then Koi opens it once without a task, so that it asks you.
    When you said yes, the first command runs in the same terminal, so the agent keeps its name. Each start is a small file, so it also goes on after Koi restarts."""
    def __init__(self, koi): self.koi, self.at, self.act, self.old, self.found = koi, koi.folder / 'starts', False, set(), None  # act: only the helper does something. old: programs that were replaced

    @property
    def all(self):
        if self.found is None:
            self.found = {}
            for p in self.at.glob('koi-*.json') if self.at.is_dir() else ():
                try: self.found[p.stem] = json.loads(p.read_text())
                except (OSError, ValueError): p.unlink(missing_ok=True)
        return self.found

    def put(self, name, **d):
        d = self.all[name] = {**self.all.get(name, {}), **d}; self.at.mkdir(exist_ok=True, mode=0o700); new = self.at / f'{name}.new'
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: json.dump(d, f)
        new.replace(self.at / f'{name}.json')
    def drop(self, name): self.all.pop(name, None); (self.at / f'{name}.json').unlink(missing_ok=True)

    def again(self, name, argv, folder): self.koi.tmux.run('respawn-pane', '-k', '-t', f'={name}:', '-c', folder, *(a[:-1] + '\\;' if a.endswith(';') else a for a in argv))

    def follow(self, live, panes):
        """One look at each. The caller holds Koi's lock and doesn't show what is taken out of live here."""
        if not self.all and not self.old: return
        self.old = {p for p in self.old if not self.koi.system.gone(p)}; pids = {i['pid']: k for k, i in live.items()}
        for p in self.old & set(pids): del live[pids.pop(p)]
        if not self.act or not self.all: return
        by = {p['name']: pid for pid, p in panes.items()}; there = None
        for name, d in list(self.all.items()):
            pid = by.get(name); running = pid in pids
            if pid is None:
                there = self.koi.tmux.names() if there is None else there
                if there is not None and name not in there: self.drop(name)
            elif not panes[pid]['dead']:
                if d['step'] == 'trust' and running: self.replace(name, d, 'last', d['argv'], pid, pids, live, panes)  # you said yes
                elif d['step'] != 'trust' and running: self.koi.restarts.hold(name, False); self.drop(name)
                elif d['step'] == 'failed': self.put(name, step='last')  # you tried once more
            elif d['step'] == 'trust': self.koi.tmux.kill(name); self.drop(name); del panes[pid]  # you said no
            elif d['step'] == 'first' and UNTRUSTED in (said := self.said(name)): self.replace(name, d, 'trust', d['plain'], pid, pids, live, panes)
            elif d['step'] != 'failed': self.put(name, step='failed', why=sentence(self.said(name)))
            if name in self.all and d['step'] == 'failed' or self.all.get(name, {}).get('step') == 'failed': self.koi.restarts.closed.setdefault(name, (d['folder'], d['argv'], d['sid']))  # its Restart button tries again

    def replace(self, name, d, step, argv, pid, pids, live, panes):
        self.put(name, step=step); self.old.add(pid)
        if pid in pids: del live[pids[pid]]
        panes[-1000000 - pid] = panes.pop(pid); self.again(name, argv, d['folder'])

    def said(self, name): return ' '.join(l.strip() for l in self.koi.tmux.run('capture-pane', '-p', '-J', '-S', '-', '-t', f'={name}:').stdout.splitlines() if l.strip() and not l.startswith('Pane is dead'))


def sentence(said):
    said = re.sub(r'\s+', ' ', re.sub(r'^(Error creating worktree|Error): ', '', said)).strip()
    return 'Claude Code couldn’t start in its own copy of this project.' + (f' It said: {said[:300]}' if said else '')


# ---------------------------------------------------------------- the list, and removing one
def found(project):
    """{name: what git knows of it}, for the copies that Koi started. A folder can be gone while its branch is still there."""
    r = Reading(project.folder); out = {b.removeprefix('worktree-'): {'path': None, 'tip': tip, 'branch': b, 'head': tip, 'locked': None, 'gone': True} for b, tip in (l.split(' ') for l in r('for-each-ref', '--format=%(refname:short) %(objectname)', 'refs/heads/worktree-koi-*').splitlines())}
    for t in trees(r.folder):
        name = os.path.basename(t['path'])
        if t['path'] == f'{r.folder}/{PLACE}/{name}': out[name] = {**t, 'tip': out.get(name, {}).get('tip'), 'gone': not os.path.lexists(t['path']), 'odd': os.path.lexists(t['path']) and not known(t['path'])}
    return r, {n: x for n, x in out.items() if OURS.fullmatch(n)}


def alive(locked):
    """Whether Claude Code still uses it. None: something else locked it, so nobody knows."""
    if locked is None: return False
    m = LOCK.fullmatch(locked); return not system.here().gone(int(m[1])) if m else None


def merged(project, r, commits):
    """yes: everything is in your project's folder. undone: it was, and you undid the merge."""
    if not r.head or not all(r.within(c, r.head) for c in commits): return 'no'
    return 'undone' if any(change.undone_here(project, r, r.head, c) for c in commits) else 'yes'


def holds(project, path):
    """Whether a copy has work that isn't in your project yet. When Koi can't tell, it says yes."""
    try: now = repo.status(path); return not now['ok'] or bool(now['files'] or now['half']) or not now['branch'] or merged(project, Reading(project.folder), [head(path)]) != 'yes'
    except Refused: return True


def catch_up(project, path):
    """Before its next task: brings the newest work of your project into an agent's copy, and only by moving forward, so nothing in the copy can get lost. True when something came in."""
    new = head(project.folder)
    if not new or new == head(path) or holds(project, path): return False
    if change.write(Reading(path), 'merge', '--ff-only', '--no-overwrite-ignore', new).returncode or head(path) != new: raise Refused(409, 'Koi couldn’t bring the newest work of your project into this agent’s copy, so it didn’t start. Choose a new agent for this task.')
    return True


def listed(project, agents):
    """Every copy, the ones in use first. agents: the running ones of this project."""
    r, all = found(project); kept = project.read().get('copies') or {}; by = {a['copy']['name']: a for a in agents if a['copy']}; out = []
    for name, x in all.items():
        a, mine = by.get(name), kept.get(name) or {}; now = {'ok': True, 'files': []} if x['gone'] else {'ok': False} if x.get('odd') else repo.status(x['path']); commits = [c for c in {x['head'], x['tip']} if c]
        out.append({'agent': a and a['id'], 'name': a and a['name'] or mine.get('name') or name, 'copy': name, 'sid': a and a.get('conversation') or mine.get('sid'), 'path': x['path'] or f'{r.folder}/{PLACE}/{name}', 'branch': x['branch'], 'from': mine.get('base') or r.run('merge-base', r.head or 'HEAD', x['head'] or 'HEAD').stdout.strip() or None,
                    'head': x['head'], 'dirty': len(now['files']) if now['ok'] else None, 'merged': merged(project, r, commits), 'gone': x['gone'], 'running': bool(a) or alive(x['locked']) is True})
    return sorted(out, key=lambda c: (not c['running'], c['name'].lower(), c['copy']))


def leaving(project, name, agents):
    """What goes when a copy is removed, and why it can't. The caller has checked nothing."""
    r, all = found(project); x = all.get(name)
    if not x: raise Refused(404, 'Koi doesn’t know that copy.')
    path = x['path'] or f'{r.folder}/{PLACE}/{name}'; branch = f'worktree-{name}'; commits = [c for c in {x['head'], x['tip']} if c]; is_ = merged(project, r, commits); own = [a for a in agents if a['copy'] and a['copy']['name'] == name]; ignored, inside, stop = [], [], None
    if own or alive(x['locked']): stop = 'An agent still works in this copy. Close it first.'
    elif x.get('odd'): stop = 'The folder of this copy was moved or is behind a link. Koi can’t look into it, so it leaves it alone.'
    elif alive(x['locked']) is None: stop = 'This copy is locked' + (f': {change.one_line(x["locked"])}.' if x['locked'] else '.') + ' Koi leaves it alone.'
    elif x['branch'] != branch: stop = 'The agent switched to another branch in this copy, so Koi leaves it alone.'
    elif is_ != 'yes': stop = 'The work in this copy isn’t merged yet.' if is_ == 'no' else 'You undid the merge of this copy. You need it to merge that work again.'
    if not x['gone'] and not x.get('odd'):
        now = repo.status(path); mine = Reading(path) if now['ok'] else None
        if not stop and not now['ok']: stop = f'Koi can’t tell if this copy has open changes. {now["why"]}'
        if not stop and (now['half'] or now['files'] or open_too(project, path)): stop = 'This copy has changes that aren’t committed. Merge them or undo them first.'
        if mine:
            names = mine('ls-files', '-z', '-o', '-i', '--exclude-standard').split('\0')[:-1]; inside = [n for n in names if n.endswith('/')]; private = sorted(n for n in names if secret(n))
            ignored = [*private, *(n for n in mine('ls-files', '-z', '-o', '-i', '--exclude-standard', '--directory').split('\0')[:-1] if n not in private)]
        if not stop and inside: stop = f'There is another Git project inside: {inside[0]}. Move it away first.'
    return {'name': name, 'branch': branch if x['tip'] else None, 'path': None if x['gone'] else path, 'head': x['head'], 'ignored': ignored[:NAMES], 'more': max(0, len(ignored) - NAMES)}, stop, {'r': r, 'tree': x['path'], 'locked': x['locked'], 'tip': x['tip']}


def open_too(project, path):
    """Also what git itself doesn't show, because a file has one of its hidden marks."""
    l = review.look(project, repo.Agent('', path)); return review.compare(l.r, l.box, l.r.head, l.snap.tree) or l.snap.secrets


def look(project, name, agents): facts, stop, _ = leaving(project, name, agents); return {'facts': facts, 'seen': change.digest(facts), 'stop': stop}
def go(project, name, agents, seen):
    """agents(): the running ones now. Never forces: git itself also refuses when it finds open or new work."""
    with repo.turn(project):
        facts, stop, more = leaving(project, name, agents()); now = change.digest(facts)
        if now != seen: raise change.Changed(facts, now, stop)
        if stop: raise Refused(409, stop)
        r, path = more['r'], more['tree']
        if path:
            run.stop_all(path)
            if more['locked'] is not None: r.run('worktree', 'unlock', path)
            if (done := r.run('worktree', 'remove', path, timeout=change.HOURS)).returncode: raise change.Failed('Git didn’t remove this copy.', done)
        _known.pop(path, None); project.change(lambda saved: saved.setdefault('copies', {}).setdefault(name, {}).update(removed=int(time.time() * 1000)))
        if more['tip'] and (done := r.run('branch', '-d', facts['branch'])).returncode: raise change.Failed('The copy is removed, but Git kept its branch.', done)
        return {'name': name}


# ---------------------------------------------------------------- private files for new copies
INCLUDE, FIRST, LAST = '.worktreeinclude', '# Koi: private files for the copies of agents', '# Koi: end'
SKIP = {'node_modules', '.venv', 'venv', 'vendor', '__pycache__', '.claude'}


def private(folder):
    """The ignored files, such as .env, that a new copy doesn't have by itself."""
    try: r = Reading(folder); names = r('ls-files', '-z', '-o', '-i', '--exclude-standard').split('\0')[:-1]
    except Refused: return []
    return sorted(n for n in names if secret(n) and not SKIP & set(n.split('/')) and '\n' not in n and repo.at(r.folder, n) == 'file')


def lines(folder):
    """The file that Claude Code reads for this, cut at Koi's own part: (before, Koi's lines or None, after)."""
    how = repo.at(folder, INCLUDE)
    if how not in ('file', None): raise Refused(409, f'{INCLUDE} in this project isn’t a normal file, so Koi leaves it alone.')
    all = Path(folder, INCLUDE).read_bytes().splitlines(keepends=True) if how else []; bare = [l.strip().decode('utf-8', 'replace') for l in all]
    if FIRST not in bare and LAST not in bare: return all, None, []
    if bare.count(FIRST) != 1 or bare.count(LAST) != 1 or bare.index(FIRST) > bare.index(LAST): raise Refused(409, f'Someone changed Koi’s lines in {INCLUDE}. Take them out by hand, then try again.')
    a, b = bare.index(FIRST), bare.index(LAST); return all[:a], all[a:b + 1], all[b + 1:]


def included(folder):
    try: return lines(folder)[1] is not None
    except (OSError, Refused): return False


def include(folder, on):
    """Your click: new copies get these private files too, or don't any more. Only Koi's own lines change."""
    folder = os.path.realpath(folder); before, mine, after = lines(folder); file, new = Path(folder, INCLUDE), Path(folder, f'{INCLUDE}.koi-{secrets.token_hex(3)}')
    if on:
        if not (names := private(folder)): raise Refused(409, 'There are no private files here that a copy would miss.')
        mine = [f'{l}\n'.encode('utf-8', 'surrogateescape') for l in (FIRST, *('/' + re.sub(r'([\\*?\[\] !#])', r'\\\1', n) for n in names), LAST)]
        if before and not before[-1].endswith(b'\n'): before[-1] += b'\n'
    elif mine is None: return
    data = b''.join([*before, *(mine if on else ()), *after])
    try:
        if not data: file.unlink(); return
        new.write_bytes(data); file.exists() and os.chmod(new, stat.S_IMODE(file.stat().st_mode)); new.replace(file)
    except OSError as e: new.unlink(missing_ok=True); raise Refused(507 if e.errno == 28 else 409, f'Koi couldn’t change {INCLUDE}: {e.strerror}.') from None
