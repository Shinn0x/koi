import json, os, sys, time, unittest
from unittest import mock
from unittest.mock import patch
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests.fixtures import Home, bot, made, note, result, stamp, tool, you

class Reader(unittest.TestCase):
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close)
    def agent(self, **info):
        s = koi.Session(self.h.session(**info), self.h.home); s.refresh(); return s.agent()
    def log(self): return [(l['k'], l['t']) for l in self.agent()['log']]

    def test_state_words(self):
        for word, state in (('busy', 'work'), ('waiting', 'need'), ('idle', 'rest'), ('shell', 'rest')):
            with self.subTest(word): self.assertEqual(self.agent(status=word)['state'], state)

    def test_finished_while_a_command_still_runs(self):
        """Claude Code calls this "shell". Koi didn't know the word and said "Starting"."""
        self.assertTrue(self.agent(status='shell')['background']); self.assertFalse(self.agent(status='idle')['background'])

    def test_a_word_koi_does_not_know_is_never_called_starting(self):
        for word in ('brand-new-word', None): self.assertEqual(self.agent(status=word)['state'], 'rest')
        self.h.write(you('Fix it')); self.assertEqual(self.agent(status='brand-new-word')['state'], 'work')
        self.h.write(bot('Done.', stop='end_turn')); self.assertEqual(self.agent(status='brand-new-word')['state'], 'rest')

    def test_what_it_was_asked_first(self):
        self.assertIsNone(self.agent()['asked']); self.h.write(you('<command-name>/model</command-name>')); self.h.write(you('Build a shop')); self.h.write(bot('Done.')); self.h.write(you('Now a menu')); self.assertEqual(self.agent()['asked'], 'Build a shop')
        with mock.patch.object(koi, 'TAIL', 300): self.h.write(bot('x' * 2000)); self.assertEqual(self.agent()['asked'], 'Build a shop', 'also when only the end is read')

    def test_a_long_answer_is_not_cut_in_the_middle_of_a_table(self):
        row = '| a | b |\n'; self.h.write(bot(row * 900)); self.assertEqual(self.log()[-1][1], (row * 900).strip())
        self.h.write(bot(row * 5000)); t = self.log()[-1][1]; self.assertLess(len(t), 24200); self.assertTrue(t.endswith('This answer is longer. Its terminal shows all of it.')); self.assertIn('| a | b |\n\n', t)

    def test_when_it_last_did_something(self):
        """A working agent shows that it gets on. What its command answers is not a step, and what a helper of it does is."""
        self.assertIsNone(self.agent()['step']); ago = lambda: round((time.time() * 1000 - self.agent()['step']) / 1000)
        self.h.write({**you('Fix it'), 'timestamp': stamp(900)}); self.assertEqual(ago(), 900)
        self.h.write({**tool('Bash', command='ls'), 'timestamp': stamp(600)}, {**result({}), 'timestamp': stamp(300)}); self.assertEqual(ago(), 600)
        self.h.write({**bot('x'), 'timestamp': 'nonsense'}); self.assertEqual(ago(), 600)
        self.h.meta('a1'); self.h.write({**tool('Read', file_path='/x'), 'timestamp': stamp(60)}, sub='a1'); self.assertEqual(ago(), 60)

    def test_basic_fields(self):
        self.h.write(you('Fix the menu')); a = self.agent()
        self.assertEqual((a['name'], a['folder'], a['doing']), ('demo', str(self.h.work), 'Fix the menu'))
        self.assertRegex(a['id'], rf'^{os.getpid()}-\d+$'); self.assertIsInstance(a['since'], int)

    def test_name_falls_back_to_the_folder(self): self.assertEqual(self.agent(name=None)['name'], 'work')

    def test_agents_of_a_test_stay_out_of_sight(self):
        """The tests have a Koi of their own, but Claude Code keeps one list of sessions. A test writes its folders down, and your Koi leaves them out as long as the test runs."""
        lab = self.h.work / 'lab'; (lab / 'deep').mkdir(parents=True); i = self.h.session(cwd=str(lab / 'deep')); apart = Path(self.h.tmp.name) / 'mine' / 'apart'; apart.mkdir(parents=True); k = koi.Koi(self.h.home, apart.parent); names = lambda: [s['pid'] for s in k.scan().values()]
        self.assertEqual(names(), [i['pid']]); note = apart / str(os.getpid()); note.write_text(f'{lab}\n'); self.assertEqual(names(), []); self.assertEqual(k.agents(), [])
        note.write_text(f'{lab}x\n\n'); self.assertEqual(names(), [i['pid']])
        gone = apart / '4194399'; gone.write_text(f'{lab}\n'); self.assertEqual(names(), [i['pid']], 'the test ended, or its computer restarted')
        (apart / 'odd').write_text('/'); note.write_bytes(b'\xff\xfe'); self.assertEqual(names(), [i['pid']])

    def test_dead_pid_is_ignored(self):
        self.h.session(pid=4194399); live = self.h.session(); self.assertEqual([v['pid'] for v in koi.scan(self.h.home).values()], [live['pid']])

    def test_broken_session_file_is_skipped(self):
        (self.h.home / 'sessions' / '12.json').write_text('{"pid": 1'); (self.h.home / 'sessions' / '13.json').write_text('[]'); self.assertEqual(koi.scan(self.h.home), {})

    def test_half_line_is_kept_for_later(self):
        whole = json.dumps(you('Second message with é')).encode(); p = self.h.write(you('First')); t = koi.Tail(p); self.assertEqual(len(t.read()), 1)
        with open(p, 'ab') as f: f.write(whole[:60])
        self.assertEqual(t.read(), [])
        with open(p, 'ab') as f: f.write(whole[60:] + b'\n')
        self.assertEqual([r['message']['content'] for r in t.read()], ['Second message with é'])

    def test_bad_line_does_not_stop_the_rest(self):
        p = self.h.write(raw='not json\n'); self.h.write(you('Still here')); self.assertEqual(len(koi.Tail(p).read()), 1)

    def test_big_file_reads_only_the_end(self):
        p = self.h.write(you('oldest')); line = json.dumps(you('x' * 1000)) + '\n'
        with open(p, 'a') as f: f.write(line * 5000)
        self.h.write(you('newest')); rows = koi.Tail(p).read(); self.assertEqual(rows[-1]['message']['content'], 'newest'); self.assertLess(len(rows) * len(line), 4.1 * 1024 * 1024); self.assertGreater(len(rows), 3000)

    def test_replaced_file_starts_again(self):
        p = self.h.write(you('one'), you('two')); t = koi.Tail(p); t.read(); p.write_text(json.dumps(you('new')) + '\n'); self.assertEqual([r['message']['content'] for r in t.read()], ['new'])

    def test_lines(self):
        self.h.write(you('Hello'), tool('Read', file_path='/x/a.py'), tool('Edit', file_path='/x/a.py'), tool('Write', file_path='/x/a.md'), tool('Bash', command='npm test', description='Run the tests'), tool('Bash', command='ls'), tool('Agent', description='Check links', prompt='p'), tool('Grep', pattern='x'), tool('mcp__thing__do_it'), bot('All done.'))
        self.assertTrue(all(abs(l['at'] - time.time() * 1000) < 6e4 for l in self.agent()['log']), 'each line has its time'); self.assertEqual(self.log(), [('you', 'Hello'), ('step', 'Read a.py'), ('step', 'Edited a.py'), ('step', 'Wrote a.md'), ('step', 'Run the tests'), ('step', 'Ran a command'), ('step', 'Started Check links'), ('step', 'Searched the project'), ('step', 'Used do it'), ('bot', 'All done.')])

    def test_hidden_messages_are_skipped(self):
        self.h.write(you('Real'), you('secret note', isMeta=True), you('<task-notification>x', origin={'kind': 'task-notification'}), result({'ok': 1}), you('<command-name>/clear</command-name>'), {'type': 'system', 'content': 'x'}, {'type': 'user', 'message': None})
        self.assertEqual(self.log(), [('you', 'Real')])

    def test_message_sent_while_busy_is_shown(self):
        self.h.write({'type': 'attachment', 'uuid': 'q1', 'attachment': {'type': 'queued_command', 'prompt': 'Also fix the footer', 'origin': {'kind': 'human'}}}, {'type': 'attachment', 'uuid': 'q2', 'attachment': {'type': 'queued_command', 'prompt': '<task-notification>', 'origin': {'kind': 'task-notification'}}}); self.assertEqual(self.log(), [('you', 'Also fix the footer')])

    def test_repeated_tool_use_counts_once(self):
        self.h.write(tool('Read', 't7', file_path='/x/a.py'), tool('Read', 't7', file_path='/x/a.py')); self.assertEqual(len(self.log()), 1)

    def test_log_keeps_the_last_60(self):
        self.h.write(*[you(f'm{i}') for i in range(80)]); log = self.log(); self.assertEqual((len(log), log[-1][1]), (60, 'm79'))

    def test_new_lines_arrive_on_refresh(self):
        s = koi.Session(self.h.session(), self.h.home); s.refresh(); self.h.write(you('Later')); self.assertTrue(s.refresh()); self.assertFalse(s.refresh()); self.assertEqual(s.agent()['log'][-1]['t'], 'Later')

    def subs(self): return {s['name']: s for s in self.agent()['subs']}
    def test_working_sub_agent(self):
        self.h.write(tool('Agent', 'tool-aa', description='Check links', prompt='p', subagent_type='general-purpose')); self.h.meta('aa', description='Check links'); self.h.write(you('Check every link', origin=None), tool('Bash', command='x', description='Open the site'), sub='aa')
        s = self.subs()['Check links']; self.assertEqual((s['id'], s['state'], s['job'], s['canMsg'], s['stopped']), ('aa', 'work', 'Open the site', True, False)); self.assertEqual([l['k'] for l in s['log']], ['lead', 'step'])

    def test_finished_sub_agent(self):
        self.h.meta('aa', description='Quick', finished=True); self.h.write(you('Go', origin=None), bot('QUICK'), sub='aa'); s = self.subs()['Quick']; self.assertEqual((s['state'], s['canMsg']), ('rest', True))

    def test_finished_then_messaged_again_is_working(self):
        self.h.meta('aa', description='Quick', finished=True); self.h.write(you('Go', origin=None), bot('QUICK'), you('The coordinator sent a message while you were working:\nNow AGAIN.\n\nAddress this before', isMeta=True, origin={'kind': 'coordinator'}), sub='aa')
        s = self.subs()['Quick']; self.assertEqual((s['state'], s['log'][-1]['k'], s['log'][-1]['t']), ('work', 'you', 'Now AGAIN.'))

    def test_stopped_sub_agent(self):
        self.h.meta('bb', description='Slow'); self.h.write(you('Go', origin=None), tool('Bash', command='sleep 40'), sub='bb'); self.h.write(result({'message': 'Successfully stopped task: bb (Slow)', 'task_id': 'bb'})); s = self.subs()['Slow']; self.assertEqual((s['state'], s['stopped'], s['canMsg']), ('rest', True, False))

    def test_finished_explore_and_plan_cannot_be_messaged(self):
        for i, kind in enumerate(('Explore', 'Plan')):
            self.h.meta(f'e{i}', agentType=kind, description=kind); self.h.write(you('Go', origin=None), bot('Done'), sub=f'e{i}')
        self.assertEqual([s['canMsg'] for s in self.subs().values()], [False, False])

    def test_how_a_sub_agent_ended(self):
        for name, rows, notes, end, can in (('a', [bot('Fine')], [], 'done', True), ('b', [tool('Bash', command='x')], [note('b', 'failed')], 'failed', True), ('c', [tool('Bash', command='x')], [note('c', 'failed', busy=True)], 'failed', True),
                ('d', [tool('Bash', command='x')], [note('d', 'killed')], 'stopped', False), ('e', [bot('Fine')], [note('e', 'completed')], 'done', True), ('f', [bot('No such model', 'stop_sequence', isApiErrorMessage=True)], [], 'failed', True), ('g', [tool('Bash', command='x')], [note('g', 'surprise')], None, True)):
            with self.subTest(name): self.h.meta(name, description=name); self.h.write({**you('Go', origin=None), 'timestamp': stamp(5)}, *rows, sub=name); self.h.write(*notes); s = self.subs()[name]; self.assertEqual((s['end'], s['state'], s['stopped'], s['canMsg']), (end, 'rest' if end else 'work', end == 'stopped', can))
        self.assertEqual(self.log(), [])

    def test_a_failed_sub_agent_that_works_again_has_not_failed(self):
        self.h.meta('aa', description='Try'); self.h.write(note('aa', 'failed', ago=60)); self.h.write({**you('Go', origin=None), 'timestamp': stamp(90)}, sub='aa'); self.assertEqual(self.subs()['Try']['end'], 'failed')
        self.h.write(you('Again', origin={'kind': 'coordinator'}), sub='aa'); self.assertEqual((self.subs()['Try']['state'], self.subs()['Try']['end']), ('work', None))

    def test_failed_ones_stay_and_quiet_ones_say_so(self):
        for name, ago, notes in (('Broke', 9000, [note('Broke', 'failed', 8999)]), ('Quiet', 3700, []), ('Long gone', 4300, [])): self.h.meta(name, description=name); p = self.h.write({**you('Go', origin=None), 'timestamp': stamp(ago)}, sub=name); os.utime(p, (time.time() - ago,) * 2); self.h.write(*notes)
        self.assertEqual({n: (s['end'], s['quiet']) for n, s in self.subs().items()}, {'Broke': ('failed', False), 'Quiet': ('stopped', True)})

    def test_a_delivered_report_is_the_end_and_its_text_is_shown(self):
        """The note in the main conversation can be too far back to be read, so the sub-agent's own file has to be enough."""
        hand = lambda i: tool('SubagentHandback', i, message='All 12 prices are right.'); fail = result('Error: no caller', 'h2'); fail['message']['content'][0]['is_error'] = True
        for name, rows, end in (('Handed', [hand('h1'), result({'success': True}, 'h1')], 'done'), ('Handing', [hand('h3')], None), ('Refused', [hand('h2'), fail], None), ('Goes on', [hand('h4'), result({'success': True}, 'h4'), tool('Bash', command='ls')], None)):
            with self.subTest(name): self.h.meta(name, description=name); self.h.write(you('Go', origin=None), *rows, sub=name); self.assertEqual(self.subs()[name]['end'], end)
        self.assertEqual([(l['k'], l['t']) for l in self.subs()['Handed']['log']], [('lead', 'Go'), ('bot', 'All 12 prices are right.')])

    def test_order_is_what_needs_you_first(self):
        self.h.meta('a', description='Done'); self.h.write(you('Go', origin=None), bot('x'), sub='a'); self.h.meta('b', description='Broke'); self.h.write(you('Go', origin=None), sub='b'); self.h.write(note('b', 'failed')); self.h.meta('c', description='Busy'); self.h.write(you('Go', origin=None), sub='c'); self.assertEqual([s['name'] for s in self.agent()['subs']], ['Busy', 'Broke', 'Done'])

    def test_every_line_keeps_its_number(self):
        self.h.write(*[you(f'line {i}') for i in range(70)]); s = koi.Session(self.h.session(), self.h.home); s.refresh(); old = {l['t']: l['n'] for l in s.agent()['log']}; self.assertEqual((len(old), len(set(old.values()))), (60, 60))
        self.h.write(bot('more')); s.refresh(); new = {l['t']: l['n'] for l in s.agent()['log']}; self.assertEqual({t: new[t] for t in new if t in old}, {t: old[t] for t in old if t in new}); self.assertNotIn(new['more'], old.values())
        with patch.object(koi, 'TAIL', 6000): again = koi.Session(self.h.session(), self.h.home); again.refresh(); late = {l['t']: l['n'] for l in again.agent()['log']}  # the helper starts again and reads only the end
        self.assertLess(len(late), 60); self.assertEqual(late, {t: new[t] for t in late})

    def test_old_finished_sub_agents_leave(self):
        self.h.meta('aa', description='Old'); p = self.h.write(you('Go', origin=None), bot('Done'), sub='aa'); os.utime(p, (time.time() - 700,) * 2); self.assertEqual(self.agent()['subs'], [])

    def test_at_most_24_sub_agents_working_first(self):
        for i in range(30): self.h.meta(f'f{i}', description=f'Done {i}'); self.h.write(you('Go', origin=None), bot('Done'), sub=f'f{i}')
        self.h.meta('w1', description='Busy'); self.h.write(you('Go', origin=None), sub='w1'); subs = self.agent()['subs']; self.assertEqual((len(subs), subs[0]['name']), (24, 'Busy'))

    def test_interrupted(self):
        self.h.write(you('Go'), you([{'type': 'text', 'text': '[Request interrupted by user]'}], origin=None)); self.assertEqual(self.log(), [('you', 'Go'), ('step', 'You stopped this task')])
        self.h.meta('cc', description='Cut'); self.h.write(you('Go', origin=None), tool('Bash', command='x'), you([{'type': 'text', 'text': '[Request interrupted by user for tool use]'}], origin=None), sub='cc'); s = self.subs()['Cut']; self.assertEqual((s['state'], s['stopped'], s['canMsg']), ('rest', True, False))

    def test_steps_count_every_tool_once(self):
        self.h.write(*[tool('Read', f'c{i % 70}', file_path='/x/a.py') for i in range(90)]); self.assertEqual(self.agent()['steps'], 70)

class Answers(unittest.TestCase):
    def test_answered_questions_are_shown(self):
        s = koi.Story(); s.feed(tool('AskUserQuestion', 't9', questions=[{'question': 'Where?'}, {'question': 'What?'}])); s.feed(result({'questions': [{'question': 'Where?'}], 'answers': {'Where?': 'Here', 'What?': 'A page'}}, 't9')); self.assertEqual([{k: v for k, v in l.items() if k not in ('n', 'at')} for l in s.log], [{'k': 'step', 't': 'Asked you 2 questions'}, {'k': 'answer', 't': 'Where?\nHere\n\nWhat?\nA page', 'qa': [['Where?', 'Here'], ['What?', 'A page']]}]); self.assertEqual(s.latest(), 'Asked you 2 questions')
        s = koi.Story(); s.feed(result({'questions': [], 'answers': 'odd'})); s.feed(result({'answers': {}})); self.assertEqual(s.log, [])

if __name__ == '__main__': unittest.main()
