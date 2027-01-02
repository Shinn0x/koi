import json, os, subprocess, sys, time
from pathlib import Path
from unittest import mock
HERE = Path(__file__).parent; sys.path.insert(0, str(HERE.parent / 'helper'))
import koi, leaks, repo, run
from tests import test_copies
from tests.test_leaks import AWS
from tests.pace import SLOW

README = '# Shop\n\nA small shop for harbor photos.\n\n## How to run it\n\n```\npython3 shop.py\n```\n'


class Case(test_copies.Case):
    def setUp(self):
        super().setUp(); leaks._done.clear(); self.at = self.shop(files={'cart.js': 'a\n', 'README.md': README, '.gitignore': '.env\nout/\n'}); self.id = self.fine('open', folder='~/shop')['project']['id']; self.heard = []; self.k.reviews.tell = lambda kind, data: self.heard.append((kind, json.loads(json.dumps(data))))
    def base(self): return f'/projects/{self.id}'
    def rev(self): return self.board()['rev']
    def board(self): return next(p for p in self.everything()['projects'] if p['id'] == self.id)
    def view(self): return self.get_(f'{self.base()}/check')
    def one(self, key, view=None): return next(c for c in (view or self.view())['checks'] if c['key'] == key)
    def signs(self): return {c['key']: c['is'] for c in self.view()['checks']}
    def add(self, title, to=None):
        t = self.fine(f'{self.id}/tasks', rev=self.rev(), title=title, detail='')['project']['tasks'][-1]['id']
        if to: self.fine(f'{self.id}/tasks/{t}/move', rev=self.rev(), to=to)
        return t
    def command(self, cmd): self.ask(f"/projects/{self.view()['review']}/commands", kind='test', cmd=cmd)
    def check(self, **more): self.ask(f'{self.base()}/check', 202, **more); return self.done()
    def done(self): return self.until(lambda: not (v := self.view())['now'] and v, 15)
    def all_fine(self): self.add('Home page', 'done'); self.command('echo "# pass 3"'); return self.check()
    def online(self, at=None):
        """A GitHub in a folder, with an empty private repository, and the project's address set to it."""
        self.hub = self.user / 'hub'; tools = self.user / 'bin'; self.there = self.hub / 'repos/kim/shop.git'; self.there.mkdir(parents=True); tools.mkdir(); self.git(self.there, 'init', '-q', '--bare'); (self.hub / 'signed-in').touch(); p = mock.patch.dict(os.environ, {'PATH': f"{tools}:{os.environ['PATH']}", 'GH_FAKE': str(self.hub)}); p.start(); self.addCleanup(p.stop)
        for name, file in (('gh', 'fake_gh.py'), ('fake-ssh', 'fake_ssh.py')): (tools / name).write_text(f'#!/bin/sh\nexec {sys.executable} {HERE / file} "$@"\n'); (tools / name).chmod(0o755)
        self.git(self.user, 'config', '--global', 'core.sshCommand', str(tools / 'fake-ssh')); self.git(self.at, 'remote', 'add', 'origin', 'git@github.com:kim/shop.git')

    def files(self): return {str(p.relative_to(self.at)): (p.stat().st_mtime_ns, p.read_bytes()) for p in self.at.rglob('*') if p.is_file() and p.name != 'index'}


class Checks(Case):
    def test_all_five_from_not_known_to_fine(self):
        self.assertEqual(self.signs(), {'tasks': 'huh', 'tests': 'huh', 'secrets': 'huh', 'readme': 'ok', 'committed': 'ok'}); v = self.all_fine(); self.assertEqual({c['is'] for c in v['checks']}, {'ok'}, v); self.assertIsNone(v['why'])
        self.until(lambda: [d['now'] for k, d in self.heard if k == 'check'][-3:] == ['tests', 'secrets', None]); self.assertTrue(any(k == 'runState' and d['kind'] == 'test' for k, d in self.heard)); self.put(self.at, {'cart.js': 'b\n'}); self.assertEqual(self.signs(), {'tasks': 'ok', 'tests': 'old', 'secrets': 'old', 'readme': 'ok', 'committed': 'fix'})
    def test_results_survive_a_restart(self): self.all_fine(); self.helper(); self.assertEqual(set(self.signs().values()), {'ok'})
    def test_only_one_check_at_a_time_and_stop(self):
        self.command('echo x >>"$HOME/count"; sleep 30'); self.ask(f'{self.base()}/check', 202); self.ask(f'{self.base()}/check', 202); self.until(lambda: (self.user / 'count').exists()); self.assertEqual(self.view()['now'], 'tests'); began = time.time(); self.ask(f'{self.base()}/check/stop'); self.done(); self.assertLess(time.time() - began, 8 * SLOW)
        self.assertEqual((self.user / 'count').read_text(), 'x\n'); self.assertIn('stopped', self.one('tests')['text']); self.assertIn('hasn’t looked', self.one('secrets')['text'])
    def test_a_test_of_an_agents_copy_does_not_count(self):
        mine = self.by_hand(self.at); a = self.watched(mine); self.command('sleep .5; pwd >>"$HOME/where"; echo "# pass 1"'); self.ask(f"/projects/{self.view()['review']}/runs/test", 202, agent=a['id']); self.check(); self.assertEqual((self.user / 'where').read_text().split(), [str(mine), str(self.at)]); self.assertEqual(self.one('tests')['is'], 'ok')
    def test_open_work_names_the_agent(self): mine = self.by_hand(self.at); self.put(mine, {'cart.js': 'x\n'}); a = self.watched(mine); c = self.one('committed'); self.assertEqual((c['is'], c['do'], c['agent']), ('fix', 'review', a['id'])); self.assertIn(a['name'], c['text'])
    def test_a_key_is_marked_and_never_shown(self):
        self.save(self.at, {'k.py': f'x = "{AWS}"\n'}); v = self.check(only=['secrets']); c = self.one('secrets', v); self.assertEqual((c['is'], c['places'][0]['file'], c['places'][0]['line']), ('fix', 'k.py', 1)); m = self.get_(f'{self.base()}/check/secrets/message'); self.assertIn('k.py, line 1', m['text'])
        self.ask(f'{self.base()}/check/secrets/mark', 400, place='none', **{'as': 'off'}); v = self.ask(f'{self.base()}/check/secrets/mark', place=c['places'][0]['key'], **{'as': 'off'}); self.assertEqual(self.one('secrets', v)['is'], 'you'); said = json.dumps([v, m, self.heard, self.get_(f'{self.base()}/summary')]); self.assertNotIn(AWS, said)
        for f in self.dir.rglob('*'): self.assertFalse(f.is_file() and AWS.encode() in f.read_bytes(), f)
    def test_what_is_refused(self): self.get_('/projects/p-00000000/check', 404); self.get_(f'{self.base()}/check/tasks/message', 400); self.ask(f'{self.base()}/check/readme/fix', 400, text=' '); self.ask('/projects/none/check', 404); self.get_('/projects/none/summary', 404)


class Fix(Case):
    def test_it_becomes_a_task_with_an_agent(self):
        text = self.get_(f'{self.base()}/check/readme/message')['text']; r = self.ask(f'{self.base()}/check/readme/fix', text=text + ' Keep it short.'); t = r['project']['tasks'][-1]; self.assertEqual((t['title'], r['why'], r['agent']), ('Add setup steps to the README', None, t['agent']['id'])); self.assertIn(t['col'], ('doing', 'review'))  # a quick agent is done already; self.in_state(r['agent'], 'rest'); self.assertIn('Keep it short.', self.said(r['agent'])[0])
        self.until(lambda: self.board()['tasks'][-1]['col'] == 'review')
    def test_two_clicks_make_one_task(self): (self.h.home / 'slow-start').touch(); self.ask(f'{self.base()}/check/readme/fix', text='nap'); self.assertEqual(self.ask(f'{self.base()}/check/readme/fix', 409, text='nap')['why'], 'there'); self.assertEqual(len(self.board()['tasks']), 1)
    def test_when_no_agent_can_start_the_task_waits(self):
        with mock.patch.object(self.k, 'claude', ['nothing-here']): r = self.ask(f'{self.base()}/check/readme/fix', text='One')
        self.assertTrue(r['why']); self.assertIsNone(r['agent']); self.assertEqual(r['project']['tasks'][-1]['col'], 'todo'); r = self.ask(f'{self.base()}/check/readme/fix', text='Two'); self.assertEqual([(t['detail'], t['col']) for t in r['project']['tasks']], [('Two', 'doing')])


class Publish(Case):
    def setUp(self): super().setUp(); self.online()
    def test_push(self):
        l = self.ask(f'{self.base()}/push/look'); self.assertEqual((l['stop'], l['facts']['count']), (None, 1)); new = self.save(self.at, {'b.js': 'b\n'}); e = self.ask(f'{self.base()}/push/go', 409, seen=l['seen']); self.assertEqual((e['why'], e['facts']['count']), ('changed', 2)); self.assertEqual(self.ask(f'{self.base()}/push/go', seen=e['seen'])['is'], 'sent')
        self.assertEqual(self.git(self.there, 'rev-parse', 'main'), new); self.assertEqual(self.ask(f'{self.base()}/push/look')['stop']['why'], 'same'); s = self.get_(f'{self.base()}/summary'); self.assertEqual(s['links'], [{'name': 'GitHub', 'url': 'https://github.com/kim/shop'}])
    def test_deploy(self):
        self.assertEqual(self.ask(f'{self.base()}/deploy/look')['stop']['why'], 'command'); self.ask(f'{self.base()}/deploy', 400, cmd=f'put {AWS}'); v = self.ask(f'{self.base()}/deploy', cmd='mkdir -p "$HOME/site"; cp cart.js "$HOME/site/"; echo sent', url='https://shop.example.com'); self.assertEqual(v['deploy']['last'], None); l = self.ask(f'{self.base()}/deploy/look'); self.assertFalse((self.user / 'site').exists())
        r = self.ask(f'{self.base()}/deploy/go', 202, seen=l['seen'])['run']; d = self.until(lambda: (d := self.view()['deploy'])['last']['is'] == 'done' and d); self.assertEqual((d['last']['code'], (self.user / 'site/cart.js').read_text()), (0, 'a\n')); self.until(lambda: any(k == 'runState' and x['run']['id'] == r['id'] and x['run']['result'] for k, x in self.heard)); self.assertIn({'name': 'Website', 'url': 'https://shop.example.com'}, self.get_(f'{self.base()}/summary')['links'])
        for f in self.dir.rglob('*.json'): self.assertNotIn('"sent"]', f.read_text())
    def test_deploy_is_stopped(self): self.ask(f'{self.base()}/deploy', cmd='sleep 30'); l = self.ask(f'{self.base()}/deploy/look'); r = self.ask(f'{self.base()}/deploy/go', 202, seen=l['seen'])['run']; self.assertEqual(self.ask(f'{self.base()}/archive', 409, rev=self.rev(), seen=self.get_(f'{self.base()}/summary')['seen'])['why'], 'deploy'); self.ask(f"/projects/{self.view()['review']}/runs/stop", run=r['id']); self.until(lambda: self.view()['deploy']['last']['is'] == 'stopped')
    def test_deploy_when_koi_lost_sight(self): self.ask(f'{self.base()}/deploy', cmd='true'); p = self.k.reviews.project(self.id); p.change(lambda d: d['deploy'].update(last={'is': 'started', 'at': 1, 'commit': None, 'code': None, 'sum': None})); self.assertEqual(self.view()['deploy']['last']['is'], 'unknown')
    def test_first_push_to_a_new_repository_looks_for_keys(self): self.git(self.at, 'remote', 'remove', 'origin'); self.save(self.at, {'k.py': f'x = "{AWS}"\n'}); self.save(self.at, {'k.py': 'x = 1\n'}); e = self.no(409, f'{self.id}/github/look'); self.assertEqual((e['why'], e['files']), ('secret', ['k.py'])); self.assertNotIn(AWS, json.dumps(e))


class Archive(Case):
    def put_away(self, status=200, **more): return self.ask(f'{self.base()}/archive', status, **{'rev': self.rev(), 'seen': self.get_(f'{self.base()}/summary')['seen'], **more})
    def agent(self, task='Quick'): i = self.k.start(self.at, task); self.in_state(i, 'rest'); return i
    def test_the_summary(self):
        self.all_fine(); self.add('Later'); s = self.get_(f'{self.base()}/summary'); self.assertEqual((s['name'], s['about'], s['done'], s['left'], s['title'], s['folder']), ('shop', 'A small shop for harbor photos.', ['Home page'], 1, 'How to run it', '~/shop')); self.assertIn('python3 shop.py', s['steps']); self.assertIn('- Home page', s['text']); self.assertIn('- ✓ Tests pass: 3 tests', s['text']); self.assertIn('- ! Tasks are done', s['text'])
    def test_nothing_in_the_project_changes(self):
        self.all_fine(); self.save(self.at, {'z.js': 'z\n'}); self.put(self.at, {'z.js': 'zz\n'}); self.git(self.at, 'stash'); self.put(self.at, {'open.js': 'mine\n'}); i = self.agent(); copy = self.get(i)['copy']; self.put(copy['path'], {'cart.js': 'half\n'}); s = self.get_(f'{self.base()}/summary'); self.assertEqual((s['leave']['files'], s['leave']['agents'][0]['id'], s['leave']['copies'][0]['dirty']), (1, i, 1)); before, refs = self.files(), self.git(self.at, 'for-each-ref')
        r = self.put_away(); self.assertEqual(r['still'], []); self.assertEqual(r['project']['archived']['summary']['done'], ['Home page']); self.until(lambda: not self.k.agents()); self.assertEqual((self.files(), self.git(self.at, 'for-each-ref'), Path(copy['path'], 'cart.js').read_text()), (before, refs, 'half\n'))
    def test_a_working_agent_stops_it(self):
        (self.h.home / 'limit.json').write_text(json.dumps({'text': "You've hit your session limit · resets 3:45pm", 'at': '3:45pm'})); z = self.k.start(self.at, 'hit it'); self.until(lambda: (a := self.get(z)) and a['asleep'] and a['asleep']['wakes']); e = self.put_away(409); self.assertEqual((e['why'], e['agent']), ('asleep', z)); self.assertIsNone(self.board()['archived']); self.until(lambda: self.get(z)['state'] not in ('work', 'need')); self.k.remove(z)
        i = self.k.start(self.at, 'work'); self.in_state(i, 'work'); e = self.put_away(409); self.assertEqual((e['why'], e['agent']), ('busy', i)); self.assertIsNone(self.board()['archived']); self.assertTrue(self.get(i))
    def test_one_that_waits_for_you_too(self): i = self.k.start(self.at, 'ask'); self.until(lambda: (a := self.get(i)) and a['state'] == 'need', 9); self.assertIn('waits for you', self.put_away(409)['error'])
    def test_an_agent_that_came_meanwhile(self): seen = self.get_(f'{self.base()}/summary')['seen']; i = self.agent(); e = self.put_away(409, seen=seen); self.assertEqual((e['why'], e['summary']['leave']['agents'][0]['id']), ('changed', i)); self.put_away(seen=e['summary']['seen']); self.assertIsNone(self.get(i))
    def test_a_full_disk_leaves_it_open(self):
        i = self.agent(); seen = self.get_(f'{self.base()}/summary')['seen']; rev = self.rev()
        with mock.patch('board.save', side_effect=OSError(28, 'full')): self.ask(f'{self.base()}/archive', 507, rev=rev, seen=seen)
        self.assertIsNone(self.board()['archived']); self.assertTrue(self.get(i), 'closes only after the mark is saved')
    def test_reopen_gives_the_same_board(self):
        self.all_fine(); self.add('Later'); before = {k: v for k, v in self.board().items() if k not in ('rev', 'at')}; self.put_away(); self.helper(); b = self.board(); self.assertEqual(b['archived']['summary']['done'], ['Home page']); self.assertTrue(b['archived']['commit']); self.ask(f'{self.base()}/reopen', 409, rev=0); p = self.ask(f'{self.base()}/reopen', rev=b['rev'])['project']
        self.assertEqual({k: v for k, v in p.items() if k not in ('rev', 'at')}, before); self.ask(f'{self.base()}/reopen', 409, rev=p['rev']); self.assertEqual(len(json.loads((self.dir / f'projects/{self.id}.json').read_text())['past']), 1); self.assertFalse(self.k.agents())
    def test_an_old_page_changes_nothing_in_the_archive(self):
        t = self.add('Later'); self.put_away(); r = self.rev()
        for at, more in ((f'tasks/{t}/start', {}), ('tasks', {'title': 'x', 'detail': ''}), (f'tasks/{t}/move', {'to': 'done'})): self.assertEqual(self.no(409, f'{self.id}/{at}', rev=r, **more)['why'], 'archived')
        for at in ('check', 'push/look', 'deploy', 'check/readme/fix'): self.assertEqual(self.ask(f'{self.base()}/{at}', 409, text='x', cmd='true')['why'], 'archived')
    def test_opening_the_folder_again_reopens_it(self): self.put_away(); r = self.fine('open', folder='~/shop'); self.assertEqual((r['project']['id'], r['project']['archived']), (self.id, None))
    def test_a_lost_folder_keeps_the_entry(self): self.all_fine(); self.put_away(); self.at.rename(self.user / 'moved'); b = self.board(); self.assertEqual((b['trouble']['why'], b['archived']['summary']['done']), ('moved', ['Home page'])); p = self.fine(f'{self.id}/find', folder='~/moved')['project']; self.assertIsNone(p['trouble']); self.assertTrue(p['archived'])


class WholeWay(Case):
    """From an idea to the archive and back, with two restarts, all through the page's addresses."""
    def test_idea_to_archive_and_back(self):
        d = self.plan('A page that shows a random tea tip'); self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen']); p = self.fine(f"drafts/{d['id']}/create", folder='~/Projects', name='Tea Tips')['project']; self.id, self.at = p['id'], Path(p['folder']); self.assertGreater(len(p['tasks']), 1); self.online(self.at)
        # one task gets an agent, the agent works in its own copy, and nothing reaches the project before the clicks
        t = p['tasks'][0]['id']; i = self.fine(f'{self.id}/tasks/{t}/start', rev=self.rev())['project']['tasks'][0]['agent']['id']; self.in_state(i, 'rest'); self.until(lambda: self.board()['tasks'][0]['col'] == 'review', 9); mine = Path(self.get(i)['copy']['path']); self.assertNotEqual(mine, self.at); self.put(mine, {'index.html': '<h1>Tea</h1>\n', 'README.md': README}); self.assertFalse((self.at / 'index.html').exists())
        rec = f"/projects/{self.view()['review']}"; seen = self.ask(f'{rec}/commit/look', agent=i)['seen']; self.ask(f'{rec}/commit/go', agent=i, message='The page', seen=seen); seen = self.ask(f'{rec}/merge/look', agent=i)['seen']; self.ask(f'{rec}/merge/go', agent=i, seen=seen); self.assertEqual((self.at / 'index.html').read_text(), '<h1>Tea</h1>\n')
        for x in p['tasks']: self.fine(f"{self.id}/tasks/{x['id']}/move", rev=self.rev(), to='done')
        self.command('test -f index.html && echo "# pass 1"'); v = self.check(); self.assertEqual({c['is'] for c in v['checks']}, {'ok'}, v)
        self.assertEqual(self.ask(f'{self.base()}/push/go', seen=self.ask(f'{self.base()}/push/look')['seen'])['is'], 'sent'); self.assertEqual(self.git(self.there, 'rev-parse', 'main'), self.git(self.at, 'rev-parse', 'HEAD'))
        self.ask(f'{self.base()}/deploy', cmd='mkdir -p "$HOME/site"; cp index.html "$HOME/site/"', url='https://tea.example.com'); self.ask(f'{self.base()}/deploy/go', 202, seen=self.ask(f'{self.base()}/deploy/look')['seen']); self.until(lambda: self.view()['deploy']['last']['is'] == 'done'); self.assertTrue((self.user / 'site/index.html').exists())
        look = lambda: {k: v for k, v in self.board().items() if k not in ('rev', 'at')}
        def same(before): self.helper(); self.k.tmux.run('kill-server'); self.helper(); self.assertEqual((look(), self.files()), before); self.assertEqual(self.k.agents(), [])
        open_, files = look(), self.files(); s = self.get_(f'{self.base()}/summary'); self.assertEqual([l['name'] for l in s['links']], ['GitHub', 'Website']); self.assertEqual({c['is'] for c in s['checks']}, {'ok'}); self.assertEqual(self.ask(f'{self.base()}/archive', rev=self.rev(), seen=s['seen'])['still'], [])
        kept = look(); self.assertEqual(kept['archived']['summary']['done'], [x['title'] for x in p['tasks']]); same((kept, files)); self.assertEqual(self.get_(f'{self.base()}/summary')['links'], s['links'])
        self.ask(f'{self.base()}/reopen', rev=self.rev()); b = look(); self.assertIsNone(b['archived']); self.assertEqual([(x['title'], x['col']) for x in b['tasks']], [(x['title'], x['col']) for x in open_['tasks']]); same((b, files)); self.assertEqual({c['is'] for c in self.view()['checks']}, {'ok'}, 'the results are still there')
