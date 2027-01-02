import errno, json, os, stat, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, rules
from tests import test_api, test_control
from tests.fixtures import Home
SECRET = 'very secret'


class Rules(unittest.TestCase):
    """The files, without a running agent. The made-up home holds .claude and one project."""
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); self.user = Path(self.h.tmp.name).resolve(); self.claude = self.user / '.claude'; self.h.home.rename(self.claude); self.h.home = self.claude; self.work = self.user / 'work'; self.state = self.user / 'state'
        for p in (mock.patch.dict(os.environ, {'HOME': str(self.user), 'GIT_CONFIG_GLOBAL': '/dev/null'}), mock.patch.object(koi.Koi, 'agents', lambda k: self.running)): p.start(); self.addCleanup(p.stop)
        self.running = []; os.environ.pop('CLAUDE_CONFIG_DIR', None); self.k = koi.Koi(self.claude, self.state); self.r = self.k.rules; self.all, self.one = self.claude / 'CLAUDE.md', self.work / 'CLAUDE.md'
    def refused(self, status, call, *a):
        with self.assertRaises(koi.Refused) as e: call(*a)
        self.assertEqual(e.exception.status, status, str(e.exception)); self.assertNotIn(SECRET, str(e.exception) + json.dumps(e.exception.more)); return e.exception
    def save(self, text, which='project', project='~/work', stamp=None): project = None if which == 'all' else project; return self.r.save(which, project, text, stamp or self.r.read(which, project)['stamp'])
    def git(self, *a, at=None): return subprocess.run(['git', '-C', str(at or self.work), '-c', 'user.name=a', '-c', 'user.email=a@example.com', *a], check=True, capture_output=True)
    def agent(self, i, folder): self.running.append({'id': i, 'folder': str(folder)})
    def nothing_left(self): self.assertEqual([p for p in (*self.work.iterdir(), *self.claude.iterdir()) if '.koi-' in p.name], [])

    # ---- which file
    def test_all_projects(self):
        a = self.r.read('all'); self.assertEqual((a['state'], a['stamp'], a['label'], a['config'], a['project']), ('missing', 'none', '~/.claude/CLAUDE.md', False, None)); self.all.write_text('# Mine\n'); a = self.r.read('all'); self.assertEqual((a['state'], a['text']), ('file', '# Mine\n'))
    def test_another_settings_folder(self):
        own = self.user / 'own'; own.mkdir(); (own / 'CLAUDE.md').write_text('x\n'); self.all.write_text('not this\n'); a = koi.Koi(own, self.state).rules.read('all'); self.assertEqual((a['text'], a['label'], a['config']), ('x\n', '~/own/CLAUDE.md', True))
    def test_all_projects_takes_no_path(self): self.refused(400, self.r.read, 'all', '~/work'); self.refused(400, self.r.read, 'all', ''); self.refused(400, self.r.read, '../x'); self.refused(400, self.r.read, None)
    def test_without_a_claude_folder(self): k = koi.Koi(self.user / 'none', self.state); self.assertEqual(k.rules.read('all')['state'], 'missing'); self.assertIn('Start Claude Code once', str(self.refused(404, k.rules.save, 'all', None, 'x', 'none'))); self.assertFalse((self.user / 'none').exists())
    def test_one_project(self):
        a = self.r.read('project', '~/work'); self.assertEqual((a['state'], a['project'], a['label'], a['git'], a['agentsMd'], a['elsewhere']), ('missing', '~/work', '~/work/CLAUDE.md', False, False, []))
        (self.work / 'AGENTS.md').touch(); (self.work / '.claude/rules').mkdir(parents=True); (self.work / 'CLAUDE.local.md').touch(); a = self.r.read('project', str(self.work)); self.assertEqual((a['agentsMd'], a['elsewhere']), (True, ['CLAUDE.local.md', '.claude/rules']))
    def test_folders_that_are_not_projects(self):
        for p in ('/etc', '~', '', None, 5, '~/.claude', '~/.claude/projects', '~/work/../.claude', '~/.ssh', '..'): self.refused(403, self.r.read, 'project', p)
        self.refused(400, self.r.read, 'project', 'a\nb'); self.refused(404, self.r.read, 'project', '~/work/none'); (self.user / 'way').symlink_to(self.claude); self.refused(403, self.r.read, 'project', '~/way')
    def test_a_folder_where_an_agent_works(self):
        with test_control.tempfile.TemporaryDirectory() as t:
            self.refused(403, self.r.read, 'project', t); self.agent('koi-1', t); self.assertEqual(self.r.read('project', t)['state'], 'missing')
        self.agent('koi-2', self.claude); self.refused(403, self.r.read, 'project', '~/.claude')

    def test_git_projects_use_their_first_folder(self):
        self.git('init', '-q'); (self.work / 'web').mkdir(); self.one.write_text('top\n'); a = self.r.read('project', '~/work/web'); self.assertEqual((a['text'], a['project'], a['git'], a['copies']), ('top\n', '~/work', True, []))
        self.git('add', '.'); self.git('commit', '-qm', 'x'); copy = self.work / '.claude/worktrees/moss'; self.git('worktree', 'add', '-q', str(copy)); self.agent('koi-1', self.work / 'web'); self.agent('koi-2', copy); self.agent('koi-3', self.user)
        for p in (self.work, copy): a = self.r.read('project', str(p)); self.assertEqual((a['project'], a['copies']), ('~/work', ['koi-2']))
        self.assertEqual(self.save('new\n')['agents'], [{'id': 'koi-1', 'copy': False}, {'id': 'koi-2', 'copy': True}]); self.assertEqual((copy / 'CLAUDE.md').read_text(), 'top\n'); self.assertEqual([a['id'] for a in self.save('x\n', 'all')['agents']], ['koi-1', 'koi-2', 'koi-3'])
    def test_a_home_in_git_is_not_the_project(self): self.git('init', '-q', at=self.user); self.assertEqual(self.r.read('project', '~/work')['project'], '~/work')
    def test_git_runs_nothing_from_the_project(self): self.git('init', '-q'); self.git('config', 'core.fsmonitor', f'touch {self.user}/ran; false'); self.r.read('project', '~/work'); self.assertFalse((self.user / 'ran').exists())

    # ---- links and odd files
    def test_links_that_lead_elsewhere(self):
        key = self.claude / '.credentials.json'; key.write_text(SECRET); (self.work / 'notes.md').write_text(SECRET); other = self.user / 'dots'; other.mkdir(); (other / 'CLAUDE.md').write_text(SECRET)
        for file, which, project in ((self.all, 'all', None), (self.one, 'project', '~/work')):
            for to in (key, '.credentials.json', other / 'CLAUDE.md', self.work / 'notes.md', 'notes.md', '../work/AGENTS.md', 'CLAUDE.md', 'nothing'):
                file.symlink_to(to); self.refused(403, self.r.read, which, project); self.refused(403, self.r.save, which, project, 'x', 'none'); self.refused(403, self.r.old, which, project); self.assertTrue(file.is_symlink()); file.unlink()
        self.assertEqual(key.read_text(), SECRET); self.nothing_left()
    def test_a_link_to_agents_md_beside_it(self):
        (self.work / 'AGENTS.md').write_text('a\n'); self.one.symlink_to('AGENTS.md'); self.assertEqual(self.r.read('project', '~/work')['label'], '~/work/AGENTS.md'); self.save('b\n'); self.assertTrue(self.one.is_symlink()); self.assertEqual((self.work / 'AGENTS.md').read_text(), 'b\n')
        (self.work / 'AGENTS.md').unlink(); self.refused(404, self.r.read, 'project', '~/work'); (self.work / 'AGENTS.md').symlink_to(self.claude); self.refused(403, self.r.read, 'project', '~/work'); self.all.symlink_to('AGENTS.md'); (self.claude / 'AGENTS.md').touch(); self.refused(403, self.r.read, 'all')
    def test_things_that_are_not_normal_files(self):
        os.mkfifo(self.one); self.refused(403, self.r.read, 'project', '~/work'); self.one.unlink(); self.one.mkdir(); self.refused(403, self.r.read, 'project', '~/work'); self.one.rmdir()
        key = self.user / 'key'; key.write_text(SECRET); os.link(key, self.one); self.refused(403, self.r.read, 'project', '~/work')
    def test_a_link_that_appears_before_saving(self): self.one.write_text('a\n'); s = self.r.read('project', '~/work')['stamp']; self.one.unlink(); key = self.user / 'key'; key.write_text(SECRET); self.one.symlink_to(key); self.refused(403, self.save, 'x', 'project', '~/work', s); self.assertEqual(key.read_text(), SECRET)
    def test_not_text(self):
        for raw in (b'\xff\xfe', b'a\0b'): self.one.write_bytes(raw); self.refused(415, self.r.read, 'project', '~/work')
    def test_too_big(self):
        self.one.write_bytes(b'x' * 100_000); self.assertEqual(len(self.r.read('project', '~/work')['text']), 100_000); self.one.write_bytes(b'x' * 100_001); self.refused(413, self.r.read, 'project', '~/work'); self.one.write_text('a\n'); self.refused(413, self.save, 'y' * 100_001); self.assertEqual(self.one.read_text(), 'a\n')

    # ---- saving
    def test_a_new_file(self): old = os.umask(0o022); self.addCleanup(os.umask, old); r = self.save('one\ntwo'); self.assertEqual((self.one.read_text(), r['backup'], stat.S_IMODE(self.one.stat().st_mode)), ('one\ntwo\n', None, 0o644)); self.assertEqual(r['stamp'], self.r.read('project', '~/work')['stamp']); self.assertEqual(r['text'], 'one\ntwo\n'); self.nothing_left()
    def test_the_file_keeps_its_ways(self):
        for old, text, new in ((b'a\r\nb\r\n', 'a\nc\n', b'a\r\nc\r\n'), (b'\xef\xbb\xbfa\n', 'b\n', b'\xef\xbb\xbfb\n'), (b'a', 'b', b'b'), (b'a\n', 'b', b'b\n'), (b'a\r\nb\nc\n', 'z\ny\n', b'z\ny\n'), (b'a\n', '', b'')): self.one.write_bytes(old); self.save(text); self.assertEqual(self.one.read_bytes(), new)
        for mode in (0o600, 0o664): self.one.chmod(mode); self.save(f'{mode}\n'); self.assertEqual(stat.S_IMODE(self.one.stat().st_mode), mode)
    def test_what_it_writes_is_what_it_reads(self): self.one.write_bytes(b'\xef\xbb\xbfa\r\n'); self.assertEqual(self.r.read('project', '~/work')['text'], 'a\n')
    def test_changed_on_disk(self):
        self.one.write_text('a\n'); st = self.one.stat(); s = self.r.read('project', '~/work')['stamp']; self.one.write_text('b\n'); os.utime(self.one, ns=(st.st_atime_ns, st.st_mtime_ns)); e = self.refused(409, self.save, 'mine\n', 'project', '~/work', s); self.assertEqual((e.more['now']['text'], e.more['now']['state'], self.one.read_text()), ('b\n', 'file', 'b\n'))
        self.one.unlink(); self.assertEqual(self.refused(409, self.save, 'mine\n', 'project', '~/work', s).more['now']['state'], 'missing'); self.one.write_text('new\n'); self.refused(409, self.save, 'mine\n', 'project', '~/work', 'none'); self.assertEqual(self.one.read_text(), 'new\n'); self.assertFalse((self.state / 'rules').exists())
    def change_at(self, name, text):
        """Another program saves at the moment that rules.<name> runs."""
        real = getattr(rules.os, name); done = []
        def now(*a, **k):
            if not done: done.append(1); self.one.write_text(text)
            return real(*a, **k)
        return mock.patch.object(rules.os, name, now)
    def test_changed_while_saving(self):
        self.one.write_text('a\n')
        with self.change_at('fsync', 'theirs\n'): self.refused(409, self.save, 'mine\n')
        self.assertEqual(self.one.read_text(), 'theirs\n'); self.nothing_left()
        with self.change_at('replace', 'last word\n'): self.assertTrue(self.save('mine\n')['late'])
        self.assertEqual(self.one.read_text(), 'mine\n'); self.assertEqual(self.r.old_text('project', '~/work', self.r.old('project', '~/work')[0]['id'])['text'], 'last word\n'); self.one.unlink()
        with self.change_at('link', 'theirs\n'): self.refused(409, self.save, 'mine\n')
        self.assertEqual(self.one.read_text(), 'theirs\n'); self.nothing_left()
    def test_two_saves_at_once(self):
        self.one.write_text('a\n'); s = self.r.read('project', '~/work')['stamp']; out = []
        def go(t):
            try: self.save(t, stamp=s); out.append(t)
            except koi.Refused as e: out.append(e.status)
        ts = [threading.Thread(target=go, args=(f'{i}\n',)) for i in range(5)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(out.count(409), 4); self.assertEqual([self.one.read_text()], [t for t in out if t != 409])
    def test_a_disk_that_says_no(self):
        self.one.write_text('a\n')
        for code, status in ((errno.ENOSPC, 507), (errno.EROFS, 403), (errno.EIO, 500)):
            with mock.patch.object(rules.os, 'replace', side_effect=OSError(code, 'x')): self.refused(status, self.save, 'b\n')
        with mock.patch.object(rules.Rules, 'keep', side_effect=OSError(errno.ENOSPC, 'x')): self.refused(507, self.save, 'b\n')
        self.assertEqual(self.one.read_text(), 'a\n'); self.nothing_left()
    @unittest.skipIf(os.getuid() == 0, 'root may write everywhere')
    def test_read_only(self):
        self.one.write_text('a\n'); self.one.chmod(0o400); self.refused(403, self.save, 'b\n'); self.one.chmod(0); self.refused(403, self.r.read, 'project', '~/work'); self.one.chmod(0o600); self.work.chmod(0o500); self.addCleanup(self.work.chmod, 0o700); self.refused(403, self.save, 'b\n'); self.assertEqual(self.one.read_text(), 'a\n')
    def test_bad_requests(self):
        for text, stamp in ((None, 'none'), ('x', None), ('a\0', 'none'), ('\ud800', 'none'), (['x'], 'none')): self.refused(400, self.r.save, 'project', '~/work', text, stamp)

    # ---- undo
    def undo(self, stamp, which='project', project='~/work'): return self.r.undo(which, None if which == 'all' else project, stamp)
    def test_undo_puts_the_old_file_back_as_it_was(self):
        self.one.write_bytes(b'\xef\xbb\xbfa\r\nb'); s = self.save('new\n')['stamp']; r = self.undo(s); self.assertEqual((self.one.read_bytes(), r['text'], r['state']), (b'\xef\xbb\xbfa\r\nb', 'a\nb', 'file')); self.assertEqual(self.r.old_text('project', '~/work', self.r.old('project', '~/work')[0]['id'])['text'], 'new\n'); self.refused(409, self.undo, r['stamp']); self.nothing_left()
        self.save('x\n', 'all'); self.undo(self.save('y\n', 'all')['stamp'], 'all'); self.assertEqual(self.all.read_text(), 'x\n')
    def test_undo_takes_a_new_file_away(self): s = self.save('new\n')['stamp']; r = self.undo(s); self.assertEqual((r['state'], r['stamp'], self.one.exists()), ('missing', 'none', False)); self.assertEqual([o['lines'] for o in (self.save('b\n'), self.r.old('project', '~/work'))[1]], [1]); self.nothing_left()
    def test_undo_leaves_a_changed_file_alone(self):
        s = self.save('new\n')['stamp']; self.one.write_text('theirs\n'); self.assertEqual(self.refused(409, self.undo, s).more['now']['text'], 'theirs\n'); self.refused(409, self.undo, self.r.read('project', '~/work')['stamp']); self.assertEqual(self.one.read_text(), 'theirs\n'); self.one.unlink(); self.refused(409, self.undo, s); self.refused(409, self.undo, None)
        self.one.write_text('mine\n'); k = koi.Koi(self.claude, self.state); self.refused(409, k.rules.undo, 'project', '~/work', k.rules.read('project', '~/work')['stamp']); self.assertEqual(self.one.read_text(), 'mine\n')
    def test_another_program_writes_while_a_new_file_is_taken_away(self):
        s = self.save('new\n')['stamp']; real = os.rename
        def late(a, b, **k): self.one.write_text('theirs\n'); real(a, b, **k)
        with mock.patch.object(rules.os, 'rename', late): self.refused(409, self.undo, s)
        self.assertEqual(self.one.read_text(), 'theirs\n'); self.nothing_left()

    # ---- the list of projects
    def test_projects(self):
        for n in ('api', 'blog', 'h'): (self.user / n).mkdir()
        (self.user / 'blog/CLAUDE.md').touch(); (self.user / 'h/CLAUDE.md').symlink_to('nowhere')
        for n in ('work', 'h', 'blog'): self.k.allow(self.user / n)
        self.agent('a', self.user / 'api'); self.agent('b', self.user / 'h'); self.agent('c', self.user / 'api'); self.agent('d', self.user / 'gone'); self.agent('e', self.claude)
        self.assertEqual([(p['project'], p['name'], p['agents'], p['rules']) for p in self.r.projects()], [('~/api', 'api', 2, False), ('~/h', 'h', 1, True), ('~/blog', 'blog', 0, True), ('~/work', 'work', 0, False)])
    def test_copies_and_folders_inside_count_for_their_project(self):
        self.git('init', '-q'); (self.work / 'web').mkdir(); self.one.touch(); self.git('add', '.'); self.git('commit', '-qm', 'x'); copy = self.user / 'moss'; self.git('worktree', 'add', '-q', str(copy)); self.k.allow(copy); self.agent('a', copy); self.agent('b', self.work / 'web'); self.assertEqual([(p['project'], p['agents']) for p in self.r.projects()], [('~/work', 2)])
    def test_the_project_of_an_agent(self):
        self.git('init', '-q'); (self.work / 'web').mkdir(); (self.user / 'api').mkdir(); desk = self.state / 'desk'; desk.mkdir(); self.one.touch(); self.git('add', '.'); self.git('commit', '-qm', 'x'); copy = self.work / '.claude/worktrees/koi-moss'; self.git('worktree', 'add', '-q', str(copy))
        for p in (self.work / 'web', copy, self.user / 'api', self.user, desk, self.claude, self.user / 'gone', ''): self.agent('x', p)
        self.assertEqual([a['project'] for a in self.r.mark(self.running)], ['~/work', '~/work', '~/api', None, None, None, None, None]); self.assertEqual([p['project'] for p in self.r.projects()], ['~/work', '~/api'])
    def test_how_many_lines_apply_everywhere(self):
        every = lambda: self.r.read('project', '~/work')['every']; self.assertEqual(every(), 0); self.all.write_text('a\n\nb\n'); self.assertEqual(every(), 3); self.all.unlink(); self.all.symlink_to('x'); self.assertIsNone(every()); self.all.unlink(); self.assertIsNone(self.r.read('all')['every'])
    def test_a_missing_file_says_what_the_project_is(self): (self.work / 'go.mod').touch(); self.assertEqual(self.r.read('project', '~/work')['about']['what'], 'a Go project'); self.save('x'); self.assertIsNone(self.r.read('project', '~/work')['about']); self.assertIsNone(self.r.read('all')['about'])

    # ---- old versions
    def test_old_versions(self):
        self.assertEqual(self.r.old('project', '~/work'), []); self.save('0\n')
        for i in range(1, 24): self.save(f'{i}\n')
        old = self.r.old('project', '~/work'); self.assertEqual(len(old), 20); self.assertEqual([self.r.old_text('project', '~/work', o['id'])['text'] for o in (old[0], old[-1])], ['22\n', '3\n']); self.assertEqual(old[0]['lines'], 1); self.assertLess(abs(old[0]['at'] - time.time() * 1000), 60000)
        files = list((self.state / 'rules').glob('*/*')); self.assertEqual({stat.S_IMODE(p.stat().st_mode) for p in files}, {0o600}); self.assertEqual({stat.S_IMODE(p.stat().st_mode) for p in (self.state / 'rules', files[0].parent)}, {0o700}); self.save('x\n', 'all'); self.save('y\n', 'all'); foreign = self.r.old('all')[0]['id']
        for i in (foreign, '../x', '', None, 5, old[0]['id'] + '.md'): self.refused(404, self.r.old_text, 'project', '~/work', i)
    def test_going_back_and_forth_keeps_one_copy_each(self): self.save('a\n'); self.save('b\n'); self.save('a\n'); self.assertEqual([self.r.old_text('project', '~/work', o['id'])['text'] for o in self.r.old('project', '~/work')], ['b\n', 'a\n'])


class Through(unittest.TestCase):
    """The same over Koi's own API, and restarting agents."""
    until, get, in_state, start, refused, said = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start', 'refused', 'said')); setUp, call = test_api.Api.setUp, test_api.Api.call

    def test_requests(self):
        w = str(self.h.work.resolve()); st, a, _ = self.call('POST', '/rules/read', {'which': 'project', 'project': w}); self.assertEqual((st, a['state']), (200, 'missing')); st, b, _ = self.call('POST', '/rules/save', {'which': 'project', 'project': w, 'text': 'a', 'stamp': a['stamp']}); self.assertEqual((st, b['text']), (200, 'a\n'))
        st, c, _ = self.call('POST', '/rules/save', {'which': 'project', 'project': w, 'text': 'b', 'stamp': a['stamp']}); self.assertEqual((st, c['now']['text']), (409, 'a\n')); self.call('POST', '/rules/save', {'which': 'project', 'project': w, 'text': 'b', 'stamp': b['stamp']}); st, old, _ = self.call('POST', '/rules/old', {'which': 'project', 'project': w}); self.assertEqual((st, len(old)), (200, 1)); self.assertEqual(self.call('POST', '/rules/old/text', {'which': 'project', 'project': w, 'id': old[0]['id']})[1], {'text': 'a\n'})
        for path, body, want in (('/rules/read', {}, 400), ('/rules/read', {'which': 'project', 'project': '/etc'}, 403), ('/rules/all', {'which': 'all'}, 404), ('/rules/old/text', {'which': 'project', 'project': w, 'id': 'x'}, 404)): self.assertEqual(self.call('POST', path, body)[0], want, path)
        self.assertEqual(self.call('GET', '/rules/read')[0], 404); self.assertEqual(self.call('POST', '/agents/koi-x/restart', {})[0], 404)

    def pid(self, i): return next(p for p, x in self.k.tmux.panes().items() if x['name'] == i)
    def test_restart_keeps_the_conversation_and_the_place(self):
        i = self.k.start(self.h.work, 'hello', 'game'); self.in_state(i, 'rest'); self.k.finish(i, True); sid = self.k.session(i).sid; was = self.pid(i); self.assertEqual(self.call('POST', f'/agents/{i}/restart', {})[0], 200)
        a = self.in_state(i, 'rest'); self.assertNotEqual(self.pid(i), was); self.assertTrue(self.k.system.gone(was)); self.assertEqual((self.k.session(i).sid, a['kind'], a['done'], a['folder'], a['managed']), (sid, 'game', True, str(self.h.work.resolve()), True)); self.assertEqual(self.said(i)[0], 'hello'); self.k.send(i, 'still there?'); self.until(lambda: 'still there?' in self.said(i)); self.assertEqual(len(self.k.agents()), 1)
        self.k.send(i, 'bye'); self.until(lambda: self.get(i) is None)
    def test_a_program_that_ended_but_is_still_on_the_list_counts_as_closed(self):
        """tmux 3.2, the one in Ubuntu 22.04, sometimes never looks at a program that ended. Then it stays on the list as a zombie."""
        p = subprocess.Popen(['true']); self.addCleanup(p.wait); self.until(lambda: self.k.system.left(p.pid)); r = self.k.restarts; r.leave = 1
        with mock.patch.object(r, 'pane', lambda name: (p.pid, True)): r.gone('koi-x', p.pid)
        with mock.patch.object(r, 'pane', lambda name: (os.getpid(), True)), self.assertRaises(koi.Refused): r.gone('koi-x', os.getpid())
    def test_a_restart_brings_the_usage_numbers(self):
        i = self.start('hi'); self.in_state(i, 'rest'); self.assertTrue(self.get(i)['counts']); self.k.tmux.run('set-option', '-u', '-t', f'={i}:', '@koi_counts'); self.assertFalse(self.get(i)['counts'], 'one from before'); self.k.restarts.restart(i); self.in_state(i, 'rest'); self.assertTrue(self.get(i)['counts'])
    def test_restart_without_a_conversation(self): i = self.start(); was = self.pid(i); self.k.restarts.restart(i); self.in_state(i, 'rest'); self.assertNotEqual(self.pid(i), was)
    def test_only_resting_agents_are_restarted(self):
        i, j = self.start('work', 'work'), self.start('ask', 'need'); was = self.pid(i), self.pid(j); self.assertIn('working', self.refused(409, self.k.restarts.restart, i)); self.assertIn('question', self.refused(409, self.k.restarts.restart, j)); self.assertEqual((self.pid(i), self.pid(j)), was); self.assertEqual(self.said(i), ['work'])
        self.h.session(status='idle', pid=os.getpid()); self.assertIn('plain claude', self.refused(409, self.k.restarts.restart, next(a['id'] for a in self.k.agents() if not a['managed'])))
    def test_a_command_that_still_runs_is_not_cut_off(self):
        i = self.start('hi'); real = koi.scan
        with mock.patch.object(koi, 'scan', lambda h, *more: {k: {**v, 'status': 'shell'} for k, v in real(h, *more).items()}): self.assertIn('command', self.refused(409, self.k.restarts.restart, i))
    def test_half_typed_text_stays(self): i = self.start('hi'); self.k.tmux.key(i, 'h', 'a', 'l', 'f'); time.sleep(.2); self.assertIn('terminal', self.refused(409, self.k.restarts.restart, i)); self.until(lambda: koi.talk.screen.prompt(self.k.tmux.look(i)) == 'half'); self.assertEqual(self.said(i), ['hi'])
    def test_it_starts_to_work_at_the_last_moment(self):
        i = self.start('hi'); r = self.k.restarts; real = r.resting; seen = []
        with mock.patch.object(r, 'resting', lambda s: not seen.append(1) and len(seen) == 1 and real(s)): self.refused(409, r.restart, i)
        self.assertEqual((self.said(i), self.get(i)['state']), (['hi'], 'rest'))
    def test_one_that_does_not_close_is_left_alone(self): i = self.start('hi'); (self.h.home / 'no-exit').touch(); self.k.restarts.leave = .5; was = self.pid(i); self.assertIn('left it alone', self.refused(409, self.k.restarts.restart, i)); self.assertEqual(self.pid(i), was); self.assertIn(self.k.tmux.run('show-options', '-wv', '-t', f'={i}:', 'remain-on-exit').stdout.strip(), ('off', ''))
    def test_one_that_does_not_come_back_can_be_tried_again(self):
        i = self.start('hi'); sid = self.k.session(i).sid; (self.h.home / 'no-resume').touch(); said = self.refused(500, self.k.restarts.restart, i); self.assertIn('conversation is safe', said); self.assertIn('No conversation found', said); a = self.get(i); self.assertEqual((a['state'], a['managed']), ('rest', True)); self.assertIn('Closed', a['doing']); self.refused(409, self.k.send, i, 'x')
        (self.h.home / 'no-resume').unlink(); self.k.restarts.restart(i); self.in_state(i, 'rest'); self.assertEqual((self.k.session(i).sid, self.said(i)[0]), (sid, 'hi')); self.k.remove(i); self.until(lambda: self.get(i) is None)
    def test_one_restart_at_a_time(self):
        i = self.start('hi'); out = []
        def go():
            try: self.k.restarts.restart(i); out.append(200)
            except koi.Refused as e: out.append(e.status)
        ts = [threading.Thread(target=go) for _ in range(3)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertIn(200, out); self.in_state(i, 'rest'); self.assertEqual(len(self.k.agents()), 1)
