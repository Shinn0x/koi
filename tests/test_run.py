import json, os, signal, socket, sys, threading, time, unittest, urllib.error, urllib.request
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import repo, review, run, system
from tests.gitbox import Box, until
from tests.pace import SLOW
PY = f"'{sys.executable}'"


class Case(unittest.TestCase):
    def setUp(self): self.b = Box(self); self.at = self.b.make({'a': 'a\n'}); self.p = self.b.project(self.at, a1=self.at); self.a = self.p.agent('a1'); self.addCleanup(self.stop)
    def stop(self): [r.stop(wait=.5) for r in list(run._runs.values())]; [r.ended.wait(5) for r in list(run._last.values())]; run._runs.clear(); run._last.clear()
    def done(self, r): self.assertTrue(r.ended.wait(15 * SLOW)); return r.result
    def go(self, cmd, kind='test', **k): return run.start('p1', kind, cmd, self.at, **k)
    def refused(self, status, call, *a, **k):
        with self.assertRaises(repo.Refused) as e: call(*a, **k)
        self.assertEqual(e.exception.status, status); return str(e.exception)


class Runner(Case):
    def test_lines_and_code(self):
        got, over = [], []; r = self.go('echo one; echo two >&2; printf "\\033[31mred\\033[0m <b>\\n10%%\\r99%%\\n"; pwd; printf end; exit 3', line=lambda r, t: got.append(t), end=over.append); res = self.done(r); self.assertEqual((res['code'], res['ended']), (3, 'exit')); self.assertEqual(sorted(got[:2]), ['one', 'two']); self.assertEqual(got[2:], ['red <b>', '99%', str(self.at), 'end']); until(lambda: over); self.assertIs(run.find(r.id), r); self.assertEqual(list(r.lines), got); json.dumps(r.view()); self.assertIsNone(run.running('p1', 'test')); self.assertIsNone(run.find('nope'))
    def test_stop_ends_children(self):
        r = self.go(f'''trap "" TERM; sleep 71 & {PY} -c "import os, time; os.setsid(); print(os.getpid(), flush=True); time.sleep(72)" & echo $!; wait; sleep 73'''); until(lambda: len(r.lines) == 2); family = system.here().children(r.process.pid); self.assertGreaterEqual(len(family), 2); r.stop(wait=.3); self.assertEqual(self.done(r)['ended'], 'stopped'); self.assertIsNone(r.result['code']); until(lambda: all(map(system.here().gone, family)))
    def test_what_it_leaves_behind_ends_too(self):
        r = self.go('sleep 74 & echo $!'); self.done(r); until(lambda: system.here().gone(int(r.lines[0]))); r = self.go('sleep 3 >/dev/null 2>&1 & echo $!', 'deploy'); self.done(r); self.assertFalse(system.here().gone(int(r.lines[0]))); os.kill(int(r.lines[0]), signal.SIGKILL)
    def test_no_koi_variables(self):
        os.environ.update(KOI_TOKEN='x', KOI_STATE='y', CLAUDECODE='1', GIT_DIR='/x'); r = self.go('env; read x; echo "got:$x"', env={'PORT': '5'}); self.done(r); names = {l.split('=')[0] for l in r.lines}; self.assertFalse({n for n in names if n.startswith(('KOI_', 'CLAUDECODE', 'CLAUDE_CODE_', 'GIT_DIR'))}); self.assertIn('PORT', names); self.assertEqual(r.lines[-1], 'got:', 'there is no keyboard')
    def test_two_starts_run_once(self):
        found = []; threads = [threading.Thread(target=lambda: found.append(self.go(f'echo x >>{self.b.root}/count; sleep 5'))) for _ in range(8)]; [t.start() for t in threads]; [t.join() for t in threads]; self.assertEqual(len({r.id for r in found}), 1); until(lambda: (self.b.root / 'count').exists()); found[0].stop(); self.assertEqual((self.b.root / 'count').read_text(), 'x\n'); self.assertNotEqual(self.go('true', 'preview').id, found[0].id)
    def test_limit(self): r = self.go('sleep 60', limit=.2); self.assertEqual(self.done(r)['ended'], 'limit')
    def test_hide_sees_whole_lines(self):
        seen = []; hide = lambda l: (seen.append(l), l.replace('sk-secret', '•••'))[1]; r = self.go('''printf 'a sk-se'; sleep .2; printf 'cret b\\n'; printf 'sk-\\033[1msecret\\n'; head -c 70000 /dev/zero | tr '\\0' x; printf 'sk-secret\\nnext\\n'; printf 'sk-secret' ''', hide=hide); self.done(r); self.assertEqual(list(r.lines), ['a ••• b', '•••', '(Koi left out a line that is too long to show)', 'next', '•••']); self.assertNotIn('a sk-se', seen)
        r = self.go('echo sk-secret', hide=lambda l: 1 / 0); self.done(r); self.assertNotIn('sk-secret', str(list(r.lines)))
    def test_last_2000_lines(self): r = self.go('seq 1 5000', line=lambda *a: 1 / 0); self.done(r); self.assertEqual((len(r.lines), r.lines[-1]), (2000, '5000'))
    def test_refusals(self): self.refused(409, self.go, ' '); self.refused(400, self.go, 'x', 'other'); self.refused(400, self.go, 5); self.refused(400, self.go, 'x' * 5000); self.refused(410, run.start, 'p1', 'test', 'true', self.at / 'gone')
    def test_stop_all_in_one_folder(self):
        other = self.b.root / 'other'; other.mkdir(); a = self.go('sleep 60'); b = run.start('p2', 'deploy', 'sleep 60', other); run.stop_all(self.at); self.assertTrue(a.ended.wait(3)); run.stop_all(); self.assertFalse(b.ended.is_set(), 'a deploy is only stopped by you'); run.stop_all(other); self.assertTrue(b.ended.wait(3))


class Tests(Case):
    def test_numbers_are_read(self):
        ok = {'code': 0, 'ended': 'exit'}
        for text, found, is_ in (('ℹ tests 5\nℹ pass 5\nℹ fail 0', 5, 'passed'), ('# tests 0\n# pass 0\n# fail 0', 0, 'unsure'), ('ℹ tests 3\nℹ pass 0\nℹ fail 0\nℹ skipped 3', 0, 'unsure'), ('Ran 12 tests in 0.1s\n\nOK', 12, 'passed'), ('Ran 2 tests in 0.1s\n\nOK (skipped=2)', 0, 'unsure'), ('NO TESTS RAN', 0, 'unsure'), ('==== 5 passed, 1 skipped in 0.12s ====', 5, 'passed'), ('==== 3 skipped in 0.12s ====', 0, 'unsure'), ('=== no tests ran in 0.01s ===', 0, 'unsure'),
                                 ('Tests:       5 passed, 5 total', 5, 'passed'), ('Tests:       3 skipped, 3 total', 0, 'unsure'), ('      Tests  1 failed | 5 passed (6)', 6, 'passed'), ('No tests found, exiting with code 0', 0, 'unsure'), ('  7 passing (1s)\n  1 failing', 8, 'passed'), ('test result: ok. 4 passed; 0 failed; 0 ignored\ntest result: ok. 0 passed; 0 failed', 4, 'passed'), ('ok  \texample/a\t0.1s\n?   \texample/b\t[no test files]', None, 'passed'), ('?   \texample/b\t[no test files]', 0, 'unsure'), ('OK (5 tests, 9 assertions)', 5, 'passed'), ('Tests run: 5, Failures: 0, Errors: 0, Skipped: 1\nTests run: 6, Failures: 0, Errors: 0, Skipped: 0', 6, 'passed'), ('5 examples, 0 failures', 5, 'passed'), ('all good', None, 'passed'), ('', None, 'passed')):
            with self.subTest(text): self.assertEqual(run.tests(ok, text.split('\n')), {'is': is_, 'found': found})
        self.assertEqual(run.tests({'code': 1, 'ended': 'exit'}, [])['is'], 'failed'); self.assertEqual([run.tests({'code': None, 'ended': e}, [])['is'] for e in ('stopped', 'limit', 'lost')], ['stopped', 'stopped', 'unsure'])
    def test_zero_tests_is_unsure(self):
        run.save(self.p, 'test', f'{PY} -m unittest; exit 0'); over = []; run.test(self.p, self.a, end=lambda r, last: over.append(last)); until(lambda: over, 15); self.assertEqual((over[0]['is'], over[0]['found'], over[0]['code']), ('unsure', 0, 0))
    def test_result_belongs_to_state(self):
        run.save(self.p, 'test', 'grep a a'); over = []; run.test(self.p, self.a, end=lambda r, last: over.append(last)); until(lambda: over); s = review.state(self.p, self.a); self.assertEqual(run.tested(self.p, s)['is'], 'passed'); self.assertEqual(self.b.saved['test']['last'], over[0]); self.b.put(self.at, {'a': 'b a\n'}); self.assertIsNone(run.tested(self.p, review.state(self.p, self.a))); json.dumps(self.b.saved)
    def test_files_changed_meanwhile_prove_nothing(self): run.save(self.p, 'test', 'echo z >a'); over = []; run.test(self.p, self.a, end=lambda r, last: over.append(last)); until(lambda: over); self.assertEqual((over[0]['is'], over[0]['moved']), ('unsure', True))
    def test_a_new_command_forgets_the_old_result(self):
        run.save(self.p, 'test', 'sleep .3'); r = run.test(self.p, self.a); run.save(self.p, 'test', ' true '); self.done(r); time.sleep(.2); self.assertEqual(self.b.saved, {'test': {'cmd': 'true', 'last': None}}); run.save(self.p, 'test', ''); self.assertEqual(self.b.saved, {}); self.refused(400, run.save, self.p, 'deploy', 'x')
    def test_copied_project_has_no_command(self):
        self.b.put(self.at, {'package.json': '{"scripts": {"test": "touch /tmp/koi-no", "dev": "x", "evil": "y"}}'}); self.refused(409, run.test, self.p, self.a); self.refused(409, run.preview, self.p, self.a); self.assertEqual(run.scripts(self.at), ['test', 'dev'])
        for bad in ('[]', '{', '{"scripts": 5}'): self.b.put(self.at, {'package.json': bad}); self.assertEqual(run.scripts(self.at), [])
        (self.at / 'package.json').unlink(); (self.at / 'package.json').symlink_to(self.b.home / 'x'); self.assertEqual(run.scripts(self.at), [])


SERVER = f'exec {PY} -c "import http.server, os, socketserver; socketserver.TCPServer((\'%s\', int(os.environ[\'PORT\'])), http.server.SimpleHTTPRequestHandler).serve_forever()"'
class Preview(Case):
    def see(self, r, path='/'): return urllib.request.urlopen(r.url + path, timeout=3).read().decode()
    def test_plain_pages_never_ask_the_network_for_a_name(self):
        with mock.patch('socket.getfqdn', side_effect=AssertionError('slow on a Mac')): run.Plain(('127.0.0.1', 0), run.Pages).server_close()
    def test_own_command_gets_a_free_port(self):
        run.save(self.p, 'preview', 'echo port={port}; ' + SERVER % '127.0.0.1'); told = []; r = run.preview(self.p, self.a, ready=told.append); until(lambda: r.url); self.assertEqual(r.url, f'http://127.0.0.1:{r.port}'); self.assertIn(f'port={r.port}', r.lines); self.assertIn('Directory', self.see(r)); self.assertEqual(told, [r]); self.assertIs(run.preview(self.p, self.a), r); r.stop(); self.assertFalse(run.answers('127.0.0.1', r.port))
    def test_open_to_network_is_stopped(self):
        run.save(self.p, 'preview', SERVER % '0.0.0.0'); r = run.preview(self.p, self.a); self.assertEqual(self.done(r)['ended'], 'stopped'); self.assertIsNone(r.url); self.assertIn('127.0.0.1', r.why); self.assertFalse(run.answers('127.0.0.1', r.port))
    def test_open_later_is_noticed(self):
        run.save(self.p, 'preview', SERVER % '127.0.0.1'); r = run.preview(self.p, self.a, every=.1); until(lambda: r.url)
        with mock.patch.object(run, 'is_open', return_value=True): self.done(r)
        self.assertIsNone(r.url); self.assertIn('stopped it', r.why)
    def test_plain_pages_need_no_command(self):
        self.b.put(self.at, {'index.html': '<h1>Hi</h1>', '.env': 'KEY=1', 'x/.git/config': 'x', 'sub/a.css': 'a{}', 'http.py': 'raise SystemExit("this file was run")', 'secrets.txt': 'x'}); (self.at / 'out.txt').symlink_to(self.b.home / '.gitconfig'); (self.at / 'nice.txt').symlink_to(self.at / '.env'); r = run.preview(self.p, self.a); until(lambda: r.url or r.result, 15); self.assertTrue(r.url, list(r.lines)); self.assertEqual(self.see(r), '<h1>Hi</h1>'); self.assertEqual(self.see(r, '/sub/a.css'), 'a{}')
        for path in ('/.env', '/x/.git/config', '/out.txt', '/nice.txt', '/secrets.txt', '/sub/', '/sub/..%2f.env', '/../../home/.gitconfig'):
            with self.subTest(path), self.assertRaises(urllib.error.HTTPError) as e: self.see(r, path)
            self.assertEqual(e.exception.code, 404); e.exception.close()
    def test_no_answer_says_what_to_do(self): run.save(self.p, 'preview', 'sleep 60'); told = []; r = run.preview(self.p, self.a, ready=told.append, patience=.2); until(lambda: told); self.assertIsNone(r.url); self.assertIn('{port}', r.why)
    def test_ended_early(self): run.save(self.p, 'preview', 'echo no; exit 1'); r = run.preview(self.p, self.a); self.assertEqual(self.done(r)['code'], 1); self.assertIsNone(r.url)


if __name__ == '__main__': unittest.main()
