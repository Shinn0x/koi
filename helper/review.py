"""What an agent changed: a snapshot of its folder, kept in Koi's own store, and the difference to where it began. The project's own .git is only read."""
import collections, dataclasses, hashlib, json, os, re, shutil, subprocess, tempfile, time
from pathlib import Path
import repo
from repo import Agent, Reading, Refused, Unsafe, at, secret

BIG, MANY, WIDE = 1024 * 1024, 5000, 5000  # bytes, changed lines, signs in one line
KEEP_DAYS = 14
LINK, REPO = '120000', '160000'
IMAGES = {'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp', 'avif': 'image/avif', 'bmp': 'image/bmp', 'ico': 'image/x-icon', 'svg': 'image/svg+xml'}
MADE = re.compile(r'(.*/)?((package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|bun\.lockb|go\.sum|[^/]*\.lock|[^/]*\.min\.[^/]*)|dist/.*)', re.I | re.S)
TEST = re.compile(r'(.*/)?((test|tests|spec|__tests__)/.*|test_[^/]*\.py|[^/]*(_test|\.test|_spec|\.spec)\.[^/]*)', re.I | re.S)
UNSEEN = re.compile('[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180e\u200b-\u200f\u202a-\u202e\u2060-\u206f\u3164\ufeff\uffa0\U000e0000-\U000e0fff]')
NOTHING = ('e69de29bb2d1d6434b8b29ae775ad8c2e48c5391', '473a0f4c3be8a93681a267e3b1e9a7dcda1185436fe141f7749120a303721813')  # the ids of an empty file


# ---------------------------------------------------------------- Koi's store
def quote(path): return '"' + path.replace('\\', '\\\\').replace('"', '\\"') + '"'


class Store:
    """A git repository of Koi's own, readable only by you. It borrows the project's objects and never gives any back."""
    def __init__(self, path, format):
        self.at = path if format == 'sha1' else path.with_name(f'{path.stem}-{format}.git')
        if not (self.at / 'HEAD').exists():
            self.at.mkdir(parents=True, exist_ok=True, mode=0o700); self.at.chmod(0o700)
            done = repo.run(['init', '-q', '--bare', '--template=', *(() if format == 'sha1' else (f'--object-format={format}',)), '.'], self.at)
            if done.returncode: raise full(done)
        self.objects = str(self.at / 'objects')

    def env(self, *others):
        """For a git call in the project that writes its new objects here."""
        return {'GIT_OBJECT_DIRECTORY': self.objects, 'GIT_ALTERNATE_OBJECT_DIRECTORIES': os.pathsep.join(map(quote, others))}
    def run(self, *args, others=(), **more): return repo.run(['-c', 'core.hooksPath=/dev/null', '--git-dir=.', *args], self.at, env={'GIT_ALTERNATE_OBJECT_DIRECTORIES': os.pathsep.join(map(quote, others)), **more.pop('env', {})}, **more)


def full(done): return Refused(507, 'The disk is full, so Koi stopped. Nothing was changed.') if re.search(r'No space left|Out of diskspace|quota', done.stderr, re.I) else Refused(500, f'Koi couldn’t save its copy. Git says: {repo.said(done)}')


def store(project, r): return Store(project.state / 'review' / f'{project.id}.git', r.format)


@dataclasses.dataclass(frozen=True)
class Snap:
    state: str      # names exactly these files: everything you see, tick, test or approve belongs to one state
    base: str       # the commit or empty tree where it began
    tree: str
    secrets: tuple  # ((path, new|changed|gone), …): by name only, their content isn't in the tree


def take(r, box, base):
    """The folder as it is now: committed, open and new files together, without ignored ones and without secret files."""
    with tempfile.TemporaryDirectory(dir=box.at) as t:
        env = {**box.env(r.objects), 'GIT_INDEX_FILE': f'{t}/index'}
        try: shutil.copy2(r.index, f'{t}/index')  # with its time, by which git knows what it has to look at again
        except FileNotFoundError: pass
        git = lambda *args, **more: r('-c', 'core.splitIndex=false', '-c', 'core.safecrlf=false', '-c', 'core.fsync=none', *args, env=env, timeout=300, **more); lines = lambda *args: git(*args, '-z').split('\0')[:-1]; feed = lambda paths: ''.join(p + '\0' for p in paths)
        known, clash, asleep = {}, set(), []
        for row in lines('ls-files', '-v', '-s'):
            head, _, path = row.partition('\t'); tag, mode, id, stage = head.split(' '); known[path] = mode, id
            if stage != '0': clash.add(path)
            if tag.islower() or tag == 'S' and at(r.folder, path): asleep.append(path)
        for flag in ('--no-assume-unchanged', '--no-skip-worktree') if asleep else (): git('update-index', flag, '-z', '--stdin', input=feed(asleep))  # these marks would hide a change
        changed = set(lines('ls-files', '-m', '-d')) | clash; new = [p for p in lines('ls-files', '-o', '--exclude-standard') if not (p.startswith('.claude/worktrees/') and p.endswith('/') or p.startswith('.koi-undo-'))]
        fresh = set(new); private = {p for p in known if secret(p)}; again = set(asleep) - private; put, drop, inner = [], sorted(private | again), []  # git didn't look into those, so its idea of their time can't be trusted: they are read again
        for path in sorted((changed | again) - private) + [p for p in new if not secret(p)]:
            if path.endswith('/'): inner.append(path[:-1]); continue
            kind = at(r.folder, path); (put if kind in ('file', 'link') or kind == 'folder' and known.get(path, ' ')[0] == REPO else drop).append(path)
        need = sum(os.lstat(os.path.join(r.folder, p)).st_size for p in put if os.path.lexists(os.path.join(r.folder, p)))
        if shutil.disk_usage(box.at).free < need + repo.ROOM // 5: raise Refused(507, 'The disk is almost full, so Koi can’t look at the changes. Make some room first.')
        if drop: git('update-index', '-z', '--force-remove', '--stdin', input=feed(drop))
        if put: git('update-index', '-z', '--add', '--remove', '--replace', '--stdin', input=feed(put))
        for path in inner:
            head = repo.run(['--git-dir', os.path.join(r.folder, path, '.git'), 'rev-parse', '-q', '--verify', 'HEAD'], r.folder, env=r.env).stdout.strip()
            if head: git('update-index', '--add', '--replace', '--cacheinfo', f'{REPO},{head},{path}')
        tree = git('write-tree', '--missing-ok').strip(); rows = raw(r, env, base, tree); before = {x['path']: x['old'] for x in rows if x['is'] == 'gone' and secret(x['path'])} | {x['was']: x['old'] for x in rows if x['was'] and secret(x['was'])}
        ids = {i for i in (*before.values(), *(known[p][1] for p in private)) if i not in NOTHING}; found = {}
        for path in private | set(before) | {p for p in fresh if secret(p)}:
            was, now = before.get(path), known.get(path, (None, None))[1]; there = at(r.folder, path)
            how = 'gone' if path not in fresh and (not there or path not in known) else 'changed' if path in changed or path in fresh or was != now else None
            if how and not was: how = 'new' if how == 'changed' else None
            if how: found[path] = how
        leak = {x['path']: x for x in rows if x['new'] in ids or x['was'] and secret(x['was'])}  # a secret file under another name is still secret
        if leak:
            git('update-index', '-z', '--force-remove', '--stdin', input=feed(leak)); tree = git('write-tree', '--missing-ok').strip()
            for path, x in leak.items(): found[path] = 'new' if x['is'] in ('new', 'moved') else 'changed'; Path(box.objects, x['new'][:2], x['new'][2:]).unlink(missing_ok=True)
        secrets = tuple(sorted(found.items())); state = hashlib.sha256(json.dumps([base, tree, secrets]).encode()).hexdigest(); ref = f'refs/koi/state/{state}'
        if box.run('rev-parse', '-q', '--verify', ref).returncode:
            commit = r('commit-tree', tree, '-F', '-', input=json.dumps({'base': base, 'secrets': secrets}), env={**env, **repo.NOBODY}).strip()
            if (done := box.run('update-ref', ref, commit)).returncode: raise full(done)
        return Snap(state, base, tree, secrets)


def load(r, box, state):
    """An earlier snapshot, or None when it is gone."""
    if not re.fullmatch(r'[0-9a-f]{64}', str(state)): return None
    done = box.run('cat-file', 'commit', f'refs/koi/state/{state}')
    if done.returncode: return None
    head, _, words = done.stdout.partition('\n\n'); saved = json.loads(words); snap = Snap(state, saved['base'], head.split()[1], tuple(map(tuple, saved['secrets'])))
    return snap if all(r.run('cat-file', '-e', f'{i}^{{tree}}', env=box.env(r.objects)).returncode == 0 for i in (snap.base, snap.tree)) else None


def tidy(box, r, keep):
    """Once a day: lets go of snapshots that nobody looked at for two weeks. The last reviewed ones stay."""
    mark = box.at / 'tidied'
    if mark.exists() and time.time() - mark.stat().st_mtime < 86400: return
    mark.touch(); old = time.time() - KEEP_DAYS * 86400
    for line in box.run('for-each-ref', '--format=%(refname) %(committerdate:unix)', 'refs/koi/state').stdout.splitlines():
        ref, _, when = line.partition(' ')
        if int(when) < old and ref.rsplit('/', 1)[1] not in keep: box.run('update-ref', '-d', ref)
    box.run('prune', f'--expire={KEEP_DAYS}.days.ago', others=[r.objects], timeout=120)


# ---------------------------------------------------------------- the list of changes
HOW = {'A': 'new', 'D': 'gone', 'R': 'moved'}
SAFE = ('--no-ext-diff', '--no-textconv', '--no-color', '--no-rename-empty')
def raw(r, env, a, b, *more):
    """Every file that is different between two trees."""
    words = iter(r('diff-tree', '-r', '-M', '-z', '--raw', '--no-abbrev', '--numstat', *SAFE, a, b, *more, env=env, timeout=120).split('\0')[:-1]); out, counts = {}, {}
    for word in words:
        if word.startswith(':'):
            old_mode, mode, old, new, how = word[1:].split(' '); path, was = next(words), None
            if how[0] in 'RC': was, path = path, next(words)
            out[path] = {'path': path, 'was': was, 'is': HOW.get(how[0], 'changed'), 'old': old, 'new': new, 'old_mode': old_mode, 'mode': mode}
        else:
            add, cut, path = word.split('\t', 2)
            if not path: next(words); path = next(words)
            counts[path] = (int(add), int(cut)) if add != '-' else (None, None)
    for path, x in out.items(): x['add'], x['cut'] = counts.get(path, (0, 0))
    return list(out.values())


CHECK = re.compile(r'\b(assert\w*|expect\w*|refute\w*|should)\b|\bt\.(Error|Fatal|Fail)\w*\(')
CASE = re.compile(r'^\s*(async\s+)?def test|\b(it|test)(\.\w+)*\s*\(\s*[\'"`]|^\s*func Test\w|#\[(\w+::)?test\]|@Test\b|^\s*test\s+[\'"]')
SKIP = re.compile(r'\b(it|test|describe|suite|context)\.(skip|only|todo|fixme)\b|\b(xit|xtest|xdescribe|fit|fdescribe)\s*\(|@\w*(\.\w+)*\.?skip\w*|\bskipTest\(|\bpytest\.(mark\.)?(skip|skipif|xfail)\b|\bexpectedFailure\b|@(Disabled|Ignore)\b|#\[ignore|\bt\.Skip\w*\(|\b(skip|todo|only)\s*:\s*[\'"t]')
COMMENT = re.compile(r'\s*(#(?!\[)|//|/\*|\*|--\s)')
def weaker(old, new):
    """Counts by simple rules what a test file lost: checks, whole tests, and tests that are now skipped. None when nothing did."""
    lines = [[l for l in words.splitlines() if not COMMENT.match(l)] for words in (old, new)]; lost = lambda rule: sum(bool(rule.search(l)) for l in lines[0]) - sum(bool(rule.search(l)) for l in lines[1])
    out = {'removed': max(0, lost(CHECK)), 'tests': max(0, lost(CASE)), 'skipped': max(0, -lost(SKIP))}; return out if any(out.values()) else None


def peek(r, env, id):
    """The first bytes of a big file."""
    p = subprocess.Popen([repo.program(), *repo.FIRST, *r.options, 'cat-file', 'blob', id], cwd=r.folder, env=repo.settings(**r.env, **env), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True)
    try: return p.stdout.read(8000)
    finally: p.stdout.close(); repo.end(p)


_seen = {}  # the same two trees always give the same answer
def compare(r, box, a, b):
    """raw(), with what kind of file each one is."""
    key = str(box.at), a, b
    if known := _seen.get(key): return known
    env = box.env(r.objects); rows = raw(r, env, a, b); blob = lambda x: {'old': x['old_mode'] not in (REPO, '000000') and x['old'], 'new': x['mode'] not in (REPO, '000000') and x['new']}; every = r.blobs([i for x in rows for i in blob(x).values() if i and not (secret(x['path']) or x['was'] and secret(x['was']))], env)
    for x in rows:
        path = x['path']; ids = blob(x); old, new = (every.get(ids[s], b'') if ids[s] else b'' for s in ('old', 'new')); heads = [d if isinstance(d, bytes) else peek(r, env, ids[s]) if d is not None else b'' for s, d in (('old', old), ('new', new))]
        binary = any(b'\0' in h[:8000] for h in heads); size = lambda d: d if isinstance(d, int) else len(d or b''); words = [d.decode('utf-8', 'replace') if isinstance(d, bytes) and not binary else '' for d in (old, new)]; big = max(size(old), size(new)) > BIG
        x.update(sizes=[size(old) if ids['old'] else None, size(new) if ids['new'] else None], weaker=None, hidden=0, run={('100644', '100755'): 'on', ('100755', '100644'): 'off'}.get((x['old_mode'], x['mode'])))
        if secret(path) or x['was'] and secret(x['was']): x.update(kind='secret', add=None, cut=None, sizes=[None, None]); continue
        if x['add'] is None and not binary and x['mode'] != REPO: x['add'], x['cut'] = count(r, env, a, b, x)  # the project says not to show this one, so git hid it
        if {LINK, REPO} & {x['mode'], x['old_mode']}: x['kind'] = 'link'; continue
        if path.rsplit('.', 1)[-1].lower() in IMAGES: x['kind'] = 'image'; continue
        if binary: x.update(kind='binary', add=None, cut=None); continue
        test = bool(TEST.fullmatch(path) or x['was'] and TEST.fullmatch(x['was'])); x['long'] = big or (x['add'] or 0) + (x['cut'] or 0) > MANY; x['hidden'] = len(UNSEEN.findall(words[1].removeprefix('\ufeff')))
        x['kind'] = 'made' if MADE.fullmatch(path) or any(len(l) > WIDE for w in words for l in w.split('\n')) else 'test' if test else 'big' if x['long'] else 'code'
        if test: x['weaker'] = weaker(*words)
    for x in rows: x.setdefault('long', False); x['key'] = hashlib.sha256(json.dumps([path_of(x), x['old'], x['new'], x['old_mode'], x['mode']]).encode()).hexdigest()[:16]
    _seen[key] = rows
    for old in list(_seen)[:-32]: _seen.pop(old, None)
    return rows


def path_of(x): return [x['was'], x['path']]
def patch(r, env, a, b, x, lines): return r('diff-tree', '-p', '-M', f'-U{lines}', '--text', '--submodule=short', *SAFE, a, b, '--', *dict.fromkeys(filter(None, path_of(x))), env=env, raw=True, timeout=120)


def rows_of(data):
    """The lines of a patch: [sign, text], and @@ for the places where a part begins."""
    inside = False
    for line in data.split(b'\n')[:-1]:
        if line.startswith(b'diff --git '): inside = False
        elif line.startswith(b'@@ '): inside = True; yield '@', line.decode('utf-8', 'replace')
        elif inside: yield chr(line[0]) if line else ' ', line[1:].decode('utf-8', 'replace')


def count(r, env, a, b, x): signs = collections.Counter(s for s, _ in rows_of(patch(r, env, a, b, x, 0))); return signs['+'], signs['-']


# ---------------------------------------------------------------- what the page asks for
@dataclasses.dataclass
class Look:
    r: Reading; box: Store; snap: Snap; own: bool; into: str | None


def begin(project, agent, r):
    """Where the agent's work starts, whether it has its own copy, and the branch it would go back to."""
    if os.path.realpath(project.folder) != r.folder:
        main = Reading(project.folder)
        if main.common == r.common:
            both = r.run('merge-base', main.head, r.head).stdout.split() if main.head and r.head else []; return both[0] if both else r.empty(), True, main.branch  # it moves along when the agent takes in newer work, so that isn't shown as the agent's
    if agent.base and r.head and r.known(agent.base) and r.within(agent.base, r.head): return agent.base, False, r.branch
    return r.head or r.empty(), False, r.branch


def look(project, agent, base=None):
    """Takes a snapshot now. base: another place to compare with, for the commit window."""
    r = Reading(agent.folder); box = store(project, r)
    with repo.turn(project, wait='review'):
        start, own, into = begin(project, agent, r); snap = take(r, box, base or start); saved = project.read()
        tidy(box, r, {v.get('state') for v in saved.get('reviews', {}).values()}); return Look(r, box, snap, own, into)


def folder(project): return Agent('', project.folder)  # the project's folder itself, as if it were an agent
def place(project, body): return folder(project) if body.get('folder') is True else project.agent(str(body.get('agent')))
def earlier(project, agent): return project.read().get('reviews', {}).get(agent.key) or {}
def state(project, agent): return look(project, agent).snap.state


SHOWN = ('path', 'was', 'is', 'add', 'cut', 'kind', 'weaker', 'long', 'hidden', 'run', 'sizes')
def nameless(path, how): return {**dict.fromkeys(SHOWN), 'path': path, 'is': how, 'kind': 'secret', 'long': False, 'hidden': 0, 'sizes': [None, None], 'key': ''}
def listed(l, a, snap, secrets=True):
    """The changes as the page gets them. A secret file is only a name."""
    names = dict(snap.secrets); out = [{k: x[k] for k in SHOWN} | {'key': x['key']} for x in compare(l.r, l.box, a, snap.tree) if x['kind'] != 'secret' and x['path'] not in names]
    if secrets: out += [nameless(p, how) for p, how in snap.secrets]
    return sorted(out, key=lambda x: x['path'])


def changes(project, agent, since=None):
    """Everything the agent changed. since: a state you saw before, to get only what is different from then."""
    l = look(project, agent); s = l.snap; seen = earlier(project, agent).get('viewed', {}); files = listed(l, s.base, s); gone = False
    if since:
        if then := load(l.r, l.box, since):
            touched = {p for x in files + listed(l, then.base, then) for p in path_of(x) if p}; files = [x for x in listed(l, then.tree, s, secrets=s.secrets != then.secrets) if touched & set(filter(None, path_of(x)))]  # what came in from the main branch is in neither list
        else: gone = True
    for x in files: x['viewed'] = seen.get(x['path']) == (x['key'] or s.state) if not since or gone else False; del x['key']
    sum_of = lambda key, made: sum(x[key] or 0 for x in files if (x['kind'] == 'made') == made)
    return {'state': s.state, 'from': s.base, 'own': l.own, 'branch': l.r.branch, 'into': l.into, 'files': files, 'add': sum_of('add', False), 'cut': sum_of('cut', False), 'made': {'add': sum_of('add', True), 'cut': sum_of('cut', True)}, 'since': since if since and not gone else None, 'gone': gone}


def recall(project, agent, state):
    """A state that the page already has, without a new snapshot."""
    r = Reading(agent.folder); box = store(project, r); snap = load(r, box, state)
    if not snap: raise Refused(410, 'Koi doesn’t have this version any more. Open the new one.', why='old')
    return Look(r, box, snap, False, None)


def one(l, a, path):
    if any(p == path for p, _ in l.snap.secrets) or secret(path): return None
    if x := next((x for x in compare(l.r, l.box, a, l.snap.tree) if x['path'] == path), None): return x if x['kind'] != 'secret' else None
    raise Refused(404, 'This file didn’t change.')


def file(project, agent, state, path, since=None, long=False):
    """One file, line by line: [sign, old number, new number, text]. A long one comes without lines until long is True, and then with the first 5,000."""
    l = recall(project, agent, state); a = l.snap.base
    if since:
        if not (then := load(l.r, l.box, since)): raise Refused(410, 'Koi doesn’t have your last reviewed version any more.', why='since')
        a = then.tree
    x = one(l, a, path)
    if x is None: return {'state': state, 'path': path, 'kind': 'secret', 'rows': None, 'more': False}
    out = {'state': state, **{k: x[k] for k in SHOWN}, 'rows': None, 'more': False, 'ends': None}; env = l.box.env(l.r.objects)
    if x['kind'] == 'link':
        words = l.r.blobs([x[k] for k, m in (('old', 'old_mode'), ('new', 'mode')) if x[m] == LINK], env); tell = lambda id, mode: None if mode == '000000' else {'commit': id} if mode == REPO else {'target': (words.get(id) or b'').decode('utf-8', 'replace')} if mode == LINK else {'file': True}
        return {**out, 'link': [tell(x['old'], x['old_mode']), tell(x['new'], x['mode'])]}
    if x['kind'] in ('image', 'binary') or x['long'] and not long: return {**out, 'more': x['long']}
    rows, old, new, ends = [], 0, 0, []
    for sign, words in rows_of(patch(l.r, env, a, l.snap.tree, x, 1000000)):
        if len(rows) == MANY and x['long']: out['more'] = True; break
        if sign == '@': continue
        if sign == '\\': ends.append(rows[-1][0] if rows else ' '); continue  # no line break at the end
        old += sign != '+'; new += sign != '-'; rows.append([sign, old if sign != '+' else None, new if sign != '-' else None, words])
    if not rows and x['old'] == x['new']:  # only its name or its mark as a program changed
        body = l.r.blobs([x['new']], env, 8 * BIG).get(x['new']); body = body.decode('utf-8', 'replace') if isinstance(body, bytes) else ''; rows = [[' ', n, n, w] for n, w in enumerate(body.removesuffix('\n').split('\n') if body else (), 1)][:MANY]
    return {**out, 'rows': rows, 'ends': ends}


def picture(project, agent, state, path, side='new'):
    """(content type, bytes) of a picture before ('old') or after ('new'). Show an SVG only in an <img>, so that its scripts can't run."""
    l = recall(project, agent, state); x = one(l, l.snap.base, path); kind = IMAGES.get((x['was'] if x and side == 'old' and x['was'] else path).rsplit('.', 1)[-1].lower())
    if not x or not kind or x['kind'] != 'image' or side not in ('old', 'new'): raise Refused(404, 'There is no picture to show.')
    data = l.r.blobs([x[side]], l.box.env(l.r.objects), 20 * BIG).get(x[side])
    if not isinstance(data, bytes): raise Refused(404 if data is None else 413, 'There is no picture to show.' if data is None else 'This picture is too big to show.')
    return kind, data


def hunks(l, a, b, paths):
    """Where two versions of a file differ: [(old line, how many, new line, how many)]."""
    out = []
    for sign, words in rows_of(l.r('diff-tree', '-p', '-M', '-U0', '--text', *SAFE, a, b, '--', *dict.fromkeys(filter(None, paths)), env=l.box.env(l.r.objects), raw=True, timeout=120)):
        if sign == '@' and (m := re.match(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', words)): out.append((int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)))
    return out


# ---------------------------------------------------------------- what you decided
def note(project, agent, how):
    def change(saved): mine = saved.setdefault('reviews', {}).setdefault(agent.key, {}); how(mine)
    project.change(change)


def viewed(project, agent, state, path, on):
    """Your own tick on a file. It goes away by itself when that file changes."""
    l = recall(project, agent, state); files = {x['path']: x['key'] or state for x in listed(l, l.snap.base, l.snap)}
    if path not in files: raise Refused(404, 'This file didn’t change.')
    def change(mine): kept = {p: k for p, k in mine.get('viewed', {}).items() if p in files}; kept.pop(path, None); mine['viewed'] = {**kept, path: files[path]} if on else kept
    note(project, agent, change)


def mark(project, agent, seen, how):
    """Remembers your answer to exactly these files: 'ok' for Looks good, 'asked' for Ask for changes."""
    if how not in ('ok', 'asked'): raise Refused(400, 'That isn’t an answer.')
    if state(project, agent) != seen: raise Refused(409, 'The files changed while you were looking. Look at the new version first.', why='changed')
    note(project, agent, lambda mine: mine.update({'is': how, 'state': seen, 'at': int(time.time() * 1000)}))


def reviewed(project, agent, now=None):
    """never, asked, ok, or changed when the files aren't the ones you said ok to. now: the state, if the caller has it already."""
    mine = earlier(project, agent)
    if not mine.get('is'): return {'is': 'never', 'state': None, 'at': None}
    same = mine['is'] == 'asked' or (now or state(project, agent)) == mine['state']; return {'is': mine['is'] if same else 'changed', 'state': mine['state'], 'at': mine['at']}
