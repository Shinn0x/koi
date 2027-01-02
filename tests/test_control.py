import re, json, os, sys, tempfile, threading, time, unittest
from unittest import mock
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests.fixtures import Home, bot, note, tool, you
from tests.pace import SLOW
FAKE = [sys.executable, str(Path(__file__).parent / 'fake_claude.py')]

class Control(unittest.TestCase):
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); os.environ['CLAUDE_CONFIG_DIR'] = str(self.h.home); self.dir = Path(self.h.tmp.name) / 'state'; self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.addCleanup(lambda: self.k.tmux.run('kill-server')); self.k.allow(self.h.work)
    def until(self, what, seconds=6):
        end = time.time() + seconds * SLOW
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

    def test_message_reaches_a_busy_agent_when_you_want_it_now(self): i = self.start('work', 'work'); self.k.send(i, 'and this', now=True); self.until(lambda: 'and this' in self.said(i))
    def test_empty_message_is_refused(self): self.refused(400, self.k.send, self.start(), '  \n')
    def test_unknown_agent(self): self.refused(404, self.k.send, 'koi-nope', 'x')

    def test_waiting_agent_gets_no_typing(self):
        i = self.start('ask', 'need'); self.assertTrue(self.k.send(i, 'hello')['queued']); self.k.pump(); self.assertEqual(self.said(i), ['ask']); self.assertEqual(self.get(i)['held']['why'], 'terminal')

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

    def test_a_question_names_the_sub_agent_that_asked(self):
        i = self.start('ask', 'need'); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']; base = self.h.home / 'projects' / 'slug' / sid / 'subagents'; base.mkdir(parents=True)
        for n in ('a1', 'a2'): (base / f'agent-{n}.meta.json').write_text(json.dumps({'agentType': 'general-purpose', 'description': f'Sub {n}'})); (base / f'agent-{n}.jsonl').write_text(json.dumps(you('Go', origin=None)) + '\n')
        q = self.k.asked({**self.payload(i, command='npm install'), 'agent_id': 'a2', 'agent_type': 'general-purpose'}); a = self.get(i); self.assertEqual((a['ask']['sub'], [(s['id'], s['state']) for s in a['subs']]), ('a2', [('a2', 'need'), ('a1', 'work')])); self.assertIn('Answer', self.refused(409, self.k.remove_sub, i, 'a2'))
        self.k.answer(i, q.id, True); self.assertEqual({s['state'] for s in self.get(i)['subs']}, {'work'}); self.k.asked(self.payload(i, command='x')); a = self.get(i); self.assertIsNone(a['ask']['sub']); self.assertEqual({s['state'] for s in a['subs']}, {'work'})
        self.k.asks.clear(); self.k.asked({**self.payload(i, command='x'), 'agent_id': ['odd']}); self.assertIsNone(self.get(i)['ask']['sub'])

    def test_edit_question_names_the_file(self): i = self.start('ask', 'need'); self.k.asked(self.payload(i, 'Edit', file_path='/x/a.py', new_string='z')); a = self.get(i)['ask']; self.assertEqual((a['text'], a['detail']), ('Can I change this file?', '/x/a.py'))
    def test_answered_in_the_terminal(self): i = self.start('ask', 'need'); q = self.k.asked(self.payload(i, command='x')); self.k.forget(q); self.assertEqual(self.get(i)['ask']['kind'], 'terminal'); self.refused(409, self.k.answer, i, q.id, True)
    def test_odd_choices_and_plans_go_to_the_terminal(self):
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
        i, a = self.trust(); self.assertEqual((a['state'], a['ask']['kind'], a['ask']['detail'], a['folder']), ('need', 'trust', str(self.h.work.resolve()), str(self.h.work.resolve()))); self.refused(409, self.k.send, i, 'hello'); self.refused(409, self.k.stop, i); time.sleep(.3); self.assertEqual(next(self.h.home.glob('keys-*')).read_bytes(), b'')
    def test_the_folder_is_known_with_an_old_tmux(self):
        """tmux before 3.3, as in Ubuntu 22.04, can't say where a pane began. Without the folder nobody knows what they would trust."""
        i, _ = self.trust(); run = self.k.tmux.run; here = str(self.h.work.resolve())
        def old(*args, **more): return run(*[re.sub(r'pane_start_path', 'no_such_word', x) for x in args], **more)
        with mock.patch.object(self.k.tmux, 'run', old):
            self.assertEqual((self.get(i)['ask']['detail'], self.get(i)['folder']), (here, here))
            run('set-option', '-u', '-t', f'={i}:', '@koi_folder'); self.assertEqual(self.get(i)['ask']['detail'], here)  # started by an older Koi
    def test_a_folder_with_an_odd_name(self):
        (self.h.home / 'ask-trust').touch(); at = self.h.work / 'a, #{pane_pid} b;'; at.mkdir(); self.k.allow(str(at.resolve())); i = self.k.start(at, 'hi'); self.assertEqual(self.until(lambda: (a := self.get(i)) and a['ask'] and a)['ask']['detail'], str(at.resolve()))
    def test_trust_yes(self): i, a = self.trust(); self.k.answer(i, a['ask']['id'], True); self.in_state(i, 'rest'); self.assertEqual(self.said(i), ['hi'])
    def test_trust_yes_from_two_windows_presses_enter_once(self):
        i, a = self.trust(); key = self.k.tmux.key; enters = []; errors = []
        def press(name, *keys): key(name, *keys); keys == ('Enter',) and enters.append(1)
        def yes():
            try: self.k.answer_trust(i, True)
            except koi.Refused as e: errors.append(e.status)
        with mock.patch.object(self.k.tmux, 'key', press): ts = [threading.Thread(target=yes) for _ in range(2)]; [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual((len(enters), errors), (1, [409])); self.in_state(i, 'rest')
    def test_trust_no(self): i, a = self.trust(); self.k.answer(i, a['ask']['id'], False); self.until(lambda: self.get(i) is None)

    def test_agents_ask_through_the_installed_command(self):
        mine = os.environ.pop('KOI_BIN', None); self.addCleanup(lambda: mine is None or os.environ.update(KOI_BIN=mine))  # set when Koi itself runs these tests
        said = lambda: json.loads(Path(self.k.hooks()).read_text())['hooks']['PermissionRequest'][0]['hooks'][0]['command']; self.assertTrue(said().endswith('koi.py hook')); os.environ['KOI_BIN'] = '/my home/bin/koi'; self.addCleanup(os.environ.pop, 'KOI_BIN'); self.assertEqual(said(), "'/my home/bin/koi' hook")
    def test_new_helper_finds_running_agents(self): i = self.start(); again = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual([(a['id'], a['managed']) for a in again.agents()], [(i, True)]); self.assertEqual(again.folders()[0]['path'], str(self.h.work.resolve()))
    def test_agent_that_leaves_is_gone(self): i = self.start(); self.k.send(i, 'bye'); self.until(lambda: self.get(i) is None)

    def test_a_sub_agent_gets_your_words(self):
        """Koi compares what you wrote with what the sub-agent began with."""
        i = self.start(); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']; main = self.h.home / 'projects' / 'slug' / f'{sid}.jsonl'; base = main.parent / sid / 'subagents'; base.mkdir(parents=True)
        mine = ['hlep  teh "agnet" \U0001F41F\n\n`x` $HOME & <b>', 'Check the menu', 'Read the docs']; got = [mine[0], 'You help with a shop. Check the menu. Be quick.', 'Look at the documentation', 'Its own idea']
        for n, words in enumerate(got):
            if n < 3: self.k.add_sub(i, mine[n], None); self.until(lambda: sum(l['t'].startswith('Asked for a sub-agent') for l in self.get(i)['log']) == n + 1)
            with main.open('a') as f: f.write(json.dumps({'type': 'assistant', 'uuid': f'call-{n}', 'message': {'role': 'assistant', 'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': f't{n}', 'name': 'Agent', 'input': {'description': 'x', 'prompt': words}}]}}) + '\n')
            (base / f'agent-b{n}.meta.json').write_text(json.dumps({'agentType': 'general-purpose', 'description': f'Sub {n}'})); (base / f'agent-b{n}.jsonl').write_text(json.dumps(you(words, origin=None)) + '\n')
        self.until(lambda: len(self.get(i)['subs']) == 4); subs = {s['id']: s for s in self.get(i)['subs']}; self.assertEqual([(subs[f'b{n}']['asked'], subs[f'b{n}']['words']) for n in range(4)], [(mine[0], 'same'), (mine[1], 'more'), (mine[2], 'changed'), (None, None)]); self.assertEqual(subs['b0']['log'][0]['t'], mine[0])

    def test_sub_agent_requests(self):
        i = self.start(); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']
        self.k.add_sub(i, 'Check "links"', None); self.until(lambda: len(self.get(i)['log']) >= 2); self.k.add_sub(i, 'Look', 'Explore'); self.refused(400, self.k.add_sub, i, ' ', None); self.refused(400, self.k.add_sub, i, 'x', 'Bad type"')
        base = self.h.home / 'projects' / 'slug' / sid / 'subagents'; base.mkdir(parents=True)
        def sub(n, kind, *rows): (base / f'agent-{n}.meta.json').write_text(json.dumps({'agentType': kind, 'description': f'Sub {n}'})); (base / f'agent-{n}.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows))
        sub('a1', 'general-purpose', you('Go', origin=None)); sub('a2', 'Explore', you('Go', origin=None), bot('Done')); self.get(i); self.k.send_sub(i, 'a1', 'Also\nthis'); self.k.stop_sub(i, 'a1'); self.refused(409, self.k.send_sub, i, 'a2', 'x'); self.refused(409, self.k.stop_sub, i, 'a2'); self.refused(404, self.k.stop_sub, i, 'zz')
        raw = lambda: [json.loads(l)['message']['content'] for l in (self.h.home / 'projects' / 'slug' / f'{sid}.jsonl').read_text().splitlines() if json.loads(l)['type'] == 'user']
        self.until(lambda: len(raw()) == 4); self.assertEqual(raw(), [koi.ask_for_sub('Check "links"', None), koi.ask_for_sub('Look', 'Explore'), koi.pass_on({'name': 'Sub a1', 'id': 'a1'}, 'Also\nthis'), 'Stop only your sub-agent "Sub a1" (id a1) using the TaskStop tool. Leave everything else alone.']); self.assertIn('<task>Check "links"</task>', raw()[0]); self.assertIn(' Type: Explore. ', raw()[1]); self.assertIn('<message>Also\nthis</message>', raw()[2])
        self.assertEqual([l['t'] for l in self.get(i)['log'] if l['k'] != 'bot'], ['Asked for a sub-agent: Check "links"', 'Asked for a sub-agent: Look', 'Passed your message to Sub a1', 'Asked to stop Sub a1'])

    def test_kind_of_project(self):
        i = self.k.start(self.h.work, 'hi', 'website'); self.assertEqual(self.until(lambda: self.get(i))['kind'], 'website'); self.in_state(i, 'rest'); self.assertEqual(self.get(i)['kind'], 'website'); self.assertEqual(koi.Koi(self.h.home, self.dir, claude=FAKE).agents()[0]['kind'], 'website')
        j = self.k.start(self.h.work); self.assertIsNone(self.until(lambda: self.get(j))['kind']); self.refused(400, self.k.start, self.h.work, '', 'castle"'); self.h.session(); self.assertTrue(all(a['kind'] is None for a in self.k.agents() if not a['managed']))

    def test_every_kind_the_page_offers(self):
        for kind in ('website', 'app', 'fullapp', 'api', 'game', 'data', 'cloud', 'writing', 'improve', 'learn'): self.assertIn(kind, koi.KIND_NAMES)
        i = self.k.start(self.h.work, 'hi', 'improve'); self.assertEqual(self.in_state(i, 'rest')['kind'], 'improve')

    def flags(self, *a, **more):
        i = self.k.start(self.h.work, *a, **more); self.in_state(i, 'rest'); pid = next(p for p, d in self.k.tmux.panes().items() if d['name'] == i); f = json.loads((self.h.home / f'argv-{pid}.json').read_text()); self.assertEqual(f[0], '--settings'); return f[2:], i
    def test_model_and_permission_mode_reach_claude(self):
        self.assertEqual(self.flags('hi')[0], ['--permission-mode', 'default']); self.assertEqual(self.flags('hi', None, model='', mode='')[0], ['--permission-mode', 'default'])
        self.assertEqual(self.flags('hi', None, mode=None)[0], [])  # koi in a terminal follows your own settings
        self.assertEqual(self.flags('--model x', None, model='opus', mode='plan')[0], ['--permission-mode', 'plan', '--model', 'opus'])
        for mode in ('default', 'acceptEdits', 'plan', 'auto'): self.assertIn(mode, koi.MODES)
        self.assertEqual(len(koi.MODES), 4)
    def test_other_models_and_modes_are_refused(self):
        for mode in ('bypassPermissions', 'dontAsk', 'manual', 'Default', '--model', ['plan'], {'a': 1}, True): self.assertIn('permission', self.refused(400, lambda: self.k.start(self.h.work, 'hi', mode=mode)), mode)
        for model in ('gpt', 'opus; rm', '--permission-mode', 'claude-opus-5-6', ['opus'], 7): self.assertIn('model', self.refused(400, lambda: self.k.start(self.h.work, 'hi', model=model)), model)
        self.assertEqual(self.k.agents(), [])
    def test_an_agent_can_have_its_own_name(self):
        f, i = self.flags('hi', name=' Menu  fixer; '); self.assertEqual(f, ['--permission-mode', 'default', '--name', 'Menu fixer;']); self.assertEqual(self.get(i)['name'], 'Menu fixer;')
        for name in ('-x', '--model', 'a\nb', 'a\tb', 'x' * 81, ['a'], 5): self.refused(400, lambda: self.k.start(self.h.work, 'hi', name=name))
        self.assertEqual(self.flags('hi', name='  ')[0], ['--permission-mode', 'default'])
    def test_the_name_shows_before_claude_is_ready(self): (self.h.home / 'ask-trust').touch(); i = self.k.start(self.h.work, 'hi', name='Menu fixer'); self.assertEqual(self.until(lambda: self.get(i))['name'], 'Menu fixer')

    def test_remove_a_sub_agent(self):
        i = self.start('hi'); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']; base = self.h.home / 'projects' / 'slug' / sid / 'subagents'; base.mkdir(parents=True)
        def sub(n, *rows): (base / f'agent-{n}.meta.json').write_text(json.dumps({'agentType': 'general-purpose', 'description': n})); open(base / f'agent-{n}.jsonl', 'a').write(''.join(json.dumps(r) + '\n' for r in rows))
        sub('a1', you('Go', origin=None)); sub('a2', you('Go', origin=None), bot('Done')); ids = lambda: [s['id'] for s in self.get(i)['subs']]; self.assertEqual(sorted(ids()), ['a1', 'a2'])
        self.assertIn('Stop it', self.refused(409, self.k.remove_sub, i, 'a1')); self.k.remove_sub(i, 'a2'); self.assertEqual(ids(), ['a1']); self.refused(404, self.k.remove_sub, i, 'a2')
        self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(ids(), ['a1'])  # also after the helper restarts
        sub('a2', you('One more thing', origin=None)); self.assertEqual(sorted(ids()), ['a1', 'a2'])
        sub('a2', bot('Done')); self.assertEqual(sorted(ids()), ['a1', 'a2']); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(sorted(ids()), ['a1', 'a2'])

    def test_a_failed_one_of_a_view_only_agent_can_leave_the_page(self):
        info = self.h.session(); self.h.meta('b1', description='Broke'); self.h.write(you('Go', origin=None), sub='b1'); self.h.write(note('b1', 'failed')); i = f"{info['pid']}-{info['startedAt']}"; self.assertEqual([s['end'] for s in self.get(i)['subs']], ['failed'])
        self.k.remove_sub(i, 'b1'); self.assertEqual(self.get(i)['subs'], []); self.refused(409, self.k.send, i, 'x')

    def test_message_arrives_when_the_terminal_is_scrolled_up(self):
        i = self.start(); self.k.tmux.run('copy-mode', '-t', f'={i}:'); self.k.send(i, 'still here'); self.until(lambda: self.said(i) == ['still here'])

    def test_stop_works_when_the_terminal_is_scrolled_up(self): i = self.start('work', 'work'); self.k.tmux.run('copy-mode', '-t', f'={i}:'); self.k.stop(i); self.in_state(i, 'rest')

    def test_long_command_is_shown_whole_or_not_at_all(self):
        i = self.start('ask', 'need'); long = 'echo ' + 'x' * 9000 + '; rm -r important'; q = self.k.asked(self.payload(i, command=long)); self.assertEqual(self.get(i)['ask']['detail'], long); self.k.forget(q)
        self.assertIsNone(self.k.asked(self.payload(i, command='x' * 30000))); self.assertEqual(self.get(i)['ask']['kind'], 'terminal')

if __name__ == '__main__': unittest.main()
