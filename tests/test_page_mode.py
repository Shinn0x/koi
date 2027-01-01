import contextlib, http.client, io, json, os, socket, subprocess, sys, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'helper'))
import koi
from tests.fixtures import Home
from tests.pace import SLOW
KOI = str(ROOT / 'helper/koi.py')

def free():
    with socket.socket() as s: s.bind(('127.0.0.1', 0)); return s.getsockname()[1]

class PageMode(unittest.TestCase):
    """The page with and without Docker. Docker and the service manager are stand-ins that write down what they were asked."""
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); root = Path(self.h.tmp.name); self.state, self.web, self.bin, self.calls = root / 'state', root / 'web', root / 'bin', root / 'calls'; self.web.mkdir(); self.bin.mkdir(); (self.web / 'index.html').write_text('<h1>Koi</h1>'); self.port = free()
        self.env = {'KOI_STATE': str(self.state), 'KOI_WEB': str(self.web), 'KOI_NAME': 'koi-test', 'KOI_SERVICE': 'koi-test-none', 'KOI_WAIT': '.5', 'CLAUDE_CONFIG_DIR': str(self.h.home), 'HOME': str(root), 'PATH': f'{self.bin}:/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin'}
        for n in ('systemctl', 'launchctl'): self.stub(n, 'exit 1')
        self.stub('docker', 'exit 1'); self.helper = None; self.addCleanup(self.stop_helper)
    def stub(self, name, code): p = self.bin / name; p.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.calls}"\n{code}\n'); p.chmod(0o755)
    def container(self, label='1'):
        """A Docker with a page container that is there until it is removed."""
        there = self.h.home / 'container'; there.touch(); self.stub('docker', f'case "$*" in "context inspect"*) echo unix:///x;; "inspect "*|*" inspect "*) [ -e "{there}" ] || exit 1; echo {label};; "rm "*) rm -f "{there}";; "run "*) touch "{there}"; exit ${{DOCKER_RUN:-0}};; esac'); return there
    def start_helper(self):
        self.helper = subprocess.Popen([sys.executable, KOI, 'helper'], env=self.env, stderr=subprocess.PIPE, stdin=subprocess.DEVNULL); k = koi.Koi(self.h.home, self.state); self.until(lambda: koi.answering(k))
    def stop_helper(self):
        if self.helper: self.helper.kill(); self.helper.wait(); self.helper.stderr.close(); self.helper = None
    def until(self, f, seconds=8):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if v := f(): return v
            time.sleep(.03)
        self.fail('waited too long')
    def run_koi(self, *args, port=True, **env): return subprocess.run([sys.executable, KOI, *args], env={**self.env, **({'KOI_PORT': str(self.port)} if port else {}), **env}, capture_output=True, text=True, timeout=20)
    def look(self, path='/', port=None, key=True):
        c = http.client.HTTPConnection('127.0.0.1', port or self.port, timeout=3); k = (self.state / 'run/key').read_text().strip()
        try: c.request('GET', path, headers={'Host': 'localhost:1', 'Cookie': f'koi_1={k}'} if key else {'Host': 'localhost:1'}); r = c.getresponse(); return r.status, r.read().decode()
        except OSError: return None, ''
        finally: c.close()
    def saved(self): return json.loads((self.state / 'page.json').read_text())
    def said(self): return self.calls.read_text() if self.calls.exists() else ''

    def test_up_serves_the_page_without_docker(self):
        (self.bin / 'docker').unlink(); self.start_helper(); r = self.run_koi('up'); self.assertEqual((r.returncode, r.stderr), (0, '')); self.assertIn(f'http://localhost:{self.port}/?key=', r.stdout); self.assertEqual(self.look(), (200, '<h1>Koi</h1>')); self.assertEqual(self.look(key=False)[0], 401); self.assertEqual(self.look('/api/folders'), (200, '[]'))
    def test_up_again_changes_nothing(self): self.start_helper(); a, b = self.run_koi('up'), self.run_koi('up'); self.assertEqual((a.returncode, b.returncode, a.stdout), (0, 0, b.stdout)); self.assertEqual(self.look()[0], 200)
    def test_the_page_comes_back_when_the_helper_restarts(self): self.start_helper(); self.run_koi('up'); self.stop_helper(); self.assertIsNone(self.look()[0]); self.start_helper(); self.until(lambda: self.look()[0] == 200)
    def test_the_port_is_remembered(self): self.start_helper(); r = self.run_koi('up'); self.assertEqual(self.run_koi('url', port=False).stdout.strip(), r.stdout.split()[-1]); self.assertEqual(self.run_koi('up', port=False).stdout, r.stdout)
    def test_moving_to_another_port_closes_the_old_one(self): self.start_helper(); self.run_koi('up'); new = free(); self.assertEqual(self.run_koi('up', KOI_PORT=str(new)).returncode, 0); self.assertEqual((self.look(port=new)[0], self.look()[0]), (200, None))
    def test_down_stops_the_page_and_its_live_updates_but_not_the_helper(self):
        self.start_helper(); self.run_koi('up'); s = socket.create_connection(('127.0.0.1', self.port), timeout=5); self.addCleanup(s.close); s.sendall(f'GET /api/events HTTP/1.1\r\nHost: localhost:1\r\nCookie: koi_1={(self.state / "run/key").read_text().strip()}\r\n\r\n'.encode()); self.assertIn(b'200', s.recv(4096))
        r = self.run_koi('down'); self.assertEqual(r.returncode, 0); self.assertIn('agents keep running', r.stdout); self.assertIsNone(self.look()[0])
        while s.recv(65536): pass
        self.assertTrue(koi.answering(koi.Koi(self.h.home, self.state))); self.stop_helper(); self.start_helper(); time.sleep(.3); self.assertIsNone(self.look()[0])
    def test_down_without_docker_or_helper(self): (self.bin / 'docker').unlink(); r = self.run_koi('down'); self.assertEqual((r.returncode, r.stderr), (0, ''))
    def test_a_used_port_is_explained(self):
        self.start_helper(); s = socket.socket(); self.addCleanup(s.close); s.bind(('127.0.0.1', self.port)); s.listen(); r = self.run_koi('up'); self.assertEqual((r.returncode, r.stdout), (1, '')); self.assertIn(str(self.port), r.stderr); self.assertIn('KOI_PORT=', r.stderr); self.assertFalse((self.state / 'page.json').exists())
    def test_a_used_port_keeps_the_page_you_had(self):
        self.start_helper(); self.run_koi('up'); s = socket.socket(); self.addCleanup(s.close); s.bind(('127.0.0.1', 0)); s.listen(); self.assertEqual(self.run_koi('up', KOI_PORT=str(s.getsockname()[1])).returncode, 1); self.assertEqual(self.look()[0], 200); self.assertEqual(self.saved()['port'], self.port)
    @unittest.skipUnless(sys.platform == 'linux', 'only Linux answers on all of 127.x by itself')
    def test_only_this_computer(self):
        self.start_helper(); self.run_koi('up'); s = socket.socket(); self.addCleanup(s.close); s.settimeout(1); self.assertRaises(OSError, s.connect, ('127.0.0.2', self.port))
    def test_page_switch_is_not_reachable_from_the_page(self):
        self.start_helper(); self.run_koi('up'); c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=3); self.addCleanup(c.close); c.request('POST', '/api/page', '{"on": false}', {'Host': f'localhost:{self.port}', 'Origin': f'http://localhost:{self.port}', 'Cookie': f'koi_1={(self.state / "run/key").read_text().strip()}'}); self.assertEqual(c.getresponse().status, 404); self.assertEqual(self.look()[0], 200)
    def test_bad_ports_are_refused(self):
        self.start_helper()
        for p in ('0', '70000', 'x', '-1'): r = self.run_koi('up', KOI_PORT=p); self.assertEqual(r.returncode, 1, p); self.assertIn('KOI_PORT', r.stderr); self.assertNotIn('Traceback', r.stderr)

    # ---- with Docker
    @unittest.skipUnless(sys.platform == 'linux', 'Docker mode is for Linux')
    def test_a_docker_page_stays_in_docker(self):
        there = self.container(); self.start_helper(); koi_up = self.run_koi('up'); self.assertIn('docker run', self.said().replace('docker --context default', 'docker')); self.assertTrue(there.exists()); self.assertEqual(self.saved()['mode'], 'docker'); self.assertEqual(koi_up.returncode, 1); self.assertIn('docker logs koi-test', koi_up.stderr)  # the stand-in page never answers
    def test_moving_to_the_helper_keeps_address_and_key(self):
        there = self.container(); self.start_helper(); key = (self.state / 'run/key').read_text(); r = self.run_koi('up', '--no-docker'); self.assertEqual((r.returncode, r.stderr), (0, '')); self.assertFalse(there.exists()); self.assertEqual((self.look()[0], (self.state / 'run/key').read_text(), self.saved()['mode']), (200, key, 'helper')); self.run_koi('up'); self.assertNotIn('docker run', self.said())
    def test_the_docker_page_comes_back_when_the_helper_cannot_serve(self):
        self.container(); self.start_helper(); s = socket.socket(); self.addCleanup(s.close); s.bind(('127.0.0.1', self.port)); s.listen(); self.assertEqual(self.run_koi('up', '--no-docker').returncode, 1); said = self.said(); self.assertLess(said.index('stop koi-test'), said.index('start koi-test')); self.assertNotIn(' rm ', said)
    @unittest.skipUnless(sys.platform == 'linux', 'Docker mode is for Linux')
    def test_up_with_docker_closes_the_helpers_page(self): self.start_helper(); self.run_koi('up'); self.container().unlink(); self.run_koi('up', '--docker'); self.assertIsNone(self.look()[0]); self.assertEqual(self.saved()['mode'], 'docker'); self.assertIn(' run ', self.said())
    @unittest.skipUnless(sys.platform == 'linux', 'Docker mode is for Linux')
    def test_docker_that_does_not_start_leaves_the_helpers_page(self): self.start_helper(); self.run_koi('up'); self.container().unlink(); r = self.run_koi('up', '--docker', DOCKER_RUN='1'); self.assertEqual(r.returncode, 1); self.assertEqual((self.look()[0], self.saved()['mode']), (200, 'helper'))
    def test_docker_is_refused_where_the_system_cannot_use_it(self):
        k = koi.Koi(self.h.home, self.state); k.system = SimpleNamespace(docker=False); err = io.StringIO()
        with contextlib.redirect_stderr(err): self.assertEqual(koi.up(k, '--docker'), 1)
        self.assertIn('--no-docker', err.getvalue())
    def test_up_keeps_the_system_awake(self):
        self.start_helper(); k = koi.Koi(self.h.home, self.state); held = []; k.system.hold = lambda: held.append(1) or False; out = io.StringIO()
        with mock.patch.dict(os.environ, {**self.env, 'KOI_PORT': str(self.port)}), contextlib.redirect_stdout(out): self.assertEqual(koi.up(k), 0)
        self.assertEqual(held, [1]); self.assertIn('Keep a terminal window open', out.getvalue())
    def test_another_program_at_the_ipv6_address(self):
        """A browser may try ::1 first for localhost, and the address holds the key."""
        self.start_helper()
        try: other = socket.socket(socket.AF_INET6); other.bind(('::1', self.port)); other.listen()
        except OSError: self.skipTest('this computer has no IPv6')
        with other:
            for how in ((), ('--docker',)) if sys.platform == 'linux' else ((),):
                (self.container().unlink() if how else None); r = self.run_koi('up', *how); self.assertEqual(r.returncode, 1); self.assertIn(f'Port {self.port} is used by another program', r.stderr); self.assertNotIn('key=', r.stdout + r.stderr)
        self.assertNotIn('docker run', self.said()); self.assertEqual(self.run_koi('up').returncode, 0)
    def test_down_lets_the_system_sleep_when_no_agent_is_left(self):
        for agents, times in (([], 1), ([('koi-1', '/x')], 0), (None, 0)):
            k = SimpleNamespace(folder=self.state, system=mock.Mock()); self.state.mkdir(exist_ok=True)
            with self.subTest(agents=agents), mock.patch.dict(os.environ, self.env), mock.patch('setup.running', return_value=agents), contextlib.redirect_stdout(io.StringIO()): self.assertEqual(koi.down(k), 0); self.assertEqual(k.system.release.call_count, times)
    def test_doctor_command(self): self.start_helper(); self.run_koi('up'); r = self.run_koi('doctor'); self.assertEqual(r.stderr, ''); self.assertIn(f'The page answers at http://localhost:{self.port}', r.stdout); self.assertEqual(r.returncode, 1 if '\nmissing' in r.stdout else 0)
    def test_someone_elses_container_is_left_alone(self): there = self.container(label='""'); self.start_helper(); self.run_koi('up'); self.run_koi('down'); self.assertTrue(there.exists()); self.assertNotIn(' rm ', self.said())
    def test_docker_asked_for_but_missing(self): (self.bin / 'docker').unlink(); self.env['PATH'] = f'{self.bin}'; os.symlink(sys.executable, self.bin / 'python3'); self.start_helper(); r = self.run_koi('up', '--docker'); self.assertEqual(r.returncode, 1); self.assertIn('Docker', r.stderr); self.assertNotIn('Traceback', r.stderr)

if __name__ == '__main__': unittest.main()
