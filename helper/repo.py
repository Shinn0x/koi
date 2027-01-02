"""Every git call Koi makes. No shell, no keyboard, no question that could wait forever, and reading a folder never runs a program that the folder names."""
import contextlib, dataclasses, functools, hashlib, json, os, re, secrets, shutil, signal, subprocess, threading, time, urllib.parse
from pathlib import Path
import system
from refused import Refused

PROTOCOLS = 'https:ssh'
KEEP = ('GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM', 'GIT_CONFIG_NOSYSTEM')  # where the user's own settings are. Every other GIT_ word from outside could point git somewhere else
NOBODY = {'GIT_AUTHOR_NAME': 'Koi', 'GIT_AUTHOR_EMAIL': 'koi@localhost', 'GIT_COMMITTER_NAME': 'Koi', 'GIT_COMMITTER_EMAIL': 'koi@localhost'}  # for Koi's own store only, never in a project
ROOM = 500 * 1024 * 1024  # leave this much of the disk free


class Unsafe(Refused):
    """Git can't read this folder, or not without running something from it."""
    code = 'unsafe'
    def __init__(self, sentence): super().__init__(409, sentence, why=self.code)


class NoGit(Unsafe):
    """The folder doesn't use git. The page can offer to turn it on."""
    code = 'nogit'


@dataclasses.dataclass
class Agent:
    """What the review has to know about one agent."""
    id: str
    folder: str              # where it works: its own copy, or the project's folder
    sid: str = ''            # Claude's session id. Reviews are kept under it, because the id changes when an agent is resumed
    name: str = ''
    base: str | None = None  # the commit where its task began, for an agent without its own copy
    busy: bool = False       # it works right now
    @property
    def key(self): return self.sid or self.id


class Project:
    """What the callers know about one project. read() gives its saved file as a dict, change(how) lets how(dict) change it and saves it, agent(id) gives an Agent or None."""
    def __init__(self, id, folder, state, read, change, agent=lambda id: None):
        if not re.fullmatch(r'[\w-]{1,64}', id, re.A): raise Refused(400, 'That isn’t a project.')
        self.id, self.folder, self.state, self.read, self.change, self.find = id, str(folder), Path(state), read, change, agent
    def agent(self, id):
        if found := self.find(id): return found
        raise Refused(404, 'That agent has closed.')


# ---------------------------------------------------------------- running git
def outside(**more):
    """The environment for git and for project commands: nothing of Koi's own, and nothing that opens a window."""
    return {**{k: v for k, v in os.environ.items() if (k in KEEP or not k.startswith(('GIT_', 'KOI_', 'CLAUDE_CODE_'))) and k not in ('SSH_ASKPASS', 'SSH_ASKPASS_REQUIRE', 'CLAUDECODE', 'TMUX', 'TMUX_PANE')}, **more}


def end(process, wait=5):
    """Asks a program and everything in its group to stop, and makes it after a while."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try: os.killpg(process.pid, sig)
        except (ProcessLookupError, PermissionError): pass
        try: process.wait(wait); return
        except subprocess.TimeoutExpired: pass


_found = {}
def program():
    """Where git is. On a Mac without the developer tools there is only a stand-in that opens a window, so it doesn't count."""
    path = os.environ.get('PATH')
    if not _found.get(path): _found[path] = system.here().git()
    return _found[path]


@functools.lru_cache(maxsize=8)
def _version(git, changed): return tuple(map(int, re.findall(r'\d+', subprocess.run([git, '--version'], stdin=subprocess.DEVNULL, capture_output=True, text=True).stdout)[:2]))
def version():
    """Looked up again when the file changes, so an updated Git counts without a restart."""
    try: return _version(program(), os.stat(program()).st_mtime_ns) if program() else (0, 0)
    except OSError: return (0, 0)
def need(least, what):
    if version() < least: raise Unsafe(f'{what} needs Git {least[0]}.{least[1]} or newer. This computer has {".".join(map(str, version()))}.' if program() else NO_GIT)
NO_GIT = 'Git isn’t installed on this computer. Install it, then try again.'


def ssh():
    """The user's own ssh command, which may name a key, but one that never asks. An unknown server is refused, not accepted."""
    done = subprocess.run([program(), 'config', '--global', '--get', 'core.sshCommand'], stdin=subprocess.DEVNULL, capture_output=True, text=True, env=outside())
    return f"{done.stdout.strip() or 'ssh'} -o BatchMode=yes -o ConnectTimeout=20 -o ServerAliveInterval=15 -o ServerAliveCountMax=3"


def settings(**more): return outside(**{'GIT_TERMINAL_PROMPT': '0', 'GIT_ASKPASS': '', 'GIT_EDITOR': ':', 'GIT_SEQUENCE_EDITOR': ':', 'GIT_SSH_COMMAND': 'ssh -o BatchMode=yes', 'GIT_ALLOW_PROTOCOL': PROTOCOLS, 'LC_ALL': 'C', **more})
FIRST = ('--no-pager', '-c', 'core.fsmonitor=false')
text = lambda data: data.decode('utf-8', 'surrogateescape')
data = lambda words: words if isinstance(words, bytes) else words.encode('utf-8', 'surrogateescape')


def run(args, cwd=None, timeout=30, *, env=None, input=None, raw=False):
    """Runs git and waits. A git that is missing or takes too long has failed, with a sentence in stderr. raw leaves stdout as bytes."""
    if not (git := program()): return subprocess.CompletedProcess(args, 127, b'' if raw else '', NO_GIT)
    try: p = subprocess.Popen([git, *FIRST, *map(str, args)], cwd=cwd, env=settings(**(env or {})), stdin=subprocess.DEVNULL if input is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
    except OSError as e: return subprocess.CompletedProcess(args, 127, b'' if raw else '', f'{e.strerror}: {cwd}')
    try: out, err = p.communicate(None if input is None else data(input), timeout)
    except subprocess.TimeoutExpired:
        end(p); [f.close() for f in (p.stdin, p.stdout, p.stderr) if f]
        return subprocess.CompletedProcess(args, 124, b'' if raw else '', f'Git didn’t finish in {timeout} seconds.')
    return subprocess.CompletedProcess(args, p.returncode, out if raw else text(out), text(err))


def said(done):
    """Git's own reason, in one line, without a password that an address may hold."""
    lines = [l for l in done.stderr.splitlines() if l.strip() and not l.startswith(('hint:', 'warning:'))]; found = next((l for l in lines if l.startswith(('fatal:', 'error:'))), lines[-1] if lines else 'Git gave no reason.')
    return hide(re.sub(r'^(fatal|error): ', '', found))[:300]


def hide(words): return re.sub(r'//[^/@\s]+@', '//', words)


# ---------------------------------------------------------------- names that hold secrets
# The one list for everything: what Review hides, what a commit leaves out, what .gitignore gets, what an ask doesn't show.
EXAMPLE = r'(\.env[^/]*\.(example|sample|template|dist|defaults?)|(example|sample|template)\.env)'  # made to be shared
PRIVATE = (r'\.env([^a-z/][^/]*|rc[^/]*)?|[^/]*\.env|[^/]*\.(pem|key|p12|pfx|ppk|jks|keystore|kdbx|tfstate|tfstate\.[^/]*|tfvars|tfvars\.json)|id_(rsa|dsa|ecdsa|ed25519)[^/]*|id_[^/.]*|[._]netrc|\.npmrc|\.pypirc|\.pgpass|\.htpasswd'
           r'|\.git-credentials|\.dockercfg|kubeconfig|\.?credentials[^/]*|\.?credential(\.[^/]*)?|\.?secrets[^/]*|\.?secret(\.[^/]*)?')
SECRET = re.compile(rf'(?!{EXAMPLE}$)({PRIVATE})', re.I)
GLOBS = ('.env', '.env.*', '.env[-_~]*', '.envrc', '*.env', *(f'!.env*.{x}' for x in ('example', 'sample', 'template', 'dist', 'default', 'defaults')), '!example.env', '!sample.env', '!template.env', '*.pem', '*.key', '*.p12', '*.pfx', '*.ppk', '*.jks', '*.keystore', '*.kdbx', '*.tfstate', '*.tfstate.*', '*.tfvars', '*.tfvars.json',
         'id_rsa*', 'id_dsa*', 'id_ecdsa*', 'id_ed25519*', '.netrc', '_netrc', '.npmrc', '.pypirc', '.pgpass', '.htpasswd', '.git-credentials', '.dockercfg', 'kubeconfig', 'credentials*', '.credentials*', 'credential.*', 'secrets*', '.secrets*', 'secret.*')  # the same for .gitignore
SHUT = {'.ssh', '.aws', '.gnupg', 'secrets', '.secrets', 'credentials'}
def secret(path):
    """Whether a file is private by its name. Its content never leaves the disk."""
    *folders, name = path.rstrip('/').split('/'); return bool(SECRET.fullmatch(name)) or any(f.lower() in SHUT for f in folders)


def at(root, path):
    """What is at a path: 'file', 'link', 'folder', 'other' or None. A folder on the way that is a link counts as nothing, so Koi never follows it out of the project."""
    here = os.fspath(root); parts = path.split('/')
    if os.path.isabs(path) or not path or any(p.lower() in ('', '.', '..', '.git') for p in parts): return None
    for i, part in enumerate(parts):
        here = os.path.join(here, part)
        try: mode = os.lstat(here).st_mode
        except (OSError, ValueError): return None
        kind = {0o100000: 'file', 0o120000: 'link', 0o040000: 'folder'}.get(mode & 0o170000, 'other')
        if i < len(parts) - 1 and kind != 'folder': return None
    return kind


# ---------------------------------------------------------------- reading a folder safely
class Reading:
    """One folder, read without running anything from it: no hooks, no filters or other programs named in its own settings, no questions to the network, no changed file."""
    def __init__(self, folder):
        self.folder = os.path.realpath(folder)
        if not program(): raise Unsafe(NO_GIT)
        if not os.path.isdir(self.folder): raise Unsafe('This folder isn’t there any more.')
        need((2, 26), 'Reading a project safely'); self.options, self.programs, self.own_merge = self.programs_off(); self.env = {'GIT_OPTIONAL_LOCKS': '0', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': 'none'}
        done = self.run('rev-parse', '--is-inside-work-tree', '--show-toplevel', '--absolute-git-dir', '--git-common-dir', '--git-path', 'index', '--git-path', 'objects', '--git-path', 'hooks', '--show-object-format')
        if done.returncode:
            if 'not a git repository' in done.stderr: raise NoGit('This folder doesn’t use Git yet, so Koi can’t show what changed.')
            if 'dubious ownership' in done.stderr: raise Unsafe('This folder belongs to another user of this computer, so Git doesn’t open it.')
            raise Unsafe(f'Koi can’t read this folder safely. Git says: {said(done)}')
        lines = done.stdout.split('\n')[:-1]
        if len(lines) != 8: raise Unsafe('Koi can’t read this folder safely, because its path has a line break in it.')
        inside, top, self.git, *rest, self.format = lines; self.common, self.index, self.objects, self.hooks = (os.path.realpath(os.path.join(self.folder, p)) for p in rest)
        if inside != 'true' or not os.path.samefile(top, self.folder): raise Unsafe('This folder is only a part of a bigger Git project, or its settings point to another folder. Open the project’s main folder instead.')
        self.branch = self.run('symbolic-ref', '-q', '--short', 'HEAD').stdout.strip() or None; self.head = self.run('rev-parse', '-q', '--verify', 'HEAD^{commit}').stdout.strip() or None

    def programs_off(self):
        """Options that switch off each program the folder's own settings name. git config only lists them and runs nothing."""
        done = run(['config', '-z', '--show-scope', '--get-regexp', r'^(filter|hook|merge|lfs)\.'], self.folder)
        if done.returncode not in (0, 1): raise Unsafe(f'Koi can’t read this folder’s Git settings safely. Git says: {said(done)}')
        words = done.stdout.split('\0')[:-1]; found = [(scope, *entry.partition('\n')[::2]) for scope, entry in zip(words[::2], words[1::2])]; mine = lambda scope: scope in ('global', 'system')
        yours = {key: value for scope, key, value in found if mine(scope)}; options, programs, merge = ['-c', 'core.hooksPath=/dev/null'], [], []
        def off(name, *values):
            if '=' in name: raise Unsafe('Koi can’t read this folder safely: its Git settings name a program in a way that Koi can’t switch off.')
            for key, value in values: options.extend(('-c', f'{key}={value}'))
        for name in sorted({name for scope, key, _ in found if not mine(scope) and key.startswith('filter.') and (name := key[7:].rpartition('.')[0])}):
            off(name, *((f'filter.{name}.{v}', yours.get(f'filter.{name}.{v}', 'false' if v == 'required' else '')) for v in ('clean', 'smudge', 'process', 'required') if any(key == f'filter.{name}.{v}' and not mine(scope) for scope, key, _ in found))); programs.append(f'filter {name}')
        for name in sorted({name for _, key, _ in found if key.startswith('hook.') and (name := key[5:].rpartition('.')[0])}): off(name, (f'hook.{name}.enabled', 'false')); programs.append(f'hook {name}')  # newer Git also takes hooks from its settings, and core.hooksPath doesn't stop those
        for scope, key, _ in found:
            if not mine(scope) and key.startswith('merge.') and key.endswith('.driver'): merge.append(key[6:-7])
            if not mine(scope) and key.startswith('lfs.extension.'): raise Unsafe('Koi can’t read this folder safely: its Git settings add a program to Git LFS.')
        return options, programs + [f'merge program {m}' for m in merge], merge

    def run(self, *args, input=None, raw=False, env=None, timeout=60): return run([*self.options, '--literal-pathspecs', *args], self.folder, timeout, env={**self.env, **(env or {})}, input=input, raw=raw)

    def __call__(self, *args, **more):
        """The output, or Unsafe with git's reason."""
        done = self.run(*args, **more)
        if done.returncode: raise Unsafe(f'Koi couldn’t read this folder. Git says: {said(done)}')
        return done.stdout

    def half(self):
        """What was started and isn't finished."""
        for name, what in (('rebase-merge', 'rebase'), ('rebase-apply', 'rebase'), ('MERGE_HEAD', 'merge'), ('CHERRY_PICK_HEAD', 'cherry-pick'), ('REVERT_HEAD', 'revert')):
            if os.path.lexists(os.path.join(self.git, name)): return what

    def hook_files(self):
        """The hooks that would run when Koi writes, by name, with their files."""
        try: found = [f for f in os.scandir(self.real_hooks()) if f.is_file() and os.access(f.path, os.X_OK) and not f.name.endswith('.sample')]
        except OSError: return {}
        return {f.name: f.path for f in sorted(found, key=lambda f: f.name)}
    def real_hooks(self):
        """self.hooks was asked with hooks switched off."""
        return os.path.join(self.folder, run(['rev-parse', '--git-path', 'hooks'], self.folder).stdout.rstrip('\n'))

    def known(self, commit): return bool(re.fullmatch(r'[0-9a-f]{40}([0-9a-f]{24})?', commit or '')) and self.run('cat-file', '-e', f'{commit}^{{commit}}').returncode == 0
    def within(self, commit, later): return self.run('merge-base', '--is-ancestor', commit, later).returncode == 0
    def empty(self): return self('hash-object', '-t', 'tree', '--stdin', input='').strip()

    def blobs(self, ids, env=None, most=1024 * 1024):
        """The contents by id. One that is bigger than most comes back as its size only, and one that is missing as None."""
        ids = [i for i in dict.fromkeys(ids) if i and i.strip('0')]; sizes = {}
        if not ids: return {}
        for line in self('cat-file', '--batch-check=%(objectname) %(objectsize)', input='\n'.join(ids) + '\n', env=env).splitlines(): i, _, size = line.partition(' '); sizes[i] = int(size) if size.isdigit() else None
        small = [i for i in ids if sizes.get(i) is not None and sizes[i] <= most]; out, rest = {i: sizes.get(i) for i in ids}, self('cat-file', '--batch', input='\n'.join(small) + '\n', env=env, raw=True) if small else b''; place = 0
        for i in small: place = rest.index(b'\n', place) + 1; out[i] = rest[place:place + sizes[i]]; place += sizes[i] + 1
        return out


def status(folder):
    """What git status says, without running anything from the folder. ok False means that Koi can't tell, and why says it."""
    out = {'ok': False, 'why': None, 'branch': None, 'head': None, 'files': [], 'half': None, 'programs': []}
    try: r = Reading(folder); rows = r('status', '--porcelain=v2', '-z', '--untracked-files=all', '--ignore-submodules=all', '--find-renames').split('\0')[:-1]
    except Refused as e: return {**out, 'why': str(e)}
    files = []; rows = iter(rows)
    for row in rows:
        kind, was, staged = row[0], None, False
        if kind == '?': path, how = row[2:], 'new'
        elif kind == 'u': path, how = row.split(' ', 10)[10], 'clash'
        elif kind in '12':
            both, path = row[2:4], row.split(' ', 8 if kind == '1' else 9)[-1]; staged = both[0] != '.'
            if kind == '2': was = next(rows)
            how = 'moved' if was and 'R' in both else 'gone' if 'D' in both else 'new' if 'A' in both or was else 'changed'
        else: continue
        if path.startswith('.claude/worktrees/') and path.endswith('/'): continue  # an agent's own copy
        files.append({'path': path, 'was': was if how == 'moved' else None, 'is': how, 'staged': staged, 'secret': secret(path) or bool(was and secret(was))})
    return {**out, 'ok': True, 'branch': r.branch, 'head': r.head, 'files': files, 'half': r.half(), 'programs': [f'hook {name}' for name in r.hook_files()] + r.programs}


def identity(folder):
    """The name and email for commits here, or None when git has none. Koi never makes one up."""
    found = {}
    for entry in run(['config', '-z', '--get-regexp', r'^(user|author)\.(name|email)$'], folder).stdout.split('\0')[:-1]: key, _, value = entry.partition('\n'); found[key] = value.strip()
    name, email = (found.get(f'author.{k}') or found.get(f'user.{k}') for k in ('name', 'email')); return {'name': name, 'email': email} if name and email else None


def introduce(folder, name, email):
    """Saves a name and email, for this project only."""
    name, email = str(name).strip(), str(email).strip()
    if not name or re.search(r'[<>\n\0]', name) or len(name) > 100: raise Refused(400, 'Write the name that your commits should show.')
    if not re.fullmatch(r'[^\s<>@]+@[^\s<>@]+', email) or len(email) > 200: raise Refused(400, 'Write an email address, like name@example.com.')
    for key, value in (('user.name', name), ('user.email', email)):
        if (done := run(['config', '--local', key, value], folder)).returncode: raise Refused(500, f'Git couldn’t save that: {said(done)}')


_turns, _guard = {}, threading.Lock()
@contextlib.contextmanager
def turn(project, wait=False):
    """One action at a time in each project."""
    with _guard: lock = _turns.setdefault(project.id if not wait else f'{project.id}:{wait}', threading.RLock() if wait else threading.Lock())
    if not lock.acquire(blocking=bool(wait)): raise Refused(409, 'Koi is still busy with this project. Try again in a moment.')
    try: yield
    finally: lock.release()


# ---------------------------------------------------------------- copying a project from an address
@dataclasses.dataclass(frozen=True)
class Address:
    url: str
    host: str
    name: str  # a good name for the folder


def address(words):
    """Reads what someone pasted. Only https and ssh, and never with a password in it: it would end up in the project's settings. The refusals don't repeat the address."""
    words = str(words).strip(); no = lambda why: Refused(400, why); bad = 'That isn’t the address of a Git project. It looks like https://github.com/name/project or git@github.com:name/project.'
    if not words: raise no('Paste the address of the project first.')
    if len(words) > 2000 or re.search(r'[\s\x00-\x1f\x7f\\]', words) or words.startswith('-') or '::' in words.split('/')[0]: raise no(bad)
    if m := re.fullmatch(r'([\w.-]+)@([\w.-]+):(?!/)([^:?#]+)', words, re.A): user, host, path, url = m[1], m[2], m[3], words
    else:
        if not re.match(r'[a-z][a-z0-9+.-]*:', words, re.I) and re.match(r'[\w-]+(\.[\w-]+)+/[^/]+/[^/]', words, re.A): words = 'https://' + words
        try: u = urllib.parse.urlsplit(words); host, port = u.hostname or '', u.port
        except ValueError: raise no(bad) from None
        if u.scheme not in ('https', 'ssh') or not u.netloc: raise no('Koi copies projects from https:// and ssh addresses only.' if u.scheme or words.startswith(('/', '.', '~')) else bad)
        if u.password is not None or u.scheme == 'https' and u.username is not None: raise no('This address has a password or key in it. Take it out, and sign in to Git on this computer instead.')
        if u.query or u.fragment: raise no(bad)
        user, path = u.username or '', u.path.strip('/')
        if u.scheme == 'https' and host.lower() in ('github.com', 'www.github.com'): path = '/'.join(path.split('/')[:2])  # copied from the browser, it may point into the project
        url = f"{u.scheme}://{user + '@' if user else ''}{host}{f':{port}' if port else ''}/{path}"
    name = path.rstrip('/').rsplit('/', 1)[-1].removesuffix('.git'); name = re.sub(r'[^\w.-]+', '-', urllib.parse.unquote(name)).strip('.-')
    if not re.fullmatch(r'[A-Za-z0-9]([\w.-]*[A-Za-z0-9])?', host, re.A) or user.startswith('-') or path.startswith('-') or not name: raise no(bad)
    return Address(url, host.lower(), name)


STEPS = (('Receiving objects', 'receive'), ('Resolving deltas', 'join'), ('Updating files', 'files'))
WRONG = ((r'could not read Username|Authentication failed|terminal prompts disabled|Repository not found|repository .* not found|HTTP 40[134]|error: 40[134]', 'This project is private, or it isn’t there.', 'Check the address. If it is private, sign in to Git on this computer first.'),
         (r'Host key verification failed', 'This computer doesn’t know that server yet, and Koi doesn’t accept it for you.', 'Connect to it once in a terminal, check what it shows, then try again: ssh {host}'),
         (r'Permission denied|Could not read from remote repository', 'The server didn’t accept your SSH key.', 'Add your key there, or use the https address.'),
         (r'Could not resolve host', 'This computer can’t find that server.', 'Check the address and your internet connection.'),
         (r'too slow|timed out|Connection reset|unexpected disconnect|early EOF|Failed to connect|Could not connect', 'The server stopped answering.', 'Try again in a moment.'),
         (r'No space left', 'The disk is full.', 'Make some room, then try again.'))


class Copy:
    """Copies a project. It grows in a hidden folder beside its place, and moves there when it is whole. Koi writes that folder down first, so a crash can be cleaned up."""
    def __init__(self, address, target, notes=None, options=()):
        self.address, self.target, self.id = address, Path(target).absolute(), secrets.token_hex(6); self.options, self.said = options, None; self.notes = Path(notes or system.state_folder() / 'copies'); self.hidden = self.target.parent / f'.koi-new-{self.id}'
        self.state, self.step, self.percent, self.mb, self.why, self.hint, self.process, self.thread, self.asked, self.lock = 'new', 'connect', None, 0.0, None, None, None, None, False, threading.Lock()

    def view(self): return {'state': self.state, 'step': self.step, 'percent': self.percent, 'mb': self.mb, 'why': self.why, 'hint': self.hint}  # state: new, copying, done, failed or cancelled
    def free(self): return shutil.disk_usage(self.target.parent).free

    def start(self):
        if not program(): raise Refused(409, NO_GIT)
        parent = self.target.parent
        if not parent.is_dir(): raise Refused(400, 'The folder for the copy isn’t there.')
        if not empty(self.target): raise Refused(409, 'There are already files in that folder. Choose another name.')
        if self.free() < ROOM: raise Refused(507, 'There is less than 500 MB free on this disk. Make some room first.')
        try:
            self.notes.mkdir(parents=True, exist_ok=True, mode=0o700); self.note().write_text(json.dumps({'folder': str(self.hidden)})); self.hidden.mkdir(mode=0o700)
            s = self.hidden.stat(); self.note().write_text(json.dumps({'folder': str(self.hidden), 'mark': [s.st_dev, s.st_ino], 'pid': os.getpid()}))
        except OSError as e: self.sweep(); raise Refused(403, f'Koi can’t write there: {e.strerror}.') from None
        self.state = 'copying'; self.thread = threading.Thread(target=self.work, daemon=True); self.thread.start(); return self

    def note(self): return self.notes / f'{self.id}.json'
    def sweep(self): forget(self.note())

    def cancel(self):
        with self.lock:
            self.asked = True
            if self.process: end(self.process)
        if self.thread and self.thread is not threading.current_thread(): self.thread.join(15)

    def work(self):
        errors = []; slow = ('-c', 'http.lowSpeedLimit=1000', '-c', f'http.lowSpeedTime={self.patience}'); inner = self.hidden / 'copy'
        try:
            with self.lock:
                if self.asked: return self.over('cancelled')
                self.process = subprocess.Popen([program(), *FIRST, *slow, *self.options, 'clone', '--progress', '--no-recurse-submodules', '--origin', 'origin', '--', self.address.url, str(inner)], cwd=self.hidden, env=settings(GIT_SSH_COMMAND=ssh()), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, start_new_session=True)
            watch = threading.Thread(target=self.watch, daemon=True); watch.start(); rest = b''
            while new := self.process.stderr.read1(4096):
                *lines, rest = re.split(rb'[\r\n]', rest + new); rest = rest[-4096:]
                for line in lines: self.heard(text(line), errors)
            self.heard(text(rest), errors); code = self.process.wait(); self.process.stderr.close()
            if self.asked: return self.over('cancelled')
            if self.why: return self.over('failed')
            if code: self.said = '\n'.join(errors)[-2000:]; return self.over('failed', *self.reason('\n'.join(errors)))
            if not empty(self.target): return self.over('failed', 'Files appeared in that folder while Koi was copying, so it was left alone.', 'Choose another name.')
            os.rename(inner, self.target); self.percent = 100; self.over('done')
        except OSError as e: self.over('failed', f'Koi couldn’t finish the copy: {e.strerror}.', None)

    patience = 30  # seconds a server may be silent
    def watch(self):
        while self.process.poll() is None:
            try: low = self.free() < ROOM
            except OSError: low = False
            if low: self.why, self.hint = 'The disk is almost full, so Koi stopped.', 'Make some room, then try again.'; return end(self.process)
            time.sleep(.5)

    def heard(self, line, errors):
        for words, step in STEPS:
            if m := re.search(words + r':\s+(\d+)%(?:.*?([\d.]+) (KiB|MiB|GiB))?', line):
                self.step, self.percent = step, int(m[1])
                if m[2]: self.mb = round(float(m[2]) * {'KiB': 1 / 1024, 'MiB': 1, 'GiB': 1024}[m[3]], 1)
                return
        if line.strip(): errors.append(hide(line.strip())); del errors[:-50]

    def reason(self, errors):
        for pattern, why, hint in WRONG:
            if re.search(pattern, errors, re.I): return why, hint.replace('{host}', self.address.host)
        return f"Git couldn’t copy it: {said(subprocess.CompletedProcess((), 1, '', errors))}", None

    def over(self, state, why=None, hint=None): self.sweep(); self.why, self.hint = why or self.why, hint or self.hint; self.state = state


def empty(folder):
    """Whether something can be put there: nothing yet, or a real folder without files."""
    try: return not os.path.lexists(folder) or not os.path.islink(folder) and not os.listdir(folder)
    except OSError: return False


def forget(note):
    """Removes a half copy, but only the very folder that Koi made and wrote down."""
    try: saved = json.loads(note.read_text()); folder = Path(saved['folder']); mark = saved.get('mark')
    except (OSError, ValueError, KeyError, TypeError): return
    try: s = folder.lstat(); mine = mark == [s.st_dev, s.st_ino] or not mark and empty(folder)
    except OSError: mine = False
    if mine and re.fullmatch(r'\.koi-new-[0-9a-f]{12}', folder.name) and folder.is_dir() and not folder.is_symlink(): shutil.rmtree(folder, ignore_errors=True)
    note.unlink(missing_ok=True)


def tidy(notes=None):
    """When Koi starts: removes what a copy left behind when the computer or Koi stopped in the middle."""
    for note in Path(notes or system.state_folder() / 'copies').glob('*.json'): forget(note)


def brings(folder):
    """What a copied project has for Claude, by name only, so you can look before an agent starts there."""
    root = Path(folder); claude = sorted(p.name for p in (root / '.claude').iterdir()) if at(root, '.claude') == 'folder' else []; modules = []
    if at(root, '.gitmodules') == 'file': modules = run(['config', '--no-includes', '-z', '--file', str(root / '.gitmodules'), '--get-regexp', r'^submodule\..*\.path$'], root).stdout.split('\0')[:-1]
    return {'claude': claude, 'mcp': at(root, '.mcp.json') is not None, 'instructions': at(root, 'CLAUDE.md') is not None, 'submodules': sorted(m.partition('\n')[2] for m in modules)}
