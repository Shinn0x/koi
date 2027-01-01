import json, os, stat, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, screen, talk
from tests import test_control
from tests.test_control import FAKE
PNG = b'\x89PNG\r\n\x1a\n' + b'0' * 50

class Table(unittest.TestCase):
    setUp, until, get, in_state, start, said, refused, payload = (getattr(test_control.Control, n) for n in ('setUp', 'until', 'get', 'in_state', 'start', 'said', 'refused', 'payload'))
    def pump(self, done, seconds=8): return self.until(lambda: (self.k.pump(), done())[1], seconds)
    def queue(self, i): return [(m['n'], m['text']) for m in self.get(i)['queue']]
    def keys(self): return next(self.h.home.glob('keys-*')).read_bytes()
    def prompt(self, i): return screen.prompt(self.k.tmux.look(i))
    def file(self, i): (self.dir / 'talk').mkdir(exist_ok=True); return self.dir / 'talk' / f'{i}.json'


class Waiting(Table):
    def test_messages_wait_while_it_works_and_go_in_order(self):
        i = self.start('nap', 'work'); self.assertEqual(self.k.send(i, 'one'), {'queued': True, 'n': 1}); self.assertEqual(self.k.send(i, 'two')['n'], 2); self.assertEqual(self.k.send(i, 'three')['n'], 3); self.assertEqual(self.queue(i), [(1, 'one'), (2, 'two'), (3, 'three')]); self.assertEqual(self.said(i), ['nap']); self.assertIsNone(self.get(i)['held'])
        self.pump(lambda: len(self.said(i)) == 4); self.assertEqual(self.said(i), ['nap', 'one', 'two', 'three']); self.assertEqual(self.queue(i), []); self.assertFalse(self.k.pump())
    def test_take_back_and_change(self):
        i = self.start('work', 'work'); [self.k.send(i, t) for t in ('one', 'two', 'three')]; self.k.queue_remove(i, 2); self.k.queue_edit(i, '3', 'three, but better'); self.assertEqual(self.queue(i), [(1, 'one'), (3, 'three, but better')]); self.refused(409, self.k.queue_remove, i, 2); self.refused(409, self.k.queue_edit, i, 9, 'x'); self.refused(400, self.k.queue_edit, i, 3, ' '); self.assertEqual(self.k.send(i, 'four')['n'], 4)
    def test_the_one_being_sent_stays_as_it_is(self): i = self.start('work', 'work'); self.k.send(i, 'one'); self.k.desk(i).items[0]['sending'] = True; self.assertIn('already', self.refused(409, self.k.queue_edit, i, 1, 'x')); self.refused(409, self.k.queue_remove, i, 1)
    def test_they_survive_a_restart_of_the_helper(self):
        i = self.start('nap', 'work'); self.k.send(i, 'one'); self.k.send(i, 'two'); self.assertEqual(stat.S_IMODE(self.file(i).stat().st_mode), 0o600); self.assertEqual(stat.S_IMODE((self.dir / 'talk').stat().st_mode), 0o700)
        self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(self.queue(i), [(1, 'one'), (2, 'two')]); self.k.start_pumping(); self.until(lambda: self.said(i) == ['nap', 'one', 'two'], 9)
    def test_a_restart_in_the_middle_of_sending_sends_once(self):
        i = self.start('nap', 'work'); self.k.send(i, 'nap'); self.k.send(i, 'two'); items = json.loads(self.file(i).read_text()); items['items'][0]['sending'] = True; self.file(i).write_text(json.dumps(items)); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(self.queue(i), [(2, 'two')])
        items['items'][0]['text'] = 'never arrived'; self.file(i).write_text(json.dumps(items)); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(self.queue(i), [(1, 'never arrived'), (2, 'two')])
    def test_a_broken_file_is_an_empty_list(self):
        i = self.start(); (self.dir / 'talk').mkdir()
        for bad in ('', '[]', '{"next": 1, "held": false, "items": [{"n": "x"}]}', '{"items": 5}'): self.file(i).write_text(bad); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.assertEqual(self.queue(i), [])
    def test_a_slow_agent_gets_it_once(self):
        i = self.start('nap', 'work'); self.k.send(i, 'please add one'); self.k.send(i, 'and two'); (self.h.home / 'freeze').write_text('4'); self.pump(lambda: 'and two' in self.said(i), 20); self.assertEqual(self.said(i), ['nap', 'please add one', 'and two']); self.assertEqual(self.queue(i), [])
    def test_text_that_shows_late_is_still_sent(self):
        i = self.start('nap', 'work'); self.k.send(i, 'one'); self.k.send(i, 'two'); (self.h.home / 'freeze-paste').write_text('3'); self.pump(lambda: 'two' in self.said(i), 20); self.assertEqual((self.said(i), self.queue(i)), (['nap', 'one', 'two'], [])); self.assertEqual(self.keys().count(b'one'), 1)
    def test_enter_that_got_lost_is_pressed_again(self):
        i = self.start('nap', 'work'); self.k.send(i, 'one'); key = self.k.tmux.key; lost = []
        def press(name, *keys): lost.append(1) if keys == ('Enter',) and len(lost) < 2 else key(name, *keys)
        with mock.patch.object(self.k.tmux, 'key', press): self.pump(lambda: 'one' in self.said(i), 20)
        self.assertEqual((self.said(i), self.queue(i), len(lost)), (['nap', 'one'], [], 2))
    def test_they_wait_for_the_conversation_to_go_on(self):
        i = self.start('work', 'work'); pid = self.k.add_picture(i, PNG)['id']; self.k.send(i, 'one', [pid]); self.k.send(i, 'two'); sid = self.get(i)['conversation']; self.k.tmux.kill(i); self.until(lambda: not self.get(i)); self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.k.clear_drawer(); self.assertTrue(self.file(i).exists())
        self.assertEqual([c['waiting'] for c in self.k.conversations()['conversations'] if c['id'] == sid], [2]); j = self.until(lambda: self.back(sid)); self.in_state(j, 'rest'); a = self.get(j); self.assertEqual(([(m['text'], m['pictures']) for m in a['queue']], a['held']['why']), ([('one', 1), ('two', 0)], 'before')); self.assertFalse(self.file(i).exists()); [self.k.pump() or time.sleep(.1) for _ in range(5)]; self.assertEqual(len(self.queue(j)), 2)
        self.k.queue_go(j); self.pump(lambda: 'two' in self.said(j), 12)
    def back(self, sid):
        try: return self.k.resume(sid)
        except koi.Refused: return None
    def test_old_ones_go_after_a_month(self): i = self.start('work', 'work'); self.k.send(i, 'one'); self.k.tmux.kill(i); self.until(lambda: not self.get(i)); os.utime(self.file(i), (time.time() - 32 * 86400,) * 2); self.k.clear_drawer(); self.assertFalse(self.file(i).exists())
    def test_control_signs_are_never_typed(self): i = self.start(); self.k.send(i, 'a\x1b[201~\rb\x00\x9b\tc\nd'); self.until(lambda: self.said(i)); self.assertEqual(self.said(i), ['a[201~\nb\tc\nd']); self.assertEqual(self.keys().count(b'\x1b[201~'), 1)
    def test_a_question_at_the_last_moment_gets_no_enter(self):
        i = self.start(); save = self.k.press; real = self.k.quiet; asked = []
        with mock.patch.object(self.k, 'press', lambda *a: (save(*a), asked.append(1))), mock.patch.object(self.k, 'quiet', lambda s: not asked and real(s)): self.refused(409, lambda: self.k.send(i, 'hello', id='page-message-aaaa'))
        self.assertNotIn(b'\r', self.keys()); self.assertEqual(self.k.desk(i).mail.find('page-message-aaaa')['at'], 0)
    def test_a_question_stops_them(self):
        i = self.start('nap', 'work'); self.k.send(i, 'ask me'); self.k.send(i, 'later'); self.pump(lambda: self.get(i)['asks']); [self.k.pump() or time.sleep(.1) for _ in range(5)]; a = self.get(i); self.assertEqual((self.queue(i), a['held']['why']), ([(2, 'later')], 'terminal')); self.assertNotIn('later', self.said(i))
        self.k.tmux.key(i, 'Escape'); self.pump(lambda: 'later' in self.said(i))
    def test_a_question_of_a_sub_agent_stops_them_too(self): i = self.start('nap', 'work'); self.k.send(i, 'later'); q = self.k.asked({**self.payload(i, command='x'), 'agent_id': 'a1'}); time.sleep(1); self.k.pump(); self.assertEqual(self.said(i), ['nap']); self.k.answer(i, q.id, True); self.pump(lambda: 'later' in self.said(i))
    def test_they_leave_with_the_agent(self): i = self.start('work', 'work'); self.k.send(i, 'one'); self.k.add_picture(i, PNG); self.k.stop(i); self.in_state(i, 'rest'); self.k.remove(i); self.assertEqual(list((self.dir / 'talk').iterdir()), [])
    def test_what_is_left_of_agents_that_are_gone_is_cleaned(self):
        i = self.start(); self.k.add_picture(i, PNG); (self.dir / 'talk/koi-00dead.json').write_text('{}'); (self.dir / 'talk/koi-00dead').mkdir(); (self.dir / 'talk/notes.txt').write_text('mine')
        with mock.patch.object(self.k.tmux, 'names', return_value=None): self.k.clear_drawer(); self.assertEqual(len(list((self.dir / 'talk').iterdir())), 4)  # tmux doesn't say, so nothing goes
        self.k.clear_drawer(); self.assertEqual({p.name for p in (self.dir / 'talk').iterdir()}, {i, 'notes.txt'})
    def test_without_tmux_or_messages_nothing_is_made(self):
        self.assertFalse((self.dir / 'talk').exists()); self.k.clear_drawer(); self.assertFalse((self.dir / 'talk').exists())
        with mock.patch.object(self.k.tmux, 'run', side_effect=FileNotFoundError): self.assertIsNone(self.k.tmux.names()); self.k.clear_drawer()
    def test_not_too_many(self): i = self.start('work', 'work'); [self.k.wait_for(i, 'x') for _ in range(50)]; self.refused(409, self.k.send, i, 'x')
    def test_an_agent_that_waits_only_for_its_sub_agents_takes_messages(self):
        i = self.start('hi'); sid = self.k.known[i][1].sid; info = next(iter(self.k.scan().values())); p = self.h.home / 'sessions' / f"{info['pid']}.json"; p.write_text(json.dumps({**info, 'status': 'busy'})); self.assertEqual(self.get(i)['state'], 'work'); self.assertEqual(self.k.send(i, 'now')['queued'], False); self.until(lambda: 'now' in self.said(i))


class Typing(Table):
    def test_a_draft_in_the_terminal_is_left_alone(self):
        i = self.start(); self.k.tmux.paste(i, 'mine, not ready'); self.until(lambda: self.prompt(i)); self.assertIn('unfinished', self.refused(409, self.k.send, i, 'hello')); self.assertEqual((self.prompt(i), self.said(i)), ('mine, not ready', [])); self.assertNotIn(b'\r', self.keys())
        self.k.wait_for(i, 'hello'); self.assertEqual(self.get(i)['held']['why'], 'draft'); self.assertEqual(self.k.interrupt(i), {'draft': 'mine, not ready'}); self.assertEqual(self.prompt(i), ''); self.assertNotIn(b'\x1b', self.keys().replace(b'\x1b[20', b'')); self.assertEqual(self.get(i)['held']['why'], 'paused'); self.k.queue_go(i); self.pump(lambda: self.said(i) == ['hello'])
    def test_nothing_is_typed_into_another_screen(self):
        i = self.start(); self.k.send(i, '/config'); self.until(lambda: self.prompt(i) is None); before = self.keys(); self.assertTrue(self.k.send(i, 'hello')['queued']); self.k.pump(); self.refused(409, self.k.set_mode, i, 'plan'); self.refused(409, self.k.set_model, i, 'Opus 5.6'); self.assertEqual(self.keys(), before)
    def test_an_unknown_screen_gets_nothing(self):
        i = self.start(); before = self.keys()
        with mock.patch.object(self.k.tmux, 'look', return_value='something new'): self.assertIn('terminal', self.refused(409, self.k.send, i, 'hello'))
        self.assertEqual(self.keys(), before)
    def test_a_message_that_was_left_behind_a_question_is_sent_later_once(self):
        i = self.start(); self.refused(409, self.k.send, i, 'flip it'); self.k.tmux.key(i, 'Escape'); self.in_state(i, 'rest'); self.until(lambda: self.prompt(i) == 'flip it'); self.k.send(i, 'flip it'); self.until(lambda: self.said(i) == ['flip it'])
    def test_a_long_message(self): i = self.start(); text = '\n'.join(f'line {n}' for n in range(40)); self.k.send(i, text); self.until(lambda: self.said(i) == [text])
    def test_an_exclamation_mark_never_starts_a_shell(self): i = self.start(); self.k.send(i, '!rm x'); self.until(lambda: self.said(i)); self.assertIn(b'\x1b[200~ !rm x', self.keys())


class Interrupt(Table):
    def test_stops_it_and_holds_what_waits(self):
        i = self.start('work', 'work'); self.k.send(i, 'next'); self.assertEqual(self.k.interrupt(i), {'draft': ''}); self.in_state(i, 'rest'); [self.k.pump() for _ in range(3)]; self.assertEqual((self.queue(i), self.get(i)['held']['why']), ([(1, 'next')], 'paused')); self.k.queue_go(i); self.pump(lambda: 'next' in self.said(i))
    def test_a_new_message_lets_them_go_on(self): i = self.start('work', 'work'); self.k.send(i, 'one'); self.k.interrupt(i); self.in_state(i, 'rest'); self.assertTrue(self.k.send(i, 'two')['queued']); self.pump(lambda: self.said(i)[-2:] == ['one', 'two'])
    def test_gives_back_what_it_had_not_read(self):
        i = self.start(); text = 'slow\n' + '\n'.join(f'line {n}' for n in range(30)); self.k.send(i, text); self.in_state(i, 'work'); self.assertEqual(self.k.interrupt(i), {'draft': text}); self.assertEqual(self.prompt(i), ''); self.k.send(i, 'hello'); self.until(lambda: self.said(i)[-1] == 'hello')
    def test_when_your_status_line_hides_the_hint(self): (self.h.home / 'no-hint').touch(); i = self.start('work', 'work'); self.k.interrupt(i); self.in_state(i, 'rest'); before = self.keys(); self.k.interrupt(i); self.assertEqual(self.keys(), before)
    def test_twice_is_harmless(self): i = self.start('work', 'work'); self.k.interrupt(i); before = self.keys(); self.in_state(i, 'rest'); self.k.interrupt(i); self.assertEqual(self.keys(), before)
    def test_one_that_starts_or_is_gone(self): self.refused(404, self.k.interrupt, 'koi-nope')


class ModeAndModel(Table):
    def test_a_mode(self):
        i = self.start(); self.assertEqual(self.get(i)['mode'], 'default')
        for mode in ('plan', 'auto', 'default', 'acceptEdits'): self.assertEqual(self.k.set_mode(i, mode), {'mode': mode}); self.assertEqual(self.get(i)['mode'], mode)
        for bad in ('bypassPermissions', 'dontAsk', None, 'x', ['plan']): self.refused(400, self.k.set_mode, i, bad)
    def test_while_it_works(self): i = self.start('work', 'work'); self.assertEqual(self.k.set_mode(i, 'plan'), {'mode': 'plan'}); self.assertEqual(self.get(i)['state'], 'work')
    def test_a_mode_it_does_not_have(self): (self.h.home / 'no-auto').touch(); i = self.start(); self.refused(409, self.k.set_mode, i, 'auto'); self.assertEqual(self.get(i)['mode'], 'default', 'it keeps the mode it had'); self.refused(409, self.k.choose_mode, i, 'auto'); self.assertIsNone(self.get(i)['modeNext']); self.assertLessEqual(self.keys().count(b"\x1b[Z"), 14)
    def test_a_choice_during_a_question_waits_for_your_answer(self):
        i = self.start(); self.get(i); self.k.send(i, 'ask'); self.until(lambda: self.get(i)['state'] == 'need'); before = self.keys(); self.assertEqual(self.k.choose_mode(i, 'auto'), {'mode': 'default', 'next': 'auto'}); self.assertEqual((self.get(i)['modeNext'], self.keys()), ('auto', before)); self.assertEqual(talk.Desk(self.k.drawer, i).want, 'auto', 'also after a restart of the helper')
        self.k.pump(); self.assertEqual(self.keys(), before); self.k.choose_mode(i, 'acceptEdits'); self.k.tmux.key(i, 'Escape'); self.until(lambda: self.get(i)['state'] == 'rest'); self.k.pump(); self.assertEqual([self.get(i)[k] for k in ('mode', 'modeNext')], ['acceptEdits', None])
    def test_you_can_take_a_waiting_choice_back(self): i = self.start(); self.get(i); self.k.send(i, 'ask'); self.until(lambda: self.get(i)['state'] == 'need'); self.k.choose_mode(i, 'auto'); self.assertEqual(self.k.choose_mode(i, 'default'), {'mode': 'default', 'next': None}); self.assertIsNone(self.get(i)['modeNext']); self.refused(400, self.k.choose_mode, i, 'bypassPermissions')
    def test_no_key_during_a_question(self): i = self.start('ask', 'need'); before = self.keys(); self.refused(409, self.k.set_mode, i, 'plan'); self.refused(409, self.k.set_model, i, 'Opus 5.6'); self.assertEqual(self.keys(), before)
    def test_models(self):
        i = self.start(); self.assertEqual(self.get(i)['state'], 'rest')
        for name in ('Opus 5.6', 'Haiku 5.5', 'Haiku 5.5', 'Sonnet 5.6'): self.assertEqual(self.k.set_model(i, name), {'model': name, 'effort': None if 'Haiku' in name else 'medium'}); self.assertEqual(self.prompt(i), '')
        self.assertEqual(self.get(i)['model'], 'Sonnet 5.6'); self.assertFalse((self.h.home / 'settings.json').exists()); self.refused(409, self.k.set_model, i, 'GPT'); self.assertEqual(self.prompt(i), '')
    def test_a_long_conversation_asks_once_more(self):
        (self.h.home / 'long').touch(); i = self.start()
        with self.assertRaises(koi.Refused) as e: self.k.set_model(i, 'Opus 5.6')
        self.assertTrue(e.exception.more['again']); self.assertIn('re-read', str(e.exception)); self.assertEqual(self.prompt(i), ''); self.assertIsNone(self.get(i)['model']); self.k.set_model(i, 'Opus 5.6', True); self.assertEqual(self.get(i)['model'], 'Opus 5.6')
    def test_effort_comes_with_the_model(self):
        """The same list sets both, for this conversation only."""
        i = self.start(); pick = lambda m: self.k.choose_model(i, m); self.assertEqual(pick('opus@max'), {'model': 'Opus 5.6', 'effort': 'max', 'next': None}); a = self.get(i); self.assertEqual((a['model'], a['effort']), ('Opus 5.6', 'max')); self.assertEqual(pick('opus@low')['effort'], 'low'); before = self.keys(); self.assertEqual(pick('opus@low')['effort'], 'low'); self.assertNotIn(b's', self.keys()[len(before):].replace(b'/model', b''))
        self.assertEqual(pick('claude-opus-5-5@high')['effort'], 'high'); self.assertEqual(pick('Opus 5.6@xhigh')['effort'], 'xhigh')  # Undo sends the name as you see it
        for m in ('haiku@high', 'claude-opus-5-5@max', 'opus@huge', 'opus@'): self.refused(409, pick, m) if m != 'opus@' else pick(m)
        self.assertEqual(self.prompt(i), ''); self.assertFalse((self.h.home / 'settings.json').exists())
    def test_effort_waits_too(self):
        i = self.start(); self.get(i); self.k.send(i, 'work'); self.until(lambda: self.get(i)['state'] == 'work'); self.assertEqual(self.k.choose_model(i, 'opus@high')['next'], 'opus@high'); self.k.interrupt(i); self.until(lambda: self.k.pump() or self.get(i)['effort'] == 'high'); self.assertIsNone(self.get(i)['modelNext'])
    def test_an_older_model_is_behind_more_models(self):
        """Koi opens that part of Claude Code's list, and never presses Enter on a model: that would change the default for every new agent."""
        i = self.start(); self.assertEqual(self.k.choose_model(i, 'claude-opus-5-5'), {'model': 'Opus 5.5', 'effort': 'medium', 'next': None}); self.assertEqual(self.get(i)['model'], 'Opus 5.5'); self.assertFalse((self.h.home / 'settings.json').exists())
        self.assertEqual(self.k.choose_model(i, 'opus'), {'model': 'Opus 5.6', 'effort': 'medium', 'next': None}); self.refused(409, self.k.choose_model, i, 'claude-opus-4-1'); self.assertEqual(self.prompt(i), '')
    def test_a_short_name_is_enough(self): i = self.start(); self.assertEqual(self.k.choose_model(i, 'sonnet'), {'model': 'Sonnet 5.6', 'effort': 'medium', 'next': None}); self.assertEqual(self.get(i)['model'], 'Sonnet 5.6')
    def test_a_model_chosen_while_it_works_waits(self):
        i = self.start(); self.get(i); self.k.send(i, 'work'); self.until(lambda: self.get(i)['state'] == 'work'); self.assertEqual(self.k.choose_model(i, 'opus'), {'model': self.get(i)['model'], 'effort': None, 'next': 'opus'}); self.assertEqual(self.get(i)['modelNext'], 'opus')
        self.k.interrupt(i); self.until(lambda: self.k.pump() is False, 15); self.assertEqual((self.get(i)['model'], self.get(i)['modelNext']), ('Opus 5.6', None))
    def test_not_while_it_works(self): i = self.start('work', 'work'); self.refused(409, self.k.set_model, i, 'Opus 5.6')


class Pictures(Table):
    def test_go_with_a_message(self):
        i = self.start(); pid = self.k.add_picture(i, PNG)['id']; p = self.dir / 'talk' / i / pid; self.assertEqual((stat.S_IMODE(p.stat().st_mode), stat.S_IMODE(p.parent.stat().st_mode), pid.endswith('.png')), (0o600, 0o700, True)); self.k.send(i, 'What is it?', [pid]); self.until(lambda: self.said(i)); self.assertEqual(self.said(i), ['What is it?'])
    def test_wait_with_their_message(self): i = self.start('nap', 'work'); pid = self.k.add_picture(i, PNG)['id']; self.k.send(i, 'Look', [pid]); self.assertEqual(self.get(i)['queue'][0]['pictures'], 1); self.pump(lambda: 'Look' in self.said(i))
    def test_only_pictures(self):
        i = self.start()
        for bad in (b'', b'<svg>', b'%PDF', b'RIFF1234WAVE'): self.refused(415, self.k.add_picture, i, bad)
        self.refused(413, self.k.add_picture, i, PNG + b'0' * talk.PICTURE)
        for start, kind in ((b'\xff\xd8\xff\xe0', 'jpg'), (b'GIF89a', 'gif'), (b'RIFF1234WEBP', 'webp')): self.assertTrue(self.k.add_picture(i, start)['id'].endswith(kind))
        for bad in ('../x.png', '/etc/passwd', 5, None, 'aaaaaaaaaaaa.png'): self.refused(404, self.k.send, i, 'x', [bad])
        self.refused(404, self.k.add_picture, 'koi-nope', PNG)

if __name__ == '__main__': unittest.main()
