#!/usr/bin/env python3
"""Real Claude Code agents (Haiku) ask for every kind of answer, and a real Chrome gives it with mouse and keys. Uses a little of your Claude usage.
Run:  tests/answers.py <a folder Claude Code already trusts> [a folder for pictures and recordings] [names of the parts to run]
It has its own page, port, agents and state folder, so it leaves your running Koi alone. KOI_ROOT=<another copy of Koi> checks that one."""
import os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from apart import forget, stay_apart
HERE = Path(__file__).resolve().parent.parent; ROOT = Path(os.environ.get('KOI_ROOT') or HERE).resolve(); KOI = str(ROOT / 'helper/koi.py'); PORT = int(os.environ.get('KOI_PORT') or 4757)
if len(sys.argv) < 2: sys.exit(__doc__)
work = Path(sys.argv[1]).resolve() / f'koi-answers-{os.getpid()}'; work.mkdir(); state = Path(tempfile.mkdtemp(prefix='koi-answers-'))
(state / 'bin').mkdir(); (state / 'bin/claude').write_text(f"#!/bin/sh\nexec '{shutil.which('claude')}' --model haiku --strict-mcp-config \"$@\"\n"); (state / 'bin/claude').chmod(0o755)
stay_apart(work)
env = {**os.environ, 'KOI_STATE': str(state), 'KOI_PORT': str(PORT), 'KOI_IMAGE': '', 'KOI_NAME': f'koi-answers-{os.getpid()}', 'KOI_SERVICE': f'koi-answers-{os.getpid()}', 'PATH': f"{state}/bin:{os.environ['PATH']}"}
def koi(*a): return subprocess.run([sys.executable, KOI, *a], cwd=work, env=env, capture_output=True, text=True)
h = subprocess.Popen([sys.executable, KOI, 'helper'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL); web = None; good = False
try:
    time.sleep(1); up = koi('up', '--no-docker'); up.returncode and sys.exit(up.stderr or up.stdout); key = (state / 'run/key').read_text().strip()
    web = subprocess.Popen(['node', str(HERE / 'tests/answers.mjs'), *sys.argv[3:]], env={**env, 'KOI_URL': f'http://localhost:{PORT}', 'KOI_KEY': key, 'KOI_WORK': str(work), 'KOI_SHOTS': str(Path(sys.argv[2]).resolve()) if len(sys.argv) > 2 else '', 'KOI_SOCK': str(state / 'tmux.sock')}); good = web.wait() == 0
finally:
    if web and web.poll() is None: web.terminate(); web.wait()
    koi('down'); subprocess.run(['tmux', '-S', str(state / 'tmux.sock'), 'kill-server'], capture_output=True); h.terminate(); h.wait(); shutil.rmtree(state, ignore_errors=True); shutil.rmtree(work, ignore_errors=True); forget(work)
print('ALL PASS' if good else 'FAILED'); sys.exit(not good)
