#!/usr/bin/env python3
"""Koi: start Claude Code agents, and let the Koi page show and control them."""
import sys
if __name__ == '__main__' and sys.argv[1:] == ['statusline']: import usage; sys.exit(usage.run())  # before everything heavy: it runs after every answer of every agent
import hashlib, http.client, http.server, itertools, json, os, queue, re, secrets, select, shlex, shutil, signal, socket, socketserver, stat, subprocess, threading, time, types, urllib.parse
from pathlib import Path
import account, alerts, asks, complete, copies, documents, earlier, finishing, lesson, limit, message, models, old, project, restart, results, reviewing, rules, system, talk, terminal, usage, writer
from refused import Refused

VERSION = '1.1.2'

# ---------------------------------------------------------------- reading Claude Code's files
TAIL = 4 * 1024 * 1024  # a long transcript is only read from its last 4 MB
LOG, SUBS, SUB_STAYS = 60, 24, 600
LONG = 24000  # letters of one message
STATES = {'busy': 'work', 'waiting': 'need', 'idle': 'rest', 'shell': 'rest'}  # shell: it finished and waits for you, but a command it started still runs
KIND_NAMES = ('website', 'app', 'fullapp', 'api', 'game', 'data', 'cloud', 'writing', 'improve', 'learn')  # what a robot can be building; no kind means general work
MODELS, MODES = talk.MODELS, ('default', 'acceptEdits', 'plan', 'auto')  # all the page can choose. Never one that skips permission checks
QUIET = ('/clear', '/model', '/rate-limit-options')  # commands that leave nothing in the chat. Koi types /model and /rate-limit-options itself
ONE_SHOT = ('Explore', 'Plan')  # Claude Code can't message these again once they finish


def command():
    """The koi command. Running agents remember it, so it must stay the same when Koi is updated."""
    return os.environ.get('KOI_BIN') or os.path.realpath(__file__)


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


def drawn(path):
    """The same for Claude's own temporary folder, where agents put mockups and screenshots. Only what an agent names in a reply comes from there, and only out of a folder that is yours."""
    root = os.path.join(os.environ.get('CLAUDE_CODE_TMPDIR') or '/tmp', f'claude-{os.getuid()}')
    try: st = os.lstat(root)
    except OSError: return None
    return inside(path, root) if stat.S_ISDIR(st.st_mode) and st.st_uid == os.getuid() else None


class Shelf:
    """Everything one agent made: files in its folder, and web links from its replies."""
    def __init__(self, folder, since): self.folder, self.since, self.items, self.waiting = folder, since, {}, {}

    def put(self, key, item):
        fid = hashlib.sha1(key.encode()).hexdigest()[:12]
        if fid in self.items: return None
        self.items[fid] = {'id': fid, 'at': int(time.time() * 1000), **item}
        while len(self.items) > FILES: del self.items[next(iter(self.items))]
        return self.items[fid]

    def made(self, path, shown=False):
        real = inside(path, self.folder) or shown and drawn(path)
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
            real = inside(path, self.folder) or drawn(path)
            if not real: del self.waiting[path]; continue
            try: new = os.path.isfile(real) and os.path.getmtime(real) >= self.since
            except OSError: new = False
            if new: del self.waiting[path]; out.append(self.made(real, True))
        return [f for f in out if f]

    def known(self):
        """For reading an old part of the chat again: names the files that are here already, each one once, and adds nothing."""
        told = set()
        def made(path):
            real = inside(path, self.folder); f = real and self.items.get(hashlib.sha1(real.encode()).hexdigest()[:12])
            return f if f and not (f['id'] in told or told.add(f['id'])) else None
        return types.SimpleNamespace(made=made, mentioned=lambda text: [])

    def view(self):
        out = []
        for f in self.items.values():
            size = None
            if 'path' in f:
                try: size = os.lstat(f['path']).st_size
                except OSError: pass
            out.append({'id': f['id'], 'name': f['name'], 'kind': f['kind'], 'size': size, 'url': f.get('url'), 'path': f.get('path'), 'at': f['at']})
        return out


def open_file(session, file_id):
    f = session.shelf.items.get(file_id)
    if not f or 'path' not in f: raise Refused(404, 'That file isn’t in this agent’s list.')
    if not os.path.lexists(f['path']): raise Refused(410, f"{f['name']} was moved or deleted.")
    real = inside(f['path'], session.shelf.folder) or drawn(f['path'])
    if real != f['path'] or not os.path.isfile(real): raise Refused(403, f"{f['name']} now points somewhere else, so Koi won’t open it.")
    return Path(real), f['kind']


class Tail:
    """Reads the new complete lines of a growing JSON-lines file."""
    def __init__(self, path): self.path, self.at, self.inode, self.rest = Path(path), 0, None, b''; self.behind, self.whole = False, True  # behind: there is more to read. whole: it was read from its start

    def read(self):
        try: f = open(self.path, 'rb')
        except OSError: return []
        with f:
            st = os.fstat(f.fileno()); skip = False
            if st.st_ino != self.inode or st.st_size < self.at:
                self.inode, self.rest, self.at = st.st_ino, b'', max(0, st.st_size - TAIL); skip = self.at > 0
            f.seek(self.at); data = f.read(TAIL + 1); self.at += len(data)
        start = self.at - len(data) - len(self.rest); lines = (self.rest + data).split(b'\n'); self.rest = lines.pop(); self.behind, self.whole = self.at < st.st_size, self.whole and not skip
        rows = []
        for n, line in enumerate(lines):
            at, start = start, start + len(line) + 1
            if skip and not n: continue
            try: row = json.loads(line)
            except ValueError: continue
            if isinstance(row, dict): rows.append({**row, '#': at, **({'@': (at, len(line))} if b'"image"' in line else {})})  # its pictures are read again when the page asks for them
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
EXACTLY = 'Copy every line exactly. Add, leave out and correct nothing.'
def ask_for_sub(task, kind): return 'Start one background sub-agent now. ' + (f'Type: {kind}. ' if kind else '') + f'Its prompt is the whole text in <task>. {EXACTLY} <task>{task}</task>'
def pass_on(sub, text): return f'Pass this message on to your sub-agent "{sub["name"]}" (id {sub["id"]}) using SendMessage. The message is the whole text in <message>. {EXACTLY} <message>{text}</message>'
def stop_only(sub): return f'Stop only your sub-agent "{sub["name"]}" (id {sub["id"]}) using the TaskStop tool. Leave everything else alone.'
ASKED = [re.compile(r'^Start one background sub-agent now\. (?:Type: [^.]+\. )?' + rest, re.S) for rest in (r'Its prompt is the whole text in <task>\.[^\n<]*<task>(.*)</task>\s*$', r'Its task, word for word: "(.*)"$')]  # the second one is from Koi 1.1.0
RELAYED = [*((p, 'Asked for a sub-agent: {}') for p in ASKED),
           (re.compile(r'^Pass this message on to your sub-agent "(.*?)" \(id \w+\) (?:word for word|using SendMessage)', re.S), 'Passed your message to {}'),
           (re.compile(r'^Stop only your sub-agent "(.*?)" \(id \w+\) using the TaskStop tool\.', re.S), 'Asked to stop {}')]

ENDED = re.compile(r'<task-id>([^<]+)</task-id>.*?<status>([a-z]+)</status>', re.S)
COORDINATOR = re.compile(r'^The coordinator sent a message while you were working:\n(.*?)\n\nAddress this', re.S)


class Story:
    """Turns transcript rows into short lines for the page."""
    def __init__(self, sub=False, shelf=None, most=None): self.most, self.place, self.places, self.fewer = most or LOG, 0, [], False; self.open, self.tests, self.behind = {}, {}, {}; self.shelf, self.sub, self.log, self.seen, self.done, self.stopped, self.cut = shelf, sub, [], set(), False, set(), False; self.row, self.nth, self.broke, self.began, self.start, self.ended, self.report = '', 0, False, '', None, {}, None; self.first, self.wants, self.near, self.gave = None, [], None, []; self.limit = self.at = None; self.heard, self.shots, self.time = [], {}, None  # time: of the row that is read now. at: when it last did something. limit: the usage limit this conversation ends with. heard: what you said, also what isn't shown. shots: where its pictures are

    def put(self, **line):
        """n names the line, and is the same again after the helper restarts, so the page can keep your place."""
        self.nth += 1; self.log.append({'n': f'{self.row}.{self.nth}', **({'at': int(self.time * 1000)} if self.time else {}), **line}); self.places.append(self.place); self.fewer = self.fewer or len(self.log) > self.most; del self.log[:-self.most], self.places[:-self.most]; return self.log[-1]  # places: where in the file each line is

    def add(self, kind, text):
        text = str(text).strip()
        if len(text) > LONG: text = text[:LONG].rsplit('\n', 1)[0] + '\n\nThis answer is longer. Its terminal shows all of it.' if kind == 'bot' else text[:LONG]
        if text: self.put(k=kind, t=text)

    def request(self, said, row):
        """What you said. Koi keeps where it is, to find the message you sent on the page."""
        text, line = said['text'], None; relay = next((words.format(m[1]) for pattern, words in (() if self.sub else RELAYED) if (m := pattern.match(text))), None)
        if self.first is None: self.first = text.strip()
        self.near = next((m[1].strip() for p in ASKED if (m := p.match(text))), None) if not self.sub else None
        if self.near: self.wants = [*self.wants, self.near][-20:]
        if relay: self.add('step', relay)
        elif said['command'] and text.split()[0] in QUIET: pass
        else:
            refs = [f'{self.row}-{i}' for i in range(said['pictures'])]; line = self.put(k='lead' if self.sub and not self.log else 'you', t=text[:LONG], **({'pics': refs} if refs else {}))
            if '@' in row: self.shots.update((ref, (row['@'], i)) for i, ref in enumerate(refs)); [self.shots.pop(k) for k in list(self.shots)[:-300]]
            if said.get('unknown'): self.add('step', f'Unknown command: {text}')
        self.heard.append({**said, 'at': said['at'] or time.time(), 'n': line['n'] if line else self.row, 'line': line, 'prompt': row.get('promptId')}); del self.heard[:-200]

    def file(self, f):
        if f: self.put(k='file', t=f['name'], f=f['id'])

    def pass_to(self, words):
        """A new sub-agent gets its first words. Are they the ones you wrote for it on the page?"""
        words = str(words or '').strip(); mine = words if words in self.wants else self.near if self.near in self.wants else None
        if mine: self.wants.remove(mine); self.gave = [*self.gave, (words, mine, 'same' if words == mine else 'more' if mine in words else 'changed')][-50:]

    def words(self, first):
        """For a sub-agent that began with these words: what you asked, and whether it got that 'same', with 'more', or 'changed'. Nothing when it wasn't your idea."""
        return next(({'asked': mine[:LONG], 'words': how} for got, mine, how in reversed(self.gave) if got == first), {'asked': None, 'words': None})

    def note(self, text, row):
        """How a sub-agent ended, as Claude Code tells its main agent."""
        for sub, status in ENDED.findall(text if isinstance(text, str) else ''): self.ended[sub] = status, str(row.get('timestamp') or '')

    def before(self, tail):
        """Where the page can go on reading back, or None when nothing is older."""
        return self.places[0] if self.places and (self.fewer or not tail.whole) else None

    def feed(self, row):
        self.place = row.get('#', self.place); kind, origin = row.get('type'), (row.get('origin') or {}).get('kind'); self.row, self.nth = str(row.get('uuid') or self.row)[:13], 0 if row.get('uuid') else self.nth; self.time = message.when(row)
        if kind == 'attachment':
            a = row.get('attachment') or {}
            if (a.get('origin') or {}).get('kind') == 'task-notification': self.note(a.get('prompt'), row)
        if kind in ('attachment', 'system'): return (said := message.read(row)) and self.request(said, row)
        if (names := message.sources(row)) and self.heard and self.heard[-1]['prompt'] == row.get('promptId'): self.heard[-1]['names'] = names; return
        content = (row.get('message') or {}).get('content')
        if kind == 'assistant': self.at = message.when(row) or self.at
        if kind == 'user':
            done = row.get('toolUseResult'); [self.open.pop(b.get('tool_use_id'), None) for b in (content if isinstance(content, list) else ()) if isinstance(b, dict) and b.get('type') == 'tool_result']
            for b in content if isinstance(content, list) else ():
                if isinstance(b, dict) and b.get('type') == 'tool_result' and (began := self.tests.pop(b.get('tool_use_id'), None)) and isinstance(done, dict) and done.get('backgroundTaskId'): self.behind[done['backgroundTaskId']] = began
            if isinstance(done, dict) and str(done.get('message', '')).startswith('Successfully stopped task'): self.stopped.add(done.get('task_id'))
            if isinstance(done, dict) and done.get('type') == 'create' and done.get('filePath') and self.shelf: self.file(self.shelf.made(str(done['filePath'])))
            if isinstance(done, dict) and isinstance(done.get('answers'), dict) and done['answers']:
                qa = [[str(q)[:500], str(a)[:1000]] for q, a in done['answers'].items()]; self.put(k='answer', t='\n\n'.join(f'{q}\n{a}' for q, a in qa), qa=qa)
            if self.report and any(isinstance(b, dict) and b.get('tool_use_id') == self.report and not b.get('is_error') for b in (content if isinstance(content, list) else ())): self.done = True  # a delivered report is a sub-agent's last word
            shots = message.pictures_in(content)
            if isinstance(content, list): content = '\n'.join(b.get('text', '') for b in content if isinstance(b, dict) and b.get('type') == 'text')
            if not isinstance(content, str) or not content.strip() and not shots: return
            if origin == 'task-notification': self.note(content, row)
            self.open.clear(); self.tests.clear(); self.at = message.when(row) or self.at; self.done = self.cut = self.broke = False; self.began, self.start = str(row.get('timestamp') or ''), row.get('uuid')
            if content.startswith('[Request interrupted'): self.done = self.cut = True; self.add('step', 'You stopped this task')
            elif origin == 'coordinator':
                m = COORDINATOR.match(content); text = (m[1] if m else content).strip(); self.request({'text': text, 'raw': text, 'pictures': 0, 'command': False, 'at': message.when(row)}, row)
            elif said := message.read(row):
                if not said['command']: self.limit = None  # your own message comes after it
                self.request(said, row)
        elif kind == 'assistant' and isinstance(content, list):
            was, self.limit = self.limit, None if self.sub else limit.hit(row)
            if self.limit: self.done, self.broke = False, True; return self.add('step', f"The {self.limit['name']} limit was reached")
            if was and row.get('isApiErrorMessage') is not True: self.add('step', 'It went on after the limit')
            for b in content:
                if not isinstance(b, dict): continue
                if b.get('type') == 'text':
                    self.add('bot', b.get('text', ''))
                    for f in self.shelf.mentioned(str(b.get('text', ''))) if self.shelf else (): self.file(f)
                elif b.get('type') == 'tool_use' and b.get('name') == 'SubagentHandback' and self.sub:
                    if b.get('id') not in self.seen: self.seen.add(b.get('id')); self.report = b.get('id'); self.add('bot', (b.get('input') or {}).get('message') or 'Handed in its report')
                elif b.get('type') == 'tool_use' and b.get('id') not in self.seen: self.seen.add(b.get('id')); self.open[b.get('id')] = str(b.get('name')), b.get('input') if isinstance(b.get('input'), dict) else {}; self.tries(b, row); not self.sub and b.get('name') in ('Agent', 'Task') and self.pass_to((b.get('input') or {}).get('prompt')); self.add('step', step_text(str(b.get('name')), b.get('input') or {}))
            self.done, self.broke = row['message'].get('stop_reason') == 'end_turn', row.get('isApiErrorMessage') is True

    def tries(self, block, row):
        if block.get('name') == 'Bash' and isinstance(block.get('input'), dict) and (where := results.trying(block['input'])): self.tests[block.get('id')] = int((message.when(row) or time.time()) * 1000), where

    def testing(self, status):
        """The tests that run now, each as (since when, 'here' or 'github'): in front while it works, or behind it while it waits for them."""
        return list(self.tests.values() if status == 'busy' else [t for id, t in self.behind.items() if id not in self.ended and id not in self.stopped] if status == 'shell' else ())

    def latest(self, fallback=''):
        """The newest step since the last request, or the request itself."""
        for line in reversed(self.log):
            if line['k'] in ('step', 'you', 'lead'): return line['t'].split('\n')[0][:120] or 'Looking at your picture'
        return fallback


def sub_order(s): return 0 if s['state'] == 'need' else 1 if s['state'] == 'work' else 2 if s['end'] == 'failed' else 3


class Sub:
    def __init__(self, path, shelf, facts=None): self.facts = facts; self.path, self.id, self.tail, self.story, self.meta = path, path.stem[len('agent-'):], Tail(path), Story(True, shelf), {}

    def refresh(self):
        rows = self.tail.read()
        if rows or not self.meta:
            try: self.meta = json.loads(self.path.with_suffix('.meta.json').read_text())
            except (OSError, ValueError): pass
        for r in rows: self.story.feed(r); self.facts and self.facts.feed(r, sub=True)
        return bool(rows)

    def view(self, stopped, note):
        """note: how and when it ended, from its main agent. It doesn't count any more once this one works again."""
        try: age = time.time() - self.path.stat().st_mtime
        except OSError: return None
        said = note[0] if note[1] >= self.story.began else None; stopped = stopped or self.story.cut or said in ('killed', 'stopped')
        end = 'stopped' if stopped else 'failed' if said == 'failed' or self.story.broke else 'done' if said == 'completed' or self.story.done else None
        if quiet := not end and age > 6 * SUB_STAYS: end = 'stopped'  # nobody said that it ended, but there was no news for an hour
        if end and end != 'failed' and age > SUB_STAYS * (7 if quiet else 1): return None  # a failed one stays until you remove it
        rest = bool(end)
        kind = self.meta.get('agentType') or 'general-purpose'; name = self.meta.get('description') or kind
        return {'id': self.id, 'name': name, 'job': self.story.latest(name), 'state': 'rest' if rest else 'work', 'end': end, 'quiet': quiet, 'stopped': stopped, 'canMsg': not stopped and not (rest and kind in ONE_SHOT), 'log': self.story.log, 'before': self.story.before(self.tail)}


def first_asked(path, head=1 << 19):
    """The first thing you asked in a conversation, also when it is so long that Koi only reads its end. '' when it isn't in the first part, None when nobody asked yet."""
    try:
        with open(path, 'rb') as f: data = f.read(head)
    except OSError: return None
    for line in data.split(b'\n'):
        try: row = json.loads(line); said = isinstance(row, dict) and message.read(row)
        except (ValueError, AttributeError, TypeError): continue
        if said and not said['command'] and said['text'].strip() and not any(p.match(said['text']) for p, _ in RELAYED): return said['text'].strip()[:600]
    return '' if len(data) == head else None


class Session:
    base = None  # the commit where its work began, for an agent without its own copy
    def __init__(self, info, home, removed=None): self.info, self.home, self.last, self.removed = info, Path(home), None, {} if removed is None else removed; self.begin()

    def begin(self):
        self.shots = {}  # the pictures of older messages that the page has read
        self.sid, self.tail, self.subs, self.asked = self.info.get('sessionId'), None, {}, None
        self.shelf = Shelf(str(self.info.get('cwd') or '/nowhere'), self.info.get('startedAt', 0) / 1000); self.story, self.facts = Story(shelf=self.shelf), results.Facts(self.shelf.folder, self.home)

    @property
    def id(self): return f"{self.info['pid']}-{self.info.get('startedAt', 0)}"

    def refresh(self):
        """Reads what is new. True when the page needs an update."""
        if self.sid != self.info.get('sessionId'): self.begin()
        if not self.tail:
            found = next(iter((self.home / 'projects').glob(f'*/{self.sid}.jsonl')), None)
            if found: self.tail = Tail(found)
        if self.tail:
            for r in self.tail.read(): self.story.feed(r); self.facts.feed(r)
            if self.asked is None: self.asked = first_asked(self.tail.path)
            for p in (self.tail.path.with_suffix('') / 'subagents').glob('agent-*.jsonl'): self.subs.setdefault(p, Sub(p, self.shelf, self.facts))
        for s in self.subs.values(): s.refresh()
        now = json.dumps(self.agent()); changed = now != self.last; self.last = now
        return changed

    def began(self, sub_id): return next((s.story.start for s in self.subs.values() if s.id == sub_id), None)

    def shot(self, ref):
        """A picture of one of your messages: (its bytes, its kind)."""
        known = {**self.shots, **self.story.shots}
        if ref not in known: raise Refused(404, 'Koi doesn’t know that picture.')
        (at, size), i = known[ref]; got = None
        try:
            with open(self.tail.path, 'rb') as f: f.seek(at); row = json.loads(f.read(size))
            if str(row.get('uuid'))[:13] == ref[:13]: got = message.picture(row, i, talk.PICTURE)
        except (OSError, ValueError, AttributeError): pass
        if not got: raise Refused(410, 'Image not available.')
        return got

    def earlier(self, at, sub=None):
        """Older lines of the chat, or of a sub-agent's."""
        s = next((s for s in self.subs.values() if s.id == sub), None) if sub else self
        if not s or not s.tail: raise Refused(404, 'That chat isn’t there any more.')
        try: got = type(at) is int and at >= 0 and earlier.read(s.tail.path, at, lambda: Story(bool(sub), self.shelf.known(), most=1 << 30))
        except OSError: raise Refused(410, 'Koi couldn’t read the older messages.') from None
        if not got: raise Refused(400, 'Koi doesn’t know that place in the chat.')
        self.shots.update(got[2]); [self.shots.pop(k) for k in list(self.shots)[:-1000]]; return {'lines': got[0], 'before': got[1]}

    def is_hidden(self, sub):
        """Removed from the page, until it gets new work."""
        return sub['state'] == 'rest' and sub['id'] in self.removed and self.removed[sub['id']] == self.began(sub['id'])

    def trials(self, status):
        """Since when tests run, and where: here, on github, or both. The tests of its sub-agents count too, unless it does something else itself."""
        waits = status != 'busy' or self.story.open and all(name in ('Agent', 'Task') for name, _ in self.story.open.values())
        now = self.story.testing(status) + [t for s in self.subs.values() if waits and s.story.tests and (v := s.view(s.id in self.story.stopped, self.story.ended.get(s.id, (None, '')))) and v['state'] == 'work' for t in s.story.testing('busy')]; where = {w for _, w in now}
        return {'testing': min((t for t, _ in now), default=None), 'testingOn': 'both' if len(where) > 1 else next(iter(where), None)}

    def agent(self):
        for f in self.shelf.arrived(): self.story.file(f)
        i = self.info; folder = str(i.get('cwd') or ''); step = max((s.at for s in (self.story, *(s.story for s in self.subs.values())) if s.at), default=None); subs = [{**v, **self.story.words(s.story.first)} for s in self.subs.values() if (v := s.view(s.id in self.story.stopped, self.story.ended.get(s.id, (None, '')))) and not self.is_hidden(v)]
        return {'id': self.id, 'name': i.get('name') or os.path.basename(folder) or 'Agent', 'folder': folder, 'state': STATES.get(i.get('status')) or ('work' if self.story.log and not self.story.done else 'rest'), 'background': i.get('status') == 'shell', **self.trials(i.get('status')), 'since': int(i.get('statusUpdatedAt') or i.get('startedAt') or 0), 'step': step and int(step * 1000),
                'doing': self.story.latest(), 'asked': self.asked or None, 'kind': None, 'done': False, 'steps': len(self.story.seen), 'files': self.shelf.view(), 'subs': sorted(subs, key=sub_order)[:SUBS], 'log': self.story.log, 'before': self.tail and self.story.before(self.tail)}


def alive(pid):
    try: os.kill(pid, 0)
    except ProcessLookupError: return False
    except PermissionError: pass
    return True


def reused(info, began):
    """Whether another program has the number of one that ended."""
    wrote = info.get('procStart'); now = began(info['pid']) if wrote else ''; return bool(now) and now != str(wrote)


def apart(folder):
    """Folders that belong to a running test of Koi. Claude Code has one list of sessions for everybody, so a test writes down here which ones aren't yours: apart/<its number>, a folder on each line."""
    out = []
    for p in folder.glob('*') if folder.is_dir() else ():
        try: out += [os.path.realpath(l) for l in p.read_text().splitlines() if l.strip()] if p.name.isdigit() and alive(int(p.name)) else []
        except (OSError, ValueError, OverflowError): continue
    return out


def scan(home, began=lambda pid: ''):
    """Live Claude Code sessions, by agent id. Only <number>.json files are opened."""
    out = {}
    for p in (Path(home) / 'sessions').glob('*.json'):
        if not p.stem.isdigit(): continue
        try: info = json.loads(p.read_text())
        except (OSError, ValueError): continue
        if isinstance(info, dict) and isinstance(info.get('pid'), int) and info.get('sessionId') and alive(info['pid']) and not reused(info, began): out[f"{info['pid']}-{info.get('startedAt', 0)}"] = info
    return out


# ---------------------------------------------------------------- tmux: where agents started with koi live
# tmux's own keys and menus can open a normal shell, so they are all taken away. What stays: scrolling, marking text, Ctrl+B d to leave, and Ctrl+B twice for Claude Code's Ctrl+B.
TMUX_CONF = r'''set -g status off
set -g mouse on
set -g history-limit 20000
set -sg escape-time 10
set -g default-terminal tmux-256color
unbind-key -a -T prefix
unbind-key -a -T root
unbind-key -a -T copy-mode
unbind-key -a -T copy-mode-vi
unbind-key -a -q -T move
bind-key -T prefix d detach-client
bind-key -T prefix C-b send-prefix
bind-key -T root WheelUpPane if-shell -F "#{||:#{alternate_on},#{pane_in_mode},#{mouse_any_flag}}" "send-keys -M" "copy-mode -e"
bind-key -T root MouseDrag1Pane if-shell -F "#{||:#{pane_in_mode},#{mouse_any_flag}}" "send-keys -M" "copy-mode -M"
''' + ''.join(f'bind-key -T {t} {k} send-keys -X {do}\n' for t in ('copy-mode', 'copy-mode-vi') for k, do in (('WheelUpPane', '-N 5 scroll-up'), ('WheelDownPane', '-N 5 scroll-down'), ('PageUp', 'page-up'), ('PageDown', 'page-down'), ('Up', 'cursor-up'), ('Down', 'cursor-down'), ('MouseDrag1Pane', 'begin-selection'), ('MouseDragEnd1Pane', 'copy-selection-and-cancel'), ('q', 'cancel'), ('Escape', 'cancel'), ('C-c', 'cancel'), ('Enter', 'cancel')))


def clean_env():
    """The caller's environment, minus marks that would make Claude Code think it runs inside itself."""
    return {k: v for k, v in os.environ.items() if k not in ('TMUX', 'TMUX_PANE', 'CLAUDECODE') and not k.startswith('CLAUDE_CODE_')}


# Where an agent was started. tmux knows that itself only since 3.3, and Ubuntu 22.04, which many people have inside Windows, brings 3.2. There Koi's own note says it, or for an agent from an older Koi the folder it is in now.
STARTED_IN = '#{?pane_start_path,#{pane_start_path},#{?@koi_folder,#{@koi_folder},#{pane_current_path}}}'


class Tmux:
    def __init__(self, folder, system):
        self.sock, self.conf, self.system = folder / 'tmux.sock', folder / 'tmux.conf', system
        if not self.conf.exists() or self.conf.read_text() != TMUX_CONF:
            self.conf.write_text(TMUX_CONF)
            if shutil.which('tmux'): self.run('source-file', str(self.conf))  # agents from an older Koi may be running with other keys

    def command(self, *args): return ['tmux', '-S', str(self.sock), '-f', str(self.conf), *args]
    def run(self, *args, own=(), **more): return subprocess.run([*own, *self.command(*args)], capture_output=True, text=True, env=clean_env(), **more)

    def own_scope(self): return self.system.scope(self.run)  # so that agents outlive the helper and the terminal

    def start(self, folder, argv, kind='', title='', conversation='', name=None, copy='', base=''):
        name = name or 'koi-' + secrets.token_hex(3); names = ' '.join(k for k in clean_env() if re.fullmatch(r'[A-Za-z_]\w*', k))
        *argv, title, place = [a[:-1] + '\\;' if a.endswith(';') else a for a in (*argv, title, str(folder))]  # tmux reads a closing ; as "next command"
        done = self.run('start-server', ';', 'set-option', '-g', 'update-environment', names, ';', 'new-session', '-d', '-s', name, '-x', '180', '-y', '50', '-c', place.replace('#', '##'), *argv, ';', 'set-option', '-t', f'={name}:', '@koi_folder', place, ';', 'set-option', '-t', f'={name}:', '@koi_kind', kind, ';', 'set-option', '-t', f'={name}:', '@koi_name', title, ';', 'set-option', '-t', f'={name}:', '@koi_tells', '1', ';', 'set-option', '-t', f'={name}:', '@koi_counts', '1', ';', 'set-option', '-t', f'={name}:', '@koi_conversation', conversation, ';', 'set-option', '-t', f'={name}:', '@koi_base', base, *((';', 'set-option', '-t', f'={name}:', '@koi_copy', copy, ';', 'set-option', '-w', '-t', f'={name}:', 'remain-on-exit', 'on') if copy else ()), own=self.own_scope())  # tells: it has the hooks that say when it closes
        if done.returncode: raise Refused(500, f'The agent didn’t start: {done.stderr.strip() or "tmux failed"}')
        return name

    def panes(self):
        out = {}
        for line in self.run('list-panes', '-a', '-F', '#{pane_pid}\t#{session_name}\t#{session_created}\t#{@koi_kind}\t#{@koi_done}\t#{@koi_name}\t#{@koi_conversation}\t#{@koi_tells}\t#{@koi_counts}\t#{@koi_copy}\t#{@koi_base}\t#{@koi_settled}\t#{pane_dead}\t' + STARTED_IN).stdout.splitlines():
            pid, name, born, kind, done, title, conversation, tells, counts, copy, base, settled, dead, folder = line.split('\t', 13)
            if name.startswith('koi-'): out[int(pid) if pid else -1 - len(out)] = {'name': name, 'since': int(born) * 1000, 'kind': kind or None, 'done': bool(done), 'title': title, 'conversation': conversation, 'tells': bool(tells), 'counts': bool(counts), 'copy': copy or None, 'base': base or None, 'settled': settled or None, 'dead': dead == '1', 'folder': folder}
        return out

    def paste(self, name, text):
        text = message.no_signs(text)
        buffer = 'koi-' + secrets.token_hex(3); self.unscroll(name)
        for args, more in ((('load-buffer', '-b', buffer, '-'), {'input': text}), (('paste-buffer', '-p', '-d', '-b', buffer, '-t', f'={name}:'), {})):
            if self.run(*args, **more).returncode: raise Refused(410, 'That agent has closed.')

    def unscroll(self, name): self.run('copy-mode', '-q', '-t', f'={name}:')  # a terminal that is scrolled up keeps the keys for itself
    def key(self, name, *keys): self.unscroll(name); self.run('send-keys', '-t', f'={name}:', *keys)
    def visit(self, name, cols, rows): return terminal.Terminal(self.command('attach-session', '-t', f'={name}'), clean_env(), cols, rows)
    def left(self, name):
        """The screen takes the size of whoever looks at it. When the last one leaves, it gets its own back."""
        if not self.run('list-clients', '-t', f'={name}').stdout: self.run('resize-window', '-t', f'={name}:', '-x', '180', '-y', '50', ';', 'set-option', '-u', '-w', '-t', f'={name}:', 'window-size')
    def screen(self, name): return self.run('capture-pane', '-p', '-t', f'={name}:').stdout
    def look(self, name): return self.run('capture-pane', '-e', '-p', '-t', f'={name}:').stdout  # with colours, for screen.py
    def screens(self, names):
        """Every agent's screen with one call: {name: screen}."""
        if not names: return {}
        mark = f'koi-{secrets.token_hex(8)}'; said = self.run(*[w for n in names for w in ('capture-pane', '-e', '-p', '-t', f'={n}:', ';', 'display-message', '-p', '-t', f'={n}:', mark, ';')][:-1]).stdout; return dict(zip(names, said.split(mark + '\n')))
    def names(self):
        """The agents in this tmux, or None when it doesn't say."""
        try: r = self.run('list-sessions', '-F', '#{session_name}')
        except OSError: return None  # no tmux
        return set(r.stdout.split()) if not r.returncode else set() if 'no server' in r.stderr or 'No such file' in r.stderr else None
    def finish(self, name, done): self.run('set-option', '-t', f'={name}:', '@koi_done', '1' if done else '')
    def settle(self, name, n): self.run('set-option', '-t', f'={name}:', '@koi_settled', n or '')  # the answer whose question you don't want to answer any more
    def kill(self, name): self.run('kill-session', '-t', f'={name}')


# ---------------------------------------------------------------- questions and control
TRUST_YES, TRUST_NO = 'Yes, I trust', 'No, exit'


class Koi(asks.Asks, talk.Talk, limit.Sleep, old.Old, complete.Complete, account.Account):
    def __init__(self, home, folder, claude=('claude',)):
        self.home, self.folder, self.claude, self.user = Path(home), Path(folder), list(claude), Path.home().resolve(); self.folder.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.system = system.here(); self.tmux, self.sessions, self.asks, self.over, self.known, self.tells, self.lock = Tmux(self.folder, self.system), {}, {}, {}, {}, set(), threading.RLock()
        self.rules, self.restarts = rules.Rules(self, Refused), restart.Restarts(self, Refused, scan, lambda pid: not self.system.gone(pid)); self.documents = documents.Documents(self.folder / 'documents', self.folder / 'projects'); self.projects, self.writer = project.Projects(self), writer.Writer(self); self.reviews, self.starts = reviewing.Reviewing(self), copies.Starts(self); self.finishing = finishing.Finishing(self); self.usage = usage.Usage(self.folder); self.models_of = models.Models(self)
        try: self.removed = {str(k): v for k, v in json.loads((self.folder / 'removed.json').read_text()).items()}
        except (OSError, ValueError, AttributeError): self.removed = {}
        self.set_table(); self.set_shelf(); self.set_names(); self.set_door()

    def scan(self):
        live, others = scan(self.home, self.system.began), apart(self.folder / 'apart')
        return {k: i for k, i in live.items() if not any(Path(os.path.realpath(str(i.get('cwd') or '/'))).is_relative_to(o) for o in others)} if others else live
    def clean(self): return clean_env()

    # ---- what is going on
    def agents(self):
        with self.lock:
            live, panes, out, known = self.scan(), self.tmux.panes(), [], {}; self.starts.follow(live, panes); shown = self.tmux.screens([p['name'] for p in panes.values()]); self.tells = {p['name'] for p in panes.values() if p['tells']}; self.settled = {p['name']: p['settled'] for p in panes.values()}
            self.sessions = {k: self.sessions.get(k) or Session(i, self.home, self.removed) for k, i in live.items()}
            for key, s in self.sessions.items():
                s.info = live[key]; s.refresh(); a = s.agent(); at = a['folder']; a['folder'], a['copy'] = copies.home(at); a['branch'] = a['copy']['branch'] if a['copy'] else copies.branch(at); pane = panes.pop(s.info['pid'], None)
                if pane: a['id'], a['kind'], a['done'] = pane['name'], pane['kind'], pane['done']; s.base = pane['base']; a['lesson'] = lesson.read(a['folder']) if a['kind'] == 'learn' else None
                a.update(managed=bool(pane), counts=bool(pane and pane['counts']), attach=f"koi attach {pane['name']}" if pane else None); pane or self.remember(a, s); self.question(a, s); self.doze(a, s, shown.get(a['id'], '')); self.dress(a, s, shown.get(a['id'], '')); out.append(a); known[a['id']] = (a, s)
            for pane in panes.values():
                a = self.dress(self.starting(pane), None, shown.get(pane['name'], '')); out.append(a); known[a['id']] = (a, None)
            self.known = known
            return out

    def starting(self, pane):
        """An agent Koi started that hasn't opened a session yet: still loading, or asking about the folder."""
        folder = pane['folder']; a = {'id': pane['name'], 'name': pane['title'] or os.path.basename(folder) or 'Agent', 'folder': folder, 'state': 'unknown', 'since': pane['since'], 'step': None, 'doing': 'Starting', 'kind': pane['kind'], 'done': pane['done'], 'steps': 0, 'files': [], 'subs': [], 'log': [], 'managed': True, 'counts': pane['counts'], 'attach': f"koi attach {pane['name']}", 'ask': None, 'copy': pane['copy'] and {'name': pane['copy'], 'branch': f"worktree-{pane['copy']}", 'path': f"{folder}/{copies.PLACE}/{pane['copy']}"}, 'asleep': None}
        if pane['name'] in self.restarts.closed: a.update(state='rest', doing=restart.CLOSED)
        if (d := self.starts.all.get(pane['name'])) and d['step'] == 'failed': a.update(state='rest', doing=d['why'], failed=d['why'], again=d['resume'], log=[{'n': 'start', 'k': 'bot', 't': d['why']}])
        screen = self.tmux.screen(pane['name'])
        if 'Trust this folder?' in screen and TRUST_YES in screen: a.update(state='need', doing='Asking about the folder', ask={'id': 'trust-' + pane['name'], 'tool': None, 'text': 'Do you trust the files in this folder?', 'detail': folder, 'kind': 'trust'})
        elif re.search(r'❯ \d\.|\benter to ', screen, re.I) and time.time() * 1000 - pane['since'] > 2000: a.update(state='need', doing='Asking something', ask={'id': None, 'tool': None, 'text': 'It asks something before it starts. Answer it in its terminal.', 'detail': a['attach'], 'kind': 'terminal'})
        a['asks'] = [a['ask']] if a['ask'] else []; return a

    def find(self, agent_id, managed=True):
        self.agents(); found = self.known.get(agent_id)
        if not found: raise Refused(404, 'That agent has closed.')
        if managed and not found[0]['managed']: raise Refused(409, 'This agent was started with plain claude, so it is view only. Start agents with koi to control them.')
        return found

    def session(self, agent_id): return self.find(agent_id, managed=False)[1]
    def earlier(self, agent_id, at, sub=None):
        s = self.session(agent_id)
        if not s: raise Refused(404, 'That chat isn’t there any more.')
        return s.earlier(at, sub)

    def sub(self, agent_id, sub_id, managed=True):
        s = next((s for s in self.find(agent_id, managed)[0]['subs'] if s['id'] == sub_id), None)
        if not s: raise Refused(404, 'That sub-agent has left.')
        return s

    def last_step(self, sid):
        """What an agent did last, from its conversation. For one that isn't running any more."""
        found = next((self.home / 'projects').glob(f'*/{sid}.jsonl'), None); story = Story()
        for row in Tail(found).read() if found else (): story.feed(row)
        return story.latest()

    # ---- things the page can ask for
    def add_sub(self, agent_id, task, kind):
        if not isinstance(task, str) or not task.strip(): raise Refused(400, 'Say what the sub-agent should do.')
        if kind and not re.fullmatch(r'\w[\w :-]{0,60}', str(kind)): raise Refused(400, 'That isn’t a sub-agent type.')
        self.type(agent_id, ask_for_sub(task.strip(), kind))

    def send_sub(self, agent_id, sub_id, text, id=None):
        s = self.sub(agent_id, sub_id); id = self.mail_id(id)
        if known := self.known_mail(agent_id, id): return known
        if not isinstance(text, str) or not text.strip(): raise Refused(400, 'Write a message first.')
        if not s['canMsg']: raise Refused(409, 'This sub-agent can’t get messages any more. Start a new one.')
        with self.lock: self.desk(agent_id).mail.begin(id, text.strip(), sub=sub_id)
        with self.posting(agent_id, id): self.type(agent_id, pass_on(s, text.strip()), id=id)
        return {'queued': False, 'n': None, 'state': 'sent'}

    def stop_sub(self, agent_id, sub_id):
        s = self.sub(agent_id, sub_id)
        if s['state'] == 'rest': raise Refused(409, 'This sub-agent has already finished.')
        self.type(agent_id, stop_only(s))

    def remove_sub(self, agent_id, sub_id):
        """Takes a finished sub-agent off the page. Claude Code itself has nothing left to remove."""
        with self.lock:
            s = self.sub(agent_id, sub_id, managed=False)
            if s['state'] == 'work': raise Refused(409, f"{s['name']} is still working. Stop it before you remove it.")
            if s['state'] == 'need': raise Refused(409, f"{s['name']} has a question. Answer it before you remove it.")
            self.removed.pop(sub_id, None); self.removed[sub_id] = self.known[agent_id][1].began(sub_id)
            for old in list(self.removed)[:-500]: del self.removed[old]
            new = self.folder / 'removed.json.new'; new.write_text(json.dumps(self.removed)); new.replace(self.folder / 'removed.json')

    def stop(self, agent_id):
        with self.hand(agent_id):
            back = self.interrupt(agent_id); a, _ = self.find(agent_id)
            if any(x['state'] != 'rest' for x in a['subs']): self.tmux.key(agent_id, 'C-x', 'C-k')
            return back

    def remove(self, agent_id):
        with self.lock:
            a, _ = self.find(agent_id)
            if a['state'] in ('work', 'need'): raise Refused(409, f"{a['name']} is still working. Stop it before you remove it.")
            self.tmux.kill(agent_id); self.clear_drawer(agent_id); return a

    def finish(self, agent_id, done):
        """You decide when a project is done. The agent stays and still takes messages."""
        with self.lock: a = self.find(agent_id)[0]; self.tmux.finish(agent_id, done); self.tmux.settle(agent_id, done and a.get('result') and a['result']['n'])

    def answer_trust(self, name, yes):
        """Moves to the wanted line, looks again, and only then presses Enter."""
        want = TRUST_YES if yes else TRUST_NO; seen = lambda: [l.strip() for l in self.tmux.screen(name).splitlines() if TRUST_YES in l or TRUST_NO in l]
        with self.hand(name):
            for _ in range(4):
                if not (lines := seen()): raise Refused(409, 'That question was already answered.')
                if want in next((l for l in lines if l.startswith('❯')), ''):
                    self.tmux.key(name, 'Enter'); end = time.time() + 3
                    while seen() and time.time() < end: time.sleep(.1)  # whoever comes next must not find it still there
                    return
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
        if (at := copies.split(real)) and f'{at[0]}/{copies.PLACE}/{at[1]}' == str(real) and self.permitted(at[0]) and copies.known(real): return True  # an agent's own copy of a project that it may use
        return bool(parts) and not self.system.hidden(parts) or str(real) in self.allowed()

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
        out = [('Home', '~')] + [(n, f'~/{n}') for n in self.system.places if (self.user / n).is_dir()]; known = [p for _, p in out]
        return [{'name': n, 'label': p} for n, p in out + [(os.path.basename(p), p) for p in map(self.tidy, self.allowed()) if not p.startswith('~') and p not in known]]

    def look(self, at, name='', make=False, files=False):
        """What the New agent form should say about a folder, or about a new project folder called name inside it."""
        path = self.where(at); real = os.path.realpath(path); parent, last = os.path.split(path); out = {'state': 'missing', 'label': self.tidy(path), 'folders': [], 'target': None, 'why': ''}
        if real != str(self.user) and not self.permitted(real):
            if str(self.user).startswith(path): return {**out, 'folders': [{'name': '~', 'label': '~'}], 'why': 'Choose a folder inside your home.'}
            return {**out, 'state': 'blocked', 'why': 'The page can use folders inside your home, but not hidden ones. To use this one, type koi allow in it.'}
        use = lambda p: {**out, 'target': {'label': self.tidy(p), 'exists': os.path.isdir(p)}}
        closed = {'why': 'You don’t have access to create a folder here. Choose another place.'}
        if os.path.isdir(real):
            if not os.access(real, os.R_OK | os.X_OK): return {**out, 'state': 'blocked', 'why': 'You don’t have access to this folder. Choose another one.'}
            out['state'] = 'folder'; out['folders'], shown = self.inside(path)
            if files: out.update(files=shown, places=self.places(), folders=[{**f, 'items': self.count(os.path.join(path, f['name']))} for f in out['folders']])
            if not make: return use(path) if self.permitted(real) else {**out, 'why': 'Choose a folder inside your home, or create a new project folder here.'}
            name = name.strip() if isinstance(name, str) else ''; new = os.path.join(path, name)
            if not name: return {**out, 'why': 'Give the new project a name.'}
            if re.search(r'[/\x00-\x1f]', name) or name.startswith('.') or len(name.encode()) > 200: return {**out, 'why': 'A project name can’t start with a dot or contain a slash.'}
            if not os.path.exists(new) and not os.access(real, os.W_OK): return {**out, 'state': 'blocked', **closed}
            if name.casefold() == last.casefold() and not os.path.exists(new) and self.permitted(real): return use(path)
            if os.path.exists(new) and not os.path.isdir(new): return {**out, 'why': f'There is already a file called {name} there.'}
            return use(new) if self.permitted(os.path.realpath(new)) else {**out, 'why': 'The page can’t use that folder.'}
        if os.path.exists(real): return {**out, 'why': 'That is a file, not a folder.'}
        if not os.path.isdir(parent): return {**out, 'why': f'{self.tidy(parent)} doesn’t exist.'}
        near = [f for f in self.inside(parent)[0] if last.casefold() in f['name'].casefold()]; out['state'] = 'new'
        out['folders'] = sorted(near, key=lambda f: not f['name'].casefold().startswith(last.casefold())); return use(path) if os.access(parent, os.W_OK | os.X_OK) else {**out, **closed}

    def recent(self):
        """The folders agents were started in, newest first, in the same shape as look()."""
        found = [{'name': os.path.basename(p), 'label': self.tidy(p), 'at': int(os.stat(p).st_mtime * 1000), 'items': self.count(p)} for p in self.allowed()[:30]]
        return {'state': 'recent', 'label': 'Recent', 'folders': found, 'files': [], 'places': self.places(), 'target': None, 'why': ''}

    def crew(self, folder):
        """The agents Koi runs in this project. Not one that only plans, or that reads it for your rules."""
        return [a for a in self.agents() if a['managed'] and not self.projects.drafts.planner(a['id']) and not self.writer.works(a['id']) and os.path.realpath(a['folder']) == folder]

    def folders(self): return [{'path': p, 'label': self.tidy(p)} for p in self.allowed()]  # last used first

    def allow(self, folder):
        real = os.path.realpath(folder)
        if not os.path.isdir(real): raise Refused(400, 'That folder doesn’t exist.')
        real = copies.home(real)[0]
        with self.lock: (self.folder / 'folders').write_text('\n'.join([real] + [p for p in self.allowed() if p != real]) + '\n')
        return real

    def version(self):
        """Claude Code's version, or None when nothing says it."""
        v = re.search(r'/([0-9]+)\.([0-9]+)\.([0-9]+)$', os.path.realpath(shutil.which(self.claude[0]) or ''))  # Claude Code's own installer names the file after its version
        return v and tuple(map(int, v.groups()))

    def hooks(self, folder=None, copy=False):
        """Settings for koi agents only. Your own Claude settings stay as they are. copy: a copy of the project starts from your own last commit, not from the one on GitHub."""
        line = usage.setting(shlex.quote(command()), usage.own_line(self.home, folder)); more = hashlib.sha256(json.dumps(line).encode()).hexdigest()[:8] if len(line) > 2 else ''
        p = self.folder / f"hooks{'-copy' if copy else ''}{more and '-' + more}.json"; p.write_text(json.dumps({**({'worktree': {'baseRef': 'head'}} if copy else {}), 'permissions': {'allow': [self.documents.rule()]}, 'statusLine': line, 'hooks': {**alerts.hooks(command(), self.version()), 'PermissionRequest': [{'hooks': [{'type': 'command', 'command': f'{shlex.quote(command())} hook', 'timeout': 3600}]}], 'Stop': [{'hooks': [{'type': 'command', 'command': f'{shlex.quote(command())} hook', 'timeout': 5, 'async': True}]}]}})); return str(p)

    def can_copy(self, folder): return bool((not (v := self.version()) or v >= copies.LEAST) and copies.ready(os.path.realpath(folder)))

    def start(self, folder, task='', kind=None, create=False, model=None, mode='default', name=None, resume=None, sid=None, desk=None, copy=True, into=None, lock=None):  # mode None: whatever your own Claude settings say
        """desk: the only tools of a planning agent. It works in Koi's own empty folder, which nothing else can ask for.
        copy: a new agent works in its own copy of the project, if it can have one. into: the name of a copy that is there already.
        lock: the settings of an agent that may only read. It has no copy either."""
        copy = copy and not lock and kind != 'learn'  # you do the exercises yourself, so your teacher looks at your own folder
        path = self.where(str(folder)); real = os.path.realpath(path)
        if copy and not desk and (at := copies.known(real)): real = at[0]
        if not desk and not self.permitted(real): raise Refused(403, 'Koi can’t start agents in that folder. Use one inside your home, or run koi allow in it first.')
        if kind and kind not in KIND_NAMES: raise Refused(400, 'Koi doesn’t know that kind of project.')
        if model and not self.models_of.good(model): raise Refused(400, 'Koi doesn’t know that model.')
        if not model and not resume and not lock: model = self.models_of.usual(real)
        if mode and mode not in MODES: raise Refused(400, 'Koi doesn’t offer that permission mode.')
        if name and (not isinstance(name, str) or name.strip().startswith('-') or len(name) > 80 or not name.isprintable()): raise Refused(400, 'An agent’s name can have up to 80 characters, and can’t start with a dash.')
        name = ' '.join(name.split()) if name else ''; choices = [*(['--permission-mode', mode or 'default'] if mode is not None else []), *models.flags(model), *(['--name', name] if name else []), *(['--resume', resume] if resume else []), *(['--session-id', sid] if sid else []), *(['--tools', desk, '--strict-mcp-config'] if desk else []), *(['--restricted', '--disable-slash-commands'] if lock else [])]
        if not shutil.which(self.claude[0]): raise Refused(500, 'Koi can’t find Claude Code. Install it, then run the Koi installer again.')
        if new := not os.path.isdir(real):
            if not create or not os.path.isdir(os.path.dirname(real)): raise Refused(404, 'That folder doesn’t exist.')
            try: os.mkdir(real)
            except OSError as e: raise Refused(409, f'Koi couldn’t create that folder: {e.strerror}.')
        own = into or (copies.fresh(real, {*(self.tmux.names() or ()), *self.reviews.names(real)}) if copy and not (desk or resume or new) and self.can_copy(real) else ''); id = f'koi-{secrets.token_hex(3)}' if into or not own else own
        base = '' if own or desk or new else self.reviews.base(real, resume) or copies.head(real)
        argv = [*self.claude, *(['--worktree', own] if own else []), '--settings', lock or self.hooks(real, bool(own)), *choices, *(['--', task.strip()] if task and task.strip() else [])]
        try:
            with self.lock:  # nobody looks between the note and the start
                if own: copies.exclude(real); self.starts.put(id, folder=real, argv=argv, plain=[*self.claude, '--settings', self.hooks(real)], sid=resume or sid, resume=bool(resume), step='first')
                name = self.tmux.start(real, argv, kind or '', name, resume or sid or '', id, own, base)
                if resume: self.hand_on(resume, name)
        except Refused:
            if new: os.rmdir(real)
            self.starts.drop(id); raise
        desk or self.allow(real); return name


# ---------------------------------------------------------------- the API, on a private socket file
class Feed:
    """Watches the agents while a page is open, alerts are on or a task is being worked on, and tells every page what changed."""
    def __init__(self, koi, every): self.koi, self.every, self.pages, self.last, self.rest, self.lock = koi, every, [], {}, {}, threading.RLock(); self.alerts = alerts.Alerts(koi.folder, self.tell, self.notify, can=koi.system.can_notify); [threading.Thread(target=t, daemon=True).start() for t in (self.watch, self.alerts.run)]

    def join(self):
        page = queue.Queue(maxsize=500)
        with self.lock: page.put(('all', self.look())); self.pages.append(page)
        return page

    def leave(self, page):
        with self.lock: self.pages.remove(page)

    def look(self):
        """Tells the open pages what changed since the last look. The caller holds the lock."""
        agents = self.koi.agents(); self.koi.reviews.follow(agents); found = self.koi.projects.news(self.koi.rules.mark(agents)); now = {a['id']: json.dumps(a) for a in agents}
        news = [('agent', json.loads(t)) for i, t in now.items() if self.last.get(i) != t] + [('gone', i) for i in self.last if i not in now]; self.last = now
        rest = {k: json.dumps(v) for k, v in found.items()}; news += [(k[0], json.loads(t)) for k, t in rest.items() if self.rest.get(k) != t] + [self.koi.projects.left(*k) for k in self.rest if k not in rest]; self.rest = rest
        for page in self.pages:
            try:
                for n in news: page.put_nowait(n)
            except queue.Full:  # it fell behind, so it gets everything again
                with page.mutex: page.queue.clear()
                page.put_nowait(('all', agents))
        self.alerts.look(self.koi.known, self.koi.tells); return agents

    def tell(self, kind, data):
        with self.lock:
            for page in self.pages:
                try: page.put_nowait((kind, data))
                except queue.Full: pass  # it fell behind, and an alert it can't take goes to the computer

    def notify(self, title, text, agent, sound):
        saved = page_saved(self.koi.folder); return self.koi.system.notify(title, text, f"http://localhost:{saved['port']}/{f'#agent={agent}' if agent else ''}" if saved.get('on') else None, sound)

    def tick(self):
        with self.lock:
            with self.koi.lock: busy = self.koi.projects.waiting() or self.koi.starts.all
            if self.pages or self.alerts.on or busy: self.look(); self.koi.projects.go_on()  # tasks move on without a page too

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
        except Refused as e: self.reply(e.status, {**e.more, 'error': str(e)})
        except (BrokenPipeError, ConnectionResetError): pass
        except Exception as e: print('koi:', repr(e), file=sys.stderr); self.reply(500, {'error': 'Something went wrong in Koi’s helper.'})

    def do_GET(self): self.handle_one(self.get)
    def do_POST(self): self.handle_one(self.post)

    def get(self):
        koi, path = self.server.koi, self.path.split('?')[0].strip('/').split('/')
        if found := koi.reviews.get(path, urllib.parse.parse_qs(self.path.partition('?')[2], keep_blank_values=True, errors='surrogateescape')): return self.reply(*found) if len(found) == 2 else self.picture(*found[1:])
        if found := koi.finishing.get(path): return self.reply(*found)
        if path == ['folders']: return self.reply(200, koi.folders())
        if path == ['account']: return self.reply(200, koi.account())
        if path == ['model']: return self.reply(200, koi.models_of.shown())
        if path == ['usage']: return self.reply(200, koi.used())
        if path == ['alerts']: return self.reply(200, self.server.feed.alerts.settings())
        if path == ['events']: return self.events()
        if path == ['projects']: return self.reply(200, koi.projects.everything())
        if path == ['github']: return self.reply(200, koi.projects.github.state())
        if len(path) == 3 and path[0] == 'agents' and path[2] == 'terminal': return self.terminal(path[1])
        if len(path) == 4 and path[0] == 'agents' and path[2] == 'pictures':
            data, kind = koi.shown(path[1], path[3]); self.send_response(200); self.send_header('Content-Type', f"image/{'jpeg' if kind == 'jpg' else kind}"); self.send_header('Content-Length', str(len(data))); self.send_header('X-Content-Type-Options', 'nosniff'); self.end_headers(); return self.wfile.write(data)
        if len(path) == 3 and path[0] == 'agents' and path[2] == 'earlier': ask = dict(urllib.parse.parse_qsl(self.path.partition('?')[2])); return self.reply(200, koi.earlier(path[1], int(ask['at']) if re.fullmatch('[0-9]{1,15}', ask.get('at', '')) else None, ask.get('sub')))
        mine = len(path) == 3 and path[:2] == ['projects', 'docs']  # a document that you gave to a task
        if mine or len(path) == 4 and path[0] == 'agents' and path[2] == 'files':
            if mine:
                if not (real := koi.documents.path(path[2])): raise Refused(410, 'That document isn’t there any more.')
                kind = KINDS.get(real.suffix[1:].lower(), 'file')
            elif s := koi.session(path[1]): real, kind = open_file(s, path[3])
            else: raise Refused(404, 'That file isn’t in this agent’s list.')
            with open(real, 'rb') as f:
                self.send_response(200); self.send_header('X-Koi-Kind', kind); self.send_header('Content-Length', str(os.fstat(f.fileno()).st_size)); self.send_header('Content-Disposition', f"attachment; filename*=UTF-8''{urllib.parse.quote(real.name)}"); self.end_headers(); shutil.copyfileobj(f, self.wfile)
            return
        raise Refused(404, 'Koi doesn’t know that address.')

    def picture(self, kind, data): self.send_response(200); self.send_header('Content-Type', kind); self.send_header('Content-Length', str(len(data))); self.end_headers(); self.wfile.write(data)

    def terminal(self, name):
        """Carries one agent's own screen to the page. Only Koi's agents have one, and nothing in it leads to a normal shell."""
        koi, key, desks, rooms = self.server.koi, self.headers.get('Sec-WebSocket-Key') or '', self.server.desks, self.server.rooms; tmux, login = koi.tmux, name.startswith('login-'); there = lambda: not login and name in {p['name'] for p in tmux.panes().values()}
        if not login and not there(): raise Refused(404, 'That agent has no terminal here.')
        if self.headers.get('Upgrade', '').lower() != 'websocket' or not key: raise Refused(426, 'This address is for the terminal.')
        if login: koi.login_take(name)
        try:
            self.close_connection = True; self.connection.sendall(f'HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Accept: {terminal.accept(key)}\r\n\r\n'.encode()); line = terminal.Line(self.connection)
            if not desks.acquire(blocking=False): line.say('full'); return line.bye(1013)
            try: line.carry(koi.login_run if login else lambda cols, rows: tmux.visit(name, cols, rows), lambda: 'left' if there() else 'ended', lambda: rooms.come(name, line))
            finally: rooms.go(name, line); desks.release(); login or tmux.left(name)
        finally: login and koi.login_over()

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
        if size <= talk.PICTURE and len(path) == 3 and path[0] == 'agents' and path[2] == 'pictures': return self.reply(201, koi.add_picture(path[1], self.rfile.read(size)))
        if self.path.partition('?')[0] == '/projects/docs' and size <= documents.LARGEST: name = urllib.parse.parse_qs(self.path.partition('?')[2]).get('name', [''])[0]; d = koi.documents.add(name, self.rfile.read(size)); return self.reply(201, {**d, 'kind': KINDS.get(d['name'].rpartition('.')[2].lower(), 'file')})
        if size > 200000: self.close_connection = True; self.rfile.read(size); raise Refused(413, 'That message is too long.')
        try: body = json.loads(self.rfile.read(size) or b'{}')
        except ValueError: body = None
        if not isinstance(body, dict): raise Refused(400, 'Koi couldn’t read that request.')
        match path:
            case ['hook']: return self.hook(body)
            case ['told']: return self.told(body)  # the hook has left already
            case ['usage']: koi.usage.take(body) and self.server.feed.tell('usage', koi.used(False)); return self.reply(200)
            case ['alerts']: return self.reply(200, self.server.feed.alerts.settings(body))
            case ['alerts', 'test']: self.server.feed.alerts.test(); return self.reply(202)
            case ['alerts', i, 'claim']: return self.reply(200, {'yours': self.server.feed.alerts.claim(i)})
            case ['page']: return self.reply(200, self.server.site.switch(body.get('on') is True, body.get('port')))
            case ['folders']: return self.reply(200, koi.recent() if body.get('recent') is True else koi.look(body.get('at'), body.get('name'), body.get('make') is True, body.get('files') is True))
            case ['model']: return self.reply(200, koi.models_of.choose(body.get('project'), body.get('model')))
            case ['rules', 'read']: return self.reply(200, koi.rules.read(body.get('which'), body.get('project')))
            case ['rules', 'save']: return self.reply(200, koi.rules.save(body.get('which'), body.get('project'), body.get('text'), body.get('stamp')))
            case ['rules', 'undo']: return self.reply(200, koi.rules.undo(body.get('which'), body.get('project'), body.get('stamp')))
            case ['rules', 'projects']: return self.reply(200, koi.rules.projects())
            case ['rules', 'write', *rest]: return self.reply(200, {'draft': koi.writer.post(rest, body.get('project'))})
            case ['rules', 'old']: return self.reply(200, koi.rules.old(body.get('which'), body.get('project')))
            case ['rules', 'old', 'text']: return self.reply(200, koi.rules.old_text(body.get('which'), body.get('project'), body.get('id')))
            case ['account', 'login']: return self.reply(201, koi.login_open())
            case ['agents' | 'projects', *_] if found := koi.reviews.post(path, body) or koi.finishing.post(path, body): return self.reply(*found)
            case ['projects', *rest]:
                status, said = koi.projects.post(rest, body); [self.server.feed.alerts.closing(i) for i in said.get('removed', ())]; return self.reply(status, said)
            case ['github', 'login']: return self.reply(201, koi.projects.github.login())
            case ['agents', i, 'mode' | 'restart' | 'subs'] if koi.projects.drafts.planner(i): raise Refused(409, 'This agent only plans. It can’t do that.')
            case ['agents', i, 'mode' | 'model' | 'restart' | 'subs' | 'send', *_] if koi.writer.works(i): raise Refused(409, 'This agent only reads the project for your rules. It can’t do that.')
            case ['conversations']: return self.reply(200, koi.conversations(body.get('folder'), body.get('text')))
            case ['agents'] if body.get('resume'): return self.reply(201, {'id': koi.resume(body['resume'], body.get('mode'), body.get('model'))})
            case ['agents', i, 'continue']: return self.reply(201, {'id': koi.take_over(i)})
            case ['agents', i, 'complete']: return self.reply(200, koi.complete(i, body.get('kind'), body.get('text')))
            case ['agents']: return self.reply(201, {'id': koi.start(body.get('folder') or '', body.get('task') or '', body.get('kind'), body.get('create') is True, body.get('model'), body.get('mode') or 'default', body.get('name'), copy=body.get('copy') is not False)})
            case ['agents', i, 'send']: return self.reply(202, koi.send(i, body.get('text'), body.get('pictures'), body.get('now') is True, body.get('id')))
            case ['agents', i, 'sent']: return self.reply(200, {'states': koi.arrived(i, body.get('ids'))})
            case ['agents', i, 'sent', n, 'remove']: koi.forget_sent(i, n); return self.reply(200)
            case ['agents', i, 'answer']: koi.answer(i, body.get('ask'), body.get('yes') is True, body.get('answers'), body.get('always') is True, body.get('mode'), body.get('why') or ''); return self.reply(200)
            case ['agents', i, 'queue', 'go']: koi.queue_go(i); return self.reply(200)
            case ['agents', i, 'queue', n, 'remove']: koi.queue_remove(i, n); return self.reply(200)
            case ['agents', i, 'queue', n, 'edit']: koi.queue_edit(i, n, body.get('text')); return self.reply(200)
            case ['agents', i, 'limit', 'wake' | 'stay' | 'go' as what]: {'wake': koi.wake_up, 'stay': koi.stay_asleep, 'go': koi.go_on}[what](i); return self.reply(200)
            case ['agents', i, 'interrupt']: return self.reply(200, koi.interrupt(i))
            case ['agents', i, 'mode']: return self.reply(200, koi.choose_mode(i, body.get('mode')))
            case ['agents', i, 'model']: return self.reply(200, koi.choose_model(i, body.get('model'), body.get('sure') is True))
            case ['agents', i, 'done']: koi.finish(i, body.get('done') is True); return self.reply(200)
            case ['agents', i, 'stop']: return self.reply(200, koi.stop(i))
            case ['agents', i, 'restart']: koi.restarts.restart(i); return self.reply(200)
            case ['agents', i, 'remove']: koi.projects.remove_with(i, body.get('tasks')) if body.get('only') is True else koi.projects.let_go(koi.remove(i), body.get('tasks'), body.get('project')); self.server.feed.alerts.closing(i); return self.reply(200)
            case ['agents', i, 'subs']: koi.add_sub(i, body.get('task'), body.get('type')); return self.reply(202)
            case ['agents', i, 'subs', s, 'send']: return self.reply(202, koi.send_sub(i, s, body.get('text'), body.get('id')))
            case ['agents', i, 'subs', s, 'remove']: koi.remove_sub(i, s); return self.reply(200)
            case ['agents', i, 'subs', s, 'stop']: koi.stop_sub(i, s); return self.reply(202)
        raise Refused(404, 'Koi doesn’t know that address.')

    def told(self, said): self.server.feed.alerts.told(said) and self.server.feed.tick()

    def hook(self, payload):
        """Holds Claude Code's question open until the page answers, or the terminal does first."""
        self.server.koi.heard(payload)
        if payload.get('hook_event_name') not in (None, 'PermissionRequest'): self.reply(200); return (said := alerts.facts(payload)) and self.told(said)
        q = self.server.koi.asked(payload)
        if not q: return self.reply(200)
        try:
            while not q.event.wait(.25):
                if select.select([self.connection], [], [], 0)[0] and not self.connection.recv(1, socket.MSG_PEEK): return
            self.reply(200, q.decision)
        finally: self.server.koi.forget(q)


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer): daemon_threads = True


def page_saved(folder):
    """How the page was last started: {'mode': 'helper' or 'docker', 'port': 4747, 'on': true}. Empty before the first time."""
    try: d = json.loads((folder / 'page.json').read_text()); return d if isinstance(d, dict) and d.get('mode') in ('helper', 'docker') and a_port(d.get('port')) else {}
    except (OSError, ValueError): return {}


def page_save(folder, **how): new = folder / f'page.json.{os.getpid()}'; new.write_text(json.dumps(how)); new.replace(folder / 'page.json')
def a_port(n): return type(n) is int and 0 < n < 65536


def taken(port, *hosts):
    """Whether a program already answers there. A browser may try ::1 first for localhost, and Koi's address holds its key."""
    for host in hosts:
        try: socket.create_connection((host, port), 1).close(); return True
        except OSError: pass
    return False


def used(port): return f'Port {port} is used by another program. Choose another one, for example: KOI_PORT={port + 1 if port < 65535 else 4747} koi up'


class Site:
    """The page, served by the helper itself when it isn't in Docker."""
    def __init__(self, koi): self.folder, self.server, self.lock = koi.folder, None, threading.Lock()

    def switch(self, on, port):
        with self.lock:
            if not on:
                was = page_saved(self.folder); self.close()
                if was.get('mode') == 'helper': page_save(self.folder, **{**was, 'on': False})
                return {}
            if not a_port(port): raise Refused(400, 'That isn’t a port number.')
            if not self.server or self.server.server_port != port: self.open(port)
            page_save(self.folder, mode='helper', port=port, on=True); return {}

    def open(self, port):
        import page  # only the helper needs it
        if taken(port, '::1', '127.0.0.1'): raise Refused(409, used(port))
        web = os.environ.get('KOI_WEB') or Path(__file__).resolve().parent.parent / 'web/dist'
        try: new = page.serve(self.folder / 'run', web, port)
        except FileNotFoundError: raise Refused(500, 'Koi’s page files are missing. Install Koi again.') from None
        except PermissionError: raise Refused(409, f'This computer doesn’t let Koi use port {port}. Choose one above 1023, for example: KOI_PORT=4748 koi up') from None
        except OSError: raise Refused(409, used(port)) from None
        self.close(); self.server = new; threading.Thread(target=new.serve_forever, daemon=True).start()

    def close(self):
        if self.server: self.server.stop(); self.server = None

    def resume(self, every=3):
        """Opens the page again after a restart. If its port is busy for now, it keeps trying."""
        said = False
        while True:
            with self.lock:
                was = page_saved(self.folder)
                if self.server or was.get('mode') != 'helper' or not was.get('on'): return
                try: return self.open(was['port'])
                except Refused as e:
                    if not said: print('koi:', e, file=sys.stderr, flush=True); said = True
            time.sleep(every)


def serve(koi, every=1.0):
    run = koi.folder / 'run'; run.mkdir(exist_ok=True); run.chmod(0o700); key = run / 'key'; sock = run / 'koi.sock'
    if not key.exists() or not key.read_text().strip():
        with open(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write(secrets.token_urlsafe(32) + '\n')
    key.chmod(0o600); sock.unlink(missing_ok=True); server = Server(str(sock), Handler); sock.chmod(0o600); server.koi, server.feed, server.site, server.desks, server.rooms = koi, Feed(koi, every), Site(koi), threading.BoundedSemaphore(terminal.MOST), terminal.Rooms(); koi.starts.act = True; koi.projects.begin_here(); koi.writer.begin_here(server.feed.alerts.closing); koi.reviews.begin(server.feed.tell)
    return server


def work(koi):
    """The helper, until it is asked to stop."""
    server = serve(koi); threading.Thread(target=server.site.resume, daemon=True).start(); koi.start_pumping(); signal.signal(signal.SIGTERM, lambda *a: sys.exit(0))
    try: server.serve_forever()
    finally: koi.starts.act = False; reviewing.stop()  # a new helper may be there already


# ---------------------------------------------------------------- the koi command
USAGE = '''koi                 start an agent in this folder
koi ls              list running agents
koi attach <name>   go back to an agent (close the window to leave it running)
koi allow [folder]  let the page use a folder outside your home
koi up              start the page and show its address
koi up --docker     run the page in Docker (Linux), or go back with --no-docker
koi down            stop the page (agents keep running)
koi url             show the page's address again
koi doctor          show what is missing and how to fix it
koi update          get the newest Koi (agents keep running)
koi uninstall       remove Koi from this computer
'''
STATE_WORDS = {'work': 'working', 'need': 'needs you', 'rest': 'resting', 'unknown': 'starting'}
def state_words(a): return {'here': 'testing', 'github': 'testing on GitHub', 'both': 'testing, also on GitHub'}[a['testingOn']] if a['state'] != 'need' and a.get('testing') else STATE_WORDS[a['state']]


class SocketConnection(http.client.HTTPConnection):
    def __init__(self, path): super().__init__('koi'); self.path = str(path)
    def connect(self): self.sock = socket.socket(socket.AF_UNIX); self.sock.connect(self.path)


def hook(folder):
    """Claude Code runs this when it needs permission. No answer from here means its own question decides."""
    payload = sys.stdin.buffer.read(); until = 0
    while True:
        there = False
        try:
            c = SocketConnection(folder / 'run' / 'koi.sock'); c.connect(); there = True; c.request('POST', '/hook', payload); r = c.getresponse(); decision = json.loads(r.read())
            if r.status == 200 and decision: print(json.dumps({'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': decision}}))
            break
        except (OSError, ValueError, http.client.HTTPException):
            if there: until = time.time() + 60  # the helper is starting again, after an update for example: ask the new one
            if time.time() > until: break
            time.sleep(.3)
    return 0


def begin(koi, folder): koi.system.hold(); koi.allow(folder); return koi.start(folder, mode=None, copy=False)  # in a terminal you see the folder you are in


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
    def soon(seconds): return any(answering(koi) or time.sleep(.1) for _ in range(seconds * 10))
    if answering(koi): return True
    if koi.system.service_start() and soon(10): return True  # a second helper would take the socket from a slow first one
    with open(koi.folder / 'helper.log', 'ab') as log: subprocess.Popen([command(), 'helper'], stdin=subprocess.DEVNULL, stdout=log, stderr=log, start_new_session=True)
    return soon(3)


def page_ready(port, seconds=None):
    end = time.time() + (seconds or float(os.environ.get('KOI_WAIT') or 15))  # the tests wait less
    while time.time() < end:
        try: c = http.client.HTTPConnection('127.0.0.1', port, timeout=2); c.request('GET', '/'); c.getresponse(); return True
        except (OSError, http.client.HTTPException): time.sleep(.1)
    return False


def switch(koi, on, port=None):
    """Asks the helper to open or close its page. Returns what went wrong, or nothing."""
    try: c = SocketConnection(koi.folder / 'run' / 'koi.sock'); c.request('POST', '/page', json.dumps({'on': on, 'port': port})); r = c.getresponse(); said = json.loads(r.read())
    except (OSError, ValueError, http.client.HTTPException): return 'Koi’s helper stopped answering. Run koi up again.'
    return None if r.status == 200 else 'Koi’s helper is still an older version. Log out and in again, then run koi up.' if r.status == 404 else said.get('error')


class Box:
    """Koi's page container, if this computer has Docker."""
    def __init__(self): self.name = page_name(); self.d = docker() if shutil.which('docker') else None; r = self.sh('inspect', '-f', '{{index .Config.Labels "koi.page"}}', self.name); self.there = r.returncode == 0; self.ours = self.there and r.stdout.strip() == '1'
    def sh(self, *a): return subprocess.run([*self.d, *a], capture_output=True, text=True) if self.d else subprocess.CompletedProcess(a, 1, '', '')
    def port(self): m = re.search(r':(\d+)$', self.sh('port', self.name, '4747/tcp').stdout.strip()) if self.ours else None; return int(m[1]) if m else None


def up(koi, how=None):
    saved, box = page_saved(koi.folder), Box(); port = asked_port() or saved.get('port') or box.port() or 4747
    in_docker = how == '--docker' or not how and (saved.get('mode') == 'docker' or not saved and box.ours)  # a page that is in Docker stays there until you say so
    if in_docker and not koi.system.docker: return fail('Koi’s page runs in Docker on Linux only. Start it without: koi up --no-docker')
    if in_docker and not box.d: return fail('Docker isn’t installed. Start the page without it: koi up --no-docker')
    if in_docker and box.there and not box.ours: return fail(f'You already have a different container named {box.name}. Rename it, then run koi up again.')
    if not wake(koi): return fail(f"Koi’s helper didn’t start. See {koi.folder / 'helper.log'}")
    wrong = up_docker(koi, box, port, saved) if in_docker else up_helper(koi, box, port)
    if wrong: return fail(wrong)
    print('Koi is running. Open this in your browser:\n\n  ' + url(koi, port) + '\n')
    if not koi.system.hold(): print('Keep a terminal window open while your agents work. Koi can’t keep this system awake by itself. More: koi doctor\n')
    return 0


def up_helper(koi, box, port):
    if box.ours: box.sh('stop', box.name)  # it may hold the port. It goes away only once the new page works
    wrong = switch(koi, True, port) or (None if page_ready(port) else f"The page doesn’t answer. See {koi.folder / 'helper.log'}")
    if box.ours: box.sh('start', box.name) if wrong else box.sh('rm', '-f', box.name)
    return wrong


def up_docker(koi, box, port, saved):
    if taken(port, '::1'): return used(port)
    mine = saved.get('mode') == 'helper' and saved.get('on')
    if mine and (wrong := switch(koi, False)): return wrong
    if box.ours: box.sh('rm', '-f', box.name)
    security = box.sh('info', '-f', '{{.SecurityOptions}}').stdout
    if subprocess.run([*box.d, *container(koi, os.environ.get('KOI_IMAGE', 'shin31/koi'), port, 'selinux' in security, 'rootless' in security, box.name)], stdout=subprocess.DEVNULL).returncode:
        if mine: box.sh('rm', '-f', box.name); switch(koi, True, saved['port'])  # back to the page you had
        return 'The page didn’t start in Docker. The lines above say why.'
    page_save(koi.folder, mode='docker', port=port, on=True)
    return None if page_ready(port) else f'The page started but doesn’t answer. See why with: docker logs {box.name}'


def down(koi):
    box = Box(); saved = page_saved(koi.folder)
    if box.ours: box.sh('rm', '-f', box.name)
    if answering(koi):
        if saved.get('mode') == 'helper' and (wrong := switch(koi, False)): return fail(wrong)
    elif saved.get('mode') == 'helper': page_save(koi.folder, **{**saved, 'on': False})
    import setup
    if setup.running(koi) == []: koi.system.release()  # nothing needs this system to stay awake any more
    print('The page is stopped. Your agents keep running.'); return 0


def asked_port():
    text = os.environ.get('KOI_PORT') or ''
    if text and not (re.fullmatch('[0-9]{1,5}', text) and a_port(int(text))): raise Refused(400, 'KOI_PORT must be a number from 1 to 65535.')
    return int(text) if text else None


def url(koi, port): return f"http://localhost:{port}/?key={(koi.folder / 'run' / 'key').read_text().strip()}"
def fail(text): print(text, file=sys.stderr); return 1


def main(args):
    folder = Path(os.environ.get('KOI_STATE') or Path.home() / '.local/state/koi')
    if args == ['hook']: return hook(folder)
    if args == ['tell']: return alerts.tell(folder)
    koi = Koi(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude', folder)
    try:
        match args:
            case []: name = begin(koi, os.getcwd()); return attach(koi, name)
            case ['attach', name]: return attach(koi, name)
            case ['ls']:
                for a in koi.agents(): print(f"{a['id']:<22} {state_words(a):<10} {a['name']}  {a['folder']}{'' if a['managed'] else '  (view only)'}")
            case ['allow', *where] if len(where) < 2: print('Koi can now start agents in', koi.allow(where[0] if where else os.getcwd()))
            case ['up'] | ['up', '--docker' | '--no-docker']: return up(koi, *args[1:])
            case ['down']: return down(koi)
            case ['url']: print(url(koi, asked_port() or page_saved(folder).get('port') or Box().port() or 4747))
            case ['helper']: work(koi)
            case ['doctor']: import doctor; return doctor.run(koi, koi.system)
            case ['setup']: import setup; return setup.install(koi)  # the installer's last step
            case ['update']: import setup; return setup.update(koi)
            case ['uninstall'] | ['uninstall', '--yes']: import setup; return setup.uninstall(koi, args[1:] == ['--yes'])
            case ['version']: print(VERSION)
            case _: print(USAGE, end='', file=sys.stderr); return 2
    except Refused as e: return fail(str(e))
    except FileNotFoundError as e: return fail('Koi’s helper hasn’t run yet. Start it with: koi up' if str(folder) in str(e.filename) else f'{e.filename} isn’t installed.')
    return 0


def attach(koi, name):
    if koi.tmux.run('has-session', '-t', f'={name}').returncode: return fail(f'There is no agent called {name}. See them with: koi ls')
    os.execvpe('tmux', koi.tmux.command('attach-session', '-t', f'={name}'), clean_env())


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt: sys.exit(130)
    except system.Unsupported as e: sys.exit(str(e))
