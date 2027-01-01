#!/usr/bin/env python3
"""Builds one tiny project from the idea to the archive, in a real browser, with real Haiku agents. Uses a little of your Claude usage.
Run:  tests/whole.py <an empty folder for the project> <a folder where the planner works> [a folder for pictures]
Claude Code asks once per folder if you trust it. The script waits until you answer, or use two folders that it already trusts.
It has its own page, port, agents and state folder, so it leaves your running Koi alone."""
import os, shutil, signal, subprocess, sys, tempfile, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from apart import forget, stay_apart
ROOT = Path(__file__).resolve().parent.parent; KOI = str(ROOT / 'helper/koi.py'); PORT = 4756; MINUTES = 15
if len(sys.argv) < 3: sys.exit(__doc__)
work, desk = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(); state = Path(tempfile.mkdtemp(prefix='koi-whole-')); pictures = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else None
if not work.is_dir() or any(work.iterdir()) or not desk.is_dir(): sys.exit('The first folder must be empty, and both must exist.')
(state / 'desk').symlink_to(desk)
(state / 'bin').mkdir(); (state / 'bin/claude').write_text(f"#!/bin/sh\nexec '{shutil.which('claude')}' --model haiku \"$@\"\n"); (state / 'bin/claude').chmod(0o755)
stay_apart(work, desk)
env = {**os.environ, 'KOI_STATE': str(state), 'KOI_PORT': str(PORT), 'KOI_IMAGE': '', 'KOI_NAME': f'koi-whole-{os.getpid()}', 'KOI_SERVICE': f'koi-whole-{os.getpid()}', 'PATH': f"{state}/bin:{os.environ['PATH']}"}
def koi(*a): return subprocess.run([sys.executable, KOI, *a], cwd=work, env=env, capture_output=True, text=True)
def helper(): return subprocess.Popen([sys.executable, KOI, 'helper'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def end_agents(): subprocess.run(['tmux', '-S', str(state / 'tmux.sock'), 'kill-server'], capture_output=True)
h = helper(); web = None; good = False
try:
    time.sleep(1); up = koi('up', '--no-docker'); up.returncode and sys.exit(up.stderr or up.stdout); key = (state / 'run/key').read_text().strip(); began = time.time()
    label = '~/' + str(work.parent.relative_to(Path.home())); web = subprocess.Popen(['node', str(ROOT / 'tests/whole.mjs')], env={**env, 'NODE_PATH': str(ROOT / 'web/node_modules'), 'KOI_URL': f'http://localhost:{PORT}', 'KOI_KEY': key, 'KOI_PLACE': label, 'KOI_FOLDER': work.name, 'KOI_SHOTS': str(pictures or ''), 'KOI_MINUTES': str(MINUTES)}, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    for line in web.stdout:
        if line.strip() != '@restart': print(line, end='', flush=True); continue
        h.send_signal(signal.SIGTERM); h.wait(); end_agents(); h = helper(); time.sleep(1.5); koi('up', '--no-docker'); web.stdin.write('up\n'); web.stdin.flush(); print('Koi and every agent were ended, and Koi was started again', flush=True)
    good = web.wait() == 0; print(f'{time.time() - began:.0f} seconds')
finally:
    if web and web.poll() is None: web.terminate(); web.wait()
    koi('down'); end_agents(); h.terminate(); h.wait(); shutil.rmtree(state, ignore_errors=True)
    print(f'What the agents made is in {work}')
print('ALL PASS' if good else 'FAILED'); sys.exit(not good)
