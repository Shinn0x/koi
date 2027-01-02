import json, os, sys, tempfile, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import board
from refused import Refused
from tests.test_project import PLAN, Desk


class Files(unittest.TestCase):
    def setUp(self): t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.at = Path(t.name) / 'projects'; self.fresh()
    def fresh(self): self.b = board.Boards(self.at, lambda id: {'id': id}); return self.b
    def make(self, n=2): return self.b.add('Shop', '/tmp/shop', 'website', [{'title': f'Task {i}', 'detail': 'x'} for i in range(n)])
    def test_nobody_sees_half_of_the_boards(self):
        """Two requests right after the start: the second one waits until every board is read."""
        ids = {self.b.add(n, f'/tmp/{n}') for n in ('one', 'two', 'three')}; b = self.fresh(); load, began = board.load, threading.Event()
        def slow(*a): began.set(); time.sleep(.1); return load(*a)
        with mock.patch.object(board, 'load', slow):
            first = threading.Thread(target=b.all); first.start(); began.wait(5); self.assertEqual(set(b.all()), ids); first.join()
    def titles(self, id): return [t['title'] for t in self.fresh().get(id)[0]['tasks']]
    def rename(self, id, title, rev=board.ANY): self.b.change(id, rev, lambda d: d['tasks'][0].update(title=title))
    def refused(self, status, call, *a):
        with self.assertRaises(Refused) as e: call(*a)
        self.assertEqual(e.exception.status, status); return e.exception

    def test_survives_a_restart(self): id = self.make(200); self.assertEqual(len(self.titles(id)), 200); self.assertEqual(self.b.get(id)[0], self.fresh().get(id)[0]); self.assertEqual(os.stat(self.b.file(id)).st_mode & 0o777, 0o600); self.assertEqual(os.stat(self.at).st_mode & 0o777, 0o700)
    def test_a_crash_at_each_step_leaves_a_board(self):
        id = self.make(); self.rename(id, 'One'); real = {n: getattr(os, n) for n in ('open', 'replace', 'fsync')}; steps = 0
        class Off(BaseException): pass
        for stop in range(20):
            count = [0]
            def through(name):
                def call(*a, **k):
                    count[0] += 1
                    if count[0] > stop: raise Off
                    return real[name](*a, **k)
                return call
            with mock.patch.multiple(board.os, **{n: through(n) for n in real}):
                try: self.rename(id, f'Two {stop}')
                except Off: steps += 1
                else: break
            self.assertIn(self.titles(id)[0], ('One', *(f'Two {i}' for i in range(stop + 1)))); self.assertIsNone(self.b.get(id)[1]); self.assertNotIn('restored', self.b.get(id)[0])
        self.assertGreater(steps, 3); self.assertEqual(self.titles(id)[0], f'Two {stop}')
    def test_a_full_disk_changes_nothing(self):
        id = self.make()
        with mock.patch.object(board.os, 'fsync', side_effect=OSError(28, 'full')): self.assertIn('disk full', str(self.refused(507, self.rename, id, 'x')))
        self.assertEqual((self.b.get(id)[0]['tasks'][0]['title'], self.titles(id)[0]), ('Task 0', 'Task 0'))
    def test_a_broken_file_opens_the_save_before(self):
        id = self.make(); self.rename(id, 'One'); self.rename(id, 'Two')
        for bad in ('', '{"v": 1, "id": ', '[]', '{"v": 1}', json.dumps({**self.b.get(id)[0], 'v': 1, 'tasks': [{'id': 5}]})):
            self.b.file(id).write_text(bad); self.assertIn(self.titles(id)[0], ('One', 'Two')); d, trouble = self.b.get(id); self.assertEqual((trouble, d['restored']), (None, True)); self.rename(id, 'Two'); self.fresh().get(id)
        self.assertEqual(len(list(self.at.glob('*.broken-*'))) > 0, True)
    def test_both_broken(self):
        id = self.make(); self.rename(id, 'One'); f = self.b.file(id); f.write_text('x'); f.with_name(f.name + '.bak').write_text('y')
        for _ in range(3): d, trouble = self.fresh().get(id); self.assertEqual((trouble, d['name'], d['folder'], d['tasks']), ('broken', 'Shop', '/tmp/shop', []))
        self.assertEqual(sorted(p.read_text() for p in self.at.glob('*.broken-*')), ['x', 'y']); self.assertEqual(self.refused(409, self.rename, id, 'x').more['why'], 'broken'); self.b.rebuild(id, '/tmp/shop', [{'title': 'New', 'detail': ''}]); self.assertEqual(self.titles(id), ['New']); self.assertIsNone(self.b.get(id)[1])
    def test_everything_broken(self): self.at.mkdir(); (self.at / 'p-00112233.json').write_text(''); self.assertEqual(self.b.get('p-00112233')[1], 'broken'); self.assertEqual(self.fresh().get('p-00112233')[1], 'broken')
    def test_a_newer_format_is_only_shown(self):
        id = self.make(); f = self.b.file(id); f.write_text(new := json.dumps({**self.b.get(id)[0], 'v': 2, 'more': 1})); self.assertEqual(self.titles(id), ['Task 0', 'Task 1']); self.assertEqual(self.b.get(id)[1], 'newer'); self.assertEqual(self.refused(409, self.rename, id, 'x').more['why'], 'newer'); self.assertEqual(f.read_text(), new); f.write_text('{"v": 9, "tasks": "?"}'); self.assertEqual(self.titles(id), []); self.assertEqual(f.read_text(), '{"v": 9, "tasks": "?"}')
    def test_two_changes_with_the_same_rev(self):
        id = self.make(); rev = self.b.get(id)[0]['rev']; self.rename(id, 'One', rev); self.assertEqual(self.b.get(id)[0]['rev'], rev + 1); self.assertEqual(self.refused(409, self.rename, id, 'Two', rev).more, {'why': 'rev', 'project': {'id': id}})
        for odd in (None, '2', True, 2.0): self.refused(409, self.rename, id, 'Two', odd)
        self.b.change(id, board.ANY, lambda d: d.update(reviews={'a': 1})); self.assertEqual(self.b.get(id)[0]['rev'], rev + 1); self.assertEqual(self.fresh().get(id)[0]['reviews'], {'a': 1})  # other parts of Koi keep things here too
    def test_a_change_that_fails_halfway(self):
        id = self.make()
        def half(d): d['tasks'].clear(); raise Refused(400, 'x')
        self.refused(400, self.b.change, id, board.ANY, half); self.assertEqual(len(self.b.get(id)[0]['tasks']), 2)
    def test_forgetting_keeps_the_file(self): id = self.make(); self.b.forget(id); self.assertEqual(self.fresh().all(), {}); self.assertTrue((self.at / 'forgotten' / f'{id}.json').exists())


class Notes(unittest.TestCase):
    def test_one_line(self):
        note = lambda text, *files: board.came_out({'text': text, 'files': [{'name': f} for f in files]})
        self.assertEqual((note('x', 'a.js'), note('x', 'a.js', 'b.js', 'c.js'), note('\n## I made **two** `files`\nmore'), note('')), ('Changed a.js', 'Changed a.js and 2 more files', 'I made two files', ''))


class Tasks(Desk):
    def setUp(self): super().setUp(); self.at = self.user / 'shop'; (self.at / 'docs').mkdir(parents=True); (self.at / 'docs/PLAN.md').write_text(PLAN); self.id = self.fine('open', folder='~/shop')['project']['id']; self.a = self.new('Order form'); self.b = self.new('Price list')
    def test_documents_for_a_task(self):
        menu, map = self.k.documents.add('Menu plan.pdf', b'%PDF'), self.k.documents.add('map.png', b'png'); t = self.fine(f'{self.id}/tasks', rev=self.board()['rev'], title='Menu', docs=[menu['id'], map['id'], menu['id']])['project']['tasks'][-1]; self.assertEqual(t['docs'], [menu, map])
        self.do(t['id'], 'edit', title='Menu page', detail=''); self.assertEqual(len(self.task(t['id'])['docs']), 2, 'an older page doesn’t lose them'); self.do(t['id'], 'edit', title='Menu page', detail='Like this', docs=[menu['id']]); self.assertEqual(self.task(t['id'])['docs'], [menu]); self.assertEqual(self.task(self.a)['docs'], [])
        self.assertEqual(self.dont(410, t['id'], 'edit', title='x', detail='', docs=['d-000000000000'])['gone'], ['d-000000000000']); self.dont(400, t['id'], 'edit', title='x', detail='', docs=[self.k.documents.add(f'{i}.txt', b'x')['id'] for i in range(11)])
        said = self.p.words({**self.task(t['id'])}, str(self.at)); path = os.path.realpath(self.dir / 'documents' / menu['id'] / 'Menu plan.pdf'); self.assertIn(f'Like this\n\nRead this document first. It is a copy, only for reading:\n- {path}\n\nRead docs/PLAN.md.', said); self.assertNotIn('document', self.p.words(self.task(self.a), str(self.at)))
        self.do(t['id'], 'start'); self.until(lambda: self.agent(t['id'])); flags = self.flags(self.agent(t['id'])); self.until(lambda: any(path in x for x in self.said(self.agent(t['id'])))); rules = json.loads(Path(flags[flags.index('--settings') + 1]).read_text())['permissions']; self.assertEqual(rules, {'allow': [f"Read(/{os.path.realpath(self.dir / 'documents')}/**)"]}, 'only reading, and only there')
    def test_copies_that_nobody_has_go_after_a_week(self):
        p = self.k.documents; one, two, new = (p.add(n, b'x') for n in ('one.txt', 'two.txt', 'new.txt')); t = self.fine(f'{self.id}/tasks', rev=self.board()['rev'], title='Menu', docs=[one['id']])['project']['tasks'][-1]['id']; old = time.time() - 8 * 86400
        (p.folder / 'mine').mkdir()
        for d in (p.folder / one['id'], p.folder / two['id'], p.folder / 'mine'): os.utime(d, (old, old))
        p.sweep(); self.assertEqual([bool(p.path(x['id'])) for x in (one, two, new)], [True, False, True]); self.assertTrue((p.folder / 'mine').exists()); self.p.boards.forget(self.id); p.sweep(); self.assertTrue(p.path(one['id']), 'its board was only put aside')
    def board(self): return next(p for p in self.everything()['projects'] if p['id'] == self.id)
    def new(self, title, detail=''): return self.fine(f'{self.id}/tasks', rev=self.board()['rev'], title=title, detail=detail)['project']['tasks'][-1]['id']
    def task(self, t): return next(x for x in self.board()['tasks'] if x['id'] == t)
    def do(self, t, what, **more): return self.fine(f'{self.id}/tasks/{t}/{what}', rev=self.board()['rev'], **more)['project']
    def dont(self, status, t, what, **more): return self.no(status, f'{self.id}/tasks/{t}/{what}', rev=self.board()['rev'], **more)
    def in_col(self, t, col, seconds=6): return self.until(lambda: (x := self.task(t))['col'] == col and x, seconds)
    def agent(self, t): return self.task(t)['agent']['id']
    def begun(self, title='nap', **more): t = self.new(title); self.do(t, 'start', **more); return t
    def words(self):
        """The first message begins with the task's title, so stand-ins do what the title says."""
        real = self.p.words; p = mock.patch.object(self.p, 'words', lambda t, folder: real(t, folder).removeprefix('Task: ')); p.start(); self.addCleanup(p.stop)

    def test_adding_and_changing(self):
        self.do(self.a, 'edit', title=' Order  form 2 ', detail=' x '); t = self.task(self.a); self.assertEqual((t['title'], t['detail'], t['col'], t['agent'], t['turns']), ('Order form 2', 'x', 'todo', None, 0)); self.assertEqual(self.dont(400, self.a, 'edit', title=' ')['field'], 'title'); self.assertEqual(self.dont(400, self.a, 'edit', title='x' * 201)['field'], 'title'); self.assertEqual(self.dont(400, self.a, 'edit', title='x', detail='x' * 5001)['field'], 'detail')
        said = self.no(409, f'{self.id}/tasks', rev=1, title='x'); self.assertEqual((said['why'], len(said['project']['tasks'])), ('rev', 2)); self.do(self.a, 'remove'); self.assertEqual(self.dont(404, self.a, 'edit', title='x')['project']['id'], self.id); self.no(404, 'p-00000000/tasks', rev=1, title='x')

    def test_start_gives_the_task_to_a_new_agent(self):
        (self.h.home / 'slow-start').touch(); self.git(self.at, 'init', '-q'); self.git(self.at, 'add', '-A'); self.git(self.at, 'commit', '-qm', 'x'); t = self.new('/rm -rf "$x"; Home', 'One big photo'); now = next(x for x in self.do(t, 'start', model='haiku', mode='acceptEdits')['tasks'] if x['id'] == t)
        self.assertEqual((now['col'], now['agent']['state'], now['agent']['now'], now['from']), ('doing', 'starting', True, self.git(self.at, 'rev-parse', 'HEAD'))); i = now['agent']['id']; self.in_state(i, 'rest'); self.assertEqual(self.said(i), ['Task: /rm -rf "$x"; Home\n\nOne big photo\n\nRead docs/PLAN.md. Do only this task. Don’t commit or push. When you are done, say what you did and how to check it.'])
        f = self.flags(i); self.assertEqual(f[:2], ['--worktree', i]); self.assertEqual(f[4:], ['--permission-mode', 'acceptEdits', '--model', 'haiku', '--name', '/rm -rf "$x"; Home', '--session-id', now['agent']['sid']]); self.assertEqual(self.get(i)['conversation'], now['agent']['sid']); self.dont(409, t, 'start')
    def test_the_mode_is_asking_first(self): t = self.begun(); f = self.flags(self.agent(t)); self.assertEqual(f[f.index('--permission-mode') + 1], 'default')
    def rule(self, mode, status=200): return (self.fine if status == 200 else lambda *x, **k: self.no(status, *x, **k))(f'{self.id}/mode', rev=self.board()['rev'], mode=mode)
    def test_what_the_agents_of_a_project_may_do(self):
        self.assertIsNone(self.board()['mode']); self.do(self.a, 'start'); i = self.in_col(self.a, 'review')['agent']['id']; mode = lambda x: self.k.get(x)['mode'] if hasattr(self.k, 'get') else next(a['mode'] for a in self.k.agents() if a['id'] == x)
        self.assertEqual(mode(i), 'default'); (self.user / 'other').mkdir(); far = self.k.start(self.user / 'other', 'hi'); self.in_state(far, 'rest'); got = self.rule('auto'); self.assertEqual((got['project']['mode'], got['changed'], got['later'], got['failed']), ('auto', [{'id': i, 'was': 'default'}], [], [])); self.assertEqual((mode(i), mode(far)), ('auto', 'default'), 'only this project')
        self.do(self.b, 'start', together=True); new = self.in_col(self.b, 'review')['agent']['id']; self.assertEqual(mode(new), 'auto', 'new agents too')
        self.k.choose_mode(i, 'default'); self.assertEqual((mode(i), mode(new), self.board()['mode']), ('default', 'auto', 'auto'), 'one agent can differ'); self.k.choose_mode(i, 'plan'); self.assertEqual([x['id'] for x in self.rule('default')['changed']], [new]); self.assertEqual(mode(i), 'plan', 'one that plans goes on planning')
        for bad in ('bypassPermissions', 'dontAsk', 'plan', 5, ['auto']): self.rule(bad, 400)
        self.assertEqual(self.board()['mode'], 'default'); self.assertEqual(self.rule(None)['changed'], []); self.assertIsNone(self.board()['mode'])
    def test_a_start_that_fails_leaves_it_in_to_do(self):
        for more in ({'mode': 'bypassPermissions'}, {'model': 'gpt'}): self.dont(400, self.a, 'start', **more)
        with mock.patch.object(self.k, 'claude', ['nothing-here']): self.dont(500, self.a, 'start')
        t = self.task(self.a); self.assertEqual((t['col'], t['agent'], t['from']), ('todo', None, None))
    def test_two_clicks_start_one_agent(self): rev = self.board()['rev']; self.fine(f'{self.id}/tasks/{self.a}/start', rev=rev); self.no(409, f'{self.id}/tasks/{self.a}/start', rev=rev); self.assertEqual(len(self.k.agents()), 1)

    def test_moves_to_review_when_finished(self):
        self.words(); t = self.begun('nap'); self.until(lambda: self.task(t)['agent']['state'] == 'work'); now = self.in_col(t, 'review'); self.assertEqual((now['turns'], now['note'], now['agent']['state']), (1, 'ok', 'rest'))
    def test_not_finished_while_its_tests_run(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); a = next(a for a in self.k.agents() if a['id'] == self.agent(t)); who = {**self.task(t)['agent'], 'mark': None}; doing = {'col': 'doing', 'turns': 0, 'note': '', 'agent': who}
        self.assertNotIn('col', self.p.step(doing, who, {**a, 'testing': 1})[1]); self.assertEqual(self.p.step(doing, who, {**a, 'testing': None})[1]['col'], 'review')
    def test_a_turn_shorter_than_a_second(self): t = self.begun('Quick'); self.assertEqual(self.in_col(t, 'review')['turns'], 1)
    def test_with_no_page_open(self): t = self.begun('nap'); self.assertTrue(self.p.waiting() or self.task(t)['col'] == 'review'); self.until(lambda: self.p.boards.get(self.id)[0]['tasks'][-1]['col'] == 'review'); self.assertFalse(self.server.feed.pages); self.assertFalse(self.p.waiting()); self.assertEqual(self.task(t)['col'], 'review')
    def test_finished_while_the_helper_was_away(self): self.words(); t = self.begun('nap'); self.halt(); time.sleep(1.2); self.helper(); self.in_col(t, 'review')
    def test_stays_in_doing(self):
        self.words(); t = self.begun('ask'); self.until(lambda: self.task(t)['agent']['state'] == 'need'); time.sleep(.4); self.assertEqual(self.task(t)['col'], 'doing'); self.assertEqual(self.dont(409, t, 'move', to='todo')['why'], 'working'); self.dont(409, t, 'remove'); self.k.stop(self.agent(t))
        t = self.begun('work', together=True); i = self.agent(t); self.in_state(i, 'work'); self.k.stop(i); self.until(lambda: self.task(t)['agent']['state'] == 'stopped'); self.assertEqual(self.task(t)['col'], 'doing'); self.do(t, 'go'); self.assertEqual(self.in_col(t, 'review')['turns'], 1); self.assertEqual(self.said(i)[-1], 'Go on with this task.')
    def test_asleep_at_a_limit(self):
        self.words(); (self.h.home / 'limit.json').write_text(json.dumps({'text': "You've hit your session limit"})); t = self.begun('hit'); self.until(lambda: self.task(t)['agent']['state'] == 'asleep'); i = self.agent(t); self.assertEqual(self.task(t)['col'], 'doing'); self.dont(409, t, 'go'); self.assertEqual(self.dont(409, t, 'move', to='todo')['why'], 'asleep'); self.dont(409, t, 'remove'); self.assertEqual(self.dont(409, self.a, 'start')['why'], 'together'); self.assertEqual(len(self.said(i)), 1)
        self.k.stay_asleep(i); self.until(lambda: self.task(t)['agent']['state'] == 'limit'); self.dont(409, t, 'go'); self.k.wake_up(i); self.until(lambda: self.task(t)['agent']['state'] == 'asleep'); (self.h.home / 'reset').touch(); self.assertEqual(self.in_col(t, 'review')['turns'], 1); self.assertEqual(len(self.said(i)), 1)
    def test_no_new_task_for_a_sleeping_agent(self):
        i = self.k.start(self.at, 'hit it'); self.until(lambda: self.get(i)['asleep']); self.assertIn('asleep', self.dont(409, self.a, 'start', agent=i)['error'])
    def test_stays_in_doing_with_a_working_sub_agent(self):
        from tests.fixtures import bot, you
        (self.h.home / 'slow-start').touch(); t = self.begun('Quick'); sid = self.task(t)['agent']['sid']; base = self.h.home / 'projects/slug' / sid / 'subagents'; base.mkdir(parents=True); (base / 'agent-a1.meta.json').write_text('{}'); (base / 'agent-a1.jsonl').write_text(json.dumps(you('Go', origin=None)) + '\n')
        self.until(lambda: self.said(self.agent(t))); time.sleep(.5); self.assertEqual((self.task(t)['col'], self.task(t)['agent']['state']), ('doing', 'work'))
        with open(base / 'agent-a1.jsonl', 'a') as f: f.write(json.dumps(bot('Done')) + '\n')
        self.in_col(t, 'review')

    def test_send_back(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); self.assertEqual(self.dont(400, t, 'back', text=' ')['field'], 'text'); got = self.do(t, 'back', text='nap Too small'); self.assertEqual(next(x for x in got['tasks'] if x['id'] == t)['col'], 'doing'); time.sleep(.3); self.assertEqual(self.task(t)['col'], 'doing'); self.assertEqual(self.in_col(t, 'review')['turns'], 2); self.assertEqual(self.said(self.agent(t))[-1], 'nap Too small'); self.dont(409, self.a, 'back', text='x')
    def test_send_back_to_a_closed_agent(self):
        t = self.begun('Quick'); old = self.in_col(t, 'review')['agent']; self.k.remove(old['id']); self.until(lambda: self.task(t)['agent']['state'] == 'closed'); self.assertEqual(self.task(t)['col'], 'review'); self.do(t, 'back', text='Too small'); now = self.in_col(t, 'review'); self.until(lambda: self.task(t)['turns'] == 2); self.assertEqual(now['agent']['sid'], old['sid']); self.assertNotEqual(now['agent']['id'], old['id']); self.assertIn('Too small', self.said(now['agent']['id']))
    def test_a_message_in_the_chat_brings_it_back_to_doing(self): t = self.begun('Quick'); self.in_col(t, 'review'); self.k.send(self.agent(t), 'nap'); self.in_col(t, 'doing'); self.assertEqual(self.in_col(t, 'review')['turns'], 2)
    def test_the_usual_model(self):
        """One for every project, one for this project, and what you choose yourself goes first."""
        m = self.k.models_of; t = self.begun('Quick'); at = os.path.realpath(self.get(self.agent(t))['folder']); home = self.k.home; self.until(lambda: [*home.glob('argv-*')])
        def run(**o): was = {*home.glob('argv-*')}; self.k.start(at, 'Quick', copy=False, **o); self.until(lambda: {*home.glob('argv-*')} - was); flags = json.loads(({*home.glob('argv-*')} - was).pop().read_text()); return flags[flags.index('--model') + 1] if '--model' in flags else None
        self.assertIsNone(run()); m.choose(None, 'haiku'); self.assertEqual(run(), 'haiku'); self.until(lambda: all(a['state'] == 'rest' for a in self.k.crew(at)))
        r = m.choose(at, 'opus'); self.assertEqual((r['model'], r['usual'], r['failed'], len(r['changed'])), ('opus', 'haiku', [], 3)); self.assertEqual({a['model'] for a in self.k.crew(at)}, {'Opus 5.6'})
        self.assertEqual(run(), 'opus'); self.assertEqual(run(model='sonnet'), 'sonnet'); m.choose(at, None); self.assertEqual(run(), 'haiku'); self.assertRaises(Refused, m.choose, None, 'gpt'); self.assertEqual(type(m)(self.k).every, 'haiku')
    def test_another_model_moves_nothing(self): t = self.begun('Quick'); i = self.agent(t); self.in_col(t, 'review'); self.k.choose_model(i, 'sonnet'); time.sleep(.5); self.assertEqual((self.task(t)['col'], self.task(t)['turns']), ('review', 1))
    def test_only_a_person_moves_to_done(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); time.sleep(.5); self.assertEqual(self.task(t)['col'], 'review'); self.do(t, 'move', to='done'); self.k.send(self.agent(t), 'more'); self.until(lambda: len(self.said(self.agent(t))) == 2); time.sleep(.4); self.assertEqual(self.task(t)['col'], 'done'); self.dont(400, t, 'move', to='doing'); self.do(t, 'move', to='review'); time.sleep(.4); self.assertEqual(self.task(t)['col'], 'review')
        self.do(t, 'move', to='todo'); x = self.task(t); self.assertEqual((x['agent'], x['note'], x['turns']), (None, '', 0)); self.dont(409, t, 'move', to='review'); self.do(t, 'move', to='done')

    def test_give_it_to_a_resting_agent(self):
        t = self.begun('Quick'); i = self.agent(t); self.in_col(t, 'review'); self.do(self.a, 'start', agent=i); self.assertEqual(self.in_col(self.a, 'review')['agent']['id'], i); self.assertEqual((self.task(t)['col'], self.task(t)['turns'], self.task(t)['agent']['now'], self.task(self.a)['agent']['now']), ('review', 1, False, True)); self.assertEqual(len(self.k.agents()), 1)
        self.do(t, 'back', text='nap again'); self.assertEqual((self.task(t)['agent']['now'], self.task(self.a)['agent']['now']), (True, False)); self.in_col(t, 'review'); self.assertEqual(self.task(self.a)['col'], 'review')
    def who(self): got, data = self.call('GET', f'/projects/{self.id}/agents'); self.assertEqual(got, 200, data); return {a['id']: a for a in data['agents']}, data['best']
    def test_who_can_do_the_next_task(self):
        self.assertEqual(self.who(), ({}, None)); t = self.begun('Quick'); i = self.agent(t); self.in_col(t, 'review'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['left'], all[i]['tidy'], best), (True, 'review', False, i), 'it has nothing to do, so no new one is needed')
        self.do(t, 'move', to='done'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['left'], all[i]['tidy'], best), (True, None, True, i)); self.words(); w = self.new('work'); self.do(w, 'start', agent=i); self.in_state(i, 'work'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['tidy'], all[i]['task'], best), (False, False, 'work', None))
        other = self.user / 'other'; other.mkdir(); j = self.k.start(other, 'hi'); self.in_state(j, 'rest'); self.assertEqual(list(self.who()[0]), [i], 'only this folder'); self.assertEqual(self.call('GET', '/projects/p-00000000/agents')[0], 404)
    def test_an_agent_without_a_task_is_never_tidied_up(self): i = self.k.start(self.at, 'hi'); self.in_state(i, 'rest'); all, best = self.who(); self.assertEqual((all[i]['tidy'], best), (False, i))
    def test_one_with_room_and_nothing_left_comes_first(self):
        i = self.k.start(self.at, 'hi'); self.in_state(i, 'rest'); real = self.k.agents
        with mock.patch.object(self.k, 'agents', lambda: [{**a, 'context': {'percent': 75}} for a in real()]): all, best = self.who()
        self.assertEqual((all[i]['free'], all[i]['percent'], best), (True, 75, i), 'rather a full chat than a new agent')
        t = self.begun('Quick'); j = self.agent(t); self.in_col(t, 'review'); real = self.k.agents
        def with_(**by): return mock.patch.object(self.k, 'agents', lambda: [{**a, 'context': {'percent': by['i' if a['id'] == i else 'j']}} for a in real()])
        with with_(i=40, j=5): self.assertEqual(self.who()[1], i, 'j still has something in Review')
        with with_(i=75, j=5): self.assertEqual(self.who()[1], i, 'a full chat, but nothing left')
    def test_tasks_wait_for_their_agent(self):
        self.words(); t = self.begun('nap'); i = self.agent(t); self.in_state(i, 'work'); self.do(self.a, 'wait', agent=i); self.do(self.b, 'wait', agent=i); self.assertEqual((self.task(self.a)['wait'], self.task(self.a)['col']), ({'id': i, 'name': 'nap'}, 'todo'))
        self.in_col(self.a, 'review', 12); now = self.in_col(self.b, 'review', 12); self.assertEqual((now['agent']['id'], now['wait'], len(self.k.agents())), (i, None, 1)); self.assertEqual([x.split('\n')[0] for x in self.said(i)], ['nap', 'Order form', 'Price list'])
    def test_one_that_asks_you_something_gets_no_task(self):
        self.words(); t = self.begun('offer'); i = self.agent(t); self.in_col(t, 'review'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['asks'], all[i]['tidy'], best), (False, True, False, None)); self.assertIn('asked you something', self.dont(409, self.a, 'start', agent=i)['error']); self.assertEqual(self.task(self.a)['col'], 'todo')
        self.do(self.a, 'wait', agent=i); time.sleep(.6); self.assertEqual((self.task(self.a)['col'], self.task(self.a)['wait']['id'], self.said(i)), ('todo', i, self.said(i)[:1]), 'it waits for your answer'); self.k.send(i, 'Yes please'); self.until(lambda: [x.split('\n')[0] for x in self.said(i)][1:] == ['Yes please', 'Order form'])
    def test_a_question_is_settled_when_you_say_done(self):
        self.words(); t = self.begun('offer'); i = self.agent(t); self.in_col(t, 'review'); self.do(t, 'move', to='done'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['asks'], best), (True, False, i))
    def test_a_settled_question_stays_settled_without_its_task(self):
        self.words(); t = self.begun('offer'); i = self.agent(t); self.in_col(t, 'review'); self.do(t, 'move', to='done'); self.do(t, 'remove'); all, best = self.who(); self.assertEqual((all[i]['free'], all[i]['asks'], best), (True, False, i))
    def test_back_to_review_opens_the_question_again(self):
        self.words(); t = self.begun('offer'); i = self.agent(t); self.in_col(t, 'review'); self.do(t, 'move', to='done'); self.do(t, 'move', to='review'); self.assertTrue(self.who()[0][i]['asks'])
    def test_a_new_question_counts_after_an_old_done(self):
        self.words(); i = self.k.start(self.at, 'hi'); self.in_state(i, 'rest'); self.k.finish(i, True); self.assertEqual(self.who()[1], i); self.k.send(i, 'offer'); self.until(lambda: (a := next(a for a in self.k.agents() if a['id'] == i))['state'] == 'rest' and a['result'] and a['result']['needs'])
        self.assertEqual((self.who()[0][i]['asks'], self.who()[1]), (True, None)); self.k.finish(i, True); self.assertEqual((self.who()[0][i]['asks'], self.who()[1]), (False, i), 'that one is settled too')
    def test_waiting_goes_on_without_a_page(self): self.words(); t = self.begun('nap'); i = self.agent(t); self.do(self.a, 'wait', agent=i); self.assertTrue(self.p.waiting()); self.helper(); self.assertEqual(self.task(self.a)['wait']['id'], i); self.in_col(self.a, 'review', 12)
    def test_a_stopped_agent_is_not_done(self):
        self.words(); t = self.begun('work'); i = self.agent(t); self.in_state(i, 'work'); self.do(self.a, 'wait', agent=i); self.k.stop(i); self.until(lambda: self.task(t)['agent']['state'] == 'stopped'); time.sleep(.5); self.assertEqual((self.task(self.a)['col'], self.task(self.a)['wait']['id']), ('todo', i))
        self.do(self.a, 'wait', agent=None); self.assertIsNone(self.task(self.a)['wait']); self.do(self.a, 'wait', agent=i); self.k.tmux.kill(i); now = self.until(lambda: (x := self.task(self.a))['wait'] is None and x); self.assertEqual(now['col'], 'todo'); self.assertIn('has closed', now['note'])
    def test_waiting_for_the_wrong_one(self):
        self.dont(404, self.a, 'wait', agent='koi-000000'); other = self.user / 'other'; other.mkdir(); j = self.k.start(other, 'hi'); self.in_state(j, 'rest'); self.assertIn('another folder', self.dont(409, self.a, 'wait', agent=j)['error']); t = self.begun('Quick'); self.in_col(t, 'review'); self.dont(409, t, 'wait', agent=self.agent(t))
    def test_a_waiting_task_that_cannot_start_says_why(self):
        self.words(); t = self.begun('nap'); i = self.agent(t); self.in_state(i, 'work'); self.do(self.a, 'wait', agent=i); self.k.tmux.paste(i, 'mine'); now = self.until(lambda: (x := self.task(self.a))['note'] and x, 12); self.assertEqual((now['col'], now['wait'], now['agent']), ('todo', None, None))
    def test_a_removed_task_comes_back_as_it_was(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); was = self.board()['tasks']; self.do(t, 'remove'); self.assertEqual(len(self.board()['tasks']), len(was) - 1); self.do(t, 'restore'); self.assertEqual(self.board()['tasks'], was); self.dont(404, t, 'restore')
        self.do(self.a, 'remove'); self.do(self.a, 'restore'); self.assertEqual(self.board()['tasks'], was, 'also its place'); self.words(); w = self.new('work'); self.do(w, 'start', together=True); self.until(lambda: self.task(w)['agent']['state'] == 'work'); self.assertEqual(self.dont(409, w, 'remove')['why'], 'working')
    def test_your_own_order(self):
        c = self.new('Contact page'); order = lambda: [t['id'] for t in self.board()['tasks'] if t['col'] == 'todo']; self.assertEqual(order(), [self.a, self.b, c]); self.do(c, 'order', before=self.a); self.assertEqual(order(), [c, self.a, self.b]); self.do(c, 'order', before=None); self.assertEqual(order(), [self.a, self.b, c]); self.do(c, 'order', before=c); self.assertEqual(order(), [self.a, self.b, c])
        self.dont(404, c, 'order', before='t-000000'); self.assertEqual(order(), [self.a, self.b, c]); self.helper(); self.assertEqual(order(), [self.a, self.b, c])
    def test_an_agent_that_was_there_before_its_board(self):
        at = self.user / 'mine'; at.mkdir(); i = self.k.start(at, 'hi', name='Login page'); self.in_state(i, 'rest'); j = self.k.start(at, 'work', name='Slow one'); self.in_state(j, 'work'); self.h.session(cwd=str(at)); p = self.fine('open', folder='~/mine', agents=True)['project']; by = lambda: {t['title']: t for t in next(x for x in self.everything()['projects'] if x['id'] == p['id'])['tasks']}
        self.until(lambda: by()['Login page']['col'] == 'review'); self.assertEqual({k: (t['col'], t['agent']['id']) for k, t in by().items()}, {'Login page': ('review', i), 'Slow one': ('doing', j)}); self.assertEqual(self.said(i), ['hi'], 'nothing was typed'); self.fine('open', folder='~/mine', agents=True); self.assertEqual(len(by()), 2, 'not twice')
    def test_taking_one_more_agent_in(self):
        i = self.k.start(self.at, 'hi', name='Login page'); self.in_state(i, 'rest'); self.fine(f'{self.id}/adopt', rev=self.board()['rev'], agent=i); t = next(t for t in self.board()['tasks'] if t['title'] == 'Login page'); self.assertEqual(self.in_col(t['id'], 'review')['agent']['id'], i); self.assertIn('already', self.no(409, f'{self.id}/adopt', rev=self.board()['rev'], agent=i)['error'])
        other = self.user / 'other'; other.mkdir(); j = self.k.start(other, 'hi'); self.in_state(j, 'rest'); self.assertIn('another folder', self.no(409, f'{self.id}/adopt', rev=self.board()['rev'], agent=j)['error']); self.no(404, f'{self.id}/adopt', rev=self.board()['rev'], agent='koi-000000'); self.assertEqual(self.no(409, f'{self.id}/adopt', rev=1, agent=i)['why'], 'rev')
    def test_an_agent_has_one_current_task(self):
        self.words(); t = self.begun('Quick'); i = self.agent(t); self.in_col(t, 'review'); w = self.new('work'); self.do(w, 'start', agent=i); self.in_state(i, 'work'); self.dont(409, self.a, 'start', agent=i, together=True); self.assertIn('works on work now', self.dont(409, t, 'back', text='x')['error']); self.dont(404, self.a, 'start', agent='koi-000000')
        other = self.user / 'other'; other.mkdir(); j = self.k.start(other, 'hi'); self.in_state(j, 'rest'); self.assertIn('another folder', self.dont(409, self.a, 'start', agent=j)['error'])
    def test_a_message_that_does_not_arrive_puts_the_task_back(self):
        t = self.begun('Quick'); i = self.agent(t); self.in_col(t, 'review'); self.k.tmux.paste(i, 'mine'); time.sleep(.3); self.assertEqual(self.dont(409, t, 'back', text='x')['why'], 'draft'); self.assertEqual(self.task(t)['col'], 'review'); self.dont(409, self.a, 'start', agent=i); self.assertEqual((self.task(self.a)['col'], self.task(self.a)['agent']), ('todo', None))
    def test_second_agent_in_a_folder_needs_together(self):
        self.words(); t = self.begun('work'); i = self.agent(t); self.in_state(i, 'work'); said = self.dont(409, self.a, 'start'); self.assertEqual((said['why'], said['agents']), ('together', [{'id': i, 'name': 'work', 'task': t}])); self.assertIn('work is still being worked on', said['error']); self.do(self.a, 'start', together=True); self.assertEqual(len(self.k.agents()), 2)
    def test_agents_started_elsewhere_count_too(self): self.h.session(cwd=str(self.at)); self.assertEqual(self.dont(409, self.a, 'start')['why'], 'together')

    def test_after_a_computer_restart(self):
        self.words(); t = self.begun('work'); i = self.agent(t); self.in_state(i, 'work'); sid = self.task(t)['agent']['sid']; self.halt(); self.k.tmux.run('kill-server'); self.until(lambda: not koi_alive(self.h.home)); self.helper()
        now = self.until(lambda: (x := self.task(t))['agent']['state'] == 'closed' and x['note'] and x); self.assertEqual((now['col'], now['note']), ('doing', 'work')); self.do(t, 'go'); now = self.in_col(t, 'review'); self.assertEqual(now['agent']['sid'], sid); f = self.flags(now['agent']['id']); self.assertEqual(f[f.index('--resume') + 1], sid)
    def test_go_on_when_nothing_was_ever_said(self):
        (self.h.home / 'ask-trust').touch(); t = self.begun('Quick'); i = self.agent(t); self.until(lambda: self.task(t)['agent']['state'] == 'need'); self.k.tmux.kill(i); self.until(lambda: self.task(t)['agent']['state'] == 'closed'); (self.h.home / 'ask-trust').unlink(); self.do(t, 'go'); self.in_col(t, 'review'); self.assertTrue(self.said(self.agent(t))[0].startswith('Task: Quick'))
    def test_back_to_to_do(self): self.words(); t = self.begun('work'); i = self.agent(t); self.in_state(i, 'work'); self.k.stop(i); self.until(lambda: self.task(t)['agent']['state'] == 'stopped'); self.do(t, 'move', to='todo'); self.assertIsNone(self.task(t)['agent']); self.assertIsNotNone(self.get(i))
    def test_removing_an_agent_keeps_the_task(self): t = self.begun('Quick'); self.in_col(t, 'review'); self.do(t, 'move', to='done'); self.k.remove(self.agent(t)); self.until(lambda: self.task(t)['agent']['state'] == 'closed'); self.assertEqual((self.task(t)['col'], self.task(t)['agent']['name']), ('done', 'Quick'))
    def test_the_tasks_of_a_removed_agent_go_with_it(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); self.do(t, 'move', to='done'); i = self.agent(t); other = self.begun('Other', together=True); self.in_col(other, 'review'); a = self.get(i); ids = lambda: [x['id'] for x in self.board()['tasks']]
        self.k.remove(i); self.p.let_go(a, [t, other, self.a, 't-000000'], None); self.assertEqual(ids(), [self.a, self.b, other], 'only its own, whatever the page says')
        a = self.get(self.agent(other)); self.k.remove(a['id']); self.p.let_go(a, [], None); self.assertEqual(ids(), [self.a, self.b, other], 'a question that named none removes none'); self.p.let_go(a, None, 7); self.assertEqual(len(ids()), 3)
    def test_the_last_agent_can_take_the_project_along(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); a = self.get(self.agent(t)); new = self.new('Written a moment ago'); self.k.remove(a['id']); self.p.let_go(a, [t, self.a, self.b], self.id); self.assertEqual([x['id'] for x in self.board()['tasks']], [new], 'what the question did not name stays')
        self.p.let_go(a, [new], self.id); self.assertNotIn(self.id, [p['id'] for p in self.everything()['projects']]); self.assertTrue(self.at.is_dir()); self.assertTrue(list((self.p.boards.folder / 'forgotten').glob(f'{self.id}.*')), 'put aside, not deleted')
    def test_taking_the_project_along_leaves_work_alone(self):
        self.words(); t = self.begun('Quick'); self.in_col(t, 'review'); a = self.get(self.agent(t)); w = self.new('work'); self.do(w, 'start', together=True, agent=None); self.in_state(self.agent(w), 'work'); self.k.remove(a['id']); self.p.let_go(a, [t, self.a, self.b, w], self.id); self.assertEqual([x['id'] for x in self.board()['tasks']], [w])
    def test_an_agent_goes_with_its_last_task(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); i = self.agent(t); self.p.remove_with(i, [t]); self.assertEqual([x['id'] for x in self.board()['tasks']], [self.a, self.b]); self.assertIsNone(self.get(i)); self.assertTrue(self.at.is_dir()); self.no_agent(i, [self.a])
    def test_an_agent_with_another_task_stays(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); i = self.agent(t); self.do(t, 'move', to='done'); self.do(self.a, 'start', agent=i); self.in_col(self.a, 'review')
        self.assertIn('another task', str(self.stays(i, [self.a]))); self.assertEqual(len(self.board()['tasks']), 3, 'nothing is removed by halves'); self.p.remove_with(i, [self.a, t]); self.assertIsNone(self.get(i)); self.assertEqual([x['id'] for x in self.board()['tasks']], [self.b])
    def test_an_agent_that_a_task_waits_for_stays(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); i = self.agent(t); self.p.set(self.id, self.a, wait={'id': i, 'sid': self.task(t)['agent']['sid'], 'name': 'Quick'}); self.p.due = []
        with mock.patch.object(self.p, 'start', side_effect=Refused(409, 'not now')), mock.patch.object(self.p, 'go_on'): self.assertIn('another task', str(self.stays(i, [t])))
    def test_a_working_agent_stays_with_its_task(self):
        self.words(); t = self.begun('work'); i = self.agent(t); self.in_state(i, 'work'); self.assertIn('still working', str(self.stays(i, [t]))); self.assertEqual(len(self.board()['tasks']), 3)
    def test_agents_go_with_their_project(self):
        self.words(); t = self.begun('Quick'); self.in_col(t, 'review'); i = self.agent(t); free = self.k.start(self.at, 'hi'); self.in_state(free, 'rest'); unnamed = self.k.start(self.at, 'hi'); self.in_state(unnamed, 'rest'); w = self.new('work'); self.do(w, 'start', together=True, agent=None); j = self.agent(w); self.in_state(j, 'work')
        other = self.user / 'other'; other.mkdir(); far = self.k.start(other, 'hi'); self.in_state(far, 'rest')
        self.assertEqual(sorted(self.fine(f'{self.id}/forget', agents=[i, free, j, far, 'koi-000000', 7])['removed']), sorted([i, free]), 'not the one that works, and none from elsewhere')
        self.assertEqual({a['id'] for a in self.k.agents()}, {unnamed, j, far}, 'the question did not name one of them'); self.assertNotIn(self.id, [p['id'] for p in self.everything()['projects']]); self.assertTrue((self.at / 'docs/PLAN.md').exists())
    def test_an_agent_of_two_projects_stays(self):
        t = self.begun('Quick'); self.in_col(t, 'review'); i = self.agent(t); other = self.user / 'other'; other.mkdir(); o = self.fine('open', folder='~/other')['project']['id']; mine = self.task(t)['agent']
        self.p.boards.add('Third', self.user / 'third', None, [{'title': 'Elsewhere', 'detail': ''}], 'p-00000003'); self.p.boards.change('p-00000003', board.ANY, lambda d: d['tasks'][0].update(col='done', agent={'id': i, 'sid': mine['sid'], 'name': 'Quick', 'mark': None, 'now': False}))
        self.assertEqual(self.fine(f'{self.id}/forget', agents=[i])['removed'], []); self.assertIsNotNone(self.get(i)); self.assertNotIn(self.id, [p['id'] for p in self.everything()['projects']]); self.assertEqual(self.fine(f'{o}/forget')['removed'], [], 'an older page names nobody')
    def stays(self, i, tasks):
        with self.assertRaises(Refused) as e: self.p.remove_with(i, tasks)
        self.assertIsNotNone(self.get(i)); return e.exception
    def no_agent(self, i, tasks):
        with self.assertRaises(Refused): self.p.remove_with(i, tasks)
        self.assertEqual(len(self.board()['tasks']), 2)
    def test_agents_know_their_task(self): t = self.begun('Quick'); self.in_col(t, 'review'); a = self.k.agents(); self.p.news(a); self.assertEqual((a[0]['task'], a[0]['draft']), ({'project': self.id, 'id': t, 'title': 'Quick'}, None))

    def test_a_moved_folder(self):
        self.at.rename(self.user / 'shop2'); p = self.board(); self.assertEqual((p['trouble']['why'], len(p['tasks'])), ('moved', 2)); self.assertEqual(self.dont(404, self.a, 'start')['why'], 'moved'); self.do(self.a, 'edit', title='Still works'); self.assertEqual(self.no(404, f'{self.id}/find', folder='~/shop')['field'], 'folder'); self.assertEqual(self.no(403, f'{self.id}/find', folder='/etc')['field'], 'folder'); p = self.fine(f'{self.id}/find', folder='~/shop2')['project']; self.assertEqual((p['label'], p['trouble']), ('~/shop2', None))
        (self.user / 'more').mkdir(); other = self.fine('open', folder='~/more')['project']['id']; self.assertEqual(self.no(409, f'{other}/find', folder='~/shop2')['project']['id'], self.id)
    def test_rebuild_reads_the_plan(self):
        self.assertIn('leaves it', self.no(409, f'{self.id}/rebuild')['error']); f = self.dir / 'projects' / f'{self.id}.json'; f.write_text('x'); f.with_name(f.name + '.bak').write_text('x'); self.helper(); p = self.board(); self.assertEqual((p['trouble']['why'], p['tasks'], p['name'], p['plan']), ('broken', [], 'shop', True)); self.no(409, f'{self.id}/tasks', rev=0, title='x')
        p = self.fine(f'{self.id}/rebuild')['project']; self.assertEqual((p['trouble'], [(t['title'], t['col']) for t in p['tasks']]), (None, [('Home page', 'todo'), ('Photo gallery', 'todo')])); self.assertEqual((self.at / 'docs/PLAN.md').read_text(), PLAN)
    def test_the_page_opens_while_koi_still_reads(self):
        """Koi's own look at the boards begins first, and a page asks in the middle of it."""
        load = board.load; began = threading.Event()
        def slow(*x): began.set(); time.sleep(.4); return load(*x)
        with mock.patch.object(board, 'load', slow): self.helper(); self.assertTrue(began.wait(9)); self.assertEqual(self.board()['name'], 'shop')
    def test_an_earlier_save(self): f = self.dir / 'projects' / f'{self.id}.json'; f.write_text('x'); self.helper(); p = self.board(); self.assertEqual((p['trouble']['why'], len(p['tasks'])), ('earlier', 1)); self.new('More'); self.helper(); self.assertEqual(self.board()['trouble']['why'], 'earlier'); self.assertIsNone(self.fine(f'{self.id}/seen')['project']['trouble'])

    def test_opening_a_folder_changes_nothing_in_it(self):
        at = self.user / 'mine'; at.mkdir(); (at / 'a').write_text('a'); before = at.stat().st_mtime_ns; look = self.fine('look', folder='~/mine'); self.assertEqual(look, {'folder': '~/mine', 'git': False, 'project': None, 'brings': {'claude': [], 'mcp': False, 'instructions': False, 'submodules': []}, 'working': []}); got = self.post('open', folder='~/mine'); self.assertEqual((got[0], got[1]['agent'], got[1]['project']['name']), (201, None, 'mine')); again = self.post('open', folder='~/mine/'); self.assertEqual((again[0], again[1]['project']['id']), (200, got[1]['project']['id'])); self.assertEqual((at.stat().st_mtime_ns, len(list(at.iterdir()))), (before, 1))
        for folder, status in (('~/nope', 404), ('/etc', 403), ('~', 403), ('~/mine/a', 409)): self.assertEqual(self.no(status, 'open', folder=folder)['field'], 'folder')
    def test_opening_with_a_first_task(self):
        (self.user / 'mine').mkdir(); got = self.fine('open', folder='~/mine', task='Show the tide\non the first page', kind='website'); t = got['project']['tasks'][0]; self.assertEqual((t['title'], t['detail'], t['agent']['id'], got['project']['kind']), ('Show the tide', 'on the first page', got['agent'], 'website')); self.assertEqual(self.get(got['agent'])['kind'], 'website')
    def test_opening_that_fails_makes_nothing(self):
        (self.user / 'mine').mkdir(); self.no(400, 'open', folder='~/mine', task='x', model='gpt'); self.assertEqual(len(self.everything()['projects']), 1); self.h.session(cwd=str(self.at)); self.assertEqual(self.no(409, 'open', folder='~/shop', task='x')['why'], 'together'); self.assertEqual(len(self.board()['tasks']), 2)
    def test_foreign_settings_run_nothing(self):
        from tests.gitbox import Box
        at = self.user / 'foreign'; at.mkdir(); self.git(at, 'init', '-q'); (at / 'a').write_text('a'); self.git(at, 'add', '-A'); self.git(at, 'commit', '-qm', 'x'); box = Box.__new__(Box); box.root, box.fired = self.user / 'box', self.user / 'fired'; box.root.mkdir(); box.hostile(at); box.ran()
        self.fine('look', folder='~/foreign'); p = self.fine('open', folder='~/foreign')['project']; self.everything(); self.fine(f"{p['id']}/tasks", rev=p['rev'], title='Quick'); p = self.everything()['projects'][0]; (self.h.home / 'needs-trust').touch(); self.fine(f"{p['id']}/tasks/{p['tasks'][0]['id']}/start", rev=p['rev']); self.until(lambda: any(a['ask'] for a in self.k.agents())); time.sleep(.3); self.assertEqual(box.ran(), [], 'Koi itself, up to the question if you trust this folder')
        self.git(at, 'worktree', 'add', '-q', '-b', 'worktree-koi-aaaaaa', '.claude/worktrees/koi-aaaaaa'); (at / '.claude/worktrees/koi-aaaaaa/a').write_text('b'); box.ran()  # Claude Code makes the copy with plain git, in a folder that you trust
        self.h.session(cwd=str(at / '.claude/worktrees/koi-aaaaaa'), status='idle'); a = next(a for a in self.k.agents() if a['copy']); id = p['review']; time.sleep(.3)
        for path in (f"/agents/{a['id']}/changes", f'/projects/{id}/copies', f'/projects/{id}/undone'): self.assertEqual(self.call('GET', path)[0], 200, path)
        for path, body in (('commit', {'agent': a['id']}), ('merge', {'agent': a['id']}), ('undo', {'agent': a['id']}), ('copies/koi-aaaaaa', {})): self.assertEqual(self.call('POST', f'/projects/{id}/{path}/look', body)[0], 200, path)
        self.assertEqual(box.ran(), [], 'looking at an agent in its own copy')


def koi_alive(home): import koi; return koi.scan(home)

if __name__ == '__main__': unittest.main()
