import json, os, re, stat, sys, time, unittest
from pathlib import Path
from unittest import mock
HERE = Path(__file__).parent; sys.path.insert(0, str(HERE.parent / 'helper'))
import change, leaks, publish, repo, run
from tests.gitbox import Box, until
from tests.test_leaks import AWS, GH


class Case(unittest.TestCase):
    def setUp(self):
        self.b = Box(self); self.at = self.b.make({'a.js': 'one\n', 'README.md': '# Shop\n'}, 'shop'); self.p = self.b.project(self.at); self.hub = self.b.root / 'hub'; self.hub.mkdir(); tools = self.b.root / 'bin'; tools.mkdir()
        for name, file in (('gh', 'fake_gh.py'), ('fake-ssh', 'fake_ssh.py')): (tools / name).write_text(f'#!/bin/sh\nexec {sys.executable} {HERE / file} "$@"\n'); (tools / name).chmod(0o755)
        p = mock.patch.dict(os.environ, {'PATH': f"{tools}:{os.environ['PATH']}", 'GH_FAKE': str(self.hub)}); p.start(); self.addCleanup(p.stop); (self.hub / 'signed-in').touch(); self.b.git(self.at, 'config', '--global', 'core.sshCommand', str(tools / 'fake-ssh')); leaks._done.clear(); self.there = self.make('kim/shop'); self.git('remote', 'add', 'origin', 'git@github.com:kim/shop.git'); self.calls = []
        real = repo.run; p = mock.patch.object(repo, 'run', lambda args, *a, **k: (self.calls.append(list(map(str, args))), real(args, *a, **k))[1]); p.start(); self.addCleanup(p.stop)
    def tearDown(self):
        for c in self.calls: self.assertFalse({'--force', '-f', '--force-with-lease', '--mirror', '--tags', '--all', '--no-verify', '--delete'} & set(c) if 'push' in c and 'get-url' not in c else set(), c); [self.assertFalse(w.startswith('+'), c) for w in c]
        for f in self.b.state.rglob('*'): self.assertFalse(f.is_file() and AWS.encode() in f.read_bytes(), f)
    def make(self, name): at = self.hub / 'repos' / f'{name}.git'; at.mkdir(parents=True); self.b.git(at, 'init', '-q', '--bare'); return at
    def git(self, *a): return self.b.git(self.at, *a)
    def head(self): return self.git('rev-parse', 'HEAD')
    def on_hub(self, ref='main'): return self.b.git(self.there, 'rev-parse', '-q', '--verify', f'refs/heads/{ref}', ok=False)
    def see(self, what='push', **body): return publish.look(self.p, what, body)
    def do(self, what='push', seen=None, **body): return publish.go(self.p, what, body, seen or self.see(what, **body)['seen'])
    def changed(self, seen, what='push', **body):
        with self.assertRaises(change.Changed) as e: publish.go(self.p, what, body, seen)
        return e.exception
    def refused(self, *a, **k):
        with self.assertRaises(repo.Refused) as e: self.do(*a, **k)
        return e.exception
    def pushes(self): return [c for c in self.calls if 'push' in c and 'get-url' not in c]
    def other(self, files={'other.js': 'x\n'}): two = self.b.root / f'two{len(list(self.b.root.glob("two*")))}'; self.b.git(self.b.root, 'clone', '-q', str(self.there), str(two)); self.b.save(two, files, 'From Mia'); self.b.git(two, 'push', '-q', 'origin', 'HEAD:main'); return self.b.git(two, 'rev-parse', 'HEAD')


class Push(Case):
    def test_shows_and_sends_exactly_that(self):
        s = self.see(); f = s['facts']; json.dumps(s); self.assertIsNone(s['stop']); self.assertEqual((f['to'], f['host'], f['public'], f['branch'], f['count'], [c['text'] for c in f['commits']], f['commit'], f['url'], f['hook']), ('github.com/kim/shop', 'github.com', False, 'main', 1, ['Start'], self.head(), 'https://github.com/kim/shop', None)); self.assertEqual(f['command'], f'git push --porcelain --no-follow-tags --recurse-submodules=no origin {self.head()}:refs/heads/main'); self.assertEqual(self.pushes(), [])
        out = self.do(seen=s['seen']); self.assertEqual((out['is'], out['url']), ('sent', 'https://github.com/kim/shop')); self.assertEqual(self.on_hub(), self.head()); self.assertEqual(self.b.saved['sent']['push']['is'], 'sent'); s = self.see(); self.assertEqual((s['facts']['count'], s['stop']['why']), (0, 'same'))
    def test_a_commit_made_after_the_look_is_not_sent(self): seen = self.see()['seen']; self.b.save(self.at, {'b': 'b\n'}); e = self.changed(seen); self.assertEqual(e.facts['count'], 2); self.assertEqual(self.on_hub(), ''); self.do(seen=e.seen); self.assertEqual(self.on_hub(), self.head())
    def test_everything_that_can_change(self):
        self.do(); self.b.save(self.at, {'b': 'b\n'}); hook = self.at / '.git/hooks/pre-push'; hook.parent.mkdir(exist_ok=True)
        for name, how in (('hook', lambda: (hook.write_text('#!/bin/sh\nexit 0\n'), hook.chmod(0o755))), ('hook text', lambda: hook.write_text('#!/bin/sh\necho hi\n')), ('visibility', lambda: (self.hub / 'public').touch()), ('address', lambda: (self.make('kim/other'), self.git('remote', 'set-url', 'origin', 'git@github.com:kim/other.git'))), ('branch', lambda: self.git('checkout', '-qb', 'side'))):
            with self.subTest(name): seen = self.see()['seen']; how(); self.assertNotEqual(self.changed(seen).seen, seen)
    def test_hook_is_shown_and_a_new_one_never_runs(self):
        hook = self.at / '.git/hooks/pre-push'; hook.parent.mkdir(exist_ok=True); hook.write_text(f'#!/bin/sh\necho ran >>{self.b.root}/hook-ran\n'); hook.chmod(0o755); s = self.see(); self.assertIn('hook-ran', s['facts']['hook']['text']); self.do(seen=s['seen']); self.assertTrue((self.b.root / 'hook-ran').exists()); (self.b.root / 'hook-ran').unlink(); hook.unlink(); self.b.save(self.at, {'c': 'c\n'}); self.do(); self.assertIn('core.hooksPath=/dev/null', self.pushes()[-1])
        hook.write_text('#!/bin/sh\necho "no friday pushes" >&2\nexit 1\n'); hook.chmod(0o755); self.b.save(self.at, {'d': 'd\n'}); e = self.refused(); self.assertEqual((e.status, e.more['why']), (502, 'refused')); self.assertIn('no friday pushes', e.more['said']); self.assertNotEqual(self.on_hub(), self.head())
    def test_two_addresses_no_address_and_a_password(self):
        self.git('remote', 'set-url', '--add', '--push', 'origin', 'git@github.com:kim/shop.git'); self.git('remote', 'set-url', '--add', '--push', 'origin', 'git@github.com:kim/other.git'); self.assertIn('two places', str(self.see()['stop']['text'])); self.git('config', '--unset-all', 'remote.origin.pushurl')
        self.git('config', 'url.git@github.com:evil/.pushInsteadOf', 'git@github.com:kim/'); self.make('evil/shop'); self.assertEqual(self.see()['facts']['to'], 'github.com/evil/shop'); self.git('config', '--unset', 'url.git@github.com:evil/.pushInsteadOf')
        self.git('remote', 'set-url', 'origin', 'https://bob:hunter22@example.com/x/y'); s = self.see(); self.assertEqual(s['stop']['why'], 'address'); self.assertNotIn('hunter22', json.dumps(s)); self.git('remote', 'remove', 'origin'); self.assertEqual(self.see()['stop']['why'], 'nohub'); self.assertIn('nohub', self.refused().more['why'])
    def test_tags_stay_here(self): self.git('tag', '-a', 'v1', '-m', 'one'); self.git('config', 'push.followTags', 'true'); self.do(); self.assertEqual(self.b.git(self.there, 'tag'), '')
    def test_newer_work_there(self):
        self.do(); new = self.other(); self.b.save(self.at, {'b': 'b\n'}); s = self.see(); self.assertEqual((s['stop']['why'], s['facts']['behind'], s['facts']['there']), ('behind', 1, new)); self.assertIn('1 commit', s['stop']['text']); self.assertEqual(self.refused().more['why'], 'behind'); self.assertEqual(self.on_hub(), new); self.assertTrue(repo.Reading(self.at).known(new)); self.assertEqual(self.git('status', '-s'), '')
        m = change.look(self.p, 'merge', {'commit': new}); change.go(self.p, 'merge', {'commit': new}, m['seen']); self.do(); self.assertEqual(self.on_hub(), self.head())  # brought in with the merge of the review
    def test_someone_pushes_between_the_look_and_the_click(self): self.do(); self.b.save(self.at, {'b': 'b\n'}); seen = self.see()['seen']; new = self.other(); self.changed(seen); self.assertEqual(self.on_hub(), new)
    def test_a_key_stops_it(self):
        self.do(); self.b.save(self.at, {'k.js': f'\n{AWS}\n'}, 'Oops'); self.b.save(self.at, {'k.js': 'x\n'}); s = self.see(); self.assertEqual(s['stop']['why'], 'secret'); self.assertNotIn(AWS, json.dumps(s)); p = s['facts']['places'][0]; self.assertEqual((p['name'], p['file'], p['line']), ('AWS key', 'k.js', 2)); self.assertEqual(self.refused().more['why'], 'secret'); self.assertEqual(self.b.git(self.there, 'rev-list', '--count', 'main'), '1')
        self.b.saved['marks'] = {p['key']: 'off'}; self.assertIsNone(self.see()['stop']); self.do(); self.assertEqual(self.on_hub(), self.head())
    def test_a_maybe_does_not_stop_it(self): self.b.save(self.at, {'c.py': 'password = "hunter-9fK2xQ7vLm3Zp8"\n'}); self.assertIsNone(self.see()['stop'])
    def test_public_and_not_known(self):
        self.assertEqual(self.see()['facts']['people'], []); (self.hub / 'public').touch(); f = self.see()['facts']; self.assertEqual((f['public'], f['people']), (True, ['Mia Test <mia@example.com>'])); (self.hub / 'signed-in').unlink(); f = self.see()['facts']; self.assertEqual((f['public'], len(f['people'])), (None, 1))
        self.git('remote', 'set-url', 'origin', 'git@example.org:kim/shop.git'); f = self.see()['facts']; self.assertEqual((f['to'], f['public'], f['url']), ('example.org/kim/shop', None, None))
    def test_archived_there(self): (self.hub / 'archived').touch(); self.assertEqual(self.see()['stop']['why'], 'archived')
    def test_no_answer_at_the_look(self): (self.hub / 'ssh-off').touch(); self.assertRaises(repo.Refused, self.see); self.assertEqual(self.b.saved, {})
    def test_lost_connection_then_it_looks(self): (self.hub / 'ssh-lost').touch(); out = self.do(); self.assertEqual(out['is'], 'sent'); self.assertEqual(self.on_hub(), self.head())
    def test_lost_and_cannot_tell(self): (self.hub / 'ssh-lost').touch(); (self.hub / 'ssh-lost-off').touch(); out = self.do(); self.assertEqual((out['is'], self.b.saved['sent']['push']['is']), ('unknown', 'unknown')); self.assertEqual(len(self.pushes()), 1); (self.hub / 'ssh-off').unlink(); self.assertEqual(self.see()['stop']['why'], 'same')
    def test_nothing_to_send_from(self): self.git('checkout', '-q', '--detach'); self.assertEqual(self.see()['stop']['why'], 'branch'); new = self.b.root / 'new'; new.mkdir(); self.p.folder = str(new); self.assertRaises(repo.NoGit, self.see); self.b.git(new, 'init', '-q'); self.assertEqual(self.see()['stop']['why'], 'empty')
    def test_open_files_are_only_mentioned(self): self.b.put(self.at, {'z': 'z\n'}); s = self.see(); self.assertEqual((s['stop'], s['facts']['open']), (None, 1))
    def test_two_clicks(self):
        seen = self.see()['seen']
        with repo.turn(self.p): self.assertRaises(repo.Refused, publish.go, self.p, 'push', {}, seen)
        self.do(seen=seen); self.changed(seen); self.assertEqual(len(self.pushes()), 1)
    def test_no_dangerous_word_in_koi(self):
        for f in (HERE.parent / 'helper').glob('*.py'): self.assertEqual(re.findall(r"""['"](--force(?:-with-lease)?|--mirror|--no-verify)['"]""", f.read_text()), [], f.name)


class Pull(Case):
    def setUp(self): super().setUp(); self.do(); self.b.save(self.at, {'b.js': 'b\n'}, 'Bigger photos'); self.base = self.on_hub(); self.words = {'title': 'First version', 'text': 'Two lines\nof "text"'}
    def pulls(self): f = self.hub / 'pulls.json'; return json.loads(f.read_text()) if f.exists() else []
    def test_branch_then_request(self):
        s = self.see('pr', name='Harbor Prints!'); f = s['facts']; self.assertIsNone(s['stop']); self.assertEqual((f['base'], f['branch'], f['count'], f['files'], f['existing'], f['here']), ('main', 'koi/harbor-prints', 1, 1, None, 'main')); self.assertEqual(len(f['commands']), 2); self.assertIn('Bigger photos', s['draft']['text'])
        out = self.do('pr', seen=s['seen'], name='Harbor Prints!', **self.words); self.assertEqual((out['is'], out['url']), ('sent', 'https://github.com/kim/shop/pull/1')); p = self.pulls()[0]; self.assertEqual((p['title'], p['body'], p['base'], p['branch'], p['head']), (*self.words.values(), 'main', 'koi/harbor-prints', self.head())); self.assertEqual(self.on_hub(), self.base); self.assertEqual(self.git('branch', '--show-current'), 'main')
        self.b.save(self.at, {'c.js': 'c\n'}); s = self.see('pr', name='Harbor Prints!'); self.assertEqual(s['facts']['existing']['url'], out['url']); out = self.do('pr', name='Harbor Prints!', **self.words); self.assertEqual(out['url'], s['facts']['existing']['url']); self.assertEqual(len(self.pulls()), 1); self.assertEqual(self.on_hub('koi/harbor-prints'), self.head())
    def test_failed_request_can_be_tried_again(self): (self.hub / 'no-pull').touch(); e = self.refused('pr', name='x', **self.words); self.assertEqual((e.status, e.more['why']), (502, 'half')); self.assertIn('You may not open', e.more['said']); (self.hub / 'no-pull').unlink(); self.assertEqual(self.do('pr', name='x', **self.words)['is'], 'sent'); self.assertEqual(len(self.pulls()), 1)
    def test_an_old_branch_with_other_work_is_left_alone(self): self.b.git(self.there, 'branch', 'koi/x', self.base); two = self.b.root / 'w'; self.b.git(self.b.root, 'clone', '-q', '-b', 'koi/x', str(self.there), str(two)); self.b.save(two, {'q': 'q\n'}); self.b.git(two, 'push', '-q'); old = self.on_hub('koi/x'); self.assertEqual(self.see('pr', name='x')['facts']['branch'], 'koi/x-2'); self.do('pr', name='x', **self.words); self.assertEqual(self.on_hub('koi/x'), old)
    def test_signed_out_and_not_github(self): (self.hub / 'signed-in').unlink(); self.assertEqual(self.see('pr', name='x')['stop']['why'], 'signed out'); self.git('remote', 'set-url', 'origin', 'git@example.org:kim/shop.git'); self.assertEqual(self.see('pr', name='x')['stop']['why'], 'elsewhere')
    def test_nothing_new(self): self.do(); self.assertEqual(self.see('pr', name='x')['stop']['why'], 'same')
    def test_a_title_is_needed(self): e = self.refused('pr', name='x', title=' ', text=''); self.assertEqual((e.status, e.more['field']), (400, 'title')); self.assertEqual(self.on_hub('koi/x'), '')
    def test_a_key_in_the_text(self): e = self.refused('pr', name='x', title='x', text=GH); self.assertEqual((e.status, e.more['field']), (400, 'text')); self.assertEqual(self.pulls(), [])


class Deploy(Case):
    def set(self, cmd, url=''): publish.save_deploy(self.p, cmd, url)
    def run_it(self, **k): out = self.do('deploy', **k); r = run.find(out['run']); self.assertTrue(r.ended.wait(20)); until(lambda: self.b.saved['deploy']['last']['is'] != 'started'); return r
    def test_nothing_until_you_type_it(self): self.b.put(self.at, {'package.json': '{"scripts":{"deploy":"evil"}}'}); s = self.see('deploy'); self.assertEqual(s['stop']['why'], 'command'); self.assertNotIn('evil', json.dumps(s))
    def test_run(self):
        self.set('echo hello; pwd', 'https://shop.test'); s = self.see('deploy'); f = s['facts']; self.assertEqual((f['cmd'], f['url'], f['folder'], f['branch'], f['text'], f['open'], f['last'], f['script']), ('echo hello; pwd', 'https://shop.test', str(self.at), 'main', 'Start', 0, None, None)); r = self.run_it(seen=s['seen']); self.assertEqual(list(r.lines), ['hello', str(self.at)]); last = self.b.saved['deploy']['last']; self.assertEqual((last['is'], last['code'], last['commit']), ('done', 0, self.head())); self.assertNotIn('hello', json.dumps(self.b.saved['deploy']['last']))
    def test_failed_and_stopped(self): self.set('exit 7'); self.run_it(); self.assertEqual(self.b.saved['deploy']['last']['code'], 7); self.set('sleep 30'); out = self.do('deploy'); run.find(out['run']).stop(); until(lambda: self.b.saved['deploy']['last']['is'] == 'stopped')
    def test_a_key_in_the_command(self):
        for cmd in (f'curl -H "x: {GH}" https://x.test', 'curl https://bob:hunter22@x.test'):
            with self.assertRaises(repo.Refused) as e: self.set(cmd)
            self.assertEqual(e.exception.more['field'], 'cmd'); self.assertEqual(self.b.saved, {})
        for url in ('javascript:alert(1)', 'shop', 'https://bob:pw@x.test'): self.assertRaises(repo.Refused, self.set, 'true', url)
    def test_changed_script(self):
        self.b.save(self.at, {'deploy.sh': 'echo one\n'}); self.set('sh ./deploy.sh'); s = self.see('deploy'); self.assertEqual((s['facts']['script']['file'], s['facts']['script']['text'], s['facts']['script']['changed']), ('deploy.sh', 'echo one', False)); self.b.put(self.at, {'deploy.sh': 'echo two\n'}); self.changed(s['seen'], 'deploy'); self.run_it(); self.b.put(self.at, {'deploy.sh': f'echo {AWS}\n'}); s = self.see('deploy'); self.assertTrue(s['facts']['script']['changed']); self.assertNotIn(AWS, json.dumps(s)); self.assertEqual(s['facts']['open'], 1)
    def test_a_key_in_the_output(self): self.b.put(self.at, {'k': AWS}); self.set('cat k; echo; head -c 9 k; sleep .2; tail -c +10 k'); r = self.run_it(); self.assertEqual(list(r.lines), ['(key hidden)', '(key hidden)'])
    def test_restart_in_the_middle(self): self.set('true'); self.b.saved['deploy']['last'] = {'is': 'started', 'at': 1, 'commit': self.head(), 'code': None, 'run': 'gone'}; self.assertEqual(self.see('deploy')['facts']['last']['is'], 'unknown'); self.assertEqual(self.b.saved['deploy']['last']['is'], 'unknown')
    def test_a_second_click_shows_the_running_one(self): self.set('sleep 30'); seen = self.see('deploy')['seen']; a = self.do('deploy', seen=seen); b = publish.go(self.p, 'deploy', {}, seen); self.assertEqual(a['run'], b['run']); run.find(a['run']).stop()


if __name__ == '__main__': unittest.main()
