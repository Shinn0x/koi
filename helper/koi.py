#!/usr/bin/env python3
"""Koi: start Claude Code agents, and let the Koi page show and control them."""
import hashlib, http.client, http.server, itertools, json, os, queue, re, secrets, select, shlex, shutil, socket, socketserver, subprocess, sys, threading, time, urllib.parse
from pathlib import Path

VERSION = '1.0.0'

# ---------------------------------------------------------------- reading Claude Code's files
TAIL = 4 * 1024 * 1024  # a long transcript is only read from its last 4 MB
LOG, SUBS, SUB_STAYS = 60, 24, 600
STATES = {'busy': 'work', 'waiting': 'need', 'idle': 'rest'}
KIND_NAMES = ('website', 'app', 'game', 'data', 'cloud', 'writing')  # what a robot can be building; no kind means general work
ONE_SHOT = ('Explore', 'Plan')  # Claude Code can't message these again once they finish


class Refused(Exception):
    """Something Koi won't do, with a sentence the page can show."""
    def __init__(self, status, sentence): super().__init__(sentence); self.status = status


# ---------------------------------------------------------------- files and links agents hand back
KINDS = {**dict.fromkeys(('md', 'txt', 'pdf', 'docx', 'pptx'), 'doc'), **dict.fromkeys(('csv', 'tsv', 'xlsx'), 'sheet'), **dict.fromkeys(('png', 'jpg', 'jpeg', 'gif', 'webp', 'svg'), 'image'), 'html': 'page', 'zip': 'file', 'gz': 'file'}
FILES = 50
NAMED = re.compile(r'(?<![\w/.~-])((?:~?/)?[\w@.+-]+(?:/[\w@.+-]+)*\.(?:' + '|'.join(KINDS) + r'))\b', re.I)
LINK = re.compile(r'https?://[^\s<>"\'`)\]]+', re.I)
PRIVATE = re.compile(r'^(\.|id_rsa|id_ed25519|credentials?\b|secrets?\b)', re.I)


def inside(path, folder):
    """The real path, if it is a shareable kind of file inside the folder and not a private one."""
    root = os.path.realpath(folder); real = os.path.realpath(path); rel = os.path.relpath(real, root)
    if rel.startswith('..') or any(PRIVATE.match(part) for part in rel.split(os.sep)) or real.rsplit('.', 1)[-1].lower() not in KINDS: return None
    return real


class Shelf:
    """Everything one agent made: files in its folder, and web links from its replies."""
    def __init__(self, folder, since): self.folder, self.since, self.items, self.waiting = folder, since, {}, {}

    def put(self, key, item):
        fid = hashlib.sha1(key.encode()).hexdigest()[:12]
        if fid in self.items: return None
        self.items[fid] = {'id': fid, 'at': int(time.time() * 1000), **item}
        while len(self.items) > FILES: del self.items[next(iter(self.items))]
        return self.items[fid]

    def made(self, path):
        real = inside(path, self.folder)
        return self.put(real, {'name': os.path.basename(real), 'kind': KINDS[real.rsplit('.', 1)[-1].lower()], 'path': real}) if real else None

    def mentioned(self, text):
        for url in LINK.findall(text): url = url.rstrip('.,;:!?*_'); self.put(url, {'name': url.split('://', 1)[1].rstrip('/'), 'kind': 'link', 'url': url})
        for name in NAMED.findall(LINK.sub(' ', text)): self.waiting[os.path.join(self.folder, os.path.expanduser(name))] = True
        while len(self.waiting) > 100: del self.waiting[next(iter(self.waiting))]
        return self.arrived()

    def arrived(self):
        """Files named in a reply that exist now and are newer than the session."""
        out = []
        for path in list(self.waiting):
            real = inside(path, self.folder)
            if not real: del self.waiting[path]; continue
            try: new = os.path.isfile(real) and os.path.getmtime(real) >= self.since
            except OSError: new = False
            if new: del self.waiting[path]; out.append(self.made(real))
        return [f for f in out if f]

    def view(self):
        out = []
        for f in self.items.values():
            size = None
            if 'path' in f:
                try: size = os.lstat(f['path']).st_size
                except OSError: pass
            out.append({'id': f['id'], 'name': f['name'], 'kind': f['kind'], 'size': size, 'url': f.get('url'), 'at': f['at']})
        return out


def open_file(session, file_id):
    f = session.shelf.items.get(file_id)
    if not f or 'path' not in f: raise Refused(404, 'That file isn’t in this agent’s list.')
    if not os.path.lexists(f['path']): raise Refused(410, f"{f['name']} was moved or deleted.")
    real = inside(f['path'], session.shelf.folder)
    if real != f['path'] or not os.path.isfile(real): raise Refused(403, f"{f['name']} now points somewhere else, so Koi won’t open it.")
    return Path(real), f['kind']


class Tail:
    """Reads the new complete lines of a growing JSON-lines file."""
    def __init__(self, path): self.path, self.at, self.inode, self.rest = Path(path), 0, None, b''

    def read(self):
        try: f = open(self.path, 'rb')
        except OSError: return []
        with f:
            st = os.fstat(f.fileno()); skip = False
            if st.st_ino != self.inode or st.st_size < self.at:
                self.inode, self.rest, self.at = st.st_ino, b'', max(0, st.st_size - TAIL); skip = self.at > 0
            f.seek(self.at); data = f.read(TAIL + 1); self.at += len(data)
        lines = (self.rest + data).split(b'\n'); self.rest = lines.pop()
        rows = []
        for line in lines[1:] if skip else lines:
            try: row = json.loads(line)
            except ValueError: continue
            if isinstance(row, dict): rows.append(row)
        return rows


def step_text(name, args):
    base = lambda: os.path.basename(str(args.get('file_path') or args.get('notebook_path') or 'a file'))
    if name == 'Read': return f'Read {base()}'
    if name in ('Edit', 'MultiEdit', 'NotebookEdit'): return f'Edited {base()}'
    if name == 'Write': return f'Wrote {base()}'
    if name == 'Bash': return str(args.get('description') or 'Ran a command')
    if name in ('Agent', 'Task'): return f"Started {args.get('description') or 'a sub-agent'}"
    if name in ('Grep', 'Glob'): return 'Searched the project'
    if name in ('WebSearch', 'WebFetch'): return 'Looked something up'
    if name == 'AskUserQuestion': n = len(args.get('questions') or [0]); return 'Asked you a question' if n == 1 else f'Asked you {n} questions'
    if name == 'SendMessage': return 'Messaged a sub-agent'
    if name == 'TaskStop': return 'Stopped a task'
    return 'Used ' + name.split('__')[-1].replace('_', ' ')


# what Koi asks a main agent to do for you, and how the page shows it
def ask_for_sub(task, kind): return 'Start one background sub-agent now. ' + (f'Type: {kind}. ' if kind else '') + f'Its task, word for word: "{task}"'
def pass_on(sub, text): return f'Pass this message on to your sub-agent "{sub["name"]}" (id {sub["id"]}) word for word, using SendMessage: "{text}"'
def stop_only(sub): return f'Stop only your sub-agent "{sub["name"]}" (id {sub["id"]}) using the TaskStop tool. Leave everything else alone.'
RELAYED = [(re.compile(r'^Start one background sub-agent now\. (?:Type: [^.]+\. )?Its task, word for word: "(.*)"$', re.S), 'Asked for a sub-agent: {}'),
           (re.compile(r'^Pass this message on to your sub-agent "(.*?)" \(id \w+\) word for word', re.S), 'Passed your message to {}'),
           (re.compile(r'^Stop only your sub-agent "(.*?)" \(id \w+\) using the TaskStop tool\.', re.S), 'Asked to stop {}')]

COORDINATOR = re.compile(r'^The coordinator sent a message while you were working:\n(.*?)\n\nAddress this', re.S)


class Story:
    """Turns transcript rows into short lines for the page."""
    def __init__(self, sub=False, shelf=None): self.shelf, self.sub, self.log, self.seen, self.done, self.stopped, self.cut = shelf, sub, [], set(), False, set(), False

    def add(self, kind, text):
        text = str(text).strip()
        if text: self.log.append({'k': kind, 't': text[:4000]}); del self.log[:-LOG]

    def request(self, text):
        for pattern, line in () if self.sub else RELAYED:
            if m := pattern.match(text): return self.add('step', line.format(m[1]))
        self.add('lead' if self.sub and not self.log else 'you', text)

    def file(self, f):
        if f: self.log.append({'k': 'file', 't': f['name'], 'f': f['id']}); del self.log[:-LOG]

    def feed(self, row):
        kind, origin = row.get('type'), (row.get('origin') or {}).get('kind')
        if kind == 'attachment':
            a = row.get('attachment') or {}
            if a.get('type') == 'queued_command' and (a.get('origin') or {}).get('kind') == 'human' and isinstance(a.get('prompt'), str): self.add('you', a['prompt'])
            return
        content = (row.get('message') or {}).get('content')
        if kind == 'user':
            done = row.get('toolUseResult')
            if isinstance(done, dict) and str(done.get('message', '')).startswith('Successfully stopped task'): self.stopped.add(done.get('task_id'))
            if isinstance(done, dict) and done.get('type') == 'create' and done.get('filePath') and self.shelf: self.file(self.shelf.made(str(done['filePath'])))
            if isinstance(done, dict) and isinstance(done.get('answers'), dict) and done['answers']:
                qa = [[str(q)[:500], str(a)[:1000]] for q, a in done['answers'].items()]; self.log.append({'k': 'answer', 't': '\n\n'.join(f'{q}\n{a}' for q, a in qa), 'qa': qa}); del self.log[:-LOG]
            if isinstance(content, list): content = '\n'.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
            if not isinstance(content, str) or not content.strip(): return
            self.done = self.cut = False
            if content.startswith('[Request interrupted'): self.done = self.cut = True; self.add('step', 'You stopped this task')
            elif origin == 'coordinator':
                m = COORDINATOR.match(content); self.add('you', m[1] if m else content)
            elif not row.get('isMeta') and origin in (None, 'human') and not content.lstrip().startswith('<'): self.request(content)
        elif kind == 'assistant' and isinstance(content, list):
            for b in content:
                if not isinstance(b, dict): continue
                if b.get('type') == 'text':
                    self.add('bot', b.get('text', ''))
                    for f in self.shelf.mentioned(str(b.get('text', ''))) if self.shelf else (): self.file(f)
                elif b.get('type') == 'tool_use' and b.get('id') not in self.seen: self.seen.add(b.get('id')); self.add('step', step_text(str(b.get('name')), b.get('input') or {}))
            self.done = row['message'].get('stop_reason') == 'end_turn'

    def latest(self, fallback=''):
        """The newest step since the last request, or the request itself."""
        for line in reversed(self.log):
            if line['k'] in ('step', 'you', 'lead'): return line['t'].split('\n')[0][:120]
        return fallback


class Sub:
    def __init__(self, path, shelf): self.path, self.id, self.tail, self.story, self.meta = path, path.stem[len('agent-'):], Tail(path), Story(True, shelf), {}

    def refresh(self):
        rows = self.tail.read()
        if rows or not self.meta:
            try: self.meta = json.loads(self.path.with_suffix('.meta.json').read_text())
            except (OSError, ValueError): pass
        for r in rows: self.story.feed(r)
        return bool(rows)

    def view(self, stopped):
        try: age = time.time() - self.path.stat().st_mtime
        except OSError: return None
        stopped = stopped or self.story.cut; rest = stopped or self.story.done or age > 6 * SUB_STAYS
        if rest and age > SUB_STAYS: return None
        kind = self.meta.get('agentType') or 'general-purpose'; name = self.meta.get('description') or kind
        return {'id': self.id, 'name': name, 'job': self.story.latest(name), 'state': 'rest' if rest else 'work', 'stopped': stopped, 'canMsg': not stopped and not (rest and kind in ONE_SHOT), 'log': self.story.log}


class Session:
    def __init__(self, info, home): self.info, self.home, self.last = info, Path(home), None; self.begin()

    def begin(self):
        self.sid, self.tail, self.subs, self.hidden = self.info.get('sessionId'), None, {}, set()
        self.shelf = Shelf(str(self.info.get('cwd') or '/nowhere'), self.info.get('startedAt', 0) / 1000); self.story = Story(shelf=self.shelf)

    @property
    def id(self): return f"{self.info['pid']}-{self.info.get('startedAt', 0)}"

    def refresh(self):
        """Reads what is new. True when the page needs an update."""
        if self.sid != self.info.get('sessionId'): self.begin()
        if not self.tail:
            found = next(iter((self.home / 'projects').glob(f'*/{self.sid}.jsonl')), None)
            if found: self.tail = Tail(found)
        if self.tail:
            for r in self.tail.read(): self.story.feed(r)
            for p in (self.tail.path.with_suffix('') / 'subagents').glob('agent-*.jsonl'): self.subs.setdefault(p, Sub(p, self.shelf))
        for s in self.subs.values(): s.refresh()
        now = json.dumps(self.agent()); changed = now != self.last; self.last = now
        return changed

    def is_hidden(self, sub):
        """Removed from the page, until it gets new work."""
        if sub['state'] == 'work': self.hidden.discard(sub['id'])
        return sub['id'] in self.hidden

    def agent(self):
        for f in self.shelf.arrived(): self.story.file(f)
        i = self.info; folder = str(i.get('cwd') or ''); subs = [v for s in self.subs.values() if (v := s.view(s.id in self.story.stopped)) and not self.is_hidden(v)]
        return {'id': self.id, 'name': i.get('name') or os.path.basename(folder) or 'Agent', 'folder': folder, 'state': STATES.get(i.get('status'), 'unknown'), 'since': int(i.get('statusUpdatedAt') or i.get('startedAt') or 0),
                'doing': self.story.latest(), 'kind': None, 'done': False, 'steps': len(self.story.seen), 'files': self.shelf.view(), 'subs': sorted(subs, key=lambda s: s['state'] == 'rest')[:SUBS], 'log': self.story.log}


def alive(pid):
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    except PermissionError: pass
    return True


def scan(home):
    """Live Claude Code sessions, by agent id. Only <number>.json files are opened."""
    out = {}
    for p in (Path(home) / 'sessions').glob('*.json'):
        if not p.stem.isdigit(): continue
        try: info = json.loads(p.read_text())
        except (OSError, ValueError): continue
        if isinstance(info, dict) and isinstance(info.get('pid'), int) and info.get('sessionId') and alive(info['pid']): out[f"{info['pid']}-{info.get('startedAt', 0)}"] = info
    return out


# ---------------------------------------------------------------- tmux: where agents started with koi live
TMUX_CONF = 'set -g status off\nset -g mouse on\nset -g history-limit 20000\nset -sg escape-time 10\nset -g default-terminal tmux-256color\n'


def clean_env():
    """The caller's environment, minus marks that would make Claude Code think it runs inside itself."""
    return {k: v for k, v in os.environ.items() if k not in ('TMUX', 'TMUX_PANE', 'CLAUDECODE') and not k.startswith('CLAUDE_CODE_')}


class Tmux:
    def __init__(self, folder):
        self.sock, self.conf = folder / 'tmux.sock', folder / 'tmux.conf'
        if not self.conf.exists() or self.conf.read_text() != TMUX_CONF: self.conf.write_text(TMUX_CONF)

    def command(self, *args): return ['tmux', '-S', str(self.sock), '-f', str(self.conf), *args]
    def run(self, *args, own=(), **more): return subprocess.run([*own, *self.command(*args)], capture_output=True, text=True, env=clean_env(), **more)

    def own_scope(self):
        """Newer tmux closes its windows together with the service it was started from, so the first
        start gets a systemd scope of its own. Then agents outlive the helper and the terminal."""
        scope = ('systemd-run', '--user', '--scope', '--quiet', '--collect')
        if self.run('list-sessions').returncode == 0 or not shutil.which(scope[0]): return ()
        return scope if subprocess.run([*scope, 'true'], capture_output=True).returncode == 0 else ()

    def start(self, folder, argv, kind=''):
        name = 'koi-' + secrets.token_hex(3); names = ' '.join(k for k in clean_env() if re.fullmatch(r'[A-Za-z_]\w*', k))
        argv = [a[:-1] + '\\;' if a.endswith(';') else a for a in argv]  # tmux reads a closing ; as "next command"
        done = self.run('start-server', ';', 'set-option', '-g', 'update-environment', names, ';', 'new-session', '-d', '-s', name, '-x', '180', '-y', '50', '-c', str(folder), *argv, ';', 'set-option', '-t', f'={name}:', '@koi_kind', kind, own=self.own_scope())
        if done.returncode: raise Refused(500, f'The agent didn’t start: {done.stderr.strip() or "tmux failed"}')
        return name

    def panes(self):
        out = {}
        for line in self.run('list-panes', '-a', '-F', '#{pane_pid}\t#{session_name}\t#{session_created}\t#{@koi_kind}\t#{@koi_done}\t#{pane_start_path}').stdout.splitlines():
            pid, name, born, kind, done, folder = line.split('\t', 5)
            if name.startswith('koi-'): out[int(pid)] = {'name': name, 'since': int(born) * 1000, 'kind': kind or None, 'done': bool(done), 'folder': folder}
        return out

    def paste(self, name, text, ready):
        """Types a message. Enter could approve a question that just appeared, so ready() is checked right before it."""
        buffer = 'koi-' + secrets.token_hex(3); self.unscroll(name)
        for args, more in ((('load-buffer', '-b', buffer, '-'), {'input': text}), (('paste-buffer', '-p', '-d', '-b', buffer, '-t', f'={name}:'), {})):
            if self.run(*args, **more).returncode: raise Refused(410, 'That agent has closed.')
        time.sleep(.3)
        if not ready(): raise Refused(409, 'It just asked a question, so your message wasn’t sent. Answer the question first.')
        self.key(name, 'Enter')

    def unscroll(self, name): self.run('copy-mode', '-q', '-t', f'={name}:')  # a terminal that is scrolled up keeps the keys for itself
    def key(self, name, *keys): self.unscroll(name); self.run('send-keys', '-t', f'={name}:', *keys)
    def screen(self, name): return self.run('capture-pane', '-p', '-t', f'={name}:').stdout
    def finish(self, name, done): self.run('set-option', '-t', f'={name}:', '@koi_done', '1' if done else '')
    def kill(self, name): self.run('kill-session', '-t', f'={name}')


# ---------------------------------------------------------------- questions and control
TERMINAL_ONLY = ('ExitPlanMode',)  # a plain yes would be the wrong answer to this
QUESTIONS = {'Bash': ('Can I run this command?', 'command'), 'Write': ('Can I write this file?', 'file_path'), 'Edit': ('Can I change this file?', 'file_path'), 'MultiEdit': ('Can I change this file?', 'file_path'), 'NotebookEdit': ('Can I change this file?', 'notebook_path'), 'Read': ('Can I read this file?', 'file_path'), 'WebFetch': ('Can I open this page?', 'url'), 'WebSearch': ('Can I search the web for this?', 'query')}
PLACES = ('Documents', 'Music', 'Pictures', 'Videos', 'Downloads', 'Desktop', 'Projects')
TRUST_YES, TRUST_NO = 'Yes, I trust', 'No, exit'


class Ask:
    """A permission question from Claude Code, waiting for an answer from the page."""
    def __init__(self, payload):
        self.id, self.session, self.event, self.decision, self.at = secrets.token_hex(6), payload.get('session_id'), threading.Event(), None, 0
        self.tool = str(payload.get('tool_name')); args = payload.get('tool_input') or {}; text, key = QUESTIONS.get(self.tool, (f"Can I use {self.tool.split('__')[-1].replace('_', ' ')}?", None))
        self.view = {'id': self.id, 'tool': self.tool, 'text': text, 'detail': str(args.get(key) if key else json.dumps(args, ensure_ascii=False)), 'kind': 'permission'}

        if self.tool == 'AskUserQuestion':
            self.input, qs = args, self.choices(args.get('questions')); n = len(qs or ())
            self.view.update(kind='question', questions=qs, text='Claude has a question for you' if n == 1 else f'Claude has {n} questions for you')

    @staticmethod
    def choices(questions):
        """Claude's own questions with their choices, or None when they aren't as expected."""
        try:
            out = [{'question': q['question'], 'header': str(q.get('header') or ''), 'multi': q.get('multiSelect') is True, 'options': [{'label': o['label'], 'description': str(o.get('description') or '')} for o in q['options']]} for q in questions]
            return out if out and all(isinstance(t, str) and t.strip() for q in out for t in (q['question'], *(o['label'] for o in q['options']))) and all(q['options'] for q in out) else None
        except (TypeError, KeyError, AttributeError): return None

    def reply(self, answers):
        """Gives Claude the chosen answers. Every question needs one."""
        said = {}
        for q in self.view['questions']:
            a = answers.get(q['question']) if isinstance(answers, dict) else None; parts = a if q['multi'] and isinstance(a, list) else [a]
            if not parts or not all(isinstance(p, str) and p.strip() and len(p) <= 2000 for p in parts): raise Refused(400, 'Answer every question first.')
            said[q['question']] = ', '.join(p.strip() for p in parts)
        self.at = time.time(); self.decision = {'behavior': 'allow', 'updatedInput': {**self.input, 'answers': said}}; self.event.set()

    def skip(self): self.at = time.time(); self.decision = {'behavior': 'deny', 'message': 'The user skipped these questions. Go on with your own best suggestions.'}; self.event.set()

    def answer(self, yes): self.at = time.time(); self.decision = {'behavior': 'allow'} if yes else {'behavior': 'deny', 'message': 'The user said no from Koi.', 'interrupt': True}; self.event.set()


class Koi:
    def __init__(self, home, folder, claude=('claude',)):
        self.home, self.folder, self.claude, self.user = Path(home), Path(folder), list(claude), Path.home().resolve(); self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.tmux, self.sessions, self.asks, self.known, self.lock = Tmux(self.folder), {}, {}, {}, threading.RLock()

    # ---- what is going on
    def agents(self):
        with self.lock:
            live, panes, out, known = scan(self.home), self.tmux.panes(), [], {}
            self.sessions = {k: self.sessions.get(k) or Session(i, self.home) for k, i in live.items()}
            for key, s in self.sessions.items():
                s.info = live[key]; s.refresh(); a = s.agent(); pane = panes.pop(s.info['pid'], None)
                if pane: a['id'], a['kind'], a['done'] = pane['name'], pane['kind'], pane['done']
                a.update(managed=bool(pane), attach=f"koi attach {pane['name']}" if pane else None); self.question(a, s); out.append(a); known[a['id']] = (a, s)
            for pane in panes.values():
                a = self.starting(pane); out.append(a); known[a['id']] = (a, None)
            self.known = known
            return out

    def question(self, a, s):
        a['ask'] = None; mine = [q for q in self.asks.values() if q.session == s.sid]
        if any(x['state'] == 'work' for x in a['subs']) and a['state'] == 'rest': a['state'] = 'work'
        if q := next((q for q in mine if not q.event.is_set()), None): a['state'], a['ask'] = 'need', q.view
        elif a['state'] == 'need':
            if any(time.time() - q.at < 3 for q in mine): a['state'] = 'work'
            else: a['ask'] = {'id': None, 'tool': None, 'text': 'This question needs its terminal.', 'detail': a['attach'] or a['folder'], 'kind': 'terminal'}

    def starting(self, pane):
        """An agent Koi started that hasn't opened a session yet: still loading, or asking about the folder."""
        folder = pane['folder']; a = {'id': pane['name'], 'name': os.path.basename(folder) or 'Agent', 'folder': folder, 'state': 'unknown', 'since': pane['since'], 'doing': 'Starting', 'kind': pane['kind'], 'done': pane['done'], 'steps': 0, 'files': [], 'subs': [], 'log': [], 'managed': True, 'attach': f"koi attach {pane['name']}", 'ask': None}
        screen = self.tmux.screen(pane['name'])
        if 'Trust this folder?' in screen and TRUST_YES in screen: a.update(state='need', doing='Asking about the folder', ask={'id': 'trust-' + pane['name'], 'tool': None, 'text': 'Do you trust the files in this folder?', 'detail': folder, 'kind': 'trust'})
        return a

    def find(self, agent_id, managed=True):
        self.agents(); found = self.known.get(agent_id)
        if not found: raise Refused(404, 'That agent has closed.')
        if managed and not found[0]['managed']: raise Refused(409, 'This agent was started with plain claude, so it is view only. Start agents with koi to control them.')
        return found

    def session(self, agent_id): return self.find(agent_id, managed=False)[1]

    def sub(self, agent_id, sub_id):
        s = next((s for s in self.find(agent_id)[0]['subs'] if s['id'] == sub_id), None)
        if not s: raise Refused(404, 'That sub-agent has left.')
        return s

    # ---- things the page can ask for
    def type(self, agent_id, text, check=True):
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write a message first.')
        if len(text) > 20000: raise Refused(400, 'That message is too long.')
        with self.lock:
            a, s = self.find(agent_id)
            if a['ask']: raise Refused(409, 'Answer its question first.')
            if not s or a['state'] not in ('work', 'rest'): raise Refused(409, 'This agent isn’t ready for messages yet.')
            self.tmux.paste(agent_id, text.strip('\n'), lambda: self.quiet(s))

    def quiet(self, s):
        now = scan(self.home).get(s.id) or {}; return now.get('status') in ('busy', 'idle') and not any(q.session == s.sid and not q.event.is_set() for q in self.asks.values())

    send = type

    def add_sub(self, agent_id, task, kind):
        if not isinstance(task, str) or not task.strip(): raise Refused(400, 'Say what the sub-agent should do.')
        if kind and not re.fullmatch(r'\w[\w :-]{0,60}', str(kind)): raise Refused(400, 'That isn’t a sub-agent type.')
        self.type(agent_id, ask_for_sub(task.strip(), kind))

    def send_sub(self, agent_id, sub_id, text):
        s = self.sub(agent_id, sub_id)
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write a message first.')
        if not s['canMsg']: raise Refused(409, 'This sub-agent can’t get messages any more. Start a new one.')
        self.type(agent_id, pass_on(s, text.strip()))

    def stop_sub(self, agent_id, sub_id):
        s = self.sub(agent_id, sub_id)
        if s['state'] != 'work': raise Refused(409, 'This sub-agent has already finished.')
        self.type(agent_id, stop_only(s))

    def remove_sub(self, agent_id, sub_id):
        """Takes a finished sub-agent off the page. Claude Code itself has nothing left to remove."""
        with self.lock:
            s = self.sub(agent_id, sub_id)
            if s['state'] == 'work': raise Refused(409, f"{s['name']} is still working. Stop it before you remove it.")
            self.known[agent_id][1].hidden.add(sub_id)

    def stop(self, agent_id):
        with self.lock:
            a, s = self.find(agent_id)
            if not s: raise Refused(409, 'Answer its question first.' if a['ask'] else 'This agent is still starting.')
            if s.info.get('status') != 'idle': self.tmux.key(agent_id, 'Escape')
            if any(x['state'] == 'work' for x in a['subs']): time.sleep(.3); self.tmux.key(agent_id, 'C-x', 'C-k')

    def remove(self, agent_id):
        with self.lock:
            a, _ = self.find(agent_id)
            if a['state'] in ('work', 'need'): raise Refused(409, f"{a['name']} is still working. Stop it before you remove it.")
            self.tmux.kill(agent_id)

    def finish(self, agent_id, done):
        """You decide when a project is done. The agent stays and still takes messages."""
        with self.lock: self.find(agent_id); self.tmux.finish(agent_id, done)

    # ---- permission questions
    def asked(self, payload):
        if payload.get('tool_name') in TERMINAL_ONLY: return None
        q = Ask(payload)
        if q.view['kind'] == 'question' and not q.view['questions']: return None
        if len(q.view['detail']) > 20000: return None  # never ask for a yes to something the page can't show whole
        with self.lock:
            self.asks = {k: v for k, v in self.asks.items() if not v.at or time.time() - v.at < 60}; self.asks[q.id] = q
        return q

    def forget(self, q):
        with self.lock:
            if not q.event.is_set(): self.asks.pop(q.id, None)

    def answer(self, agent_id, ask_id, yes, answers=None):
        with self.lock:
            a, _ = self.find(agent_id); ask = a['ask']
            if not ask or not ask['id'] or ask['id'] != ask_id: raise Refused(409, 'That question was already answered.')
            if ask['kind'] == 'trust': return self.answer_trust(agent_id, bool(yes))
            q = self.asks[ask_id]
            if ask['kind'] == 'question': return q.reply(answers) if yes else q.skip()
            q.answer(bool(yes))

    def answer_trust(self, name, yes):
        """Moves to the wanted line, looks again, and only then presses Enter."""
        want = TRUST_YES if yes else TRUST_NO
        for _ in range(4):
            lines = [l.strip() for l in self.tmux.screen(name).splitlines() if TRUST_YES in l or TRUST_NO in l]; on = next((l for l in lines if l.startswith('❯')), '')
            if want in on: return self.tmux.key(name, 'Enter')
            self.tmux.key(name, 'Down' if yes else 'Up'); time.sleep(.25)
        raise Refused(409, f'Koi couldn’t read that screen. Answer it with: koi attach {name}')

    # ---- new agents, and the folders they work in
    def allowed(self):
        try: return [p for p in (self.folder / 'folders').read_text().splitlines() if os.path.isdir(p)]
        except OSError: return []

    def permitted(self, real):
        """The page may use any folder inside your home except hidden ones, and those you allowed yourself."""
        try: parts = Path(real).relative_to(self.user).parts
        except ValueError: parts = ()
        return bool(parts) and not any(p.startswith('.') for p in parts) or str(real) in self.allowed()

    def tidy(self, path):
        path, user = str(path), str(self.user); return '~' + path[len(user):] if path == user or path.startswith(user + '/') else path

    def where(self, text):
        text = text.strip() if isinstance(text, str) else ''
        if re.search(r'[\x00-\x1f]', text): raise Refused(400, 'That isn’t a folder name.')
        if text == '~' or text.startswith('~/'): text = '.' + text[1:]
        return os.path.normpath(self.user / text)

    def count(self, path):
        try: return sum(not e.name.startswith('.') for e in itertools.islice(os.scandir(path), 5000))
        except OSError: return None

    def inside(self, path, most=300):
        """The folders and files the page may show, without hidden ones."""
        folders, files = [], []
        try: found = sorted((e for e in os.scandir(path) if not e.name.startswith('.')), key=lambda e: e.name.casefold())
        except OSError: return folders, files
        for e in found:
            try: info = e.stat(); at = int(info.st_mtime * 1000)
            except OSError: continue
            if not e.is_dir(): files.append({'name': e.name, 'at': at, 'size': info.st_size})
            elif self.permitted(os.path.realpath(e.path)): folders.append({'name': e.name, 'label': self.tidy(e.path), 'at': at})
        return folders[:most], files[:most]

    def places(self):
        out = [('Home', '~')] + [(n, f'~/{n}') for n in PLACES if (self.user / n).is_dir()]; known = [p for _, p in out]
        return [{'name': n, 'label': p} for n, p in out + [(os.path.basename(p), p) for p in map(self.tidy, self.allowed()) if not p.startswith('~') and p not in known]]

    def look(self, at, name='', make=False, files=False):
        """What the New agent form should say about a folder, or about a new project folder called name inside it."""
        path = self.where(at); real = os.path.realpath(path); parent, last = os.path.split(path); out = {'state': 'missing', 'label': self.tidy(path), 'folders': [], 'target': None, 'why': ''}
        if real != str(self.user) and not self.permitted(real):
            if str(self.user).startswith(path): return {**out, 'folders': [{'name': '~', 'label': '~'}], 'why': 'Choose a folder inside your home.'}
            return {**out, 'state': 'blocked', 'why': 'The page can use folders inside your home, but not hidden ones. To use this one, type koi allow in it.'}
        use = lambda p: {**out, 'target': {'label': self.tidy(p), 'exists': os.path.isdir(p)}}
        if os.path.isdir(real):
            out['state'] = 'folder'; out['folders'], shown = self.inside(path)
            if files: out.update(files=shown, places=self.places(), folders=[{**f, 'items': self.count(os.path.join(path, f['name']))} for f in out['folders']])
            if not make: return use(path) if self.permitted(real) else {**out, 'why': 'Choose a folder inside your home, or create a new project folder here.'}
            name = name.strip() if isinstance(name, str) else ''; new = os.path.join(path, name)
            if not name: return {**out, 'why': 'Give the new project a name.'}
            if re.search(r'[/\x00-\x1f]', name) or name.startswith('.') or len(name.encode()) > 200: return {**out, 'why': 'A project name can’t start with a dot or contain a slash.'}
            if name.casefold() == last.casefold() and not os.path.exists(new) and self.permitted(real): return use(path)
            if os.path.exists(new) and not os.path.isdir(new): return {**out, 'why': f'There is already a file called {name} there.'}
            return use(new) if self.permitted(os.path.realpath(new)) else {**out, 'why': 'The page can’t use that folder.'}
        if os.path.exists(real): return {**out, 'why': 'That is a file, not a folder.'}
        if not os.path.isdir(parent): return {**out, 'why': f'{self.tidy(parent)} doesn’t exist.'}
        near = [f for f in self.inside(parent)[0] if last.casefold() in f['name'].casefold()]; out['state'] = 'new'
        out['folders'] = sorted(near, key=lambda f: not f['name'].casefold().startswith(last.casefold())); return use(path)

    def recent(self):
        """The folders agents were started in, newest first, in the same shape as look()."""
        found = [{'name': os.path.basename(p), 'label': self.tidy(p), 'at': int(os.stat(p).st_mtime * 1000), 'items': self.count(p)} for p in self.allowed()[:30]]
        return {'state': 'recent', 'label': 'Recent', 'folders': found, 'files': [], 'places': self.places(), 'target': None, 'why': ''}

    def folders(self): return [{'path': p, 'label': self.tidy(p)} for p in self.allowed()]  # last used first

    def allow(self, folder):
        real = os.path.realpath(folder)
        if not os.path.isdir(real): raise Refused(400, 'That folder doesn’t exist.')
        with self.lock: (self.folder / 'folders').write_text('\n'.join([real] + [p for p in self.allowed() if p != real]) + '\n')
        return real

    def hooks(self):
        """Settings for koi agents only. Your own Claude settings stay as they are."""
        p = self.folder / 'hooks.json'; p.write_text(json.dumps({'hooks': {'PermissionRequest': [{'hooks': [{'type': 'command', 'command': f'{shlex.quote(os.path.realpath(__file__))} hook', 'timeout': 3600}]}]}})); return str(p)

    def start(self, folder, task='', kind=None, create=False):
        path = self.where(str(folder)); real = os.path.realpath(path)
        if not self.permitted(real): raise Refused(403, 'Koi can’t start agents in that folder. Use one inside your home, or run koi allow in it first.')
        if kind and kind not in KIND_NAMES: raise Refused(400, 'Koi doesn’t know that kind of project.')
        if not shutil.which(self.claude[0]): raise Refused(500, 'Koi can’t find Claude Code. Install it, then run the Koi installer again.')
        if new := not os.path.isdir(real):
            if not create or not os.path.isdir(os.path.dirname(real)): raise Refused(404, 'That folder doesn’t exist.')
            try: os.mkdir(real)
            except OSError as e: raise Refused(409, f'Koi couldn’t create that folder: {e.strerror}.')
        try: name = self.tmux.start(real, [*self.claude, '--settings', self.hooks(), *(['--', task.strip()] if task and task.strip() else [])], kind or '')
        except Refused:
            if new: os.rmdir(real)
            raise
        self.allow(real); return name


# ---------------------------------------------------------------- the API, on a private socket file
class Feed:
    """Watches the agents while a page is open, and tells every page what changed."""
    def __init__(self, koi, every): self.koi, self.every, self.pages, self.last, self.lock = koi, every, [], {}, threading.Lock(); threading.Thread(target=self.watch, daemon=True).start()

    def join(self):
        page = queue.Queue(maxsize=500)
        with self.lock: page.put(('all', self.look())); self.pages.append(page)
        return page

    def leave(self, page):
        with self.lock: self.pages.remove(page)

    def look(self):
        """Tells the open pages what changed since the last look. The caller holds the lock."""
        agents = self.koi.agents(); now = {a['id']: json.dumps(a) for a in agents}
        news = [('agent', json.loads(t)) for i, t in now.items() if self.last.get(i) != t] + [('gone', i) for i in self.last if i not in now]; self.last = now
        for page in self.pages:
            try:
                for n in news: page.put_nowait(n)
            except queue.Full:  # it fell behind, so it gets everything again
                with page.mutex: page.queue.clear()
                page.put_nowait(('all', agents))
        return agents

    def tick(self):
        with self.lock:
            if self.pages: self.look()

    def watch(self):
        while True:
            time.sleep(self.every)
            try: self.tick()
            except Exception as e: print('koi: could not read agents:', repr(e), file=sys.stderr)


class Handler(http.server.BaseHTTPRequestHandler):
    def address_string(self): return 'page'
    def log_message(self, *a): pass

    def reply(self, status, data=None):
        body = json.dumps(data if data is not None else {}).encode(); self.send_response(status); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

    def handle_one(self, work):
        try: work()
        except Refused as e: self.reply(e.status, {'error': str(e)})
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e: print('koi:', repr(e), file=sys.stderr); self.reply(500, {'error': 'Something went wrong in Koi’s helper.'})

    def do_GET(self): self.handle_one(self.get)
    def do_POST(self): self.handle_one(self.post)

    def get(self):
        koi, path = self.server.koi, self.path.split('?')[0].strip('/').split('/')
        if path == ['folders']: return self.reply(200, koi.folders())
        if path == ['events']: return self.events()
        if len(path) == 4 and path[0] == 'agents' and path[2] == 'files':
            s = koi.session(path[1])
            if not s: raise Refused(404, 'That file isn’t in this agent’s list.')
            real, kind = open_file(s, path[3])
            with open(real, 'rb') as f:
                self.send_response(200); self.send_header('X-Koi-Kind', kind); self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size)); self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{urllib.parse.quote(real.name)}"); self.end_headers(); shutil.copyfileobj(f, self.wfile)
            return
        raise Refused(404, 'Koi doesn’t know that address.')

    def events(self):
        page = self.server.feed.join()
        try:
            self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Cache-Control', 'no-store'); self.end_headers()
            while True:
                try: kind, data = page.get(timeout=15); self.wfile.write(f'event: {kind}\ndata: {json.dumps(data)}\n\n'.encode())
                except queue.Empty: self.wfile.write(b': still here\n\n')
                self.wfile.flush()
        finally: self.server.feed.leave(page)

    def post(self):
        koi, path = self.server.koi, self.path.strip('/').split('/'); size = int(self.headers.get('Content-Length') or 0)
        if size > 200000: self.close_connection = True; self.rfile.read(size); raise Refused(413, 'That message is too long.')
        try: body = json.loads(self.rfile.read(size) or b'{}')
        except ValueError: body = None
        if not isinstance(body, dict): raise Refused(400, 'Koi couldn’t read that request.')
        match path:
            case ['hook']: return self.hook(body)
            case ['folders']: return self.reply(200, koi.recent() if body.get('recent') is True else koi.look(body.get('at'), body.get('name'), body.get('make') is True, body.get('files') is True))
            case ['agents']: return self.reply(201, {'id': koi.start(body.get('folder') or '', body.get('task') or '', body.get('kind'), body.get('create') is True)})
            case ['agents', i, 'send']: koi.send(i, body.get('text')); return self.reply(202)
            case ['agents', i, 'answer']: koi.answer(i, body.get('ask'), body.get('yes') is True, body.get('answers')); return self.reply(200)
            case ['agents', i, 'done']: koi.finish(i, body.get('done') is True); return self.reply(200)
            case ['agents', i, 'stop']: koi.stop(i); return self.reply(200)
            case ['agents', i, 'remove']: koi.remove(i); return self.reply(200)
            case ['agents', i, 'subs']: koi.add_sub(i, body.get('task'), body.get('type')); return self.reply(202)
            case ['agents', i, 'subs', s, 'send']: koi.send_sub(i, s, body.get('text')); return self.reply(202)
            case ['agents', i, 'subs', s, 'remove']: koi.remove_sub(i, s); return self.reply(200)
            case ['agents', i, 'subs', s, 'stop']: koi.stop_sub(i, s); return self.reply(202)
        raise Refused(404, 'Koi doesn’t know that address.')

    def hook(self, payload):
        """Holds Claude Code's question open until the page answers, or the terminal does first."""
        q = self.server.koi.asked(payload)
        if not q: return self.reply(200)
        try:
            while not q.event.wait(.25):
                if select.select([self.connection], [], [], 0)[0] and not self.connection.recv(1, socket.MSG_PEEK): return
            self.reply(200, q.decision)
        finally: self.server.koi.forget(q)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True


def serve(koi, every=1.0):
    run = koi.folder / 'run'; run.mkdir(exist_ok=True); run.chmod(0o700); key = run / 'key'; sock = run / 'koi.sock'
    if not key.exists() or not key.read_text().strip():
        with open(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write(secrets.token_urlsafe(32) + '\n')
    key.chmod(0o600); sock.unlink(missing_ok=True); server = Server(str(sock), Handler); sock.chmod(0o600); server.koi, server.feed = koi, Feed(koi, every)
    return server


# ---------------------------------------------------------------- the koi command
USAGE = '''koi                 start an agent in this folder
koi ls              list running agents
koi attach <name>   go back to an agent (close the window to leave it running)
koi allow [folder]  let the page use a folder outside your home
koi up              start the page and show its address
koi down            stop the page (agents keep running)
koi url             show the page's address again
'''
STATE_WORDS = {'work': 'working', 'need': 'needs you', 'rest': 'resting', 'unknown': 'unknown'}


class SocketConnection(http.client.HTTPConnection):
    def __init__(self, path): super().__init__('koi'); self.path = str(path)
    def connect(self): self.sock = socket.socket(socket.AF_UNIX); self.sock.connect(self.path)


def hook(folder):
    """Claude Code runs this when it needs permission. No answer from here means its own question decides."""
    try:
        payload = sys.stdin.buffer.read(); c = SocketConnection(folder / 'run' / 'koi.sock'); c.request('POST', '/hook', payload); r = c.getresponse(); decision = json.loads(r.read())
        if r.status == 200 and decision: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': decision}}))
    except (OSError, ValueError, http.client.HTTPException): pass
    return 0


def begin(koi, folder): return koi.start(koi.allow(folder))


def docker():
    """The page needs this computer's Docker, even when a remote context is selected."""
    here = subprocess.run(['docker', 'context', 'inspect', '--format', '{{.Endpoints.docker.Host}}'], capture_output=True, text=True).stdout.strip()
    return ['docker'] if here.startswith('unix://') else ['docker', '--context', 'default']


def page_name(): return os.environ.get('KOI_NAME') or 'koi'  # the container's name


def container(koi, image, port, selinux, rootless=False, name='koi'):
    user = '0:0' if rootless else f'{os.getuid()}:{os.getgid()}'  # in rootless Docker, the container's root is really you
    return ['run', '-d', '--name', name, '--label', 'koi.page=1', '--restart', 'unless-stopped', '-p', f'127.0.0.1:{port}:4747', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', *(['--security-opt', 'label=disable'] if selinux else []),
            '--user', user, '-v', f'{koi.folder}/run:/koi:ro', image]


def answering(koi):
    """Whether the helper is really there, not only its old socket file."""
    try:
        with socket.socket(socket.AF_UNIX) as s: s.connect(str(koi.folder / 'run' / 'koi.sock'))
    except OSError: return False
    return True


def wake(koi):
    """Starts the helper: as a user service, or by itself where there are none."""
    def soon(): return any(answering(koi) or time.sleep(.1) for _ in range(30))
    if answering(koi): return True
    try: service = subprocess.run(['systemctl', '--user', 'start', 'koi'], capture_output=True).returncode == 0
    except FileNotFoundError: service = False
    if service and soon(): return True
    with open(koi.folder / 'helper.log', 'ab') as log: subprocess.Popen([os.path.realpath(__file__), 'helper'], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    return soon()


def page_ready(port, seconds=15):
    end = time.time() + seconds
    while time.time() < end:
        try: c = http.client.HTTPConnection('127.0.0.1', port, timeout=2); c.request('GET', '/'); c.getresponse(); return True
        except (OSError, http.client.HTTPException): time.sleep(.1)
    return False


def up(koi, port):
    d = docker(); sh = lambda *a: subprocess.run([*d, *a], capture_output=True, text=True)
    if not wake(koi): return fail(f"Koi’s helper didn’t start. See {koi.folder / 'helper.log'}")
    old = sh('inspect', '-f', '{{index .Config.Labels "koi.page"}}', page_name())
    if old.returncode == 0 and old.stdout.strip() != '1': return fail(f'You already have a different container named {page_name()}. Rename it, then run koi up again.')
    if old.returncode == 0: sh('rm', '-f', page_name())
    security = sh('info', '-f', '{{.SecurityOptions}}').stdout
    done = subprocess.run([*d, *container(koi, os.environ.get('KOI_IMAGE', 'shin31/koi'), port, 'selinux' in security, 'rootless' in security, page_name())], stdout=subprocess.DEVNULL)
    if done.returncode: return fail('The page didn’t start. The lines above say why.')
    if not page_ready(port): return fail(f'The page started but doesn’t answer. See why with: docker logs {page_name()}')
    print('Koi is running. Open this in your browser:\n\n  ' + url(koi, port) + '\n'); return 0


def url(koi, port): return f"http://localhost:{port}/?key={(koi.folder / 'run' / 'key').read_text().strip()}"
def fail(text): print(text, file=sys.stderr); return 1


def main(args):
    folder = Path(os.environ.get('KOI_STATE') or Path.home() / '.local/state/koi'); port = int(os.environ.get('KOI_PORT') or 4747)
    if args == ['hook']: return hook(folder)
    koi = Koi(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude', folder)
    try:
        match args:
            case []: name = begin(koi, os.getcwd()); return attach(koi, name)
            case ['attach', name]: return attach(koi, name)
            case ['ls']:
                for a in koi.agents(): print(f"{a['id']:<22} {STATE_WORDS[a['state']]:<10} {a['name']}  {a['folder']}{'' if a['managed'] else '  (view only)'}")
            case ['allow', *where] if len(where) < 2: print('Koi can now start agents in', koi.allow(where[0] if where else os.getcwd()))
            case ['up']: return up(koi, port)
            case ['down']: subprocess.run([*docker(), 'rm', '-f', page_name()], stdout=subprocess.DEVNULL); print('The page is stopped. Your agents keep running.')
            case ['url']: print(url(koi, port))
            case ['helper']: serve(koi).serve_forever()
            case ['version']: print(VERSION)
            case _: print(USAGE, end='', file=sys.stderr); return 2
    except Refused as e: return fail(str(e))
    except FileNotFoundError as e: return fail('Koi’s helper hasn’t run yet. Start it with: systemctl --user start koi' if str(folder) in str(e.filename) else f'{e.filename} isn’t installed.')
    return 0


def attach(koi, name):
    if koi.tmux.run('has-session', '-t', f'={name}').returncode: return fail(f'There is no agent called {name}. See them with: koi ls')
    os.execvpe('tmux', koi.tmux.command('attach-session', '-t', f'={name}'), clean_env())


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt: sys.exit(130)
