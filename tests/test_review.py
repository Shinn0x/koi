import json, os, subprocess, sys, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import repo, review
from tests.gitbox import Box
from tests.pace import SLOW


class Case(unittest.TestCase):
    def setUp(self): self.b = Box(self); self.addCleanup(review._seen.clear)
    def pair(self, files=None):
        """A project, and an agent in its own copy."""
        self.at = self.b.make(files or {'a.js': 'one\ntwo\nthree\n'}); self.mine = self.b.copy(self.at); self.p = self.b.project(self.at, a1=self.mine); self.a = self.p.agent('a1')
    def files(self, **k): self.last = review.changes(self.p, self.a, **k); return {f['path']: f for f in self.last['files']}
    def lines(self, path, **k): return [''.join((r[0], r[3])) for r in review.file(self.p, self.a, self.last['state'], path, **k)['rows']]
    def refused(self, status, call, *a, **k):
        with self.assertRaises(repo.Refused) as e: call(*a, **k)
        self.assertEqual(e.exception.status, status, str(e.exception)); return str(e.exception)
    def everything(self):
        """All that Koi keeps, as one heap of bytes, with git's objects unpacked."""
        out = b''
        for p in self.b.state.rglob('*'):
            if p.is_file(): out += p.read_bytes()
        for s in self.b.state.rglob('*.git'):
            if (s / 'objects').is_dir(): out += subprocess.run(['git', '--git-dir', s, 'cat-file', '--batch-all-objects', '--batch'], capture_output=True).stdout
        return out


class Changes(Case):
    def test_committed_open_and_new_together(self):
        self.pair(); self.b.save(self.mine, {'done.js': 'x\n'}); self.b.put(self.mine, {'a.js': 'one\n2\nthree\n', 'new.js': 'n\nm\n', 'debug.log': 'x'}); self.b.put(self.at, {'.git/info/exclude': '*.log\n'}); f = self.files()
        self.assertEqual({p: (x['is'], x['add'], x['cut'], x['kind']) for p, x in f.items()}, {'a.js': ('changed', 1, 1, 'code'), 'done.js': ('new', 1, 0, 'code'), 'new.js': ('new', 2, 0, 'code')}); self.assertEqual((self.last['add'], self.last['cut'], self.last['own'], self.last['into'], self.last['branch']), (4, 1, True, 'main', 'worktree-koi-aaaaaa')); self.assertEqual(self.last['from'], self.b.git(self.at, 'rev-parse', 'HEAD'))
        self.assertEqual(self.lines('a.js'), [' one', '-two', '+2', ' three']); self.assertEqual(review.file(self.p, self.a, self.last['state'], 'a.js')['rows'][1:3], [['-', 2, None, 'two'], ['+', None, 2, '2']])
        state = self.last['state']; self.files(); self.assertEqual(self.last['state'], state); self.b.save(self.mine); self.files(); self.assertEqual(self.last['state'], state, 'a commit of the same files is the same state'); self.b.put(self.mine, {'new.js': 'z'}); self.files(); self.assertNotEqual(self.last['state'], state)
    def test_main_taken_in_is_not_the_agents(self):
        self.pair(); self.b.save(self.mine, {'mine.js': 'x\n'}); self.b.save(self.at, {'main.js': 'y\n'}); self.assertEqual(list(self.files()), ['mine.js']); state = self.last['state']; self.b.git(self.mine, 'merge', '-q', 'main'); self.assertEqual(list(self.files()), ['mine.js'])
        self.b.put(self.mine, {'mine.js': 'xx\n'}); self.assertEqual(list(self.files(since=state)), ['mine.js'], 'since my review leaves main out too')
    def test_an_agent_in_the_projects_folder(self):
        at = self.b.make(); self.p = self.b.project(at, a1=repo.Agent('a1', str(at), base=self.b.git(at, 'rev-parse', 'HEAD'))); self.a = self.p.agent('a1'); self.b.save(at, {'x': 'x\n'}); self.b.put(at, {'y': 'y\n'}); self.assertEqual(list(self.files()), ['x', 'y']); self.assertFalse(self.last['own']); self.a.base = 'nonsense'; self.assertEqual(list(self.files()), ['y'])
        new = self.b.root / 'new'; new.mkdir(); self.b.git(new, 'init', '-q'); self.b.put(new, {'x': 'x\n'}); self.p = self.b.project(new, 'p2', a1=new); self.a = self.p.agent('a1'); self.assertEqual(self.files()['x']['is'], 'new')
        plain = self.b.root / 'plain'; plain.mkdir(); self.p = self.b.project(plain, 'p3', a1=plain)
        with self.assertRaises(repo.NoGit) as e: review.changes(self.p, self.p.agent('a1'))
        self.assertEqual((e.exception.status, e.exception.more), (409, {'why': 'nogit'}))
    def test_rename(self):
        self.pair({'prices.js': 'a\nb\nc\nd\ne\nf\n', 'same.js': 'q\nw\n', 'sub/x': 'x\ny\n'}); self.b.git(self.mine, 'mv', 'prices.js', 'cost.js'); (self.mine / 'same.js').rename(self.mine / 'other name\n.js'); self.b.put(self.mine, {'cost.js': 'a\nb\nc\nd\ne\nF\n'}); f = self.files()
        self.assertEqual({p: (x['is'], x['was'], x['add'], x['cut']) for p, x in f.items()}, {'cost.js': ('moved', 'prices.js', 1, 1), 'other name\n.js': ('moved', 'same.js', 0, 0)}); self.assertEqual(self.lines('cost.js')[-2:], ['-f', '+F']); self.assertEqual(self.lines('other name\n.js'), [' q', ' w'])
    def test_hidden_by_attributes_is_shown(self):
        self.pair({'a.js': 'one\n', '.gitattributes': 'a.js -diff\n*.x binary\n', 'b.x': '1\n'}); self.b.put(self.mine, {'a.js': 'evil\nmore\n', 'b.x': '2\n'}); self.assertIn('Binary', self.b.git(self.mine, 'diff')); f = self.files(); self.assertEqual((f['a.js']['add'], f['a.js']['cut'], f['a.js']['kind'], f['b.x']['kind']), (2, 1, 'code', 'code')); self.assertEqual(self.lines('a.js'), ['-one', '+evil', '+more'])
    def test_hidden_by_gits_own_marks_is_shown(self):
        self.pair({'a': '1\n', 'b': '1\n'}); self.b.git(self.mine, 'update-index', '--assume-unchanged', 'a'); self.b.git(self.mine, 'update-index', '--skip-worktree', 'b'); self.b.put(self.mine, {'a': '2\n', 'b': '2\n'}); self.assertEqual(self.b.git(self.mine, 'status', '-s'), ''); self.assertEqual(list(self.files()), ['a', 'b'])
    def test_hidden_by_a_mark_and_the_same_time_is_shown(self):
        """Git compares whole seconds, and never looks into a file with such a mark. So a change of the same size in the same second stays hidden, also after the mark is gone."""
        self.pair({'a': '1\n', 'b': '1\n', '.env': 'K=1\n'}); self.b.git(self.at, 'config', 'core.trustctime', 'false'); [os.utime(self.mine / p, (9e8, 9e8)) for p in ('a', 'b', '.env')]; self.b.git(self.mine, 'update-index', '--refresh'); self.b.git(self.mine, 'update-index', '--assume-unchanged', 'a', '.env'); self.b.git(self.mine, 'update-index', '--skip-worktree', 'b'); index = self.b.git(self.mine, 'rev-parse', '--git-path', 'index'); os.utime(index, (9e8, 9e8))
        for p in 'ab': (self.mine / p).write_text('2\n'); os.utime(self.mine / p, (9e8, 9e8))
        self.b.git(self.mine, 'status')  # it writes git's list anew, now later than the files
        self.assertEqual(list(self.files()), ['a', 'b'])
    def test_quick_change_of_the_same_size_is_seen(self):
        self.pair(); 
        for i in range(5): self.b.save(self.mine, {'a.js': f'{i}\n'}); (self.mine / 'a.js').write_text(f'{i + 5}\n'); self.files(); self.assertEqual(self.lines('a.js')[-1], f'+{i + 5}')
    def test_secret_name_old_and_new(self):
        self.pair({'.env': 'KEY=old-hunter\nB=1\nC=2\n', 'keys/x.pem': 'pem-hunter\n', '.env.example': 'KEY=\n', 'gone.key': 'gone-hunter\n', 'a': 'a\n'}); m = self.mine; self.b.git(m, 'mv', '.env', 'config.txt'); self.b.put(m, {'gone.key': None, '.env.local': 'new-hunter\n', '.env.example': 'KEY=x\n', 'keys/x.pem': 'other-hunter\n'}); (m / 'copy.txt').write_text('pem-hunter\n'); f = self.files()
        self.assertEqual({p: (x['is'], x['kind']) for p, x in f.items()}, {'.env': ('gone', 'secret'), 'config.txt': ('new', 'secret'), 'gone.key': ('gone', 'secret'), '.env.local': ('new', 'secret'), 'keys/x.pem': ('changed', 'secret'), 'copy.txt': ('new', 'secret'), '.env.example': ('changed', 'code')})
        for p in f: got = json.dumps(review.file(self.p, self.a, self.last['state'], p)); self.assertNotIn('hunter', got)
        self.assertNotIn('hunter', json.dumps(self.last)); self.assertNotIn(b'hunter', self.everything()); self.assertEqual([f['.env'][k] for k in ('add', 'cut', 'sizes')], [None, None, [None, None]])
    def test_secret_unchanged_or_ignored_is_quiet(self):
        self.pair({'.env': 'K=1\n', '.gitignore': '.env.local\n', 'empty.key': ''}); self.b.put(self.mine, {'.env.local': 'x', 'other': ''}); self.assertEqual({p: x['kind'] for p, x in self.files().items()}, {'other': 'code'})
    def test_link_not_followed(self):
        out = self.b.root / 'private.txt'; out.write_text('outside-hunter\n'); self.pair({'d/x': 'x\n', 'f': 'f\n'}); m = self.mine; (m / 'l').symlink_to(out); (m / 'f').unlink(); (m / 'f').symlink_to('/etc/passwd'); self.b.put(m, {'d/x': None}); (m / 'd').rmdir(); (m / 'd').symlink_to(self.b.home); self.b.put(self.b.home, {'x': 'outside-hunter'}); f = self.files()
        self.assertEqual({p: (x['is'], x['kind']) for p, x in f.items()}, {'l': ('new', 'link'), 'f': ('changed', 'link'), 'd': ('new', 'link'), 'd/x': ('gone', 'code')}); self.assertEqual(review.file(self.p, self.a, self.last['state'], 'l')['link'], [None, {'target': str(out)}]); self.assertEqual(review.file(self.p, self.a, self.last['state'], 'f')['link'], [{'file': True}, {'target': '/etc/passwd'}]); self.assertNotIn(b'outside-hunter', self.everything())
    def test_repository_inside(self):
        self.pair(); inner = self.mine / 'inner'; inner.mkdir(); self.b.git(inner, 'init', '-q'); (self.mine / 'bare').mkdir(); self.b.git(self.mine / 'bare', 'init', '-q'); self.assertEqual(list(self.files()), []); head = self.b.save(inner, {'x': 'x\n'}); f = self.files(); self.assertEqual({p: x['kind'] for p, x in f.items()}, {'inner': 'link'}); self.assertEqual(review.file(self.p, self.a, self.last['state'], 'inner')['link'], [None, {'commit': head}])
        self.b.hostile(inner); self.b.git(self.mine, 'add', 'inner', ok=False); self.b.git(self.mine, 'commit', '-qm', 'x'); self.b.save(inner, {'x': 'y\n'}); self.b.put(inner, {'x': 'z\n'}); self.b.fired.unlink(missing_ok=True); self.assertEqual(list(self.files()), ['inner']); self.assertEqual(self.b.ran(), [])
    def test_strange_things_in_the_folder(self):
        self.pair({'a/b': 'x\n', 'c': 'c\n', 'p': 'p\n'}); m = self.mine; self.b.put(m, {'a/b': None, 'c': None, 'p': None}); (m / 'a').rmdir(); self.b.put(m, {'a': 'now a file\n', 'c/d': 'now a folder\n', '-x *[a]': 'dash\n', ':(top)y': 'y\n'}); os.mkfifo(m / 'p'); os.mkfifo(m / 'q'); self.assertEqual({p: x['is'] for p, x in self.files().items()}, {'a': 'new', 'a/b': 'gone', 'c': 'gone', 'c/d': 'new', 'p': 'gone', '-x *[a]': 'new', ':(top)y': 'new'}); self.assertEqual(self.lines('-x *[a]'), ['+dash'])
    def test_in_the_middle_of_a_merge(self):
        self.pair(); self.b.save(self.at, {'a.js': 'main\n'}); self.b.save(self.mine, {'a.js': 'mine\n'}); self.b.git(self.mine, 'merge', 'main', ok=False); self.files(); self.assertIn('+<<<<<<< HEAD', self.lines('a.js'))
    def test_kinds(self):
        self.pair({'run.sh': 'x\n'}); (self.mine / 'run.sh').chmod(0o755); long = 'x\n' * 5001
        self.b.put(self.mine, {'package-lock.json': '{}\n', 'dist/a.js': 'x\n', 'a.min.css': 'x\n', 'wide.js': 'x' * 5001, 'p.png': b'\x89PNG\0', 'i.svg': '<svg onload="x"/>\n', 'b.bin': b'a\0b', 'big.txt': long, 'huge.txt': 'yyyyyyy\n' * 140000, 'huge.bin': b'\0' * 1100000, 'x.test.js': 'x\n', 'tests/a.js': 'x\n', 'crlf.txt': 'a\r\n', 'trick.js': 'if (a\u202e b\u200b) {}\n'}); f = self.files()
        self.assertEqual({p: x['kind'] for p, x in f.items()}, {'run.sh': 'code', 'package-lock.json': 'made', 'dist/a.js': 'made', 'a.min.css': 'made', 'wide.js': 'made', 'p.png': 'image', 'i.svg': 'image', 'b.bin': 'binary', 'big.txt': 'big', 'huge.txt': 'big', 'huge.bin': 'binary', 'x.test.js': 'test', 'tests/a.js': 'test', 'crlf.txt': 'code', 'trick.js': 'code'})
        self.assertEqual((f['run.sh']['run'], f['trick.js']['hidden'], f['b.bin']['add'], f['huge.bin']['sizes'], self.last['made']['add']), ('on', 2, None, [None, 1100000], 4)); s = self.last['state']; v = review.file(self.p, self.a, s, 'big.txt'); self.assertEqual((v['rows'], v['more']), (None, True)); v = review.file(self.p, self.a, s, 'big.txt', long=True); self.assertEqual((len(v['rows']), v['more']), (5000, True)); self.assertEqual(self.lines('run.sh'), [' x'])
        self.assertEqual(review.picture(self.p, self.a, s, 'p.png'), ('image/png', b'\x89PNG\0')); self.refused(404, review.picture, self.p, self.a, s, 'p.png', 'old'); self.refused(404, review.picture, self.p, self.a, s, 'run.sh'); self.refused(404, review.file, self.p, self.a, s, 'not/there'); self.refused(410, review.file, self.p, self.a, 'f' * 64, 'run.sh'); self.refused(410, review.file, self.p, self.a, '../x', 'run.sh')
    def test_weaker_tests_counted(self):
        old = 'def test_a():\n    assert a == 1\n    assert b\n\ndef test_b():\n    assert c\n'; new = 'def test_a():\n    assert a == 1\n    # assert b\n\n@pytest.mark.skip\ndef test_c():\n    pass\n'; self.pair({'tests/a.py': old, 'x.test.js': "it('a', () => { expect(1) })\n", 'src.py': 'assert 1\n'}); self.b.put(self.mine, {'tests/a.py': new, 'x.test.js': "it.only('a', () => { expect(1) })\n", 'src.py': '\n', 'tests/new.js': "xit('b', x)\n"}); f = self.files()
        self.assertEqual({p: x['weaker'] for p, x in f.items()}, {'tests/a.py': {'removed': 2, 'tests': 0, 'skipped': 1}, 'x.test.js': {'removed': 0, 'tests': 0, 'skipped': 1}, 'src.py': None, 'tests/new.js': {'removed': 0, 'tests': 0, 'skipped': 1}}); self.assertIsNone(review.weaker(old, old + 'def test_d():\n    assert d\n')); self.b.put(self.mine, {'tests/a.py': None}); self.assertEqual(self.files()['tests/a.py']['weaker'], {'removed': 3, 'tests': 2, 'skipped': 0})
    def test_20000_files_under_two_seconds(self):
        files = {f'd{i // 200}/f{i}.txt': f'{i}\n' for i in range(20000)}; self.at = self.b.make(files); self.p = self.b.project(self.at, a1=self.at); self.a = self.p.agent('a1'); self.files(); self.b.put(self.at, {'d1/f200.txt': 'x\n', 'new': 'x\n'}); began = time.time(); f = self.files(); took = time.time() - began; self.assertEqual(sorted(f), ['d1/f200.txt', 'new']); self.assertLess(took, 2 * SLOW)
    def test_disk_almost_full(self):
        self.pair(); self.files(); self.b.put(self.mine, {'x': 'x'})
        with mock.patch('shutil.disk_usage', return_value=mock.Mock(free=1000)): self.refused(507, review.changes, self.p, self.a)


class Safe(Case):
    def test_reading_runs_nothing(self):
        self.pair({'a.txt': 'one\n', 'b.bad': 'two\n', '.gitattributes': '*.txt filter=bad diff=bad merge=bad\n*.bad filter=worse\n*.far filter=far\n'}); self.b.hostile(self.at); self.b.git(self.at, 'config', 'extensions.worktreeConfig', 'true'); self.b.git(self.mine, 'config', '--worktree', 'filter.own.clean', self.b.trap('worktree-clean')); self.b.put(self.mine, {'.gitattributes': '*.txt filter=bad diff=bad\n*.bad filter=worse\n*.far filter=far\n*.own filter=own\n', 'a.txt': 'ONE\n', 'b.bad': 'TWO\n', 'n.far': 'n\n', 'n.own': 'n\n'})
        self.b.git(self.mine, 'add', '-A', ok=False); self.assertLessEqual({'clean', 'process', 'included-clean', 'worktree-clean', 'config-hook'}, set(self.b.ran()), 'the traps work'); self.b.git(self.mine, 'reset', '-q', ok=False); self.b.fired.unlink(missing_ok=True); before = {p: p.read_bytes() for p in (self.at / '.git').rglob('*') if p.is_file()}
        f = self.files(); self.assertEqual(sorted(f), ['.gitattributes', 'a.txt', 'b.bad', 'n.far', 'n.own']); s = self.last['state']; [review.file(self.p, self.a, s, p) for p in f]; self.files(since=s); review.viewed(self.p, self.a, s, 'a.txt', True); review.mark(self.p, self.a, s, 'ok'); review.reviewed(self.p, self.a); self.assertEqual(self.lines('a.txt'), ['-one', '+ONE']); self.assertEqual(self.b.ran(), [])
        self.assertEqual({p: p.read_bytes() for p in (self.at / '.git').rglob('*') if p.is_file()}, before, 'the project’s .git is unchanged')
    def test_index_and_objects_unchanged(self):
        self.pair(); self.b.git(self.at, 'config', 'core.splitIndex', 'true'); self.b.put(self.mine, {'a.js': 'x\n', 'n': 'n\n'}); self.b.git(self.mine, 'add', 'n'); look = lambda: {p: p.read_bytes() for p in (self.at / '.git').rglob('*') if p.is_file()}; before = look(); self.files(); self.assertEqual(look(), before)
    def test_nothing_is_fetched(self):
        """A copy without all its objects would ask its server for the rest."""
        self.pair(); c = lambda *a: self.b.git(self.at, 'config', *a); c('remote.origin.url', f'ext::{self.b.trap("fetch", False)}'); c('protocol.ext.allow', 'always'); c('remote.origin.promisor', 'true'); c('extensions.partialClone', 'origin'); c('core.repositoryFormatVersion', '1'); id = self.b.git(self.at, 'rev-parse', 'HEAD:a.js'); (self.at / '.git/objects' / id[:2] / id[2:]).unlink(); self.b.put(self.mine, {'a.js': 'x\n'})
        self.b.git(self.at, 'cat-file', '-p', id, ok=False); self.assertEqual(self.b.ran(), ['fetch'], 'the trap works')
        try: self.files(); self.lines('a.js')
        except repo.Refused: pass
        self.assertEqual(self.b.ran(), [])
    def test_store_is_only_for_you(self):
        self.pair(); self.files(); self.assertEqual({p.stat().st_mode & 0o777 for p in (self.b.state / 'review').iterdir()}, {0o700}); self.refused(400, repo.Project, '../x', self.at, self.b.state, dict, None)


class Decided(Case):
    def test_reviewed(self):
        self.pair(); is_ = lambda: review.reviewed(self.p, self.a)['is']; self.assertEqual(is_(), 'never'); self.b.put(self.mine, {'a.js': 'x\n'}); self.files(); s = self.last['state']; review.mark(self.p, self.a, s, 'asked'); self.assertEqual(is_(), 'asked'); review.mark(self.p, self.a, s, 'ok'); self.assertEqual(is_(), 'ok'); self.b.save(self.mine); self.assertEqual(is_(), 'ok'); self.b.put(self.mine, {'a.js': 'y\n'}); self.assertEqual(is_(), 'changed'); self.refused(409, review.mark, self.p, self.a, s, 'ok'); json.dumps(self.b.saved)
        self.p.agent('a1').id = 'koi-new'; self.assertEqual(is_(), 'changed', 'it stays with the session when an agent is resumed')
    def test_viewed_goes_away_when_that_file_changes(self):
        self.pair(); self.b.put(self.mine, {'x': 'x\n', 'y': 'y\n', '.env': 'k\n'}); self.files(); s = self.last['state']; [review.viewed(self.p, self.a, s, p, True) for p in ('x', 'y', '.env')]; self.assertEqual({p: f['viewed'] for p, f in self.files().items()}, {'x': True, 'y': True, '.env': True}); self.b.put(self.mine, {'x': 'z\n'}); self.assertEqual({p: f['viewed'] for p, f in self.files().items() if p != '.env'}, {'x': False, 'y': True}); review.viewed(self.p, self.a, s, 'y', False); self.assertFalse(self.files()['y']['viewed']); self.refused(404, review.viewed, self.p, self.a, s, 'nope', True)
    def test_since_my_review(self):
        self.pair(); self.b.put(self.mine, {'a.js': 'x\n', 'b': 'b\n', 'c': 'c\n'}); self.files(); s = self.last['state']; self.b.put(self.mine, {'a.js': 'x\ny\n', 'c': None}); f = self.files(since=s); self.assertEqual({p: (x['is'], x['add'], x['cut']) for p, x in f.items()}, {'a.js': ('changed', 1, 0), 'c': ('gone', 0, 1)}); self.assertEqual(self.lines('a.js', since=s), [' x', '+y']); self.assertEqual((self.last['since'], self.last['gone']), (s, False))
        f = self.files(since='0' * 64); self.assertTrue(self.last['gone']); self.assertEqual(sorted(f), ['a.js', 'b'])
    def test_old_snapshots_go_reviewed_ones_stay(self):
        self.pair(); states = []
        for i in range(3): self.b.put(self.mine, {'a.js': f'{i}\n'}); self.files(); states.append(self.last['state'])
        review.mark(self.p, self.a, states[2], 'ok'); box = next((self.b.state / 'review').iterdir())
        for s in states[:3]: tree = self.b.git(box, 'rev-parse', f'refs/koi/state/{s}^{{tree}}'); old = subprocess.run(['git', 'commit-tree', tree, '-m', json.dumps({'base': self.last['from'], 'secrets': []})], cwd=box, env={**os.environ, 'GIT_COMMITTER_DATE': '2020-01-01T00:00:00Z', 'GIT_ALTERNATE_OBJECT_DIRECTORIES': str(self.at / '.git/objects')}, capture_output=True, text=True, check=True).stdout.strip(); self.b.git(box, 'update-ref', f'refs/koi/state/{s}', old)
        for p in (box / 'objects').rglob('*'): p.is_file() and os.utime(p, (1, 1))
        os.utime(box / 'tidied', (1, 1)); self.b.put(self.mine, {'a.js': '3\n'}); self.files(since=states[2]); self.assertFalse(self.last['gone']); self.assertEqual(self.lines('a.js', since=states[2]), ['-2', '+3']); self.files(since=states[0]); self.assertTrue(self.last['gone']); left = self.b.git(box, 'cat-file', '--batch-all-objects', '--batch-check'); self.assertNotIn(self.b.git(self.mine, 'hash-object', '--stdin', input='0\n'), left)


if __name__ == '__main__': unittest.main()
