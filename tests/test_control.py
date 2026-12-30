import json, os, sys, tempfile, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests.fixtures import Home, bot, tool, you
FAKE = [sys.executable, str(Path(__file__).parent / 'fake_claude.py')]

class Control(unittest.TestCase):
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); os.environ['CLAUDE_CONFIG_DIR'] = str(self.h.home); self.dir = Path(self.h.tmp.name) / 'state'; self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.addCleanup(lambda: self.k.tmux.run('kill-server')); self.k.allow(self.h.work)
    def until(self, what, seconds=6):
        end = time.time() + seconds
        while time.time() < end:
            v = what()
            if v: return v
            time.sleep(.05)
        self.fail('waited too long')
    def get(self, i): return next((a for a in self.k.agents() if a['id'] == i), None)
    def in_state(self, i, s): return self.until(lambda: (a := self.get(i)) and a['state'] == s and a)
    def start(self, task='', state='rest'): i = self.k.start(self.h.work, task); self.in_state(i, state); return i
    def said(self, i): return [l['t'] for l in self.get(i)['log'] if l['k'] == 'you']
    def refused(self, status, call, *a):
        with self.assertRaises(koi.Refused) as e: call(*a)
        self.assertEqual(e.exception.status, status); return str(e.exception)

    def test_start_with_a_task(self):
        i = self.start('-- fix "the" menu;'); a = self.get(i); self.assertTrue(a['managed']); self.assertEqual(a['attach'], f'koi attach {i}'); self.assertEqual(self.said(i), ['-- fix "the" menu;'])

    def test_start_only_in_allowed_folders(self):
        self.refused(403, self.k.start, '/etc', ''); self.refused(403, self.k.start, self.h.work / '..', ''); (self.h.work / 'inner').mkdir(); self.refused(403, self.k.start, self.h.work / 'inner', '')

    def test_messages_arrive_once_and_unchanged(self):
        i = self.start(); texts = ['Line one\nsays "hi" and \'bye\'\n$HOME `x` \\n ; done', '-starts with a dash', '/looks like a command', 'emoji 🐟 and é']
        for n, t in enumerate(texts): self.k.send(i, t); self.until(lambda: len(self.said(i)) == n + 1)
        self.assertEqual(self.said(i), texts)

    def test_message_reaches_a_busy_agent(self): i = self.start('work', 'work'); self.k.send(i, 'and this'); self.until(lambda: 'and this' in self.said(i))
    def test_empty_message_is_refused(self): self.refused(400, self.k.send, self.start(), '  \n')
    def test_unknown_agent(self): self.refused(404, self.k.send, 'koi-nope', 'x')

    def test_waiting_agent_gets_no_typing(self):
        i = self.start('ask', 'need'); self.assertIn('question', self.refused(409, self.k.send, i, 'hello')); self.assertEqual(self.said(i), ['ask'])

    def test_question_that_appears_mid_message_is_not_answered(self):
        i = self.start(); self.refused(409, self.k.send, i, 'flip'); time.sleep(.2); self.assertNotIn(b'\r', next(self.h.home.glob('keys-*')).read_bytes())

    def test_plain_claude_is_view_only(self):
        self.h.session(status='busy'); a = self.k.agents()[0]; self.assertEqual((a['managed'], a['attach']), (False, None))
        for call in (lambda: self.k.send(a['id'], 'x'), lambda: self.k.stop(a['id']), lambda: self.k.remove(a['id']), lambda: self.k.add_sub(a['id'], 'x', None)): self.assertIn('koi', self.refused(409, call))

    def test_plain_claude_waiting_says_where_to_answer(self): self.h.session(status='waiting'); self.assertEqual(self.k.agents()[0]['ask']['kind'], 'terminal')

    def test_stop_then_remove(self):
        i = self.start('work', 'work'); self.assertIn('Stop it', self.refused(409, self.k.remove, i)); self.k.stop(i); self.in_state(i, 'rest'); self.k.remove(i); self.until(lambda: self.get(i) is None)

    def test_waiting_agent_cannot_be_removed(self): i = self.start('ask', 'need'); self.refused(409, self.k.remove, i); self.k.stop(i); self.in_state(i, 'rest')

    def test_agent_with_working_sub_agents_counts_as_working(self):
        i = self.start('hi'); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']; self.h.write(you('Go', origin=None), sid=sid, sub='zz'); d = next((self.h.home / 'projects').glob(f'*/{sid}')); d.rename(self.h.home / 'projects' / 'slug' / sid)
        self.in_state(i, 'work'); self.refused(409, self.k.remove, i)

    def payload(self, i, tool_name='Bash', **args): return {'session_id': koi.scan(self.h.home)[next(iter(koi.scan(self.h.home)))]['sessionId'], 'tool_name': tool_name, 'tool_input': args}
    def test_answer_yes_and_no(self):
        i = self.start('ask', 'need')
        for yes, decision in ((True, {'behavior': 'allow'}), (False, {'behavior': 'deny', 'message': 'The user said no from Koi.', 'interrupt': True})):
            q = self.k.asked(self.payload(i, command='npm install')); ask = self.get(i)['ask']; self.assertEqual((ask['kind'], ask['text'], ask['detail'], ask['tool']), ('permission', 'Can I run this command?', 'npm install', 'Bash')); self.assertFalse(q.event.is_set())
            self.k.answer(i, ask['id'], yes); self.assertTrue(q.event.wait(1)); self.assertEqual(q.decision, decision); self.refused(409, self.k.answer, i, ask['id'], yes)

    def test_edit_question_names_the_file(self): i = self.start('ask', 'need'); self.k.asked(self.payload(i, 'Edit', file_path='/x/a.py', new_string='z')); a = self.get(i)['ask']; self.assertEqual((a['text'], a['detail']), ('Can I change this file?', '/x/a.py'))
    def test_answered_in_the_terminal(self): i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, command='x')); self.k.forget(q); self.assertEqual(self.get(i)['ask']['kind'], 'terminal'); self.refused(409, self.k.answer, i, q.id, True)
    def test_choices_and_plans_go_to_the_terminal(self):
        i = self.start('ask', 'need')
        for t in ('AskUserQuestion', 'ExitPlanMode'): self.assertIsNone(self.k.asked(self.payload(i, t))); a = self.get(i)['ask']; self.assertEqual((a['kind'], a['detail']), ('terminal', f'koi attach {i}'))

    ASKED = [{'question': 'What should it run?', 'header': 'Run', 'multiSelect': False, 'options': [{'label': 'A page', 'description': 'nginx'}, {'label': 'An API', 'description': ''}]}, {'question': 'Which parts?', 'header': 'Parts', 'multiSelect': True, 'options': [{'label': 'Menu', 'description': ''}, {'label': 'Cart', 'description': ''}]}]
    def test_questions_with_choices_are_answered_from_the_page(self):
        i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, 'AskUserQuestion', questions=self.ASKED, extra=1)); a = self.get(i)['ask']; self.assertEqual((a['kind'], a['text'], a['id']), ('question', 'Claude has 2 questions for you', q.id))
        self.assertEqual(a['questions'][1], {'question': 'Which parts?', 'header': 'Parts', 'multi': True, 'options': [{'label': 'Menu', 'description': ''}, {'label': 'Cart', 'description': ''}]})
        for bad in (None, {}, 'x', {'What should it run?': 'A page'}, {'What should it run?': ' ', 'Which parts?': ['Menu']}, {'What should it run?': 'A page', 'Which parts?': []}, {'What should it run?': 5, 'Which parts?': ['Menu']}, {'What should it run?': 'x' * 5000, 'Which parts?': ['Menu']}): self.refused(400, self.k.answer, i, q.id, True, bad); self.assertFalse(q.event.is_set())
        self.k.answer(i, q.id, True, {'What should it run?': 'My own idea', 'Which parts?': ['Menu', 'Cart']}); self.assertEqual(q.decision, {'behavior': 'allow', 'updatedInput': {'questions': self.ASKED, 'extra': 1, 'answers': {'What should it run?': 'My own idea', 'Which parts?': 'Menu, Cart'}}})
    def test_questions_can_be_skipped(self): i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, 'AskUserQuestion', questions=self.ASKED)); self.k.answer(i, q.id, False); self.assertEqual(q.decision['behavior'], 'deny'); self.assertIn('skipped', q.decision['message']); self.assertNotIn('interrupt', q.decision)
    def test_strange_questions_go_to_the_terminal(self):
        i = self.start('ask', 'need')
        for qs in (None, 'x', [], [5], [{'question': 'a'}], [{'question': 'a', 'options': ['b']}], [{'question': '', 'options': []}]): self.assertIsNone(self.k.asked(self.payload(i, 'AskUserQuestion', questions=qs)), qs)

    def test_a_project_is_done_when_you_say_so(self):
        i = self.k.start(self.h.work, 'hi', 'game'); self.assertFalse(self.in_state(i, 'rest')['done']); self.k.finish(i, True); self.assertTrue(koi.Koi(self.h.home, self.dir, claude=FAKE).agents()[0]['done']); self.k.send(i, 'one more thing'); self.until(lambda: 'one more thing' in self.said(i)); a = self.get(i); self.assertEqual((a['done'], a['kind'], a['folder']), (True, 'game', str(self.h.work.resolve()))); self.k.finish(i, False); self.assertFalse(self.get(i)['done']); self.refused(404, self.k.finish, 'koi-nope', True)

    def trust(self): (self.h.home / 'ask-trust').touch(); i = self.k.start(self.h.work, 'hi'); return i, self.until(lambda: (a := self.get(i)) and a['ask'] and a)
    def test_trust_question_is_shown_and_left_alone(self):
        i, a = self.trust(); self.assertEqual((a['state'], a['ask']['kind'], a['ask']['detail'], a['folder']), ('need', 'trust', str(self.h.work), str(self.h.work))); self.refused(409, self.k.send, i, 'hello'); self.refused(409, self.k.stop, i); time.sleep(.3); self.assertEqual(next(self.h.home.glob('keys-*')).read_bytes(), b'')
    def test_trust_yes(self): i, a = self.trust(); self.k.answer(i, a['ask']['id'], True); self.in_state(i, 'rest'); self.assertEqual(self.said(i), ['hi'])
    def test_trust_no(self): i, a = self.trust(); self.k.answer(i, a['ask']['id'], False); self.until(lambda: self.get(i) is None)

    def test_new_helper_finds_running_agents(self): i = self.start(); again = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual([(a['id'], a['managed']) for a in again.agents()], [(i, True)]); self.assertEqual(again.folders()[0]['path'], str(self.h.work.resolve()))
    def test_agent_that_leaves_is_gone(self): i = self.start(); self.k.send(i, 'bye'); self.until(lambda: self.get(i) is None)

    def test_sub_agent_requests(self):
        i = self.start(); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']
        self.k.add_sub(i, 'Check "links"', None); self.until(lambda: len(self.get(i)['log']) >= 2); self.k.add_sub(i, 'Look', 'Explore'); self.refused(400, self.k.add_sub, i, ' ', None); self.refused(400, self.k.add_sub, i, 'x', 'Bad type"')
        base = self.h.home / 'projects' / 'slug' / sid / 'subagents'; base.mkdir(parents=True)
        def sub(n, kind, *rows): (base / f'agent-{n}.meta.json').write_text(json.dumps({'agentType': kind, 'description': f'Sub {n}'})); (base / f'agent-{n}.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        sub('a1', 'general-purpose', you('Go', origin=None)); sub('a2', 'Explore', you('Go', origin=None), bot('Done')); self.get(i); self.k.send_sub(i, 'a1', 'Also\nthis'); self.k.stop_sub(i, 'a1'); self.refused(409, self.k.send_sub, i, 'a2', 'x'); self.refused(409, self.k.stop_sub, i, 'a2'); self.refused(404, self.k.stop_sub, i, 'zz')
        raw = lambda: [json.loads(l)['message']['content'] for l in (self.h.home / 'projects' / 'slug' / f'{sid}.jsonl').read_text().splitlines() if json.loads(l)['type'] == 'user']
        self.until(lambda: len(raw()) == 4); self.assertEqual(raw(), ['Start one background sub-agent now. Its task, word for word: "Check "links""', 'Start one background sub-agent now. Type: Explore. Its task, word for word: "Look"', 'Pass this message on to your sub-agent "Sub a1" (id a1) word for word, using SendMessage: "Also\nthis"', 'Stop only your sub-agent "Sub a1" (id a1) using the TaskStop tool. Leave everything else alone.'])
        self.assertEqual([l['t'] for l in self.get(i)['log'] if l['k'] != 'bot'], ['Asked for a sub-agent: Check "links"', 'Asked for a sub-agent: Look', 'Passed your message to Sub a1', 'Asked to stop Sub a1'])

    def test_kind_of_project(self):
        i = self.k.start(self.h.work, 'hi', 'website'); self.assertEqual(self.until(lambda: self.get(i))['kind'], 'website'); self.in_state(i, 'rest'); self.assertEqual(self.get(i)['kind'], 'website'); self.assertEqual(koi.Koi(self.h.home, self.dir, claude=FAKE).agents()[0]['kind'], 'website')
        j = self.k.start(self.h.work); self.assertIsNone(self.until(lambda: self.get(j))['kind']); self.refused(400, self.k.start, self.h.work, '', 'castle"'); self.h.session(); self.assertTrue(all(a['kind'] is None for a in self.k.agents() if not a['managed']))

    def test_remove_a_sub_agent(self):
        i = self.start('hi'); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']; base = self.h.home / 'projects' / 'slug' / sid / 'subagents'; base.mkdir(parents=True)
        def sub(n, *rows): (base / f'agent-{n}.meta.json').write_text(json.dumps({'agentType': 'general-purpose', 'description': n})); open(base / f'agent-{n}.jsonl', 'a').write(''.join(json.dumps(r) + '\n' for r in rows))
        sub('a1', you('Go', origin=None)); sub('a2', you('Go', origin=None), bot('Done')); ids = lambda: [s['id'] for s in self.get(i)['subs']]; self.assertEqual(sorted(ids()), ['a1', 'a2'])
        self.assertIn('Stop it', self.refused(409, self.k.remove_sub, i, 'a1')); self.k.remove_sub(i, 'a2'); self.assertEqual(ids(), ['a1']); self.refused(404, self.k.remove_sub, i, 'a2')
        sub('a2', you('One more thing', origin=None)); self.assertEqual(sorted(ids()), ['a1', 'a2'])

    def test_message_arrives_when_the_terminal_is_scrolled_up(self):
        i = self.start(); self.k.tmux.run('copy-mode', '-t', f'={i}:'); self.k.send(i, 'still here'); self.until(lambda: self.said(i) == ['still here'])

    def test_stop_works_when_the_terminal_is_scrolled_up(self): i = self.start('work', 'work'); self.k.tmux.run('copy-mode', '-t', f'={i}:'); self.k.stop(i); self.in_state(i, 'rest')

    def test_long_command_is_shown_whole_or_not_at_all(self):
        i = self.start('ask', 'need'); long = 'echo ' + 'x' * 9000 + '; rm -r important'; q = self.k.asked(self.payload(i, command=long)); self.assertEqual(self.get(i)['ask']['detail'], long); self.k.forget(q)
        self.assertIsNone(self.k.asked(self.payload(i, command='x' * 30000))); self.assertEqual(self.get(i)['ask']['kind'], 'terminal')

if __name__ == '__main__': unittest.main()
