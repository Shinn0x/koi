"""Commit, merge and undo. Each has two steps: look() collects what will happen, go() does it, but only if everything is still exactly what look() showed.
Nothing here forces, rewrites history, or deletes a branch."""
import collections, contextlib, hashlib, json, os, re, shutil, tempfile, threading, time
from pathlib import Path
import repo, review, run
from repo import Reading, Refused, at, secret
from review import REPO

HOOKS = {'commit': ('pre-commit', 'prepare-commit-msg', 'commit-msg', 'post-commit', 'reference-transaction', 'post-index-change'),
         'merge': ('pre-merge-commit', 'prepare-commit-msg', 'commit-msg', 'post-merge', 'post-commit', 'reference-transaction', 'post-index-change'),
         'undo': ('prepare-commit-msg', 'commit-msg', 'post-commit', 'reference-transaction', 'post-index-change')}
IGNORE = (*repo.GLOBS, '.claude/worktrees/', 'node_modules/', '__pycache__/', '.venv/', '.DS_Store')
HOURS = 600  # seconds for a commit: a project's own hook may run its tests
_shown = collections.OrderedDict()  # what was on the screen, by its seen


class Changed(Refused):
    """Something is different from what was on the screen. The page shows the new facts and marks them."""
    def __init__(self, facts, seen, stop=None): super().__init__(409, 'Something changed while you were looking, so nothing was done. Look again.', why='changed', facts=facts, seen=seen, stop=stop); self.facts, self.seen, self.stop = facts, seen, stop


class Failed(Refused):
    """Git or one of the project's own hooks said no. detail is what it printed."""
    def __init__(self, sentence, done): self.detail = repo.hide('\n'.join((done.stdout + '\n' + done.stderr).strip().splitlines()[-40:]))[-4000:]; super().__init__(409, sentence, why='failed', detail=self.detail)


def digest(facts): return hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()


def look(project, what, body):
    """What will happen, and seen, which stands for exactly that. stop is a sentence when it can't be done."""
    facts, stop, _ = collect(project, what, body); seen = digest(facts); _shown[seen] = facts
    for old in list(_shown)[:-50]: _shown.pop(old, None)
    return {'facts': facts, 'seen': seen, 'stop': stop}


def go(project, what, body, seen):
    """Does it. Raises Changed when it isn't what was shown."""
    with repo.turn(project):
        facts, stop, more = collect(project, what, body); now = digest(facts)
        if now != seen:
            then = _shown.get(seen)
            if not (more.get('files') and then and all(then.get(k) == facts[k] for k in facts if k not in ('files', 'state', 'tests', 'reviewed'))): raise Changed(facts, now, stop)
            more['then'] = {x['path']: x['key'] for x in then['files']}  # an undo leaves out the files that were edited after the look, and does the rest
        if stop: raise Changed(facts, now, stop) if 'then' in more else Refused(409, stop)
        return DO[what](project, body, facts, more, now)


def collect(project, what, body):
    if what not in FACTS or not isinstance(body, dict): raise Refused(400, 'Koi doesn’t know what to do.')
    return FACTS[what](project, body)


# ---------------------------------------------------------------- shared parts
def programs(r, what):
    """The project's own programs that run when Koi writes. Their sum changes when one of them does."""
    hooks = {n: p for n, p in r.hook_files().items() if n in HOOKS[what]}; sums = [repo.run(['config', '-z', '--show-scope', '--get-regexp', r'^(filter|hook|merge|gpg|core\.hookspath|commit\.gpgsign)'], r.folder).stdout]
    for path in hooks.values():
        try: sums.append(hashlib.sha256(Path(path).read_bytes()).hexdigest())
        except OSError: sums.append('?')
    return {'names': [f'hook {n}' for n in hooks] + r.programs, 'sum': digest(sums)}


def write(r, *args, **more): return repo.run(['-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'user.useConfigOnly=true', '--literal-pathspecs', *args], r.folder, HOURS, **more)
def head(r): return r.run('rev-parse', '-q', '--verify', 'HEAD^{commit}').stdout.strip() or None
def one_line(words): return re.sub(r'\s+', ' ', str(words)).strip()[:100]
def subject(r, commit): return r('cat-file', 'commit', commit).partition('\n\n')[2].split('\n')[0][:200]
def parents(r, commit): return re.findall(r'^parent (\w+)$', r('cat-file', 'commit', commit).partition('\n\n')[0], re.M)
def shown(rows, names=()): return [{**{k: x[k] for k in review.SHOWN}, 'key': x['key']} if x['kind'] != 'secret' and x['path'] not in names else review.nameless(x['path'], x['is']) for x in sorted(rows, key=lambda x: x['path'])]
def unready(r, who):
    """Why nothing can be committed here now."""
    if half := r.half(): return f'A {half} was started here and isn’t finished. Finish it or cancel it first.'
    if not r.branch: return 'This folder isn’t on a branch, so a commit could get lost. Switch to a branch first.'
    if not who: return 'Git doesn’t know your name and email yet. Add them first.'


def listing(r, tree, env=None):
    """{path: (mode, id)} of everything in a tree."""
    out = {}
    for row in r('ls-tree', '-r', '-z', tree, env=env).split('\0')[:-1]: about, _, path = row.partition('\t'); mode, _, id = about.split(' '); out[path] = mode, id
    return out


def in_the_way(r, rows):
    """Your own files that git would have to write over: open changes, and files that git ignores."""
    if not (now := repo.status(r.folder))['ok']: raise Refused(409, now['why'])
    known = set(r('ls-files', '-z').split('\0')); touched = {p for x in rows for p in (x['path'], x['was']) if p}; own = {p for f in now['files'] for p in (f['path'], f['was']) if p}
    above = lambda p: {p[:i] for i, c in enumerate(p) if c == '/'}
    hit = {p for p in own if p in touched or above(p) & touched} | {p for t in touched for p in above(t) & own} | {t for t in touched if t not in known and os.path.lexists(os.path.join(r.folder, t))}
    return sorted(hit), sorted(f['path'] for f in now['files'] if f['staged'])


def fold(r, box, ours, theirs, base=None):
    """Tries a merge without touching a file: (tree, names that don't fit)."""
    repo.need((2, 40) if base else (2, 38), 'Trying a merge first'); env = box.env(r.objects)
    if r.own_merge: repo.need((2, 41), 'Trying a merge first in a project with a merge program'); env['GIT_ATTR_SOURCE'] = r.empty()
    done = r.run('-c', 'merge.conflictStyle=merge', 'merge-tree', '--write-tree', '-z', '--name-only', '--no-messages', *((f'--merge-base={base}',) if base else ()), ours, theirs, env=env, timeout=120)
    if done.returncode not in (0, 1): raise Refused(409, f'Git couldn’t try this. It says: {repo.said(done)}')
    tree, *names = done.stdout.split('\0')[:-1]; return tree, sorted(set(filter(None, names)))


def sides(r, box, tree, names):
    """The places that don't fit, with both sides."""
    out = []; files = listing(r, tree, box.env(r.objects)); texts = r.blobs([files[n][1] for n in names if n in files and not secret(n)], box.env(r.objects))
    for name in names:
        data = texts.get(files.get(name, (0, 0))[1]); parts, mode = [], None
        for n, line in enumerate(data.decode('utf-8', 'replace').split('\n') if isinstance(data, bytes) and b'\0' not in data[:8000] else (), 1):
            if line.startswith('<<<<<<< ') and not mode: parts.append({'line': n, 'yours': [], 'theirs': []}); mode = 'yours'
            elif line == '=======' and mode == 'yours': mode = 'theirs'
            elif line.startswith('>>>>>>> ') and mode == 'theirs': mode = None
            elif mode: parts[-1][mode].append(line)
        out.append({'path': name, 'parts': parts[:50]})  # without parts: one side removed or renamed it, or it isn't text
    return out


def undone_here(project, r, now, tip=None):
    """Commits that you undid and that are still undone. tip: only those whose work is in this commit."""
    return [u for u in project.read().get('undone', []) if not u.get('back') and r.known(u['by']) and r.within(u['by'], now) and (not tip or r.known(u['tip']) and r.within(u['tip'], tip))]


# ---------------------------------------------------------------- commit
def commit_facts(project, body):
    agent = review.place(project, body); l = review.look(project, agent); r = l.r; who = repo.identity(r.folder); base = r.head or r.empty(); rows = review.compare(r, l.box, base, l.snap.tree); names = dict(l.snap.secrets); seen = review.earlier(project, agent).get('viewed', {})
    files = [{**x, 'viewed': seen.get(x['path']) == (x['key'] or l.snap.state)} for x in shown(rows, names) if x['kind'] != 'secret'] + [{**review.nameless(p, how), 'viewed': False} for p, how in l.snap.secrets]
    inner = {x['path'] for x in rows if x['mode'] == REPO and x['is'] == 'new'}; can = [x['path'] for x in files if x['kind'] != 'secret' and x['path'] not in inner]
    facts = {'place': {'agent': agent.id} if agent.id else {'folder': True}, 'folder': r.folder, 'branch': r.branch, 'head': r.head, 'state': l.snap.state, 'who': who, 'files': files, 'can': can, 'programs': programs(r, 'commit'), 'tests': run.tested(project, l.snap.state), 'reviewed': review.reviewed(project, agent, l.snap.state)['is']}
    return facts, unready(r, who) or (None if can else 'There is nothing to commit.'), {'l': l, 'rows': {x['path']: x for x in rows}, 'agent': agent}


def commit(project, body, facts, more, now):
    r, message = more['l'].r, str(body.get('message') or '').strip(); picked = body.get('files', facts['can'])
    if not message or len(message) > 10000 or '\0' in message: raise Refused(400, 'Write what this commit is about.')
    if not isinstance(picked, list) or not picked or not set(picked) <= set(facts['can']): raise Refused(400, 'Tick at least one file.' if picked == [] else 'Koi can’t commit one of these files.')
    rows = [more['rows'][p] for p in dict.fromkeys(picked)]; names = [p for x in rows for p in (x['path'], x['was']) if p]; known = set(r('ls-files', '-z').split('\0')); marks = [x['path'] for x in rows if x['path'] not in known and x['mode'] != '000000']
    with tempfile.TemporaryDirectory(dir=project.state) as t:
        for name, words in (('message', message + '\n'), ('files', '\0'.join(names)), ('marks', '\0'.join(marks))): Path(t, name).write_bytes(repo.data(words))
        if marks and (done := write(r, 'add', '--intent-to-add', f'--pathspec-from-file={t}/marks', '--pathspec-file-nul')).returncode: unmark(r, marks); raise Failed('Git couldn’t prepare the new files. Nothing was committed.', done)
        done = write(r, 'commit', '--only', '--cleanup=whitespace', '-F', f'{t}/message', f'--pathspec-from-file={t}/files', '--pathspec-file-nul')
    new = head(r)
    if new == r.head: unmark(r, marks); raise Failed('Git didn’t commit. One of the project’s own hooks, or Git itself, said no. Your files are as they were.', done)
    got = {x['path']: (x['mode'], x['new']) for x in review.raw(r, {}, r.head or r.empty(), new, '--no-renames')}; want = {x['path']: (x['mode'], x['new']) for x in rows if x['is'] != 'gone'} | {p: ('000000', None) for x in rows for p in ([x['path']] if x['is'] == 'gone' else [x['was']] if x['was'] else [])}
    odd = sorted(p for p in got.keys() | want.keys() if p not in got or p not in want or got[p][0] != want[p][0] or want[p][1] and got[p][1] != want[p][1]); said = r('cat-file', 'commit', new).partition('\n\n')[2].strip()
    return {'commit': new, 'branch': r.branch, 'files': len(rows), 'changed': odd, 'message': said if said != message else None, 'state': review.state(project, more['agent'])}


def unmark(r, marks):
    """Takes back the mark that a new file gets before a commit."""
    if marks: write(r, 'update-index', '-z', '--force-remove', '--stdin', input='\0'.join(marks) + '\0')


# ---------------------------------------------------------------- merge
def merge_facts(project, body):
    r = Reading(project.folder); box = review.store(project, r); who = repo.identity(r.folder); agent, open_files, stop = None, 0, unready(r, who); state = None
    if 'commit' in body:
        tip, label = str(body['commit']), one_line(body.get('label') or 'newer work')
        if not r.known(tip): raise Refused(404, 'Koi can’t find that commit.')
    else:
        agent = project.agent(str(body.get('agent'))); l = review.look(project, agent); tip, label, state = l.r.head, one_line(agent.name or agent.id), l.snap.state; open_files = len(review.compare(l.r, l.box, l.r.head, l.snap.tree)) if tip else 0
        if not l.own: raise Refused(409, 'This agent works in your project’s folder itself, so there is nothing to merge.')
        if not l.r.branch and not stop: stop = 'The agent’s copy isn’t on a branch.'
    if not r.head or not tip: raise Refused(409, 'There is no commit to merge yet.')
    both = r.run('merge-base', r.head, tip).stdout.split(); back = undone_here(project, r, r.head, tip); new = not r.within(tip, r.head); forward = not agent and not back and new and r.within(r.head, tip)
    lines = r('rev-list', '--max-count=100', '--format=%s', f'{r.head}..{tip}').split('\n')[:-1]; commits = [{'id': a[7:], 'text': b[:200]} for a, b in zip(lines[::2], lines[1::2])]; ids = r('rev-list', '--no-merges', f'{r.head}..{tip}')
    private = sorted({p for p in r('diff-tree', '--stdin', '-r', '--root', '--name-only', '--no-commit-id', '--no-renames', '-z', input=ids).split('\0') if p and secret(p)}) if ids else []
    top, clash, tree = r.head, [], None
    for u in reversed(back[:]):
        tree, clash = fold(r, box, top, parents(r, u['by'])[0], u['by'])
        if clash: break
        if tree == r('rev-parse', f'{top}^{{tree}}', env=box.env(r.objects)).strip(): back.remove(u); continue  # someone brought it back already, for example in a terminal
        top = r('commit-tree', tree, '-p', top, '-m', 'x', env={**box.env(r.objects), **repo.NOBODY}).strip()
    if both and new and not clash: tree, clash = fold(r, box, top, tip)
    rows = review.compare(r, box, r.head, tree) if tree and not clash else []; mine, staged = in_the_way(r, rows)
    if not stop:
        if not both: stop = 'These two have no common beginning, so Koi doesn’t merge them.'
        elif not new and not back: stop = f'There is nothing new to merge. {r.branch} has it all.'
        elif agent and private: stop = f'This would bring a private file into {r.branch}: {", ".join(private[:3])}. Ask the agent to take it out of its commits first.'
        elif clash: stop = f'{"One file doesn’t" if len(clash) == 1 else f"{len(clash)} files don’t"} fit together. Nothing was merged.'
        elif mine: stop = f'You have your own open changes in {", ".join(mine[:3])}{" and more" if len(mine) > 3 else ""}. Commit them first.'
        elif staged and not forward: stop = f'You have files that are ready to commit: {", ".join(staged[:3])}{" and more" if len(staged) > 3 else ""}. Commit them first.'
    facts = {'into': r.branch, 'head': r.head, 'source': {'agent': agent.id} if agent else {'commit': tip}, 'label': label, 'tip': tip, 'how': 'forward' if forward else 'merge', 'count': int(r('rev-list', '--count', f'{r.head}..{tip}')), 'commits': commits, 'files': shown(rows), 'tree': tree, 'clash': sides(r, box, tree, clash) if clash else [], 'mine': mine, 'staged': staged, 'open': open_files, 'back': [{'commit': u['commit'], 'by': u['by'], 'at': u['at'], 'text': u.get('text', '')} for u in back], 'secrets': private, 'who': who, 'programs': programs(r, 'merge'), 'tests': run.tested(project, state) if state else None, 'reviewed': review.reviewed(project, agent, state)['is'] if agent else None}
    return facts, stop, {'r': r, 'box': box, 'undone': back, 'new': new}


def merge(project, body, facts, more, now):
    r = more['r']; returned = []; paths = {p for x in facts['files'] for p in (x['path'], x['was']) if p}
    for u in reversed(more['undone']): returned.append((u, revert(r, u['by'], paths, 'Git couldn’t bring back what you undid. Nothing was merged.' if not returned else 'Git could bring back only a part of what you undid.')))
    if returned:
        done_at = dict((u['by'], new) for u, new in returned)
        def change(saved):
            for u in saved.get('undone', []):
                if u['by'] in done_at: u['back'] = done_at[u['by']]
        project.change(change)
    if more['new']:
        done = write(r, 'merge', '--ff-only', facts['tip']) if facts['how'] == 'forward' else write(r, '-c', 'merge.autoStash=false', 'merge', '--no-ff', '-m', one_line(body.get('message') or f'Merge {facts["label"]}'), facts['tip'])
        if done.returncode or not r.within(facts['tip'], 'HEAD'):
            if r.half() == 'merge': write(r, 'merge', '--abort')
            raise Failed('Git didn’t merge. Your folder is as it was.' if not returned else 'What you undid is back, but Git didn’t merge the newer work.', done)
    new = head(r); return {'commit': new, 'into': r.branch, 'how': facts['how'], 'changed': sorted(x['path'] for x in review.raw(r, more['box'].env(r.objects), facts['tree'], new)), 'back': [n for _, n in returned]}


def revert(r, id, paths, sentence):
    """paths: the files it may touch. None of them is open, and nothing was staged, or it wouldn't have come this far."""
    before = head(r); done = write(r, 'revert', '--no-edit', *(('-m', '1') if len(parents(r, id)) > 1 else ()), id); after = head(r)
    if done.returncode or after == before:
        if r.half() == 'revert': write(r, 'revert', '--abort')
        elif after == before and (left := repo.status(r.folder)['files']) and {f['path'] for f in left if f['staged']} <= paths: write(r, 'reset', '--merge', '-q', before)  # refused by a hook, git keeps its half and forgets that it began. This is what --abort does: only what git itself staged goes back, open files stay
        raise Failed(sentence, done)
    return after


# ---------------------------------------------------------------- undo
def undo_facts(project, body): return revert_facts(project, body) if 'commit' in body else back_facts(project, body) if 'back' in body else open_facts(project, body)
def undo(project, body, facts, more, now): return more['do'](project, body, facts, more)


def revert_facts(project, body):
    """A commit or merge in the project's folder. It stays in the history, and a new commit takes its changes out again."""
    r = Reading(project.folder); box = review.store(project, r); who = repo.identity(r.folder); id = str(body['commit'])
    if not r.known(id) or not r.head or not r.within(id, r.head): raise Refused(404, 'This commit isn’t in your project’s folder.')
    up = parents(r, id); tree, clash = fold(r, box, r.head, up[0], id) if up else (None, []); rows = review.compare(r, box, r.head, tree) if tree and not clash else []; mine, staged = in_the_way(r, rows); stop = unready(r, who)
    if not stop:
        if not up: stop = 'This is the first commit of the project. Koi doesn’t undo that one.'
        elif any(u['commit'] == id for u in undone_here(project, r, r.head)): stop = 'You undid this one already.'
        elif clash: stop = f'Newer work changed the same places in {", ".join(clash[:3])}, so this can’t be undone by itself.'
        elif not rows: stop = 'There is nothing left to undo from this commit.'
        elif mine: stop = f'You have your own open changes in {", ".join(mine[:3])}. Commit them first.'
        elif staged: stop = f'You have files that are ready to commit: {", ".join(staged[:3])}. Commit them first.'
    facts = {'kind': 'merge' if len(up) > 1 else 'commit', 'commit': id, 'text': subject(r, id), 'into': r.branch, 'head': r.head, 'files': shown(rows), 'tree': tree, 'clash': sides(r, box, tree, clash) if clash else [], 'mine': mine, 'staged': staged, 'who': who, 'programs': programs(r, 'undo')}
    return facts, stop, {'r': r, 'box': box, 'up': up, 'do': undo_commit}


def undo_commit(project, body, facts, more):
    r, up, id = more['r'], more['up'], facts['commit']; new = revert(r, id, {p for x in facts['files'] for p in (x['path'], x['was']) if p}, 'Git couldn’t undo this. Your folder is as it was.')
    def change(saved):
        all = saved.setdefault('undone', []); again = [u for u in all if u['by'] == id]
        for u in again: u['back'] = new  # it was an undo itself, so its work is back
        if not again: all.append({'commit': id, 'tip': up[1] if len(up) > 1 else id, 'by': new, 'text': facts['text'], 'at': int(time.time() * 1000)})
    project.change(change); return {'commit': new, 'changed': sorted(x['path'] for x in review.raw(r, more['box'].env(r.objects), facts['tree'], new))}


def open_facts(project, body):
    """Everything since the start goes back to how it was. A backup comes first."""
    agent = review.place(project, body); l = review.look(project, agent); r = l.r; rows = review.compare(r, l.box, l.snap.base, l.snap.tree); names = dict(l.snap.secrets); files = [x for x in shown(rows, names) if x['kind'] != 'secret']; inner = {x['path'] for x in rows if REPO in (x['mode'], x['old_mode'])}
    stop = f'A {r.half()} was started here and isn’t finished. Finish it or cancel it first.' if r.half() else 'It is still working. Stop it first, or wait until it is done.' if agent.busy else None if any(x['path'] not in inner for x in files) else 'There is nothing to undo.'
    facts = {'kind': 'open', 'place': {'agent': agent.id} if agent.id else {'folder': True}, 'folder': r.folder, 'own': l.own, 'from': l.snap.base, 'state': l.snap.state, 'files': files, 'cannot': sorted(inner | set(names)), 'programs': programs(r, 'undo')}
    return facts, stop, {'l': l, 'agent': agent, 'files': True, 'rows': {x['path']: x for x in rows}, 'do': undo_open}


def sign(folder, path):
    """Tells whether a file was touched since: None when it isn't there, False when a link on the way leads elsewhere."""
    if not (kind := at(folder, path)): return False if os.path.lexists(os.path.join(folder, path)) else None
    s = os.lstat(os.path.join(folder, path)); return kind, s.st_mode, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_ino


def undo_open(project, body, facts, more):
    r, rows = more['l'].r, more['rows']; can = {x['path'] for x in facts['files']} - set(facts['cannot']); picked = body.get('files', sorted(more.get('then', {}).keys() - set(facts['cannot'])) if 'then' in more else sorted(can))
    if not isinstance(picked, list) or not picked or not all(isinstance(p, str) for p in picked): raise Refused(400, 'Choose at least one file.')
    if 'then' not in more and not set(picked) <= can or 'then' in more and not set(picked) <= more['then'].keys() - set(facts['cannot']): raise Refused(400, 'Koi can’t undo one of these files.')
    touched = {p for f in picked if f in rows for p in (f, rows[f]['was']) if p}; signs = {p: sign(r.folder, p) for p in touched}  # before the snapshot, so a file with the same sign later still has the content of the snapshot
    l = review.look(project, more['agent']); fresh = {x['path']: x for x in review.compare(r, l.box, l.snap.base, l.snap.tree)}; hidden = dict(l.snap.secrets); expected = more.get('then') or {p: x['key'] for p, x in rows.items()}
    todo = [fresh[p] for p in dict.fromkeys(picked) if p in fresh and p in rows and p not in hidden and fresh[p]['key'] == expected[p] == rows[p]['key']]; left = [{'path': p, 'why': EDITED} for p in dict.fromkeys(picked) if p not in {x['path'] for x in todo}]
    if not todo: raise Changed(facts, digest(facts))
    plan = [{'path': x['path'], 'mode': None if x['is'] in ('new', 'moved') else x['old_mode'], 'id': x['old'], 'now': None if x['is'] == 'gone' else [x['mode'], x['new']]} for x in todo] + [{'path': x['was'], 'mode': x['old_mode'], 'id': x['old'], 'now': None} for x in todo if x['was']]
    number = backup(project, r, l, more['agent'], plan); undone, more_left = put(r, l.box.env(r.objects), plan, signs); index(r, [x for x in plan if x['path'] in undone])
    return {'undone': sorted(undone), 'left': left + more_left, 'backup': number, 'state': review.state(project, more['agent'])}


EDITED = 'It was edited after you looked, so Koi left it alone.'
def put(r, env, plan, signs):
    """Writes files, or removes those without a mode. All new contents are ready on the disk before the first file changes, and a file that was touched meanwhile is left alone."""
    done, left = set(), []; stage = tempfile.mkdtemp(prefix='.koi-undo-', dir=r.folder)
    try:
        if back := [x for x in plan if x['mode']]:
            own = {**env, 'GIT_INDEX_FILE': f'{stage}/index'}; rows = ''.join(f'{x["mode"]} {x["id"]}\t{x["path"]}\0' for x in back); os.mkdir(f'{stage}/new')
            made = r.run('update-index', '-z', '--index-info', input=rows, env=own)
            if not made.returncode: made = repo.run(['--literal-pathspecs', 'checkout-index', '-a', f'--prefix={os.path.basename(stage)}/new/'], r.folder, HOURS, env=own)  # git writes them, with line ends and filters as usual
            if made.returncode or not all(os.path.lexists(f'{stage}/new/{x["path"]}') for x in back): raise review.full(made) if made.returncode else Refused(500, 'Git couldn’t write the old files. Nothing was changed.')
        for x in sorted(plan, key=lambda x: bool(x['mode'])):  # a file can stand where a folder has to be, so removing comes first
            path = os.path.join(r.folder, x['path']); up = os.path.dirname(path)
            try:
                if (now := sign(r.folder, x['path'])) is not None and now != signs.get(x['path']): left.append({'path': x['path'], 'why': EDITED}); continue
                if x['mode']:
                    if any(os.path.islink(os.path.join(r.folder, x['path'][:i])) for i, c in enumerate(x['path']) if c == '/'): left.append({'path': x['path'], 'why': 'Its folder is a link to another place now.'}); continue
                    os.makedirs(up, exist_ok=True)
                    os.replace(f'{stage}/new/{x["path"]}', path)
                elif os.path.lexists(path):
                    os.unlink(path)
                    while up != r.folder and not os.listdir(up): os.rmdir(up); up = os.path.dirname(up)
                done.add(x['path'])
            except OSError as e: left.append({'path': x['path'], 'why': f'Koi couldn’t write it: {e.strerror}.'})
    finally: shutil.rmtree(stage, ignore_errors=True)
    return done, left


def index(r, plan):
    """What was staged of the undone files goes too, unless it is something that isn't in the backup."""
    was = listing(r, r.head) if r.head else {}; lines = []; mine = {x['path']: x for x in plan}
    for row in r('ls-files', '-s', '-z').split('\0')[:-1]:
        about, _, path = row.partition('\t'); mode, id, _ = about.split(' '); x = mine.get(path)
        if x and (mode, id) != was.get(path) and (x['now'] and id == x['now'][1] or id in review.NOTHING): lines.append(path)
    known = {p for p in mine if p in was} - set(r('ls-files', '-z').split('\0')); rows = ''.join(f'{was[p][0]} {was[p][1]}\t{p}\0' if p in was else f'0 {"0" * len(r.head or "0" * 40)}\t{p}\0' for p in [*lines, *known])
    if rows: r.run('update-index', '-z', '--index-info', input=rows, env={'GIT_OPTIONAL_LOCKS': '1'})


# ---------------------------------------------------------------- backups
def shelf(project, r): return review.Store(project.state / 'undo' / f'{project.id}.git', r.format)


def backup(project, r, l, agent, plan):
    """A full copy of the snapshot, in Koi's own folder, where cleaning up the project can't reach it. When this fails, nothing is undone."""
    box = shelf(project, r); old = [line.split(' ') for line in box.run('for-each-ref', '--format=%(objectname) %(refname)', 'refs/koi/undo').stdout.splitlines()]; env = {'GIT_OBJECT_DIRECTORY': box.objects, 'GIT_ALTERNATE_OBJECT_DIRECTORIES': os.pathsep.join(map(review.quote, (l.box.objects, r.objects)))}
    if shutil.disk_usage(box.at).free < repo.ROOM // 5: raise Refused(507, 'The disk is almost full, so Koi can’t make a backup. Nothing was undone.')
    done = r.run('pack-objects', '--revs', '-q', '--non-empty', f'{box.objects}/pack/pack', input='\n'.join([l.snap.tree, *(['--not', *(id for id, _ in old)] if old else [])]) + '\n', env=env, timeout=HOURS)
    if not done.returncode: done = box.run('commit-tree', l.snap.tree, '-F', '-', input=json.dumps({'at': int(time.time() * 1000), 'folder': r.folder, 'agent': agent.key, 'name': agent.name, 'state': l.snap.state, 'from': l.snap.base, 'files': [{'path': x['path'], 'before': x['now'], 'after': [x['mode'], x['id']] if x['mode'] else None} for x in plan]}), env=repo.NOBODY)
    commit = done.stdout.strip(); number = max((int(ref.rsplit('/', 1)[1]) for _, ref in old), default=0) + 1
    if not done.returncode: done = box.run('rev-list', '--objects', '--quiet', commit, timeout=HOURS)  # every file is really there, without help from the project
    if not done.returncode: done = box.run('update-ref', f'refs/koi/undo/{number}', commit, '0' * len(commit))
    if done.returncode: raise Refused(507 if review.full(done).status == 507 else 500, 'Koi couldn’t make a backup' + (', because the disk is full' if review.full(done).status == 507 else f'. Git says: {repo.said(done)}') + '. Nothing was undone.')
    return number


def saved(box, number):
    done = box.run('cat-file', 'commit', f'refs/koi/undo/{number}') if re.fullmatch(r'[1-9]\d{0,8}', str(number)) else None
    if not done or done.returncode: raise Refused(404, 'Koi can’t find that backup.')
    top, _, words = done.stdout.partition('\n\n'); return {**json.loads(words), 'tree': top.split()[1]}


def undone(project):
    """The backups, newest first, and how much room they use. Koi never deletes one."""
    out, room = [], 0
    for at_ in sorted((project.state / 'undo').glob(f'{project.id}*.git')):
        if at_.name not in (f'{project.id}.git', f'{project.id}-sha256.git'): continue
        box = review.Store(at_, 'sha1'); room += sum(p.lstat().st_size for p in at_.rglob('*') if p.is_file())
        for ref in box.run('for-each-ref', '--format=%(refname)', 'refs/koi/undo').stdout.split(): number = int(ref.rsplit('/', 1)[1]); s = saved(box, number); out.append({'back': number, 'at': s['at'], 'name': s['name'], 'folder': s['folder'], 'files': [x['path'] for x in s['files']]})
    return {'backups': sorted(out, key=lambda x: -x['back']), 'bytes': room}


def back_facts(project, body):
    """Puts back what an undo took away, if those files are still as the undo left them."""
    main = Reading(project.folder); box = shelf(project, main); s = saved(box, body['back'])
    if not os.path.isdir(s['folder']): raise Refused(410, 'The copy that this came from isn’t there any more.')
    if Reading(s['folder']).common != main.common: raise Refused(409, 'That folder belongs to another project now.')
    agent = repo.Agent('', s['folder']); l = review.look(project, agent); r = l.r; now = listing(r, l.snap.tree, l.box.env(r.objects)); files = []
    for x in s['files']:
        have = list(now[x['path']]) if x['path'] in now else None; there = os.path.lexists(os.path.join(r.folder, x['path'])); same = have == x['after'] and bool(have) == there
        files.append({'path': x['path'], 'is': 'back' if have == x['before'] and bool(have) == there else 'ready' if same else 'edited'})
    facts = {'kind': 'back', 'back': int(body['back']), 'at': s['at'], 'folder': r.folder, 'files': files, 'programs': programs(r, 'undo')}
    stop = f'A {r.half()} was started here and isn’t finished. Finish it or cancel it first.' if r.half() else None if any(f['is'] == 'ready' for f in files) else 'All of it is back already.' if all(f['is'] == 'back' for f in files) else 'These files were changed since, so Koi leaves them alone.'
    return facts, stop, {'r': r, 'box': box, 'saved': s, 'agent': agent, 'l': l, 'do': get_back}


def get_back(project, body, facts, more):
    r = more['r']; ready = {f['path'] for f in facts['files'] if f['is'] == 'ready'}; signs = {p: sign(r.folder, p) for p in ready}; again = {f['path'] for f in back_facts(project, body)[0]['files'] if f['is'] == 'ready'}
    plan = [{'path': x['path'], 'mode': x['before'][0] if x['before'] else None, 'id': x['before'][1] if x['before'] else None} for x in more['saved']['files'] if x['path'] in ready & again]
    env = {'GIT_OBJECT_DIRECTORY': more['l'].box.objects, 'GIT_ALTERNATE_OBJECT_DIRECTORIES': os.pathsep.join(map(review.quote, (more['box'].objects, r.objects)))}
    done, left = put(r, env, plan, signs) if plan else (set(), []); left += [{'path': f['path'], 'why': 'It was changed since, so Koi left it alone.'} for f in facts['files'] if f['is'] == 'edited' or f['path'] in ready - again]
    return {'returned': sorted(done), 'left': left, 'state': review.state(project, more['agent'])}


# ---------------------------------------------------------------- turning git on
def git_facts(project, body):
    """A folder without git gets it: a .gitignore, and a first commit with the files you see."""
    folder = os.path.realpath(project.folder)
    try: Reading(folder)
    except repo.NoGit: pass
    else: raise Refused(409, 'This folder uses Git already.')
    have = Path(folder, '.gitignore').read_text(errors='surrogateescape').splitlines() if at(folder, '.gitignore') == 'file' else []; add = [l for l in IGNORE if l not in have]; who = repo.identity(folder)
    with tempfile.TemporaryDirectory(dir=project.state) as t:
        made = repo.run(['init', '-q', '--bare', '--template=', t]); Path(t, 'info').mkdir(exist_ok=True); Path(t, 'info/exclude').write_text('\n'.join(add) + '\n')
        found = repo.run(['-c', 'core.hooksPath=/dev/null', '-c', 'core.bare=false', f'--git-dir={t}', f'--work-tree={folder}', 'ls-files', '-z', '-o', '--exclude-standard'], folder, 60) if not made.returncode else made
    if found.returncode: raise Refused(409, f'Koi can’t read this folder. Git says: {repo.said(found)}')
    names = found.stdout.split('\0')[:-1]; files = sorted(n for n in names if not secret(n) and not n.endswith('/') and at(folder, n) in ('file', 'link')); sizes = [os.lstat(os.path.join(folder, n)) for n in files]; total = sum(s.st_size for s in sizes)
    stop = 'Git doesn’t know your name and email yet. Add them first.' if not who else f'This folder has {len(files)} files. That is too many for a first commit. Add the big folders to a file named .gitignore first.' if len(files) > 20000 else 'This folder has more than 1 GB of files. Add the big ones to a file named .gitignore first.' if total > 1 << 30 else None
    return {'folder': folder, 'files': files[:20001], 'bytes': total, 'left_out': sorted(n for n in names if secret(n) or n.endswith('/')), 'ignore': add, 'who': who, 'sum': digest([[s.st_mtime_ns, s.st_size] for s in sizes])}, stop, {}


def whole(path, data):
    """Writes a file completely or not at all, also when the disk is full."""
    new = path.with_name(f'{path.name}.koi-{os.getpid()}-{threading.get_ident()}')
    try:
        with open(new, 'xb') as f: f.write(data)
        if path.exists(): shutil.copymode(path, new)
        os.replace(new, path)
    finally: new.unlink(missing_ok=True)


def git_on(project, body, facts, more, now):
    folder = facts['folder']; ignore = Path(folder, '.gitignore'); old = ignore.read_bytes() if at(folder, '.gitignore') == 'file' else None; where = Path(folder, '.git'); wrote = old; done = None
    if at(folder, '.gitignore') not in ('file', None): raise Refused(409, 'The .gitignore in this folder isn’t a normal file.')
    if os.path.lexists(where): raise Refused(409, 'There is already a .git in this folder.')
    try:
        call = lambda *args, **k: repo.run(['--literal-pathspecs', *args], folder, HOURS, **k); done = call('init', '-q')
        if not done.returncode: done = call('symbolic-ref', 'HEAD', 'refs/heads/main')
        if not done.returncode and facts['ignore']: new = (old + (b'' if old.endswith(b'\n') or not old else b'\n') if old else b'') + ('\n'.join(facts['ignore']) + '\n').encode(); whole(ignore, new); wrote = new
        if not done.returncode: done = call('add', '--pathspec-from-file=-', '--pathspec-file-nul', input='\0'.join(dict.fromkeys([*facts['files'], *(['.gitignore'] if facts['ignore'] or old is not None else [])])))
        if not done.returncode: done = call('-c', 'user.useConfigOnly=true', 'commit', '-q', '--allow-empty', '-F', '-', input='First commit\n')
        if done.returncode: raise Failed('Git couldn’t make the first commit. The folder is as it was.', done)
    except BaseException as e:
        if any(p.is_file() for p in (where / 'refs/heads').rglob('*')) or (where / 'packed-refs').exists():  # a hook can take minutes, and somebody has committed meanwhile
            raise Failed('Git stays on in this folder, because another commit was made meanwhile. Koi’s own first commit didn’t work.', done) if isinstance(e, Failed) else e
        shutil.rmtree(where, ignore_errors=True)
        with contextlib.suppress(OSError):  # only what Koi wrote goes. Your own edit stays
            if wrote != old and ignore.read_bytes() == wrote: whole(ignore, old) if old is not None else ignore.unlink()
        raise
    return {'commit': head(Reading(folder)), 'files': len(facts['files'])}


FACTS = {'commit': commit_facts, 'merge': merge_facts, 'undo': undo_facts, 'git': git_facts}
DO = {'commit': commit, 'merge': merge, 'undo': undo, 'git': git_on}
