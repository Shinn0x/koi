"""One message is typed once and found again in the conversation, whatever happens in between."""
import json, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, screen, sent
from tests import test_control, test_talk
from tests.fixtures import bot, you
from tests.test_control import FAKE
from tests.test_talk import PNG
A, B = 'page-message-aaaa', 'page-message-bbbb'


class Table(unittest.TestCase):
    setUp, until, get, in_state, start, said, refused, pump, keys, prompt, file = (getattr(test_talk.Table, n) for n in ('setUp', 'until', 'get', 'in_state', 'start', 'said', 'refused', 'pump', 'keys', 'prompt', 'file'))
    def ids(self, i): return [(l['t'], l.get('id')) for l in self.get(i)['log'] if l['k'] == 'you']
    def way(self, i): return [(m['id'], m['state']) for m in self.get(i)['sending']]
    def swallow(self, on): p = self.h.home / 'no-rows'; p.touch() if on else p.unlink()
    def again(self): self.k = koi.Koi(self.h.home, self.dir, claude=FAKE)


class Arriving(Table):
    def test_its_row_gets_its_id(self): i = self.start(); self.assertEqual(self.k.send(i, 'Hello', id=A), {'queued': False, 'n': None, 'state': 'sent'}); self.until(lambda: self.ids(i) == [('Hello', A)]); self.assertEqual(self.way(i), [])
    def test_on_its_way(self):
        (self.h.home / 'late').touch(); i = self.start(); pid = self.k.add_picture(i, PNG)['id']; self.k.send(i, 'Look', [pid], id=A); m = self.get(i)['sending'][0]; self.assertEqual((m['id'], m['text'], m['pictures'], m['state'], m['why']), (A, 'Look', [pid], 'sent', '')); self.assertEqual(self.k.shown(i, pid[:12]), (PNG, 'png'))
        self.until(lambda: self.ids(i) == [('Look', A)]); self.assertEqual(self.way(i), []); ref = self.get(i)['log'][0]['pics'][0]; self.assertEqual(self.k.shown(i, ref), (PNG, 'png'))
        for bad, code in (('0' * 12, 410), ('../x', 410), ('zzzzzzzz-zzzz-0', 404)): self.refused(code, self.k.shown, i, bad)
    def test_retry_on_a_slow_agent_types_nothing_twice(self):
        (self.h.home / 'late').touch(); i = self.start(); (self.h.home / 'freeze').write_text('5'); self.refused(409, lambda: self.k.send(i, 'Hello', id=A)); self.until(lambda: self.prompt(i) == ''); self.swallow(True)
        if self.way(i): self.assertEqual(self.k.send(i, 'Hello', id=A)['state'], 'sent')
        self.assertEqual(self.keys().count(b'Hello'), 1)
    def test_a_row_from_before_enter_is_no_proof(self):
        for words in ('nap', 'one'):
            m = sent.Sent(None, lambda: None); m.begin(A, 'one'); m.pressed(A); at = m.items[0]['at'] = time.time() - 4; m.match([{'n': 0, 'at': at - .4, 'text': words, 'raw': words, 'pictures': 0, 'command': False, 'line': None}]); self.assertEqual(m.find(A)['state'], 'sending', words)
    def test_the_same_words_twice_are_two(self): i = self.start(); self.k.send(i, 'Again', id=A); self.until(lambda: self.said(i)); self.k.send(i, 'Again', id=B); self.until(lambda: self.ids(i) == [('Again', A), ('Again', B)])
    def test_pictures_without_words(self): i = self.start(); one, two = (self.k.add_picture(i, PNG + n)['id'] for n in (b'1', b'2')); self.k.send(i, '', [one], id=A); self.until(lambda: self.said(i)); self.k.send(i, ' ', [two], id=B); self.until(lambda: self.ids(i) == [('', A), ('', B)]); self.assertEqual(self.k.shown(i, self.get(i)['log'][-1 if self.get(i)['log'][-1]['k'] == 'you' else -2]['pics'][0])[0], PNG + b'2'); self.refused(400, self.k.send, i, ' ')
    def test_words_that_were_changed_on_the_way(self):
        i = self.start()
        for n, t in enumerate(('a\nb\n\nc\nd', '!not a shell', '[Image #1] mine', '/mango please', '/context', '/nosuch thing', 'x' * 900, 'Look at @notes.md')): self.k.send(i, t, id=f'message-{n}'); self.until(lambda: (t, f'message-{n}') in self.ids(i))
        self.assertEqual(len(self.ids(i)), 8); self.assertEqual(self.way(i), [])
    def test_after_waiting_in_the_queue(self): i = self.start('nap', 'work'); self.assertEqual(self.k.send(i, 'Then this', id=A), {'queued': True, 'n': 1}); self.assertEqual((self.get(i)['queue'][0]['id'], self.way(i)), (A, [])); self.pump(lambda: ('Then this', A) in self.ids(i)); self.assertEqual(self.way(i), [])
    def test_every_row_keeps_its_id_after_a_restart(self): i = self.start(); self.k.send(i, 'Hello', id=A); self.until(lambda: self.ids(i) == [('Hello', A)]); self.k.send(i, '/nosuch thing', id=B); self.until(lambda: len(self.ids(i)) == 2); self.again(); self.assertEqual(self.ids(i), [('Hello', A), ('/nosuch thing', B)])
    def test_one_you_typed_in_the_terminal_is_not_taken_for_it(self):
        i = self.start(); self.swallow(True); self.k.send(i, 'Mine', id=A); self.swallow(False); self.k.tmux.paste(i, 'From the terminal'); self.until(lambda: self.prompt(i)); self.k.tmux.key(i, 'Enter'); self.until(lambda: self.said(i)); self.assertEqual(self.ids(i), [('From the terminal', None)])


class Failing(Table):
    def test_it_never_came(self):
        i = self.start(); self.swallow(True); self.k.send(i, 'Hello', id=A); self.assertEqual(self.way(i), [(A, 'sent')])
        with mock.patch.object(sent, 'WAIT', .5): self.until(lambda: self.way(i) == [(A, 'failed')])
        self.assertEqual(self.get(i)['sending'][0]['why'], sent.LOST); self.swallow(False); self.k.send(i, 'Hello', id=A); self.pump(lambda: self.ids(i) == [('Hello', A)]); self.assertEqual(self.way(i), [])
    def test_never_failed_while_it_can_still_come(self):
        i = self.start('work', 'work'); self.swallow(True)
        with mock.patch.object(sent, 'WAIT', .2):
            self.k.send(i, 'Now', now=True, id=A); time.sleep(.6); m = self.get(i)['sending'][0]; self.assertEqual((m['state'], m['why']), ('sent', 'It reads this after its next step.'))
            q = self.k.asked({'session_id': self.k.known[i][1].sid, 'tool_name': 'Bash', 'tool_input': {'command': 'x'}}); m = self.get(i)['sending'][0]; self.assertEqual((m['state'], m['why']), ('sent', 'It reads this after you answer its question.')); self.k.answer(i, q.id, True)
        self.k.tmux.key(i, 'Escape'); self.in_state(i, 'rest'); self.k.tmux.paste(i, 'unfinished'); self.until(lambda: self.prompt(i))  # with the long wait, because this takes its time on a slow computer
        with mock.patch.object(sent, 'WAIT', .2): time.sleep(.5); self.assertEqual(self.way(i), [(A, 'sent')])
    def test_a_command_that_leaves_nothing(self):
        i = self.start(); self.swallow(True); self.k.send(i, '/quiet', id=A)
        with mock.patch.object(sent, 'WAIT', .3): self.until(lambda: self.way(i) == [(A, 'unsure')])
        self.assertIn('terminal', self.get(i)['sending'][0]['why']); self.k.forget_sent(i, A); self.assertEqual(self.way(i), [])
    def test_refused_before_it_was_typed(self):
        i = self.start(); self.k.tmux.paste(i, 'mine'); self.until(lambda: self.prompt(i)); self.refused(409, self.k.send, i, 'Hello', (), False, A); m = self.get(i)['sending'][0]; self.assertEqual((m['state'], m['stuck']), ('failed', 'draft')); self.k.interrupt(i); self.k.send(i, 'Hello', id=A); self.until(lambda: self.ids(i) == [('Hello', A)])
        self.k.tmux.paste(i, 'mine'); self.until(lambda: self.prompt(i)); self.refused(409, self.k.send, i, 'From the board'); self.assertEqual(self.way(i), [])  # it takes care of that itself


class OnlyOnce(Table):
    def test_asking_again_types_nothing(self):
        i = self.start(); self.k.send(i, 'Hello', id=A); self.assertIn(self.k.send(i, 'Hello', id=A)['state'], ('sent', 'arrived')); self.until(lambda: self.said(i)); self.assertEqual(self.k.send(i, 'Hello', id=A), {'queued': False, 'n': None, 'state': 'arrived'}); self.assertEqual(self.keys().count(b'Hello'), 1)
        self.again(); self.assertEqual(self.k.send(i, 'Hello', id=A)['state'], 'arrived'); self.assertEqual((self.said(i), self.keys().count(b'Hello')), (['Hello'], 1))
    def test_two_at_the_same_moment(self):
        i = self.start(); got = []; t = [threading.Thread(target=lambda: got.append(self.k.send(i, 'Hello', id=A)['state'])) for _ in range(4)]; [x.start() for x in t]; [x.join() for x in t]; self.assertEqual((len(got), got.count('sent') >= 1), (4, True)); self.until(lambda: self.said(i)); time.sleep(.3); self.assertEqual((self.said(i), self.keys().count(b'Hello')), (['Hello'], 1))
    def test_one_that_waits(self): i = self.start('work', 'work'); self.k.send(i, 'Later', id=A); self.assertEqual(self.k.send(i, 'Later', id=A), {'queued': True, 'n': 1, 'state': 'queued'}); self.assertEqual(len(self.get(i)['queue']), 1); self.refused(409, self.k.forget_sent, i, A)
    def test_what_koi_knows(self):
        i = self.start(); self.k.send(i, 'Hello', id=A); self.until(lambda: self.said(i)); self.assertEqual(self.k.arrived(i, [A, B, 5]), {A: 'arrived', B: None}); self.refused(400, self.k.arrived, i, 'x'); self.refused(409, self.k.forget_sent, i, A)
        for bad in ('short', 'a b c d e f', 5, 'x' * 65, '../../../etc'): self.refused(400, self.k.send, i, 'x', (), False, bad)
    def test_koi_stops_while_it_types(self):
        i = self.start(); self.k.send(i, 'Hello', id=A); d = json.loads(self.file(i).read_text()); d['sent'] = [{**d['sent'][0], 'text': 'Hello', 'state': 'sending', 'at': time.time() - 2, 'n': None}, {'id': B, 'text': 'Not yet', 'pictures': [], 'state': 'sending', 'at': 0}]; self.until(lambda: self.said(i)); self.file(i).write_text(json.dumps(d))
        self.again(); self.assertEqual((self.ids(i), self.way(i)), ([('Hello', A)], [(B, 'failed')])); self.assertEqual(self.get(i)['sending'][0]['why'], sent.RESTARTED)
    def test_koi_stops_while_it_types_one_that_waited(self):
        i = self.start(); self.swallow(True); d = {'next': 2, 'held': False, 'items': [{'n': 1, 'id': A, 'text': 'Hello', 'pictures': [], 'sending': True}], 'sent': [{'id': A, 'text': 'Hello', 'pictures': [], 'state': 'sending', 'at': time.time()}]}; self.file(i).write_text(json.dumps(d)); self.again(); a = self.get(i); self.assertEqual(([m['id'] for m in a['queue']], a['sending']), ([A], [])); self.k.pump(); self.assertEqual(self.keys().count(b'Hello'), 0, 'it can still be on its way'); self.swallow(False)
        with mock.patch.object(sent, 'WAIT', .3): self.pump(lambda: self.ids(i) == [('Hello', A)])
        self.assertEqual(self.get(i)['queue'], [])
    def test_interrupted_and_back_in_your_hands(self):
        i = self.start(); pid = self.k.add_picture(i, PNG)['id']; self.swallow(True); self.k.send(i, 'slow and steady', [pid], id=A); self.k.tmux.paste(i, 'x'); self.until(lambda: self.prompt(i)); self.k.tmux.key(i, 'BSpace'); self.assertEqual(self.way(i), [(A, 'sent')]); self.k.tmux.paste(i, str(self.k.picture(i, pid))); self.k.tmux.paste(i, 'slow and steady'); self.until(lambda: 'steady' in (self.prompt(i) or ''))
        self.assertEqual(self.k.interrupt(i), {'draft': 'slow and steady', 'pictures': [pid]}); self.assertEqual(self.way(i), [])
    def test_a_broken_list(self):
        i = self.start()
        for bad in (5, [1, {'id': 'x'}, {'id': A, 'text': 5, 'pictures': [], 'at': 0, 'state': 'sent'}], {'a': 1}): self.file(i).write_text(json.dumps({'next': 1, 'held': False, 'items': [], 'sent': bad})); self.again(); self.assertEqual(self.way(i), [])


class SubAgents(Table):
    def test_a_message_passed_on(self):
        i = self.start('hi'); sid = self.k.known[i][1].sid; base = self.h.home / 'projects/slug' / sid / 'subagents'; base.mkdir(parents=True); (base / 'agent-a1.meta.json').write_text(json.dumps({'agentType': 'general-purpose', 'description': 'Links'})); put = lambda *rows: (lambda f: (f.write(''.join(json.dumps(r) + '\n' for r in rows)), f.close()))(open(base / 'agent-a1.jsonl', 'a')); put(you('Go', origin=None)); sub = lambda: self.get(i)['subs'][0]
        self.k.send_sub(i, 'a1', 'Check the menu', A); self.assertEqual([(m['id'], m['state']) for m in sub()['sending']], [(A, 'sent')]); self.assertEqual(self.way(i), []); self.assertEqual(self.k.send_sub(i, 'a1', 'Check the menu', A)['state'], 'sent'); self.assertEqual(self.keys().count(b'Check the menu'), 1)
        with mock.patch.object(sent, 'WAIT', .2): time.sleep(.5); self.assertEqual(sub()['sending'][0]['state'], 'sent', 'the sub-agent still works'); put(bot('Done')); self.until(lambda: sub()['sending'][0]['state'] == 'unsure')
        put({**you('The coordinator sent a message while you were working:\nCheck the menu\n\nAddress this before', isMeta=True, origin={'kind': 'coordinator'})}); s = self.until(lambda: (s := sub())['log'][-1]['k'] == 'you' and s); self.assertEqual((s['log'][-1]['id'], s['sending']), (A, []))


class Matching(unittest.TestCase):
    """Without an agent: what belongs to what."""
    def table(self, *texts): s = sent.Sent(None, lambda: None); [(s.begin(f'm{n}', t), s.find(f'm{n}').update(at=100 + n, state='sent')) for n, t in enumerate(texts)]; return s
    def row(self, n, text, at, **more): return {'n': n, 'text': text, 'raw': text, 'pictures': 0, 'command': False, 'at': at, 'line': {'t': text}, **more}
    def test_an_older_row_is_never_it(self): s = self.table('Hi'); s.match([self.row('a', 'Hi', 90)]); self.assertEqual(s.find('m0')['state'], 'sent')
    def test_words_koi_has_never_seen_changed_like_that(self): s = self.table('Hi there'); r = self.row('a', 'HI THERE (cleaned)', 100.2); s.match([self.row('z', 'old', 50), r]); self.assertEqual((s.find('m0')['state'], r['line']), ('arrived', {'t': 'HI THERE (cleaned)', 'id': 'm0'}))
    def test_but_not_when_it_could_be_another(self): s = self.table('Hi there'); s.match([self.row('a', 'one', 100.2), self.row('b', 'two', 101)]); self.assertEqual(s.find('m0')['state'], 'sent'); s.match([self.row('a', 'one', 150)]); self.assertEqual(s.find('m0')['state'], 'sent'); s.match([self.row('a', '/x', 100.2, command=True)]); self.assertEqual(s.find('m0')['state'], 'sent')
    def test_a_row_belongs_to_one_message(self): s = self.table('Hi', 'Hi'); s.match([self.row('a', 'Hi', 102)]); self.assertEqual([e['state'] for e in s.items], ['arrived', 'sent']); s.match([self.row('a', 'Hi', 102), self.row('b', 'Hi', 103)]); self.assertEqual([e['n'] for e in s.items], ['a', 'b'])
    def test_pictures_by_their_own_names(self):
        s = self.table('', ''); s.items[0]['pictures'], s.items[1]['pictures'] = ['a.png'], ['b.png']; s.match([self.row('x', '', 105, pictures=1, names=['b.png'])]); self.assertEqual([e['state'] for e in s.items], ['sent', 'arrived'])
    def test_old_ones_are_forgotten(self): s = self.table(*map(str, range(130))); [e.update(state='arrived') for e in s.items]; s.begin('new', 'x'); self.assertEqual((len(s.items), s.items[-1]['id']), (sent.KEEP + 1, 'new'))

if __name__ == '__main__': unittest.main()
