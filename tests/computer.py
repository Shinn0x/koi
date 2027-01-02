"""A pretend computer for the installer tests: its own home, its own programs, and no way to reach the real Koi.
Only the programs named here are on its path, so systemctl, launchctl and docker are never the real ones."""
import functools, hashlib, http.server, io, os, random, re, shutil, signal, socket, subprocess, sys, tarfile, tempfile, threading, time, unittest
from pathlib import Path
from tests.pace import SLOW
ROOT = Path(__file__).resolve().parent.parent
PROGRAMS = 'sh env uname id cat kill grep sed mkdir mv rm rmdir mktemp tar gzip curl wget sha256sum shasum perl readlink dirname basename wc head sleep ps tmux python3 xcode-select'.split()
FAKE_CLAUDE = Path(__file__).with_name('fake_claude.py')

# Stands in for systemctl and launchctl. It starts and stops a helper only when the test made a "services" file.
SERVICES = r'''[ -e "$N/services" ] || exit 1
end() { [ ! -e "$N/pid" ] || kill "$(cat "$N/pid")" 2>/dev/null; rm -f "$N/pid"; sleep .2; }
begin() { [ ! -e "$N/pid" ] || return 0; "$HOME/.local/bin/koi" helper </dev/null >/dev/null 2>&1 & echo $! >"$N/pid"; }
case "$*" in
  *" restart "*|"kickstart -k "*) end; begin;;
  *" start "*|"kickstart "*) begin;;
  "bootstrap "*) : >"$N/loaded"; begin;;
  *" stop "*|*" disable "*|"bootout "*) end; rm -f "$N/loaded";;
  *" show "*) echo LoadState=loaded; [ ! -e "$N/pid" ] || echo ActiveState=active;;
  "print "*/*/*) [ -e "$N/loaded" ] || exit 1; echo "	state = running";;
esac'''
OLD_KOI = f'''#!/usr/bin/env python3
"""Koi: start Claude Code agents, and let the Koi page show and control them."""
import os, sys
os.execv(sys.executable, [sys.executable, {str(ROOT / 'helper/koi.py')!r}, *sys.argv[1:]])
'''


def free():
    """A port that nobody uses. Not one that the system hands out by itself: another test, or any connection, could get the same one a moment later."""
    while True:
        port = random.randrange(20000, 32000)
        with socket.socket() as s:
            try: s.bind(('127.0.0.1', port)); return port
            except OSError: pass


def packed(files):
    """A .tar.gz with these programs in it."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode='w:gz') as tar:
        for name, text in files.items(): i = tarfile.TarInfo(name); i.size = len(text.encode()); i.mode = 0o755; tar.addfile(i, io.BytesIO(text.encode()))
    return out.getvalue()


class Computer(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(prefix='koi-', dir='/tmp' if sys.platform == 'darwin' else None); self.addCleanup(t.cleanup); self.addCleanup(self.end); top = Path(t.name).resolve(); self.top = top
        self.home, self.programs, self.notes, self.src, self.site = (top / n for n in ("my home's", 'programs', 'notes', 'src', 'site'))
        for d in (self.home, self.programs, self.notes, self.site, self.src / 'web/dist', top / 'tmp'): d.mkdir(parents=True)
        for name in PROGRAMS:
            real = sys.executable if name == 'python3' else shutil.which(name)
            if real: (self.programs / name).symlink_to(real)
        self.stub('claude'); self.stub('systemctl', SERVICES); self.stub('launchctl', SERVICES)
        shutil.copytree(ROOT / 'helper', self.src / 'helper', ignore=shutil.ignore_patterns('__pycache__'))
        (self.src / 'web/dist/index.html').write_text('<title>Koi</title>'); (self.src / 'web/dist/main.js').write_text('1')
        self.env = {'HOME': str(self.home), 'PATH': str(self.programs), 'KOI_STATE': str(self.home / '.local/state/koi'), 'KOI_SERVICE': f'koi-test-{os.getpid()}', 'KOI_PORT': '1', 'KOI_NAME': f'koi-test-{os.getpid()}', 'KOI_WAIT': str(6 * SLOW), 'KOI_FILES': 'http://127.0.0.1:1', 'KOI_RELEASE': 'http://127.0.0.1:1', 'TMPDIR': str(top / 'tmp'), 'SHELL': '/bin/bash', 'LANG': 'C.UTF-8'}

    def end(self):
        """Stops what this test started, found by its own folder name."""
        subprocess.run(['tmux', '-S', str(self.state / 'tmux.sock'), 'kill-server'], capture_output=True)
        for line in subprocess.run(['ps', '-axo', 'pid=,command='], capture_output=True, text=True).stdout.splitlines():
            pid, _, what = line.strip().partition(' ')
            if str(self.top) in what:
                try: os.kill(int(pid), signal.SIGKILL)
                except OSError: pass

    # ---- places
    @property
    def koi(self): return self.home / '.local/bin/koi'
    @property
    def share(self): return self.home / '.local/share/koi'
    @property
    def state(self): return Path(self.env['KOI_STATE'])
    @property
    def current(self): return self.share / 'current'
    def versions(self): return sorted(p.name for p in self.share.iterdir() if re.fullmatch(r'\d[\w.]*-[0-9a-f]{8}', p.name))
    def tree(self): return {str(p.relative_to(self.home)): os.readlink(p) if p.is_symlink() else p.read_bytes() if p.is_file() else None for p in sorted(self.home.rglob('*')) if '__pycache__' not in p.parts}
    @property
    def service(self): return self.home / (f"Library/LaunchAgents/{self.env['KOI_SERVICE']}.plist" if sys.platform == 'darwin' else f".config/systemd/user/{self.env['KOI_SERVICE']}.service")
    def services(self): (self.notes / 'services').touch()
    def old_system(self): p = self.src / 'helper/system.py'; t = p.read_text(); self.assertIn('u = os.uname()', t); p.write_text(t.replace('u = os.uname()', "u = os.uname_result(('Linux', 'pc', '4.4.0-22621-Microsoft', 'v', 'x86_64'))"))  # WSL 1
    def calls(self, name): p = self.notes / f'{name}.calls'; return p.read_text() if p.exists() else ''

    # ---- things to do
    def stub(self, name, code='exit 0'):
        p = self.programs / name; p.unlink(missing_ok=True); p.write_text(f'#!/bin/sh\nN="{self.notes}"\necho "$*" >> "$N/{name}.calls"\n{code}\n'); p.chmod(0o755)
    def without(self, *names):
        for n in names: (self.programs / n).unlink(missing_ok=True)
    def version(self, number, change=None):
        p = self.src / 'helper/koi.py'; text = re.sub(r"^VERSION = .*", f"VERSION = '{number}'", p.read_text(), flags=re.M); p.write_text(change(text) if change else text)
    def pack(self, *args, **env): return subprocess.run([sys.executable, str(self.src / 'helper/pack.py'), *args], capture_output=True, text=True, env={**{k: v for k, v in os.environ.items() if k != 'KOI_IMAGE'}, **env})
    def installer(self, *args): r = self.pack(*args); self.assertEqual((r.returncode, r.stderr), (0, '')); return r.stdout
    def install(self, script=None, shell=('sh',), **env):
        shell = shell if shell != ('sh',) else tuple(os.environ.get('KOI_SH', 'sh').split()); first = shutil.which(shell[0]) or shell[0]
        return subprocess.run([first, *shell[1:]], input=script if script is not None else self.installer(), capture_output=True, text=True, env={**self.env, **env}, cwd=self.top, timeout=60)
    def run_koi(self, *args, **env): return subprocess.run([str(self.koi), *args], capture_output=True, text=True, stdin=subprocess.DEVNULL, env={**self.env, **env}, cwd=self.top, timeout=60)
    def fine(self, r): log = self.state / 'helper.log'; self.assertEqual((r.returncode, r.stderr), (0, ''), r.stdout + (log.read_text() if log.exists() else '')); return r
    def until(self, what, seconds=8):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if v := what(): return v
            time.sleep(.05)
        self.fail('waited too long')
    def serve(self):
        """A local server in place of GitHub."""
        class Quiet(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *a): pass
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), functools.partial(Quiet, directory=str(self.site))); threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown)
        self.env['KOI_FILES'] = f'http://127.0.0.1:{s.server_port}'; self.env['KOI_RELEASE'] = f'{self.env["KOI_FILES"]}/koi'
    def offer(self, path, data, real_sum):
        """Puts a stand-in program on the local server, and its checksum in this test's own copy of the installer."""
        p = self.site / path; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(data); sh = self.src / 'helper/install.sh'; text = sh.read_text(); self.assertIn(real_sum, text); sh.write_text(text.replace(real_sum, hashlib.sha256(data).hexdigest())); return p
    def agent(self):
        """A running agent that Koi started, with the stand-in for Claude Code."""
        claude = self.home / 'claude files'; claude.mkdir(exist_ok=True); (claude / 'sessions').mkdir(exist_ok=True); self.env['CLAUDE_CONFIG_DIR'] = str(claude); self.stub('claude', f'exec "{sys.executable}" "{FAKE_CLAUDE}" "$@"')
        work = self.home / 'a project'; work.mkdir(exist_ok=True); sys.path.insert(0, str(ROOT / 'helper')); import koi
        keep = {k: os.environ.get(k) for k in ('CLAUDE_CONFIG_DIR',)}; os.environ['CLAUDE_CONFIG_DIR'] = str(claude)
        try: k = koi.Koi(claude, self.state, claude=[str(self.programs / 'claude')]); k.allow(work); name = k.start(work); self.until(lambda: [a for a in k.agents() if a['id'] == name and a['state'] == 'rest'])
        finally: [os.environ.pop(a, None) if b is None else os.environ.__setitem__(a, b) for a, b in keep.items()]
        return k, name
