"""What an agent did, read from its transcript: tool calls and what came back. Nothing here is guessed. What isn't known is None."""
import os, re, shlex
import message as rows

LINK = re.compile(r'https?://[^\s<>"\'`)\]]+', re.I)
CONTEXT = re.compile(r'([\d.]+)([km]?)/([\d.]+)([km]?) tokens')
EFFORT = re.compile(r'(?:with|level to) (low|medium|high|xhigh|max)\b(?: effort)?', re.I)
SET_MODEL = re.compile(r'Set model to (.+?)(?= for this session only| and saved| \(|\s*<|\s*$)', re.M)
TESTS = (r'(python[\d.]*|uv run|poetry run|pipenv run)( -[a-zA-Z]+)* (-m )?(pytest|unittest)\b', r'pytest\b', r'tox\b', r'nox\b', r'(npm|pnpm|yarn|bun|deno)( run)? (-\S+ )*test(:\S+)?\b', r'npm t\b', r'node( \S+)* --test\b', r'(npx |pnpm exec |yarn |bunx )?(jest|vitest|mocha|ava|playwright test|cypress run)\b', r'go test\b', r'cargo (test|nextest)\b', r'(\./)?mvnw? .*\b(test|verify)\b', r'(\./)?gradlew? .*\btest\b', r'(bundle exec )?(rspec|rake test)\b', r'(vendor/bin/|\./vendor/bin/)?(phpunit|pest)\b', r'php artisan test\b', r'dotnet test\b', r'mix test\b', r'swift test\b', r'flutter test\b', r'ctest\b', r'make (test|check)\b')
TEST = re.compile(r'^(?:\w+=\S*\s+)*(?:timeout \S+ |time |nice )*(?:' + '|'.join(TESTS) + ')')
COLOUR = re.compile(r'\x1b\[[\d;]*m')
number = lambda n, unit: int(float(n) * {'': 1, 'k': 1000, 'm': 1000000}[unit])
name_of = lambda model: ' '.join([m[1].capitalize(), f"{m[2]}{'.' + m[3] if m[3] else ''}"]) if (m := re.match(r'claude-([a-z]+)-(\d+)(?:-(\d{1,2}))?(?!\d)', str(model))) else None


def parts(command):
    """A command line cut at && ; | and new lines, outside of quotes. None when it can't be read."""
    try: lex = shlex.shlex(re.sub(r'\s*\d?>&\d|&>+\s*\S+', '', command).replace('\n', ' ; '), posix=False, punctuation_chars=';&|'); lex.whitespace_split = True; lex.commenters = ''; words = list(lex)
    except ValueError: return None
    out = [['', []]]
    for w in words:
        if w and not w.strip(';&|'): out.append([w, []])
        else: out[-1][1].append(w)
    return [(before, ' '.join(ws)) for before, ws in out if ws or before == '&']


def test_part(command):
    """(the part that runs tests, whether the exit code is its own), or None when this isn't clearly a test run."""
    all = parts(command) or []; at = next((i for i in range(len(all) - 1, -1, -1) if TEST.match(all[i][1])), None)
    if at is None or re.search(r'\s(--collect-only|--co|--list|--listTests|--help|--version|-h)\b', all[at][1]): return None
    return all[at][1], at == len(all) - 1 and all[at][0] not in ('|', '||', '&')


def is_test(args):
    """Whether this command runs tests, by the command itself or by what Claude wrote about it: “Run all page tests”."""
    return bool(test_part(str(args.get('command') or '')) or re.match(r'(re-?)?run(s|ning)?\b[^.,;]*\btests?\b', str(args.get('description') or ''), re.I))


def add(pairs): pairs = list(pairs); return sum(int(a) for a in pairs) if pairs else None


def counts(said):
    """(passed, failed) as the test program itself wrote them. Each is None when it didn't say."""
    said = COLOUR.sub('', said); find = lambda pattern: re.findall(pattern, said, re.M)
    if done := find(r'^test result: \w+\. (\d+) passed; (\d+) failed'): return add(p for p, _ in done), add(f for _, f in done)  # Rust
    if ran := find(r'^Ran (\d+) tests? in '):  # Python's unittest
        end = find(r'^(OK|FAILED)(?: \(([^)]*)\))?\s*$')
        if len(end) < len(ran): return None, None
        bad = sum(int(n) for _, why in end for n in re.findall(r'(?:failures|errors|unexpected successes)=(\d+)', why)); left = sum(int(n) for _, why in end for n in re.findall(r'skipped=(\d+)', why)); return max(0, add(ran) - bad - left), bad
    if (ok := find(r'^(?:# |ℹ )pass (\d+)')) and (bad := find(r'^(?:# |ℹ )fail (\d+)')): return add(ok), add(bad)  # Node
    line = next(iter(find(r'^\s*Tests:?\s+(.*\d+ (?:passed|failed).*)$')[-1:]), None) or next(iter(find(r'^=*\s*((?:\d+ \w+,? ?)+) in [\d.:]+\s?m?s')[-1:]), None)  # Jest and Vitest, pytest
    if line and (ok := re.search(r'(\d+) passed', line), bad := re.search(r'(\d+) failed', line)) != (None, None): broke = re.search(r'(\d+) errors?', line); return int(ok[1]) if ok else 0, (int(bad[1]) if bad else 0) + (int(broke[1]) if broke else 0)
    if ok := find(r'^\s*(\d+) passing\b'): return add(ok), add(find(r'^\s*(\d+) failing\b')) or 0  # Mocha
    if done := find(r'^\s*(\d+) (passed|failed|flaky)\b'): return add(n for n, w in done if w != 'failed') or 0, add(n for n, w in done if w == 'failed') or 0  # Playwright
    if done := find(r'^(\d+) (?:examples?|tests?), (\d+) failures?'): return int(done[-1][0]) - int(done[-1][1]), int(done[-1][1])  # RSpec, Mix
    return None, None


def test_run(command, said, failed):
    """How a test run went, or None when nothing says it."""
    part = test_part(command)
    if not part: return None
    passed, bad = counts(said)
    if passed is None and bad is None:
        if not part[1] or re.search(r'command not found|No module named|Missing script|no tests? (ran|found|to run)|no test files|Unknown command', said, re.I): return None
        return {'passed': None, 'failed': None, 'ok': not failed, 'command': part[0][:300]}
    if not passed and not bad: return None  # it ran nothing
    return {'passed': passed, 'failed': bad, 'ok': not bad and not (failed and part[1]), 'command': part[0][:300]}


def question(text):
    """The question at the end of an answer, if it ends with one. Choices listed under it may follow."""
    lines = [l.strip() for l in re.sub(r'```.*?(```|$)', '\n', text, flags=re.S).split('\n') if l.strip()]
    while len(lines) > 1 and re.match(r'([-*•]|\d+[.)]|[A-Da-d][.)])\s', lines[-1]) and not lines[-1].rstrip('*_').endswith('?'): lines.pop()
    last = re.sub(r'^([-*•>]|\d+[.)]|#+)\s+', '', re.sub(r'(\*\*|__|`)', '', lines[-1])) if lines else ''
    if not last.rstrip('*_ )"”').endswith(('?', '？')): return None
    asked = []
    for sentence in reversed(re.split(r'(?<=[.!?？])\s+', last)):
        if not sentence.rstrip('*_ )"”').endswith(('?', '？')): break
        asked.insert(0, sentence)
    return ' '.join(asked)[:1000] or None


WAITS = re.compile(r"(please )?(just )?(let me know|tell me|say|reply|answer|write|pick|choose|it[’']s up to you|up to you|your call|i[’']ll wait|i will wait|i wait|i[’']m waiting)\b.{0,100}", re.I)  # a short sentence after a question, that only says so again
POLITE = re.compile(r"((is there|do you (want|need)|need|want) )?anything else( (that )?(i|we) (can|could|should) (help( you)?( with)?|do( for you)?))?( today| now)?\?|what([’']s| is) next\?|what (should|shall|can) (i|we) do next\?", re.I)  # a new task is an answer to these

def asks(text):
    """Whether an answer waits for yours, so that a new task would come in between."""
    for _ in range(3):
        if q := question(text): return not POLITE.fullmatch(re.split(r'(?<=[.!?？])\s+', q)[-1].strip('*_ )"”'))
        rest = text.rstrip(); cut = max([m.end() for m in re.finditer(r'[.!?？:][*_)"”]*\s+|\n', rest)], default=0)
        if not cut or not WAITS.fullmatch(rest[cut:].strip('*_> ')): return False
        text = rest[:cut]
    return False


class Facts:
    """Reads the same rows as the chat. A turn begins with a message from the user and ends with an answer that needs nothing more."""
    def __init__(self, folder, home): self.folder, self.home, self.model, self.effort, self.mode, self.used, self.size, self.calls = os.path.realpath(folder), os.path.realpath(home), None, None, None, None, None, {}; self.before, self.whole = None, False; self.begin()

    def begin(self): self.files, self.tests, self.end, self.links = {}, None, None, []

    def feed(self, row, sub=False):
        kind, message = row.get('type'), row.get('message') if isinstance(row.get('message'), dict) else {}; content = message.get('content')
        if kind == 'permission-mode' and isinstance(row.get('permissionMode'), str): self.mode = {'manual': 'default'}.get(row['permissionMode'], row['permissionMode'])
        elif kind == 'system': self.used = None if row.get('subtype') == 'compact_boundary' else self.used; self.local(row.get('content'))
        elif kind == 'user': self.heard(row, content, sub)
        elif kind == 'assistant' and isinstance(content, list): self.said(row, message, content, sub)

    def local(self, text):
        """What Claude Code's own commands wrote."""
        if not isinstance(text, str) or '<local-command-stdout>' not in text: return
        text = COLOUR.sub('', text)
        plain = text.replace('`', '')
        if m := SET_MODEL.search(plain): self.model, self.size = m[1].strip(), None
        if (e := EFFORT.search(plain)) and (m or 'ffort' in plain): self.effort = e[1].lower()
        if (m := CONTEXT.search(text)) and 'Context' in text: self.used, self.size = number(m[1], m[2]), number(m[3], m[4])

    def heard(self, row, content, sub):
        if isinstance(content, str) and not sub: self.local(content)
        blocks = content if isinstance(content, list) else []
        for b in blocks:
            if isinstance(b, dict) and b.get('type') == 'tool_result' and (call := self.calls.pop(b.get('tool_use_id'), None)): self.came_back(call, b, row.get('toolUseResult'))
        said = None if sub else rows.read(row)
        if not said or said['command'] and not row.get('origin'): return  # a command without an origin is one of Claude Code's own, like /compact
        if said['text'].startswith('[Request interrupted'): self.end = None; return
        if not self.end and self.whole: self.links = []; return  # it was stopped before it had a result, so its work counts for the next one
        if self.end: self.before = self.result()
        self.whole = True; self.begin()

    def said(self, row, message, content, sub):
        if not sub and row.get('isApiErrorMessage') is not True:
            self.model = name_of(message.get('model')) or self.model; self.effort = row['effort'] if isinstance(row.get('effort'), str) and re.fullmatch('[a-z]{2,10}', row['effort']) else None; use = message.get('usage')
            if isinstance(use, dict): self.used = sum(v for k in ('input_tokens', 'cache_read_input_tokens', 'cache_creation_input_tokens', 'output_tokens') if isinstance(v := use.get(k), int)) or self.used
        for b in content:
            if not isinstance(b, dict): continue
            if b.get('type') == 'tool_use': self.calls[b.get('id')] = str(b.get('name')), b.get('input') if isinstance(b.get('input'), dict) else {}; len(self.calls) > 500 and self.calls.pop(next(iter(self.calls)))
        if sub: return
        text = '\n'.join(str(b.get('text') or '') for b in content if isinstance(b, dict) and b.get('type') == 'text').strip()
        if message.get('stop_reason') != 'end_turn' or row.get('isApiErrorMessage') is True: self.end = None
        elif text: self.end = {'n': str(row.get('uuid') or '')[:13] + '.1', 'text': text}  # the same name as its line in the chat

    def came_back(self, call, block, data):
        name, args = call; bad = block.get('is_error') is True
        if name == 'Bash':
            said = '\n'.join(str(data.get(k) or '') for k in ('stdout', 'stderr')) if isinstance(data, dict) else ''; content = block.get('content'); said = said.strip() or (content if isinstance(content, str) else '\n'.join(str(b.get('text', '')) for b in content if isinstance(b, dict)) if isinstance(content, list) else '')
            if isinstance(data, dict) and (data.get('interrupted') or data.get('backgroundTaskId')): return
            if run := test_run(str(args.get('command') or ''), said, bad): self.tests = run
        elif name in ('Edit', 'MultiEdit', 'Write', 'NotebookEdit') and not bad and isinstance(data, dict): self.changed(name, args, data)

    def changed(self, name, args, data):
        path = str(data.get('filePath') or data.get('notebook_path') or args.get('file_path') or args.get('notebook_path') or '')
        if not path or os.path.realpath(path).startswith(self.home + os.sep): return  # its own plans and notes aren't your files
        patch = data.get('structuredPatch'); lines = [l for h in patch if isinstance(h, dict) for l in h.get('lines') or () if isinstance(l, str)] if isinstance(patch, list) else []
        plus, minus = sum(l.startswith('+') for l in lines), sum(l.startswith('-') for l in lines)
        if data.get('type') == 'create': plus, minus = len(str(data.get('content') or args.get('content') or '').splitlines()), 0
        real = os.path.realpath(path); short = os.path.relpath(real, self.folder) if real.startswith(self.folder + os.sep) else path; known = name != 'NotebookEdit'
        f = self.files.setdefault(short, {'name': short, 'added': 0, 'removed': 0})
        if known and f['added'] is not None: f['added'] += plus; f['removed'] += minus
        else: f['added'] = f['removed'] = None  # a notebook doesn't say how many lines changed

    def result(self):
        """The result of this turn, or None while it goes on, after you stopped it, or after an error."""
        if not self.end: return None
        text = self.end['text']; links = list(dict.fromkeys(l.rstrip('.,;:!?*_') for l in LINK.findall(text)))[:20]; files = [dict(f) for f in self.files.values()]; was = self.before
        since = {'n': was['n'], 'files': [f['name'] for f in files if f['name'] not in {x['name'] for x in was['files']}], 'again': [f['name'] for f in files if f['name'] in {x['name'] for x in was['files']}], 'links': [l for l in links if l not in was['links']], 'tests': was['tests']} if was else None
        return {'n': self.end['n'], 'text': text[:24000], 'files': files[:200], 'tests': self.tests, 'links': links, 'needs': question(text), 'asks': asks(text), 'since': since, 'whole': self.whole}

    def context(self, window=None):
        """How full the conversation is. size: None until Claude Code said how much fits."""
        if self.used is None: return None
        size = self.size or (min(window, 400000) if window else None)  # models with a million tokens tidy up near 400,000, unless /context says something else
        return {'used': self.used, 'size': size, 'percent': min(100, round(100 * self.used / size)) if size else None, 'sure': bool(self.size)}
