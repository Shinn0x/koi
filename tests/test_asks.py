import json, sys, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import asks, koi
from tests import test_control
from tests.fixtures import you

def ask(tool='Bash', suggest=None, **args): return asks.Ask({'session_id': 's1', 'cwd': '/p', 'tool_name': tool, 'tool_input': args, **({'permission_suggestions': suggest} if suggest is not None else {})})
RULE = {'type': 'addRules', 'rules': [{'toolName': 'Bash', 'ruleContent': 'mkdir out *'}, {'toolName': 'Bash', 'ruleContent': 'touch out/x.txt'}], 'behavior': 'allow', 'destination': 'localSettings'}  # as the real one sends it

class OneAsk(unittest.TestCase):
    def test_a_command(self):
        v = ask(command='npm i', description='Install').view; self.assertEqual({k: v[k] for k in ('from', 'sub', 'detail', 'about', 'folder', 'change', 'always', 'rules', 'odd', 'rtl', 'kind')}, {'from': None, 'sub': None, 'detail': 'npm i', 'about': 'Install', 'folder': '/p', 'change': None, 'always': False, 'rules': [], 'odd': [], 'rtl': False, 'kind': 'permission'})
    def test_changes(self):
        self.assertEqual(ask('Edit', file_path='/p/a.py', old_string='x', new_string='y', replace_all=True).view['change'], {'file': '/p/a.py', 'text': None, 'parts': [{'before': 'x', 'after': 'y', 'all': True}]})
        self.assertEqual(ask('MultiEdit', file_path='/p/a.py', edits=[{'old_string': 'x', 'new_string': 'y'}, {'old_string': '', 'new_string': 'z'}]).view['change']['parts'], [{'before': 'x', 'after': 'y', 'all': False}, {'before': '', 'after': 'z', 'all': False}])
        self.assertEqual(ask('Write', file_path='/p/a.py', content='hi\n').view['change'], {'file': '/p/a.py', 'text': 'hi\n', 'parts': []})
        self.assertEqual(ask('NotebookEdit', notebook_path='/p/a.ipynb', new_source='1+1', cell_id='c2', edit_mode='insert').view['change'], {'file': '/p/a.ipynb', 'text': '1+1', 'parts': [], 'cell': 'c2', 'how': 'insert'})
        for odd in ({}, {'edits': 'x'}, {'edits': [5]}, {'old_string': 5}): ask('MultiEdit', **odd); ask('Edit', **odd)
        asks.Ask({'tool_name': None, 'tool_input': 'x'})
    def test_dont_ask_again_is_for_this_conversation_only(self):
        q = ask(suggest=[RULE, {'type': 'setMode', 'mode': 'bypassPermissions', 'destination': 'userSettings'}, {'type': 'addDirectories', 'directories': ['/'], 'destination': 'session'}, {**RULE, 'behavior': 'deny'}], command='x'); self.assertTrue(q.view['always']); self.assertEqual(q.view['rules'], ['Bash(mkdir out *)', 'Bash(touch out/x.txt)'])
        q.answer(True, always=True); self.assertEqual(q.decision, {'behavior': 'allow', 'updatedPermissions': [{'type': 'addRules', 'rules': RULE['rules'], 'behavior': 'allow', 'destination': 'session'}]})
        q = ask(suggest=[RULE], command='x'); q.answer(True); self.assertEqual(q.decision, {'behavior': 'allow'}); q = ask(suggest=[RULE], command='x'); q.answer(False, always=True); self.assertNotIn('updatedPermissions', q.decision)
        for bad in (None, 'x', [5], [{'type': 'setMode', 'mode': 'acceptEdits', 'destination': 'session'}], [{**RULE, 'rules': [{'toolName': 5}]}], [{**RULE, 'rules': []}], [{**RULE, 'rules': 'x'}]):
            q = ask(suggest=bad, command='x'); self.assertFalse(q.view['always'], bad)
            with self.assertRaises(koi.Refused): q.answer(True, always=True)
            self.assertFalse(q.event.is_set())
    def test_characters_nobody_can_see_are_marked(self):
        v = ask(command='echo a\u202egpj.sh\u200b \u00a0x\r\x1b[2K').view; self.assertEqual(v['detail'], 'echo a⟦U+202E⟧gpj.sh⟦U+200B⟧ ⟦U+00A0⟧x⟦U+000D⟧⟦U+001B⟧[2K'); self.assertIn('U+202E RIGHT-TO-LEFT OVERRIDE', v['odd']); self.assertEqual(len(v['odd']), 5)
        v = ask('Edit', file_path='/p/a', old_string='x', new_string='y\u2066').view; self.assertEqual((v['change']['parts'][0]['after'], len(v['odd'])), ('y⟦U+2066⟧', 1))
        for fine in ('tab\tline\nnext', 'é ü 漢字 ñ', '🐟 👩\u200d💻 ❤\ufe0f'): v = ask(command=fine).view; self.assertEqual((v['detail'], v['odd'], v['rtl']), (fine, [], False))
        v = ask(command='rm שלום').view; self.assertEqual((v['odd'], v['rtl']), ([], True)); self.assertTrue(ask(command='a\u200db').view['odd'])
        q = ask(command='a\u202eb', suggest=[RULE]); q.answer(True); self.assertEqual(q.decision, {'behavior': 'allow'})
    def test_only_what_is_shown_whole_can_be_answered(self):
        self.assertFalse(ask(command='x' * 15000).hidden); self.assertIn('too long', ask(command='x' * 21000).hidden); self.assertIn('too long', ask('Edit', file_path='/p/a', old_string='x' * 12000, new_string='y' * 12000).hidden); self.assertIn('too long', ask('ExitPlanMode', plan='x' * 21000).hidden)
    def test_files_with_secrets_stay_in_the_terminal(self):
        for f in ('/p/.env', '/p/.env.local', '/p/id_rsa', '/p/key.pem', '/p/credentials.json', '.env'): self.assertIn('passwords', ask('Write', file_path=f, content='KEY=1').hidden, f)
        for f in ('/p/env.py', '/p/environment', '/p/keys.md', '/p/.gitignore'): self.assertFalse(ask('Write', file_path=f, content='x').hidden, f)
    def test_a_plan(self):
        plan = {'plan': '# Do\n1. it', 'planFilePath': '/x.md'}; q = ask('ExitPlanMode', **plan); self.assertEqual((q.view['kind'], q.view['plan'], q.view['always']), ('plan', '# Do\n1. it', False))
        with self.assertRaises(koi.Refused): q.answer(True, mode='bypassPermissions')
        with self.assertRaises(koi.Refused): q.answer(True, mode='auto')
        q.answer(True, mode='acceptEdits'); self.assertEqual(q.decision, {'behavior': 'allow', 'updatedInput': plan, 'updatedPermissions': [{'type': 'setMode', 'mode': 'acceptEdits', 'destination': 'session'}]})
        q = ask('ExitPlanMode', **plan); q.answer(True); self.assertEqual(q.decision['updatedPermissions'][0]['mode'], 'default'); q = ask('ExitPlanMode', **plan); q.answer(False); self.assertEqual((q.decision['behavior'], q.decision['interrupt']), ('deny', True))
        for bad in ({}, {'plan': ' '}, {'plan': 5}): self.assertTrue(ask('ExitPlanMode', **bad).hidden)
    def test_a_mode_is_only_for_plans(self):
        with self.assertRaises(koi.Refused): ask(command='x').answer(True, mode='acceptEdits')


class Several(unittest.TestCase):
    setUp, until, get, in_state, start, said, refused, payload = (getattr(test_control.Control, n) for n in ('setUp', 'until', 'get', 'in_state', 'start', 'said', 'refused', 'payload'))
    def test_all_of_them_are_shown_and_answered_one_by_one(self):
        i = self.start('work', 'work'); one = self.k.asked({**self.payload(i, command='one'), 'agent_id': 'a1'}); two = self.k.asked(self.payload(i, command='two')); a = self.get(i); self.assertEqual([(x['detail'], x['from']) for x in a['asks']], [('one', 'a1'), ('two', None)]); self.assertEqual((a['state'], a['ask']), ('need', a['asks'][0]))
        self.k.answer(i, two.id, True); self.assertEqual([x['id'] for x in self.get(i)['asks']], [one.id]); self.k.answer(i, one.id, False); a = self.get(i); self.assertEqual((a['asks'], a['ask'], a['state']), ([], None, 'work'))
    def test_only_one_of_two_answers_counts(self):
        i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, command='x')); got = []
        def answer(yes):
            try: self.k.answer(i, q.id, yes); got.append(yes)
            except koi.Refused as e: got.append(e.status)
        both = [threading.Thread(target=answer, args=(y,)) for y in (True, False)]; [t.start() for t in both]; [t.join() for t in both]; self.assertEqual(sorted(map(str, got)), sorted(['409', str(q.decision['behavior'] == 'allow')]))
    def test_the_reason_for_a_no_is_a_message_afterwards(self):
        i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, command='x')); self.refused(400, self.k.answer, i, q.id, False, None, False, None, ['x']); self.k.answer(i, q.id, False, why='Use yarn'); self.assertNotIn('yarn', json.dumps(q.decision)); self.assertEqual([m['text'] for m in self.get(i)['queue']], ['Use yarn'])
        self.k.tmux.key(i, 'Escape'); self.in_state(i, 'rest'); self.until(lambda: self.k.pump() and 'Use yarn' in self.said(i)); self.assertEqual(self.get(i)['queue'], [])
        q = self.k.asked(self.payload(i, command='x')); self.k.answer(i, q.id, True, why='ignored with a yes'); self.assertEqual(self.get(i)['queue'], [])
    def test_why_only_the_terminal_can_answer(self): i = self.start('ask', 'need'); self.assertIsNone(self.k.asked(self.payload(i, command='x' * 30000))); a = self.get(i); self.assertEqual((a['ask']['kind'], a['ask']['id'], len(a['asks'])), ('terminal', None, 1)); self.assertIn('too long', a['ask']['text']); self.k.stop(i); self.assertEqual(self.in_state(i, 'rest')['asks'], [])


class Afterwards(unittest.TestCase):
    """What the page may say after an answer: only what Koi has seen."""
    setUp, until, get, in_state, start, said, refused, payload = (getattr(test_control.Control, n) for n in ('setUp', 'until', 'get', 'in_state', 'start', 'said', 'refused', 'payload'))
    def waits(self): i = self.start('ask', 'need'); return i, self.k.asked(self.payload(i, command='x')), self.k.known[i][1].sid
    def test_sent_and_then_it_goes_on(self):
        i, q, _ = self.waits(); self.assertEqual(self.get(i)['answered'], {}); self.k.answer(i, q.id, True); a = self.get(i); self.assertEqual((a['answered'], a['state']), ({q.id: 'sent'}, 'work'))
        self.k.tmux.key(i, 'Escape'); self.until(lambda: self.get(i)['answered'] == {q.id: 'on'}); self.in_state(i, 'rest')
    def test_an_answer_that_changed_nothing(self):
        i, q, sid = self.waits(); self.k.answer(i, q.id, True); self.k.over[sid][q.id][1] -= 11; a = self.get(i); self.assertEqual((a['answered'], a['state'], a['ask']['kind'], a['ask']['id']), ({q.id: 'stuck'}, 'need', 'terminal', None)); self.assertIn('still waits', a['ask']['text'])
        self.k.tmux.key(i, 'Escape'); self.until(lambda: self.get(i)['answered'] == {q.id: 'on'})
    def test_answered_in_its_terminal(self): i, q, _ = self.waits(); self.k.forget(q); self.assertEqual(self.get(i)['answered'], {q.id: 'there'}); e = self.refused(409, self.k.answer, i, q.id, True); self.assertIn('already', e)
    def test_answered_there_while_the_hook_stays(self):
        i, q, _ = self.waits(); self.assertEqual(self.get(i)['asks'][0]['id'], q.id); self.k.tmux.key(i, 'Escape'); self.until(lambda: self.get(i)['answered'] == {q.id: 'there'}); a = self.in_state(i, 'rest'); self.assertEqual(a['asks'], []); self.assertTrue(q.event.is_set()); self.assertIsNone(q.decision); self.k.forget(q); self.assertEqual(self.get(i)['answered'], {q.id: 'there'})
    def test_one_of_two_answered_there(self):
        open = {'t1': ('Bash', {'command': 'a'}), 't2': ('Bash', {'command': 'b'})}; i, one, sid = self.waits(); self.k.forget(one); ids = [self.k.asked(self.payload(i, command=c)) for c in 'ab']; s = self.k.known[i][1]; s.story.open = dict(open); self.assertEqual([x['id'] for x in self.get(i)['asks']], [q.id for q in ids]); s.story.open.pop('t1'); self.assertEqual([x['id'] for x in self.get(i)['asks']], [ids[1].id]); self.assertEqual(self.get(i)['answered'][ids[0].id], 'there')
    def test_closed_because_you_interrupted(self): i, q, _ = self.waits(); self.k.interrupt(i); self.k.forget(q); self.in_state(i, 'rest'); self.assertEqual(self.get(i)['answered'], {q.id: 'cut'})
    def test_a_second_answer_is_refused(self): i, q, _ = self.waits(); self.k.answer(i, q.id, True); self.refused(409, self.k.answer, i, q.id, False); self.assertEqual(q.decision['behavior'], 'allow')
    def test_messages_wait_while_it_asks(self):
        i, q, _ = self.waits(); self.assertEqual(self.k.send(i, 'and then this', id='page-message-bbbb')['queued'], True); a = self.get(i); self.assertEqual((a['held']['why'], [m['text'] for m in a['queue']]), ('question', ['and then this'])); self.assertNotIn('and then this', self.said(i)); self.assertEqual([x['id'] for x in a['asks']], [q.id])
        self.k.answer(i, q.id, True); self.k.tmux.key(i, 'Escape'); self.until(lambda: self.k.pump() and 'and then this' in self.said(i)); self.assertEqual(self.said(i).count('and then this'), 1)


class Elsewhere(unittest.TestCase):
    """An agent from your own terminal: Koi can show what it asks, and no more."""
    def story(self, *tools):
        s = koi.Story()
        for n, (name, args) in enumerate(tools): s.feed({'type': 'assistant', 'uuid': f'u{n}', 'message': {'role': 'assistant', 'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': f't{n}', 'name': name, 'input': args}]}})
        return s
    def seen(self, story): return asks.elsewhere(type('S', (), {'sid': 's1', 'info': {'cwd': '/p'}, 'story': story, 'subs': {}})())
    def test_what_it_asks(self):
        v = self.seen(self.story(('Bash', {'command': 'npm test'}))); self.assertEqual((v['id'], v['there'], v['kind'], v['detail'], v['always']), (None, True, 'permission', 'npm test', False))
        v = self.seen(self.story(('AskUserQuestion', {'questions': [{'question': 'Which one?', 'options': [{'label': 'Red'}]}]}))); self.assertEqual((v['kind'], v['questions'][0]['options'][0]['label']), ('question', 'Red'))
        self.assertEqual(self.seen(self.story(('ExitPlanMode', {'plan': '# Plan'})))['plan'], '# Plan')
    def test_only_when_it_is_sure(self):
        s = self.story(('Bash', {'command': 'a'}), ('Bash', {'command': 'b'})); self.assertIsNone(self.seen(s)); s.feed({'type': 'user', 'uuid': 'x', 'message': {'role': 'user', 'content': [{'type': 'tool_result', 'tool_use_id': 't0', 'content': 'ok'}]}}); self.assertEqual(self.seen(s)['detail'], 'b')
        self.assertIsNone(self.seen(self.story())); self.assertIsNone(self.seen(self.story(('Write', {'file_path': '/p/.env', 'content': 'KEY=1'}))))
    def test_a_new_request_starts_again(self): s = self.story(('Bash', {'command': 'a'})); s.feed({'type': 'user', 'uuid': 'y', 'message': {'role': 'user', 'content': 'something else'}}); self.assertIsNone(self.seen(s))

if __name__ == '__main__': unittest.main()
