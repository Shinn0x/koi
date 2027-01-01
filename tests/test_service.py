import json, os, shutil, subprocess, sys, time, unittest
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'helper'))
import koi, system
from tests.fixtures import Home
from tests.test_control import FAKE
from tests.pace import SLOW
user_services = bool(shutil.which('systemd-run')) and subprocess.run(['systemd-run', '--user', '--scope', '-q', 'true'], capture_output=True).returncode == 0

@unittest.skipUnless(user_services, 'this computer has no user services')
class Service(unittest.TestCase):
    """tmux can tie its windows to the service it was started from. Agents must outlive the helper anyway."""
    def test_agents_keep_running_when_the_helper_service_stops(self):
        h = Home(); self.addCleanup(h.close); state = Path(h.tmp.name) / 'state'; stub = Path(h.tmp.name) / 'bin'; stub.mkdir(); (stub / 'claude').write_text(f"#!/bin/sh\nexec {' '.join(FAKE)} \"$@\"\n"); (stub / 'claude').chmod(0o755); unit = f'koi-test-{os.getpid()}'
        env = {'KOI_STATE': str(state), 'CLAUDE_CONFIG_DIR': str(h.home), 'PATH': f"{stub}:{os.environ['PATH']}"}; os.environ['CLAUDE_CONFIG_DIR'] = str(h.home); k = koi.Koi(h.home, state); k.allow(h.work); self.addCleanup(lambda: k.tmux.run('kill-server'))
        subprocess.run(['systemd-run', '--user', '-q', '--collect', f'--unit={unit}', '-p', 'KillMode=process', *(x for a, b in env.items() for x in ('-p', f'Environment={a}={b}')), str(ROOT / 'helper/koi.py'), 'helper'], check=True); self.addCleanup(lambda: subprocess.run(['systemctl', '--user', 'stop', unit], capture_output=True))
        def until(f):
            end = time.time() + 8 * SLOW
            while time.time() < end:
                if v := f(): return v
                time.sleep(.05)
            self.fail('waited too long')
        until(lambda: koi.answering(k)); c = koi.SocketConnection(state / 'run/koi.sock'); c.request('POST', '/agents', f'{{"folder": "{h.work}"}}'); self.assertEqual(c.getresponse().status, 201); c.close()
        alive = lambda: [a for a in k.agents() if a['state'] == 'rest']; until(alive); subprocess.run(['systemctl', '--user', 'stop', unit], check=True); time.sleep(.5); self.assertEqual(len(alive()), 1)

gui = sys.platform == 'darwin' and subprocess.run(['launchctl', 'print', f'gui/{os.getuid()}'], capture_output=True).returncode == 0

@unittest.skipUnless(gui, 'not a Mac with someone logged in at its screen')
class MacService(unittest.TestCase):
    """The same promise with the real launchd. The label and every folder are this test's own."""
    def until(self, f, seconds=20):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if v := f(): return v
            time.sleep(.1)
        log = self.state / 'helper.log'; self.fail('waited too long. The helper said: ' + (log.read_text() if log.exists() else 'nothing'))

    def test_agents_keep_running_when_the_launchd_helper_stops_and_starts(self):
        h = Home(); self.addCleanup(h.close); root = Path(h.tmp.name).resolve(); self.state = root / 'state'; stub = root / 'bin'; stub.mkdir()
        for name, line in (('claude', ' '.join(FAKE)), ('python3', f'"{sys.executable}"')): (stub / name).write_text(f'#!/bin/sh\nexec {line} "$@"\n'); (stub / name).chmod(0o755)
        env = {'KOI_STATE': str(self.state), 'CLAUDE_CONFIG_DIR': str(h.home), 'PATH': f"{stub}:{os.environ['PATH']}"}; mine = mock.patch.dict(os.environ, {**env, 'HOME': str(root / 'home'), 'KOI_SERVICE': f'koi.test.{os.getpid()}'}); mine.start(); self.addCleanup(mine.stop)
        s = system.here(); self.assertEqual(s.name, 'macos'); k = koi.Koi(h.home, self.state); k.allow(h.work); self.addCleanup(lambda: k.tmux.run('kill-server')); self.addCleanup(s.service_remove)
        self.assertTrue(s.service_install(ROOT / 'helper/koi.py', env)); r = subprocess.run(['plutil', '-lint', str(s.service_file)], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout)
        up = lambda: koi.answering(k); self.until(up); self.assertEqual(s.service_state(), 'running'); c = koi.SocketConnection(self.state / 'run/koi.sock'); c.request('POST', '/agents', json.dumps({'folder': str(h.work)})); r = c.getresponse(); self.assertEqual(r.status, 201, r.read()); c.close()
        alive = lambda: [a['id'] for a in k.agents() if a['state'] == 'rest']; first = self.until(alive); self.assertEqual(len(first), 1)
        s.service_stop(); self.assertEqual(s.service_state(), 'stopped'); self.until(lambda: not up()); time.sleep(1); self.assertEqual(alive(), first)
        self.assertTrue(s.service_start()); self.until(up); self.assertEqual(alive(), first); self.assertTrue(s.service_restart()); time.sleep(1); self.until(up); self.assertEqual(alive(), first)
        s.service_remove(); self.assertEqual(s.service_state(), 'none'); self.assertFalse(s.service_file.exists()); self.assertEqual(alive(), first)

if __name__ == '__main__': unittest.main()
