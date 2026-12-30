import os, shutil, subprocess, sys, time, unittest
from pathlib import Path
ROOT = Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'helper'))
import koi
from tests.fixtures import Home
from tests.test_control import FAKE
user_services = bool(shutil.which('systemd-run')) and subprocess.run(['systemd-run', '--user', '--scope', '-q', 'true'], capture_output=True).returncode == 0

@unittest.skipUnless(user_services, 'this computer has no user services')
class Service(unittest.TestCase):
    """tmux can tie its windows to the service it was started from. Agents must outlive the helper anyway."""
    def test_agents_keep_running_when_the_helper_service_stops(self):
        h = Home(); self.addCleanup(h.close); state = Path(h.tmp.name) / 'state'; stub = Path(h.tmp.name) / 'bin'; stub.mkdir(); (stub / 'claude').write_text(f"#!/bin/sh\nexec {' '.join(FAKE)} \"$@\"\n"); (stub / 'claude').chmod(0o755); unit = f'koi-test-{os.getpid()}'
        env = {'KOI_STATE': str(state), 'CLAUDE_CONFIG_DIR': str(h.home), 'PATH': f"{stub}:{os.environ['PATH']}"}; os.environ['CLAUDE_CONFIG_DIR'] = str(h.home); k = koi.Koi(h.home, state); k.allow(h.work); self.addCleanup(lambda: k.tmux.run('kill-server'))
        subprocess.run(['systemd-run', '--user', '-q', '--collect', f'--unit={unit}', '-p', 'KillMode=process', *(x for a, b in env.items() for x in ('-p', f'Environment={a}={b}')), str(ROOT / 'helper/koi.py'), 'helper'], check=True); self.addCleanup(lambda: subprocess.run(['systemctl', '--user', 'stop', unit], capture_output=True))
        def until(f):
            end = time.time() + 8
            while time.time() < end:
                if v := f(): return v
                time.sleep(.05)
            self.fail('waited too long')
        until(lambda: koi.answering(k)); c = koi.SocketConnection(state / 'run/koi.sock'); c.request('POST', '/agents', f'{{"folder": "{h.work}"}}'); self.assertEqual(c.getresponse().status, 201); c.close()
        alive = lambda: [a for a in k.agents() if a['state'] == 'rest']; until(alive); subprocess.run(['systemctl', '--user', 'stop', unit], check=True); time.sleep(.5); self.assertEqual(len(alive()), 1)

if __name__ == '__main__': unittest.main()
