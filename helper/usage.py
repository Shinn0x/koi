"""How much of your Claude plan is used. The numbers come only from what Claude Code gives its status line (rate_limits), which is the official place.
koi statusline runs inside Koi's own agents: it takes the two numbers and then becomes your own status line, so that one looks and works as always."""
import json, math, os, socket, sys, time
from pathlib import Path

WINDOWS = {'five_hour': 'session', 'seven_day': 'week'}
LOOK = ('padding', 'refreshInterval', 'hideVimModeIndicator')  # how your own line is shown. Koi's line takes these over


# ---------------------------------------------------------------- inside an agent. Only light imports here: this runs after every answer
def number(v): return type(v) in (int, float) and math.isfinite(v) and v >= 0
def facts(p):
    """The numbers and nothing else, or None when there are none."""
    limits = p.get('rate_limits') if isinstance(p, dict) else None; out = {}
    for name in WINDOWS:
        w = limits.get(name) if isinstance(limits, dict) else None
        if isinstance(w, dict) and number(w.get('used_percentage')) and number(w.get('resets_at')): out[name] = [w['used_percentage'], w['resets_at']]
    cost = p.get('cost') if out else None; ms = cost.get('total_api_duration_ms') if isinstance(cost, dict) else None
    return {'session': str(p.get('session_id'))[:80], 'ms': ms if number(ms) else None, **out} if out else None


def own_line(home, folder):
    """Your own status line, found where Claude Code finds it: this computer's file for the project, the project's, yours. Only read, and only this one entry."""
    for p in (*((Path(folder) / '.claude' / n for n in ('settings.local.json', 'settings.json')) if folder else ()), Path(home) / 'settings.json'):
        try: line = json.loads(p.read_text())['statusLine']
        except (OSError, ValueError, KeyError, TypeError, RecursionError): continue
        if isinstance(line, dict) and line.get('type') == 'command' and isinstance(line.get('command'), str) and line['command'].strip(): return line
    return {}


def setting(command, line): return {'type': 'command', 'command': f'{command} statusline', **{k: line[k] for k in LOOK if k in line}}


def run():
    """Tells Koi the numbers, then becomes your own status line: the same input, folder, size, colours and exit code."""
    data = sys.stdin.buffer.read()
    try: p = json.loads(data)
    except (ValueError, RecursionError): p = None
    p = p if isinstance(p, dict) else {}
    if said := facts(p):
        body = json.dumps(said).encode()
        try:
            with socket.socket(socket.AF_UNIX) as s: s.settimeout(.3); s.connect(str(Path(os.environ.get('KOI_STATE') or Path.home() / '.local/state/koi') / 'run/koi.sock')); s.sendall(b'POST /usage HTTP/1.0\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))
        except OSError: pass  # Koi isn't running, and your own line doesn't care
    place = p.get('workspace') if isinstance(p.get('workspace'), dict) else {}; folder = place.get('project_dir') or p.get('cwd') or os.getcwd()
    command = own_line(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude', folder if isinstance(folder, str) else os.getcwd()).get('command', '')
    if not command or command.rstrip().endswith(('koi statusline', 'koi.py statusline')): return 0  # none, or Koi itself
    import signal, tempfile
    for n in ('SIGPIPE', 'SIGXFSZ'): signal.signal(getattr(signal, n), signal.SIG_DFL)  # Python turns these off, and your line would inherit that
    with tempfile.TemporaryFile() as f: f.write(data); f.flush(); f.seek(0); os.dup2(f.fileno(), 0); os.execv('/bin/sh', ['sh', '-c', command])


# ---------------------------------------------------------------- in the helper
class Usage:
    """The newest answer of any agent counts, for each window. A limit belongs to the account, so it doesn't matter which agent said it."""
    def __init__(self, folder, clock=time.time):
        self.file, self.clock = Path(folder) / 'usage.json', clock; self.now, self.seen = {}, {}
        try: d = json.loads(self.file.read_text())
        except (OSError, ValueError): d = {}
        if isinstance(d, dict):
            self.now = {k: d[k] for k in WINDOWS if isinstance(d.get(k), list) and len(d[k]) == 3 and all(map(number, d[k]))}
            self.seen = d['seen'] if isinstance(d.get('seen'), dict) else {}

    def take(self, said):
        """True when it is news. An agent draws its line again for many reasons, and then says its old numbers once more."""
        if not isinstance(said, dict): return False
        got = {k: said[k] for k in WINDOWS if isinstance(said.get(k), list) and len(said[k]) == 2 and all(map(number, said[k]))}; sid = str(said.get('session')); mark = said.get('ms') if number(said.get('ms')) else [got.get(k) for k in WINDOWS]
        if not got or self.seen.get(sid) == mark: return False
        self.seen.pop(sid, None); self.seen[sid] = mark; [self.seen.pop(old) for old in list(self.seen)[:-200]]; now = self.clock()
        self.now.update({k: [*v, now] for k, v in got.items() if v[1] > now}); new = self.file.with_name('usage.json.new')
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write(json.dumps({**self.now, 'seen': self.seen}))
        new.replace(self.file); return True

    def view(self):
        """Milliseconds, as the page counts. After a reset the number is unknown until the next answer, and not 0."""
        now = self.clock(); part = lambda w: {'percent': math.floor(w[0]) if w[1] > now else None, 'resets': int(w[1] * 1000)}
        fresh = [w[2] for w in self.now.values() if w[1] > now]; return {**{name: part(self.now[k]) if k in self.now else None for k, name in WINDOWS.items()}, 'at': int(min(fresh) * 1000) if fresh else None}

    def resets(self, name):
        """When this window starts again, in seconds, or None when nobody has said it."""
        w = next((self.now.get(k) for k, n in WINDOWS.items() if n == name), None); return w[1] if w and w[1] > self.clock() else None
