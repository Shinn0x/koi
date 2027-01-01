"""Is the project finished? Koi looks for itself and never takes an agent's word. Each answer is: ok (Koi looked, it is fine), fix, huh (Koi can't tell), old (the project changed since), or you (you decided)."""
import hashlib, os, re
import copies, leaks, repo, review, run
from repo import Refused

KEYS = ('tasks', 'tests', 'secrets', 'readme', 'committed')
s = lambda n, one, more=None: f'{n:,} {one if n == 1 else more or one + "s"}'
def out(key, what, text, **more): return {'key': key, 'is': what, 'text': text, **more}


def tasks(rows):
    """Only you move a task to Done, so only that column counts."""
    if rows is None: return out('tasks', 'huh', 'Koi can’t read the tasks.')
    if not rows: return out('tasks', 'huh', 'There are no tasks yet.')
    left = [t for t in rows if t['col'] != 'done']
    if not left: return out('tasks', 'ok', f'{len(rows)} of {len(rows)}')
    if len(left) == 1: return out('tasks', 'fix', f"1 task is in {dict(todo='To do', doing='Doing', review='Review')[left[0]['col']]}: {left[0]['title']}")
    return out('tasks', 'fix', f'{len(left)} tasks aren’t done yet')


# ---------------------------------------------------------------- tests
def tests(project):
    cmd = run.command(project, 'test'); last = (project.read().get('test') or {}).get('last'); more = {'cmd': cmd, 'at': last and last['at']}
    if not cmd: return out('tests', 'huh', 'There is no test command yet.', **more)
    if not last: return out('tests', 'huh', 'They haven’t run yet.', **more)
    try: same = review.state(project, review.folder(project)) == last['state']; left = len(repo.status(project.folder)['files'])
    except Refused as e: return out('tests', 'huh', str(e), **more)
    if last['moved']: return out('tests', 'huh', 'Files changed while the tests ran, so the result proves nothing.', **more)
    how = {'passed': 'They passed', 'failed': 'They failed'}.get(last['is'], 'They ran')
    if not same: return out('tests', 'old', f'{how} before the last change.', **more)
    if last['is'] == 'passed': return out('tests', 'ok', (s(last['found'], 'test') if last['found'] else 'The command ended without an error') + (f', with {left} file{"s that aren’t" if left > 1 else " that isn’t"} committed' if left else ''), **more)
    if last['is'] == 'failed': return out('tests', 'fix', f"The command ended with code {last['code']}.", **more)
    if last['is'] == 'stopped': return out('tests', 'huh', 'They were stopped before the end.', **more)
    return out('tests', 'huh', 'The command found no tests.' if last['found'] == 0 else 'Koi can’t tell how they ended.', **more)


# ---------------------------------------------------------------- secrets
def stamp(folder):
    """Changes whenever there is something new to look into: a commit on any branch, a stash, a tag, or a file."""
    r = repo.Reading(folder); files = []
    for path in r('ls-files', '-z', '-m', '-o', '-d', '--exclude-standard').split('\0')[:-1]:
        try: i = os.lstat(os.path.join(r.folder, path)); files.append((path, i.st_size, i.st_mtime_ns))
        except OSError: files.append((path, None))
    return hashlib.sha256(repr((r.head, r('ls-files', '-s'), sorted(set(r('for-each-ref', '--format=%(objectname)').split())), sorted(files))).encode('utf-8', 'surrogateescape')).hexdigest()


def key(p): return f"{p['id']}:{p['line'] or 0}:{p['kind']}" if p['commit'] or p['where'] == 'tag' else None


def search(project, stop=lambda: False):
    """Looks through everything and keeps where something was found. A place in a file that isn't committed has no id: made from the content, it could help to guess it."""
    try: before = stamp(project.folder); found = leaks.search(project.folder, stop=stop); r = repo.Reading(project.folder); count = int(r('rev-list', '--count', '--all', *(['HEAD'] if r.head else [])))
    except Refused as e: saved = {'state': None, 'places': [], 'more': 0, 'whole': False, 'why': [str(e)], 'commits': 0}
    else: saved = {'state': before, **found, 'places': [{**{k: v for k, v in p.items() if k != 'id'}, 'key': key(p)} for p in found['places']], 'commits': count}
    project.change(lambda d: d.update(leaks=saved, marks={k: v for k, v in d.get('marks', {}).items() if k == 'readme' or any(p['key'] == k for p in saved['places'])}))


def secrets(project):
    d = project.read(); found, marks = d.get('leaks'), d.get('marks', {})
    if not found: return out('secrets', 'huh', 'Koi hasn’t looked yet.', places=[])
    places = [{**p, 'as': marks.get(p['key']) if p['key'] else None} for p in found['places']]; more = {'places': places, 'more': found['more']}; left = [p for p in places if not p['as']]; sure = [p for p in left if p['sure']]
    if found['state'] is None: return out('secrets', 'huh', found['why'][0], **more)
    try: same = stamp(project.folder) == found['state']
    except Refused as e: return out('secrets', 'huh', str(e), **more)
    if sure: return out('secrets', 'fix', f"{s(len(sure), 'key')} found" + (', in an old commit' if not any(p['now'] for p in sure) else ''), **more)
    if not same: return out('secrets', 'old', 'The project changed since Koi looked.', **more)
    if not found['whole']: return out('secrets', 'huh', ' '.join(found['why']), **more)
    if left: return out('secrets', 'huh', f"{s(len(left) + found['more'], 'place')} to look at", **more)
    if places: return out('secrets', 'you', 'You said the key is turned off.' if any(p['as'] == 'off' for p in places) else 'You looked, and these aren’t secrets.', **more)
    return out('secrets', 'ok', f"Koi knows the common kinds. It looked at all files and {s(found['commits'], 'commit')}.", **more)


# ---------------------------------------------------------------- README
WORDS = re.compile(r'\b(install(ation|ing)?|set[ -]?up|get(ting)? started|quick ?start|usage|how to (use|run|start|build)|run(ning)?( it| the \w+| locally)?|start(ing)?|build(ing)?|development)\b', re.I)
STEP = re.compile(r'^\s*(```|~~~|[-*+]\s+\S|\d+[.)]\s|[$>] \S)|^(    |\t)\S|`[^`\n]+`', re.M)


def parts(text):
    """[(level, heading, what is below it up to the next heading of the same level)]"""
    lines, heads, fence = text.splitlines(), [], None
    for i, line in enumerate(lines):
        if m := re.match(r'\s{0,3}(```+|~~~+)', line): fence = None if fence and m[1].startswith(fence) else fence or m[1]; continue
        if fence: continue
        if m := re.match(r'\s{0,3}(#{1,6})\s+(.*?)\s*#*$', line): heads.append((i, i + 1, len(m[1]), m[2]))
        elif i and re.fullmatch(r'(=+|-{3,})\s*', line) and lines[i - 1].strip(): heads.append((i - 1, i + 1, 1 if line[0] == '=' else 2, lines[i - 1].strip()))
    return [(level, title, '\n'.join(lines[start:next((h[0] for h in heads[n + 1:] if h[2] <= level), len(lines))]).strip('\n')) for n, (_, start, level, title) in enumerate(heads)]


def readme(project):
    names = sorted((n for n in os.listdir(project.folder) if re.fullmatch(r'readme(\.(md|markdown|rst|txt))?', n, re.I) and repo.at(project.folder, n) == 'file'), key=lambda n: (not n.lower().endswith('.md'), n)) if os.path.isdir(project.folder) else []
    if not names: return out('readme', 'fix', 'There is no README.', file=None, steps='')
    with open(os.path.join(project.folder, names[0]), encoding='utf-8', errors='replace') as f: text = f.read(1024 * 1024)
    more = {'file': names[0], 'mark': hashlib.sha256(text.encode('utf-8', 'replace')).hexdigest()}
    if not text.strip(): return out('readme', 'fix', 'The README is empty.', steps='', **more)
    good = [(title, body) for level, title, body in parts(text) if WORDS.search(title) and STEP.search(body)]
    if good: return out('readme', 'ok', f'Found “{good[0][0]}”. Koi didn’t try the steps.', steps=good[0][1], title=good[0][0], **more)
    if project.read().get('marks', {}).get('readme') == more['mark']: return out('readme', 'you', 'You said it is fine.', steps='', **more)
    return out('readme', 'huh', 'There is a README, but Koi found no steps in it.', steps='', **more)


def intro(project):
    """The first words of the plan or the README, for the summary."""
    for name in ('docs/PLAN.md', readme(project)['file']):
        if name and repo.at(project.folder, name) == 'file':
            with open(os.path.join(project.folder, name), encoding='utf-8', errors='replace') as f: blocks = re.split(r'\n\s*\n', f.read(64 * 1024))
            for b in blocks:
                b = '\n'.join(l for l in b.splitlines() if not re.match(r'\s*(#|=+$|-+$|!?\[|<|>|```)', l)).strip()
                if len(b) < 16: continue
                out = []  # a list stays a list, lines of one sentence become one
                for l in map(str.strip, b.splitlines()): out.append(l) if not out or re.match(r'([-*+]|\d+[.)])\s', l) else out.__setitem__(-1, f'{out[-1]} {l}'.strip())
                return '\n'.join(out)[:600]
    return ''


# ---------------------------------------------------------------- commits
def committed(project, names={}):
    """The folder, and every agent's copy and branch. names: the agent for a branch."""
    who = lambda branch: names.get(branch) or (branch or 'An agent’s copy').removeprefix('worktree-')
    try: r = repo.Reading(project.folder)
    except repo.NoGit: return out('committed', 'fix', 'This project doesn’t use Git yet.', do='git')
    except Refused as e: return out('committed', 'huh', str(e))
    now = repo.status(project.folder)
    if not now['ok']: return out('committed', 'huh', now['why'])
    if now['half']: return out('committed', 'fix', f"A {now['half']} isn’t finished in this folder.")
    files = [f for f in now['files'] if not f['secret']]; shy = [f for f in now['files'] if f['secret'] and f['is'] == 'new']
    if not r.head: return out('committed', 'fix', 'There is no commit yet.', do='commit' if files else None)
    if files: return out('committed', 'fix', f"{s(len(files), 'file')} changed since the last commit", do='commit')
    if shy: return out('committed', 'fix', f"Git would take in {shy[0]['path']}, which can hold passwords. Add it to .gitignore.")
    if now['files']: return out('committed', 'fix', f"{now['files'][0]['path']} changed. It can hold passwords, so Koi doesn’t commit it.")
    for t in copies.trees(project.folder)[1:]:
        if not os.path.isdir(t['path']): return out('committed', 'huh', f"The copy of {who(t['branch'])} can’t be found.")
        there = repo.status(t['path'])
        if not there['ok']: return out('committed', 'huh', there['why'])
        if there['half']: return out('committed', 'fix', f"A {there['half']} isn’t finished in the copy of {who(t['branch'])}.", do='review', branch=t['branch'])
        if there['files']: return out('committed', 'fix', f"{who(t['branch'])} has {s(len(there['files']), 'changed file')} in its own copy", do='review', branch=t['branch'])
        if not t['branch'] and t['head'] and not r.within(t['head'], r.head): return out('committed', 'fix', 'An agent’s copy has commits that aren’t merged.')
    loose = r('for-each-ref', '--format=%(refname:short)', f'--no-merged={r.head}', 'refs/heads/worktree-*').split()
    if loose: return out('committed', 'fix', f'The work of {who(loose[0])} isn’t merged yet' + (f', and {len(loose) - 1} more' if len(loose) > 1 else ''), do='review', branch=loose[0])
    kept = int(r.run('rev-list', '-g', '--count', 'refs/stash').stdout.strip() or 0)
    return out('committed', 'ok', 'Nothing is left over in the folder or with an agent.' + (f" There {'is 1 stash' if kept == 1 else f'are {kept} stashes'}." if kept else ''))


# ---------------------------------------------------------------- what you decide, and what an agent is asked
def mark(project, key, place, how):
    """Your word about a place or the README. It ends when the file changes."""
    if key == 'readme' and how in ('fine', None): it, how = 'readme', readme(project).get('mark') if how else None
    elif key == 'secrets' and how in ('off', 'not-secret', None) and any(p['key'] == place for p in (project.read().get('leaks') or {}).get('places', ()) if place): it = place
    else: raise Refused(400, 'Koi doesn’t know that place any more. Check again.')
    def change(d): marks = d.setdefault('marks', {}); marks.update({it: how}) if how else marks.pop(it, None)
    project.change(change)


def message(project, key):
    """(the task's title, its words). They name a place, never what is there."""
    if key == 'tests': return 'Fix the failing tests', f"The tests fail. This is the command: {run.command(project, 'test')}\nRun it, find the cause and fix it. Don’t remove or weaken a test to make it pass."
    if key == 'write-tests': return 'Write tests', 'This project has no tests yet. Write a few that check the most important things, with what the project already uses. Then say which command runs them.'
    if key == 'deploy' and (d := project.read().get('deploy')): return 'Find out why the deploy fails', f"The deploy command ended with an error: {d['cmd']}\nFind the cause in this project and fix it. Don’t run that command yourself. Say what was wrong and what I should do."
    if key == 'readme': return 'Add setup steps to the README', 'The README should say how to install and run this project, with the exact commands, under a heading like “How to run it”. Try each step before you write it down.'
    if key == 'secrets':
        here = [p for p in secrets(project)['places'] if p['now'] and not p['as']]
        if here: return 'Take keys out of the files', 'These places hold a key or password:\n' + '\n'.join(f"- {p['file']}{', line ' + str(p['line']) if p['line'] else ''} ({p['name']})" for p in here) + '\nMove each one to a file that Git ignores, like .env, and read it from there. Add an example file without real values. Don’t repeat the values in your answer or in any other file.'
    raise Refused(400, 'There is nothing to fix here.')
