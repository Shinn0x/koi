"""Puts Koi on this computer, updates it, and takes it away again.

~/.local/bin/koi                 a small starter. Running agents call it, so it works at every moment
~/.local/share/koi/<version>/    one version of Koi and its page
~/.local/share/koi/current       points to the version in use
~/.local/share/koi/tools/        Koi's own Python and tmux, when the computer had none
~/.local/share/koi/source        where updates come from"""
import contextlib, fcntl, hashlib, http.client, json, os, re, shlex, shutil, signal, socket, subprocess, sys, tempfile, time
from pathlib import Path

VERSION_FOLDER = re.compile(r'[0-9]+(\.[0-9]+)*-[0-9a-f]{8}')
STATE = ('copies', 'desk', 'documents', 'drafts', 'folders', 'helper.log', 'hooks-copy.json', 'hooks.json', 'page.json', 'projects', 'records', 'removed.json', 'review', 'rules', 'rules-drafts.json', 'rules-reader.json', 'run', 'starts', 'tmux.conf', 'tmux.sock', 'undo', 'usage.json', 'wsl-hold')  # what Koi keeps in its state folder
PAPERS = {'drafts': r'd-[0-9a-f]{6}\.json', 'projects': r'p-[0-9a-f]{8}\.(json|where)', 'projects/forgotten': r'p-[0-9a-f]{8}\.(json|where)', 'copies': r'[0-9a-f]{12}\.json', 'records': r'f-[0-9a-f]{10}\.json', 'starts': r'koi-[0-9a-f]{6}\.json'}  # unfinished projects, boards, half copies, reviews, and agents that just start
STORES = re.compile(r'f-[0-9a-f]{10}(-sha256)?\.git')  # what files looked like, and backups of what was undone
# The older Koi was a Python file at the same path. A call that began just before the first update can still
# end up as "python3 <this file>", so for Python the shell part is a text, and the last line starts it properly.
STARTER = """#!/bin/sh
# Koi: start Claude Code agents, and let the Koi page show and control them.
# Koi's installer made this file. koi update and koi uninstall take care of it.
''':'
here=$(cd -P {share}/current 2>/dev/null && pwd -P) && [ -x {python} ] || {{ echo "Koi is not complete. Run its installer again." >&2; exit 1; }}
{path}{kept}export KOI_BIN={bin} KOI_WEB="$here/web"{image}
exec {python} -E "$here/koi.py" "$@"
'''
import os, sys; os.execv('/bin/sh', ['/bin/sh', *sys.argv])
"""


def share(): return Path.home() / '.local/share/koi'
def command(): return Path.home() / '.local/bin/koi'


# ---------------------------------------------------------------- files
def files(folder):
    """Everything in a folder, by name, without what Python and Koi add later."""
    return {f.relative_to(folder).as_posix(): f.read_bytes() for f in sorted(Path(folder).rglob('*')) if f.is_file() and '__pycache__' not in f.parts and f.name != 'starter'}


def stamp(found):
    """A short name for exactly this content."""
    h = hashlib.sha256()
    for name in sorted(found): h.update(f'{name}\0{len(found[name])}\0'.encode() + found[name])
    return h.hexdigest()[:8]


def put(path, data, mode=0o644):
    """Replaces a file in one step, so nobody ever sees half of it."""
    path.parent.mkdir(parents=True, exist_ok=True); new = path.with_name(f'.{path.name}.{os.getpid()}'); new.write_bytes(data); new.chmod(mode); os.replace(new, path)


def point(link, to): new = link.with_name(f'.{link.name}.{os.getpid()}'); new.unlink(missing_ok=True); new.symlink_to(to); os.replace(new, link)


def away(folder, name):
    """Deletes one thing in a folder of Koi's. A name that leads anywhere else is refused, and a link is removed without following it."""
    folder, path, home = Path(os.path.realpath(folder)), Path(folder) / name, Path(os.path.realpath(Path.home()))
    if not name or name in ('.', '..') or '/' in name or folder == home or folder in home.parents: raise ValueError(f'Koi won’t delete {path}')
    if path.is_symlink() or not path.is_dir(): path.unlink(missing_ok=True)
    else: shutil.rmtree(path)


def is_koi(path):
    """Whether a file is Koi's own command: the starter, or the older Koi that was one Python file."""
    try: start = path.read_bytes()[:400].decode('utf-8', 'replace') if path.is_file() else ''
    except OSError: return False
    return bool(re.match(r'#!/bin/sh\n# Koi: start Claude Code agents|#!/usr/bin/env python3\n"""Koi: start Claude Code agents', start))


def versions(): return [p for p in share().iterdir() if VERSION_FOLDER.fullmatch(p.name) and p.is_dir() and not p.is_symlink()] if share().is_dir() else []
def link(): p = share() / 'current'; return os.readlink(p) if p.is_symlink() else None
def source(): p = share() / 'source'; return p.read_text().strip() if p.is_file() else ''


# ---------------------------------------------------------------- the helper
def helper(k):
    """The process behind Koi's socket, when it really is a Koi helper of this user."""
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2); s.connect(str(k.folder / 'run' / 'koi.sock'))
            pid = k.system.peer(s)
    except OSError: return None
    args = k.system.words(pid)
    return pid if pid > 1 and pid != os.getpid() and args[-1:] == ['helper'] and 'koi' in ' '.join(args) else None


def end(k, pid):
    """Stops one helper. The agents it started keep running."""
    with contextlib.suppress(ProcessLookupError): os.kill(pid, signal.SIGTERM)
    stop = time.time() + 5
    while not k.system.gone(pid):
        if time.time() > stop: return False
        time.sleep(.05)
    return True


def answers(k):
    import koi
    c = koi.SocketConnection(k.folder / 'run' / 'koi.sock')
    try: c.request('GET', '/folders'); return c.getresponse().status == 200
    except (OSError, http.client.HTTPException): return False
    finally: c.close()


def patience(): return float(os.environ.get('KOI_WAIT') or 15)  # the tests wait less


def renew(k, old):
    """Replaces the running helper by one of the current version. True when the new one answers."""
    import koi
    if k.system.service_restart():
        stop = time.time() + patience(); new = None
        while time.time() < stop and not ((new := helper(k)) and new != old and answers(k)): time.sleep(.1)
        if not new or new == old: return False
        if old: end(k, old)  # one that was started without the service
        return answers(k)
    now = helper(k)
    if now and not end(k, now): return False
    stop = time.time() + 5
    while now and koi.answering(k) and time.time() < stop: time.sleep(.05)  # its last threads can hold the socket a moment longer
    return koi.wake(k) and answers(k)


# ---------------------------------------------------------------- set up
class Before:
    """How things were, to go back to when the new version doesn't work."""
    def __init__(self, k):
        import koi
        bin = command(); self.k, self.current, self.source, self.folders = k, link(), source(), {p.name for p in versions()}
        self.link = os.readlink(bin) if bin.is_symlink() else None; self.starter = bin.read_bytes() if bin.is_file() else None; self.helper = helper(k)
        self.service = k.system.service_file.read_bytes() if k.system.service_file and k.system.service_file.is_file() else None; self.fresh = not (k.folder / 'run').exists()
        saved = koi.page_saved(k.folder); self.page = saved['port'] if saved.get('mode') == 'helper' and saved.get('on') and koi.page_ready(saved['port'], 1) else None

    def back(self):
        if self.starter is None: command().unlink(missing_ok=True)
        elif self.link: point(command(), self.link)
        else: put(command(), self.starter, 0o755)
        if self.current: point(share() / 'current', self.current)
        else: (share() / 'current').unlink(missing_ok=True)
        if self.source: put(share() / 'source', (self.source + '\n').encode())
        else: (share() / 'source').unlink(missing_ok=True)
        for p in versions():
            if p.name not in self.folders: away(share(), p.name)

    def first(self):
        """A first installation that was stopped: its service and helper go too, or the service would look for Koi for ever."""
        k = self.k; k.system.service_stop()  # before its files go: a helper that is just starting would write some of them again
        if self.service is None: k.system.service_remove()
        else: put(k.system.service_file, self.service)
        if (now := helper(k)) and now != self.helper: end(k, now)
        self.back()
        if self.fresh: clear(k)


@contextlib.contextmanager
def undoable():
    """Closing the terminal ends a program on the spot. Here it becomes an error like any other, so what was begun is undone."""
    def leave(number, frame): raise SystemExit(128 + number)
    old = {s: signal.signal(s, leave) for s in (signal.SIGHUP, signal.SIGTERM) if signal.getsignal(s) != signal.SIG_IGN}  # nohup means: go on
    try: yield
    finally:
        for s, was in old.items(): signal.signal(s, was)


def deaf():
    """Undoing must not be stopped halfway itself."""
    for s in (signal.SIGHUP, signal.SIGTERM, signal.SIGINT): signal.signal(s, signal.SIG_IGN)


@contextlib.contextmanager
def alone():
    """Two installs at the same time would undo each other's work."""
    at = os.open(share(), os.O_RDONLY); free = True
    try:
        try: fcntl.flock(at, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError: free = False
        except OSError: pass  # some network disks have no locks
        yield free
    finally: os.close(at)


def starter(python, tmux, origin):
    q = lambda p: shlex.quote(str(p)); kind, _, where = origin.partition(' ')
    kept = ''.join(f'[ -n "${{{name}:-}}" ] || {{ {name}={q(os.environ[name])}; export {name}; }}\n' for name in ('KOI_STATE', 'CLAUDE_CONFIG_DIR') if os.environ.get(name) and '\n' not in os.environ[name])  # chosen folders, for terminals that don't know them
    return STARTER.format(kept=kept, share=q(share()), python=q(python), bin=q(command()), path=f'PATH={q(tmux)}:$PATH; export PATH\n' if tmux else '', image=f' KOI_IMAGE={q(where)}' if kind == 'image' else '').encode()


def service_env():
    """What the helper needs to find Claude Code. Its installer puts it in ~/.local/bin, which may not be on the path yet."""
    path, own = os.environ.get('PATH', ''), str(command().parent)
    return {**os.environ, 'PATH': path if shutil.which('claude') or own in path.split(':') else f'{path}:{own}'}


def install(k):
    """The installer's last step. It runs from the unpacked files and puts them in their place."""
    import doctor, koi
    take = lambda name: os.environ.pop(name, None) or ''; python, tmux, origin, version = take('KOI_PYTHON'), take('KOI_TMUX'), take('KOI_FROM'), take('KOI_VERSION')
    if not (python and origin and version): return koi.fail('Koi’s installer runs this. To get the newest Koi, run: koi update')
    here = Path(__file__).resolve().parent; new = files(here); share().mkdir(parents=True, exist_ok=True); os.environ.pop('KOI_WEB', None); os.environ['KOI_BIN'] = str(command())
    for name in ('KOI_STATE', 'CLAUDE_CONFIG_DIR'):
        if os.environ.get(name): os.environ[name] = os.path.abspath(os.environ[name])
    if version != f'{koi.VERSION}-{stamp(new)}': return koi.fail('The installer is damaged, so nothing was changed. Download it again.')
    if len(os.fsencode(k.folder / 'run' / 'koi.sock')) > doctor.SOCKET_ROOM: return koi.fail(f'The path to Koi’s folder is too long, so nothing was changed: {k.folder}\nSet KOI_STATE to a folder with a shorter path, then run this again.')
    if (command().exists() or command().is_symlink()) and not is_koi(command()): return koi.fail(f'{command()} is another program. Move it first, then run this again.')
    if not k.system.service_mine(): return koi.fail(f'{k.system.service_file} belongs to another program, so nothing was changed. Move it first, then run this again.')
    with alone() as mine, undoable():
        if not mine: return koi.fail('Koi is already being installed in another window.')
        before = Before(k); first = before.starter is None
        try:
            for name, data in new.items():
                if name.endswith('.py'): compile(data, name, 'exec')
            script = starter(python, tmux, origin); place(version, new, script); point(share() / 'current', version); put(command(), script, 0o755); put(share() / 'source', (origin + '\n').encode())
            service = k.system.service_install(command(), service_env())
            works = koi.wake(k) and answers(k) if first and service else first or renew(k, before.helper) and (not before.page or koi.page_ready(before.page))
        except BaseException as e:
            deaf()
            if first: before.first()
            else:
                before.back()
                if before.service is not None: put(k.system.service_file, before.service)
                if (now := helper(k)) != before.helper or not now and before.page: k.system.service_install(command(), service_env()); renew(k, now)
            if isinstance(e, (OSError, SyntaxError)): return koi.fail(f'Koi couldn’t be installed, so nothing was changed: {e}')
            raise
        if not works and not first: return go_back(k, before)
        with contextlib.suppress(OSError): tidy(version, before.current)
    # The new Koi is in place now. Whatever goes wrong while saying so must not look like a failed install.
    try: greet(k, version, before, service, works)
    except Exception: print('Start the page with: koi up')
    return 0


def place(version, new, script):
    """Unpacks beside the old version. A folder that is already there gets its files one by one, because it may be in use."""
    to = share() / version
    if to.is_dir():
        for name, data in new.items():
            if not (to / name).is_file() or (to / name).read_bytes() != data: put(to / name, data)
        return put(to / 'starter', script)
    temp = share() / f'.new-{os.getpid()}'
    try:
        for name, data in {**new, 'starter': script}.items(): put(temp / name, data)
        os.replace(temp, to)
    finally: away(share(), temp.name)


def go_back(k, before):
    import koi
    now = helper(k); before.back(); k.system.service_install(command(), service_env())
    if renew(k, now): return koi.fail('The new version doesn’t work here, so Koi went back to the old one. Your agents keep running.')
    return koi.fail('The new version doesn’t work here, so Koi went back to the old one, but its helper didn’t start. See why with: koi doctor')


def tidy(version, before):
    """Keeps this version and the one before it, and the tools they use."""
    old = sorted((p for p in versions() if p.name != version), key=lambda p: (p.name == before, p.stat().st_mtime), reverse=True)
    for p in old[1:]: away(share(), p.name)
    used = ''.join((p / 'starter').read_text(errors='replace') for p in versions() if (p / 'starter').is_file())
    for p in (share() / 'tools').iterdir() if (share() / 'tools').is_dir() else ():
        if f'/koi/tools/{p.name}' not in used: away(share() / 'tools', p.name)
    if (share() / 'tools').is_dir() and not any((share() / 'tools').iterdir()): (share() / 'tools').rmdir()


def greet(k, version, before, service, works):
    import koi
    if before.starter is None: print('Koi is installed.')
    elif before.current == version: print('Koi is installed again. Your agents keep running.')
    else: print(f"Koi is updated to {koi.VERSION}. Your agents keep running.")
    if not works: print('Its helper didn’t start yet. See why with: koi doctor')
    if not service: print('This computer has no user services, so koi up will start the helper each time.')
    if before.starter is not None and (koi.page_saved(k.folder).get('mode') == 'docker' or koi.Box().ours): print('The page in Docker is still the old one. Renew it with: koi up' if source().startswith('image ') else f"The page in Docker is still the old one. Renew it with:\n  docker pull {os.environ.get('KOI_IMAGE') or 'shin31/koi'}\n  koi up\nOr show it without Docker: koi up --no-docker")
    bin = command().parent
    if str(bin) not in os.environ.get('PATH', '').split(':'): print(f'Add it to your path, then open a new terminal:\n  {path_line(k)}')
    if before.starter is None:
        for _, text, fix in k.system.notes(): print(text + (''.join(f'\n  {part}' for part in fix.splitlines()) if fix else ''))
        print('\nStart the page:             koi up\nStart an agent in a folder: koi\nSee if anything is missing: koi doctor')


def path_line(k):
    shell = os.path.basename(os.environ.get('SHELL') or '')
    if shell == 'fish': return 'fish_add_path ~/.local/bin'
    return '''echo 'export PATH="$HOME/.local/bin:$PATH"' >> ''' + ('~/.zshrc' if shell == 'zsh' else k.system.bash_file if shell == 'bash' else '~/.profile')


# ---------------------------------------------------------------- update
def update(k):
    """Gets the newest installer from where this Koi came from and runs it."""
    import koi
    kind, _, where = source().partition(' '); now = link()
    if kind not in ('release', 'image') or not where or not now: return koi.fail('This Koi wasn’t put here by its installer, so it can’t update itself. Run the installer once.')
    print('Looking for a newer Koi…', flush=True)
    with tempfile.TemporaryDirectory(prefix='koi-') as t:
        script = Path(t) / 'install.sh'; wrong = from_docker(where, script) if kind == 'image' else from_release(os.environ.get('KOI_RELEASE') or where, script)
        if wrong: return koi.fail(f'{wrong}\nKoi stays as it is.')
        text = script.read_text(errors='replace'); found = re.search(r"^version='([0-9.]+-[0-9a-f]{8})'$", text, re.M)
        if not found or text.rstrip().splitlines()[-1] != 'main "$@" </dev/null': return koi.fail('What came back isn’t Koi’s installer.\nKoi stays as it is.')
        number = lambda name: tuple(map(int, name.split('-')[0].split('.')))
        if (found[1] == now or number(found[1]) < number(now)) and whole(now): print(f'You already have the newest Koi, {koi.VERSION}.'); return 0
        before = Before(k); code = subprocess.run(['sh', str(script)], stdin=subprocess.DEVNULL).returncode
        if code and link() != now: return go_back(k, before)  # it was stopped halfway
        return 1 if code else 0


def whole(version):
    """Whether nothing is missing. If something is, the installer brings it back."""
    try: return version.endswith('-' + stamp(files(share() / version))) and subprocess.run(['tmux', '-V'], capture_output=True).returncode == 0
    except OSError: return False


def from_release(address, to):
    for name in ('install.sh.sha256', 'install.sh'):
        if not fetch(f'{address}/{name}', to.with_name(name)): return f'Koi couldn’t get {address}/{name}'
    want = (to.with_name('install.sh.sha256').read_text(errors='replace').split() or [''])[0]
    return None if hashlib.sha256(to.read_bytes()).hexdigest() == want else 'The download is not complete or not the right file. Try again.'


def fetch(address, to):
    for tool in (['curl', '-fsSL', '--connect-timeout', '20', '--speed-limit', '500', '--speed-time', '60', '-o', str(to), address], ['wget', '-q', '-O', str(to), address]):
        if shutil.which(tool[0]): return subprocess.run(tool, stdin=subprocess.DEVNULL).returncode == 0
    return False


def from_docker(image, to):
    import koi
    if not shutil.which('docker'): return f'This Koi came from the Docker image {image}, but Docker isn’t installed.'
    d = koi.docker()
    if subprocess.run([*d, 'pull', '-q', image], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL).returncode: return f'Docker couldn’t get {image}.'
    with open(to, 'wb') as f: return None if subprocess.run([*d, 'run', '--rm', image, 'install'], stdin=subprocess.DEVNULL, stdout=f).returncode == 0 else f'{image} didn’t give its installer.'


# ---------------------------------------------------------------- uninstall
def running(k):
    """The agents that still run, or None when Koi can't tell."""
    try:
        with socket.socket(socket.AF_UNIX) as s: s.connect(str(k.tmux.sock))
    except OSError: return []  # nobody is behind it
    try: r = k.tmux.run('list-sessions', '-F', '#{session_name}\t#{session_path}')
    except OSError: return None
    if r.returncode: return [] if 'no server' in r.stderr else None
    return [tuple(line.split('\t', 1)) for line in r.stdout.splitlines()]


def refusal(k):
    agents = running(k)
    if agents is None: return 'Koi can’t see whether agents are still running, because tmux doesn’t answer. Nothing was removed.'
    if agents: return 'These agents are still running, so nothing was removed:\n' + ''.join(f'  {name}  {folder}\n' for name, folder in agents) + 'Stop and remove them on the page, or go to each one with koi attach <name> and type /exit. Then run koi uninstall again.'


def mine_to_remove(k):
    """What is Koi's in each folder. Anything else stays."""
    s, here = share(), command()
    inside = [p.name for p in sorted(s.iterdir()) if p.name in ('current', 'source', 'tools') or re.match(r'\.(new-|lock$|current\.|source\.)', p.name) or p in versions()] if s.is_dir() else []
    return here if is_koi(here) else None, inside


def clear(k):
    """Empties Koi's state folder and says what couldn't go. In a folder that you chose yourself, something of yours can
    have the same name, so there only Koi's own files are deleted, one by one, and folders only when they are empty."""
    folder, left = k.folder, []; own = folder != Path.home() / '.local/state/koi' or folder.is_symlink()
    def tried(what, path):
        try: what()
        except FileNotFoundError: pass
        except OSError as e: left.append(f'{e.filename or path}: {e.strerror}')
    if own:
        import talk; drawer = folder / 'talk'; mine = [p for p in drawer.glob('koi-*') if talk.OURS.fullmatch(p.name) and not p.is_symlink()] if not drawer.is_symlink() else []  # waiting messages and pictures
        said = [q for p in mine for q in ([q for q in p.iterdir() if talk.PICTURE_ID.fullmatch(q.name)] if p.is_dir() else [p])]
        for p in (*(folder / name for name in STATE if name != 'run'), folder / 'run/key', folder / 'run/koi.sock', *(p for p in folder.glob('hooks-*.json') if re.fullmatch(r'hooks-(copy-)?[0-9a-f]{8}\.json', p.name)), *said):
            if p.is_symlink() or p.exists() and not p.is_dir(): tried(p.unlink, p)
        for p in (folder / 'rules').glob('*/*.md') if not (folder / 'rules').is_symlink() else ():
            if re.fullmatch(r'[0-9a-f]{16}/\d{13}-[0-9a-f]{8}\.md', p.relative_to(folder / 'rules').as_posix()): tried(p.unlink, p)
        shelves = {name: folder / name for name in PAPERS if not (folder / name).is_symlink() and not (folder / name.split('/')[0]).is_symlink()}
        for name, shelf in shelves.items():
            for p in shelf.glob('*') if shelf.is_dir() else ():
                if re.fullmatch(PAPERS[name] + r'(\.bak)?(\.new)?(\.broken-\d{13})?', p.name) and not p.is_dir(): tried(p.unlink, p)
        papers = [] if (folder / 'documents').is_symlink() else [p for p in (folder / 'documents').glob('d-*') if re.fullmatch('d-[0-9a-f]{12}', p.name) and p.is_dir() and not p.is_symlink()]  # Koi's copies of documents for tasks
        for p in papers: tried(lambda: shutil.rmtree(p), p)
        kept = [folder / name for name in ('review', 'undo') if not (folder / name).is_symlink()]
        for p in (p for d in kept if d.is_dir() for p in d.iterdir() if STORES.fullmatch(p.name) and p.is_dir() and not p.is_symlink()): tried(lambda: shutil.rmtree(p), p)
        for d in (*(shelves[name] for name in sorted(shelves, reverse=True)), *kept, folder / 'desk', *([] if (folder / 'documents').is_symlink() else [folder / 'documents']), *(folder / 'rules').glob('*/'), folder / 'rules', folder / 'run', *(p for p in mine if p.is_dir()), drawer):
            with contextlib.suppress(OSError): d.rmdir()
    else:
        for p in list(folder.iterdir()) if folder.is_dir() else (): tried(lambda: away(folder, p.name), p)
    if folder.is_dir() and Path(os.path.realpath(folder)) not in (home := Path(os.path.realpath(Path.home())), *home.parents):
        try: folder.rmdir()
        except OSError: left.append(f'{folder}: it holds something that isn’t Koi’s')
    return left


def agents_copies(k):
    """The copies that agents worked in. They are in your projects, and Koi never deletes them by itself."""
    homes = []
    for p in sorted((k.folder / 'records').glob('f-*.json')):
        with contextlib.suppress(OSError, ValueError, AttributeError): homes.append(json.loads(p.read_text()).get('folder'))
    return [c for h in dict.fromkeys(h for h in homes if isinstance(h, str)) for c in sorted(Path(h, '.claude/worktrees').glob('koi-*')) if c.is_dir() and not c.is_symlink()]


def uninstall(k, yes=False):
    import koi
    if why := refusal(k): return koi.fail(why)
    box = koi.Box(); kind, _, where = source().partition(' '); service = k.system.service_file; service = service if service and service.exists() and k.system.service_mine() else None; bin, inside = mine_to_remove(k)
    print('This removes Koi from this computer:\n')
    for what, path in (('command', bin), ('program', share() if inside else None), ('service', service), ('its settings, key and list of folders', k.folder), ('old versions of Claude’s rules', k.folder / 'rules' if (k.folder / 'rules').is_dir() else None), ('your projects’ tasks', k.folder / 'projects' if (k.folder / 'projects').is_dir() else None), ('backups of what you undid', k.folder / 'undo' if any((k.folder / 'undo').glob('f-*.git')) else None), ('page in Docker', f'the container {box.name}' if box.ours else None)):
        if path: print(f'  {path}  ({what})')
    print('\nYour projects, Claude Code and its settings in ~/.claude stay.', flush=True)
    if mine := agents_copies(k): print('These copies that your agents worked in stay too:\n' + '\n'.join(f'  {c}' for c in mine), flush=True)
    if not yes:
        if not sys.stdin.isatty(): return koi.fail('\nNothing was removed. To remove it without being asked, run: koi uninstall --yes')
        try: said = input('\nRemove Koi? [y/N] ')
        except EOFError: said = ''
        if said.strip().lower() not in ('y', 'yes'): print('Nothing was removed.'); return 1
        if why := refusal(k): return koi.fail(why)  # one may have started since
    with contextlib.redirect_stdout(None): stopped = koi.down(k)
    if stopped: return koi.fail('The page didn’t stop, so nothing was removed.')
    if service: k.system.service_stop(); k.system.service_remove()
    if (pid := helper(k)) and not end(k, pid): return koi.fail(f'Koi’s helper (process {pid}) didn’t stop, so its files are still there. Run koi uninstall again.')
    k.system.release()
    # From here on no new module can be loaded: this program removes itself. The command goes last.
    left = clear(k); _, inside = mine_to_remove(k)
    for name in inside:
        try: away(share(), name)
        except OSError as e: left.append(f'{e.filename or share() / name}: {e.strerror}')
    try: share().rmdir()
    except FileNotFoundError: pass
    except OSError: left.append(f'{share()}: it holds something that isn’t Koi’s')
    if bin: bin.unlink(missing_ok=True)
    print('\nKoi is removed.'); image = where if kind == 'image' else os.environ.get('KOI_IMAGE') or 'shin31/koi' if box.ours else None
    if image: print(f'Its Docker image is still there. Remove it with: docker image rm {image}')
    if left: print('These are still there:\n' + ''.join(f'  {l}\n' for l in left), end='')
    return 0
