import json, os, sys, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import github, repo
from tests.test_project import Desk


class GitHub(Desk):
    def setUp(self):
        super().setUp(); self.hub = self.user / 'hub'; self.hub.mkdir(); os.environ['GH_FAKE'] = str(self.hub); (self.hub / 'signed-in').touch(); self.tools = self.user / 'bin'; self.tools.mkdir(); (self.tools / 'gh').write_text(f'#!/bin/sh\nexec {sys.executable} {Path(__file__).parent / "fake_gh.py"} "$@"\n'); (self.tools / 'gh').chmod(0o755); os.environ['PATH'] = f"{self.tools}:{os.environ['PATH']}"
        self.git(self.user, 'config', '--global', f'url.{self.hub}/repos/.insteadOf', 'https://github.com/'); p = mock.patch.object(repo, 'PROTOCOLS', 'file:https:ssh'); p.start(); self.addCleanup(p.stop); self.id = None
    def project(self): self.at = self.user / 'Projects/harbor-prints'; self.id = self.made()['id']; return self.id
    def calls(self): f = self.hub / 'calls'; return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []
    def creates(self): return [c for c in self.calls() if c[:2] == ['repo', 'create']]
    def send(self, status=201, **body): got, data = self.post(f'{self.id}/github', **({'owner': 'harbor-kim', 'name': 'harbor-prints', 'public': False} | body)); self.assertEqual(got, status, data); return data
    def on_hub(self, name='harbor-prints'): return self.hub / 'repos/harbor-kim' / f'{name}.git'
    def commit(self, **files):
        for name, words in files.items(): (self.at / name.replace('__', '.')).write_text(words)
        self.git(self.at, 'add', '-Af'); self.git(self.at, 'commit', '-qm', 'more')
    def tearDown(self):
        """Nothing that Koi saved or answered may hold a sign-in."""
        for p in self.dir.rglob('*'):
            if p.is_file(): self.assertNotIn(b'gho_', p.read_bytes(), p)

    def test_nothing_is_called_without_a_click(self): self.project(); self.everything(); self.fine(f'{self.id}/github/look'); self.assertEqual(self.calls(), [])
    def test_state(self):
        s, d = self.call('GET', '/github'); self.assertEqual((s, d), (200, {'state': 'ready', 'owners': [{'name': 'harbor-kim', 'you': True}, {'name': 'pier-studio', 'you': False}], 'why': ''})); (self.hub / 'offline').touch(); d = self.call('GET', '/github')[1]; self.assertEqual((d['state'], d['owners']), ('ready', [])); self.assertIn('didn’t answer', d['why']); self.assertNotIn('gho_', json.dumps(d))
        (self.hub / 'signed-in').unlink(); self.assertEqual(self.call('GET', '/github')[1]['state'], 'signed out'); os.environ['PATH'] = '/usr/bin:/bin'
        with mock.patch.object(github, 'program', return_value=None): self.assertEqual(self.call('GET', '/github')[1]['state'], 'missing'); self.assertEqual(self.call('POST', '/github/login', {})[0], 409)
    def test_signing_in_is_its_own_terminal(self): s, d = self.call('POST', '/github/login', {}); self.assertEqual(s, 201); self.k.login_take(d['terminal']); self.assertEqual(self.k.login['run'], [str(self.tools / 'gh'), 'auth', 'login', '--hostname', 'github.com', '--web', '--git-protocol', 'https', '--skip-ssh-key']); self.k.login_over(); self.assertEqual(self.k.login_open() and self.k.login['run'][-2:], ['auth', 'login'])
    def test_look(self): self.project(); self.assertEqual(self.fine(f'{self.id}/github/look'), {'name': 'harbor-prints', 'commits': 1, 'files': ['.gitignore', 'CLAUDE.md', 'README.md', 'docs/PLAN.md'], 'count': 4, 'branch': 'main'})
    def test_create_and_send(self):
        self.project(); p = self.send()['project']; self.assertEqual(p['github'], {'url': 'https://github.com/harbor-kim/harbor-prints', 'owner': 'harbor-kim', 'name': 'harbor-prints', 'public': False, 'sent': True}); self.assertEqual((self.on_hub() / 'made-as').read_text(), '--private'); self.assertEqual(self.git(self.on_hub(), 'rev-parse', 'main'), self.git(self.at, 'rev-parse', 'HEAD'))
        self.assertEqual(self.git(self.at, 'config', 'remote.origin.url'), 'https://github.com/harbor-kim/harbor-prints.git'); self.assertEqual(self.git(self.at, 'config', '--local', '--get-regexp', '.').count('credential'), 0); self.assertEqual(self.send(409)['why'], 'there'); self.assertEqual(len(self.creates()), 1)
    def test_private_unless_public_is_exactly_true(self):
        self.project()
        for odd in ('true', 1, 'yes', None): (self.hub / 'no-create').touch(); self.send(502, public=odd)
        self.assertEqual({c[3] for c in self.creates()}, {'--private'}); (self.hub / 'no-create').unlink(); self.assertTrue(self.send(public=True)['project']['github']['public']); self.assertEqual(self.creates()[-1][3], '--public')
    def test_name_taken(self): self.project(); self.git(self.user, 'init', '-q', '--bare', str(self.on_hub())); said = self.send(409); self.assertEqual((said['field'], said['error']), ('name', 'harbor-kim already has a repository with this name. Choose another one.')); self.assertEqual(self.creates(), []); self.send(name='other')
    def test_a_wrong_name(self):
        self.project()
        for name in ('', 'a b', '../x', '..', '-', None, 'x' * 101, 'a/b', 'x.git'): name == '-' or self.assertEqual(self.send(400, name=name)['field'], 'name', name)
        for owner in ('', '--public', 'a/b', None): self.assertEqual(self.send(400, owner=owner)['field'], 'owner')
        self.assertEqual(self.calls(), [])
    def test_it_already_sends_somewhere(self): self.project(); self.git(self.at, 'remote', 'add', 'origin', 'https://mia:pw@example.com/a/b'); said = self.send(409); self.assertEqual(said['why'], 'origin'); self.assertNotIn('pw', said['error']); self.assertEqual(self.creates(), [])
    def test_a_secret_in_an_old_commit(self):
        self.project(); self.commit(__env='KEY=1'); (self.at / '.env').unlink(); self.commit(); self.commit(a='a'); said = self.send(409); self.assertEqual((said['why'], said['files']), ('secret', ['.env'])); self.assertEqual(self.creates(), []); self.assertEqual(self.no(409, f'{self.id}/github/look')['why'], 'secret')
    def test_no_git_and_no_commit(self): at = self.user / 'plain'; at.mkdir(); self.id = self.fine('open', folder='~/plain')['project']['id']; self.assertEqual(self.send(409)['why'], 'nogit'); self.git(at, 'init', '-q'); self.assertEqual(self.send(409)['why'], 'empty')
    def test_signed_out_and_missing(self):
        self.project(); (self.hub / 'signed-in').unlink(); self.assertEqual(self.send(409)['why'], 'signed out')
        with mock.patch.object(github, 'program', return_value=None): self.assertEqual(self.send(409)['why'], 'missing')
    def test_stopped_halfway_then_sent_again(self):
        self.project(); hook = self.at / '.git/hooks/pre-push'; hook.parent.mkdir(exist_ok=True); hook.write_text('#!/bin/sh\necho "no net gho_ABCDEF12345" >&2; exit 1\n'); hook.chmod(0o755); said = self.send(502); self.assertEqual((said['why'], said['project']['github']['sent']), ('half', False)); self.assertNotIn('gho_', json.dumps(said)); hook.unlink(); self.helper()
        got, data = self.post(f'{self.id}/github', again=True); self.assertEqual((got, data['project']['github']['sent']), (201, True)); self.assertEqual(len(self.creates()), 1); self.assertEqual(self.post(f'{self.id}/github', again=True)[0], 409)
    def test_only_what_was_checked_is_sent(self):
        self.project(); checked = self.git(self.at, 'rev-parse', 'HEAD'); make = self.p.github.make
        def slow(*a): make(*a); self.commit(__env='KEY=1')
        with mock.patch.object(self.p.github, 'make', slow): self.send(public=True)
        self.assertEqual(self.git(self.on_hub(), 'rev-parse', 'main'), checked); self.assertEqual(self.git(self.on_hub(), 'log', '--all', '--format=%H').split(), [checked]); self.assertEqual(self.git(self.at, 'rev-parse', '--abbrev-ref', 'main@{upstream}'), 'origin/main')
    def test_koi_stopped_right_after_creating(self):
        self.project()
        with mock.patch.object(self.p.github, 'note', side_effect=RuntimeError): self.send(500)
        self.helper(); self.assertIsNone(self.everything()['projects'][0]['github']); self.assertTrue(self.send()['project']['github']['sent']); self.assertEqual(len(self.creates()), 1)
    def test_no_answer_in_time_then_it_looks_first(self):
        self.project(); (self.hub / 'slow-create').touch(); real = github.gh
        with mock.patch.object(github, 'gh', lambda *a, timeout=30: real(*a, timeout=2)): self.assertTrue(self.send()['project']['github']['sent'])
        self.assertEqual(len(self.creates()), 1)
    def test_github_says_no(self): self.project(); (self.hub / 'no-create').touch(); self.assertIn('does not let you', self.send(502)['error']); self.assertIsNone(self.everything()['projects'][0]['github'])
    def test_git_asks_gh_only_for_github(self):
        key = 'credential.https://github.com.helper'; self.assertEqual(self.p.github.lend('github.com'), ('-c', f'{key}=', '-c', f"{key}=!{self.tools / 'gh'} auth git-credential")); self.assertEqual(self.p.github.lend('example.com'), ())
        for host, there in (('github.com', True), ('example.com', False)): out = repo.run([*self.p.github.lend('github.com'), '-c', 'credential.interactive=false', 'credential', 'fill'], input=f'protocol=https\nhost={host}\n\n').stdout; self.assertEqual('gho_' in out, there, host)


if __name__ == '__main__': unittest.main()
