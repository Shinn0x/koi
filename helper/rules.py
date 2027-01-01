"""Claude's rules: reads and saves CLAUDE.md, for all projects or for one. No request can name another file, so nothing else
in the Claude folder can ever be opened here. The only other name is AGENTS.md, when a project's CLAUDE.md is a link to it."""
import contextlib, errno, hashlib, os, re, secrets, shutil, stat, subprocess, threading, time
from pathlib import Path
import starter

NAME, LINKED, LIMIT, KEEP, RECENT = 'CLAUDE.md', 'AGENTS.md', 100_000, 20, 40
OLD = re.compile(r'\d{13}-[0-9a-f]{8}')
FULL, LOCKED = (errno.ENOSPC, errno.EDQUOT), (errno.EACCES, errno.EPERM, errno.EROFS)
CHANGED = 'This file changed on disk. Nothing was saved.'


def git(folder, *args):
    """Only questions that can't make git run a program from the project's own settings."""
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    try: r = subprocess.run(['git', '-C', folder, '-c', 'core.fsmonitor=false', *args], capture_output=True, text=True, timeout=5, env=env)
    except (OSError, subprocess.SubprocessError, UnicodeDecodeError): return ''
    return r.stdout if r.returncode == 0 else ''


def main_copy(folder):
    """The project's first folder, also when this one is a second working copy of it (a git worktree)."""
    first = git(folder, 'worktree', 'list', '--porcelain').split('\n\n')[0].splitlines()
    return first[0][9:] if first and first[0].startswith('worktree ') and 'bare' not in first else ''


def at_project(koi, folder):
    """Not your home folder itself, Koi's own planning folder or Claude's."""
    at = Path(os.path.realpath(folder)); return at != koi.user and not any(at.is_relative_to(os.path.realpath(p)) for p in (koi.home, koi.user / '.claude', koi.folder))


class File:
    """One CLAUDE.md, held open so that every check is about the same file."""
    def __init__(self, folder, name, d, fd=None, raw=None): self.folder, self.name, self.d, self.fd, self.raw, self.path = folder, name, d, fd, raw, os.path.join(folder, name)

    @property
    def stamp(self): return 'none' if self.raw is None else hashlib.sha256(os.fsencode(self.path) + b'\0' + self.raw).hexdigest()
    def again(self): os.lseek(self.fd, 0, os.SEEK_SET); return read_all(self.fd)


def read_all(fd):
    out = b''
    while len(out) <= LIMIT and (part := os.read(fd, LIMIT + 1 - len(out))): out += part
    return out


class Rules:
    def __init__(self, koi, refused): self.koi, self.no, self.lock, self.saved, self.belongs = koi, refused, threading.Lock(), {}, {}  # saved: what Koi wrote last, by path, and the old version it replaced

    # ---- which file
    def allowed(self, folder):
        """The same folders the page may start agents in, and those where an agent already works. Never one of Claude's own."""
        if any(Path(folder).is_relative_to(os.path.realpath(p)) for p in (self.koi.home, self.koi.user / '.claude')): return False
        return self.koi.permitted(folder) or folder in self.at_work()

    def at_work(self): return {os.path.realpath(a['folder']) for a in self.koi.agents() if a['folder']}

    def root(self, folder):
        """The folder whose CLAUDE.md is the project's, and whether this one is a separate copy of it."""
        real = lambda p: os.path.realpath(p) if p else ''; top = real(git(folder, 'rev-parse', '--show-toplevel').rstrip('\n')); main = real(main_copy(folder)) if top else ''
        for p in (main, top):
            if p and p != str(self.koi.user) and os.path.isdir(p) and self.allowed(p): return p, p == main != top, True
        return folder, False, bool(top)

    def place(self, which, project):
        """(folder, name to show, uses git). For all projects nothing from the page goes into the path."""
        if which == 'all':
            if project is not None: raise self.no(400, 'The rules for all projects don’t belong to one folder.')
            return os.path.realpath(self.koi.home), self.koi.tidy(self.koi.home), False
        if which != 'project': raise self.no(400, 'Choose the rules for all projects or for one.')
        folder = os.path.realpath(self.koi.where(project))
        if not self.allowed(folder): raise self.no(403, 'Koi can’t open rules in that folder. Use a project inside your home, or run koi allow in it first.')
        if not os.path.isdir(folder): raise self.no(404, 'That folder doesn’t exist yet.')
        root, _, uses = self.root(folder); return root, self.koi.tidy(root), uses

    # ---- opening it
    @contextlib.contextmanager
    def opened(self, which, folder):
        """Links are never followed, except from CLAUDE.md to AGENTS.md in the same project folder."""
        fds = []
        def get(*a, **k): fds.append(os.open(*a, **k)); return fds[-1]
        try:
            try: d = get(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            except FileNotFoundError: raise self.no(404, 'Claude’s folder isn’t there yet. Start Claude Code once first.') from None
            except OSError: raise self.no(403, 'Koi isn’t allowed to open that folder.') from None
            name = NAME
            with contextlib.suppress(OSError):
                to = os.readlink(NAME, dir_fd=d); name = LINKED if which == 'project' and os.path.normpath(to) == LINKED else None
            if not name: raise self.no(403, 'CLAUDE.md is a link to another place, so Koi won’t open it.')
            try: fd = get(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=d)
            except FileNotFoundError:
                if name == LINKED: raise self.no(404, 'CLAUDE.md is a link to AGENTS.md, and that file is missing.') from None
                yield File(folder, name, d); return
            except PermissionError: raise self.no(403, f'Koi isn’t allowed to read {name}.') from None
            except OSError: raise self.no(403, f'{name} isn’t a normal file, so Koi won’t open it.') from None
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_nlink != 1: raise self.no(403, f'{name} isn’t a normal file of yours, so Koi won’t open it.')
            raw = read_all(fd)
            if len(raw) > LIMIT: raise self.no(413, f'{name} is too big to edit here.')
            yield File(folder, name, d, fd, raw)
        finally:
            for fd in fds: os.close(fd)

    def text(self, raw):
        """What the page shows: plain line ends, without the hidden mark some programs put in front."""
        try: text = raw.decode('utf-8-sig')
        except UnicodeDecodeError: text = '\0'
        if '\0' in text: raise self.no(415, 'This file isn’t plain text that Koi can read, so it was left alone.')
        return text.replace('\r\n', '\n').replace('\r', '\n')

    def now(self, f): return {'state': 'missing' if f.raw is None else 'file', 'text': '' if f.raw is None else self.text(f.raw), 'stamp': f.stamp}

    # ---- what the page asks for
    def read(self, which, project=None):
        folder, label, uses = self.place(which, project); there = lambda *p: os.path.lexists(os.path.join(folder, *p)); mine = which == 'project'
        try:
            with self.opened(which, folder) as f: out = {**self.now(f), 'label': f'{label}/{f.name}'}
        except self.no as e:
            if which == 'all' and e.status == 404: out = {'state': 'missing', 'text': '', 'stamp': 'none', 'label': f'{label}/{NAME}'}
            else: e.more = {**e.more, 'label': f'{label}/{NAME}'}; raise
        return {**out, 'project': label if mine else None, 'config': not mine and folder != os.path.realpath(self.koi.user / '.claude'), 'git': uses, 'agentsMd': mine and there(LINKED), 'elsewhere': [n for n in ('.claude/CLAUDE.md', 'CLAUDE.local.md', '.claude/rules') if mine and there(*n.split('/'))],
                'copies': [a['id'] for a in self.agents(which, folder) if a['copy']], 'about': starter.facts(folder) if mine and out['state'] == 'missing' else None, 'draft': self.koi.writer.at(folder) if mine else None, 'every': self.count_all() if mine else None}

    def home_of(self, folder):
        """The folder of the project that this one belongs to. Asks git only when the answer isn't plain to see."""
        at = os.path.realpath(folder)
        return at if os.path.isdir(os.path.join(at, '.git')) or not any(os.path.lexists(p / '.git') for p in (Path(at), *Path(at).parents)) else self.root(at)[0]

    def projects(self):
        """For the list to choose from: projects with running agents first, then the folders used last."""
        out = {}
        def add(folder, agent=0):
            if not os.path.isdir(at := os.path.realpath(folder)) or not self.allowed(at): return
            at = self.home_of(at); one = out.setdefault(at, {'project': self.koi.tidy(at), 'name': os.path.basename(at) or at, 'agents': 0, 'rules': os.path.lexists(os.path.join(at, NAME))}); one['agents'] += agent
        for a in self.koi.agents():
            if a['folder'] and at_project(self.koi, a['folder']) and not self.koi.writer.works(a['id']): add(a['folder'], 1)
        for folder in self.koi.allowed()[:RECENT]: add(folder)
        return list(out.values())

    def mark(self, agents):
        """Tells the page which project each agent belongs to, or None when it has no project folder."""
        now = time.time()
        for a in agents:
            folder = a['folder']; known = self.belongs.get(folder)
            if not known or now - known[0] > 60:
                known = self.belongs[folder] = now, self.koi.tidy(self.home_of(folder)) if folder and os.path.isdir(folder) and at_project(self.koi, folder) else None
                while len(self.belongs) > 200: del self.belongs[next(iter(self.belongs))]
            a['project'] = known[1]
        return self.koi.writer.mark(agents)

    def count_all(self):
        """How many lines the rules for all projects have. None when Koi can't open them."""
        try:
            with self.opened('all', self.place('all', None)[0]) as f: text = self.text(f.raw or b''); return text.count('\n') + (not text.endswith('\n') and bool(text))
        except self.no as e: return 0 if e.status == 404 else None

    def agents(self, which, folder):
        """The running agents these rules are for. One in its own copy of the project gets them only after a merge."""
        out, seen = [], {}
        for a in self.koi.agents():
            if self.koi.writer.works(a['id']): continue  # it closes by itself
            if which == 'all': out.append({'id': a['id'], 'copy': False}); continue
            at = os.path.realpath((a.get('copy') or {}).get('path') or a['folder'] or '/nowhere')
            if at not in seen: seen[at] = self.root(at) if os.path.isdir(at) else ('', False, False)
            if seen[at][0] == folder: out.append({'id': a['id'], 'copy': seen[at][1]})
        return out

    def save(self, which, project, text, stamp):
        if not isinstance(text, str) or not isinstance(stamp, str) or '\0' in text: raise self.no(400, 'Koi couldn’t read that request.')
        try: new = text.replace('\r\n', '\n').replace('\r', '\n').encode()
        except UnicodeEncodeError: raise self.no(400, 'There is a broken character in that text.') from None
        folder, label, _ = self.place(which, project)
        with self.lock, self.opened(which, folder) as f:
            if f.stamp != stamp: raise self.no(409, CHANGED, now=self.now(f))
            if f.raw is not None and not os.access(f.name, os.W_OK, dir_fd=f.d): raise self.no(403, f'{f.name} is read-only. Nothing was changed.')
            new = self.like(f.raw, new)
            if len(new) > LIMIT: raise self.no(413, 'These rules are too long to save here. Nothing was changed.')
            try: kept = self.keep(f.path, f.raw)
            except OSError as e: raise self.no(507 if e.errno in FULL else 500, 'Koi couldn’t keep a copy of the old rules, so nothing was saved.') from None
            try: self.write(which, f, new)
            except OSError as e: raise self.no(*((507, 'The disk is full. Nothing was changed.') if e.errno in FULL else (403, 'The folder doesn’t allow changes. Nothing was changed.') if e.errno in LOCKED else (500, 'Koi couldn’t save the file. Nothing was changed.'))) from None
            late = f.again() if f.raw is not None else None
            if late not in (None, f.raw):  # another program wrote in the last moment: its text is kept too
                with contextlib.suppress(OSError): self.keep(f.path, late)
            done = File(folder, f.name, None, None, new); self.saved[f.path] = done.stamp, kept
        return {'stamp': done.stamp, 'text': self.text(new), 'label': f'{label}/{f.name}', 'backup': kept, 'late': late != f.raw, 'agents': self.agents(which, folder)}

    def undo(self, which, project, stamp):
        """Puts back what was there before Koi saved, or takes a new file away again. Only while the file is still exactly what Koi wrote."""
        folder, _, _ = self.place(which, project)
        with self.lock, self.opened(which, folder) as f:
            wrote, before = self.saved.get(f.path, (None, None))
            if not wrote: raise self.no(409, 'Koi was started again since then, so it can’t undo this. The old text is in Old versions.')
            if not f.stamp == stamp == wrote: raise self.no(409, 'This file changed since you saved it, so Koi left it alone.', now=self.now(f))
            try:
                old = (self.shelf(f.path) / f'{before}.md').read_bytes() if before else None; self.keep(f.path, f.raw)
                if before: self.write(which, f, old)
                else: self.take_away(f)
            except OSError as e: raise self.no(507 if e.errno in FULL else 500, 'Koi couldn’t undo that. Nothing was changed.') from None
            del self.saved[f.path]
        return self.read(which, project)

    def take_away(self, f):
        """Moves the file aside, looks at it once more, and only then deletes it. If another program wrote in the last moment, its file comes back."""
        tmp = f'.{NAME}.koi-{secrets.token_hex(6)}'; os.rename(f.name, tmp, src_dir_fd=f.d, dst_dir_fd=f.d); mine = False
        try:
            fd = os.open(tmp, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=f.d)
            try: mine = read_all(fd) == f.raw
            finally: os.close(fd)
            if not mine: raise self.no(409, 'This file changed since you saved it, so Koi left it alone.')
        finally:
            if not mine: self.put_new(tmp, f)
            with contextlib.suppress(FileNotFoundError): os.unlink(tmp, dir_fd=f.d)

    def like(self, old, new):
        """The new text with the line ends, the last line end and the hidden first mark that the old file had."""
        if new and not new.endswith(b'\n') and (not old or old.endswith(b'\n')): new += b'\n'
        if not old: return new
        pairs = old.count(b'\r\n'); new = new.replace(b'\n', b'\r\n') if pairs > old.count(b'\n') - pairs else new
        return b'\xef\xbb\xbf' + new if old.startswith(b'\xef\xbb\xbf') else new

    def write(self, which, f, new):
        """Writes beside the file, looks once more, and only then puts it in its place, whole."""
        tmp = f'.{NAME}.koi-{secrets.token_hex(6)}'; fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o666 if f.raw is None else 0o600, dir_fd=f.d); at = os.path.join(f.folder, tmp)
        try:
            with open(fd, 'wb') as out: out.write(new); out.flush(); os.fsync(out.fileno())
            if f.raw is not None:
                with contextlib.suppress(OSError): os.chown(tmp, -1, os.fstat(f.fd).st_gid, dir_fd=f.d)
                with contextlib.suppress(OSError): shutil.copystat(f.path, at, follow_symlinks=False)
                os.chmod(tmp, stat.S_IMODE(os.fstat(f.fd).st_mode), dir_fd=f.d); os.utime(tmp, dir_fd=f.d)
            with self.opened(which, f.folder) as now:
                if now.stamp != f.stamp: raise self.no(409, CHANGED, now=self.now(now))
            if f.raw is None: self.put_new(tmp, f)
            else: os.replace(tmp, f.name, src_dir_fd=f.d, dst_dir_fd=f.d)
            with contextlib.suppress(OSError): os.fsync(f.d)
        finally:
            with contextlib.suppress(FileNotFoundError): os.unlink(tmp, dir_fd=f.d)

    def put_new(self, tmp, f):
        try: return os.link(tmp, f.name, src_dir_fd=f.d, dst_dir_fd=f.d)  # unlike a rename, this never replaces a file
        except FileExistsError: there = True
        except OSError: there = os.path.lexists(f.path)  # a disk without such links
        if there: raise self.no(409, CHANGED)
        os.rename(tmp, f.name, src_dir_fd=f.d, dst_dir_fd=f.d)

    # ---- old versions, in Koi's own folder and only for you
    def shelf(self, path): return self.koi.folder / 'rules' / hashlib.sha256(os.fsencode(path)).hexdigest()[:16]

    def kept(self, shelf):
        try: return sorted((p for p in shelf.iterdir() if OLD.fullmatch(p.stem) and p.suffix == '.md'), reverse=True)
        except OSError: return []

    def keep(self, path, raw):
        if raw is None: return None
        shelf = self.shelf(path); shelf.parent.mkdir(mode=0o700, exist_ok=True); shelf.mkdir(mode=0o700, exist_ok=True); old = self.kept(shelf)
        if old and old[0].read_bytes() == raw: return old[0].stem
        at = max(int(time.time() * 1000), int(old[0].stem[:13]) + 1 if old else 0); p = shelf / f'{at}-{hashlib.sha256(raw).hexdigest()[:8]}.md'
        try:
            with open(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f: f.write(raw); f.flush(); os.fsync(f.fileno())
        except OSError: p.unlink(missing_ok=True); raise
        for gone in self.kept(shelf)[KEEP:]: gone.unlink(missing_ok=True)
        return p.stem

    def mine(self, which, project):
        folder, _, _ = self.place(which, project)
        with self.opened(which, folder) as f: return self.kept(self.shelf(f.path))

    def old(self, which, project=None): return [{'id': p.stem, 'at': int(p.stem[:13]), 'lines': len(p.read_bytes().splitlines())} for p in self.mine(which, project)]

    def old_text(self, which, project, wanted):
        p = next((p for p in self.mine(which, project) if p.stem == wanted), None)
        if not p: raise self.no(404, 'That old version isn’t there any more.')
        return {'text': self.text(p.read_bytes())}
