import base64, fnmatch, http.server, json, os, socket, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import repo
from tests.gitbox import Box, until
from tests.pace import SLOW


class Case(unittest.TestCase):
    def setUp(self): self.b = Box(self)
    def refused(self, call, *a, status=None, **k):
        with self.assertRaises(repo.Refused) as e: call(*a, **k)
        if status: self.assertEqual(e.exception.status, status)
        return str(e.exception)


class Version(Case):
    def test_an_updated_git_counts_at_once(self):
        git = self.b.root / 'git'
        def put(v, at): git.write_text(f'#!/bin/sh\necho git version {v}\n'); git.chmod(0o755); os.utime(git, (at, at))
        with mock.patch.object(repo, 'program', return_value=str(git)):
            put('2.34.1', 1000); self.assertEqual(repo.version(), (2, 34)); put('2.50.0', 2000); self.assertEqual(repo.version(), (2, 50)); git.unlink(); self.assertEqual(repo.version(), (0, 0))


class Addresses(Case):
    def test_only_https_and_ssh_addresses(self):
        for bad in ('', '  ', 'ext::sh -c x', 'ext::sh', 'file:///tmp/x', 'git://host/a/b', 'http://github.com/a/b', '/tmp/x', './x', '../x', '~/x', 'C:\\x', '-x', '--upload-pack=touch', 'https://github.com/a/b\nx', 'https://github.com/a/b\x07', 'https://-oProxyCommand=x/a', 'ssh://-oProxyCommand=x/a', '-oProxyCommand=x@h:a/b', 'git@-oProxyCommand=x:a/b', 'https://', 'https:///a', 'https://host', 'ftp://h/a', 'word', 'https://h/a?x=1', 'https://h:99999/a', 'git@host:/etc/x', 'https://github.com/a b'):
            with self.subTest(bad): self.refused(repo.address, bad, status=400)
        for good, url, name in (('https://github.com/a/b', 'https://github.com/a/b', 'b'), (' https://github.com/a/b.git ', 'https://github.com/a/b.git', 'b'), ('github.com/a/b', 'https://github.com/a/b', 'b'), ('https://github.com/a/b/tree/main/src', 'https://github.com/a/b', 'b'), ('ssh://git@host.example:2222/a/b.git', 'ssh://git@host.example:2222/a/b.git', 'b'), ('git@github.com:a/b.git', 'git@github.com:a/b.git', 'b'), ('https://gitlab.com/x/y/z', 'https://gitlab.com/x/y/z', 'z'), ('https://h.example/a/.git', 'https://h.example/a/.git', None)):
            with self.subTest(good):
                if name: a = repo.address(good); self.assertEqual((a.url, a.name), (url, name))
                else: self.refused(repo.address, good)
    def test_a_password_in_an_address_is_refused_and_not_saved_or_logged(self):
        for bad in ('https://me:hunter2@github.com/a/b', 'https://hunter2@github.com/a/b', 'ssh://git:hunter2@host/a/b'): said = self.refused(repo.address, bad); self.assertNotIn('hunter2', said); self.assertIn('password', said)
        self.assertEqual(repo.hide('fatal: https://me:hunter2@h/x and https://k@h/y'), 'fatal: https://h/x and https://h/y'); self.assertFalse([p for p in self.b.state.rglob('*') if p.is_file()])


class Running(Case):
    def test_nothing_from_outside_reaches_git(self):
        other = self.b.make(name='other'); os.environ.update(GIT_DIR=str(other / '.git'), GIT_INDEX_FILE='/x', KOI_TOKEN='k'); here = self.b.root / 'plain'; here.mkdir(); self.assertNotEqual(repo.run(['rev-parse'], here).returncode, 0); self.assertFalse([k for k in repo.settings() if k.startswith('KOI_') or k in ('GIT_DIR', 'GIT_INDEX_FILE')])
    def test_too_slow_or_missing_is_a_sentence(self):
        at = self.b.make(); self.b.git(at, 'config', 'alias.nap', '!sleep 30 & sleep 30'); began = time.time(); done = repo.run(['nap'], at, timeout=.3); self.assertEqual(done.returncode, 124); self.assertIn('didn’t finish', done.stderr); self.assertLess(time.time() - began, 5 * SLOW)
        with mock.patch.dict(os.environ, PATH='/nowhere'): self.assertIn('Git isn’t installed', repo.run(['status']).stderr); self.assertIn('Git isn’t installed', repo.status(at)['why'])
        self.assertEqual(repo.run(['status'], self.b.root / 'gone').returncode, 127)
    def test_old_git_is_a_sentence(self):
        with mock.patch.object(repo, 'version', return_value=(2, 20)): self.assertIn('2.26', repo.status(self.b.make())['why'])
    def test_identity(self):
        at = self.b.make(); self.assertEqual(repo.identity(at), {'name': 'Mia Test', 'email': 'mia@example.com'}); self.b.git(at, 'config', '--global', '--unset', 'user.name'); self.assertIsNone(repo.identity(at))
        for bad in (('', 'a@b'), ('A', 'ab'), ('A\nB', 'a@b'), ('A <x>', 'a@b')): self.refused(repo.introduce, at, *bad, status=400)
        repo.introduce(at, 'Only Here', 'here@example.com'); self.assertEqual(repo.identity(at), {'name': 'Only Here', 'email': 'here@example.com'}); self.assertNotIn('Only', (self.b.home / '.gitconfig').read_text())
    def test_secret_names(self):
        for name in ('.env', 'a/.env', '.env.local', '.ENV', 'x.pem', 'x.KEY', 'id_ed25519', '.npmrc', 'credentials.json', 'secrets.yml', 'secrets/db.txt', '.ssh/config', '.envrc', '.env-prod', '.env_backup', '.env~', 'prod.env', '.git-credentials', '.pgpass', '.htpasswd', '.credentials.json', 'x.ppk', 'x.jks', 'x.kdbx', 'terraform.tfstate', 'terraform.tfstate.backup', 'prod.tfvars', 'secret.yaml', '.secrets', 'kubeconfig'): self.assertTrue(repo.secret(name), name)
        for name in ('.env.example', 'app/.env.example', '.env.sample', '.env.local.template', 'example.env', '.environment.ts', 'src/env.js', 'secretary.md', 'terraform.tfvars.example', '.gitignore', 'src/key.js', 'environment.ts', 'keys.md', '.github/x.yml'): self.assertFalse(repo.secret(name), name)
    def test_every_list_knows_the_same_names(self):
        import asks, change, leaks, project, writer; at = self.b.make({'a': 'x'})
        for lines in (change.IGNORE, project.IGNORED.splitlines()):
            (at / '.gitignore').write_text('\n'.join(lines) + '\n')
            for name in ('.env', '.env.local', '.envrc', '.env-prod', '.env_backup', '.env~', 'prod.env', '.git-credentials', '.pgpass', '.htpasswd', '.credentials.json', 'credentials.json', 'x.ppk', 'x.jks', 'x.kdbx', 'x.tfstate', 'x.tfstate.backup', 'x.tfvars', 'secret.yaml', 'secrets.yml', 'x.pem', 'x.key', 'id_rsa', 'id_ed25519', '.npmrc', '.netrc', '.pypirc'):
                with self.subTest(name): self.assertTrue(repo.secret(name)); self.assertTrue(asks.SECRET.search(name)); self.assertEqual(self.b.git(at, 'check-ignore', name), name); self.assertTrue(any(fnmatch.fnmatch(name, n) for n in writer.NAMES))
            for name in ('.env.example', '.env.sample', 'example.env'):
                with self.subTest(name): self.assertFalse(repo.secret(name)); self.assertEqual(subprocess.run(['git', 'check-ignore', '-q', name], cwd=at).returncode, 1)
        for name in ('.env-prod', 'prod.env', '.git-credentials', '.credentials.json', 'x.tfstate', '.htpasswd', '.pgpass'): self.assertTrue(leaks.by_name('a/' + name), name)
    def test_never_follows_a_link_out(self):
        at = self.b.make({'a/b': 'x'}); (at / 'out').symlink_to(self.b.home); self.b.put(self.b.home, {'x': 'x'}); self.assertEqual([repo.at(at, p) for p in ('a/b', 'a', 'out', 'out/x', '../home/x', '/etc/passwd', '.git/config', 'a/.GIT/x', '', 'a//b')], ['file', 'folder', 'link'] + [None] * 7)


class Reading(Case):
    def trapped(self, inside=False):
        at = self.b.make({'a.txt': 'one\n', 'b.bad': 'two\n', 'c.txt': 'c\n'}); self.b.save(at, {'.gitattributes': '*.txt filter=bad diff=bad merge=bad\n*.bad filter=worse\n*.far filter=far\n'}); self.b.hostile(at); self.b.fired.unlink(missing_ok=True)
        self.b.put(at, {'a.txt': 'One\n', 'b.bad': 'TWO\n', 'new.txt': 'n\n', 'new.far': 'f\n'}); return at
    def test_the_traps_work(self):
        at = self.trapped(); self.b.git(at, 'status'); self.assertLessEqual({'fsmonitor', 'clean', 'process', 'hook-post-index-change', 'config-hook'}, set(self.b.ran())); self.b.git(at, 'diff', ok=False); self.assertIn('diff-external', self.b.ran())
        self.b.git(at, 'diff', '--no-ext-diff', ok=False); self.assertIn('diff-textconv', self.b.ran()); self.b.git(at, 'add', 'new.far', ok=False); self.assertIn('included-clean', self.b.ran())
        self.b.git(at, '-c', 'core.hooksPath=/dev/null', 'update-index', '--force-remove', 'c.txt', ok=False); self.assertIn('config-hook', self.b.ran(), 'an empty hooksPath alone is not enough')
    def test_foreign_settings_run_nothing(self):
        at = self.trapped(); before = {p: p.read_bytes() for p in (at / '.git').rglob('*') if p.is_file()}; s = repo.status(at); self.assertTrue(s['ok'], s['why']); self.assertEqual({f['path']: f['is'] for f in s['files']}, {'a.txt': 'changed', 'b.bad': 'changed', 'new.txt': 'new', 'new.far': 'new'})
        repo.brings(at); repo.identity(at); self.assertEqual(self.b.ran(), []); self.assertEqual({p: p.read_bytes() for p in (at / '.git').rglob('*') if p.is_file()}, before)
        for name in ('hook pre-commit', 'hook sly', 'filter bad', 'filter far', 'merge program bad'): self.assertIn(name, s['programs'])
    def test_repository_inside_runs_nothing(self):
        at = self.b.make(); inner = at / 'inner'; inner.mkdir(); self.b.git(inner, 'init', '-q'); self.b.save(inner, {'x.txt': 'x\n', '.gitattributes': '*.txt filter=bad\n'}); self.b.save(at); self.b.hostile(inner); self.b.put(inner, {'x.txt': 'y\n'}); self.b.fired.unlink(missing_ok=True)
        self.b.git(at, 'status'); self.assertTrue(self.b.ran(), 'plain git does run them'); self.b.put(inner, {'x.txt': 'z\n'}); self.assertEqual(repo.status(at)['files'], []); self.assertEqual(self.b.ran(), [])
    def test_filter_with_equals_is_refused(self):
        at = self.b.make(); c = at / '.git/config'; c.write_text(c.read_text() + f'[filter "a=b"]\n\tclean = {self.b.trap("clean")}\n'); s = repo.status(at); self.assertFalse(s['ok']); self.assertIn('safely', s['why']); self.assertEqual(self.b.ran(), [])
    def test_users_own_filter_still_runs(self):
        """Such as Git LFS. Without it every such file would look changed."""
        at = self.b.make(); self.b.git(at, 'config', '--global', 'filter.up.clean', 'tr a-z A-Z'); self.b.git(at, 'config', '--global', 'filter.up.smudge', 'tr A-Z a-z'); self.b.save(at, {'.gitattributes': '*.up filter=up\n', 'x.up': 'abc\n'}); self.assertEqual(self.b.git(at, 'show', 'HEAD:x.up'), 'ABC'); os.utime(at / 'x.up', (1, 1)); self.assertEqual(repo.status(at)['files'], [])
        self.b.git(at, 'config', 'filter.up.clean', self.b.trap('clean')); os.utime(at / 'x.up', (2, 2)); self.assertEqual(repo.status(at)['files'], []); self.assertEqual(self.b.ran(), [])
        self.b.git(at, 'config', 'lfs.extension.x.clean', 'x'); self.assertFalse(repo.status(at)['ok'])
    def test_status_tells_kinds(self):
        at = self.b.make({'a': 'a\n' * 9, 'b': 'b', 'c': 'c', '.env': 'K=1'}); self.b.git(at, 'mv', 'a', 'moved name'); self.b.put(at, {'b': None, 'c': 'cc', 'd\nx': 'd', '.env': 'K=2'}); self.b.git(at, 'add', 'c'); got = {f['path']: (f['is'], f['was'], f['staged'], f['secret']) for f in repo.status(at)['files']}
        self.assertEqual(got, {'moved name': ('moved', 'a', True, False), 'b': ('gone', None, False, False), 'c': ('changed', None, True, False), 'd\nx': ('new', None, False, False), '.env': ('changed', None, False, True)})
    def test_status_half_done_and_first_commit(self):
        at = self.b.make({'a': '1\n'}); self.b.git(at, 'checkout', '-qb', 'x'); self.b.save(at, {'a': '2\n'}); self.b.git(at, 'checkout', '-q', 'main'); self.b.save(at, {'a': '3\n'}); self.b.git(at, 'merge', 'x', ok=False); s = repo.status(at); self.assertEqual((s['half'], s['files'][0]['is'], s['branch']), ('merge', 'clash', 'main'))
        new = self.b.root / 'new'; new.mkdir(); self.b.git(new, 'init', '-q'); self.b.put(new, {'x': 'x'}); s = repo.status(new); self.assertEqual((s['ok'], s['branch'], s['head'], len(s['files'])), (True, 'main', None, 1))
    def test_status_says_when_it_cannot(self):
        plain = self.b.root / 'plain'; plain.mkdir(); self.assertIn('doesn’t use Git', repo.status(plain)['why']); self.assertIn('isn’t there', repo.status(self.b.root / 'gone')['why'])
        at = self.b.make({'sub/x': 'x'}); self.assertIn('bigger Git project', repo.status(at / 'sub')['why']); self.b.git(at, 'config', 'core.worktree', self.b.home); self.assertFalse(repo.status(at)['ok'])
        (at / '.git/config').write_text('[broken'); self.assertIn('Git says', repo.status(at)['why'])
    def test_what_it_brings(self):
        at = self.b.make({'.claude/settings.json': 'PRIVATE', '.claude/hooks/x.sh': 'x', '.mcp.json': 'PRIVATE', '.gitmodules': '[submodule "x"]\n\tpath = libs/x\n\turl = https://h/x\n'}); got = repo.brings(at); self.assertEqual(got, {'claude': ['hooks', 'settings.json'], 'mcp': True, 'instructions': False, 'submodules': ['libs/x']}); self.assertNotIn('PRIVATE', json.dumps(got))
        self.assertEqual(repo.brings(self.b.make(name='two')), {'claude': [], 'mcp': False, 'instructions': False, 'submodules': []})


class Copying(Case):
    def setUp(self):
        super().setUp(); self.src = self.b.make({f'f{i}': os.urandom(3000).hex() for i in range(30)}, 'src'); self.notes = self.b.state / 'copies'; self.place = self.b.root / 'mine'; self.place.mkdir(); p = mock.patch.object(repo, 'PROTOCOLS', 'https:ssh:file:http'); p.start(); self.addCleanup(p.stop)
    def new(self, url=None, target='x'): c = repo.Copy(repo.Address(url or f'file://{self.src}', 'host.example', 'x'), self.place / target, self.notes); self.addCleanup(c.cancel); return c
    def over(self, c): until(lambda: c.state != 'copying', 20); return c.view()
    def left(self): return sorted(p.name for p in self.place.iterdir()), list(self.notes.glob('*')) if self.notes.exists() else []
    def quiet(self, silent=True, code=401):
        """A server that takes calls and says nothing, or always the same."""
        if silent: s = socket.create_server(('127.0.0.1', 0)); self.addCleanup(s.close); return f'http://127.0.0.1:{s.getsockname()[1]}/a/b'
        class No(http.server.BaseHTTPRequestHandler):
            def do_GET(self): self.send_response(code); self.send_header('WWW-Authenticate', 'Basic realm="x"'); self.send_header('Content-Length', '0'); self.end_headers()
            def log_message(self, *a): pass
        s = http.server.ThreadingHTTPServer(('127.0.0.1', 0), No); threading.Thread(target=s.serve_forever, args=(.02,), daemon=True).start(); self.addCleanup(s.server_close); self.addCleanup(s.shutdown); return f'http://127.0.0.1:{s.server_port}/a/b'

    def test_copies_and_moves_into_place(self):
        c = self.new().start(); v = self.over(c); self.assertEqual((v['state'], v['why'], v['percent']), ('done', None, 100)); self.assertEqual(len(list((self.place / 'x').glob('f*'))), 30); self.assertEqual(self.left(), (['x'], [])); self.assertEqual(self.b.git(self.place / 'x', 'remote', 'get-url', 'origin'), f'file://{self.src}')
    def test_an_empty_folder_is_used(self): (self.place / 'x').mkdir(); self.assertEqual(self.over(self.new().start())['state'], 'done')
    def test_a_folder_with_files_is_never_touched(self):
        self.b.put(self.place, {'x/mine': 'mine'}); self.refused(self.new().start, status=409); (self.place / 'l').symlink_to(self.b.home); self.refused(self.new(target='l').start, status=409); self.refused(self.new(target='no/x').start, status=400)
        c = self.new(target='late'); real = repo.empty; answers = iter([True, False])
        with mock.patch.object(repo, 'empty', lambda f: next(answers) if Path(f).name == 'late' else real(f)): c.start(); v = self.over(c)
        self.assertEqual(v['state'], 'failed'); self.assertIn('left alone', v['why']); self.assertEqual((self.place / 'x/mine').read_text(), 'mine'); self.assertFalse(list(self.place.glob('.koi*')))
    def test_no_question_can_hang_it(self):
        ask = self.b.trap('askpass'); os.environ.update(SSH_ASKPASS=str(ask), SSH_ASKPASS_REQUIRE='force', DISPLAY=':99', GIT_ASKPASS=str(ask)); v = self.over(self.new(self.quiet(False)).start()); self.assertEqual(v['state'], 'failed'); self.assertIn('private', v['why']); self.assertEqual(self.b.ran(), []); self.assertEqual(self.left(), ([], []))
    def test_a_silent_server_ends(self):
        c = self.new(self.quiet()); c.patience = 1; began = time.time(); v = self.over(c.start()); self.assertEqual((v['state'], v['why']), ('failed', 'The server stopped answering.')); self.assertLess(time.time() - began, 10 * SLOW)
    def test_cancel_leaves_nothing(self):
        c = self.new(self.quiet()).start(); until(lambda: c.process); self.assertTrue(list(self.place.glob('.koi-new-*'))); c.cancel(); self.assertEqual(c.state, 'cancelled'); self.assertIsNotNone(c.process.poll()); self.assertEqual(self.left(), ([], []))
    def test_progress_is_read(self):
        c = self.new(); errors = []
        for line, want in (('remote: Counting objects: 5% (1/20)', ('connect', None, 0)), ('Receiving objects:  45% (450/1000), 3.25 MiB | 1.00 MiB/s', ('receive', 45, 3.2)), ('Receiving objects: 50% (5/10)', ('receive', 50, 3.2)), ('Receiving objects: 90% (9/10), 1.50 GiB | 2 MiB/s', ('receive', 90, 1536)), ('Resolving deltas: 100% (9/9), done.', ('join', 100, 1536)), ('Updating files:  10% (1/9)', ('files', 10, 1536))): c.heard(line, errors); v = c.view(); self.assertEqual((v['step'], v['percent'], v['mb']), want)
    def test_reasons_never_show_a_password(self):
        why, hint = self.new().reason('fatal: weird https://me:hunter2@h/x'); self.assertNotIn('hunter2', why); why, hint = self.new().reason('Host key verification failed.\nfatal: Could not read from remote repository.'); self.assertIn('doesn’t know', why); self.assertIn('host.example', hint)
    def test_a_copy_cut_by_a_crash_is_cleaned_on_start(self):
        c = self.new(self.quiet()).start(); until(lambda: c.process); left = next(self.place.glob('.koi-new-*')); note = next(self.notes.glob('*.json')).read_bytes(); c.cancel()
        left.mkdir(); (left / 'half').write_text('x'); s = left.stat(); saved = json.loads(note); saved['mark'] = [s.st_dev, s.st_ino]; (self.notes / 'a.json').write_text(json.dumps(saved))
        mine = self.place / '.koi-new-000000000000'; mine.mkdir(); (mine / 'mine').write_text('mine'); (self.notes / 'b.json').write_text(json.dumps({'folder': str(mine), 'mark': [1, 2]})); self.b.put(self.place, {'work/mine': 'mine'}); w = (self.place / 'work').stat(); (self.notes / 'c.json').write_text(json.dumps({'folder': str(self.place / 'work'), 'mark': [w.st_dev, w.st_ino]})); (self.notes / 'd.json').write_text('{broken')
        repo.tidy(self.notes); self.assertFalse(left.exists()); self.assertTrue((mine / 'mine').exists()); self.assertTrue((self.place / 'work/mine').exists())
    def test_a_full_disk_stops_it(self):
        c = self.new()
        with mock.patch.object(c, 'free', return_value=10): self.refused(c.start, status=507)
        c = self.new(self.quiet()); room = iter([repo.ROOM * 2]); c.free = lambda: next(room, 10); v = self.over(c.start()); self.assertEqual(v['state'], 'failed'); self.assertIn('almost full', v['why']); self.assertEqual(self.left(), ([], []))
    def test_only_the_allowed_ways(self):
        with mock.patch.object(repo, 'PROTOCOLS', 'https:ssh'): self.assertEqual(self.over(self.new().start())['state'], 'failed'); self.assertEqual(self.over(self.new(f'ext::{self.b.trap("ext")}').start())['state'], 'failed')
        self.assertEqual(self.b.ran(), []); self.assertEqual(self.left(), ([], []))


if __name__ == '__main__': unittest.main()
