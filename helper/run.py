"""Runs the commands you typed for a project: its tests, a preview, a deploy. One of each kind per project, with every line as plain text."""
import collections, functools, http.server, json, os, re, secrets, signal, socket, socketserver, subprocess, sys, threading, time
from pathlib import Path
import repo, review, system
from repo import Refused

LINES, WIDE = 2000, 64 * 1024  # lines that are kept, bytes in one line
KINDS = ('test', 'preview', 'deploy')
TEST_LIMIT = 600
CODES = re.compile(r'\x1b(\[[0-?]*[ -/]*[@-~]|\][^\x07\x1b]*(\x07|\x1b\\)?|[@-Z\\-_])|[\x00-\x08\x0b-\x1f\x7f]')
_runs, _last, _lock = {}, collections.OrderedDict(), threading.Lock()


class Run:
    def __init__(self, project, kind, cmd, cwd, env, limit, line, over, hide):
        self.id, self.project, self.kind, self.cmd, self.cwd, self.lines, self.result = secrets.token_hex(6), project, kind, cmd, str(cwd), collections.deque(maxlen=LINES), None
        self.count, self.hearing = 0, threading.Lock(); self.port = self.url = self.why = None; self.tell, self.over, self.hide, self.asked, self.stopping, self.ended, self.began = line, over, hide, None, threading.Lock(), threading.Event(), time.monotonic()
        self.process = subprocess.Popen(['/bin/sh', '-c', cmd], cwd=self.cwd, env={**repo.outside(), **(env or {})}, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True)
        self.reader = threading.Thread(target=self.read, daemon=True); self.reader.start(); threading.Thread(target=self.wait, args=(limit,), daemon=True).start()

    def read(self):
        """Whole lines only, so that hide() never gets half a key. A line without an end isn't shown at all."""
        rest, skip = b'', False
        while new := self.process.stdout.read1(65536):
            *lines, rest = (rest + new).split(b'\n')
            for line in lines: self.hear(None if skip or len(line) > WIDE else line); skip = False
            if len(rest) > WIDE: rest, skip = b'', True
        if rest or skip: self.hear(None if skip else rest)
        self.process.stdout.close()

    def hear(self, data):
        if data is None: words = '(Koi left out a line that is too long to show)'
        else:
            words = CODES.sub(lambda m: '\r' if m[0] == '\r' else '', data.decode('utf-8', 'replace')).rstrip('\r').rsplit('\r', 1)[-1]  # a line that was drawn over and over is shown as it ended
            if self.hide:
                try: words = self.hide(words)
                except Exception: words = '(Koi couldn’t check this line for keys, so it isn’t shown)'
        with self.hearing: self.lines.append(words); self.count += 1
        self.call(self.tell, words)
    def call(self, who, *more):
        try: who and who(self, *more)
        except Exception: pass  # a page that is gone must not end the program

    def wait(self, limit):
        try: self.process.wait(limit)
        except subprocess.TimeoutExpired: self.stop('limit')
        code = self.process.wait()
        if self.kind != 'deploy' or self.asked: self.clear()  # what it started ends with it. A deploy may leave a server running on purpose
        self.reader.join(3); how = self.asked or 'exit'
        self.result = {'code': (code if code >= 0 else 128 - code) if how == 'exit' else None, 'ended': how, 'at': int(time.time() * 1000), 'seconds': round(time.monotonic() - self.began, 1)}
        with _lock: _runs.get((self.project, self.kind)) is self and _runs.pop((self.project, self.kind))
        self.ended.set(); self.call(self.over)

    def clear(self):
        try: os.killpg(self.process.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError): pass

    def stop(self, how='stopped', wait=5):
        """Asks the program and everything it started to stop, and makes them after five seconds."""
        with self.stopping:
            if self.process.poll() is not None: return
            self.asked = self.asked or how; family = system.here().children(self.process.pid)  # some leave the group
            for sig in (signal.SIGTERM, signal.SIGKILL):
                try: os.killpg(self.process.pid, sig)
                except (ProcessLookupError, PermissionError): pass
                for pid in family:
                    try: os.kill(pid, sig)
                    except (ProcessLookupError, PermissionError): pass
                end = time.monotonic() + wait
                while time.monotonic() < end and (self.process.poll() is None or not all(map(system.here().gone, family))): time.sleep(.05)
                if self.process.poll() is not None and all(map(system.here().gone, family)): return

    def after(self, n, most):
        """The lines after the first n, but at most so many of the last ones, and how many there were in all."""
        with self.hearing: return list(self.lines)[-min(self.count - n, most):] if self.count > n else [], self.count

    def view(self):
        lines, count = self.after(0, LINES); return {'id': self.id, 'kind': self.kind, 'cmd': self.cmd, 'cwd': self.cwd, 'lines': lines, 'count': count, 'result': self.result, 'url': self.url, 'why': self.why}


def start(project, kind, cmd, cwd, *, env=None, limit=None, line=None, end=None, hide=None):
    """Starts a command, or gives back the one of this kind that already runs. line(run, text) is called for every line, end(run) once at the end."""
    if kind not in KINDS: raise Refused(400, 'Koi doesn’t know this kind of command.')
    if not (cmd := checked(cmd)): raise Refused(409, 'There is no command yet. Type one first.')
    if not os.path.isdir(cwd): raise Refused(410, 'The folder for this command isn’t there any more.')
    with _lock:
        if running := _runs.get((project, kind)): return running
        try: run = _runs[project, kind] = Run(project, kind, cmd, cwd, env, limit, line, end, hide)
        except OSError as e: raise Refused(500, f'The command didn’t start: {e.strerror}.') from None
        _last[run.id] = run
        for id in [i for i, r in _last.items() if r.result][:-20]: del _last[id]
        return run


def find(id): return _last.get(id)
def running(project, kind): return _runs.get((project, kind))
def latest(project, kind): return running(project, kind) or next((r for r in reversed(list(_last.values())) if (r.project, r.kind) == (project, kind)), None)
def stop_all(cwd=None, wait=5):
    """Ends tests and previews when Koi stops, or everything in one folder before a copy is removed."""
    going = [r for r in list(_runs.values()) if (r.kind != 'deploy' if cwd is None else os.path.realpath(r.cwd) == os.path.realpath(cwd))]; threads = [threading.Thread(target=r.stop, args=('stopped', wait)) for r in going]; [t.start() for t in threads]; [t.join(12) for t in threads]


# ---------------------------------------------------------------- the commands
def checked(cmd):
    if not isinstance(cmd, str) or len(cmd) > 4000 or '\0' in cmd: raise Refused(400, 'That command is too long.' if isinstance(cmd, str) else 'Type a command.')
    return cmd.strip()


def save(project, kind, cmd):
    """Keeps the command in Koi's own file, or forgets it when it is empty."""
    if kind not in ('test', 'preview'): raise Refused(400, 'Koi doesn’t know this kind of command.')
    cmd = checked(cmd); project.change(lambda saved: saved.update({kind: {'cmd': cmd, 'last': None}}) if cmd else saved.pop(kind, None))
def command(project, kind): return (project.read().get(kind) or {}).get('cmd') or ''


def scripts(folder):
    """The names of a project's own scripts, to mention them. Koi never fills one in: it would be the project's word, not yours."""
    if repo.at(folder, 'package.json') != 'file': return []
    try:
        with open(Path(folder) / 'package.json', 'rb') as f: found = json.loads(f.read(1024 * 1024)).get('scripts')
        return [name for name in ('test', 'dev', 'start') if isinstance(found, dict) and name in found]
    except (OSError, ValueError, AttributeError): return []


# ---------------------------------------------------------------- tests
def add(*rules): return lambda text: (lambda all: sum(all) if all else None)([sum(int(g) for g in m.groups() if g) for rule in rules for m in re.finditer(rule, text, re.M)])
def ran(text):
    """unittest counts skipped tests as run."""
    found = re.findall(r'^Ran (\d+) tests? in', text, re.M); return max(0, sum(map(int, found)) - sum(map(int, re.findall(r'^(?:OK|FAILED) \(.*?skipped=(\d+)', text, re.M)))) if found else None
def summary(text):
    """pytest, and others that end with a list of numbers. Skipped ones don't count."""
    found = re.findall(r'^=*\s*((?:\d+ [a-z]+(?:, |\s+))+)in [\d.]+', text, re.M); return sum(int(n) for l in found for n, word in re.findall(r'(\d+) ([a-z]+)', l) if word in ('passed', 'failed', 'error', 'errors', 'xpassed', 'xfailed')) if found else None
def maven(text): found = re.findall(r'Tests run: (\d+), Failures: \d+, Errors: \d+, Skipped: (\d+)', text); return int(found[-1][0]) - int(found[-1][1]) if found else None
COUNTS = (maven, add(r'^(?:ℹ|#) (?:pass|fail) (\d+)'), ran, summary,  # node --test, unittest, pytest
          add(r'^\s*Tests:?\s+(?=\d+ (?:failed|passed|skipped|todo))(?:(\d+) failed)?[,| ]*(?:\d+ (?:skipped|todo)[,| ]*)*(?:(\d+) passed)?'),  # jest, vitest
          add(r'^test result: \w+\. (\d+) passed; (\d+) failed'), add(r'^\s*(\d+) (?:passing|failing)\b'), add(r'^(\d+) examples?, \d+ failures?'), add(r'^OK \((\d+) tests?', r'^Tests: (\d+), Assertions'), add(r'^\s*(\d+) (?:pass|fail)$'), add(r'(?:ok|FAILED) \| (\d+) passed.*? \| (\d+) failed'))
NONE = re.compile(r'^(no tests ran|NO TESTS RAN|No tests found|No test files found|collected 0 items|No tests executed!?|error: no test files)|\bno tests ran in\b|testing: warning: no tests to run|\[no test files\]', re.M | re.I)


def tests(result, lines):
    """What a test run means. Code 0 alone isn't enough: some programs say that all is well when they found no test at all."""
    text = '\n'.join(lines); found = next((n for count in COUNTS if (n := count(text)) is not None), None)
    if found is None and NONE.search(text) and not re.search(r'^ok\s+\S+\s+[\d.(]', text, re.M): found = 0  # Go also says it for each folder without tests
    if not result or result['ended'] == 'lost': return {'is': 'unsure', 'found': found}
    if result['ended'] != 'exit': return {'is': 'stopped', 'found': found}
    return {'is': 'failed' if result['code'] else 'unsure' if found == 0 else 'passed', 'found': found}


def test(project, agent, *, line=None, end=None, hide=None):
    """Runs your test command where this agent works. The result belongs to exactly the files as they were. When they change meanwhile, it proves nothing.
    end(run, last) gets what was saved."""
    cmd = command(project, 'test')
    if not cmd: raise Refused(409, 'There is no test command yet. Type one first.')
    if going := running(project.id, 'test'): return going
    before = review.state(project, agent)
    def over(run):
        try: after = review.state(project, agent)
        except Refused: after = None
        last = {'at': run.result['at'], 'state': before, 'agent': agent.key, 'code': run.result['code'], **tests(run.result, run.lines), 'moved': after != before}
        if last['moved'] and last['is'] == 'passed': last['is'] = 'unsure'
        def change(saved):
            if (saved.get('test') or {}).get('cmd') == cmd: saved['test']['last'] = last
        project.change(change); end and end(run, last)
    return start(project.id, 'test', cmd, agent.folder, limit=TEST_LIMIT, line=line, end=over, hide=hide)


def tested(project, state):
    """The last test result, if it belongs to exactly these files. Otherwise None."""
    last = (project.read().get('test') or {}).get('last'); return last if last and last['state'] == state else None


# ---------------------------------------------------------------- preview
def free_port():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]


def answers(host, port, wait=.5):
    try: socket.create_connection((host, port), wait).close(); return True
    except OSError: return False


def outside_addresses():
    """Where another computer would call this one. Asking for the way to an address sends nothing."""
    found = ['127.0.0.2']  # on Linux, only a program that is open to every address answers here, also without a network
    for kind, far in ((socket.AF_INET, '192.0.2.1'), (socket.AF_INET6, '2001:db8::1')):
        try:
            with socket.socket(kind, socket.SOCK_DGRAM) as s: s.connect((far, 9)); found.append(s.getsockname()[0])
        except OSError: pass
    return [a for a in found if a not in ('127.0.0.1', '::1')]
def is_open(port): return any(answers(a, port, .3) for a in outside_addresses())


OPEN = 'This program was open to other computers in your network, so Koi stopped it. Tell it to use only 127.0.0.1. For many programs you add: --host 127.0.0.1'
def preview(project, agent, *, line=None, end=None, ready=None, hide=None, patience=60, every=5):
    """Starts your preview command on a free port, or shows plain HTML pages when there is no command. ready(run) is called once it answers: then run.url is the address. run.why says what went wrong."""
    if going := running(project.id, 'preview'): return going
    cmd, port, plain = command(project, 'preview'), free_port(), False
    if not cmd:
        if repo.at(agent.folder, 'index.html') != 'file': raise Refused(409, 'There is no preview command yet. Type the one that starts your project.')
        cmd = f'exec {quote(sys.executable)} -I -c {quote(f"import sys; sys.path.insert(0, {str(Path(__file__).resolve().parent)!r}); import run; run.serve({port})")}'
    run = start(project.id, 'preview', cmd.replace('{port}', str(port)), agent.folder, env={'PORT': str(port), 'HOST': '127.0.0.1', 'BROWSER': 'none'}, line=line, end=end, hide=hide)
    if run.port: return run
    run.port = port; threading.Thread(target=watch, args=(run, ready, patience, every), daemon=True).start(); return run


def watch(run, ready, patience, every):
    """Waits for the preview to answer, and looks again and again whether it is open to the network. Koi can't stop a program from opening itself, only notice it."""
    end = time.monotonic() + patience
    while not run.ended.wait(.15 if not run.url else every):
        if not run.url:
            host = next((h for h in ('127.0.0.1', '::1') if answers(h, run.port)), None)
            if not host and time.monotonic() > end and not run.why: run.why = f'It hasn’t answered on port {run.port} yet. If your program uses a port of its own, write {{port}} in the command where the number goes.'; run.call(ready)
            if not host: continue
        if is_open(run.port): run.why, run.url = OPEN, None; run.stop(); return
        if not run.url: run.why = None; run.url = f"http://{'[::1]' if host == '::1' else host}:{run.port}"; run.call(ready)


def quote(words): return "'" + words.replace("'", "'\\''") + "'"


class Pages(http.server.SimpleHTTPRequestHandler):
    """Plain pages, without what is private: hidden folders, secret files, and links that lead out of the folder."""
    def send_head(self):
        real = os.path.realpath(self.translate_path(self.path)); root = os.path.realpath(self.directory); inside = os.path.relpath(real, root)
        if inside.startswith('..') or inside != '.' and (repo.secret(inside) or any(p.startswith('.') for p in inside.split(os.sep))): self.send_error(404); return None
        return super().send_head()
    def list_directory(self, path): self.send_error(404, 'There is no index.html here'); return None
    def end_headers(self): self.send_header('Cache-Control', 'no-store'); super().end_headers()


class Plain(http.server.ThreadingHTTPServer):
    def server_bind(self): socketserver.TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address[:2]  # without asking the network for this computer's name, which takes half a minute on some Macs


def serve(port): Plain(('127.0.0.1', port), functools.partial(Pages, directory=os.getcwd())).serve_forever()
