"""Push, pull request and deploy. Each has two steps, as in change.py: look() collects what will happen, go() does it, but only if all is still exactly what look() showed.
Koi only adds commits. It never overwrites what is there, never sends a tag, and never runs a deploy command that you didn't type."""
import hashlib, json, os, re, shlex, tempfile, time
from pathlib import Path
import change, check, github, leaks, repo, run
from repo import Refused

now = lambda: int(time.time() * 1000)
s = check.s
def halt(why, text): return {'why': why, 'text': text}


def look(project, what, body):
    facts, stop, more = collect(project, what, body); return {'facts': facts, 'seen': change.digest(facts), 'stop': stop, **more.get('out', {})}


def go(project, what, body, seen):
    if what == 'deploy' and (going := run.running(project.id, 'deploy')): return {'run': going.id}
    if what == 'pr': words(body)
    with repo.turn(project):
        facts, stop, more = collect(project, what, body)
        if (sum := change.digest(facts)) != seen and not (stop and not seen): raise change.Changed(facts, sum, stop)
        if stop: raise Refused(409, stop['text'], why=stop['why'])
        return DO[what](project, body, facts, more)


def collect(project, what, body):
    if what not in FACTS or not isinstance(body, dict): raise Refused(400, 'Koi doesn’t know what to do.')
    return FACTS[what](project, body)


def note(project, what, **new): project.change(lambda d: d.setdefault('sent', {}).update({what: {**d['sent'].get(what, {}), **new, 'at': now()}}))
def clean(text, most=4000): hide = leaks.Hider(); return '\n'.join(map(hide, text.splitlines()))[:most]


# ---------------------------------------------------------------- the other side
class There:
    """Where git would really send to, and what is there now."""
    def __init__(self, r):
        self.r, self.stop, self.url, self.to, self.host, self.name = r, None, None, None, None, None; done = r.run('remote', 'get-url', '--push', '--all', 'origin'); found = done.stdout.split('\n')[:-1]  # after all rules in the settings that change an address
        if done.returncode or not found: self.stop = halt('nohub', 'This project isn’t on GitHub yet.'); return
        if len(found) > 1: self.stop = halt('address', 'This project sends to two places at once. Koi only sends to one. Change it in a terminal: git remote -v'); return
        try: a = repo.address(found[0])
        except Refused as e: self.stop = halt('address', f'Koi can’t use this project’s address. {e}'); return
        path = re.sub(r'^(?:\w+://)?(?:[^/@]*@)?[^/:]+(?::\d+(?=/))?[:/]', '', a.url).strip('/').removesuffix('.git'); self.url, self.host, self.name, self.to = found[0], a.host, path, f'{a.host}/{path}'

    def git(self, *args, timeout=60): return repo.run([*self.r.options, *github.lend(self.host), *args], self.r.folder, timeout, env={'GIT_SSH_COMMAND': repo.ssh()})
    def fail(self, done):
        why = next(((w, h) for p, w, h in repo.WRONG if re.search(p, done.stderr, re.I)), (f'{self.host} didn’t answer as it should: {clean(repo.said(done), 300)}', '')); return Refused(502, ' '.join(filter(None, why)).replace('{host}', self.host), why='there')
    def heads(self):
        done = self.git('ls-remote', '--heads', self.url)
        if done.returncode: raise self.fail(done)
        return {ref.removeprefix('refs/heads/'): id for id, _, ref in (l.partition('\t') for l in done.stdout.splitlines())}
    def fetch(self, id, branch):
        """Gets commits that are only there. No file and no branch of yours changes."""
        if id and not self.r.known(id):
            done = self.git('fetch', '-q', '--no-tags', '--no-write-fetch-head', '--no-recurse-submodules', self.url, f'refs/heads/{branch}', timeout=600)
            if done.returncode or not self.r.known(id): raise self.fail(done)
        return id
    def hub(self):
        """What GitHub says about the project, or {} when Koi can't know."""
        if self.host != github.HOST or not github.program(): return {}
        code, said, _ = github.gh('repo', 'view', self.name, '--json', 'visibility,isArchived,nameWithOwner,url,defaultBranchRef')
        try: return json.loads(said) if not code else {}
        except ValueError: return {}


def start(project):
    """(how to read the folder, the other side, facts that every kind of sending has, a reason to stop)"""
    r = repo.Reading(project.folder); facts = {'folder': r.folder, 'commit': r.head, 'here': r.branch}
    if not r.head: return r, None, facts, halt('empty', 'There is nothing to send yet. Make a first commit.')
    if not r.branch: return r, None, facts, halt('branch', 'This folder isn’t on a branch. Switch to one first.')
    t = There(r); return r, t, {**facts, 'to': t.to, 'host': t.host}, t.stop


def cargo(project, r, span, public):
    """What the commits bring: their titles, the people in them, and keys."""
    lines = r('rev-list', '--max-count=50', '--format=%s', *span).split('\n')[:-1]; found = leaks.search(r.folder, commits=span); marks = project.read().get('marks', {})
    people = [] if public is False else sorted(set(r('rev-list', '--format=%an <%ae>%n%cn <%ce>', '--no-commit-header', *span).split('\n')[:-1]))[:20]
    return {'count': int(r('rev-list', '--count', *span)), 'commits': [{'id': a[7:15], 'text': b[:200]} for a, b in zip(lines[::2], lines[1::2])], 'people': people, 'unread': found['why'],
            'places': [{**{k: p[k] for k in ('name', 'kind', 'file', 'line', 'commit', 'date')}, 'key': check.key(p)} for p in found['places'] if p['sure'] and not marks.get(check.key(p))], 'open': len(repo.status(r.folder)['files'])}


def hook(r):
    p = r.hook_files().get('pre-push')
    if not p: return None
    data = Path(p).read_bytes(); return {'text': clean(data.decode('utf-8', 'replace')), 'sum': hashlib.sha256(data).hexdigest()}


def secret_stop(facts): return halt('secret', f"One of these commits has a key in it: {facts['places'][0]['name']} in {facts['places'][0]['file'] or 'its message'}. Turn it off first.") if facts['places'] else None
def command(facts, branch): return ['push', '--porcelain', '--no-follow-tags', '--recurse-submodules=no', 'origin', f"{facts['commit']}:refs/heads/{branch}"]


def send(t, facts, branch):
    """'sent' or 'unknown', or Refused with what the other side said. If the answer is lost, Koi looks there. It never sends twice."""
    hooks = ('-c', f'core.hooksPath={t.r.real_hooks()}') if facts['hook'] else ()  # without one on the screen all hooks stay off, so a new one can't slip in
    done = t.git(*hooks, *command(facts, branch), timeout=1800)
    if not done.returncode: return 'sent'
    try: there = t.heads().get(branch)
    except Refused: return 'unknown'
    if there == facts['commit']: return 'sent'
    said = clean('\n'.join(l for l in done.stderr.splitlines() if not l.startswith('hint:'))[-3000:]); raise Refused(502, f'{t.host} or a hook of this project said no. Nothing was sent.', why='refused', said=said)


# ---------------------------------------------------------------- push
def push_facts(project, body):
    r, t, facts, stop = start(project)
    if stop: return facts, stop, {}
    info = t.hub(); there = t.fetch(t.heads().get(r.branch), r.branch); known = [there] if there else [i for i in t.heads().values() if r.known(i)]; public = {'PUBLIC': True, 'PRIVATE': False, 'INTERNAL': False}.get(info.get('visibility'))
    facts |= {'public': public, 'url': f'https://{t.host}/{t.name}' if t.host == github.HOST else None, 'branch': r.branch, 'there': there, 'behind': int(r('rev-list', '--count', there, f'^{r.head}')) if there else 0, 'hook': hook(r), **cargo(project, r, [r.head, *(f'^{i}' for i in known)], public)}
    facts['command'] = shlex.join(['git', *command(facts, r.branch)])
    if there == r.head: stop = halt('same', f'{r.branch} has the same commits here and there.'); (project.read().get('sent', {}).get('push') or {}).get('is') in ('unknown', 'started') and note(project, 'push', **{'is': 'sent'})
    elif info.get('isArchived'): stop = halt('archived', 'This project is archived on GitHub, so nothing can be sent.')
    elif facts['behind']: stop = halt('behind', f"{t.host} has {s(facts['behind'], 'commit')} that you don’t have. Bring them in first, then push.")
    else: stop = secret_stop(facts)
    return facts, stop, {'there': t}


def push(project, body, facts, more):
    base = {'commit': facts['commit'], 'branch': facts['branch'], 'url': facts['url'], 'to': facts['to']}; note(project, 'push', **{'is': 'started'}, **base)
    try: how = send(more['there'], facts, facts['branch'])
    except Refused: note(project, 'push', **{'is': 'refused'}); raise
    note(project, 'push', **{'is': how}); return {'is': how, 'url': facts['url'], 'branch': facts['branch'], 'count': facts['count']}


# ---------------------------------------------------------------- pull request
def words(body):
    title, text = body.get('title'), body.get('text', '')
    if not isinstance(title, str) or not title.strip() or len(title) > 250: raise Refused(400, 'Give the pull request a title.', field='title')
    if not isinstance(text, str) or len(text) > 60000: raise Refused(400, 'That text is too long.', field='text')
    for field, w in (('title', title), ('text', text)):
        if leaks.has(w): raise Refused(400, 'There is a key or password in this. Take it out first.', field=field)
    return ' '.join(title.split()), text


def pulls(t, branch):
    code, said, err = github.gh('pr', 'list', '--repo', t.name, '--head', branch, '--state', 'open', '--json', 'url,headRefOid,title')
    if code: raise Refused(502, f'GitHub didn’t answer: {github.reason(err)}', why='there')
    found = json.loads(said or '[]'); return {'url': found[0]['url'], 'title': found[0]['title'], 'head': found[0]['headRefOid']} if found and re.match(r'https://github\.com/', found[0]['url']) else None


def pr_facts(project, body):
    r, t, facts, stop = start(project)
    if stop: return facts, stop, {}
    if t.host != github.HOST: return facts, halt('elsewhere', f'Koi can make pull requests on GitHub only. This project is on {t.host}.'), {}
    if not github.program(): return facts, halt('missing', github.GET), {}
    if not github.signed_in(): return facts, halt('signed out', 'Sign in to GitHub first.'), {}
    info, heads = t.hub(), t.heads(); base = (info.get('defaultBranchRef') or {}).get('name') or 'main'; public = {'PUBLIC': True, 'PRIVATE': False, 'INTERNAL': False}.get(info.get('visibility')); slug = re.sub(r'[^a-z0-9]+', '-', str(body.get('name') or '').lower()).strip('-')[:60] or 'work'
    if not heads.get(base): return facts, halt('first', f'There is no {base} on GitHub yet. Push first.'), {}
    into = t.fetch(heads[base], base); branch = next(b for n in range(1, 1000) if not (i := heads.get(b := f'koi/{slug}' + (f'-{n}' if n > 1 else ''))) or r.within(t.fetch(i, b), r.head)); there = heads.get(branch); both = r.run('merge-base', into, r.head).stdout.split(); existing = pulls(t, branch) if there else None
    facts |= {'public': public, 'base': base, 'base_at': into, 'branch': branch, 'there': there, 'existing': existing, 'url': f'https://{t.host}/{t.name}', 'hook': hook(r), **cargo(project, r, [r.head, f'^{into}'], public), 'files': len(r('diff-tree', '-r', '-z', '--name-only', *both[:1], r.head).split('\0')) - 1 if both else 0}
    facts['commands'] = [shlex.join(['git', *command(facts, branch)]), shlex.join(['gh', 'pr', 'create', '--repo', t.name, '--base', base, '--head', branch]) + ' --title … --body-file …']
    if r.within(r.head, into): stop = halt('same', f'{base} on GitHub has all your commits already, so there is nothing to ask for.')
    elif info.get('isArchived'): stop = halt('archived', 'This project is archived on GitHub, so nothing can be sent.')
    elif existing and there == r.head: stop = halt('same', 'The pull request is up to date.')
    else: stop = secret_stop(facts)
    return facts, stop, {'there': t, 'out': {'draft': {'title': (facts['commits'][-1]['text'] if facts['count'] == 1 else str(body.get('name') or 'My work')), 'text': '\n'.join(f"- {c['text']}" for c in reversed(facts['commits']))}}}


def pull(project, body, facts, more):
    title, text = words(body); t = more['there']; note(project, 'pr', **{'is': 'started'}, commit=facts['commit'], branch=facts['branch'], to=facts['to'], url=(facts['existing'] or {}).get('url'))
    try:
        if facts['there'] != facts['commit'] and send(t, facts, facts['branch']) == 'unknown': note(project, 'pr', **{'is': 'unknown'}); return {'is': 'unknown', 'url': facts['url'], 'branch': facts['branch']}
        have = facts['existing']; code = 0
        if not have:
            with tempfile.NamedTemporaryFile('w', prefix='koi-', suffix='.md') as f: f.write(text); f.flush(); code, said, err = github.gh('pr', 'create', '--repo', t.name, '--base', facts['base'], '--head', facts['branch'], '--title', title, '--body-file', f.name, timeout=90)
            have = pulls(t, facts['branch'])
        if not have: raise Refused(502, 'The branch is on GitHub, the pull request isn’t.', why='half', said=clean(github.reason(err)) if code else '')
    except Refused as e: note(project, 'pr', **{'is': e.more.get('why') if e.more.get('why') in ('half', 'refused') else 'unknown'}); raise
    note(project, 'pr', **{'is': 'sent'}, url=have['url']); return {'is': 'sent', 'url': have['url'], 'branch': facts['branch'], 'count': facts['count']}


# ---------------------------------------------------------------- deploy
def save_deploy(project, cmd, url=''):
    """Your own command, only ever typed by you. A project can't bring one along."""
    cmd = run.checked(cmd); url = url.strip() if isinstance(url, str) else ''
    if leaks.has(cmd): raise Refused(400, 'There is a key or password in this command. Put it where the command can find it, not in the command.', field='cmd')
    if url and (not re.fullmatch(r'https?://[^\s/@]+(/\S*)?', url) or len(url) > 500): raise Refused(400, 'Write the address like https://example.com, or leave it empty.', field='url')
    def how(d):
        old = d.get('deploy') or {}; d['deploy'] = {'cmd': cmd, 'url': url, 'last': old.get('last') if old.get('cmd') == cmd else None}
        if not cmd: del d['deploy']
    project.change(how)


def script(folder, cmd, last):
    """A file of the project that the command names, because it decides what happens. Files that this one calls aren't followed."""
    try: found = shlex.split(cmd)
    except ValueError: found = cmd.split()
    for w in found:
        w = w.removeprefix('./')
        if repo.at(folder, w) == 'file':
            with open(os.path.join(folder, w), 'rb') as f: data = f.read(1024 * 1024)
            sum = hashlib.sha256(data).hexdigest(); return {'file': w, 'sum': sum, 'changed': bool(last and last.get('sum') and last['sum'] != sum), 'text': None if repo.secret(w) or b'\0' in data else clean(data.decode('utf-8', 'replace'), 20000)}


def deploy_facts(project, body):
    d = project.read().get('deploy') or {}; facts = {'cmd': d.get('cmd', ''), 'url': d.get('url', ''), 'folder': str(project.folder)}
    if not facts['cmd']: return facts, halt('command', 'There is no deploy command yet.'), {}
    last = d.get('last')
    if last and last['is'] == 'started' and not run.running(project.id, 'deploy'):  # Koi stopped in the middle
        project.change(lambda d: d['deploy']['last'].update({'is': 'unknown'})); last = {**last, 'is': 'unknown'}
    try: r = repo.Reading(project.folder); facts |= {'branch': r.branch, 'commit': r.head, 'text': change.subject(r, r.head) if r.head else '', 'open': len(repo.status(r.folder)['files']), 'stamp': check.stamp(r.folder)}
    except Refused: facts |= {'branch': None, 'commit': None, 'text': '', 'open': 0, 'stamp': None}
    going = run.running(project.id, 'deploy'); return {**facts, 'last': last, 'script': script(project.folder, facts['cmd'], last)}, None, {'out': {'run': going.id if going else None}}


def deploy(project, body, facts, more):
    last = {'is': 'started', 'at': now(), 'commit': facts['commit'], 'code': None, 'sum': (facts['script'] or {}).get('sum')}; project.change(lambda d: d['deploy'].update(last=last))
    def over(r):
        def how(d):
            if d.get('deploy'): d['deploy']['last'] = {**last, 'is': 'done' if r.result['ended'] == 'exit' else 'stopped', 'at': r.result['at'], 'code': r.result['code'], 'seconds': r.result['seconds']}
        project.change(how); (more.get('end') or body.get('end') or (lambda r: None))(r)
    try: return {'run': run.start(project.id, 'deploy', facts['cmd'], project.folder, line=body.get('line'), end=over, hide=leaks.Hider()).id}
    except Refused: project.change(lambda d: d['deploy'].update(last=facts['last'])); raise


FACTS = {'push': push_facts, 'pr': pr_facts, 'deploy': deploy_facts}
DO = {'push': push, 'pr': pull, 'deploy': deploy}
