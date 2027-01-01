import json, os, stat, sys, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, writer
from tests import test_api, test_control


class Drafting(unittest.TestCase):
    """“Write it from my code”, with a stand-in for Claude Code."""
    until, get, in_state, start, refused = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start', 'refused')); call = test_api.Api.call
    def setUp(self): test_api.Api.setUp(self); self.at = str(self.h.work.resolve()); self.w = self.k.writer
    def ask(self, what='', status=200, project=None): st, d, _ = self.call('POST', f'/rules/write{what}', {'project': project or self.at}); self.assertEqual(st, status, d); return d['draft'] if st == 200 else d['error']
    def ready(self, state='ready'): return self.until(lambda: (d := self.ask('/look')) and d['state'] == state and d, 9)
    def flags(self, agent): pid = next(p for p, x in self.k.tmux.panes().items() if x['name'] == agent); return json.loads(self.until(lambda: (p := self.h.home / f'argv-{pid}.json').exists() and p.read_text()))
    def wait(self): (self.h.home / 'reader-waits').touch(); d = self.ask(); self.until(lambda: self.get(d['agent'])['log']); return d

    def test_it_can_only_read(self):
        d = self.wait(); f = self.flags(d['agent']); self.assertEqual((f[f.index('--tools') + 1], f[f.index('--permission-mode') + 1], f[f.index('--model') + 1]), ('Read,Glob,Grep', 'default', 'sonnet'))
        for x in ('--restricted', '--strict-mcp-config', '--disable-slash-commands'): self.assertIn(x, f)
        s = json.loads(Path(f[f.index('--settings') + 1]).read_text()); self.assertEqual(sorted(s), ['hooks', 'permissions']); self.assertIn('PermissionRequest', s['hooks']); self.assertEqual(list(s['permissions']), ['deny'])
        for x in ('Bash', 'Write', 'Edit', 'WebFetch', 'mcp__*', 'Read(**/.env)', 'Read(**/.ENV)', 'Read(**/*.pem)', 'Read(**/.git/**)', 'Read(**/secrets/**)'): self.assertIn(x, s['permissions']['deny'])
        self.assertEqual(self.k.folders()[0]['path'], self.at); self.assertEqual(self.get(d['agent'])['name'], 'Rules: work')
    def test_no_to_every_permission(self):
        (self.h.home / 'reader-asks').touch(); self.ask(); d = self.ready(); self.assertEqual(d['text'], '# After a no\n'); tool, said = json.loads((self.h.home / 'decisions').read_text()); self.assertEqual((tool, said['behavior'], said['message']), ('Bash', 'deny', writer.NO)); self.assertFalse((self.h.work / 'x').exists())
    def test_a_draft_is_never_saved(self):
        d = self.ask(); self.assertEqual(d['state'], 'reading'); d = self.ready(); self.assertEqual((d['text'], d['why'], d['project']), ('# Shop\n\nA shop.\n', '', self.k.tidy(self.at))); self.assertEqual(list(self.h.work.iterdir()), []); self.until(lambda: self.get(d['agent']) is None)
        self.assertEqual(self.call('POST', '/rules/read', {'which': 'project', 'project': self.at})[1]['draft']['text'], d['text']); self.assertEqual(stat.S_IMODE((self.dir / 'rules-drafts.json').stat().st_mode), 0o600)
        self.ask('/stop'); self.assertIsNone(self.ask('/look')); self.assertEqual(self.call('POST', '/conversations', {})[1], {'conversations': []})
    def test_a_finished_draft_survives_a_new_helper(self):
        self.ask(); d = self.ready(); k = koi.Koi(self.h.home, self.dir, claude=test_control.FAKE); self.assertEqual(k.writer.at(self.at)['text'], d['text'])
    def test_a_new_helper_goes_on_waiting(self):
        self.wait(); self.w.watching = True; self.w.found = {}; k = koi.Koi(self.h.home, self.dir, claude=test_control.FAKE); k.writer.begin_here(lambda a: None); self.assertTrue(k.writer.watching); k.writer.stop(self.at); self.until(lambda: not k.writer.watching); self.assertEqual(k.tmux.names(), set())
    def test_cancel_closes_only_its_own_agent(self):
        i = self.start('hello'); d = self.wait(); self.assertEqual(self.ask()['agent'], d['agent']); self.assertEqual(len(self.k.agents()), 2); self.assertIsNone(self.ask('/stop')); self.until(lambda: [a['id'] for a in self.k.agents()] == [i]); self.assertIsNone(self.ask('/stop'))
    def test_it_does_nothing_else(self):
        d = self.wait()
        for what, body in (('mode', {'mode': 'plan'}), ('restart', {}), ('subs', {'task': 'x'}), ('send', {'text': 'x'}), ('model', {'model': 'opus'})): self.assertEqual(self.call('POST', f"/agents/{d['agent']}/{what}", body)[0], 409, what)
        self.assertEqual(self.k.rules.agents('all', None), []); self.assertEqual([(p['agents'], p['rules']) for p in self.k.rules.projects()], [(0, False)]); self.assertEqual([a['rules'] for a in self.w.mark(self.k.agents())], [self.k.tidy(self.at)])
    def test_the_trust_question_is_left_for_you(self):
        (self.h.home / 'ask-trust').touch(); self.ask(); d = self.until(lambda: (d := self.ask('/look'))['ask'] and d); self.assertEqual((d['state'], d['ask']['kind']), ('reading', 'trust')); time.sleep(1); self.assertEqual(next(self.h.home.glob('keys-*')).read_bytes(), b'')
        self.call('POST', f"/agents/{d['agent']}/answer", {'ask': d['ask']['id'], 'yes': True}); self.ready()
    def test_when_you_do_not_trust_it(self):
        (self.h.home / 'ask-trust').touch(); self.ask(); d = self.until(lambda: (d := self.ask('/look'))['ask'] and d); self.call('POST', f"/agents/{d['agent']}/answer", {'ask': d['ask']['id'], 'yes': False}); self.assertIn('closed before', self.ready('failed')['why'])
    def test_no_draft(self):
        (self.h.home / 'draft.md').write_text('I would rather talk.'); d = self.ask(); self.assertIn('I would rather talk.', self.ready('failed')['why']); self.until(lambda: self.get(d['agent']) is None)
    def test_a_usage_limit(self):
        (self.h.home / 'limit.json').write_text(json.dumps({'text': "You've hit your session limit · resets 3:45pm", 'at': '3:45pm'})); d = self.ask(); self.assertIn('usage limit is reached', self.ready('failed')['why']); self.until(lambda: self.get(d['agent']) is None)
    def test_too_slow(self):
        d = self.wait()
        with mock.patch.object(writer, 'LONGEST', 0): self.assertIn('10 minutes', self.ready('failed')['why'])
        self.assertIsNone(self.get(d['agent']))
    def test_what_is_refused(self):
        self.ask(status=403, project='/etc'); self.ask(status=403, project=self.at + '/none')
        with mock.patch.object(self.k, 'version', lambda: (2, 1, 247)): self.assertIn('2.1.248', self.ask(status=409))
        with mock.patch.object(self.k, 'claude', ['nothing-here']): self.ask(status=500)
        self.assertEqual((self.k.agents(), self.ask('/look')), ([], None)); self.assertEqual(self.call('POST', '/rules/write/x', {'project': self.at})[0], 404)


class Reading(unittest.TestCase):
    def test_the_draft_in_an_answer(self):
        for text, want in (('Sure.\n<rules>\n# A\n\n- b\n</rules>\nDone.', '# A\n\n- b\n'), ('<rules>```markdown\n# A\n```</rules>', '# A\n'), ('```markdown\n# A\n- `b`\n```', '# A\n- `b`\n'), ('# A\r\nb', '# A\nb\n'), ('I can’t.', ''), ('', ''), ('<rules></rules>', ''), ('<rules>\n# A\u202e\u200b\n</rules>', '# A⟦U+202E⟧⟦U+200B⟧\n')): self.assertEqual(writer.draft_in(text), want, text)
    def test_agents_md_stays_connected(self):
        w = writer.Writer.linked; self.assertEqual(w(None, '# A\n\nb\n'), '# A\n\n@AGENTS.md\n\nb\n'); self.assertEqual(w(None, '# A\n\n@AGENTS.md\n'), '# A\n\n@AGENTS.md\n'); self.assertEqual(w(None, 'b\n'), '@AGENTS.md\n\nb\n')
    def test_every_secret_name_is_closed(self):
        import fnmatch, repo
        for n in ('.env', '.env.local', 'a.pem', 'b.key', 'c.p12', 'id_rsa', '.netrc', '.npmrc', '.pypirc', 'credentials.json', 'secrets.yaml', 'x.keystore', 'x.pfx', 'terraform.tfvars', 'terraform.tfstate'): self.assertTrue(any(fnmatch.fnmatchcase(n, p) for p in writer.NAMES), n)
        self.assertLessEqual(repo.SHUT, set(writer.SHUT))
