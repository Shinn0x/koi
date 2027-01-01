import http.client, json, os, socket, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, usage
from tests import test_control
from tests.fixtures import Home
from tests.pace import SLOW
KOI = Path(__file__).parent.parent / 'helper' / 'koi.py'
NOW = 1_800_000_000
said = lambda session=None, week=None, sid='s1', ms=1000, at=(3600, 300000): {'session_id': sid, 'cost': {'total_api_duration_ms': ms}, 'rate_limits': {**({'five_hour': {'used_percentage': session, 'resets_at': NOW + at[0]}} if session is not None else {}), **({'seven_day': {'used_percentage': week, 'resets_at': NOW + at[1]}} if week is not None else {})}}


class Numbers(unittest.TestCase):
    def setUp(self): self.tmp = tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.now = NOW; self.u = self.make()
    def make(self): return usage.Usage(Path(self.tmp.name), lambda: self.now)
    def take(self, *a, **k): return self.u.take(usage.facts(said(*a, **k)))
    def percents(self): v = self.u.view(); return tuple(v[k] and v[k]['percent'] for k in ('session', 'week'))
    def test_what_the_status_line_says(self):
        for n in (0, 79, 80, 100): self.assertTrue(self.take(n, 34, ms=n + 1)); self.assertEqual(self.percents(), (n, 34))
        self.assertEqual(self.u.view(), {'session': {'percent': 100, 'resets': (NOW + 3600) * 1000}, 'week': {'percent': 34, 'resets': (NOW + 300000) * 1000}, 'at': NOW * 1000})
    def test_never_rounded_up(self): self.take(79.9, 99.6); self.assertEqual(self.percents(), (79, 99))
    def test_nothing_yet(self): self.assertEqual(self.u.view(), {'session': None, 'week': None, 'at': None}); self.assertFalse(self.take()); self.assertEqual(self.percents(), (None, None))
    def test_only_one_window(self): self.take(week=12); self.assertEqual(self.percents(), (None, 12)); self.take(5, ms=2000); self.assertEqual(self.percents(), (5, 12))
    def test_nonsense_is_nothing(self):
        for bad in ({}, {'rate_limits': None}, {'rate_limits': []}, {'rate_limits': {'five_hour': 5}}, {'rate_limits': {'five_hour': {'used_percentage': '80', 'resets_at': NOW + 9}}}, {'rate_limits': {'five_hour': {'used_percentage': True, 'resets_at': NOW + 9}}}, {'rate_limits': {'five_hour': {'used_percentage': 80}}}, {'rate_limits': {'five_hour': {'used_percentage': float('nan'), 'resets_at': NOW + 9}}}, {'rate_limits': {'five_hour': {'used_percentage': -1, 'resets_at': NOW + 9}}}, [], 'x', None):
            with self.subTest(str(bad)): self.assertIsNone(usage.facts(bad))
        for bad in (None, [], {'five_hour': 5}, {'five_hour': [1]}, {'session': 5, 'five_hour': ['x', 'y']}): self.assertFalse(self.u.take(bad)); self.assertEqual(self.percents(), (None, None))
    def test_after_the_reset_it_is_unknown_not_zero(self):
        self.take(100, 41); self.now += 3600; v = self.u.view(); self.assertEqual((v['session'], v['week']['percent']), ({'percent': None, 'resets': (NOW + 3600) * 1000}, 41))
        self.assertFalse(self.take(100, 41, ms=2000) and self.percents()[0]); self.take(3, 42, ms=3000, at=(20000, 300000)); self.assertEqual(self.percents(), (3, 42))
    def test_an_agent_that_only_draws_again_has_no_news(self):
        self.take(20, 30, sid='old', ms=500); self.now += 60; self.take(60, 40, sid='new', ms=900); self.now += 60; self.assertFalse(self.take(20, 30, sid='old', ms=500)); self.assertEqual(self.percents(), (60, 40)); self.assertEqual(self.u.view()['at'], (NOW + 60) * 1000)
        self.take(61, 40, sid='old', ms=700); self.assertEqual(self.percents(), (61, 40)); self.u = self.make(); self.assertFalse(self.take(60, 40, sid='new', ms=900)); self.assertEqual(self.percents(), (61, 40))
    def test_a_restart_of_koi_remembers(self): self.take(42, 23); self.u = self.make(); self.assertEqual(self.percents(), (42, 23)); self.assertEqual((Path(self.tmp.name) / 'usage.json').stat().st_mode & 0o777, 0o600)
    def test_a_broken_file_is_no_data(self):
        for bad in ('', '[]', '{"five_hour": 5}', '{"five_hour": ["a", 1, 2]}', '{"seen": 4}'): (Path(self.tmp.name) / 'usage.json').write_text(bad); self.u = self.make(); self.assertEqual(self.percents(), (None, None)); self.assertTrue(self.take(1, 2)); self.assertEqual(self.percents(), (1, 2))
    def test_only_numbers_leave_the_agent(self): got = usage.facts({**said(5, 6), 'cwd': '/home/me/secret', 'transcript_path': '/x', 'model': {'id': 'm'}}); self.assertEqual(got, {'session': 's1', 'ms': 1000, 'five_hour': [5, NOW + 3600], 'seven_day': [6, NOW + 300000]})


class OwnLine(unittest.TestCase):
    """Your own status line looks and works as without Koi."""
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); self.dir = Path(self.h.tmp.name) / 'state'; self.dir.mkdir()
    def settings(self, where, line, **more): p = {'user': self.h.home / 'settings.json', 'project': self.h.work / '.claude/settings.json', 'local': self.h.work / '.claude/settings.local.json'}[where]; p.parent.mkdir(exist_ok=True); p.write_text(json.dumps({'statusLine': line, 'env': {'SECRET': 'x'}, **more})); return p
    def run_line(self, payload=None, env=None, **more):
        payload = payload if payload is not None else json.dumps({**said(42, 23), 'workspace': {'project_dir': str(self.h.work)}, 'cwd': str(self.h.work), 'text': 'é "q" $HOME'}).encode()
        return subprocess.run([sys.executable, KOI, 'statusline'], input=payload, capture_output=True, cwd=self.h.work, env={**os.environ, 'KOI_STATE': str(self.dir), 'CLAUDE_CONFIG_DIR': str(self.h.home), 'COLUMNS': '77', 'LINES': '9', **(env or {})}, timeout=10, **more), payload
    def test_the_same_bytes_in_and_out(self):
        self.settings('user', {'type': 'command', 'command': 'cat; printf "\\033[31m%s %s\\n" "$COLUMNS" "$PWD"; echo oops >&2; exit 3'}); r, sent = self.run_line()
        self.assertEqual((r.returncode, r.stdout, r.stderr), (3, sent + f'\x1b[31m77 {self.h.work.resolve()}\n'.encode(), b'oops\n'))
    def test_a_pipe_ends_as_usual(self): self.settings('user', {'type': 'command', 'command': 'yes | head -1'}); r, _ = self.run_line(); self.assertEqual((r.stdout, r.stderr), (b'y\n', b''))
    def test_which_one_wins(self):
        self.assertEqual(self.run_line()[0].stdout, b'')
        for where in ('user', 'project', 'local'): self.settings(where, {'type': 'command', 'command': f'echo {where}'}); self.assertEqual(self.run_line()[0].stdout, f'{where}\n'.encode())
    def test_without_one_it_is_quiet(self):
        for bad in (None, 5, {}, {'type': 'command'}, {'type': 'command', 'command': 7}, {'type': 'other', 'command': 'echo no'}): self.settings('user', bad); r, _ = self.run_line(); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b'', b''))
        (self.h.home / 'settings.json').write_text('{ broken'); r, _ = self.run_line(); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b'', b''))
    def test_koi_never_runs_itself_in_a_circle(self): self.settings('user', {'type': 'command', 'command': f'{KOI} statusline'}); r, _ = self.run_line(); self.assertEqual((r.returncode, r.stdout), (0, b''))
    def test_strange_input_still_reaches_it(self):
        self.settings('user', {'type': 'command', 'command': 'cat'})
        for odd in (b'', b'not json', b'[1]', b'\xff\xfe', b'{"rate_limits": 4}', b'x' * 300000): self.assertEqual(self.run_line(odd)[0].stdout, odd)
    def test_a_helper_that_hangs_costs_little(self):
        (self.dir / 'run').mkdir(); s = socket.socket(socket.AF_UNIX); self.addCleanup(s.close); s.bind(str(self.dir / 'run/koi.sock')); s.listen(0); self.settings('user', {'type': 'command', 'command': 'echo mine'}); t = time.time(); self.assertEqual(self.run_line()[0].stdout, b'mine\n'); self.assertLess(time.time() - t, 2 * SLOW)
    def test_your_settings_files_stay_as_they_are(self): files = [self.settings(w, {'type': 'command', 'command': 'true', 'padding': 2}) for w in ('user', 'project', 'local')]; was = [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]; self.run_line(); koi.Koi(self.h.home, self.dir).hooks(self.h.work); self.assertEqual(was, [(p.read_bytes(), p.stat().st_mtime_ns) for p in files]); self.assertEqual({p.name for p in (self.h.work / '.claude').iterdir()}, {'settings.json', 'settings.local.json'})


class Whole(test_control.Control):
    """From an agent's status line to the page, through the real helper."""
    for n in [n for n in dir(test_control.Control) if n.startswith('test_')]: locals()[n] = None
    def serve(self): s = koi.serve(self.k, 60); threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(lambda: (s.shutdown(), s.server_close())); return s
    def ask(self, method, path, body=None): c = koi.SocketConnection(self.dir / 'run/koi.sock'); c.request(method, path, json.dumps(body) if body is not None else None); r = c.getresponse(); return r.status, json.loads(r.read() or b'{}')
    def test_through_the_helper(self):
        s = self.serve(); page = s.feed.join(); line = json.loads(Path(self.k.hooks(self.h.work)).read_text())['statusLine']; self.assertEqual(line['type'], 'command'); at = int(time.time()); d = {'session_id': 's1', 'cost': {'total_api_duration_ms': 5}, 'rate_limits': {'five_hour': {'used_percentage': 80, 'resets_at': at + 900}}}
        with mock.patch.dict(os.environ, KOI_STATE=str(self.dir)): r = subprocess.run(line['command'], shell=True, input=json.dumps(d).encode(), capture_output=True)
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, b'', b'')); self.until(lambda: self.k.usage.view()['session']); page.get(timeout=1); kind, got = page.get(timeout=2); self.assertEqual((kind, got['session']), ('usage', {'percent': 80, 'resets': (at + 900) * 1000}))
        self.assertEqual(self.ask('GET', '/usage')[1]['session']['percent'], 80); self.assertFalse(self.ask('GET', '/usage')[1]['key'])
    def test_an_agent_gets_the_line_with_your_look(self):
        copy = Path(self.k.hooks(self.h.work, True)); s = json.loads(copy.read_text()); self.assertEqual((copy.name, s['worktree']), ('hooks-copy.json', {'baseRef': 'head'})); self.assertIn('statusline', s['statusLine']['command'])
        plain = self.k.hooks(self.h.work); (self.h.home / 'settings.json').write_text(json.dumps({'statusLine': {'type': 'command', 'command': 'x', 'padding': 2, 'refreshInterval': 5, 'hideVimModeIndicator': True, 'other': 1}})); mine = self.k.hooks(self.h.work); line = json.loads(Path(mine).read_text())['statusLine']; self.assertNotEqual(plain, mine); self.assertEqual({k: v for k, v in line.items() if k != 'command'}, {'type': 'command', 'padding': 2, 'refreshInterval': 5, 'hideVimModeIndicator': True}); self.assertTrue(line['command'].endswith(' statusline')); self.assertNotIn('padding', Path(plain).read_text()); self.start(); flags = json.loads(next(self.h.home.glob('argv-*')).read_text()); self.assertEqual(flags[flags.index('--settings') + 1], mine)
    def test_an_api_key_has_no_ring(self):
        claude = self.h.home / 'claude-in'
        for word, key in (('claude.ai', False), ('oauth_token', False), ('api_key', True), ('api_key_helper', True), ('third_party', True), ('none', False), (None, False)):
            claude.write_text('#!/bin/sh\necho \'' + json.dumps({'email': 'me@example.com', **({'authMethod': word} if word else {})}) + "'\n"); claude.chmod(0o755); self.k.claude = [str(claude)]; self.k.seen = (0, None); self.serve() if word == 'claude.ai' else None; st, got = self.ask('GET', '/usage'); self.assertEqual((st, got['key']), (200, key)); self.assertNotIn('example', json.dumps(got) + repr(self.k.seen))

if __name__ == '__main__': unittest.main()
