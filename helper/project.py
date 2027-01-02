"""Starting a project: an agent plans it, you approve the plan, and Koi makes the folder. Also folders you already have, and copies from an address."""
import contextlib, hashlib, json, os, re, secrets, shutil, threading, time, unicodedata, uuid
from pathlib import Path
import asks, board, github, repo
from board import ANY, now
from refused import Refused

TOOLS = 'Read,Edit,Write,AskUserQuestion,ExitPlanMode'  # nothing that runs a command. Write and Edit are for its own plan file
IDEA, PLAN, MOST, DRAFTS, COPIES = 20000, 100000, 40, 20, 3
NO_TASKS = {'none': 'Koi couldn’t find the tasks in this plan', 'many': f'This plan has more than {MOST} tasks'}
ONLY_PLANS = 'You only plan here, so this isn’t allowed. Write the plan in your own plan file, and hand it over with ExitPlanMode.'
KINDS = {'website': 'a website', 'app': 'an app', 'fullapp': 'a full app with accounts to sign in', 'api': 'an API', 'game': 'a game', 'data': 'work with data', 'cloud': 'cloud infrastructure', 'writing': 'something written', 'improve': 'a better version of something that exists', 'learn': 'something to learn step by step'}
FORM = '''# <the project's name, 1 to 4 words>
<One or two sentences: what it is, and for whom.>
## Features
- <one feature on each line>
## Stack
- <part>: <what you use for it>
## Tasks
1. <short title>: <one or two sentences that say what is there when the task is done>'''
AGAIN = 'Write the whole plan again in the same form, and hand it over with ExitPlanMode. Don’t build anything.'
LIST = f'I can’t find the tasks in your plan. Use exactly this form, with 3 to 12 tasks as a numbered list under the heading "## Tasks", each on one line:\n\n{FORM}'
WORDS = [f'*{word}.{end}' for word in ('credentials', 'credential', 'secrets', 'secret') for end in ('json', 'y*ml', 'toml')]  # files with values. secrets.py is a program
IGNORED = '# Passwords and keys stay on this computer\n' + '\n'.join([g for g in repo.GLOBS if 'credential' not in g.replace('git-credentials', '') and 'secret' not in g] + WORDS) + '''

# Made by programs, not by you
node_modules/
__pycache__/
*.pyc
.venv/
dist/
build/
coverage/
*.log
.DS_Store

# Claude Code's own
.claude/settings.local.json
.claude/worktrees/
'''


def prompt(idea, kind, ask):
    first = 'First ask me up to 3 short questions with the AskUserQuestion tool, all in one call. Give each 2 to 4 choices, put the one you suggest first, and end its label with "(suggested)". Ask only what changes the plan, in simple words.' if ask else 'Don’t ask me questions. Where something is open, choose what fits best.'
    return f'''Help me plan a new project. You only plan: build nothing, and write no file except your own plan file. This folder is empty on purpose. The project gets its own folder later.

My idea, word for word:
"""
{idea}
"""
{f'It is {KINDS[kind]}.' if kind else ''}

{first}

Then write the plan and hand it over with ExitPlanMode. Use exactly this form, because a program reads it:

{FORM}

Use 3 to 12 tasks, in the order to build them. Each is small enough for one agent to finish alone, and stays on one line. Add no other headings, tables or code. Choose few and simple tools. When I ask for changes, write the whole plan again in this form and hand it over again.'''


# ---------------------------------------------------------------- reading a plan
HEADING, ITEM = re.compile(r'(#{1,6})\s+(.*?)[\s#]*$'), re.compile(r'(\s*)(?:[-*+•]|\d{1,3}[.)])\s+(?:\[[ xX]\]\s+)?(.*)')
PARTS = (('features', re.compile(r'(key |main |core )?features?', re.I)), ('stack', re.compile(r'(tech(nology|nical)? )?stack|technolog(y|ies)|tools', re.I)), ('tasks', re.compile(r'(the )?(task ?list|tasks?|build steps|steps|to.?dos?)', re.I)))
plain = lambda text: ' '.join(re.sub(r'(\*\*|__)(.+?)\1', r'\2', text).replace('`', '').replace('**', '').split())


def part_of(title):
    title = re.sub(r'[:.]$', '', re.sub(r'^[\d.)\s]+', '', plain(title))); return next((name for name, words in PARTS if words.fullmatch(re.sub(r'\s*\(.*\)$', '', title))), None)


def cut(text):
    """A task's line in title and detail."""
    text = text.strip(); m = re.match(r'(?:\*\*|__)(.{1,300}?)(?:\*\*|__)\s*[:.–—-]*\s*(.*)', text) or re.match(r'(.{1,120}?)(?::| –| —| -)\s+(.*)', text)
    title, detail = (m[1], m[2]) if m else (text, ''); title, detail = plain(title).rstrip(':'), plain(detail)
    if len(title) > 120: detail = plain(text); title = title[:100].rsplit(' ', 1)[0] + '…'
    return {'title': title, 'detail': detail[:board.DETAIL]}


def read_plan(text):
    """What Koi understands of a plan. Everything stays plain text."""
    out = {'name': '', 'summary': '', 'features': [], 'stack': [], 'tasks': []}; part, level, small, summary, lines, top, code = None, 0, None, [], [], 0, False
    for raw in text.splitlines():
        line = raw.rstrip().expandtabs(4)
        if line.lstrip().startswith('```'): code = not code; continue
        if code or not line.strip(): continue
        head = HEADING.match(line.strip()); alone = re.fullmatch(r'\s*(?:\*\*|__)?([^*_:]{3,40}):?(?:\*\*|__)?:?\s*', line) if not head and re.search(r'(\*\*|__|:)\s*$', line) else None
        if head or alone and part_of(alone[1]):
            depth, title = (len(head[1]), head[2]) if head else (2, alone[1]); found = part_of(title)
            if found: part, level, small = found, depth, None; top = None
            elif part == 'tasks' and (depth > level or depth == level and re.match(r'(\*\*)?(task\s*)?\d', title, re.I)) and top in (None, -1) and small in (None, depth): small = depth; lines.append(['tasks', re.sub(r'^(\*\*)?(task\s*)?\d+\s*[.):–—-]\s*', r'\1', title, flags=re.I)]); top = -1  # every task has its own small heading
            elif not out['name'] and not part: out['name'] = re.sub(r'^(the )?(project )?plan( for)?\s*[:–—-]\s*', '', plain(title), flags=re.I)[:80]
            else: part, level = 'other', depth
            continue
        if part is None: summary.append(line.strip()); continue
        if part == 'other': continue
        item = ITEM.match(line); deep = len(item[1]) if item else None
        if item and top != -1 and (top is None or deep <= top + 1): top = deep; lines.append([part, item[2]])
        elif lines and lines[-1][0] == part and top is not None: lines[-1][1] += (' ' if ': ' in lines[-1][1] or len(lines[-1][1]) > 50 else ': ') + (item[2] if item else line.strip())
    out['summary'] = plain(' '.join(summary))[:500]
    for name in ('features', 'stack'): out[name] = [plain(t)[:500] for p, t in lines if p == name and plain(t)][:100]
    tasks = [t for p, l in lines if p == 'tasks' and (t := cut(l))['title']]; why = 'none' if not tasks else 'many' if len(tasks) > MOST else None
    return {**out, 'tasks': [] if why else tasks, 'trouble': why and {'why': why, 'text': NO_TASKS[why]}}


seen = lambda text: hashlib.sha256(text.encode('utf-8', 'surrogatepass')).hexdigest()


# ---------------------------------------------------------------- planning
class Numbers:
    """A number for each state the page gets, higher with every change. An answer can arrive after newer news, and then the higher number counts. It is a time, so it also grows over a restart."""
    def __init__(self): self.last = {}
    def of(self, id, out):
        was, rev = self.last.get(id, (None, 0))
        if out != was: rev = max(rev + 1, now()); self.last[id] = (out, rev)
        return {**out, 'rev': rev}


class Drafts:
    """Projects that aren't made yet. Koi's lock is held for everything here, except while Koi types into an agent or makes the project."""
    ID = re.compile(r'd-[0-9a-f]{6}')
    def __init__(self, koi): self.koi, self.folder, self.desk, self.found, self.trouble, self.making, self.over, self.told, self.early = koi, koi.folder / 'drafts', koi.folder / 'desk', None, [], {}, {}, {}, {}; self.numbers = Numbers(); self.ready, self.reading = False, threading.Lock()

    # ---- the files
    def all(self):
        if self.ready: return self.found
        with self.reading:  # whoever comes meanwhile waits, and never gets half of them
            if self.ready: return self.found
            self.found, self.trouble = {}, []; good = lambda d: all(isinstance(d.get(k), str) for k in ('id', 'idea', 'sid')) and d.get('state') in ('asking', 'planned', 'approved') and (d.get('plan') is None or isinstance(d['plan'], str))
            for p in sorted({self.folder / f'{p.name[:8]}.json' for p in self.folder.glob('d-*') if p.name[8:] in ('.json', '.json.bak') and self.ID.fullmatch(p.name[:8])}):
                d, trouble = board.load(p, good)
                if d and trouble != 'newer': self.found[p.stem] = {'kind': None, 'model': None, 'ask': True, 'agent': None, 'plan': None, 'waits': False, 'at': 0, **d, 'id': p.stem}
                else: self.trouble.append('Koi couldn’t open an unfinished project. A newer Koi saved it.' if trouble == 'newer' else f"Koi couldn’t open an unfinished project. Its file is kept as {next((q.name for q in sorted(self.folder.glob(f'{p.name}*.broken-*'), reverse=True)), p.name)}.")
            self.ready = True
        return self.found

    def get(self, id):
        if id not in self.all(): raise Refused(404, 'That unfinished project is gone.')
        if id in self.making: raise Refused(409, 'Koi is making this project right now.')
        return self.found[id]

    def set(self, id, /, **new):
        d = {**self.found.get(id, {}), **new}
        try: board.save(self.folder / f'{id}.json', d)
        except OSError: raise Refused(507, 'Koi couldn’t save that. Is the disk full?') from None
        self.found[id] = d; return d

    def forget(self, id, project=None):
        self.over[id] = project
        for end in ('.json', '.json.bak'): (self.folder / f'{id}{end}').unlink(missing_ok=True)
        self.found.pop(id, None); self.numbers.last.pop(id, None)

    def planner(self, agent): return next((d for d in self.all().values() if d['agent'] and d['agent'] == agent), None)

    # ---- the agent
    def open(self, d, text, fresh=False):
        """Starts the planning agent, or goes on with its conversation. It gets a list of tools without any for commands, and works in Koi's own empty folder."""
        self.desk.mkdir(exist_ok=True, mode=0o700); name = board.agent_name('Plan: ' + ' '.join(d['idea'].split())); there = not fresh and next((self.koi.home / 'projects').glob(f"*/{d['sid']}.jsonl"), None); more = {'model': d['model'], 'mode': 'plan', 'name': name, 'desk': TOOLS}
        if there: return self.set(d['id'], agent=self.koi.start(self.desk, text, d['kind'], resume=d['sid'], **more))
        d = {**d, 'sid': str(uuid.uuid4())}; words = prompt(d['idea'], d['kind'], d['ask']) + (f'\n\nAlso: {text}' if text and not fresh else ''); agent = self.koi.start(self.desk, words, d['kind'], sid=d['sid'], **more)
        try: return self.set(d['id'], **{**d, 'agent': agent})
        except Refused: self.koi.tmux.kill(agent); raise

    def close(self, d):
        """Only ever an agent that Koi started for this draft."""
        if d['agent']: self.koi.tmux.kill(d['agent']); self.koi.clear_drawer(d['agent'])

    def here(self, d): return bool(d['agent']) and d['agent'] in (self.koi.tmux.names() or ())

    def asked(self, q, payload):
        """A permission question from a planning agent. Everything but its plan and its questions to you gets a no, right here. True when it did."""
        d = next((d for d in self.all().values() if d['sid'] == q.session), None); cwd = payload.get('cwd')
        if not d and not (isinstance(cwd, str) and os.path.realpath(cwd) == os.path.realpath(self.desk)) or q.tool == 'AskUserQuestion': return False
        no = ONLY_PLANS
        if q.tool == 'ExitPlanMode' and d and d['state'] != 'approved':
            text = q.input.get('plan')
            if isinstance(text, str) and text.strip() and len(text) <= PLAN: self.arrived(d, text); q.hidden = ''; return False
            no = 'This plan is too long. Make it shorter, and hand it over again.' if text else 'The plan is empty. Write it in your plan file first, then hand it over again.'
        q.decide(behavior='deny', message=no); return True

    def arrived(self, d, text):
        """Kept at once. What can't be seen in it gets a mark, so you approve what you see."""
        self.set(d['id'], plan=asks.Marks()(text.replace('\r\n', '\n')), state='planned', waits=False)

    # ---- what the page asks
    def begin(self, idea, kind=None, model=None, ask=True, replace=None):
        if not isinstance(idea, str) or not idea.strip(): raise Refused(400, 'Write a sentence or two about your idea first.', field='idea')
        if len(idea) > IDEA: raise Refused(400, 'That idea is too long.', field='idea')
        if kind and kind not in list(KINDS): raise Refused(400, 'Koi doesn’t know that kind of project.')
        with self.koi.lock:
            old = self.get(replace) if replace else None
            if len(self.all()) >= DRAFTS + bool(old): raise Refused(409, f'There are already {DRAFTS} unfinished projects. Throw one away first.')
            d = self.open({'id': f'd-{secrets.token_hex(3)}', 'idea': idea.strip(), 'kind': kind or None, 'model': model or None, 'ask': ask, 'sid': '', 'agent': None, 'state': 'asking', 'plan': None, 'waits': False, 'at': now()}, '', fresh=True)
            if old: self.close(old); self.forget(old['id'])
            return d['id']

    def plan_ask(self, d): return next((q for q in self.koi.open_asks(d['sid']) if q.view['kind'] == 'plan'), None)

    def change(self, id, text, list=False):
        if list is True: text = LIST
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write what should change first.', field='text')
        if len(text) > IDEA - 1000: raise Refused(400, 'That message is too long.', field='text')
        text = text.strip() + ('' if list is True else f'\n\n{AGAIN}')
        with self.koi.lock:
            d = self.get(id); before = {k: d[k] for k in ('state', 'waits')}; ask = self.plan_ask(d)
            if not self.here(d): self.open(d, text); return self.sent(id)
            if ask: self.sent(id); ask.answer(False); self.koi.wait_for(d['agent'], text, first=True); return
            state = self.state(d, self.agent(d))
            if state == 'asking': raise Refused(409, 'Answer its question first.', why='question')
            if state not in ('said', 'planned'): raise Refused(409, 'The agent is still working on it. Wait for the plan.')
            self.sent(id)
        try: self.koi.send(d['agent'], text)
        except Refused:
            with self.koi.lock: self.set(id, **before)
            raise

    def sent(self, id): self.told[id] = now(); self.set(id, state='asking', waits=True)
    def agent(self, d): return next((a for a in self.koi.agents() if a['id'] == d['agent']), None)

    def approve(self, id, saw, empty=False):
        """Koi keeps the plan and closes the agent. Claude Code never hears a yes."""
        with self.koi.lock:
            d = self.get(id)
            if d['state'] == 'approved' and saw == seen(d['plan']): return
            if not d['plan']: raise Refused(409, 'There is no plan yet.')
            if d['waits'] and self.here(d): raise Refused(409, 'The agent is still changing the plan. Wait for the new one.')
            if saw != seen(d['plan']): raise Refused(409, 'The plan changed while you were reading. This is the new one.', why='changed', draft=self.view(d, self.agent(d)))
            if not empty and read_plan(d['plan'])['trouble']: raise Refused(409, 'Koi couldn’t find the tasks in this plan.', why='tasks')
            self.set(id, state='approved', waits=False); self.close(d)

    def resume(self, id):
        with self.koi.lock:
            d = self.get(id)
            if self.here(d): raise Refused(409, 'Its agent is still there.')
            self.told[id] = now(); self.open(d, 'Go on. ' + AGAIN)

    def stop(self, id):
        with self.koi.lock: self.close(self.get(id))

    def drop(self, id):
        with self.koi.lock: self.close(self.get(id)); self.forget(id)

    # ---- how it is going
    def state(self, d, a):
        if d['id'] in self.making: return 'creating'
        if d['state'] == 'approved': return 'approved'
        if not a: return 'planned' if d['plan'] and not d['waits'] else 'closed'
        kind = a['ask'] and a['ask']['kind']
        if kind != 'terminal': self.early.pop(d['id'], None)
        elif time.time() - self.early.setdefault(d['id'], time.time()) < 1.5: return 'thinking'  # its question is on the screen a moment before Koi hears what it is
        if a['state'] == 'need': return 'planned' if kind == 'plan' and d['plan'] else 'asking'
        if a['state'] != 'rest' or a['queue'] or not a['log'] or now() - self.told.get(d['id'], 0) < 3000: return 'thinking'
        return 'planned' if d['plan'] and not d['waits'] else 'said'

    def view(self, d, a):
        state = self.state(d, a); said = next((l['t'] for l in reversed(a['log']) if l['k'] == 'bot'), '') if state == 'said' else None
        if said is not None and a['asleep']: said = f"The {a['asleep']['name']} limit is reached. {'It goes on by itself after the reset.' if a['asleep']['wakes'] else 'It won’t go on by itself. Open its chat to wake it up at the reset.'}"
        out = {**{k: d[k] for k in ('id', 'idea', 'kind', 'model', 'ask', 'at')}, 'state': state, 'agent': a and a['id'], 'said': said, 'step': self.making.get(d['id']), 'plan': d['plan'] and {'text': d['plan'], 'seen': seen(d['plan']), **read_plan(d['plan'])}}
        return self.numbers.of(d['id'], out)


# ---------------------------------------------------------------- places
def folder_name(name, keep=False):
    """A name for the folder: harbor-prints. A copy keeps its capitals and dots."""
    name = unicodedata.normalize('NFC', str(name)).strip(); name = re.sub(r'[^\w.]+' if keep else r'[^\w]+', '-', name if keep else name.casefold()).strip('-_.')
    while len(name.encode()) > 100: name = name[:-1]
    return name


class Projects(board.Work):
    """Everything under /projects."""
    def __init__(self, koi):
        super().__init__(koi, board.Boards(koi.folder / 'projects', self.view)); self.drafts, self.copies, self.gone, self.notes, self.github = Drafts(koi), {}, {}, koi.folder / 'copies', github.GitHub(koi, self)

    def begin_here(self):
        """When the helper starts: cleans up what a crash left, and finishes a project that was almost there."""
        repo.tidy(self.notes)
        with self.koi.lock:
            for d in list(self.drafts.all().values()):
                if not (m := d.get('making')): continue
                try:
                    if m['id'] in self.boards.all(): self.drafts.forget(d['id'], m['id'])
                    elif self.is_ours(d, m): self.finish(d, m)
                    else: self.drafts.set(d['id'], making=None)
                except (Refused, OSError): pass  # it stays as it is, and "create" tries again

    # ---- where
    def folder_here(self, text):
        """A folder that is there and that the page may use."""
        path = self.koi.where(text); real = os.path.realpath(path); short = self.koi.tidy(path)
        if not self.koi.permitted(real): raise Refused(403, 'The page can use folders inside your home, but not hidden ones.', field='folder')
        if not os.path.exists(real): raise Refused(404, f'{short} doesn’t exist.', field='folder')
        if not os.path.isdir(real): raise Refused(409, 'That is a file, not a folder.', field='folder')
        return real

    def spot(self, folder, name, keep=False):
        """Where a new project goes: (the folder around it, the project's own folder). Neither has to be there yet."""
        try: path = os.path.realpath(self.koi.where(folder))
        except Refused as e: raise Refused(400, str(e), field='folder') from None
        if path != str(self.koi.user) and not self.koi.permitted(path): raise Refused(403, 'The page can use folders inside your home, but not hidden ones.', field='folder')
        if os.path.exists(path) and not os.path.isdir(path): raise Refused(409, 'That is a file, not a folder.', field='folder')
        if not os.path.isdir(path) and not os.path.isdir(os.path.dirname(path)): raise Refused(404, f'{self.koi.tidy(path)} doesn’t exist.', field='folder')
        if not os.access(path if os.path.isdir(path) else os.path.dirname(path), os.W_OK | os.X_OK): raise Refused(403, 'You don’t have access to create a folder here. Choose another place.', field='folder')
        if not isinstance(name, str) or not name.strip(): raise Refused(400, 'Give the project a name.', field='name')
        if not (short := folder_name(name, keep)): raise Refused(400, 'That name has no letters or numbers that a folder can have.', field='name')
        target = os.path.join(path, short)
        if not self.koi.permitted(target): raise Refused(403, 'The page can use folders inside your home, but not hidden ones.', field='folder')
        if not repo.empty(target): raise Refused(409, 'This folder already has files in it. Choose another name.' if os.path.isdir(target) else 'There is already a file with that name. Choose another name.', field='name', target=self.koi.tidy(target))
        return Path(path), Path(target)

    def free(self, path):
        while not os.path.exists(path): path = os.path.dirname(path)
        try: return shutil.disk_usage(path).free
        except OSError: return None

    def gb(self, path): free = self.free(str(path)); return None if free is None else round(free / 1024 ** 3, 1)

    def place(self, folder, name, copy=False):
        who = repo.identity(str(self.koi.user)) if repo.program() else None; out = {'ok': True, 'target': None, 'field': None, 'why': '', 'who': who, 'git': bool(repo.program()), 'free': None}
        try: parent, target = self.spot(folder, name, copy); return {**out, 'target': self.koi.tidy(target), 'free': self.gb(parent)}
        except Refused as e: return {**out, 'ok': False, 'field': e.more.get('field'), 'why': str(e), 'target': e.more.get('target')}

    def usual(self):
        newest = max((d for d, _ in self.boards.all().values() if d['folder']), key=lambda d: d['at'], default=None); parent = os.path.dirname(newest['folder']) if newest else ''
        return self.koi.tidy(parent) if parent and os.path.isdir(parent) and self.koi.permitted(parent) else '~/Projects'

    # ---- making a project
    def create(self, id, folder, name, who=None):
        with self.koi.lock:
            d = self.drafts.get(id)
            if d['state'] != 'approved': raise Refused(409, 'Approve the plan first.')
            if (m := d.get('making')) and self.is_ours(d, m): return self.finish(d, m)
            self.drafts.making[id] = 'files'
        try: return self.make(d, folder, name, who)
        except OSError as e: raise Refused(507 if e.errno == 28 else 500, f'Koi couldn’t create the project: {e.strerror}.') from None
        finally: self.drafts.making.pop(id, None)

    def make(self, d, folder, name, who):
        """It grows in a hidden folder beside its place, and moves there when it is whole. Koi writes that folder down first, as for a copy."""
        parent, target = self.spot(folder, name); name = ' '.join(name.split())[:80]
        if not repo.program(): raise Refused(409, repo.NO_GIT)
        if (self.free(str(parent)) or 0) < repo.ROOM: raise Refused(507, 'There is less than 500 MB free on this disk. Make some room first.')
        with self.parent(parent), self.hidden(parent) as box:
            inner = box / 'copy'; self.write(inner, d, name); self.drafts.making[d['id']] = 'commit'; self.commit(inner, name, who); self.drafts.making[d['id']] = 'move'
            if not repo.empty(target): raise Refused(409, 'This folder already has files in it. Choose another name.', field='name')
            m = {'id': f'p-{secrets.token_hex(4)}', 'folder': str(target), 'name': name}
            with self.koi.lock:
                d = self.drafts.set(d['id'], making=m)
                try: os.rename(inner, target)
                except OSError: self.drafts.set(d['id'], making=None); raise
                return self.finish(d, m)

    def write(self, inner, d, name):
        plan = read_plan(d['plan']); (inner / 'docs').mkdir(parents=True)
        rules = f'''# {name}

{plan['summary'] or name}

- The approved plan is in `docs/PLAN.md`. Read it before you start.
- Do only the task you were given.
- Never commit passwords or keys. They belong in `.env`, which Git ignores.
'''
        for file, words in (('README.md', f"# {name}\n" + (f"\n{plan['summary']}\n" if plan['summary'] else '')), ('CLAUDE.md', rules), ('.gitignore', IGNORED), ('docs/PLAN.md', d['plan'])): (inner / file).write_text(words)

    def commit(self, inner, name, who):
        """Your own hooks and signing stay on. What they say, you see."""
        def git(*args, timeout=60):
            if (done := repo.run(args, inner, timeout)).returncode: raise Refused(409, f'Git couldn’t make the first commit: {repo.said(done)}', why='commit')
        git('init', '-q'); git('symbolic-ref', 'HEAD', 'refs/heads/main')
        if not repo.identity(inner):
            if not isinstance(who, dict): raise Refused(400, 'Git needs a name and an email for its commits.', field='who')
            try: repo.introduce(inner, who.get('name') or '', who.get('email') or '')
            except Refused as e: raise Refused(e.status, str(e), field='who') from None
        git('add', '-f', '--', 'README.md', 'CLAUDE.md', '.gitignore', 'docs/PLAN.md'); git('commit', '-q', '-m', f'Start {name}', timeout=300)

    class parent:
        """Makes the folder around a new project when it is missing, and takes it away again if nothing came of it."""
        def __init__(self, path): self.path, self.made = path, False
        def __enter__(self):
            if not self.path.is_dir(): self.path.mkdir(); self.made = True
        def __exit__(self, *wrong):
            if self.made and wrong[0]: self.undo()
        def undo(self):
            made, self.made = self.made, False  # once only: later it could be someone else's
            try: made and self.path.rmdir()
            except OSError: pass  # something else is in there by now

    @contextlib.contextmanager
    def hidden(self, parent):
        """The same notes as repo.Copy has, so repo.tidy cleans this one too after a crash."""
        id = secrets.token_hex(6); box, note = parent / f'.koi-new-{id}', self.notes / f'{id}.json'; self.notes.mkdir(parents=True, exist_ok=True, mode=0o700); note.write_text(json.dumps({'folder': str(box)}))
        try: box.mkdir(mode=0o700); s = box.stat(); note.write_text(json.dumps({'folder': str(box), 'mark': [s.st_dev, s.st_ino]})); yield box
        finally: repo.forget(note)

    def is_ours(self, d, m):
        """A crash came between the last two steps: the folder is there with this very plan, only the board is missing."""
        try: return (Path(m['folder']) / 'docs/PLAN.md').read_text() == d['plan']
        except (OSError, ValueError): return False

    def finish(self, d, m):
        self.boards.add(m['name'], m['folder'], d['kind'], read_plan(d['plan'])['tasks'], m['id']); self.koi.allow(m['folder']); self.drafts.forget(d['id'], m['id']); return m['id']

    # ---- folders you already have
    def look(self, folder):
        real = self.folder_here(folder); agents = self.koi.agents(); self.follow(agents)
        return {'folder': self.koi.tidy(real), 'git': uses_git(real), 'project': self.boards.at(real), 'brings': self.brings(real), 'working': [] if self.koi.can_copy(real) else self.clash(real, {a['id']: a for a in agents})}

    def brings(self, folder):
        try: return repo.brings(folder)
        except OSError: return {'claude': [], 'mcp': False, 'instructions': False, 'submodules': []}

    def open_folder(self, folder, task='', kind=None, mode=None, model=None, together=False, own=True, agents=False):
        """(the project, its new agent or None, whether the board is new). If the agent doesn't start, nothing was made. agents: those that already work in this folder come onto the board."""
        with self.koi.lock:
            real = self.folder_here(folder); id = self.boards.at(real); new = not id; task = task.strip() if isinstance(task, str) else ''; title, _, detail = task.partition('\n')
            if len(title) > board.TITLE: title, detail = title[:100].rsplit(' ', 1)[0] + '…', task
            t = board.a_task(title, detail) if task else None; tid = None
            if kind and kind not in list(KINDS): raise Refused(400, 'Koi doesn’t know that kind of project.')
            if new: id = self.boards.add(os.path.basename(real), real, kind or None)
            elif self.boards.get(id)[0].get('archived'): self.koi.finishing.reopen(id, ANY)  # you want to work on it again
            try:
                if t: tid = self.add(id, self.boards.get(id)[0]['rev'], t['title'], t['detail']); self.start(id, tid, self.boards.get(id)[0]['rev'], together=together, mode=mode, model=model, own=own)
            except BaseException:
                if new: self.boards.erase(id)
                elif tid: self.boards.change(id, ANY, lambda d: d.update(tasks=[x for x in d['tasks'] if x['id'] != tid]))
                raise
            self.koi.allow(real)
            if agents: now = self.koi.agents(); self.follow(now); self.take_in(id, [a for a in now if os.path.realpath(a['folder']) == real]); self.follow(self.koi.agents())
            for key, c in list(self.copies.items()):
                if c['copy'].state == 'done' and os.path.realpath(c['copy'].target) == real: del self.copies[key]
            return id, tid and self.task(id, tid)['agent']['id'], new

    def find(self, id, folder):
        with self.koi.lock:
            real = self.folder_here(folder); other = self.boards.at(real)
            if other and other != id: raise Refused(409, 'That folder’s tasks are in Koi already.', field='folder', project=self.view(other))
            was = self.boards.get(id)[0]['folder']; mine = self.koi.reviews.id(was); self.koi.models_of.moved(was, real); self.boards.change(id, ANY, lambda d: d.update(folder=real, review=mine)); self.koi.reviews.moved(mine, real); self.koi.allow(real)

    def rebuild(self, id, folder=None):
        with self.koi.lock:
            d, trouble = self.boards.get(id)
            if trouble != 'broken': raise Refused(409, 'These tasks can be opened, so Koi leaves it as it is.')
            real = self.folder_here(folder or d['folder'] or '/nowhere'); plan = Path(real) / 'docs/PLAN.md'
            try: tasks = read_plan(plan.read_bytes()[:PLAN * 4].decode('utf-8', 'replace'))['tasks'] if plan.is_file() and Path(os.path.realpath(plan)).is_relative_to(real) else []
            except OSError: tasks = []
            if not tasks: raise Refused(409, 'Koi couldn’t find tasks in docs/PLAN.md.')
            self.boards.rebuild(id, real, tasks)

    def forget(self, id, agents=None):
        """The project leaves Koi, and with it those of its agents that the question on the page named. One that still works, or that has a task in another project, stays. Returns who left."""
        named = {x for x in agents if isinstance(x, str)} if isinstance(agents, list) else set(); left = []
        with self.koi.lock:
            d = self.boards.get(id)[0]; tasks = {t['id'] for t in d['tasks']}
            if named:
                self.follow(self.koi.agents()); by = {w.get('id') for t in d['tasks'] if (w := t['agent'])}; real = d['folder'] and os.path.realpath(d['folder'])
                for a in self.koi.agents():
                    if a['id'] not in named or not a['managed'] or self.drafts.planner(a['id']) or self.koi.writer.works(a['id']) or not (a['id'] in by or os.path.realpath(a['folder']) == real): continue
                    if board.still(a) or self.has_more(a, tasks): continue
                    try: self.koi.remove(a['id']); left.append(a['id'])
                    except Refused: pass  # it began to work this very moment, so it stays
            self.boards.forget(id)
        return left

    def noticed(self, id):
        with self.koi.lock: self.boards.change(id, ANY, lambda d: d.pop('restored', None))

    # ---- copies
    def copy(self, url, folder, name=None):
        try: address = repo.address(url or '')
        except Refused as e: raise Refused(e.status, str(e), field='url') from None
        name = name if isinstance(name, str) and name.strip() else address.name; parent, target = self.spot(folder, name, keep=True)
        with self.koi.lock:
            if sum(c['copy'].state == 'copying' for c in self.copies.values()) >= COPIES: raise Refused(409, 'Koi already copies three projects. Wait for one of them.')
            around = self.parent(parent)
            with around: c = repo.Copy(address, target, self.notes, self.github.lend(address.host)).start()
            self.copies[c.id] = {'copy': c, 'around': around, 'at': now(), 'brings': None}; return c.id

    def copied(self, id):
        if id not in self.copies: raise Refused(404, 'That copy is gone.')
        return self.copies[id]

    def cancel(self, id): self.copied(id)['copy'].cancel()
    def drop_copy(self, id):
        with self.koi.lock:
            if self.copied(id)['copy'].state == 'copying': raise Refused(409, 'It is still copying. Cancel it first.')
            del self.copies[id]

    def copy_view(self, id):
        c = self.copied(id); copy = c['copy']; v = copy.view()
        if v['state'] == 'done' and not c['brings']: c['brings'] = self.brings(copy.target)
        if v['state'] in ('failed', 'cancelled'): c['around'].undo()
        return c.setdefault('numbers', Numbers()).of(id, {'id': id, **v, 'url': copy.address.url, 'name': copy.target.name, 'folder': self.koi.tidy(copy.target), 'free': self.gb(copy.target.parent), 'said': copy.said if v['state'] == 'failed' else None, 'signin': v['state'] == 'failed' and copy.address.host == 'github.com' and copy.address.url.startswith('https') and v['why'] == repo.WRONG[0][1], 'brings': c['brings'], 'at': c['at']})

    # ---- what the page sees
    def view(self, id):
        d, trouble = self.boards.get(id); there = bool(d['folder']) and os.path.isdir(d['folder']); why = trouble or ('moved' if not there else 'earlier' if d.get('restored') else None)
        return {**{k: d[k] for k in ('id', 'rev', 'name', 'kind', 'github', 'at')}, 'archived': d.get('archived'), 'mode': board.how(d), 'model': self.koi.models_of.of(d['folder']), 'folder': d['folder'] or None, 'label': self.koi.tidy(d['folder']) if d['folder'] else None, 'git': there and uses_git(d['folder']), 'plan': there and os.path.isfile(os.path.join(d['folder'], 'docs/PLAN.md')), 'review': d.get('review') or d['folder'] and self.koi.reviews.made(d['folder']) or None,
                'trouble': why and {'why': why, 'text': {'broken': board.BROKEN, 'newer': board.NEWER, 'moved': board.MOVED, 'earlier': board.EARLIER}[why]}, 'tasks': [self.shown(t) for t in d['tasks']]}

    def news(self, agents):
        """Follows all agents, and gives everything the page shows: {(kind, id): data}."""
        by = {a['id']: a for a in agents}
        with self.koi.lock:
            for a in agents: a['draft'] = a['task'] = None
            self.follow(agents); out = {}
            for d in list(self.drafts.all().values()):
                a = by.get(d['agent']); out['draft', d['id']] = self.drafts.view(d, a)
                if a: a['draft'] = d['id']
            for id in list(self.copies): out['copy', id] = self.copy_view(id)
            for id in self.boards.all(): out['project', id] = self.view(id)
            return out

    def left(self, kind, id): return ('projectGone', id) if kind == 'project' else ('copy', {'id': id, 'state': 'gone'}) if kind == 'copy' else ('draft', {'id': id, 'state': 'gone', 'project': self.drafts.over.get(id)})

    def everything(self):
        with self.koi.lock: found = self.news(self.koi.agents()); newest = lambda kind: sorted((v for (k, _), v in found.items() if k == kind), key=lambda v: -v['at']); return {'projects': newest('project'), 'drafts': newest('draft'), 'copies': newest('copy'), 'trouble': self.drafts.trouble, 'place': self.usual(), 'usual': self.koi.models_of.every}

    def one(self, id): return {'project': self.fresh(lambda: self.view(id))}
    def draft(self, id): return {'draft': self.fresh(lambda: self.drafts.view(d := self.drafts.all()[id], self.drafts.agent(d)))}
    def fresh(self, look):
        with self.koi.lock: self.follow(self.koi.agents()); return look()

    def post(self, path, b):
        """(status, answer) for one address."""
        get = b.get; rev = get('rev')
        match path:
            case ['plan']: return 201, self.draft(self.drafts.begin(get('idea'), get('kind'), get('model'), get('ask') is not False, get('replace')))
            case ['drafts', i, 'change']: self.drafts.change(i, get('text'), get('list')); return 200, self.draft(i)
            case ['drafts', i, 'approve']: self.drafts.approve(i, get('seen'), get('empty') is True); return 200, self.draft(i)
            case ['drafts', i, 'create']: return 201, self.one(self.create(i, get('folder'), get('name'), get('who')))
            case ['drafts', i, 'resume']: self.drafts.resume(i); return 200, self.draft(i)
            case ['drafts', i, 'stop']: self.drafts.stop(i); return 200, self.draft(i)
            case ['drafts', i, 'drop']: self.drafts.drop(i); return 200, {}
            case ['place']: return 200, self.place(get('folder'), get('name'), get('copy') is True)
            case ['look']: return 200, self.look(get('folder'))
            case ['open']: i, agent, new = self.open_folder(get('folder'), get('task'), get('kind'), get('mode'), get('model'), get('together') is True, get('copy') is not False, get('agents') is True); return 201 if new else 200, {**self.one(i), 'agent': agent}
            case ['copy']: i = self.copy(get('url'), get('folder'), get('name')); return 202, {'copy': self.copy_view(i)}
            case ['copies', i, 'cancel']: self.cancel(i); return 200, {'copy': self.copy_view(i)}
            case ['copies', i, 'drop']: self.drop_copy(i); return 200, {}
            case [i, 'tasks']: self.add(i, rev, get('title'), get('detail'), get('docs')); return 201, self.one(i)
            case [i, 'find']: self.find(i, get('folder'))
            case [i, 'forget']: return 200, {'removed': self.forget(i, get('agents'))}
            case [i, 'rebuild']: self.rebuild(i, get('folder'))
            case [i, 'seen']: self.noticed(i)
            case [i, 'mode']: did = self.rule(i, rev, get('mode')); return 200, {**self.one(i), **did}
            case [i, 'github', 'look']: return 200, self.github.look(i)
            case [i, 'github']: self.github.create(i, get('owner'), get('name'), get('public') is True, get('again') is True); return 201, self.one(i)
            case [i, 'tasks', t, 'edit']: self.edit(i, t, rev, get('title'), get('detail'), get('docs'))
            case [i, 'tasks', t, 'start']: self.start(i, t, rev, get('agent'), get('together') is True, get('mode'), get('model'), get('copy') is not False)
            case [i, 'tasks', t, 'wait']: self.wait(i, t, rev, get('agent'))
            case [i, 'tasks', t, 'go']: self.go(i, t, rev)
            case [i, 'tasks', t, 'back']: self.back(i, t, rev, get('text'))
            case [i, 'tasks', t, 'move']: self.move(i, t, rev, get('to'))
            case [i, 'tasks', t, 'restore']: self.restore(i, t, rev)
            case [i, 'tasks', t, 'order']: self.order(i, t, rev, get('before'))
            case [i, 'adopt']: self.adopt(i, rev, get('agent'))
            case [i, 'tasks', t, 'remove']: self.remove(i, t, rev)
            case _: raise Refused(404, 'Koi doesn’t know that address.')
        return 200, self.one(path[0])


def uses_git(folder):
    """Looks only for the .git of this folder or one above it, and runs nothing."""
    return any(os.path.lexists(p / '.git') for p in (Path(folder), *Path(folder).parents))
