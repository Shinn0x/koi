import json, os, shutil, subprocess, sys, tempfile, threading, time, unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import alerts, koi, system
from tests import test_api, test_control
from tests.fixtures import Home, bot, you
from tests.pace import SLOW
KOI = Path(__file__).parent.parent / 'helper' / 'koi.py'
SECRET = 'npm run deploy --token=abc /home/me/shop/.env'

def setUpModule():
    """No test may ever reach your real desktop, not even by mistake."""
    d = Path(tempfile.mkdtemp()); unittest.addModuleCleanup(shutil.rmtree, d)
    for n in ('notify-send', 'osascript'): (d / n).write_text('#!/bin/sh\nexit 1\n'); (d / n).chmod(0o755)
    os.environ['PATH'] = f"{d}:{os.environ['PATH']}"

class Decide(unittest.TestCase):
    """When Koi says something, with a clock the test moves by hand."""
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); self.now, self.sent, self.shown, self.works, self.agents, self.tells = 1000.0, [], [], True, {}, set()
        self.a = self.make(); self.a.settings({'on': True}); self.sent.clear()
    def make(self): return alerts.Alerts(Path(self.h.tmp.name), lambda kind, data: self.sent.append((kind, data)), lambda *a: self.shown.append(a) or self.works, lambda: self.now)
    def put(self, i='koi-1', state='work', name='my-shop', managed=True, tells=True, ask=None, turn='t1', done=False, cut=False, broke=False, background=False, run='1', queue=(), held=None, asleep=None):
        story = SimpleNamespace(start=turn, done=done, cut=cut, broke=broke)
        self.agents[i] = ({'id': i, 'name': name, 'state': state, 'managed': managed, 'background': background, 'queue': queue, 'held': held, 'asleep': asleep, 'ask': {'id': ask, 'text': 'Can I run this command?', 'detail': SECRET, 'kind': 'permission'} if state == 'need' else None}, None if state == 'unknown' else SimpleNamespace(id=run, sid='s-' + i, story=story)); self.tells = {k for k, (a, _) in self.agents.items() if a['managed'] and tells}; self.look()
    def look(self): self.a.look(self.agents, self.tells)
    def wait(self, seconds):
        for _ in range(round(seconds * 2)): self.now += .5; self.look(); self.a.tick()
    def tell(self, event, i='koi-1', **more): self.a.told({'event': event, 'session': 's-' + i, **more}); self.look()
    def kinds(self): return [d['kind'] for k, d in self.sent if k == 'alert']
    def titles(self): return [d['title'] for k, d in self.sent if k == 'alert']

    # ---- needs me
    def test_needs_me_after_two_seconds(self): self.put(); self.put(state='need', ask='q1'); self.wait(1.5); self.assertEqual(self.kinds(), []); self.wait(.5); self.assertEqual(self.titles(), ['my-shop needs you']); self.wait(60); self.assertEqual(len(self.kinds()), 1)
    def test_quiet_when_you_answer_within_two_seconds(self): self.put(); self.put(state='need', ask='q1'); self.wait(1); self.put(); self.wait(10); self.assertEqual(self.sent, [])
    def test_the_same_question_again_is_quiet(self):
        self.put(); self.put(state='need'); self.wait(3); self.put(state='need', ask='q1'); self.wait(5); self.put(); self.put(state='need', ask='q1'); self.wait(5); self.assertEqual(self.kinds(), ['need'])
    def test_a_new_question_is_not(self): self.put(); self.put(state='need', ask='q1'); self.wait(3); self.put(state='need', ask='q2'); self.wait(1); self.assertEqual(len(self.kinds()), 1); self.wait(2); self.assertEqual(self.kinds(), ['need', 'need'])
    def test_a_notification_says_it_at_once(self):
        for t in ('permission_prompt', 'elicitation_dialog'):
            with self.subTest(t): self.setUp(); self.put(); self.put(state='need'); self.tell('Notification', type=t); self.wait(5); self.assertEqual(self.kinds(), ['need'])
        self.setUp(); self.put(); self.tell('Notification', type='elicitation_dialog'); self.assertEqual(self.kinds(), ['need']); self.wait(5); self.assertEqual(self.kinds(), ['need']); self.setUp(); self.put(); self.tell('Notification', type='idle_prompt'); self.wait(5); self.assertEqual(self.kinds(), [])
    def test_no_second_alert_after_your_answer(self):
        """Claude Code says 'it needs you' by itself some seconds later, when Koi has said it already. Your answer must not bring it again."""
        for late in (False, True):
            with self.subTest(late=late):
                self.setUp(); self.put(); self.put(state='need', ask='q1'); self.wait(3); late or self.tell('Notification', type='permission_prompt'); self.wait(5); self.put(); late and self.tell('Notification', type='permission_prompt'); self.wait(9); self.assertEqual(self.kinds(), ['need'])
                self.put(state='need', ask='q2'); self.wait(3); self.assertEqual(self.kinds(), ['need', 'need'], 'the next question is a new one')
    def test_a_question_its_status_never_showed_hides_no_later_one(self): self.put(); self.tell('Notification', type='elicitation_dialog'); self.put(state='need'); self.wait(5); self.assertEqual(self.kinds(), ['need']); self.put(); self.wait(20); self.put(state='need', ask='q9'); self.wait(5); self.assertEqual(self.kinds(), ['need', 'need'])
    def test_an_answer_takes_the_alert_back(self): self.put(); self.put(state='need', ask='q1'); self.wait(2); self.put(); self.assertEqual(self.sent[-1], ('quiet', {'agent': 'koi-1'})); self.wait(9); self.assertEqual(self.shown, [])

    # ---- a usage limit
    def nap(self, i, wakes=True, name='session', until=4e6, **more): self.put(i, state='rest', broke=True, asleep={'name': name, 'until': until, 'wakes': wakes, 'why': None}, **more)
    def texts(self): return [(d['title'], d['text'], d['agent']) for k, d in self.sent if k == 'alert']
    def at(self, ms): return time.strftime('%I:%M %p', time.localtime(ms / 1000)).lstrip('0')
    def test_one_alert_for_all_that_sleep(self):
        ids = [f'koi-{n}' for n in range(5)]; [self.put(i, name=f'a{i}') for i in ids]; self.look()
        for i in ids: self.nap(i); self.tell('StopFailure', i, error='rate_limit'); self.wait(.5)
        self.wait(20); self.assertEqual(self.texts(), [('Claude’s session limit is reached', f'5 agents sleep until {self.at(4e6)}.', None)])
        [self.put(i, turn='t1') for i in ids]; self.wait(9); self.assertEqual(len(self.texts()), 1); [self.put(i, state='rest', done=True) for i in ids]; self.wait(9); self.assertEqual(self.kinds()[1:], ['done'] * 5)
    def test_one_that_sleeps(self): self.put(); self.look(); self.nap('koi-1'); self.wait(5); self.assertEqual(self.texts(), [('Claude’s session limit is reached', f'my-shop sleeps until {self.at(4e6)}.', 'koi-1')])
    def test_one_that_will_not_wake(self): self.put(); self.look(); self.nap('koi-1', False, 'weekly'); self.wait(5); self.assertEqual(self.texts(), [('Claude’s weekly limit is reached', 'my-shop won’t go on by itself. Open it in Koi to wake it up at the reset.', 'koi-1')])
    def test_the_limit_is_told_before_koi_sees_that_it_sleeps(self): self.put(); self.tell('StopFailure', error='rate_limit'); self.wait(2); self.assertEqual(self.kinds(), []); self.nap('koi-1'); self.wait(9); self.assertEqual(self.kinds(), ['failed'])
    def test_a_busy_server_is_still_a_failure(self): self.put(); self.tell('StopFailure', error='rate_limit'); self.put(state='rest', broke=True); self.wait(9); self.assertEqual(self.titles(), ['my-shop failed'])
    def test_already_asleep_when_koi_starts(self): self.nap('koi-1'); self.wait(9); self.assertEqual(self.sent, [])
    def test_a_missed_reset_needs_you(self): self.put(); self.look(); self.nap('koi-1'); self.wait(5); self.put(state='need'); self.wait(5); self.assertEqual(self.kinds(), ['failed', 'need'])

    # ---- finished
    def test_finished_by_its_hook(self): self.put(); self.tell('Stop', busy=0); self.put(state='rest', done=True); self.assertEqual(self.titles(), ['my-shop finished']); self.wait(9); self.assertEqual(self.kinds(), ['done'])
    def test_finished_between_two_looks(self): self.put(state='rest', done=True, turn='t1'); self.put(state='rest', done=True, turn='t2'); self.tell('Stop', busy=0); self.assertEqual(self.kinds(), ['done'])
    def test_finished_from_the_status_after_three_seconds(self):
        for more in ({'managed': False}, {'tells': False}):
            with self.subTest(str(more)): self.setUp(); self.put(**more); self.put(state='rest', done=True, **more); self.wait(2.5); self.assertEqual(self.kinds(), []); self.wait(.5); self.assertEqual(self.kinds(), ['done']); self.wait(9); self.tell('Stop', busy=0); self.assertEqual(self.kinds(), ['done'])
    def test_a_short_rest_is_not_the_end(self): self.put(); self.put(state='rest', done=True); self.wait(2); self.put(); self.wait(5); self.assertEqual(self.kinds(), [])
    def test_each_turn_can_finish(self):
        for t in ('t1', 't2'): self.put(turn=t); self.tell('Stop', busy=0); self.put(state='rest', turn=t, done=True); self.wait(5)
        self.assertEqual(self.kinds(), ['done', 'done'])
    def test_background_work_is_not_finished(self):
        self.put(); self.tell('Stop', busy=1); self.put(state='rest', done=True); self.wait(9); self.assertEqual(self.kinds(), [])
        self.setUp(); self.put(); self.put(state='rest', done=True, background=True); self.wait(9); self.assertEqual(self.kinds(), []); self.put(state='rest', done=True); self.wait(3); self.assertEqual(self.kinds(), ['done'])
    def test_a_second_stop_after_the_background_work(self): self.put(); self.tell('Stop', busy=1); self.tell('Stop', busy=0); self.put(state='rest', done=True); self.wait(1); self.assertEqual(self.kinds(), ['done'])
    def test_a_quick_last_answer_after_a_sub_agent(self):
        """Its sub-agent is done, and it answers so fast that Koi sees the new request and the end of it in one look."""
        self.put(); self.tell('Stop', busy=1); self.wait(9); self.assertEqual(self.kinds(), []); look, self.look = self.look, lambda: None; self.put(state='rest', turn='t2', done=True); self.tell('Stop', busy=0); self.look = look; self.look(); self.assertEqual(self.kinds(), ['done']); self.wait(9); self.assertEqual(self.kinds(), ['done'])
    def test_an_old_end_is_not_a_new_one(self): self.put(); self.tell('Stop', busy=0); self.put(state='rest', done=True); self.put(turn='t2'); self.wait(5); self.put(state='rest', turn='t2'); self.wait(2); self.assertEqual(self.kinds(), ['done'])
    def test_your_next_message_is_already_waiting(self): self.put(); self.tell('Stop', busy=0); self.put(state='rest', done=True, queue=['x']); self.wait(5); self.assertEqual(self.kinds(), []); self.put(state='rest', done=True, queue=['x'], held={'why': 'draft'}); self.assertEqual(self.kinds(), ['done'])
    def test_what_you_stopped_is_not_finished(self): self.put(); self.put(state='rest', done=True, cut=True); self.wait(9); self.assertEqual(self.kinds(), []); self.setUp(); self.put(); self.tell('Interrupt'); self.put(state='rest', done=True); self.wait(9); self.assertEqual(self.kinds(), [])
    def test_an_agent_that_only_opened_is_not_finished(self): self.put(state='unknown'); self.put(state='rest'); self.wait(9); self.assertEqual(self.kinds(), [])

    # ---- failed
    def test_failed_says_why_in_koi_s_own_words(self):
        for code, words in (('rate_limit', 'Claude’s limit is reached'), ('authentication_failed', 'signed in'), ('billing_error', 'account'), ('server_error', 'Claude'), ('something new', '')):
            with self.subTest(code): self.setUp(); self.put(); self.tell('StopFailure', error=code); self.put(state='rest', broke=True); self.wait(9); self.assertEqual(self.titles(), ['my-shop failed']); self.assertIn(words, self.sent[0][1]['text']); self.assertNotIn(code, json.dumps(self.sent))
    def test_failed_from_the_conversation_for_older_agents(self): self.put(tells=False); self.put(state='rest', broke=True, tells=False); self.wait(5); self.assertEqual(self.kinds(), ['failed'])
    def test_agents_from_outside_never_say_failed(self): self.put(managed=False); self.put(state='rest', broke=True, managed=False); self.wait(5); self.agents.clear(); self.wait(5); self.assertEqual(self.kinds(), [])
    def test_closed_by_itself(self):
        for state in ('work', 'unknown'):
            with self.subTest(state): self.setUp(); self.put(state=state); self.agents.clear(); self.wait(1); self.assertEqual(self.kinds(), []); self.wait(2); self.assertEqual(self.titles(), ['my-shop closed by itself']); self.assertEqual(self.kinds(), ['failed']); self.wait(9); self.assertEqual(len(self.kinds()), 1)
    def test_closed_on_purpose_is_quiet(self):
        self.put(); self.tell('SessionEnd', reason='prompt_input_exit'); self.agents.clear(); self.wait(9); self.assertEqual(self.kinds(), [])
        self.setUp(); self.put(); self.a.closing('koi-1'); self.agents.clear(); self.wait(9); self.assertEqual(self.kinds(), [])
        self.setUp(); self.put(tells=False); self.agents.clear(); self.wait(9); self.assertEqual(self.kinds(), [])  # an older one can't say goodbye, so nobody knows
        self.setUp(); self.put(state='unknown'); self.agents['koi-1'][0].update(state='need', ask={'id': 'trust-koi-1', 'kind': 'trust'}); self.look(); self.agents.clear(); self.wait(9); self.assertNotIn('failed', self.kinds())
    def test_it_may_die_later_after_a_restart(self): self.put(); self.tell('SessionEnd', reason='prompt_input_exit'); self.put(run='2'); self.agents.clear(); self.wait(9); self.assertEqual(self.kinds(), ['failed'])
    def test_a_cleared_conversation_is_not_the_end(self): self.put(); self.tell('SessionEnd', reason='clear'); self.agents.clear(); self.wait(9); self.assertEqual(self.kinds(), ['failed'])

    # ---- what was already so
    def test_the_first_look_is_quiet(self):
        self.a = self.make(); self.put(state='need', ask='old'); self.put('koi-2', state='rest', done=True); self.wait(9); self.put(state='need', ask='old'); self.wait(5); self.assertEqual(self.kinds(), [])
    def test_off_is_off_and_turning_on_starts_fresh(self):
        self.put(); self.a.settings({'on': False}); self.sent.clear(); self.put(state='need', ask='q'); self.wait(9); self.agents.clear(); self.wait(9); self.a.settings({'on': True}); self.wait(9); self.assertEqual(self.kinds(), []); self.assertEqual(self.shown, [])
    def test_only_the_kinds_you_want(self):
        self.a.settings({'need': False, 'done': False}); self.put(); self.put(state='need', ask='q'); self.wait(5); self.put(); self.tell('Stop', busy=0); self.put(state='rest', done=True); self.wait(5); self.put(turn='t2'); self.tell('StopFailure', error='x'); self.assertEqual(self.kinds(), ['failed'])
    def test_pause_for_an_hour(self):
        got = self.a.settings({'pause': True}); self.assertEqual(got['paused'], (1000 + 3600) * 1000); self.put(); self.put(state='need', ask='q'); self.wait(5); self.assertEqual(self.kinds(), []); self.now += 3600; self.wait(5); self.assertEqual(self.a.settings()['paused'], 0); self.assertEqual(self.kinds(), []); self.put(); self.put(state='need', ask='q2'); self.wait(5); self.assertEqual(self.kinds(), ['need'])
        self.a.settings({'pause': True}); self.assertEqual(self.a.settings({'pause': False})['paused'], 0)

    # ---- exactly one shows it
    def test_one_of_three_pages_wins(self):
        self.put(); self.tell('StopFailure', error='x'); i = self.sent[0][1]['id']; got, go = [], threading.Barrier(3)
        def page(): go.wait(); got.append(self.a.claim(i))
        pages = [threading.Thread(target=page) for _ in range(3)]; [p.start() for p in pages]; [p.join() for p in pages]; self.assertEqual(sorted(got), [False, False, True]); self.wait(9); self.assertEqual(self.shown, []); self.assertFalse(self.a.claim('nonsense'))
    def test_the_computer_shows_it_when_no_page_does(self):
        self.put(); self.tell('StopFailure', error='x'); i = self.sent[0][1]['id']; self.wait(2.5); self.assertEqual(self.shown, []); self.wait(1); self.assertEqual([s[0] for s in self.shown], ['my-shop failed']); self.assertEqual(self.shown[0][2], 'koi-1'); self.assertFalse(self.a.claim(i)); self.wait(9); self.assertEqual(len(self.shown), 1)
    def test_only_the_page_when_you_say_so(self): self.a.settings({'computer': False}); self.put(); self.tell('StopFailure', error='x'); self.wait(9); self.assertEqual(self.shown, [])
    def test_a_test_goes_the_same_way(self):
        self.a.settings({'pause': True}); self.a.test(); self.assertEqual(self.sent[-1][1]['title'], 'Koi: this is a test'); self.wait(4); self.assertEqual(len(self.shown), 1); self.sent.clear(); self.works = False; self.a.test(); self.wait(4); self.assertEqual(self.sent[-1][0], 'unshown')

    # ---- what it says, and what it keeps
    def test_nothing_private_in_an_alert(self):
        self.put(); self.put(state='need', ask='q'); self.wait(9); self.put(); self.tell('StopFailure', error=SECRET, details=SECRET); self.wait(9); self.assertEqual(len(self.shown), 2); text = json.dumps([self.sent, self.shown], default=str)
        for w in ('npm', 'token', '/home', '.env', 'Can I'): self.assertNotIn(w, text)
        self.assertEqual({k for kind, d in self.sent if kind == 'alert' for k in d}, {'id', 'agent', 'kind', 'title', 'text'})
    def test_the_name_can_stay_hidden(self): self.a.settings({'name': False}); self.put(); self.put(state='need', ask='q'); self.wait(9); self.assertEqual(self.titles(), ['An agent needs you']); self.assertNotIn('my-shop', json.dumps(self.sent) + str(self.shown))
    def test_a_strange_name_becomes_one_short_line(self): self.put(name='a\nb\x1b[31m\u202e' + 'x' * 300); self.tell('StopFailure', error='x'); t = self.titles()[0]; self.assertTrue(t.isprintable()); self.assertLess(len(t), 80)
    def test_settings_survive_and_only_take_what_they_know(self):
        got = self.a.settings({'sound': True, 'done': 'yes', 'nonsense': True, 'offered': True}); self.assertEqual({k: got[k] for k in ('on', 'need', 'done', 'failed', 'computer', 'name', 'sound', 'offered')}, {'on': True, 'need': True, 'done': True, 'failed': True, 'computer': True, 'name': True, 'sound': True, 'offered': True}); self.assertNotIn('nonsense', got); self.assertEqual(self.make().settings(), got); self.assertIn('alerts', [k for k, _ in self.sent])
        (Path(self.h.tmp.name) / 'alerts.json').write_text('[broken'); self.assertFalse(self.make().settings()['on']); self.assertFalse(self.make().on)


class Tell(unittest.TestCase):
    """The small program Claude Code runs at an event. It must never hold Claude up."""
    def setUp(self): self.h = Home(); self.addCleanup(self.h.close); self.dir = Path(self.h.tmp.name) / 'state'; (self.dir / 'run').mkdir(parents=True)
    def tell(self, payload): t = time.time(); r = subprocess.run([sys.executable, str(KOI), 'tell'], input=payload, capture_output=True, text=True, env={**os.environ, 'KOI_STATE': str(self.dir)}, timeout=9); return r, time.time() - t
    def test_nobody_there(self): r, took = self.tell('{"hook_event_name": "Stop"}'); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, '', '')); self.assertLess(took, 2 * SLOW)
    def test_a_helper_that_hangs(self):
        import socket
        with socket.socket(socket.AF_UNIX) as s: s.bind(str(self.dir / 'run/koi.sock')); s.listen(1); r, took = self.tell('{"hook_event_name": "Stop"}'); self.assertEqual((r.returncode, r.stdout, r.stderr), (0, '', '')); self.assertLess(took, 2 * SLOW)
    def test_nonsense(self): self.assertEqual(self.tell('nope')[0].returncode, 0); self.assertEqual(self.tell('[]')[0].stderr, '')
    def test_only_facts_leave(self):
        got = alerts.facts({'hook_event_name': 'Stop', 'session_id': 's1', 'cwd': SECRET, 'last_assistant_message': SECRET, 'background_tasks': [{'status': 'running', 'command': SECRET}, {'status': 'completed'}]}); self.assertEqual(got, {'event': 'Stop', 'session': 's1', 'busy': 1})
        self.assertEqual(alerts.facts({'hook_event_name': 'StopFailure', 'session_id': 's1', 'error': 'rate_limit', 'error_details': SECRET, 'last_assistant_message': SECRET}), {'event': 'StopFailure', 'session': 's1', 'error': 'rate_limit'}); self.assertEqual(alerts.facts({'hook_event_name': 'Notification', 'session_id': 's', 'message': SECRET, 'notification_type': 'permission_prompt'}), {'event': 'Notification', 'session': 's', 'type': 'permission_prompt'})
        self.assertIsNone(alerts.facts({'hook_event_name': 'Stop', 'session_id': 's', 'agent_id': 'sub'})); self.assertIsNone(alerts.facts({'hook_event_name': 'PreToolUse', 'session_id': 's'}))
    def test_the_hooks(self):
        h = alerts.hooks('/my home/koi', (2, 1, 358)); self.assertEqual(set(h), {'Notification', 'StopFailure', 'Interrupt', 'SessionEnd'}); self.assertNotIn('Interrupt', alerts.hooks('koi', (2, 1, 334))); self.assertNotIn('Interrupt', alerts.hooks('koi', None))
        for name, groups in h.items(): one = groups[0]['hooks'][0]; self.assertTrue(one['command'].startswith("'/my home/koi' tell"), one); self.assertLessEqual(one['timeout'], 5); self.assertEqual(one.get('async', False), name in ('Notification', 'StopFailure'))


class Wired(unittest.TestCase):
    """The real helper with the stand-in for Claude Code."""
    until, get, in_state, start = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start')); call, events = test_api.Api.call, test_api.Api.events
    def setUp(self):
        self.seen = []; p = mock.patch.object(system.System, 'notify', lambda s, *a, **k: self.seen.append(a) or True, create=True); p.start(); self.addCleanup(p.stop)
        for kind in (system.Linux, system.Mac): q = mock.patch.object(kind, 'notify', lambda s, *a, **k: self.seen.append(a) or True); q.start(); self.addCleanup(q.stop)
        test_api.Api.setUp(self); self.addCleanup(self.server.feed.alerts.settings, {'on': False})  # its threads live on, and must stay quiet
    def turn_on(self): self.assertTrue(self.call('POST', '/alerts', {'on': True})[1]['on']); self.until(lambda: self.server.feed.alerts.watched is not None)
    def test_routes_and_a_page_that_claims(self):
        st, b, _ = self.call('GET', '/alerts'); self.assertEqual((st, b['on'], b['offered']), (200, False, False)); nxt = self.events(); self.assertEqual(nxt()[0], 'all'); self.turn_on(); self.assertEqual(nxt()[0], 'alerts')
        i = self.start('ask', 'need')
        while (got := nxt())[0] != 'alert': pass
        self.assertEqual((got[1]['agent'], got[1]['kind'], got[1]['title']), (i, 'need', 'work needs you')); self.assertEqual([self.call('POST', f"/alerts/{got[1]['id']}/claim")[1] for _ in range(2)], [{'yours': True}, {'yours': False}]); time.sleep(3.5); self.assertEqual(self.seen, [])
        self.assertEqual(self.call('POST', '/alerts/test')[0], 202); self.assertEqual(self.call('POST', '/alerts/no/way')[0], 404)
    def test_watches_without_a_page_and_shows_it_on_the_computer(self):
        self.turn_on(); i = self.start('work', 'work'); time.sleep(.3); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']
        r = subprocess.run([sys.executable, str(KOI), 'tell'], input=json.dumps({'hook_event_name': 'StopFailure', 'session_id': sid, 'error': 'rate_limit', 'last_assistant_message': SECRET}), text=True, capture_output=True, env={**os.environ, 'KOI_STATE': str(self.dir)}); self.assertEqual((r.returncode, r.stdout), (0, ''))
        self.until(lambda: self.seen, 14); self.assertEqual(self.seen[0][:2], ('work failed', 'Claude’s limit is reached.'))
    def test_an_agent_that_dies_and_one_you_remove(self):
        self.turn_on(); i, j = self.start('work', 'work'), self.start('hi'); time.sleep(.3); self.assertEqual(self.call('POST', f'/agents/{j}/remove', {})[0], 200); self.k.tmux.kill(i); self.until(lambda: self.seen, 9); time.sleep(.6); self.assertEqual([s[0] for s in self.seen if 'closed' in s[0]], ['work closed by itself'])
    def test_a_restart_is_quiet(self):
        self.turn_on(); i = self.start('hi'); self.until(lambda: i in self.server.feed.alerts.watched); self.k.restarts.restart(i); self.in_state(i, 'rest'); time.sleep(6); self.assertEqual(self.seen, [])
    def test_koi_hook_brings_the_end_too(self):
        self.turn_on(); i = self.start('hi'); self.until(lambda: i in self.server.feed.alerts.watched); self.k.send(i, 'again'); self.until(lambda: 'again' in [l['t'] for l in self.get(i)['log']]); self.call('POST', '/hook', {'hook_event_name': 'Stop', 'session_id': self.get(i)['conversation'], 'last_assistant_message': SECRET, 'background_tasks': []}); self.until(lambda: self.seen, 8); self.assertEqual(self.seen[0][:2], ('work finished', 'Open it in Koi'))
    def test_koi_s_agents_get_the_hooks(self):
        got = json.loads(Path(self.k.hooks()).read_text())['hooks']; self.assertTrue({'PermissionRequest', 'Notification', 'Stop', 'StopFailure', 'SessionEnd'} <= set(got)); self.start(); self.k.agents(); self.assertEqual(len(self.k.tells), 1)
    def test_a_quiet_helper_looks_at_nothing(self):
        with mock.patch.object(self.k, 'agents') as looked: time.sleep(.5); looked.assert_not_called(); self.call('POST', '/alerts', {'on': True}); time.sleep(.5); looked.assert_called()

if __name__ == '__main__': unittest.main()
