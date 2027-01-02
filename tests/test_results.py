import json, sys, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, results
from tests.fixtures import Home, bot, note, result, tool, you

NODE = 'x\n# tests 12\n# pass 11\n# fail 1\n'; PY = 'test_a ... ok\n\n----\nRan 14 tests in 0.1s\n\nFAILED (failures=1, errors=2, skipped=1)\n'

class Tests(unittest.TestCase):
    def check(self, command, said, failed, want): got = results.test_run(command, said, failed); self.assertEqual(got and (got['passed'], got['failed'], got['ok']), want, (command, said))
    def test_programs(self):
        for command, said, failed, want in (
            ('pytest -q', '...F\n3 passed, 1 failed in 0.12s', True, (3, 1, False)), ('python3 -m pytest tests/', '====== 5 passed, 2 warnings in 1.02s ======', False, (5, 0, True)), ('pytest', '=== 2 passed, 1 error in 0.1s ===', True, (2, 1, False)),
            ('python3 -m unittest', PY, True, (10, 3, False)), ('python -m unittest tests.x', '..\nRan 2 tests in 0.001s\n\nOK\n', False, (2, 0, True)), ('node --test', NODE, True, (11, 1, False)), ('npm test', 'ℹ pass 4\nℹ fail 0\n', False, (4, 0, True)),
            ('npx jest', 'Tests:       1 failed, 5 passed, 6 total', True, (5, 1, False)), ('npm run test:unit', '\x1b[32m      Tests  7 passed (7)\x1b[39m', False, (7, 0, True)), ('cargo test', 'test result: ok. 3 passed; 0 failed; 0 ignored\ntest result: ok. 2 passed; 0 failed;', False, (5, 0, True)),
            ('npx mocha', '  5 passing (12ms)\n  1 failing\n', True, (5, 1, False)), ('npx playwright test', '  1 failed\n    a\n  3 passed (2s)', True, (3, 1, False)), ('bundle exec rspec', '10 examples, 2 failures', True, (8, 2, False)),
            ('go test ./...', 'ok  \tx\t0.1s', False, (None, None, True)), ('go test ./...', '--- FAIL: TestX', True, (None, None, False)), ('cd web && npm test', 'ok', False, (None, None, True)), ('CI=1 timeout 60 npm test 2>&1 | tail -5', '# pass 3\n# fail 0', False, (3, 0, True))): self.check(command, said, failed, want)
    def test_what_does_not_say_how_it_went(self):
        for command, said, failed in (('npm test | tail -3', 'done', False), ('npm test; echo hi', 'hi', False), ('npm test || true', '', False), ('npm test &', '', False), ('pytest --collect-only', '3 passed', False), ('pytest', 'bash: pytest: command not found', True), ('npm test', 'npm error Missing script: "test"', True), ('pytest', 'no tests ran in 0.01s', True), ('python -m unittest', 'Ran 0 tests in 0.000s\n\nOK', False),
            ('echo pytest', '3 passed in 1s', False), ('cat pytest.log', '3 passed in 1s', False), ('ls tests', '# pass 1\n# fail 0', False), ('git commit -m "run npm test"', 'x', False), ('npm install', 'ok', False), ('pytest "', '3 passed in 1s', False), ('', '', False)): self.check(command, said, failed, None)
    def test_only_the_test_part_is_shown(self): self.assertEqual(results.test_run('cd web && npm test -- --watch=false 2>&1 && echo ok', '# pass 1\n# fail 0', False)['command'], 'npm test -- --watch=false')

class Question(unittest.TestCase):
    def test_at_the_end(self):
        for text, want in (('Done. Which colour do you want?', 'Which colour do you want?'), ('Done.\n\nShall I go on? Or stop?', 'Shall I go on? Or stop?'), ('**Do you want the menu too?**', 'Do you want the menu too?'), ('Which one?\n\n- Red\n- Blue', 'Which one?'), ('Pick:\n1. Red?\n2. Blue?', 'Blue?'), ('Why? Because.', None), ('Done.', None), ('', None), ('It says:\n```\nreally?\n```', None), ('What now?\n\nI made it.', None), ('See https://x.y/?a=1', None)): self.assertEqual(results.question(text), want, text)
    def test_whether_it_waits_for_you(self):
        for text in ('Done. Which colour do you want?', 'Shall I add a footer? Let me know.', 'Want me to go on? Just say yes.', 'Which one?\n\nTell me and I do it.', 'Shall I publish it?\n\n- Yes\n- No\n\nI’ll wait for your answer.', 'Should I build it like in the pictures?', 'The menu works. Anything else I should change in the header?'): self.assertTrue(results.asks(text), text)
        for text in ('Done.', '', 'Done. Anything else?', 'Done. Is there anything else I can help with?', 'All done! What’s next?', 'What now?\n\nI made it.', 'Why did it fail? The path was wrong.', 'Let me know if you want changes.', 'Why is it slow? The pictures were big.\n\nI made them smaller. Let me know if it is still slow.'): self.assertFalse(results.asks(text), text)

class Turns(unittest.TestCase):
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close); self.info = self.h.session(status='idle')
    def agent(self): k = koi.Koi(self.h.home, Path(self.h.tmp.name) / 'state'); return k.agents()[0]
    def edit(self, name, plus, minus, n): return [tool('Edit', n, file_path=str(self.h.work / name)), result({'filePath': str(self.h.work / name), 'structuredPatch': [{'lines': [' a'] + ['+x'] * plus + ['-y'] * minus}]}, n)]
    def run_(self, command, said, n, bad=False): r = result({'stdout': said, 'stderr': '', 'interrupted': False} if not bad else 'Error: Exit code 1', n); r['message']['content'][0].update(content=said, is_error=bad); return [tool('Bash', n, command=command), r]
    def test_one_turn(self):
        self.h.write(you('Fix it'), *self.edit('a.py', 3, 1, 'e1'), *self.edit('a.py', 1, 0, 'e2'), tool('Write', 'w1', file_path=str(self.h.work / 'b/new.md')), result({'type': 'create', 'filePath': str(self.h.work / 'b/new.md'), 'content': 'one\ntwo\n', 'structuredPatch': []}, 'w1'), *self.run_('npm test', NODE, 'r1', True), *self.run_('npm test', '# pass 12\n# fail 0', 'r2'))
        self.assertIsNone(self.agent()['result']); self.h.write(bot('Fixed. See http://localhost:3000. Ship it?')); a = self.agent(); r = a['result']; self.assertEqual(r['n'], a['log'][-1]['n']); self.assertEqual({k: v for k, v in r.items() if k != 'n'}, {'text': 'Fixed. See http://localhost:3000. Ship it?', 'files': [{'name': 'a.py', 'added': 4, 'removed': 1}, {'name': 'b/new.md', 'added': 2, 'removed': 0}], 'tests': {'passed': 12, 'failed': 0, 'ok': True, 'command': 'npm test'}, 'links': ['http://localhost:3000'], 'needs': 'Ship it?', 'asks': True, 'since': None, 'whole': True})
    def while_(self, status, *rows): self.h.write(*rows); self.h.session(status=status); return self.agent()['testing']
    def test_testing_now(self):
        """While a test command runs, in front or behind, and not a moment longer."""
        behind = lambda n, task: result({'stdout': '', 'stderr': '', 'interrupted': False, 'backgroundTaskId': task}, n)
        self.assertIsNone(self.while_('busy', you('Go'), tool('Bash', 'b0', command='npm run build'))); self.assertGreater(self.while_('busy', result({}, 'b0'), tool('Bash', 'b1', command='cd x && npm test')), 1e12); self.assertIsNone(self.while_('busy', result({'stdout': '# pass 1'}, 'b1')))
        self.assertIsNone(self.while_('busy', tool('Bash', 'b2', command='sh all.sh', description='Run all page tests', run_in_background=True), behind('b2', 'task1')), 'it does something else now'); self.assertGreater(self.while_('shell', bot('They run')), 1e12); self.assertIsNone(self.while_('idle')); self.assertGreater(self.while_('shell'), 1e12); self.assertIsNone(self.while_('shell', note('task1', 'completed')))
        self.assertIsNone(self.while_('shell', tool('Bash', 'b3', command='npm run dev', description='Start the server for the tests', run_in_background=True), behind('b3', 'task2'), bot('Look')), 'a server is no test')
        self.assertGreater(self.while_('shell', tool('Bash', 'b4', command='pytest', run_in_background=True), behind('b4', 'task3'), bot('Wait')), 1e12); self.assertIsNone(self.while_('shell', result({'message': 'Successfully stopped task: task3', 'task_id': 'task3'}, 'b5')))
        self.assertIsNone(self.while_('idle', tool('Bash', 'b6', command='npm test'), you('[Request interrupted by user for tool use]', origin=None)))
    def test_since_the_last_result(self):
        self.h.write(you('One'), *self.edit('a.py', 1, 0, 'e1'), *self.run_('npm test', NODE, 'r1', True), bot('Done https://a.b/c')); first = self.agent()['result']; self.h.write(you('Two')); self.assertIsNone(self.agent()['result']); self.h.write(*self.edit('a.py', 0, 2, 'e2'), *self.edit('c.py', 1, 0, 'e3'), bot('Done https://a.b/c https://d.e')); r = self.agent()['result']
        self.assertEqual(r['since'], {'n': first['n'], 'files': ['c.py'], 'again': ['a.py'], 'links': ['https://d.e'], 'tests': {'passed': 11, 'failed': 1, 'ok': False, 'command': 'npm test'}}); self.assertIsNone(r['tests']); self.assertEqual(r['files'][0], {'name': 'a.py', 'added': 0, 'removed': 2})
    def test_a_stopped_turn_counts_for_the_next_result(self):
        """A no with a reason stops the turn and begins a new one. What was written before is still part of the work."""
        self.h.write(you('One'), bot('Done')); self.h.write(you('Two'), *self.edit('a.py', 1, 0, 'e1'), *self.run_('npm test', NODE, 'r1', True), you('[Request interrupted by user for tool use]', origin=None), you('Don’t run that')); self.assertIsNone(self.agent()['result'])
        self.h.write(*self.edit('b.py', 1, 0, 'e2'), bot('Fine')); r = self.agent()['result']; self.assertEqual([f['name'] for f in r['files']], ['a.py', 'b.py']); self.assertEqual(r['tests']['passed'], 11); self.h.write(you('Three'), bot('Yes')); self.assertEqual(self.agent()['result']['files'], [])
    def test_no_result(self):
        for rows in ([you('x'), bot('half', 'tool_use')], [you('x'), bot('a'), you('[Request interrupted by user]', origin=None)], [you('x'), bot('API Error', isApiErrorMessage=True)], []): self.h.write(*rows, you('next')); self.assertIsNone(self.agent()['result'])
    def test_commands_and_news_do_not_begin_a_turn(self):
        self.h.write(you('x'), *self.edit('a.py', 1, 0, 'e1'), bot('Started one'), note('a1', 'completed'), bot('All done'), you('<command-name>/model</command-name>', origin=None), you('Caveat', isMeta=True)); r = self.agent()['result']; self.assertEqual((r['text'], len(r['files']), r['since']), ('All done', 1, None))
    def test_sub_agents_count_and_their_words_do_not(self):
        self.h.write(you('x')); self.h.meta('a1'); self.h.write(you('Task', origin=None), *self.edit('s.py', 2, 0, 'e9'), bot('Sub says?'), sub='a1'); self.h.write(bot('Done')); r = self.agent()
        if r['result']: self.assertEqual((r['result']['text'], r['result']['files'], r['result']['needs']), ('Done', [{'name': 's.py', 'added': 2, 'removed': 0}], None))
        self.assertTrue(r['result'])
    def test_failed_changes_and_its_own_notes_do_not_count(self):
        bad = result('Error: no', 'e1'); bad['message']['content'][0]['is_error'] = True; plan = str(self.h.home / 'plans/x.md'); self.h.write(you('x'), tool('Edit', 'e1', file_path=str(self.h.work / 'a')), bad, tool('Write', 'w', file_path=plan), result({'type': 'create', 'filePath': plan, 'content': 'x'}, 'w'), bot('Done')); self.assertEqual(self.agent()['result']['files'], [])
    def test_model_mode_and_how_full(self):
        full = bot('hi'); full['message'].update(model='claude-haiku-5-5', usage={'input_tokens': 2, 'cache_read_input_tokens': 60000, 'cache_creation_input_tokens': 5000, 'output_tokens': 98}); self.h.write(you('x'), {'type': 'permission-mode', 'permissionMode': 'plan'}, full); a = self.agent(); self.assertEqual((a['model'], a['mode'], a['context']), ('Haiku 5.5', 'plan', {'used': 65100, 'size': None, 'percent': None, 'sure': False}))
        k = koi.Koi(self.h.home, Path(self.h.tmp.name) / 'state'); k.heard({'session_id': 's1', 'context_window': {'context_window_size': 200000}}); self.assertEqual(k.agents()[0]['context'], {'used': 65100, 'size': 200000, 'percent': 33, 'sure': False}); k.heard({'session_id': 's1', 'context_window': {'context_window_size': 1000000}}); self.assertEqual(k.agents()[0]['context']['percent'], 16)
        self.h.write({'type': 'system', 'subtype': 'local_command', 'content': '<local-command-stdout> \x1b[1mContext usage\x1b[22m\n\x1b[38;5;244m⛁ \x1b[39m 65.1k/400k tokens (16%)</local-command-stdout>'}, you('<local-command-stdout>Set model to `Sonnet 5.6` for this session only</local-command-stdout>', origin=None)); a = self.agent(); self.assertEqual((a['model'], a['context']['size']), ('Sonnet 5.6', None))
        for text, want in (('claude-opus-5-6', 'Opus 5.6'), ('claude-sonnet-5', 'Sonnet 5'), ('claude-opus-4-20250514', 'Opus 4'), ('claude-opus-5-6[1m]', 'Opus 5.6'), ('<synthetic>', None), (None, None)): self.assertEqual(results.name_of(text), want)

if __name__ == '__main__': unittest.main()
