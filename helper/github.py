"""GitHub, through its own program gh. Koi never sees the sign-in: it only asks gh whether there is one, and lets git ask gh directly.
Nothing here runs before you click."""
import os, re, shlex, shutil, subprocess
import leaks, repo
from board import ANY
from refused import Refused

HOST = 'github.com'
GET = 'Koi needs GitHub’s program gh for this. Get it from cli.github.com.'
NAME, OWNER = re.compile(r'(?!\.{1,2}$)[A-Za-z0-9_.-]{1,100}'), re.compile(r'[A-Za-z0-9][A-Za-z0-9-]{0,38}(_[A-Za-z0-9]+)?')
TOKEN = re.compile(r'gh[a-z]_\w+|github_pat_\w+')


def program(): return shutil.which('gh')


def gh(*args, timeout=30):
    """(exit code, what it wrote, its errors). 124 when it didn't answer in time. It gets no keyboard, so it can't ask anything."""
    env = repo.outside(GH_HOST=HOST, GH_PROMPT_DISABLED='1', GH_NO_UPDATE_NOTIFIER='1', NO_COLOR='1', LC_ALL='C', GIT_TERMINAL_PROMPT='0')
    try: p = subprocess.Popen([program(), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, start_new_session=True)
    except OSError: return 127, '', ''
    try: out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired: repo.end(p); p.stdout.close(); p.stderr.close(); return 124, '', ''
    return p.returncode, repo.text(out), TOKEN.sub('…', repo.hide(repo.text(err)))


def signed_in():
    """Only the exit code counts. What it prints is thrown away unread."""
    try: return subprocess.run([program(), 'auth', 'status', '--active', '--hostname', HOST], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=repo.outside(GH_PROMPT_DISABLED='1'), timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired): return False


def lend(host):
    """Git may ask gh for the sign-in of github.com, and of nothing else."""
    if host != HOST or not program(): return ()
    key = f'credential.https://{HOST}.helper'; return ('-c', f'{key}=', '-c', f'{key}=!{shlex.quote(program())} auth git-credential')


def reason(err): return re.sub(r'^(GraphQL|HTTP \d+|error): ', '', next((l.strip() for l in err.splitlines() if l.strip()), 'it gave no reason'))[:300]


class GitHub:
    def __init__(self, koi, projects): self.koi, self.projects, self.busy = koi, projects, set()

    def lend(self, host): return lend(host)

    def state(self):
        out = {'state': 'missing', 'owners': [], 'why': ''}
        if not program(): return out
        if not signed_in(): return {**out, 'state': 'signed out'}
        code, me, _ = gh('api', 'user', '--jq', '.login'); me = me.strip(); more, orgs, _ = gh('api', 'user/orgs', '--jq', '.[].login') if not code else (1, '', '')
        if code or not OWNER.fullmatch(me): return {**out, 'state': 'ready', 'why': 'GitHub didn’t answer. Check your internet connection, then try again.'}
        return {**out, 'state': 'ready', 'owners': [{'name': me, 'you': True}] + [{'name': o, 'you': False} for o in orgs.split() if not more and OWNER.fullmatch(o)]}

    def login(self):
        if not program(): raise Refused(409, GET, why='missing')
        return self.koi.login_open([program(), 'auth', 'login', '--hostname', HOST, '--web', '--git-protocol', 'https', '--skip-ssh-key'])

    # ---- what would be sent
    def ready(self, id, again=False):
        """Looks at the project without running anything from it. Returns how to read it."""
        folder = self.projects.folder(id); d = self.projects.boards.get(id)[0]
        if d['github'] and d['github']['sent']: raise Refused(409, 'This project is already on GitHub.', why='there')
        try: r = repo.Reading(folder)
        except repo.NoGit: raise Refused(409, 'This project doesn’t use Git yet.', why='nogit') from None
        origin = r.run('config', '--get', 'remote.origin.url').stdout.strip()
        if origin and not (d['github'] and origin == d['github']['url'] + '.git'): raise Refused(409, f'This project already has an address to send to: {repo.hide(origin)}', why='origin')
        if not r.head or not r.branch: raise Refused(409, 'There is nothing to send yet. Make a first commit.', why='empty')
        names = {line.partition(' ')[2] for line in r('rev-list', '--objects', r.head, timeout=300).splitlines()} - {''}  # every file of every commit, not only the last
        if bad := sorted(n for n in names if repo.secret(n)): raise Refused(409, f"A file that can hold passwords or keys is in this project’s history, so Koi didn’t send it: {', '.join(bad[:5])}", why='secret', files=bad[:50])
        if keys := [p for p in leaks.search(folder, commits=[r.head])['places'] if p['sure']]: raise Refused(409, f"There is a key in this project’s history, so Koi didn’t send it: {keys[0]['name']} in {keys[0]['file'] or 'a commit message'}{', line ' + str(keys[0]['line']) if keys[0]['line'] else ''}. Turn that key off first.", why='secret', files=sorted({p['file'] for p in keys if p['file']})[:50])
        return r

    def look(self, id):
        r = self.ready(id); files = r('ls-tree', '-r', '-z', '--name-only', r.head).split('\0')[:-1]
        return {'name': os.path.basename(r.folder), 'commits': int(r('rev-list', '--count', r.head)), 'files': files[:200], 'count': len(files), 'branch': r.branch}

    # ---- sending
    def create(self, id, owner=None, name=None, public=False, again=False):
        if id in self.busy: raise Refused(409, 'Koi is already sending this project.')
        self.busy.add(id)
        try:
            have = self.projects.boards.get(id)[0]['github']
            if again and (not have or have['sent']): raise Refused(409, 'There is nothing to send again.')
            if not again and not have: self.check(owner, name)
            if not program(): raise Refused(409, GET, why='missing')
            r = self.ready(id)
            if not signed_in(): raise Refused(409, 'Sign in to GitHub first.', why='signed out')
            if not have: self.make(id, owner, name, public)  # one that is half done is never made twice
            self.send(id, r)
        finally: self.busy.discard(id)

    def check(self, owner, name):
        if not isinstance(owner, str) or not OWNER.fullmatch(owner): raise Refused(400, 'Choose who owns it.', field='owner')
        if not isinstance(name, str) or not NAME.fullmatch(name) or name.endswith('.git'): raise Refused(400, 'A repository name can have letters, numbers, dots, dashes and underscores.', field='name')

    def there(self, owner, name):
        """'empty' or 'full' when the repository exists, False when it doesn't, None when GitHub doesn't say."""
        code, said, err = gh('repo', 'view', f'{owner}/{name}', '--json', 'isEmpty', '--jq', '.isEmpty'); return ('empty' if said.strip() == 'true' else 'full') if not code else False if 'Could not resolve to a Repository' in err else None

    def make(self, id, owner, name, public):
        taken = Refused(409, f'{owner} already has a repository with this name. Choose another one.', field='name')
        mine = self.projects.boards.get(id)[0].get('asked') == [owner, name]; now = self.there(owner, name)  # asked: Koi stopped right after it had asked for this one
        if now and not (mine and now == 'empty'): raise taken
        with self.koi.lock: self.projects.boards.change(id, ANY, lambda d: d.update(asked=[owner, name]))
        code, _, err = (0, '', '') if now else gh('repo', 'create', f'{owner}/{name}', '--public' if public is True else '--private', timeout=60)
        if code and 'already exists' in err: raise taken
        if code == 124:  # it may have been made all the same, so look before saying anything
            if (now := self.there(owner, name)) is None: raise Refused(502, 'Koi can’t see whether GitHub made the repository. Look at github.com before you try again.', why='unknown')
            if not now: raise Refused(502, 'GitHub didn’t make the repository: it didn’t answer in time')
        elif code: raise Refused(502, f'GitHub didn’t make the repository: {reason(err)}')
        self.note(id, url=f'https://{HOST}/{owner}/{name}', owner=owner, name=name, public=public is True, sent=False)

    def note(self, id, **new):
        with self.koi.lock: self.projects.boards.change(id, ANY, lambda d: d.update(github={**(d['github'] or {}), **new}))

    def send(self, id, r):
        """Sends exactly the commit that was looked through for keys. An agent can have made a new one since then."""
        url = self.projects.boards.get(id)[0]['github']['url'] + '.git'; said = None
        if not r.run('config', '--get', 'remote.origin.url').stdout.strip() and (done := repo.run(['remote', 'add', 'origin', url], r.folder)).returncode: said = done
        if not said and (done := repo.run([*self.lend(HOST), 'push', 'origin', f'{r.head}:refs/heads/{r.branch}'], r.folder, 1800)).returncode: said = done
        if said: raise Refused(502, 'The repository exists, but it is still empty. Your files are safe on this computer.', why='half', said=TOKEN.sub('…', repo.said(said)), project=self.projects.view(id))
        for key, value in (('remote', 'origin'), ('merge', f'refs/heads/{r.branch}')): repo.run(['config', f'branch.{r.branch}.{key}', value], r.folder)  # what --set-upstream does for a branch
        self.note(id, sent=True)
