import datetime, json, os, sys, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, limit, screen
from tests.fixtures import Home, bot, tool, you
from tests.test_control import FAKE
from tests.test_talk import Table
clock = lambda hours: (t := datetime.datetime.now() + datetime.timedelta(hours=hours), t.strftime('%I:%M%p').lstrip('0').lower())[1]
error = lambda text, **more: bot(text, 'stop_sequence', isApiErrorMessage=True, **more)
SESSION, WEEK = "You've hit your session limit · resets 3:45pm", "You've hit your weekly limit · resets Mon 12:00am"
RULE = '─' * 60
def shown(*under, above='', draft=''): return f'Claude Code\n\n{above}\n{RULE}\n❯\u00a0{draft}\n{RULE}\n  ⏸ manual mode on\n' + ''.join(f'  {u}\n' for u in under)
WAIT = ('Usage limit reached · limit resets 3:45pm', 'Continuing automatically at 3:45pm · esc to cancel')


class Reading(unittest.TestCase):
    def test_which_limit(self):
        for text, want in ((SESSION, ('session', '3:45pm')), (WEEK, ('weekly', 'Mon 12:00am')), ("You've hit your Opus limit · resets 9pm", ('Opus', '9pm')), ('You’ve hit your Sonnet limit', ('Sonnet', '')), ("You've hit your session limit · resets 3:45pm (Asia/Yangon)\n/upgrade to keep going", ('session', '3:45pm (Asia/Yangon)'))): h = limit.hit(error(text)); self.assertEqual((h['name'], h['resets']), want)
    def test_other_errors_are_none(self):
        for r in (error('API Error: Server is temporarily limiting requests (not your usage limit)'), error('API Error: 529 Overloaded'), bot(SESSION), error('Credit balance is too low'), {'type': 'assistant', 'isApiErrorMessage': True, 'message': {'content': 5}}): self.assertIsNone(limit.hit(r))
    def test_the_screen(self):
        for text, want in ((shown(*WAIT), 'waits'), (shown(WAIT[0] + ' · clau.de/help', WAIT[1] + ' · /usage-credits to continue now'), 'waits'), (shown(WAIT[0], 'Continuing shortly · esc to cancel'), 'soon'), (shown('Your usage limit has reset', 'Press Enter to continue'), 'stale'), (shown('Automatic continue cancelled'), 'cancelled'), (shown('Automatic continue stopped after repeated usage-limit hits'), 'stopped'),
                           (shown('Usage limit reached · wrapping up · limit resets 3:45pm · clau.de/wrap-up'), None), (shown(WAIT[0]), None), (shown(), None), ('', None), ('something new', None), (shown(draft=WAIT[1]), None)):
            with self.subTest(want=want, text=text[-90:]): self.assertEqual(limit.look(text, False), want); self.assertEqual(limit.look(text, True), want)
    def test_above_the_box_only_after_an_error(self):
        above = f"● {SESSION}\n\n  {WAIT[0]}\n  {WAIT[1]}\n"; self.assertEqual(limit.look(shown(above=above), True), 'waits'); self.assertIsNone(limit.look(shown(above=above), False))
        self.assertIsNone(limit.look(shown(above=f'● The docs say:\n  {WAIT[1]}\n\n● {SESSION}\n'), True))  # an agent wrote that before it hit the limit
    def test_the_menu(self):
        rows = ['  1. Upgrade', '❯ 2. Something', '  3. Wait here, then continue automatically at 3:45pm', "  4. Don't continue automatically"]; self.assertEqual(limit.menu('\n'.join(rows)), {'here': 1, 'want': 2}); self.assertEqual(limit.menu('\n'.join(rows[:2] + rows[3:])), {'here': 1, 'want': None}); self.assertEqual(limit.menu("  Upgrade\n❯ Wait here, then continue automatically\n  Don't continue automatically"), {'here': 1, 'want': 1}); self.assertIsNone(limit.menu(shown())); self.assertIsNone(limit.menu(shown(above='Wait here, then continue automatically')))
    def test_when(self):
        d = datetime.datetime; base = d(2027, 1, 1, 14, 0).timestamp()  # a Friday
        for text, want in (('3:45pm', d(2027, 1, 1, 15, 45)), ('9am', d(2027, 1, 2, 9)), ('12:00am', d(2027, 1, 2)), ('12:30pm', d(2027, 1, 2, 12, 30)), ('Mon 12:00am', d(2027, 1, 4)), ('Fri 9:00am', d(2027, 1, 8, 9)), ('Jan 7, 9am', d(2027, 1, 7, 9)), ('Jan 7 at 9:30am', d(2027, 1, 7, 9, 30)), ('Dec 31, 1pm', d(2027, 12, 31, 13)), ('15:45', d(2027, 1, 1, 15, 45))): self.assertEqual(limit.when(text, base), want.timestamp(), text)
        self.assertEqual(limit.when('3:45pm (UTC)', d(2027, 1, 1, 14, tzinfo=datetime.timezone.utc).timestamp()), d(2027, 1, 1, 15, 45, tzinfo=datetime.timezone.utc).timestamp())
        for text in ('', 'soon', '27:99pm', '13pm', 'Feb 31, 9am', '3:45pm (Nowhere/Else)', '99:99'): self.assertIsNone(limit.when(text, base), text)


class Chat(unittest.TestCase):
    def story(self, *rows): s = koi.Story(); [s.feed(r) for r in rows]; return s
    def lines(self, s): return [(l['k'], l['t']) for l in s.log]
    def test_a_limit_is_one_quiet_line(self): s = self.story(you('Go'), error(WEEK)); self.assertEqual(self.lines(s), [('you', 'Go'), ('step', 'The weekly limit was reached')]); self.assertEqual(s.limit['name'], 'weekly')
    def test_it_went_on(self): s = self.story(you('Go'), error(SESSION), tool('Bash', command='ls')); self.assertEqual([t for _, t in self.lines(s)][:3], ['Go', 'The session limit was reached', 'It went on after the limit']); self.assertIsNone(s.limit)
    def test_your_own_message_after_it(self): s = self.story(you('Go'), error(SESSION), you('Again'), bot('ok')); self.assertEqual([t for _, t in self.lines(s)], ['Go', 'The session limit was reached', 'Again', 'ok'])
    def test_a_long_message_of_yours_ends_it_too(self): long = '\n'.join(f'line {n}' for n in range(9)); self.assertIsNone(self.story(you('Go'), error(SESSION), you(f'\n\n<pasted_content id="4f7f">\n{long}\n</pasted_content id="4f7f">\n')).limit)
    def test_the_menu_koi_opens_is_not_in_the_chat(self):
        tags = '<command-name>/rate-limit-options</command-name>\n<command-message>rate-limit-options</command-message>\n<command-args></command-args>'
        for row in (you(tags), {'type': 'system', 'subtype': 'local_command', 'uuid': 'u-menu', 'content': tags}): s = self.story(you('Go'), error(SESSION), row); self.assertEqual([t for _, t in self.lines(s)], ['Go', 'The session limit was reached']); self.assertTrue(s.limit)
    def test_its_own_commands_change_nothing(self): self.assertTrue(self.story(you('Go'), error(SESSION), you('<command-name>/rate-limit-options</command-name>'), you('[Request interrupted by user]')).limit)


class Asleep(Table):
    """Koi with the stand-in for Claude Code. No real limit was ever reached for this."""
    def limit(self, name='session', hours=2, **more):
        at = clock(hours) if hours <= 24 else (datetime.datetime.now() + datetime.timedelta(hours=hours)).strftime('%a %I:%M%p'); (self.h.home / 'limit.json').write_text(json.dumps({'text': f"You've hit your {name} limit · resets {at}", 'at': at, **more}))
    def nap(self, i): return self.until(lambda: (a := self.get(i)) and a['asleep'] and a, 8)
    def hit(self, name='session', hours=2, **more): self.limit(name, hours, **more); i = self.k.start(self.h.work, 'hit it'); a = self.nap(i); return i, a
    def reset(self): (self.h.home / 'reset').touch()

    def test_asleep_until(self):
        i, a = self.hit(); s = a['asleep']; self.assertEqual((a['state'], a['ask'], s['name'], s['wakes'], s['why']), ('rest', None, 'session', True, None)); self.assertLess(abs(s['until'] / 1000 - time.time() - 7200), 90)
        self.reset(); self.until(lambda: any(l['t'] == 'back at work' for l in self.get(i)['log'])); a = self.get(i); self.assertIsNone(a['asleep']); self.assertEqual(self.said(i), ['hit it']); self.assertNotIn(b'continue', self.keys())
    def test_whatever_its_status_says(self):
        for status in ('busy', 'waiting'):
            with self.subTest(status): self.setUp(); i, a = self.hit(status=status); self.assertEqual((a['state'], a['asks'], a['asleep']['wakes']), ('rest', [], True)); self.k.tmux.run('kill-server')
    def test_the_ring_alone_never_sleeps(self): i = self.start('work', 'work'); self.k.usage.take({'session': 'x', 'ms': 1, 'five_hour': [100, time.time() + 900]}); a = self.get(i); self.assertEqual((a['state'], a['asleep']), ('work', None))
    def test_wrapping_up_is_still_work(self): self.limit(how='wrap'); i = self.k.start(self.h.work, 'hit it'); a = self.in_state(i, 'work'); self.assertIsNone(a['asleep'])
    def test_the_exact_time_of_the_status_line_wins(self): self.k.usage.take({'session': 'x', 'ms': 1, 'five_hour': [100, (t := int(time.time()) + 7203)]}); _, a = self.hit(); self.assertEqual(a['asleep']['until'], t * 1000)
    def test_a_weekly_limit_waits_for_you(self):
        i, a = self.hit('weekly', 100, how='menu'); self.assertEqual((a['state'], a['asks'], a['asleep']['wakes'], a['asleep']['why']), ('rest', [], False, 'far')); self.assertEqual(self.keys(), b''); self.k.wake_up(i); a = self.get(i); self.assertTrue(a['asleep']['wakes']); self.assertEqual(self.said(i), ['hit it']); self.reset(); self.until(lambda: any(l['t'] == 'back at work' for l in self.get(i)['log']))
    def test_automatic_continue_off(self):
        i, a = self.hit(how='none'); self.assertEqual((a['state'], a['asleep']['wakes'], a['asleep']['why']), ('rest', False, None)); [self.k.pump() for _ in range(3)]; time.sleep(.5); self.assertEqual(self.keys(), b''); self.k.wake_up(i); self.assertTrue(self.get(i)['asleep']['wakes'])
    def test_the_row_can_be_anywhere_or_missing(self):
        i, _ = self.hit(how='menu', rows=['Wait here, then continue automatically', 'b', 'c']); self.k.wake_up(i); self.assertTrue(self.get(i)['asleep']['wakes']); self.k.stay_asleep(i); self.assertEqual(self.get(i)['asleep']['why'], 'you')
        self.limit(how='menu', rows=['Upgrade', "Don't continue automatically"]); self.assertIn('doesn’t offer', self.refused(409, self.k.wake_up, i)); self.assertEqual(self.prompt(i), ''); self.assertFalse(self.nap(i)['asleep']['wakes']); self.assertNotIn(b'\r\r', self.keys())
    def test_dont_continue(self):
        i, _ = self.hit(); self.k.send(i, 'later'); self.k.stay_asleep(i); self.assertEqual(self.keys().count(b'\x1b'), 1); a = self.get(i); self.assertEqual((a['asleep']['wakes'], a['asleep']['why'], a['held']['why']), (False, 'you', 'limit')); self.reset(); [self.k.pump() or time.sleep(.1) for _ in range(8)]; self.assertEqual(self.said(i), ['hit it']); self.refused(409, self.k.stay_asleep, i); self.assertEqual(self.keys().count(b'\x1b'), 1)
        self.k.queue_go(i); self.pump(lambda: self.said(i) == ['hit it', 'later'])
    def test_a_draft_in_its_terminal_keeps_the_wait(self): i, _ = self.hit(); self.k.tmux.paste(i, 'mine'); self.until(lambda: self.prompt(i)); before = self.keys(); self.refused(409, self.k.stay_asleep, i); self.assertEqual(self.keys(), before); self.assertTrue(self.get(i)['asleep'])
    def test_messages_wait_and_go_once(self):
        i, _ = self.hit(); self.assertTrue(self.k.send(i, 'one')['queued']); self.assertTrue(self.k.send(i, 'two')['queued']); before = self.keys(); self.assertEqual(self.get(i)['held']['why'], 'asleep')
        for call in ((self.k.send, i, 'now', (), True), (self.k.type, i, 'x'), (self.k.add_sub, i, 'x', None), (self.k.set_mode, i, 'plan'), (self.k.set_model, i, 'Opus 5.6'), (self.k.restarts.restart, i), (self.k.interrupt, i), (self.k.queue_go, i)): self.assertIn('asleep', self.refused(409, *call))
        [self.k.pump() for _ in range(5)]; self.assertEqual(self.keys(), before); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); a = self.get(i); self.assertTrue(a['asleep']['wakes']); self.assertEqual([m['text'] for m in a['queue']], ['one', 'two'])
        self.reset(); self.pump(lambda: self.said(i) == ['hit it', 'one', 'two']); [self.k.pump() or time.sleep(.1) for _ in range(8)]; self.assertEqual(self.said(i), ['hit it', 'one', 'two']); self.assertEqual(self.queue(i), [])
    def test_a_look_while_the_screen_is_drawn_again(self):
        """Half a screen says nothing about sleeping. Koi looks again before it types."""
        i, _ = self.hit(); before, real, half = self.keys(), self.k.tmux.look, ['', '']
        with mock.patch.object(self.k.tmux, 'look', lambda *a, **k: half.pop() if half else real(*a, **k)): self.assertIn('asleep', self.refused(409, self.k.type, i, 'x'))
        self.assertEqual(self.keys(), before)
    def test_messages_at_a_weekly_limit(self):
        i, _ = self.hit('weekly', 100, how='menu'); self.assertTrue(self.k.send(i, 'one')['queued']); self.assertEqual(self.get(i)['held']['why'], 'limit'); [self.k.pump() or time.sleep(.1) for _ in range(4)]; self.assertEqual(self.keys(), b''); self.k.wake_up(i); self.assertEqual(self.get(i)['held']['why'], 'asleep'); self.reset(); self.pump(lambda: self.said(i) == ['hit it', 'one'])
        i, _ = self.hit('Opus', 30, how='menu'); (self.h.home / 'reset').unlink(); self.k.send(i, 'try now'); self.k.queue_go(i); self.pump(lambda: self.said(i) == ['hit it', 'try now'])  # your own choice, with another model for example
    def test_the_computer_slept(self):
        (self.h.home / 'slept').touch(); i, _ = self.hit(); self.k.send(i, 'later'); self.reset(); a = self.in_state(i, 'need'); self.assertEqual((a['ask']['kind'], a['held']['why'], a['asleep']), ('limit', 'stale', None)); before = self.keys(); time.sleep(.5); self.k.pump(); self.assertEqual(self.keys(), before); self.k.go_on(i); self.assertEqual(self.keys(), before + b'\r'); self.pump(lambda: self.said(i) == ['hit it', 'later']); self.refused(409, self.k.go_on, i)
    def test_a_permission_after_waking(self): (self.h.home / 'then-ask').touch(); i, _ = self.hit(); self.k.send(i, 'later'); self.reset(); a = self.in_state(i, 'need'); self.assertEqual((a['ask']['kind'], a['held']['why'], a['asleep']), ('terminal', 'terminal', None)); self.k.pump(); self.assertEqual(self.said(i), ['hit it'])
    def test_five_at_once(self):
        self.limit(); ids = [self.k.start(self.h.work, 'hit it') for _ in range(5)]; self.until(lambda: sum(bool(a['asleep'] and a['asleep']['wakes']) for a in self.k.agents()) == 5, 15); [self.k.send(i, 'more') for i in ids]; self.reset(); self.until(lambda: (self.k.pump(), all(a['asleep'] is None and self.said(a['id']) == ['hit it', 'more'] for a in self.k.agents()))[1], 20)
    def test_the_same_message_twice_waits_once(self):
        i, a = self.hit(); r = [self.k.send(i, 'Then the menu', id='0123456789abcdef') for _ in range(2)]; self.assertEqual([x['queued'] for x in r], [True, True]); self.assertEqual(r[0]['n'], r[1]['n']); self.assertEqual([q['text'] for q in self.get(i)['queue']], ['Then the menu']); self.reset()
        self.pump(lambda: not self.get(i)['queue'] and any(l['k'] == 'you' and l['t'] == 'Then the menu' for l in self.get(i)['log'])); self.assertEqual(sum(l['k'] == 'you' and l['t'] == 'Then the menu' for l in self.get(i)['log']), 1); self.assertEqual(self.get(i)['sending'], [])
    def test_one_started_elsewhere(self): self.h.write(you('Go'), error(SESSION, timestamp='2026-12-01T00:00:00.000Z')); self.h.session(status='idle'); self.assertIsNone(self.k.agents()[0]['asleep']); self.h.write(you('Go'), error(f"You've hit your session limit · resets {clock(2)}")); a = self.k.agents()[0]; self.assertEqual((a['managed'], a['asleep'] and a['asleep']['wakes']), (False, False)) if a['asleep'] else self.until(lambda: self.k.agents()[0]['asleep'])
    def test_after_the_reset_without_a_wait_it_just_rests(self):
        i, _ = self.hit(how='none')
        with mock.patch.object(limit, 'clock', lambda: time.time() + 9000): a = self.get(i); self.assertEqual((a['state'], a['asleep']), ('rest', None)); self.assertFalse(self.k.send(i, 'go')['queued'])

if __name__ == '__main__': unittest.main()
