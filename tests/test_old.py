import json, os, shutil, subprocess, sys, threading, time, unittest, uuid
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, old
from tests import test_control
from tests.fixtures import bot, you
from tests.test_control import FAKE

class Shelf(unittest.TestCase):
    until, get, in_state, start, said, refused = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start', 'said', 'refused'))
    def setUp(self): test_control.Control.setUp(self); self.k.user = Path(self.h.tmp.name).resolve()
    def page(self, *rows, ago=0, folder=None, **facts):
        """One conversation's file, as Claude Code writes it."""
        sid = str(uuid.uuid4()); names = {'title': ('ai-title', 'aiTitle'), 'last': ('last-prompt', 'lastPrompt'), 'mode': ('permission-mode', 'permissionMode')}
        p = self.h.write(*({**r, 'cwd': str(folder or self.h.work), 'entrypoint': facts.get('entry', 'cli')} for r in rows or (you('make it blue'), bot('done'))), *({'type': names[k][0], names[k][1]: v, 'sessionId': sid} for k, v in facts.items() if k in names), sid=sid); os.utime(p, (time.time() - ago,) * 2); return sid
    def list(self, **how): return self.k.conversations(**how)['conversations']
    def argv(self): return [json.loads(p.read_text()) for p in self.h.home.glob('argv-*')]
    def window(self, sid):
        """The same conversation, open in a window that isn't Koi's."""
        p = subprocess.Popen(['sleep', '60']); self.addCleanup(lambda: (p.kill(), p.wait())); self.h.session(pid=p.pid, sid=sid, status='idle'); return p


class List(Shelf):
    def test_newest_first_with_what_it_was_about(self):
        a = self.page(ago=50, title='Old one'); b = self.page(ago=5, title='First title', last='and now\n  green'); got = self.list(); self.assertEqual([c['id'] for c in got], [b, a]); c = got[0]
        self.assertEqual((c['title'], c['last'], c['folder'], c['open'], c['agent'], c['why']), ('First title', 'and now green', str(self.h.work), False, None, '')); self.assertLess(abs(c['at'] / 1000 - time.time() + 5), 3); self.assertEqual(got[1]['last'], 'make it blue')
    def test_the_last_title_counts(self): sid = self.page(title='One'); self.h.write({'type': 'ai-title', 'aiTitle': 'Two'}, sid=sid); self.assertEqual(self.list()[0]['title'], 'Two'); self.h.write({'type': 'ai-title', 'aiTitle': 'Three'}, sid=sid); self.assertEqual(self.list()[0]['title'], 'Three')
    def test_a_first_message_with_a_picture_or_many_lines(self):
        row = lambda content, **m: {'type': 'user', 'origin': {'kind': 'human'}, 'message': {'role': 'user', 'content': content}, **m}
        self.page(row([{'type': 'text', 'text': '[Image #1] What is this?'}, {'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': 'aa'}}], imagePasteIds=[1]), bot('red')); self.assertEqual(self.list()[0]['title'], 'What is this?')
        self.page(row('\n\n<pasted_content id="4f7f">\none\ntwo\nthree\nfour\n</pasted_content id="4f7f">\n'), bot('ok'), ago=-5); self.assertEqual(self.list()[0]['title'], 'one two three four')
    def test_only_your_own(self): self.page(entry='sdk-cli'); self.page(bot('hi')); self.h.write(you('x'), sid='not-an-id'); self.h.write(raw='broken\n', sid=str(uuid.uuid4())); self.assertEqual(self.list(), [])
    def test_plans_are_not_in_the_list_also_behind_a_link(self):
        desk = self.k.projects.drafts.desk; real = self.h.work.parent / 'real-desk'; real.mkdir(); desk.symlink_to(real); self.page(folder=real); self.page(folder=desk); self.assertEqual(self.list(), [])
    def test_large_ones_are_read_at_both_ends(self):
        sid = self.page(you('start here'), *(bot('x' * 5000) for _ in range(100)), title='Large')
        with mock.patch.object(old, 'rows', side_effect=lambda d: (self.assertLessEqual(len(d), old.END), rows(d))[1]) as looked: self.assertEqual(self.list()[0]['title'], 'Large'); n = looked.call_count; self.list(); self.assertEqual(looked.call_count, n)
    def test_search_and_folder(self):
        other = self.h.work.parent / 'other'; other.mkdir(); a = self.page(title='Blue menu'); b = self.page(title='Red cart', folder=other)
        self.assertEqual([c['id'] for c in self.list(text='MENU blue')], [a]); self.assertEqual([c['id'] for c in self.list(folder=str(other))], [b]); self.assertEqual(self.list(text='nothing'), []); self.assertEqual(len(self.list(text=5, folder=7)), 2)
    def test_why_one_cannot_go_on(self):
        gone = self.h.work.parent / 'gone'; hidden = self.h.work.parent / '.hidden'; hidden.mkdir(); a = self.page(folder=gone); b = self.page(folder=hidden); c = self.page(); self.window(c); why = {x['id']: (x['open'], x['why']) for x in self.list()}
        self.assertEqual(why[a], (False, 'Its folder is gone.')); self.assertIn('koi allow', why[b][1]); self.assertEqual(why[c], (True, 'It is still open. Close it there first.'))

rows = old.rows

class GoingOn(Shelf):
    def test_resume(self):
        sid = self.page(mode='plan'); i = self.k.resume(sid); self.in_state(i, 'rest'); a = self.get(i); self.assertEqual((a['conversation'], a['folder'], a['managed'], self.said(i)), (sid, str(self.h.work.resolve()), True, ['make it blue'])); self.assertEqual(self.argv()[0][2:], ['--permission-mode', 'plan', '--resume', sid])
        c = self.list()[0]; self.assertEqual((c['open'], c['agent'], c['why']), (True, i, 'It is open in Koi.')); self.k.send(i, 'more'); self.until(lambda: self.said(i) == ['make it blue', 'more'])
    def test_a_mode_that_skips_questions_is_not_taken_over(self):
        for had in ('bypassPermissions', 'dontAsk', None): i = self.k.resume(self.page(**({'mode': had} if had else {}))); self.in_state(i, 'rest'); self.k.remove(i)
        self.assertEqual({a[a.index('--permission-mode') + 1] for a in self.argv()}, {'default'}); self.refused(400, self.k.resume, self.page(), 'bypassPermissions')
    def test_chosen_mode_and_model(self): i = self.k.resume(self.page(mode='plan'), 'acceptEdits', 'haiku'); self.in_state(i, 'rest'); self.assertEqual(self.argv()[0][2:6], ['--permission-mode', 'acceptEdits', '--model', 'haiku'])
    def test_what_cannot_go_on(self):
        for bad in ('../x', '', None, 5, '--help', str(uuid.uuid4()), self.page(entry='sdk-cli')): self.refused(404, self.k.resume, bad)
        self.assertIn('folder is gone', self.refused(404, self.k.resume, self.page(folder='/nope'))); hidden = self.h.work.parent / '.hidden'; hidden.mkdir(); self.refused(403, self.k.resume, self.page(folder=hidden)); self.assertEqual(self.k.agents(), [])
    def test_two_clicks_open_it_once(self):
        (self.h.home / 'slow-start').touch(); sid = self.page(); got = []
        def click():
            try: got.append(self.k.resume(sid))
            except koi.Refused as e: got.append(e)
        two = [threading.Thread(target=click) for _ in range(4)]; [t.start() for t in two]; [t.join() for t in two]; good = [g for g in got if isinstance(g, str)]; self.assertEqual(len(good), 1)
        for e in got: isinstance(e, str) or self.assertEqual((e.status, e.more['agent']), (409, good[0]))
        again = koi.Koi(self.h.home, self.dir, claude=FAKE); self.refused(409, again.resume, sid); self.in_state(good[0], 'rest'); self.refused(409, again.resume, sid); self.assertEqual(len(self.k.agents()), 1)
    def test_a_restart_keeps_the_conversation_to_itself(self):
        i = self.start('hi'); sid = self.get(i)['conversation']; real, tried = self.k.tmux.run, []
        def run(*args, **more):
            if args[0] == 'respawn-pane':  # closed, and not open again yet
                try: tried.append(self.k.resume(sid))
                except koi.Refused as e: tried.append((e.status, e.more['agent']))
            return real(*args, **more)
        self.k.start(self.h.work); self.until(lambda: len(self.k.scan()) == 2); self.k.user = Path(self.h.tmp.name).resolve()
        with mock.patch.object(self.k.tmux, 'run', side_effect=run): self.k.restarts.restart(i)
        self.assertEqual(tried, [(409, i)]); self.assertEqual(self.in_state(i, 'rest')['conversation'], sid); self.assertEqual(len(self.k.agents()), 2)
    def test_after_it_is_removed_it_can_go_on_again(self): sid = self.page(); i = self.k.resume(sid); self.in_state(i, 'rest'); self.k.remove(i); self.until(lambda: not self.k.agents()); self.in_state(self.k.resume(sid), 'rest')
    def test_continue_waits_until_the_window_is_closed(self):
        sid = self.page(); w = self.window(sid); a = self.k.agents()[0]; self.assertFalse(a['managed'])
        with self.assertRaises(koi.Refused) as r: self.k.take_over(a['id'])
        self.assertEqual((r.exception.status, r.exception.more), (409, {'open': True, 'agent': a['id'], 'conversation': sid})); self.assertIn('/exit', str(r.exception)); self.assertEqual(len(self.k.agents()), 1)
        w.kill(); w.wait(); self.assertEqual(self.k.agents(), []); i = self.k.take_over(a['id']); self.assertEqual(self.in_state(i, 'rest')['conversation'], sid); self.refused(409, self.k.take_over, a['id']); self.refused(409, self.k.take_over, i); self.refused(404, self.k.take_over, '1-2')
    def test_a_number_used_again_is_not_the_old_program(self):
        sid = self.page(); w = self.window(sid); f = self.h.home / 'sessions' / f'{w.pid}.json'; info = json.loads(f.read_text()); began = self.k.system.began(w.pid)
        if not began: self.skipTest('this system does not say when a program began')
        f.write_text(json.dumps({**info, 'procStart': began})); self.assertEqual(len(self.k.agents()), 1); f.write_text(json.dumps({**info, 'procStart': '12'})); self.assertEqual(self.k.agents(), []); self.in_state(self.k.resume(sid), 'rest')
    def test_a_question_before_it_starts_is_shown(self):
        with mock.patch.object(self.k, 'claude', ['sh', '-c', "printf 'Resume from a summary?\\n❯ 1. Yes\\n  2. No'; sleep 60"]): i = self.k.start(self.h.work)
        self.assertEqual(self.get(i)['state'], 'unknown'); a = self.in_state(i, 'need'); self.assertEqual((a['ask']['kind'], a['ask']['id'], a['asks']), ('terminal', None, [a['ask']]))


if __name__ == '__main__': unittest.main()
