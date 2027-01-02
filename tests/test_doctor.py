import contextlib, io, os, socket, subprocess, sys, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
ROOT = Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'helper'))
import doctor, koi
from tests.fixtures import Home
from tests.pace import SLOW

class Doctor(unittest.TestCase):
    """Every outside program is a stand-in, so each problem can be made on its own."""
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); self.root = Path(self.h.tmp.name).resolve(); self.bin = self.root / 'bin'; self.bin.mkdir(); self.state = self.root / 'state'
        self.system = SimpleNamespace(name='linux', title='Fedora 45', docker=True, service_state=lambda: 'running', notes=lambda: [], can_notify=lambda: True, alert_fix='Install libnotify')
        self.stub('claude', 'case "$*" in --version) echo "2.1.358 (Claude Code)";; "auth status") echo "you@example.com sk-ant-secret"; exit 0;; esac'); self.stub('tmux', 'echo "tmux 3.8"'); self.stub('koi', 'exit 0')
        env = {'PATH': str(self.bin), 'HOME': str(self.root), 'KOI_BIN': str(self.bin / 'koi'), 'KOI_NAME': 'koi-test'}; p = mock.patch.dict(os.environ, env); p.start(); self.addCleanup(p.stop); os.environ.pop('KOI_PORT', None)
        self.k = koi.Koi(self.h.home, self.state); self.server = koi.serve(self.k); self.web = self.root / 'web'; self.web.mkdir(); (self.web / 'index.html').write_text('Koi'); os.environ['KOI_WEB'] = str(self.web)
        import threading; threading.Thread(target=self.server.serve_forever, args=(.02,), daemon=True).start(); self.helper_off = lambda: (self.server.shutdown(), self.server.server_close()); self.addCleanup(self.helper_off); self.addCleanup(self.server.site.close)
        with socket.socket() as s: s.bind(('127.0.0.1', 0)); self.port = s.getsockname()[1]
        self.server.site.switch(True, self.port)
    def stub(self, name, code): p = self.bin / name; p.write_text(f'#!/bin/sh\n{code}\n'); p.chmod(0o755)
    def run_it(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out): code = doctor.run(self.k, self.system)
        return code, out.getvalue()
    def one_missing(self, *words):
        code, out = self.run_it(); bad = [l for l in out.splitlines() if l.startswith('missing')]; self.assertEqual((code, len(bad)), (1, 1), out)
        for w in words: self.assertIn(w, out)
        return out

    def test_all_is_well(self):
        code, out = self.run_it(); self.assertEqual(code, 0, out); self.assertNotIn('missing', out)
        for w in ('Fedora 45', 'Python 3', 'tmux 3.8', 'Claude Code 2.1.358', 'signed in', 'helper', f'localhost:{self.port}', 'Docker'): self.assertIn(w, out)
    def test_an_old_git_is_named(self):
        for v, fine in (('2.34.1', False), ('2.37.9', False), ('2.38.0', True), ('2.50.1 (Apple Git-155)', True), ('3.0', True)):
            with self.subTest(v): self.stub('git', f'echo "git version {v}"'); code, out = self.run_it(); self.assertEqual(code, 0); (self.assertRegex if fine else self.assertNotRegex)(out, r'(?m)^ok .*Git version'); (self.assertNotIn if fine else self.assertIn)('needs Git 2.38', out)
    def test_git_is_only_a_note(self):
        code, out = self.run_it(); self.assertEqual(code, 0); self.assertRegex(out, r'(?m)^note .*Git isn’t installed'); self.assertRegex(out, r'(?m)^note .*gh, isn’t'); self.stub('git', 'echo "git version 2.56.1"'); self.stub('gh', 'exit 0'); code, out = self.run_it(); self.assertIn('Git version 2.56.1', out); self.assertNotIn('gh', out.replace('GitHub', ''))
    def test_no_tmux(self): (self.bin / 'tmux').unlink(); self.one_missing('tmux')
    def test_no_claude(self): (self.bin / 'claude').unlink(); out = self.one_missing('Claude Code', 'https://claude.ai/install.sh'); self.assertNotIn('signed in', out)
    def test_signed_out(self): self.stub('claude', '[ "$1" = --version ] && echo "2.1.358 (Claude Code)" && exit 0; exit 1'); self.one_missing('sign', 'claude auth login')
    def test_helper_is_down(self): self.helper_off(); self.one_missing('helper', 'koi up')
    def test_page_does_not_answer(self): self.server.site.server.stop(); self.one_missing('page', 'koi up')
    def test_page_port_taken_by_another_program(self):
        import http.server, threading; self.server.site.server.stop(); o = http.server.HTTPServer(('127.0.0.1', self.port), type('Other', (http.server.SimpleHTTPRequestHandler,), {'log_message': lambda *a: None, 'do_GET': lambda s: (s.send_response(200), s.end_headers())})); threading.Thread(target=o.serve_forever, daemon=True).start(); self.addCleanup(lambda: (o.shutdown(), o.server_close())); self.one_missing(str(self.port), 'another program', 'KOI_PORT=')
    def test_another_program_at_the_ipv6_address(self):
        try: other = socket.socket(socket.AF_INET6); other.bind(('::1', self.port)); other.listen()
        except OSError: self.skipTest('this computer has no IPv6')
        with other: self.one_missing(str(self.port), 'another program')
    def test_page_closed_on_purpose_is_not_a_problem(self): self.server.site.switch(False, None); code, out = self.run_it(); self.assertEqual(code, 0); self.assertIn('koi up', out)
    def test_command_not_on_path(self): os.environ['KOI_BIN'] = str(self.root / 'elsewhere/koi'); code, out = self.run_it(); self.assertEqual(code, 0); self.assertRegex(out, r'(?m)^note .*PATH')
    def test_service_not_installed(self): self.system.service_state = lambda: 'none'; code, out = self.run_it(); self.assertEqual(code, 0); self.assertRegex(out, r'(?m)^note .*log in')
    def test_socket_path_too_long(self):
        with mock.patch.object(self.k, 'folder', self.root / ('x' * 100)): code, out = self.run_it()
        self.assertEqual(code, 1); self.assertIn('KOI_STATE', out)
    def test_docker_used_but_missing(self): koi.page_save(self.state, mode='docker', port=self.port, on=True); self.one_missing('Docker', '--no-docker')
    def test_alerts(self): self.assertRegex(self.run_it()[1], r'(?m)^ok .*can show Koi’s alerts'); self.system.can_notify = lambda: False; code, out = self.run_it(); self.assertEqual(code, 0); self.assertRegex(out, r'(?m)^note .*alerts'); self.assertIn('Install libnotify', out)
    def test_docker_not_used(self): self.assertRegex(self.run_it()[1], r'(?m)^not used +Docker')
    def test_what_the_system_says_is_shown(self): self.system.notes = lambda: [('missing', 'systemd is off in WSL', 'wsl --shutdown'), ('note', 'macOS may ask', 'Allow it in\nSystem Settings')]; self.assertIn('\n         Allow it in\n         System Settings\n', self.one_missing('systemd is off in WSL', 'wsl --shutdown', 'macOS may ask'))
    def test_several_problems_are_all_shown(self): (self.bin / 'tmux').unlink(); (self.bin / 'claude').unlink(); self.helper_off(); code, out = self.run_it(); self.assertEqual((code, sum(l.startswith('missing') for l in out.splitlines())), (1, 3), out)
    def test_a_check_that_crashes_does_not_stop_the_rest(self):
        def bad(): raise RuntimeError('boom sk-ant-secret')
        self.system.service_state = bad; code, out = self.run_it(); self.assertRegex(out, r'(?m)^note .*couldn’t check'); self.assertIn(f'localhost:{self.port}', out); self.assertNotIn('sk-ant', out)
    def test_a_program_that_hangs_is_given_up_on(self):
        self.stub('claude', 'exec /bin/sleep 30')
        with mock.patch.object(doctor, 'PATIENCE', .3): t = time.time(); code, out = self.run_it()
        self.assertLess(time.time() - t, 5 * SLOW); self.assertEqual(code, 1); self.assertIn('Claude Code', out); self.assertIn('tmux 3.8', out)
    def test_nothing_private_is_shown(self):
        out = self.run_it()[1]; self.assertNotIn((self.state / 'run/key').read_text().strip(), out)
        for w in ('@', 'sk-ant', 'key='): self.assertNotIn(w, out)
    def test_nothing_is_changed(self):
        before = {p: p.stat().st_mtime_ns for p in self.state.rglob('*')}; self.run_it(); self.assertEqual({p: p.stat().st_mtime_ns for p in self.state.rglob('*')}, before)

if __name__ == '__main__': unittest.main()
