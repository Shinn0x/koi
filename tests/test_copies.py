import base64, http.client, json, os, shutil, sys, threading, time, unittest, urllib.parse
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import board, copies, koi, page, repo, review
from tests.test_api import Wire
from tests.test_project import Desk
PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg==')


class Case(Desk):
    def setUp(self): super().setUp(); self.addCleanup(review._seen.clear); self.addCleanup(copies._known.clear); self.git(self.user, 'config', '--global', 'init.defaultBranch', 'main')
    def put(self, at, files):
        for name, words in files.items():
            p = Path(at) / name
            if words is None: p.unlink(); continue
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(words if isinstance(words, bytes) else words.encode())
    def save(self, at, files=None, words='More'): self.put(at, files or {}); self.git(at, 'add', '-A'); self.git(at, 'commit', '-qm', words); return self.git(at, 'rev-parse', 'HEAD')
    def shop(self, name='shop', files=None): at = self.user / name; at.mkdir(); self.git(at, 'init', '-q'); self.save(at, files or {'cart.js': 'a\nb\nc\n', '.gitignore': '.env\nnode_modules/\n'}, 'Start'); return at
    def by_hand(self, at, name='koi-aaaaaa'): (at / '.git/info/exclude').write_text('.claude/worktrees/\n'); p = at / '.claude/worktrees' / name; self.git(at, 'worktree', 'add', '-q', '-b', f'worktree-{name}', str(p)); return p
    def watched(self, folder, **more): self.h.session(cwd=str(folder), status='idle', **more); return next(a for a in self.k.agents() if not a['managed'])
    def get_(self, at, status=200, /, **q): got, data = self.call('GET', at + ('?' + urllib.parse.urlencode(q) if q else '')); self.assertEqual(got, status, data); return data
    def ask(self, at, status=200, /, **body): got, data = self.call('POST', at, body); self.assertEqual(got, status, data); return data


class Reading(Case):
    """The addresses that only read, and which folders count as copies."""
    def test_the_branch_an_agent_works_on(self):
        at = self.shop(); (at / 'sub').mkdir(exist_ok=True); self.assertEqual(self.watched(at / 'sub')['branch'], 'main'); self.git(at, 'checkout', '-qb', 'new/menu'); self.assertEqual(copies.branch(str(at)), 'new/menu'); self.git(at, 'checkout', '-q', '--detach'); self.assertIsNone(copies.branch(str(at)))
        plain = self.user / 'plain'; plain.mkdir(); self.assertIsNone(copies.branch(str(plain)))

    def test_an_agent_in_a_copy_belongs_to_its_project(self):
        at = self.shop(); mine = self.by_hand(at); a = self.watched(mine); self.assertEqual((a['folder'], a['copy']), (str(at), {'name': 'koi-aaaaaa', 'branch': 'worktree-koi-aaaaaa', 'path': str(mine)}))
        self.put(mine, {'cart.js': 'a\nB\nc\n', 'new.js': 'x\n', '.env': 'KEY=1'}); self.put(at, {'open.js': 'mine\n', 'new.js': 'x\n'}); c = self.get_(f"/agents/{a['id']}/changes")
        self.assertEqual(({f['path']: f['is'] for f in c['files']}, c['own'], c['into'], c['busy'], c['behind'], c['reviewed']['is'], c['comments'], c['test'], c['preview'], c['scripts']), ({'cart.js': 'changed', 'new.js': 'new'}, True, 'main', False, ['open.js'], 'never', [], None, None, []))
        self.assertRegex(c['project'], r'^f-[0-9a-f]{10}$'); f = self.get_(f"/agents/{a['id']}/changes/file", state=c['state'], path='cart.js'); self.assertEqual(f['rows'][1], ['-', 2, None, 'b'])
        self.assertEqual(self.get_(f"/agents/{a['id']}/changes/file", 410, state='0' * 64, path='cart.js')['why'], 'old'); self.assertEqual(self.get_(f"/agents/{a['id']}/changes", since='0' * 64)['gone'], True); self.get_('/agents/none/changes', 404)
        rec = self.dir / 'records' / f"{c['project']}.json"; self.assertEqual(json.loads(rec.read_text())['folder'], str(at)); self.assertEqual(rec.stat().st_mode & 0o777, 0o600)
    def test_a_folder_without_git_names_the_project(self):
        at = self.user / 'plain'; at.mkdir(); a = self.watched(at); self.assertIsNone(a['copy']); e = self.get_(f"/agents/{a['id']}/changes", 409); self.assertEqual(e['why'], 'nogit'); self.assertRegex(e['project'], '^f-')
    def test_odd_names_arrive_whole(self):
        at = self.shop(); name = 'a b&c=ü?#%41.js'; self.put(at, {name: 'x\n'}); a = self.watched(at); c = self.get_(f"/agents/{a['id']}/changes"); self.assertEqual([f['path'] for f in c['files']], [name]); self.assertEqual(self.get_(f"/agents/{a['id']}/changes/file", state=c['state'], path=name)['rows'], [['+', None, 1, 'x']])
    def test_the_board_and_the_folder_have_the_same_project(self):
        at = self.shop(); a = self.watched(at); first = self.get_(f"/agents/{a['id']}/changes")['project']; p = self.fine('open', folder='~/shop')['project']; self.assertEqual(p['review'], first); self.assertEqual(self.get_(f"/agents/{a['id']}/changes")['project'], first)
        new = self.user / 'moved'; at.rename(new); self.fine(f"{p['id']}/find", folder='~/moved'); a = self.watched(new); self.assertEqual(self.get_(f"/agents/{a['id']}/changes")['project'], first); self.assertEqual(self.k.reviews.read(first)['folder'], str(new))
        self.shop(); self.assertNotEqual(self.k.reviews.id(at), first, 'another project at the old place'); self.helper(); self.assertEqual(self.k.reviews.id(new), first)
    def test_permitted_only_known_copy(self):
        """A project can hold any files, so nothing it says may open a hidden folder."""
        at = self.shop(); mine = self.by_hand(at); self.assertTrue(self.k.permitted(str(mine))); self.assertFalse(self.k.permitted(str(mine.parent))); self.assertFalse(self.k.permitted(str(at / '.git'))); self.assertFalse(self.k.permitted(str(mine / '.git')))
        ssh = self.user / '.ssh'; ssh.mkdir(); base = at / '.claude/worktrees'; (base / 'koi-bbbbbb').symlink_to(ssh); (base / 'koi-cccccc').mkdir(); entry = at / '.git/worktrees/koi-dddddd'; shutil.copytree(at / '.git/worktrees/koi-aaaaaa', entry); (entry / 'gitdir').write_text(f'{ssh}/.git\n'); (ssh / '.git').write_text(f'gitdir: {entry}\n')
        self.assertIn(str(ssh), [t['path'] for t in copies.trees(at)], 'git itself believes it')
        for p in (ssh, base / 'koi-bbbbbb', base / 'koi-cccccc', base / '..' / '..' / '.git'): self.assertFalse(self.k.permitted(str(p)), p)
        (base / 'koi-cccccc/.git').write_text(f'gitdir: {entry}\n'); self.assertFalse(self.k.permitted(str(base / 'koi-cccccc'))); hidden = self.user / '.hidden'; at.rename(hidden); self.git(hidden, 'worktree', 'repair', str(hidden / '.claude/worktrees/koi-aaaaaa')); self.assertFalse(self.k.permitted(str(hidden / '.claude/worktrees/koi-aaaaaa')), 'a copy of a hidden project')
    def test_pictures_through_the_page(self):
        at = self.shop(); self.put(at, {'a.png': PNG, 'b.svg': '<svg xmlns="http://www.w3.org/2000/svg"><script>x</script></svg>'}); a = self.watched(at); web = self.user / 'web'; web.mkdir(); (web / 'index.html').write_text('x'); s = page.serve(self.dir / 'run', web, 0); threading.Thread(target=s.serve_forever, daemon=True).start(); self.addCleanup(s.stop); key = (self.dir / 'run/key').read_text().strip()
        def look(at, /, **q):
            c = http.client.HTTPConnection('127.0.0.1', s.server_port, timeout=8); c.request('GET', '/api' + at + '?' + urllib.parse.urlencode(q), headers={'Host': 'localhost:1', 'Cookie': f'koi_1={key}'}); r = c.getresponse(); out = r.status, r.read(), dict(r.getheaders()); c.close(); return out
        base = f"/agents/{a['id']}/changes"; state = json.loads(look(base)[1])['state']; status, data, h = look(base + '/picture', state=state, path='a.png', side='new'); self.assertEqual((status, data, h['Content-Type'], h['X-Content-Type-Options']), (200, PNG, 'image/png', 'nosniff')); self.assertIn('sandbox', h['Content-Security-Policy'])
        status, data, h = look(base + '/picture', state=state, path='b.svg', side='new'); self.assertEqual((status, h['Content-Type']), (200, 'image/svg+xml')); self.assertIn("sandbox; default-src 'none'", h['Content-Security-Policy']); self.assertEqual(look(base + '/picture', state=state, path='a.png', side='old')[0], 404); self.assertEqual(json.loads(look(base + '/file', state=state, path='b.svg')[1])['kind'], 'image')
    def test_a_resumed_project_reads_its_record_after_a_restart(self):
        at = self.shop(); a = self.watched(at); id = self.get_(f"/agents/{a['id']}/changes")['project']; self.k.reviews.project(id).change(lambda d: d.update(test={'cmd': 'x', 'last': None})); self.helper(); self.assertEqual(self.k.reviews.project(id).read()['test']['cmd'], 'x'); f = self.k.reviews.file(id); f.write_text('broken'); self.helper(); self.assertEqual(self.k.reviews.project(id).folder, str(at))


class Starting(Case):
    """New agents in copies of their own."""
    def begin(self, at, task='hi', state='rest', **more): i = self.ask('/agents', 201, folder=str(at), task=task, **more)['id']; self.in_state(i, state); return i
    def ends(self, i): self.k.remove(i); self.until(lambda: not self.get(i))
    def test_starts_from_local_commit(self):
        at = self.shop(); first = self.git(at, 'rev-parse', 'HEAD'); self.git(at, 'update-ref', 'refs/remotes/origin/main', first); self.git(at, 'symbolic-ref', 'refs/remotes/origin/HEAD', 'refs/remotes/origin/main'); now = self.save(at, {'mine.js': 'x\n'}); self.put(at, {'open.js': 'x\n'})
        i = self.begin(at); a = self.get(i); mine = Path(a['copy']['path']); self.assertEqual((a['folder'], a['copy']['name'], a['copy']['branch'], mine), (str(at), i, f'worktree-{i}', at / '.claude/worktrees' / i)); self.assertEqual(self.git(mine, 'rev-parse', 'HEAD'), now)
        self.assertEqual(self.get_(f'/agents/{i}/changes')['behind'], ['open.js']); self.assertEqual(self.flags(i)[:3], ['--worktree', i, '--settings']); self.assertNotIn('baseRef', (self.dir / 'hooks.json').read_text()) if (self.dir / 'hooks.json').exists() else None; self.assertFalse(list((self.dir / 'starts').glob('*'))); self.assertEqual(self.k.tmux.run('show-options', '-wv', '-t', f'={i}:', 'remain-on-exit').stdout.strip(), 'off')
    def given(self, at, files=None):
        """An agent in its own copy, a board, and a task for that agent. files: what the agent committed."""
        i = self.begin(at); mine = Path(self.get(i)['copy']['path']); files and self.save(mine, files, 'Work'); p = self.fine('open', folder=str(at))['project']; p = self.fine(f"{p['id']}/tasks", rev=p['rev'], title='Next')['project']; return i, mine, p, p['tasks'][-1]['id']
    def test_the_next_task_begins_with_the_newest_work(self):
        at = self.shop(); i, mine, p, t = self.given(at, {'new.js': 'x\n'}); look = lambda: self.get_(f"/projects/{p['id']}/agents"); self.assertEqual((look()['agents'][0]['left'], look()['best']), ('changes', i)); self.git(at, 'merge', '-q', '--no-ff', '-m', 'Merge', f'worktree-{i}'); now = self.save(at, {'later.js': 'y\n'}); self.assertEqual((look()['agents'][0]['left'], look()['best']), (None, i))
        self.put(mine, {'open.js': 'x'}); self.assertEqual((look()['agents'][0]['left'], look()['best']), ('changes', i), 'not saved yet'); (mine / 'open.js').unlink(); p = self.fine(f"{p['id']}/tasks/{t}/start", rev=p['rev'], agent=i)['project']; self.assertEqual((self.git(mine, 'rev-parse', 'HEAD'), p['tasks'][-1]['from'], self.git(mine, 'status', '--porcelain')), (now, now, '')); self.assertIn('newer files', self.said(i)[-1])
    def test_work_that_is_not_merged_stays_where_it_is(self):
        at = self.shop(); i, mine, p, t = self.given(at, {'new.js': 'x\n'}); before = self.git(mine, 'rev-parse', 'HEAD'); self.save(at, {'later.js': 'y\n'}); self.fine(f"{p['id']}/tasks/{t}/start", rev=p['rev'], agent=i); self.assertEqual(self.git(mine, 'rev-parse', 'HEAD'), before); self.assertNotIn('newer files', self.said(i)[-1])
    def test_an_ignored_file_in_a_copy_is_never_replaced(self):
        at = self.shop(); i, mine, p, t = self.given(at); self.put(mine, {'.env': 'MINE=1'}); self.put(at, {'.env': 'OTHER=1'}); self.git(at, 'add', '-f', '.env'); self.git(at, 'commit', '-qm', 'Oops'); said = self.no(409, f"{p['id']}/tasks/{t}/start", rev=p['rev'], agent=i); self.assertIn('newest work', said['error']); self.assertEqual((mine / '.env').read_text(), 'MINE=1')
        now = next(x for x in self.everything()['projects'] if x['id'] == p['id'])['tasks'][-1]; self.assertEqual((now['col'], now['agent']), ('todo', None)); self.assertEqual(len(self.said(i)), 1, 'nothing was typed')
    def test_main_folder_stays_clean(self):
        at = self.shop(); (at / '.git/info/exclude').write_text('*.tmp'); i, j = self.begin(at), self.begin(at); self.assertEqual(self.git(at, 'status', '--porcelain'), ''); self.git(at, 'add', '-A'); self.assertEqual(self.git(at, 'status', '--porcelain'), ''); self.assertEqual((at / '.git/info/exclude').read_text(), '*.tmp\n.claude/worktrees/\n'); self.assertNotEqual(self.get(i)['copy'], self.get(j)['copy'])
        self.assertEqual([f['path'] for f in self.k.folders()], [str(at), str(self.h.work.resolve())]); self.assertEqual(copies.known(self.get(i)['copy']['path'])[1], i)
    def test_who_gets_no_copy(self):
        at = self.shop(); (at / 'inner').mkdir(); empty = self.user / 'empty'; empty.mkdir(); self.git(empty, 'init', '-q'); plain = self.user / 'plain'; plain.mkdir()
        for folder in (at / 'inner', empty, plain): self.assertIsNone(self.get(self.begin(folder))['copy'], folder)
    def test_a_teacher_works_in_your_own_folder(self):
        at = self.shop(); (at / 'LEARNING.md').write_text('- [x] One\n- [ ] Two\n'); i = self.begin(at, kind='learn'); self.assertIsNone(self.get(i)['copy']); self.assertEqual(self.get(i)['lesson'], [{'title': 'One', 'done': True}, {'title': 'Two', 'done': False}]); self.assertIsNone(self.get(self.begin(at)).get('lesson'))
        first = self.save(at, {'x': 'x\n'}); i = self.begin(at, copy=False); self.assertIsNone(self.get(i)['copy']); self.save(at, {'done.js': 'x\n'}); self.put(at, {'open.js': 'x\n'}); c = self.get_(f'/agents/{i}/changes'); self.assertEqual(([f['path'] for f in c['files']], c['from'], c['own']), (['done.js', 'open.js'], first, False), 'its commits since the start count')
        with mock.patch.object(self.k, 'version', lambda: (2, 1, 132)): self.assertIsNone(self.get(self.begin(at))['copy'])
    def test_an_agent_that_has_no_conversation_yet_can_be_looked_at(self):
        at = self.shop(); i = self.begin(at); a = self.get(i); self.save(a['copy']['path'], {'done.js': 'x\n'}); find = self.k.find
        with mock.patch.object(self.k, 'find', lambda *x, **y: (find(*x, **y)[0], None)): self.k.reviews.look(i)
        self.assertEqual(self.k.reviews.live[i]['files'], 1)
    def test_resume_uses_same_copy(self):
        at = self.shop(); i = self.begin(at); a = self.get(i); sid = a['conversation']; self.save(a['copy']['path'], {'done.js': 'x\n'}); self.ends(i); self.assertTrue(Path(a['copy']['path']).is_dir())
        ready = lambda: [(x['id'], x['folder'], x['why']) for x in self.ask('/conversations', folder=str(at))['conversations']] == [(sid, str(at), '')]; self.until(ready); self.assertTrue(ready()); j = self.ask('/agents', 201, resume=sid)['id']; b = self.in_state(j, 'rest'); self.assertEqual((b['copy'], b['folder'], b['conversation']), (a['copy'], str(at), sid)); self.assertEqual([f['path'] for f in self.get_(f'/agents/{j}/changes')['files']], ['done.js'])
        self.ends(j); self.git(at, 'worktree', 'unlock', a['copy']['path']); self.git(at, 'worktree', 'remove', a['copy']['path']); self.until(lambda: self.ask('/conversations', folder=str(at))['conversations'][0]['why'] == 'Its folder is gone.'); self.assertIn('gone', self.ask('/agents', 404, resume=sid)['error']); self.assertEqual(self.ask('/conversations', folder=str(at))['conversations'][0]['why'], 'Its folder is gone.')
    def test_restart_stays_in_the_copy(self):
        at = self.shop(); i = self.begin(at); a = self.get(i); self.ask(f'/agents/{i}/restart'); b = self.in_state(i, 'rest'); self.assertEqual((a['copy'], a['conversation']), (b['copy'], b['conversation'])); f = self.flags(i); self.assertEqual((f[:2], f[-2:]), (['--worktree', i], ['--resume', a['conversation']])); self.assertNotIn('/exit', self.said(i))
    def test_untrusted_folder_explains(self):
        (self.h.home / 'needs-trust').touch(); at = self.shop(); i = self.ask('/agents', 201, folder=str(at), task='fix; the "menu";')['id']; a = self.until(lambda: (a := self.get(i)) and a['ask'] and a['ask']['kind'] == 'trust' and a); self.assertEqual((a['state'], a['ask']['detail'], len(self.k.agents())), ('need', str(at), 1)); self.assertFalse((at / '.claude').exists())
        self.helper(); self.until(lambda: (a := self.get(i)) and a['ask']); self.ask(f'/agents/{i}/answer', ask=a['ask']['id'], yes=True)
        def only(): all = self.k.agents(); self.assertEqual([x['id'] for x in all], [i], 'the one that asked is never shown as an agent of its own'); self.assertIn(all[0]['state'], ('need', 'unknown', 'rest', 'work')); return all[0]['copy'] and all[0]['state'] == 'rest' and all[0]
        a = self.until(only, 9); self.assertEqual((self.until(lambda: self.said(i)), a['copy']['name']), (['fix; the "menu";'], i)); self.until(lambda: not list((self.dir / 'starts').glob('*')))
    def test_no_to_an_untrusted_folder(self):
        (self.h.home / 'needs-trust').touch(); at = self.shop(); i = self.ask('/agents', 201, folder=str(at), task='hi')['id']; a = self.until(lambda: (a := self.get(i)) and a['ask'] and a); self.ask(f'/agents/{i}/answer', ask=a['ask']['id'], yes=False); self.until(lambda: not self.k.agents()); self.assertFalse((at / '.claude').exists()); self.until(lambda: not self.k.starts.all)
    def test_another_error_is_told(self):
        (self.h.home / 'no-worktree').write_text('Could not read the repository git config'); at = self.shop(); i = self.ask('/agents', 201, folder=str(at), task='hi')['id']; a = self.until(lambda: (a := self.get(i)) and a.get('failed') and a); self.assertEqual((a['state'], a['failed']), ('rest', 'Claude Code couldn’t start in its own copy of this project. It said: Could not read the repository git config'))
        (self.h.home / 'no-worktree').unlink(); self.ask(f'/agents/{i}/restart'); self.assertTrue(self.until(lambda: (a := self.get(i))['state'] == 'rest' and not a.get('failed') and a)['copy']); self.assertEqual(self.said(i), ['hi'])
        (self.h.home / 'no-worktree').write_text('x'); i = self.ask('/agents', 201, folder=str(at))['id']; self.until(lambda: self.get(i).get('failed')); self.ends(i); self.until(lambda: not self.k.starts.all)
    def test_a_task_goes_back_when_its_agent_cannot_start(self):
        (self.h.home / 'no-worktree').write_text('No room'); self.shop(); p = self.fine('open', folder='~/shop')['project']; p = self.fine(f"{p['id']}/tasks", rev=p['rev'], title='Fix')['project']; self.fine(f"{p['id']}/tasks/{p['tasks'][0]['id']}/start", rev=p['rev']); t = self.until(lambda: (t := self.p.view(p['id'])['tasks'][0])['col'] == 'todo' and t); self.assertIn('No room', t['note']); self.assertIsNone(t['agent']); self.until(lambda: not self.k.agents())
    def test_two_tasks_at_once(self):
        at = self.shop(); p = self.fine('open', folder='~/shop')['project']
        for t in ('work one', 'work two'): p = self.fine(f"{p['id']}/tasks", rev=p['rev'], title=t)['project']
        for t in p['tasks']: p = self.fine(f"{p['id']}/tasks/{t['id']}/start", rev=p['rev'])['project']
        all = self.until(lambda: (all := self.k.agents()) and len(all) == 2 and all[0]['state'] != 'unknown' != all[1]['state'] and all); self.assertEqual(len({a['copy']['path'] for a in all}), 2); self.assertEqual({a['folder'] for a in all}, {str(at)}); self.assertEqual({t['from'] for t in p['tasks']}, {self.git(at, 'rev-parse', 'HEAD')})
    def test_two_clicks_at_once(self):
        self.shop(); p = self.fine('open', folder='~/shop')['project']; p = self.fine(f"{p['id']}/tasks", rev=p['rev'], title='Fix')['project']; out = []; go = lambda: out.append(self.post(f"{p['id']}/tasks/{p['tasks'][0]['id']}/start", rev=p['rev'])[0]); ts = [threading.Thread(target=go) for _ in range(3)]; [t.start() for t in ts]; [t.join() for t in ts]; self.assertEqual(sorted(out), [200, 409, 409]); self.assertEqual(len(self.k.tmux.panes()), 1); self.until(lambda: self.k.agents()[0]['state'] == 'rest')
    def test_files_and_results_come_from_the_copy(self):
        at = self.shop(); i = self.begin(at); a = self.get(i); self.put(a['copy']['path'], {'only-here.js': 'x\n'}); self.k.names_kept.clear(); self.assertEqual([f['name'] for f in self.ask(f'/agents/{i}/complete', kind='file', text='only')['found']], ['only-here.js']); self.assertEqual(self.k.session(i).shelf.folder, a['copy']['path'])
        self.assertEqual(self.ask('/rules/save', which='project', project=str(at), text='x', stamp='none')['agents'], [{'id': i, 'copy': True}])
    def test_the_terminal_command_works_in_the_folder_itself(self): at = self.shop(); i = koi.begin(self.k, str(at)); self.assertIsNone(self.in_state(i, 'rest')['copy'])
