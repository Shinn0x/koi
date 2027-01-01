"""Looks for well-known keys in a project: in today's files, in every old version that git keeps, and in the words of commits and tags.
It says where one is, never what it is. No text from a find leaves this file, not even its length."""
import concurrent.futures, hashlib, math, os, re, subprocess, threading
import repo

BIG = 20 * 1024 * 1024  # a bigger file isn't read
SURE, MAYBE = 50, 20    # places that are listed. The others are only counted
NAMES = {'aws': 'AWS key', 'github': 'GitHub key', 'anthropic': 'Anthropic key', 'openai': 'OpenAI key', 'slack': 'Slack key', 'stripe': 'Stripe live key', 'google': 'Google key', 'sendgrid': 'SendGrid key', 'npm': 'npm key', 'pypi': 'PyPI key', 'gitlab': 'GitLab key', 'docker': 'Docker key',
         'private': 'Private key', 'file': 'File that holds passwords or keys', 'password': 'Looks like a password', 'address': 'Password in an address'}
KEYS = tuple((kind, tuple(h.encode() for h in hints.split()), re.compile(rb'(?<![A-Za-z0-9])(?:' + rule + rb')')) for kind, hints, rule in (  # a quick look for a word first, because old versions can be hundreds of megabytes
    ('aws', 'AKIA ASIA', rb'(?:AKIA|ASIA)(?![A-Z0-9]{0,9}EXAMPLE)[A-Z0-9]{16}(?![A-Za-z0-9])'),
    ('github', 'ghp_ gho_ ghu_ ghs_ ghr_ github_pat_', rb'gh[pousr]_[A-Za-z0-9]{36,}|github_pat_[A-Za-z0-9_]{60,}'),
    ('anthropic', 'sk-ant-', rb'sk-ant-[A-Za-z0-9]+-[A-Za-z0-9_-]{40,}'),
    ('openai', 'sk-proj- sk-svcacct- sk-admin- T3BlbkFJ', rb'sk-(?:proj|svcacct|admin)-[A-Za-z0-9_-]{40,}|sk-[A-Za-z0-9]{20}T3BlbkFJ[A-Za-z0-9]{20}'),
    ('slack', 'xoxa- xoxb- xoxe- xoxo- xoxp- xoxr- xoxs- xapp- hooks.slack.com/services/T', rb'xox[abeoprs]-[0-9]+-[0-9A-Za-z-]{16,}|xapp-\d-[A-Z0-9]+-\d+-[a-f0-9]{32,}|hooks\.slack\.com/services/T\w{6,}/B\w{6,}/\w{16,}'),
    ('stripe', 'sk_live_ rk_live_', rb'[sr]k_live_[A-Za-z0-9]{16,}'),
    ('google', 'AIza GOCSPX-', rb'AIza[A-Za-z0-9_-]{35}(?![A-Za-z0-9_-])|GOCSPX-[A-Za-z0-9_-]{28}'),
    ('sendgrid', 'SG.', rb'SG\.[A-Za-z0-9_-]{22}\.[A-Za-z0-9_-]{43}'),
    ('npm', 'npm_', rb'npm_[A-Za-z0-9]{36}(?![A-Za-z0-9])'), ('pypi', 'pypi-AgE', rb'pypi-AgE[A-Za-z0-9_-]{50,}'), ('gitlab', 'glpat-', rb'glpat-[A-Za-z0-9_-]{20,}'), ('docker', 'dckr_pat_', rb'dckr_pat_[A-Za-z0-9_-]{27,}'),
    ('private', 'PRIVATE KEY', rb'''-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY(?: BLOCK)?-----(?:\s|\\[nrt]|["'+,]|[\w-]+: [^\n]{0,80}\n)*[A-Za-z0-9+/=]{40}''')))
LOGIN = re.compile(rb'''[a-z][a-z0-9+.-]{1,20}://[^\s:/@"'<>]{0,100}:([^\s/@"'<>]{3,200})@[\w.-]''', re.I)
ASSIGNED = re.compile(rb'''(?:password|passwd|secret|token|api[_-]?key)["']?\s*(?:=>|:=|[:=])\s*["']([^\s"']{16,200})["']''', re.I)
FILES = re.compile(r'\.env([-_~].*|\.(?!example$|sample$|template$|dist$|defaults?$|.*\.(example|sample|template|dist|defaults?)$).+)?|(?!(example|sample|template)\.env$).+\.env|id_(rsa|dsa|ecdsa|ed25519)|.+\.(p12|pfx|jks|keystore|ppk|kdbx|tfstate|tfstate\.backup)|[._]netrc|\.pgpass|\.htpasswd|\.git-credentials|\.credentials\.json', re.I | re.S)
STANDS_FOR = re.compile(rb'^[$%{<*\[]|\$\{|\{\{|^(pass(word|wd)?|pw|pwd|secret|user|token|changeme|x+)$|example|placeholder|your[_-]|dummy', re.I)
_done = {}  # which objects were read before, and what was in them: {git folder: ({ids}, {id: [finds]})}. Only in memory


def by_name(path): return bool(FILES.fullmatch(path.rsplit('/', 1)[-1]))
def mixed(word):
    """Random enough to be a password, and not an ordinary name."""
    counts = [word.count(c) for c in set(word)]; return len(re.findall(rb'\d', word)) > 1 and bool(re.search(rb'[A-Za-z]', word)) and -sum(n / len(word) * math.log2(n / len(word)) for n in counts) > 3.2


def look(data, maybe=False):
    """The finds in one text. mark tells two different keys apart in memory. It is never given to anyone."""
    out = []; add = lambda kind, start, text, sure=True: out.append({'kind': kind, 'line': data.count(b'\n', 0, start) + 1, 'sure': sure, 'mark': hash(text)})
    for kind, hints, rule in KEYS:
        if any(h in data for h in hints):
            for m in rule.finditer(data): add(kind, m.start(), m[0])
    if maybe and b'\0' not in data[:8000]:
        for kind, rule, good in (('password', ASSIGNED, mixed), ('address', LOGIN, bool)):
            for m in rule.finditer(data):
                start, end = data.rfind(b'\n', 0, m.start()) + 1, data.find(b'\n', m.end())
                if (end if end >= 0 else len(data)) - start < 1000 and good(m[1]) and not STANDS_FOR.search(m[1]): add(kind, m.start(), m[1], False)
    return out


def has(words): data = repo.data(words); return bool(look(data)) or any(not STANDS_FOR.search(m[1]) for m in LOGIN.finditer(data))


class Hider:
    """Takes known keys out of a program's output, line by line. One for each run, because a private key goes over many lines."""
    def __init__(self): self.inside = 0
    def __call__(self, line):
        if self.inside:
            self.inside -= 1; plain = line.strip()
            if re.match(r'-----END ', plain): self.inside = 0; return '(key hidden)'
            if re.fullmatch(r'[A-Za-z0-9+/=]*|[\w-]+: .*', plain): return '(key hidden)'
            self.inside = 0
        if re.search(r'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY', line): self.inside = 200; return '(key hidden)'
        data = repo.data(repo.hide(line))
        for _, hints, rule in KEYS:
            if any(h in data for h in hints): data = rule.sub(b'(key hidden)', data)
        return repo.text(data)


# ---------------------------------------------------------------- a whole project
def objects(r, ids, stop):
    """(id, type, content) for each object, one after the other, so a big project never is in memory at once."""
    p = subprocess.Popen([repo.program(), *repo.FIRST, *r.options, 'cat-file', '--batch', '--buffer'], cwd=r.folder, env=repo.settings(**r.env), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, start_new_session=True, bufsize=1024 * 1024)
    def feed():
        try: p.stdin.write(('\n'.join(ids) + '\n').encode()); p.stdin.close()
        except (OSError, ValueError): pass
    writer = threading.Thread(target=feed, daemon=True); writer.start()
    try:
        for _ in ids:
            if stop(): return
            head = p.stdout.readline().decode().split()
            if len(head) != 3: yield (head or ['?'])[0], None, b''; continue
            data = p.stdout.read(int(head[2])); p.stdout.read(1); yield head[0], head[1], data
    finally:
        if p.poll() is None: repo.end(p)
        writer.join(5); p.stdout.close()


def search(folder, commits=None, stop=lambda: False):
    """{'places', 'more', 'whole', 'why'}. whole is False when something couldn't be read, and why says what: then "nothing found" proves nothing.
    With commits, a list as git rev-list takes it, only what these commits bring: that is what a push would send."""
    r = repo.Reading(folder); why, finds, paths, today = [], [], {}, {}; span = commits or ['--all', *(['HEAD'] if r.head else [])]
    if r('rev-parse', '--is-shallow-repository').strip() == 'true': why.append('This copy doesn’t have the project’s whole history.')
    lost = set()
    for line in r('rev-list', '--objects', '--missing=print', *span, timeout=600).splitlines():
        if line.startswith('?'): lost.add(line[1:].split()[0]); continue
        id, _, path = line.partition(' '); paths[id] = path if path or id not in paths else paths[id]
    read, found = _done.setdefault(r.common, (set(), {})); new = [i for i in paths if i not in read]; small, big = [], []
    for line in r('cat-file', '--batch-check=%(objectname) %(objecttype) %(objectsize)', '--buffer', input='\n'.join(new) + '\n', timeout=600).splitlines() if new else ():
        id, kind, size = (line.split() + ['', ''])[:3]
        if kind == 'missing': lost.add(id)
        elif kind == 'tree': read.add(id)
        elif int(size) > BIG: big.append(paths[id] or id[:8])
        else: small.append(id)
    for id, kind, data in objects(r, small, stop) if small else ():
        if kind is None: lost.add(id); continue
        if got := look(data): found[id] = [{**f, 'where': {'commit': 'message', 'tag': 'tag'}.get(kind, 'file')} for f in got]
        read.add(id)
    if not commits and not stop():
        for path in dict.fromkeys(r('ls-files', '-z', '--cached', '--others', '--exclude-standard').split('\0')[:-1]):
            if stop(): break
            if repo.at(r.folder, path) != 'file': continue
            try:
                with open(os.open(os.path.join(r.folder, path), os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), 'rb') as f: data = f.read(BIG + 1)
            except OSError: why.append(f'Koi couldn’t read {path}.'); continue
            if len(data) > BIG: big.append(path); continue
            id = hashlib.new(r.format, b'blob %d\0' % len(data) + data).hexdigest()
            if by_name(path): got = [{'kind': 'file', 'line': None, 'sure': True, 'mark': 0}] if data else []
            else: got = look(data, maybe=True)
            today.setdefault(id, path); finds += [{**f, 'where': 'file', 'file': path, 'now': True, 'id': id} for f in got]
    nothing = hashlib.new(r.format, b'blob 0\0').hexdigest()
    for id, path in reversed(paths.items()):  # the oldest first
        path = path and today.get(id, path)  # git cuts a name with a line break in it
        if path and by_name(path): got = [{'kind': 'file', 'line': None, 'sure': True, 'mark': 0, 'where': 'file'}] if id != nothing else []
        else: got = found.get(id, ())
        finds += [{**f, 'file': (path or None) if f['where'] == 'file' else None, 'now': False, 'id': id, **({'line': None} if f['where'] != 'file' else {})} for f in got]
    if stop(): why.append('The search was stopped before it was done.')
    if lost: why.append(f"Git doesn’t have {len(lost)} old version{'s' if len(lost) > 1 else ''} of files here, so Koi couldn’t look into {'them' if len(lost) > 1 else 'it'}.")
    if big: why.append(f"Too big to read: {', '.join(sorted(set(big))[:3])}{' and more' if len(set(big)) > 3 else ''}.")
    one = {}
    for f in finds: one.setdefault((f['kind'], f['file'] if f['where'] == 'file' else f['id'], f['mark']), f)  # a key that stays while the file changes is one place, not a hundred
    all = sorted(one.values(), key=lambda f: (not f['sure'], not f['now'], f['file'] or '', f['line'] or 0)); shown = [f for f in all if f['sure']][:SURE] + [f for f in all if not f['sure']][:MAYBE]
    with concurrent.futures.ThreadPoolExecutor(4) as pool: when = list(pool.map(lambda f: born(r, f, span, paths) if not stop() else (None, None), shown))
    return {'places': [{**{k: f[k] for k in ('kind', 'sure', 'where', 'file', 'line', 'now', 'id')}, 'name': NAMES[f['kind']], 'commit': c, 'date': d} for f, (c, d) in zip(shown, when)], 'more': len(all) - len(shown), 'whole': not why, 'why': why}


def born(r, f, span, paths):
    """The first commit with this version of the file, and its day."""
    if f['id'] not in paths or f['where'] == 'tag': return None, None
    form = ['--no-show-signature', '--no-ext-diff', '--no-textconv', '--no-renames', '--no-color', '--format=%h %cs', '--abbrev=8', '-s']
    if f['where'] == 'message': out = r.run('log', '-1', *form, f['id']).stdout
    else: out = r.run('-c', 'log.showRoot=true', 'log', *form, f"--find-object={f['id']}", *span, timeout=60).stdout or r.run('log', '-m', *form, f"--find-object={f['id']}", *span, timeout=60).stdout
    return tuple(out.split('\n')[:-1][-1].split()) if out.strip() else (None, None)
