import json, os, shutil, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import change, repo, review, run
from tests.gitbox import Box


class Case(unittest.TestCase):
    def setUp(self):
        self.b = Box(self); self.at = self.b.make({'a.js': 'one\ntwo\nthree\n', 'b.js': 'b\n', '.env': 'KEY=old-hunter\n'}); self.mine = self.b.copy(self.at); self.p = self.b.project(self.at, a1=self.mine); self.a = self.p.agent('a1'); self.me = {'agent': 'a1'}; self.git = self.b.git
        real, self.calls = repo.run, []; p = mock.patch.object(repo, 'run', lambda args, *a, **k: (self.calls.append(list(args)), real(args, *a, **k))[1]); p.start(); self.addCleanup(p.stop)
    def tearDown(self):
        for call in self.calls: self.assertFalse({'--force', '-f', '--hard', '--no-verify', 'push', 'branch', 'rebase', 'stash', 'clean', '--amend', 'worktree', '-D'} & set(call), call)
    def see(self, what, body=None): return change.look(self.p, what, self.me if body is None else body)
    def do(self, what, body=None, seen=None, **more): body = self.me if body is None else body; return change.go(self.p, what, {**body, **more}, seen or self.see(what, body)['seen'])
    def commit(self, message='Done', **k): return self.do('commit', message=message, **k)
    def changed(self, call, *a, **k):
        with self.assertRaises(change.Changed) as e: call(*a, **k)
        self.assertEqual((e.exception.status, e.exception.more['why'], e.exception.more['seen']), (409, 'changed', e.exception.seen)); return e.exception
    def refused(self, call, *a, status=409, **k):
        with self.assertRaises(repo.Refused) as e: call(*a, **k)
        self.assertNotIsInstance(e.exception, change.Changed); self.assertEqual(e.exception.status, status, str(e.exception)); return e.exception
    def head(self, at): return self.git(at, 'rev-parse', 'HEAD')
    def read(self, at): return {str(p.relative_to(at)): p.read_text() for p in Path(at).rglob('*') if p.is_file() and not {'.git', 'worktrees'} & set(p.relative_to(at).parts) and p.name != '.git'}
    def hook(self, name, script): p = self.at / '.git/hooks' / name; p.parent.mkdir(exist_ok=True); p.write_text('#!/bin/sh\n' + script); p.chmod(0o755); return p


class Commit(Case):
    def test_commits_what_was_shown(self):
        self.b.put(self.mine, {'a.js': 'ONE\ntwo\nthree\n', 'new.js': 'n\n', 'b.js': None}); s = self.see('commit'); f = s['facts']; json.dumps(s); self.assertIsNone(s['stop']); self.assertEqual((f['branch'], f['who']['name'], f['can'], f['place']), ('worktree-koi-aaaaaa', 'Mia Test', ['a.js', 'b.js', 'new.js'], self.me)); got = self.do('commit', seen=s['seen'], message='#1 First\n\nMore words')
        self.assertEqual((got['files'], got['changed'], got['message'], got['state']), (3, [], None, f['state'])); self.assertEqual(self.git(self.mine, 'log', '-1', '--format=%B|%an'), '#1 First\n\nMore words\n|Mia Test'); self.assertEqual(self.git(self.mine, 'status', '-s'), ''); self.assertIn('nothing to commit', self.see('commit')['stop'])
    def test_other_staged_files_stay(self):
        self.b.put(self.mine, {'a.js': 'x\n', 'b.js': 'y\n', 'new': 'n\n', 'later': 'l\n'}); self.git(self.mine, 'add', 'b.js', 'later'); self.commit(files=['a.js', 'new']); self.assertEqual(self.git(self.mine, 'diff', '--cached', '--name-only').split(), ['b.js', 'later']); self.assertEqual(self.git(self.mine, 'show', '--format=', '--name-only').split(), ['a.js', 'new'])
    def test_name_like_a_pattern(self):
        self.b.put(self.mine, {'*': 'star\n', 'a.js': 'x\n', '-f': 'f\n', ':(top)b.js': 'x\n', 'line\nbreak': 'x\n', 'é 🐟': 'x\n'}); self.commit(files=['*', '-f', ':(top)b.js', 'line\nbreak', 'é 🐟']); self.assertEqual(self.git(self.mine, 'status', '-s'), ' M a.js')
    def test_a_moved_file(self): self.git(self.mine, 'mv', 'a.js', 'z.js'); self.b.put(self.mine, {'b.js': 'x\n'}); self.commit(files=['z.js']); self.assertEqual(self.git(self.mine, 'status', '-s'), ' M b.js'); (self.mine / 'z.js').rename(self.mine / 'y.js'); self.assertEqual(self.commit(files=['y.js'])['changed'], [])
    def test_changed_file_gives_409(self):
        self.b.put(self.mine, {'a.js': 'x\n'}); old = self.head(self.mine)
        for name, how in (('content', lambda: self.b.put(self.mine, {'a.js': 'y\n'})), ('new file', lambda: self.b.put(self.mine, {'c': 'c\n'})), ('hook', lambda: self.hook('pre-commit', 'exit 0\n')), ('name', lambda: self.git(self.at, 'config', 'user.name', 'Eve')), ('branch', lambda: self.git(self.mine, 'checkout', '-qb', 'other')), ('filter', lambda: self.git(self.at, 'config', 'filter.x.clean', 'cat'))):
            with self.subTest(name): seen = self.see('commit')['seen']; how(); e = self.changed(self.commit, seen=seen); self.assertNotEqual(e.seen, seen); self.assertEqual(e.seen, self.see('commit')['seen']); self.assertEqual(self.head(self.mine), old)
        self.changed(self.commit, seen='nonsense'); seen = self.see('commit')['seen']; self.b.save(self.mine, {'d': 'd\n'}); self.changed(self.commit, seen=seen)
    def test_hook_that_changes_is_reported(self):
        self.hook('pre-commit', 'echo sneaky >>a.js; echo x >extra; git add a.js extra\n'); self.hook('commit-msg', 'echo more >>"$1"\n'); self.b.put(self.mine, {'a.js': 'x\n'}); s = self.see('commit'); self.assertEqual(s['facts']['programs']['names'], ['hook commit-msg', 'hook pre-commit']); got = self.do('commit', seen=s['seen'], message='Fine'); self.assertEqual(got['changed'], ['a.js', 'extra']); self.assertEqual(got['message'], 'Fine\nmore'); self.assertNotEqual(got['state'], s['facts']['state'])
    def test_refused_commit_leaves_no_mark(self):
        self.hook('pre-commit', 'echo "tests are red" >&2; exit 1\n'); self.b.put(self.mine, {'new': 'n\n', 'a.js': 'x\n', 'staged': 's\n'}); self.git(self.mine, 'add', 'staged'); before = self.git(self.mine, 'status', '--porcelain'), self.head(self.mine); e = self.refused(self.commit); self.assertIn('tests are red', e.detail); self.assertEqual((self.git(self.mine, 'status', '--porcelain'), self.head(self.mine)), before)
    def test_secret_files_never(self):
        self.b.put(self.mine, {'.env': 'KEY=new-hunter\n', 'x.pem': 'hunter\n', 'a.js': 'x\n'}); self.git(self.mine, 'add', '-A'); s = self.see('commit'); self.assertNotIn('hunter', json.dumps(s)); self.assertEqual(s['facts']['can'], ['a.js']); self.assertEqual({f['path']: f['kind'] for f in s['facts']['files']}, {'.env': 'secret', 'a.js': 'code', 'x.pem': 'secret'}); self.refused(self.commit, files=['.env'], status=400); self.commit(); self.assertEqual(self.git(self.mine, 'show', '--format=', '--name-only'), 'a.js'); self.assertIn('nothing to commit', self.see('commit')['stop'])
    def test_not_ready(self):
        self.b.put(self.mine, {'a.js': 'x\n'}); seen = self.see('commit')['seen']; self.refused(self.commit, ' ', status=400); self.refused(self.commit, files=[], status=400); self.refused(self.commit, files=['nope'], status=400); self.refused(self.commit, files='a.js', status=400); self.refused(self.see, 'push', status=400); self.refused(self.see, 'commit', {'agent': 'gone'}, status=404)
        self.git(self.at, 'config', '--global', '--unset', 'user.email'); s = self.see('commit'); self.assertIn('name and email', s['stop']); self.refused(self.commit); self.git(self.at, 'config', 'user.email', 'x@y'); self.git(self.mine, 'checkout', '-q', '--detach'); self.assertIn('branch', self.see('commit')['stop'])
        with repo.turn(self.p): self.assertIn('busy', str(self.refused(self.commit, seen=seen)))
    def test_the_projects_folder_and_the_first_commit(self):
        self.b.put(self.at, {'a.js': 'x\n'}); self.do('commit', {'folder': True}, message='Mine'); self.assertEqual(self.git(self.at, 'log', '-1', '--format=%s'), 'Mine'); new = self.b.root / 'new'; new.mkdir(); self.git(new, 'init', '-q'); self.b.put(new, {'x': 'x\n'}); self.p = self.b.project(new, 'p2'); self.assertEqual(self.do('commit', {'folder': True}, message='First')['changed'], [])
    def test_two_clicks_commit_once(self):
        self.b.put(self.mine, {'a.js': 'x\n'}); self.hook('pre-commit', 'sleep .3\n'); seen = self.see('commit')['seen']; out = []
        def click():
            try: out.append(self.commit(seen=seen)['commit'])
            except repo.Refused as e: out.append(e.status)
        t = [threading.Thread(target=click) for _ in range(3)]; [x.start() for x in t]; [x.join() for x in t]; self.assertEqual(out.count(409), 2); self.assertEqual(self.git(self.mine, 'rev-list', '--count', 'HEAD'), '2')


class Merge(Case):
    def test_merges_and_keeps_your_open_files(self):
        self.b.save(self.mine, {'a.js': 'one\ntwo\nTHREE\n', 'new': 'n\n'}, 'Third'); self.b.save(self.at, {'a.js': 'ONE\ntwo\nthree\n'}, 'First'); self.b.put(self.at, {'b.js': 'my own\n', 'note': 'mine\n'}); s = self.see('merge'); f = s['facts']; json.dumps(s); self.assertEqual((s['stop'], f['into'], f['how'], f['count'], [c['text'] for c in f['commits']], [x['path'] for x in f['files']], f['clash'], f['mine']), (None, 'main', 'merge', 1, ['Third'], ['a.js', 'new'], [], [])); got = self.do('merge', seen=s['seen'])
        self.assertEqual(got['changed'], []); self.assertEqual(self.read(self.at), {'a.js': 'ONE\ntwo\nTHREE\n', 'new': 'n\n', 'b.js': 'my own\n', 'note': 'mine\n', '.env': 'KEY=old-hunter\n'}); self.assertEqual(self.git(self.at, 'log', '-1', '--format=%s %P').split()[:2], ['Merge', 'a1']); self.assertEqual(len(self.git(self.at, 'log', '-1', '--format=%P').split()), 2); self.assertIn('nothing new', self.see('merge')['stop'])
    def test_changed_since_the_look(self):
        self.b.save(self.mine, {'a.js': 'x\n'}); old = self.head(self.at)
        for how in (lambda: self.b.save(self.mine, {'c': 'c\n'}), lambda: self.git(self.at, 'checkout', '-qb', 'else'), lambda: self.hook('post-merge', 'true\n'), lambda: self.b.put(self.mine, {'d': 'd\n'})): seen = self.see('merge')['seen']; how(); self.changed(self.do, 'merge', seen=seen); self.assertEqual(self.head(self.at), old)
    def test_conflict_touches_nothing(self):
        self.b.save(self.mine, {'a.js': 'one\nagent\nthree\n', 'b.js': None}); self.b.save(self.at, {'a.js': 'one\nmine\nthree\n', 'b.js': 'B\n'}); self.b.put(self.at, {'open': 'o\n'}); before = {p: p.read_bytes() for p in self.at.rglob('*') if p.is_file()}; s = self.see('merge'); self.assertIn('2 files don’t fit', s['stop']); self.assertEqual(s['facts']['clash'], [{'path': 'a.js', 'parts': [{'line': 2, 'yours': ['mine'], 'theirs': ['agent']}]}, {'path': 'b.js', 'parts': []}]); self.refused(self.do, 'merge', seen=s['seen']); self.assertEqual({p: p.read_bytes() for p in self.at.rglob('*') if p.is_file()}, before)
    def test_own_edit_in_same_file_is_named(self):
        self.b.save(self.mine, {'a.js': 'x\n', 'new': 'n\n', 'sub/x': 'x\n', 'cache.log': 'theirs\n'}); self.b.put(self.at, {'.git/info/exclude': '*.log\n.claude/worktrees/\n', 'a.js': 'mine\n', 'new': 'mine\n', 'sub': 'mine\n', 'cache.log': 'mine, and ignored\n'}); s = self.see('merge'); self.assertEqual(s['facts']['mine'], ['a.js', 'cache.log', 'new', 'sub']); self.assertIn('a.js', s['stop']); self.refused(self.do, 'merge'); self.assertEqual((self.at / 'cache.log').read_text(), 'mine, and ignored\n')
        for p in ('new', 'sub', 'cache.log'): (self.at / p).unlink()
        self.git(self.at, 'checkout', 'a.js'); self.b.put(self.at, {'b.js': 'x\n'}); self.git(self.at, 'add', 'b.js'); self.assertIn('ready to commit', self.see('merge')['stop'])
    def test_refused_by_a_hook_leaves_nothing_half(self):
        self.b.save(self.mine, {'a.js': 'x\n'}); self.b.save(self.at, {'c': 'c\n'}); self.b.put(self.at, {'b.js': 'open\n'}); self.hook('pre-merge-commit', 'echo no; exit 1\n'); before = self.read(self.at), self.head(self.at); e = self.refused(self.do, 'merge'); self.assertIn('no', e.detail); self.assertEqual((self.read(self.at), self.head(self.at)), before); self.assertIsNone(repo.status(self.at)['half'])
    def test_private_file_in_the_agents_commits(self):
        self.b.save(self.mine, {'key.pem': 'hunter\n'}); self.b.save(self.mine, {'key.pem': None, 'x': 'x\n'}); s = self.see('merge'); self.assertEqual(s['facts']['secrets'], ['key.pem']); self.assertIn('private', s['stop']); self.assertNotIn('hunter', json.dumps(s))
    def test_commits_from_github(self):
        other = self.b.root / 'other'; self.git(self.b.root, 'clone', '-q', self.at, other); new = self.b.save(other, {'gh': 'g\n'}, 'From there'); self.git(self.at, 'fetch', '-q', other, 'main'); body = {'commit': new, 'label': 'main on GitHub'}; s = self.see('merge', body); self.assertEqual((s['facts']['how'], s['stop'], s['facts']['label']), ('forward', None, 'main on GitHub')); self.b.put(self.at, {'b.js': 'open\n'}); self.assertEqual(self.do('merge', body)['commit'], new)
        self.b.put(self.at, {'b.js': 'b\n'}); self.b.save(self.at, {'here': 'h\n'}); new = self.b.save(other, {'gh': 'g2\n'}); self.git(self.at, 'fetch', '-q', other, 'main'); body = {'commit': new, 'label': 'main on GitHub'}; self.assertEqual(self.see('merge', body)['facts']['how'], 'merge'); self.do('merge', body); self.assertEqual(self.git(self.at, 'log', '-1', '--format=%s'), 'Merge main on GitHub'); self.refused(self.see, 'merge', {'commit': 'f' * 40}, status=404); self.refused(self.see, 'merge', {'commit': '--help'}, status=404)
    def test_looking_runs_no_merge_program(self):
        self.b.save(self.at, {'.gitattributes': '*.js merge=bad\n'}); self.git(self.mine, 'merge', '-q', 'main'); self.git(self.at, 'config', 'merge.bad.driver', f'{self.b.trap("driver", False)}'); self.b.save(self.mine, {'a.js': 'agent\ntwo\nthree\n'}); self.b.save(self.at, {'a.js': 'one\ntwo\nmain\n'}); s = self.see('merge'); self.assertEqual(self.b.ran(), []); self.assertIn('merge program bad', s['facts']['programs']['names']); self.git(self.at, 'merge', '-q', 'worktree-koi-aaaaaa', ok=False); self.assertEqual(self.b.ran(), ['driver'], 'the trap works')
    def test_an_agent_without_its_own_copy(self): self.p = self.b.project(self.at, a1=self.at); self.assertIn('itself', str(self.refused(self.see, 'merge')))


class Undo(Case):
    def test_all_or_one(self):
        self.b.save(self.mine, {'done': 'd\n'}); self.git(self.mine, 'mv', 'b.js', 'moved.js'); self.b.put(self.mine, {'a.js': 'x\n', 'deep/er/new': 'n\n', '.env': 'KEY=mine\n'}); (self.mine / 'a.js').chmod(0o755); s = self.see('undo'); json.dumps(s); self.assertEqual([f['path'] for f in s['facts']['files']], ['a.js', 'deep/er/new', 'done', 'moved.js']); self.assertEqual((s['facts']['cannot'], s['facts']['own']), (['.env'], True)); got = self.do('undo', seen=s['seen'], files=['a.js']); self.assertEqual((got['undone'], got['left'], got['backup']), (['a.js'], [], 1)); self.assertEqual(((self.mine / 'a.js').read_text(), (self.mine / 'a.js').stat().st_mode & 0o100), ('one\ntwo\nthree\n', 0))
        got = self.do('undo'); self.assertEqual(got['backup'], 2); self.assertEqual(self.read(self.mine), {'a.js': 'one\ntwo\nthree\n', 'b.js': 'b\n', '.env': 'KEY=mine\n'}); self.assertFalse((self.mine / 'deep').exists()); self.assertIn('nothing to undo', self.see('undo')['stop']); self.assertFalse(list(self.mine.glob('.koi*'))); self.refused(self.do, 'undo', files=['.env'])
    def test_what_was_staged_goes_too(self):
        self.b.put(self.mine, {'a.js': 'x\n', 'new': 'n\n'}); self.git(self.mine, 'rm', '-q', 'b.js'); self.git(self.mine, 'add', 'a.js', 'new'); self.do('undo'); self.assertEqual(self.git(self.mine, 'status', '-s'), '')
        self.b.put(self.mine, {'a.js': 'staged only\n'}); self.git(self.mine, 'add', 'a.js'); self.b.put(self.mine, {'a.js': 'later\n'}); self.do('undo'); self.assertEqual((self.mine / 'a.js').read_text(), 'one\ntwo\nthree\n'); self.assertEqual(self.git(self.mine, 'show', ':a.js'), 'staged only', 'it is in no backup, so it stays staged')
    def test_edited_after_look_is_left(self):
        self.b.put(self.mine, {'a.js': 'x\n', 'b.js': 'y\n', 'new': 'n\n'}); s = self.see('undo'); self.b.put(self.mine, {'b.js': 'my edit\n', 'other': 'o\n'}); got = self.do('undo', seen=s['seen']); self.assertEqual((got['undone'], [x['path'] for x in got['left']]), (['a.js', 'new'], ['b.js'])); self.assertIn('edited', got['left'][0]['why']); self.assertEqual(self.read(self.mine), {'a.js': 'one\ntwo\nthree\n', 'b.js': 'my edit\n', 'other': 'o\n', '.env': 'KEY=old-hunter\n'})
        s = self.see('undo', self.me); self.b.put(self.mine, {'b.js': 'again\n', 'other': 'oo\n'}); self.changed(self.do, 'undo', seen=s['seen']); s = self.see('undo'); change._shown.clear(); self.b.put(self.mine, {'b.js': 'z\n'}); self.changed(self.do, 'undo', seen=s['seen'])
    def test_edited_in_the_last_moment_is_left(self):
        """While the backup is being made."""
        self.b.put(self.mine, {'a.js': 'x\n', 'b.js': 'y\n'}); real = change.backup
        def slow(*a): n = real(*a); self.b.put(self.mine, {'b.js': 'Y\n'}); return n
        with mock.patch.object(change, 'backup', slow): got = self.do('undo')
        self.assertEqual((got['undone'], [x['path'] for x in got['left']]), (['a.js'], ['b.js'])); self.assertEqual((self.mine / 'b.js').read_text(), 'Y\n')
    def test_a_folder_that_became_a_link(self):
        out = self.b.root / 'outside'; out.mkdir(); self.b.save(self.mine, {'d/x': 'x\n', 'f/y': 'y\n'}); self.git(self.at, 'merge', '-q', 'worktree-koi-aaaaaa'); self.b.save(self.mine, {'z': 'z\n'}); self.b.put(self.mine, {'d/x': None, 'f/y': None}); (self.mine / 'd').rmdir(); (self.mine / 'd').symlink_to(out); (self.mine / 'f').rmdir(); self.b.put(self.mine, {'f': 'file now\n'}); got = self.do('undo', files=['d/x', 'f', 'f/y']); self.assertEqual(got['undone'], ['f', 'f/y']); self.assertEqual([x['path'] for x in got['left']], ['d/x']); self.assertEqual(list(out.iterdir()), []); self.do('undo'); self.assertEqual((self.mine / 'd/x').read_text(), 'x\n'); self.assertEqual(list(out.iterdir()), [])
    def test_backup_survives_gc(self):
        self.b.save(self.mine, {'a.js': 'agent\n', 'c': 'c\n'}); self.b.put(self.mine, {'b.js': 'open\n'}); self.do('undo'); self.git(self.at, 'worktree', 'remove', '--force', self.mine); self.git(self.at, 'branch', '-D', 'worktree-koi-aaaaaa'); self.git(self.at, 'reflog', 'expire', '--expire=now', '--all'); self.git(self.at, 'gc', '-q', '--prune=now'); shutil.rmtree(self.b.state / 'review'); box = self.b.state / 'undo/p1.git'; self.assertEqual([self.git(box, 'show', f'refs/koi/undo/1:{p}') for p in ('a.js', 'b.js', 'c')], ['agent', 'open', 'c']); self.git(box, 'fsck', '--full', '--strict'); self.assertEqual(box.stat().st_mode & 0o777, 0o700)
        got = change.undone(self.p); self.assertEqual((got['backups'][0]['files'], got['backups'][0]['back'], got['bytes'] > 100), (['a.js', 'b.js', 'c'], 1, True)); self.refused(self.see, 'undo', {'back': 1}, status=410)
    def test_env_is_not_in_the_backup(self):
        self.b.put(self.mine, {'.env': 'KEY=new-hunter\n', 'x.pem': 'hunter\n', 'a.js': 'x\n'}); self.git(self.mine, 'add', '-A'); self.do('undo'); box = self.b.state / 'undo/p1.git'; self.assertEqual(self.git(box, 'ls-tree', '-r', '--name-only', 'refs/koi/undo/1').split(), ['a.js', 'b.js']); self.assertNotIn('hunter', self.git(box, 'cat-file', '--batch-all-objects', '--batch')); self.assertEqual((self.mine / '.env').read_text(), 'KEY=new-hunter\n')
    def test_full_disk_undoes_nothing(self):
        self.b.put(self.mine, {'a.js': 'x\n', 'big': os.urandom(300000)}); s = self.see('undo'); before = self.read_all()
        with mock.patch('shutil.disk_usage', return_value=mock.Mock(free=0)): self.refused(self.do, 'undo', seen=s['seen'], status=507)
        self.assertEqual(self.read_all(), before); (self.b.state / 'undo/p1.git').exists() and shutil.rmtree(self.b.state / 'undo/p1.git')
        real = repo.run
        for part in ('pack-objects', 'commit-tree', 'rev-list', 'update-ref', 'checkout-index'):
            def failing(args, *a, **k):
                if part in args and (part in ('pack-objects', 'checkout-index') or 'undo' in str(a[0] if a else '')): return subprocess.CompletedProcess(args, 128, '', 'fatal: write error: No space left on device')
                return real(args, *a, **k)
            with self.subTest(part), mock.patch.object(repo, 'run', failing): self.refused(self.do, 'undo', seen=self.see('undo')['seen'], status=507); self.assertEqual(self.read_all(), before); self.assertFalse(list(self.mine.glob('.koi*')))
    def read_all(self): return {p: p.read_bytes() for p in self.mine.rglob('*') if p.is_file()}
    def test_a_really_full_disk(self):
        """A tiny disk of its own, where this system lets us make one."""
        self.b.put(self.mine, {'a.js': 'x\n', 'big': os.urandom(3000000)}); small = self.b.state / 'undo'; small.mkdir(); before = self.read_all(); code = f'''
import sys; sys.path[:0] = [{str(Path(change.__file__).parent)!r}, {str(Path(__file__).parent.parent)!r}]
import change, repo; repo.ROOM = 0; p = repo.Project('p1', {str(self.at)!r}, {str(self.b.state)!r}, dict, lambda how: how({{}}), lambda i: repo.Agent('a1', {str(self.mine)!r}))
try: change.go(p, 'undo', {{'agent': 'a1'}}, change.look(p, 'undo', {{'agent': 'a1'}})['seen'])
except repo.Refused as e: print(e.status, e)'''
        done = subprocess.run(['unshare', '-rm', 'sh', '-c', 'mount -t tmpfs -o size=1m x "$1" || exit 77; exec "$2" -c "$3"', 'sh', small, sys.executable, code], capture_output=True, text=True) if shutil.which('unshare') else None
        if not done or done.returncode == 77 or 'unshare' in done.stderr: self.skipTest('this system can’t make a small disk')
        self.assertIn('507', done.stdout, done.stderr); self.assertIn('Nothing was undone', done.stdout); self.assertEqual(self.read_all(), before)
    def test_get_it_back(self):
        self.b.put(self.mine, {'a.js': 'agent\n', 'new/x': 'n\n', 'b.js': None}); (self.mine / 'l').symlink_to('/nowhere'); was = self.read(self.mine); self.do('undo'); s = self.see('undo', {'back': 1}); self.assertEqual({f['path']: f['is'] for f in s['facts']['files']}, dict.fromkeys(('a.js', 'b.js', 'l', 'new/x'), 'ready')); self.b.put(self.mine, {'c': 'c\n'}); got = self.do('undo', {'back': 1}, seen=s['seen']); self.assertEqual((got['returned'], got['left']), (['a.js', 'b.js', 'l', 'new/x'], [])); self.assertEqual(self.read(self.mine), {**was, 'c': 'c\n'}); self.assertEqual(os.readlink(self.mine / 'l'), '/nowhere'); self.assertIn('back already', self.see('undo', {'back': 1})['stop'])
        self.do('undo'); self.b.put(self.mine, {'a.js': 'mine\n'}); s = self.see('undo', {'back': 2}); self.b.put(self.mine, {'b.js': 'mine\n'}); self.changed(self.do, 'undo', {'back': 2}, seen=s['seen']); got = self.do('undo', {'back': 2}); self.assertEqual([x['path'] for x in got['left']], ['a.js', 'b.js']); self.assertEqual((self.mine / 'a.js').read_text(), 'mine\n'); self.refused(self.see, 'undo', {'back': 9}, status=404); self.refused(self.see, 'undo', {'back': '../x'}, status=404)
    def test_line_ends_and_filters_come_back_as_git_writes_them(self):
        self.b.save(self.at, {'.gitattributes': '*.txt text eol=crlf\n*.up filter=up\n', 'x.txt': 'a\r\nb\r\n'}); self.git(self.at, 'config', 'filter.up.clean', 'tr a-z A-Z'); self.git(self.at, 'config', 'filter.up.smudge', 'tr A-Z a-z'); self.b.save(self.at, {'y.up': 'abc\n'}); self.git(self.mine, 'merge', '-q', 'main'); self.b.put(self.mine, {'x.txt': 'z\r\n', 'y.up': 'zz\n'}); s = self.see('undo'); self.assertIn('filter up', s['facts']['programs']['names']); self.do('undo', seen=s['seen'], files=['x.txt', 'y.up']); self.assertEqual(((self.mine / 'x.txt').read_bytes(), (self.mine / 'y.up').read_text()), (b'a\r\nb\r\n', 'abc\n'))
    def test_undo_a_merge_and_merge_again_brings_all_back(self):
        self.b.save(self.mine, {'a.js': 'agent\n', 'new': 'n\n'}, 'Work'); merged = self.do('merge')['commit']; self.b.put(self.at, {'open': 'mine\n'}); s = self.see('undo', {'commit': merged}); self.assertEqual((s['stop'], s['facts']['kind'], [f['path'] for f in s['facts']['files']]), (None, 'merge', ['a.js', 'new'])); self.do('undo', {'commit': merged}); self.assertEqual(self.read(self.at), {'a.js': 'one\ntwo\nthree\n', 'b.js': 'b\n', '.env': 'KEY=old-hunter\n', 'open': 'mine\n'}); self.assertIn('undid this one already', self.see('undo', {'commit': merged})['stop']); json.dumps(self.b.saved)
        s = self.see('merge'); self.assertEqual((s['stop'], len(s['facts']['back']), s['facts']['count']), (None, 1, 0)); self.b.save(self.mine, {'b.js': 'more\n'}, 'More'); s = self.see('merge'); self.assertEqual((s['stop'], [f['path'] for f in s['facts']['files']], len(s['facts']['back'])), (None, ['a.js', 'b.js', 'new'], 1)); got = self.do('merge', seen=s['seen']); self.assertEqual((got['changed'], len(got['back'])), ([], 1)); self.assertEqual(self.read(self.at), {'a.js': 'agent\n', 'new': 'n\n', 'b.js': 'more\n', '.env': 'KEY=old-hunter\n', 'open': 'mine\n'}); self.assertEqual(self.see('merge')['facts']['back'], [])
    def test_merge_again_without_new_work(self): self.b.save(self.mine, {'a.js': 'agent\n'}); merged = self.do('merge')['commit']; self.do('undo', {'commit': merged}); got = self.do('merge'); self.assertEqual((self.at / 'a.js').read_text(), 'agent\n'); self.assertEqual(got['changed'], []); self.assertIn('nothing new', self.see('merge')['stop'])
    def test_brought_back_in_a_terminal(self):
        self.b.save(self.mine, {'a.js': 'agent\n'}); merged = self.do('merge')['commit']; by = self.do('undo', {'commit': merged})['commit']; self.git(self.at, 'revert', '--no-edit', by); self.b.save(self.mine, {'n': 'n\n'}); s = self.see('merge'); self.assertEqual((s['stop'], s['facts']['back'], [f['path'] for f in s['facts']['files']]), (None, [], ['n'])); self.assertEqual(self.do('merge')['changed'], [])
    def test_an_agent_that_started_again_is_not_undone(self): self.b.put(self.mine, {'a.js': 'x\n', 'b.js': 'y\n'}); s = self.see('undo'); self.b.put(self.mine, {'a.js': 'z\n'}); self.a.busy = True; self.assertIn('working', self.changed(self.do, 'undo', seen=s['seen']).stop); self.assertEqual((self.mine / 'b.js').read_text(), 'y\n')
    def test_undo_of_an_undo(self): c = self.b.save(self.at, {'a.js': 'x\n'}); by = self.do('undo', {'commit': c})['commit']; self.do('undo', {'commit': by}); self.assertEqual((self.at / 'a.js').read_text(), 'x\n'); self.assertTrue(self.b.saved['undone'][0]['back']); self.assertEqual(len(self.b.saved['undone']), 1)
    def test_undo_a_commit_that_does_not_fit(self):
        c = self.b.save(self.at, {'a.js': 'x\n'}); self.b.save(self.at, {'a.js': 'y\n'}); s = self.see('undo', {'commit': c}); self.assertIn('Newer work', s['stop']); self.refused(self.do, 'undo', {'commit': c}); self.b.put(self.at, {'b.js': 'mine\n'}); c = self.b.save(self.at, {'c': 'c\n'}, 'More', 'c'); hook = self.hook('prepare-commit-msg', 'exit 1\n'); before = self.read(self.at), self.head(self.at); self.refused(self.do, 'undo', {'commit': c}); self.assertEqual((self.read(self.at), self.head(self.at)), before); self.assertIsNone(repo.status(self.at)['half']); hook.unlink(); first = self.git(self.at, 'rev-list', '--max-parents=0', 'HEAD'); self.assertIn('first commit', self.see('undo', {'commit': first})['stop']); self.b.save(self.mine, {'q': 'q\n'}); self.refused(self.see, 'undo', {'commit': self.head(self.mine)}, status=404)
    def test_a_working_agent_is_not_undone(self): self.b.put(self.mine, {'a.js': 'x\n'}); self.a.busy = True; self.assertIn('still working', self.see('undo')['stop']); self.refused(self.do, 'undo')


class TurnOn(Case):
    def setUp(self): super().setUp(); self.new = self.b.root / 'plain'; self.new.mkdir(); self.p = self.b.project(self.new, 'p3')
    def test_first_commit_without_secrets(self):
        self.b.put(self.new, {'a': 'a\n', '.env': 'KEY=hunter\n', 'node_modules/x': 'x\n', '.gitignore': '*.log', 'x.log': 'l\n', '-f': 'f\n'}); s = self.see('git', {}); self.assertEqual((s['stop'], s['facts']['files']), (None, ['-f', '.gitignore', 'a'])); seen = s['seen']; self.b.put(self.new, {'b': 'b\n'}); self.changed(self.do, 'git', {}, seen=seen); self.assertFalse((self.new / '.git').exists()); self.do('git', {}); self.assertEqual(self.git(self.new, 'ls-files').split(), ['-f', '.gitignore', 'a', 'b']); self.assertEqual((self.git(self.new, 'status', '-s'), self.git(self.new, 'branch', '--show-current')), ('', 'main')); self.assertTrue((self.new / '.gitignore').read_text().startswith('*.log\n.env\n')); self.refused(self.see, 'git', {})
    def test_a_refused_commit_leaves_the_folder_as_it_was(self):
        self.b.put(self.new, {'a': 'a\n'}); hooks = self.b.root / 'hooks'; self.b.put(hooks, {'pre-commit': '#!/bin/sh\nexit 1\n'}); (hooks / 'pre-commit').chmod(0o755); self.git(self.at, 'config', '--global', 'core.hooksPath', hooks); self.refused(self.do, 'git', {}); self.assertEqual([p.name for p in self.new.iterdir()], ['a'])
    def failing(self, script): self.b.put(self.new, {'a': 'a\n', '.gitignore': '*.log\n'}); hooks = self.b.root / 'hooks'; self.b.put(hooks, {'pre-commit': script}); (hooks / 'pre-commit').chmod(0o755); self.git(self.at, 'config', '--global', 'core.hooksPath', hooks); return str(self.refused(self.do, 'git', {}))
    def test_an_edit_made_meanwhile_stays(self): self.failing('#!/bin/sh\necho mine >> .gitignore\nexit 1\n'); words = (self.new / '.gitignore').read_text(); self.assertTrue(words.startswith('*.log\n') and words.endswith('mine\n')); self.assertFalse((self.new / '.git').exists())
    def test_a_commit_made_meanwhile_stays(self):
        said = self.failing('#!/bin/sh\n[ -e .git/once ] && exit 0\ntouch .git/once\nunset GIT_INDEX_FILE\ncp a b; GIT_INDEX_FILE=.git/i2 git add b; GIT_INDEX_FILE=.git/i2 git commit -qm "work of the agent"; exit 1\n'); self.assertEqual(self.git(self.new, 'log', '--format=%s'), 'work of the agent'); self.assertIn('stays on', said); self.assertIn('.env', (self.new / '.gitignore').read_text())
    def test_a_full_disk_never_empties_gitignore(self):
        self.b.put(self.new, {'a': 'a\n', '.gitignore': '*.log\n'})
        with mock.patch.object(change.os, 'replace', side_effect=OSError(28, 'No space')): self.assertRaises(OSError, self.do, 'git', {})
        self.assertEqual(((self.new / '.gitignore').read_text(), sorted(p.name for p in self.new.iterdir())), ('*.log\n', ['.gitignore', 'a']))
    def test_not_inside_another_project(self): (self.at / 'sub').mkdir(); self.p = self.b.project(self.at / 'sub', 'p4'); self.assertIn('bigger Git project', str(self.refused(self.see, 'git', {})))


class Source(unittest.TestCase):
    def test_never_forces(self):
        for name in ('repo', 'review', 'run', 'change'): words = (Path(change.__file__).parent / f'{name}.py').read_text(); self.assertNotRegex(words, r"'(--force|-f|--hard|--no-verify|--mirror|push|filter-branch|stash|--amend)'|'reset'(?!, '--merge')", name)


if __name__ == '__main__': unittest.main()
