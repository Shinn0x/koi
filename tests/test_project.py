import http.client, json, os, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, project, repo
from tests import test_control
from tests.test_api import Wire
from tests.test_control import FAKE

PLAN = '''# Harbor Prints
A small website that shows harbor photos.

## Features
- A gallery of 12 harbor photos
- Works on **phones**

## Stack
- Pages: plain HTML and CSS

## Tasks
1. Home page: one big photo, one sentence and a link to the gallery
2. **Photo gallery** - 12 photos that open larger
'''


class Reading(unittest.TestCase):
    def tasks(self, text): return [(t['title'], t['detail']) for t in project.read_plan(text)['tasks']]
    def test_reads_the_format(self):
        p = project.read_plan(PLAN); self.assertEqual((p['name'], p['summary'], p['features'], p['stack'], p['trouble']), ('Harbor Prints', 'A small website that shows harbor photos.', ['A gallery of 12 harbor photos', 'Works on phones'], ['Pages: plain HTML and CSS'], None))
        self.assertEqual(self.tasks(PLAN), [('Home page', 'one big photo, one sentence and a link to the gallery'), ('Photo gallery', '12 photos that open larger')])
    def test_other_ways_to_write_the_list(self):
        for body in ('- Menu: Add it\n- Cart: Sum it', '* Menu: Add it\n* Cart: Sum it', '1) Menu: Add it\n2) Cart: Sum it', '- [ ] Menu: Add it\n- [x] Cart: Sum it', '1. **Menu**: Add it\n2. **Cart:** Sum it', '1. **Menu** — Add it\n2. Cart – Sum it', '1. Menu\n   - Add it\n2. Cart\n   Sum it', '### 1. Menu\nAdd it\n\n### Task 2: Cart\n- Sum it', '1. `Menu`: Add it\n\n2. Cart: Sum it'):
            for head in ('## Tasks', '# TASKS', '**Tasks**', 'Tasks:', '### Task list ###', '## 4. Tasks (2)'): self.assertEqual(self.tasks(f'# X\nWords.\n{head}\n{body}\n## Notes\n- Not a task'), [('Menu', 'Add it'), ('Cart', 'Sum it')], (head, body))
    def test_says_when_there_are_no_tasks(self):
        for text in ('', 'I would build this as a small site. First the home page.', '# X\n## Features\n- A', '# X\n## Tasks\n', '# X\n## Tasks\n```\n1. code\n```'): p = project.read_plan(text); self.assertEqual((p['tasks'], p['trouble']['why']), ([], 'none'), text)
    def test_too_many(self): many = lambda n: '# X\n## Tasks\n' + ''.join(f'{i}. T{i}\n' for i in range(1, n + 1)); self.assertEqual(len(project.read_plan(many(40))['tasks']), 40); p = project.read_plan(many(41)); self.assertEqual((p['tasks'], p['trouble']), ([], {'why': 'many', 'text': 'This plan has more than 40 tasks'}))
    def test_a_long_title_moves_to_the_detail(self): long = 'word ' * 300; t = project.read_plan(f'# X\n## Tasks\n1. {long}')['tasks'][0]; self.assertLess(len(t['title']), 121); self.assertEqual(t['detail'], long.strip())
    def test_html_stays_text(self): t = project.read_plan('# <b>X</b>\n## Tasks\n1. <script>alert(1)</script>: <img src=x>'); self.assertEqual((t['name'], t['tasks']), ('<b>X</b>', [{'title': '<script>alert(1)</script>', 'detail': '<img src=x>'}]))
    def test_addresses_and_times_are_not_cut(self): self.assertEqual(self.tasks('# X\n## Tasks\n- Open http://localhost:80 at 10:30'), [('Open http://localhost:80 at 10:30', '')])
    def test_a_huge_plan_is_read_quickly(self):
        for text in ('# ' * 50000, '**' * 50000, '- ' * 50000, 'a ' * 50000 + ':', '## Tasks\n' + '1. **' * 20000, '## Tasks\n1. ' + 'a: ' * 30000): t = time.time(); project.read_plan(text); self.assertLess(time.time() - t, 1, text[:9])
    def test_folder_names(self):
        for name, folder in (('Harbor Prints', 'harbor-prints'), ('  Zoë’s café! ', 'zoë-s-café'), ('../../etc', 'etc'), ('.env', 'env'), ('港の写真', '港の写真'), ('a/b\\c', 'a-b-c'), ('!!!', ''), ('-rf', 'rf')): self.assertEqual(project.folder_name(name), folder)
        self.assertEqual(project.folder_name('My.Repo_X', True), 'My.Repo_X'); self.assertLessEqual(len(project.folder_name('é' * 300).encode()), 100)


class Desk(unittest.TestCase):
    """Koi with a helper that answers, a home of its own with Git's settings in it, and stand-in agents."""
    until, get, in_state, refused, said = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'refused', 'said'))
    def setUp(self):
        test_control.Control.setUp(self); self.user = Path(self.h.tmp.name).resolve() / 'me'; (self.user / 'Projects').mkdir(parents=True); keep = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
        p = mock.patch.dict(os.environ, {**keep, 'HOME': str(self.user), 'KOI_STATE': str(self.dir), 'GIT_CONFIG_GLOBAL': str(self.user / '.gitconfig'), 'GIT_CONFIG_NOSYSTEM': '1'}, clear=True); p.start(); self.addCleanup(p.stop)
        self.git(self.user, 'config', '--global', 'user.name', 'Mia Test'); self.git(self.user, 'config', '--global', 'user.email', 'mia@example.com'); self.server = None; self.helper()
    def git(self, at, *args): return subprocess.run(['git', *args], cwd=at, capture_output=True, text=True, stdin=subprocess.DEVNULL, check=True).stdout.strip()
    def helper(self):
        """Starts the helper, or a new one in place of the old."""
        if self.server: self.halt()
        self.k = koi.Koi(self.h.home, self.dir, claude=FAKE); self.server = koi.serve(self.k, every=.1); threading.Thread(target=self.server.serve_forever, daemon=True).start(); self.k.start_pumping(); self.addCleanup(self.halt); self.p, self.d = self.k.projects, self.k.projects.drafts
    def halt(self): self.server and (setattr(self.server.koi.starts, 'act', False), self.server.shutdown(), self.server.server_close()); self.server = None
    def call(self, method, path, body=None):
        c = Wire(self.dir / 'run' / 'koi.sock'); c.request(method, path, json.dumps(body) if body is not None else None); r = c.getresponse(); data = json.loads(r.read()); c.close(); return r.status, data
    def post(self, path, **body): return self.call('POST', '/projects/' + path, body)
    def fine(self, path, **body): status, data = self.post(path, **body); self.assertLess(status, 300, data); return data
    def no(self, status, path, **body): got, data = self.post(path, **body); self.assertEqual(got, status, data); return data
    def everything(self): return self.call('GET', '/projects')[1]
    def draft(self, id): return next((d for d in self.everything()['drafts'] if d['id'] == id), None)
    def plan(self, idea='Harbor photos', state='planned', **more): id = self.fine('plan', idea=idea, **more)['draft']['id']; return self.until(lambda: (d := self.draft(id)) and d['state'] == state and d, 9)
    def approved(self, **more): d = self.plan(**more); self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen']); return d['id']
    def made(self, name='Harbor Prints'): return self.fine(f'drafts/{self.approved()}/create', folder='~/Projects', name=name)['project']
    def flags(self, agent): pid = next(p for p, d in self.k.tmux.panes().items() if d['name'] == agent); f = self.h.home / f'argv-{pid}.json'; return self.until(lambda: f.exists() and f.read_text().endswith(']') and json.loads(f.read_text()))
    def decisions(self): f = self.h.home / 'decisions'; return [json.loads(l) for l in f.read_text().splitlines()] if f.exists() else []


class Planning(Desk):
    def test_planner_is_started_without_commands(self):
        d = self.plan('Photos; $(rm -rf ~) "x"', kind='website', model='haiku'); f = self.flags(d['agent']); a = self.get(d['agent'])
        self.assertEqual(f[2:], ['--permission-mode', 'plan', '--model', 'haiku', '--name', 'Plan: Photos; $(rm -rf ~) "x"', '--session-id', a['conversation'], '--tools', 'Read,Edit,Write,AskUserQuestion,ExitPlanMode', '--strict-mcp-config'])
        self.assertEqual(a['folder'], str((self.dir / 'desk').resolve())); self.assertEqual(list((self.dir / 'desk').iterdir()), []); self.assertIn('Photos; $(rm -rf ~) "x"', self.said(d['agent'])[0]); self.assertIn('It is a website.', self.said(d['agent'])[0]); self.assertIn('AskUserQuestion', self.said(d['agent'])[0])
        self.assertEqual([p['path'] for p in self.k.folders()], [str(self.h.work.resolve())])  # not in the recent folders
    def test_every_change_has_a_higher_number(self):
        d = self.plan(); self.assertEqual(self.draft(d['id'])['rev'], d['rev']); then = self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen'])['draft']['rev']; self.assertGreater(then, d['rev']); self.helper(); self.assertGreater(self.draft(d['id'])['rev'], then)
    def test_without_questions(self): d = self.plan(ask=False); self.assertIn('Don’t ask me questions', self.said(d['agent'])[0])
    def test_what_is_refused(self):
        self.assertEqual(self.no(400, 'plan', idea='  ')['field'], 'idea'); self.no(400, 'plan'); self.no(400, 'plan', idea='x' * 20001); self.no(400, 'plan', idea='x', kind='castle'); self.no(400, 'plan', idea='x', model='gpt'); self.assertEqual(self.everything()['drafts'], []); self.assertEqual(self.k.agents(), [])
    def test_the_draft_shows_the_plan(self):
        d = self.plan(); self.assertEqual((d['plan']['name'], d['plan']['tasks'][0], d['plan']['trouble'], d['step'], d['said']), ('Harbor Prints', {'title': 'Home page', 'detail': 'One big photo'}, None, None, None)); a = self.get(d['agent']); self.assertEqual((a['state'], a['ask']['kind']), ('need', 'plan'))
    def test_questions_are_answered_as_always(self):
        d = self.plan('Photos [ask]', 'asking'); a = self.until(lambda: (a := self.get(d['agent']))['ask']['kind'] == 'question' and a); self.assertIn('question', self.no(409, f"drafts/{d['id']}/change", text='x')['error']); s, _ = self.call('POST', f"/agents/{d['agent']}/answer", {'ask': a['ask']['id'], 'yes': True, 'answers': {'Which colour?': 'Red'}}); self.assertEqual(s, 200)
        self.until(lambda: self.draft(d['id'])['state'] == 'planned'); self.assertEqual(self.decisions()[0][1]['updatedInput']['answers'], {'Which colour?': 'Red'})
    def test_planner_gets_no_for_every_other_permission(self):
        d = self.plan('Photos [bash]'); tool, said = self.decisions()[0]; self.assertEqual((tool, said['behavior']), ('Bash', 'deny')); self.assertNotIn('interrupt', said); sid = self.get(d['agent'])['conversation']
        for name in ('Write', 'Edit', 'Read', 'WebFetch', 'mcp__x__y', 'Task', 'ExitPlanMode2'):
            for who in ({'session_id': sid}, {'session_id': 'another', 'cwd': str(self.dir / 'desk')}): q = self.k.asked({**who, 'tool_name': name, 'tool_input': {'file_path': '/x'}}); self.assertTrue(q.event.is_set()); self.assertEqual(q.decision['behavior'], 'deny')
        self.assertEqual([x['kind'] for x in self.get(d['agent'])['asks']], ['plan'])
    def test_an_empty_or_endless_plan_goes_back_to_the_agent(self):
        d = self.plan('Photos [talk]', 'said'); self.assertEqual(d['said'], 'I would rather talk first.'); sid = self.get(d['agent'])['conversation']
        for plan in ('', ' ', None, 5, 'x' * 100001): q = self.k.asked({'session_id': sid, 'tool_name': 'ExitPlanMode', 'tool_input': {'plan': plan}}); self.assertEqual(q.decision['behavior'], 'deny'); self.assertIsNone(self.d.get(d['id'])['plan'])
        q = self.k.asked({'session_id': sid, 'tool_name': 'ExitPlanMode', 'tool_input': {'plan': PLAN + 'x' * 30000}}); self.assertFalse(q.event.is_set()); self.assertIn('x' * 30000, self.d.get(d['id'])['plan'])  # longer than other questions may be
    def test_what_cannot_be_seen_is_marked(self): d = self.plan('Photos [talk]', 'said'); self.k.asked({'session_id': self.get(d['agent'])['conversation'], 'tool_name': 'ExitPlanMode', 'tool_input': {'plan': '# X\r\n## Tasks\r\n1. Pay\u202e me\u200b'}}); self.assertEqual(self.d.get(d['id'])['plan'], '# X\n## Tasks\n1. Pay⟦U+202E⟧ me⟦U+200B⟧')
    def test_approve_never_tells_claude_yes(self):
        d = self.plan(); s, said = self.call('POST', f"/agents/{d['agent']}/answer", {'ask': self.get(d['agent'])['ask']['id'], 'yes': True}); self.assertEqual((s, said['draft']), (409, d['id'])); got = self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen'])['draft']; self.assertEqual((got['state'], got['agent']), ('approved', None))
        self.until(lambda: self.get(d['agent']) is None); time.sleep(.5); self.assertEqual([x for x in self.decisions() if x[1].get('behavior') == 'allow'], []); self.assertFalse((self.h.home / 'BUILT').exists())
    def test_it_stays_a_planner(self):
        d = self.plan()
        for what, body in (('mode', {'mode': 'default'}), ('restart', {}), ('subs', {'task': 'x'})): self.assertEqual(self.call('POST', f"/agents/{d['agent']}/{what}", body)[0], 409)
        self.assertEqual(self.call('POST', '/conversations', {})[1], {'conversations': []}); self.assertEqual(self.call('POST', '/agents', {'folder': str(self.dir / 'desk')})[0], 403)
    def test_approve_needs_the_plan_you_saw(self):
        d = self.plan(); id = d['id']; self.no(409, f'drafts/{id}/approve', seen='x'); self.fine(f'drafts/{id}/change', text='Shorter'); self.until(lambda: (n := self.draft(id))['state'] == 'planned' and 'version 2' in n['plan']['text'], 9)
        said = self.no(409, f'drafts/{id}/approve', seen=d['plan']['seen']); self.assertEqual(said['why'], 'changed'); self.assertIn('version 2', said['draft']['plan']['text']); self.fine(f'drafts/{id}/approve', seen=said['draft']['plan']['seen']); self.fine(f'drafts/{id}/approve', seen=said['draft']['plan']['seen'])
    def test_changes_as_often_as_you_like(self):
        d = self.plan(); id = d['id']; self.assertEqual(self.no(400, f'drafts/{id}/change', text=' ')['field'], 'text')
        for n, body in ((2, {'text': 'Shorter'}), (3, {'list': True})): now = self.fine(f'drafts/{id}/change', **body)['draft']; self.assertEqual(now['state'], 'thinking'); self.assertIn(f'version {n - 1}', now['plan']['text']); self.until(lambda: (x := self.draft(id))['state'] == 'planned' and f'version {n}' in x['plan']['text'], 12)
        said = [x for x in self.said(d['agent']) if not x.startswith('[')]; self.assertTrue(said[1].startswith('Shorter\n\nWrite the whole plan again')); self.assertIn('## Tasks', said[2]); self.assertEqual({x[1]['behavior'] for x in self.decisions()}, {'deny'})
    def test_no_with_a_reason_in_the_chat_is_a_change(self):
        d = self.plan(); self.assertEqual(self.call('POST', f"/agents/{d['agent']}/answer", {'ask': self.get(d['agent'])['ask']['id'], 'yes': False, 'why': 'Shorter'})[0], 200); self.until(lambda: 'version 2' in self.draft(d['id'])['plan']['text'], 9)
    def test_no_approval_while_it_changes(self):
        d = self.plan(); self.fine(f"drafts/{d['id']}/change", text='nothing [slow]'); self.assertIn('still changing', self.no(409, f"drafts/{d['id']}/approve", seen=d['plan']['seen'])['error']); self.until(lambda: self.get(d['agent'])['state'] == 'work'); self.assertIn('still working', self.no(409, f"drafts/{d['id']}/change", text='x')['error'])
        self.assertEqual(self.fine(f"drafts/{d['id']}/stop")['draft']['state'], 'closed'); self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen'])
    def test_a_plan_without_tasks(self):
        (self.h.home / 'plan-1.md').write_text('# X\nFirst the home page.'); d = self.plan(); self.assertEqual(d['plan']['trouble']['why'], 'none'); self.assertEqual(self.no(409, f"drafts/{d['id']}/approve", seen=d['plan']['seen'])['why'], 'tasks'); self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen'], empty=True)
    def test_a_plan_survives_a_helper_restart_and_a_closed_agent(self):
        d = self.plan(); self.helper(); self.assertEqual(self.draft(d['id'])['plan'], d['plan']); self.k.tmux.run('kill-server'); self.helper(); now = self.draft(d['id']); self.assertEqual((now['state'], now['agent'], now['plan']), ('planned', None, d['plan']))
        self.fine(f"drafts/{d['id']}/approve", seen=d['plan']['seen']); self.helper(); self.assertEqual(self.draft(d['id'])['state'], 'approved')
    def test_a_closed_one_goes_on(self):
        d = self.plan('Photos [slow]', 'thinking'); self.until(lambda: self.said(d['agent'])); sid = self.get(d['agent'])['conversation']; self.assertEqual(self.no(409, f"drafts/{d['id']}/resume")['error'], 'Its agent is still there.'); self.fine(f"drafts/{d['id']}/stop"); self.assertEqual(self.draft(d['id'])['state'], 'closed')
        now = self.fine(f"drafts/{d['id']}/resume")['draft']; self.assertEqual(now['state'], 'thinking'); self.until(lambda: self.draft(d['id'])['state'] == 'planned', 9); f = self.flags(self.draft(d['id'])['agent']); self.assertIn('--strict-mcp-config', f); self.assertEqual((f[f.index('--resume') + 1], f[f.index('--permission-mode') + 1], f[f.index('--tools') + 1]), (sid, 'plan', project.TOOLS))
    def test_changes_after_its_agent_closed(self): d = self.approved(); self.fine(f'drafts/{d}/change', text='Shorter'); self.until(lambda: self.draft(d)['state'] == 'planned', 9); self.assertEqual(len(self.said(self.draft(d)['agent'])), 2)
    def test_back_to_the_idea(self):
        d = self.plan(); n = self.fine('plan', idea='Another', replace=d['id'])['draft']; self.assertEqual([x['id'] for x in self.everything()['drafts']], [n['id']]); self.assertIsNone(self.get(d['agent'])); self.no(404, f"drafts/{d['id']}/stop")
        with mock.patch.object(self.k, 'claude', ['nothing-here']): self.no(500, 'plan', idea='x', replace=n['id'])
        self.assertIsNotNone(self.draft(n['id']))
    def test_nobody_sees_half_of_the_unfinished_projects(self):
        d = self.plan()['id']; self.helper(); new = project.Drafts(self.k); load, began = project.board.load, threading.Event()
        def slow(*x): began.set(); time.sleep(.2); return load(*x)
        with mock.patch.object(project.board, 'load', slow): first = threading.Thread(target=new.all); first.start(); self.assertTrue(began.wait(9)); self.assertEqual(list(new.all()), [d]); first.join()
    def test_throwing_one_away(self): d = self.plan(); self.fine(f"drafts/{d['id']}/drop"); self.assertEqual(self.everything()['drafts'], []); self.assertEqual(list((self.dir / 'drafts').iterdir()), []); self.assertIsNone(self.get(d['agent']))
    def test_the_trust_question_is_left_alone(self):
        (self.h.home / 'ask-trust').touch(); d = self.plan('Photos', 'asking'); a = self.get(d['agent']); self.assertEqual(a['ask']['kind'], 'trust'); time.sleep(.4); self.assertEqual(next(self.h.home.glob('keys-*')).read_bytes(), b''); self.call('POST', f"/agents/{d['agent']}/answer", {'ask': a['ask']['id'], 'yes': True}); self.until(lambda: self.draft(d['id'])['state'] == 'planned', 9)
    def test_a_broken_draft(self):
        d = self.approved(); f = self.dir / 'drafts' / f'{d}.json'; f.write_text('{"v": 1, "id'); self.helper(); self.assertIn(self.draft(d)['state'], ('planned', 'approved')); f.write_text(''); f.with_name(f.name + '.bak').write_text('x'); self.helper(); now = self.everything(); self.assertEqual(now['drafts'], []); self.assertIn(f'{d}.json', now['trouble'][0]); self.assertTrue(list(f.parent.glob('*.broken-*')))
    def test_the_page_lets_the_addresses_through(self):
        import page
        for path in ('projects', 'projects/plan', 'projects/drafts/d-0011aa/approve', 'projects/p-0011aabb/tasks/t-0011aa/start', 'projects/p-0011aabb/github/look', 'github', 'github/login'): self.assertTrue(page.API.fullmatch(f'/api/{path}'), path)
        for path in ('projects/', 'projects/../hook', 'projects/a%2fb', 'github/x', 'projectsx'): self.assertFalse(page.API.fullmatch(f'/api/{path}'), path)
        self.no(404, 'p-0011aabb/nothing'); self.no(404, 'nothing/at/all/here')
    def test_news(self):
        c = Wire(self.dir / 'run/koi.sock'); c.request('GET', '/events'); r = c.getresponse(); self.addCleanup(c.close); got = []
        def read():
            kind = None
            try:
                while line := r.readline().decode():
                    if line.startswith('event: '): kind = line[7:].strip()
                    elif line.startswith('data: '): got.append((kind, json.loads(line[6:])))
            except (OSError, ValueError, AttributeError): pass
        threading.Thread(target=read, daemon=True).start(); id = self.approved(); states = lambda: [d['state'] for k, d in got if k == 'draft']; self.until(lambda: 'approved' in states()); self.assertTrue(any(k == 'agent' and d['draft'] == id for k, d in got)); p = self.fine(f'drafts/{id}/create', folder='~/Projects', name='X')['project']
        self.until(lambda: ('draft', {'id': id, 'state': 'gone', 'project': p['id']}) in got); self.until(lambda: any(k == 'project' and d['id'] == p['id'] for k, d in got)); self.fine(f"{p['id']}/forget"); self.until(lambda: ('projectGone', p['id']) in got)


class Creating(Desk):
    def left(self): return sorted(p.name for p in (self.user / 'Projects').iterdir())
    def test_makes_folder_files_and_one_commit(self):
        p = self.made(); at = self.user / 'Projects/harbor-prints'; self.assertEqual((p['folder'], p['label'], p['name'], p['git'], p['plan'], p['trouble']), (str(at), '~/Projects/harbor-prints', 'Harbor Prints', True, True, None)); self.assertEqual([(t['title'], t['col']) for t in p['tasks']], [('Home page', 'todo'), ('Gallery', 'todo')])
        self.assertEqual(self.git(at, 'ls-files').split(), ['.gitignore', 'CLAUDE.md', 'README.md', 'docs/PLAN.md']); self.assertEqual((self.git(at, 'branch', '--show-current'), self.git(at, 'status', '--porcelain'), self.git(at, 'log', '--format=%an %ae %s')), ('main', '', 'Mia Test mia@example.com Start Harbor Prints')); self.assertIn('version 1', (at / 'docs/PLAN.md').read_text())
        self.assertEqual(self.left(), ['harbor-prints']); self.assertEqual(self.everything()['drafts'], []); self.assertEqual(list((self.dir / 'copies').iterdir()), []); self.assertEqual(self.k.folders()[0]['path'], str(at)); self.assertEqual(self.everything()['place'], '~/Projects')
    def test_env_and_key_files_are_ignored_by_git(self):
        at = Path(self.made()['folder']); names = ['.env', '.env.local', 'server.pem', 'x.key', 'id_rsa', 'credentials.json', 'node_modules/a.js']; ignored = lambda n: subprocess.run(['git', 'check-ignore', '-q', n], cwd=at).returncode == 0; self.assertEqual([n for n in names if not ignored(n)], []); self.assertFalse(ignored('.env.example')); self.assertFalse(ignored('src/secrets.py'))
    def test_asks_for_a_name_when_git_has_none(self):
        (self.user / '.gitconfig').write_text(''); self.assertIsNone(self.fine('place', folder='~/Projects', name='X')['who']); d = self.approved()
        for who in (None, {}, {'name': 'Mia'}, {'name': 'Mia', 'email': 'x'}, {'name': 'M<ia', 'email': 'a@b.c'}): self.assertEqual(self.no(400, f'drafts/{d}/create', folder='~/Projects', name='X', who=who)['field'], 'who'); self.assertEqual(self.left(), [])
        at = self.fine(f'drafts/{d}/create', folder='~/Projects', name='X', who={'name': 'Mia', 'email': 'm@example.com'})['project']['folder']; self.assertEqual(self.git(at, 'log', '--format=%an %ae'), 'Mia m@example.com'); self.assertEqual((self.user / '.gitconfig').read_text(), '')
    def test_each_failure_leaves_nothing(self):
        d = self.approved(); go = lambda status: self.no(status, f'drafts/{d}/create', folder='~/New', name='X'); clean = lambda: (self.assertFalse((self.user / 'New').exists()), self.assertEqual(self.draft(d)['state'], 'approved'), self.assertEqual(list((self.dir / 'copies').iterdir()) if (self.dir / 'copies').exists() else [], []))
        with mock.patch.object(self.p, 'free', return_value=1000): self.assertIn('500 MB', go(507)['error']); clean()
        hooks = self.user / 'hooks'; hooks.mkdir(); (hooks / 'pre-commit').write_text('#!/bin/sh\necho "Not on a Friday" >&2; exit 1\n'); (hooks / 'pre-commit').chmod(0o755); self.git(self.user, 'config', '--global', 'core.hooksPath', str(hooks)); said = go(409); self.assertEqual((said['why'], 'Not on a Friday' in said['error']), ('commit', True)); clean(); (self.user / '.gitconfig').write_text('[user]\nname = M\nemail = m@x.y\n[commit]\ngpgsign = true\n[gpg]\nprogram = false\n'); self.assertEqual(go(409)['why'], 'commit'); clean(); (self.user / '.gitconfig').write_text('[user]\nname = M\nemail = m@x.y\n')
        with mock.patch.object(project.os, 'rename', side_effect=OSError(28, 'No space left on device')): go(507); clean()
        with mock.patch.object(repo, 'program', return_value=None): self.assertEqual(go(409)['error'], repo.NO_GIT); clean()
        self.fine(f'drafts/{d}/create', folder='~/New', name='X')
    def test_no_permission(self): shut = self.user / 'Shut'; shut.mkdir(mode=0o500); self.addCleanup(shut.chmod, 0o700); d = self.approved(); self.assertEqual(self.no(403, f'drafts/{d}/create', folder='~/Shut', name='X')['field'], 'folder')
    def test_a_folder_with_files_is_refused(self):
        at = self.user / 'Projects/x'; at.mkdir(); (at / 'mine').write_text('mine'); d = self.approved(); self.assertEqual(self.no(409, f'drafts/{d}/create', folder='~/Projects', name='X')['field'], 'name'); self.assertEqual([p.name for p in at.iterdir()], ['mine'])
    def test_an_empty_folder_is_used(self): (self.user / 'Projects/harbor-prints').mkdir(); self.made()
    def test_files_that_appear_in_the_middle_are_left_alone(self):
        d = self.approved(); at = self.user / 'Projects/x'; real = self.p.commit
        def slow(*a): real(*a); at.mkdir(); (at / 'mine').write_text('mine')
        with mock.patch.object(self.p, 'commit', slow): self.no(409, f'drafts/{d}/create', folder='~/Projects', name='X')
        self.assertEqual((self.left(), [p.name for p in at.iterdir()]), (['x'], ['mine']))
    def test_the_helper_stops_in_the_middle(self):
        d = self.approved()
        class Off(BaseException): pass
        def stopped(*a): raise Off
        with mock.patch.object(self.p, 'commit', stopped), mock.patch.object(repo, 'forget'), self.assertRaises(Off): self.p.create(d, '~/Projects', 'X')  # no chance to clean up
        self.assertTrue(self.left()[0].startswith('.koi-new-')); self.helper(); self.assertEqual(self.left(), []); self.assertEqual(self.draft(d)['state'], 'approved')
        with mock.patch.object(self.p, 'finish', stopped), self.assertRaises(Off): self.p.create(d, '~/Projects', 'X')  # the folder is there, the board isn't yet
        self.assertEqual(self.left(), ['x']); self.helper(); now = self.everything(); self.assertEqual((now['drafts'], [p['name'] for p in now['projects']], self.left()), ([], ['X'], ['x']))
    def test_one_at_a_time(self):
        d = self.approved(); wait, on = threading.Event(), threading.Event(); real = self.p.commit
        def slow(*a): on.set(); wait.wait(8); real(*a)
        with mock.patch.object(self.p, 'commit', slow):
            t = threading.Thread(target=self.post, args=(f'drafts/{d}/create',), kwargs={'folder': '~/Projects', 'name': 'X'}); t.start(); on.wait(8); now = self.draft(d); self.assertEqual((now['state'], now['step']), ('creating', 'commit')); self.assertIn('right now', self.no(409, f'drafts/{d}/create', folder='~/Projects', name='Y')['error']); self.no(409, f'drafts/{d}/drop'); wait.set(); t.join()
        self.assertEqual(self.left(), ['x'])
    def test_not_before_you_approve(self): self.assertEqual(self.no(409, f"drafts/{self.plan()['id']}/create", folder='~/Projects', name='X')['error'], 'Approve the plan first.')

    def test_place(self):
        (self.user / 'file').write_text(''); (self.user / 'Projects/full').mkdir(); (self.user / 'Projects/full/x').write_text(''); (self.user / 'Projects/note').write_text(''); (self.user / 'Projects/link').symlink_to('/etc'); ask = lambda folder, name, **m: (lambda p: (p['ok'], p['field'], p['target']))(self.fine('place', folder=folder, name=name, **m))
        self.assertEqual(ask('~/Projects', 'Harbor Prints'), (True, None, '~/Projects/harbor-prints')); self.assertEqual(ask('~/Projects', 'My.Repo', copy=True), (True, None, '~/Projects/My.Repo')); self.assertEqual(ask('~/New', 'x'), (True, None, '~/New/x')); self.assertEqual(ask('~', 'x'), (True, None, '~/x'))
        self.assertEqual(ask('~/Projects', 'Full'), (False, 'name', '~/Projects/full')); self.assertEqual(ask('~/Projects', 'note')[:2], (False, 'name')); self.assertEqual(ask('~/Projects', 'link')[:2], (False, 'name')); self.assertEqual(ask('~/Projects', '!')[:2], (False, 'name')); self.assertEqual(ask('~/Projects', '')[:2], (False, 'name'))
        for folder in ('~/a/b', '~/file', '/etc', '~/.ssh', '~/x\ny', '~/Projects/link'): self.assertEqual(ask(folder, 'x')[:2], (False, 'folder'), folder)
        p = self.fine('place', folder='~/Projects', name='x'); self.assertEqual((p['who'], p['git']), ({'name': 'Mia Test', 'email': 'mia@example.com'}, True)); self.assertGreater(p['free'], 0); self.assertFalse((self.user / 'New').exists())


class Copying(Desk):
    def source(self):
        at = self.user / 'source'; at.mkdir(); self.git(at, 'init', '-q'); (at / '.claude').mkdir(); (at / '.claude/settings.json').write_text('{}'); (at / 'a').write_text('a'); self.git(at, 'add', '-A'); self.git(at, 'commit', '-qm', 'x'); return at
    def copied(self, id, state): return self.until(lambda: next((c for c in self.everything()['copies'] if c['id'] == id and c['state'] == state), None))
    def copy(self, **more):
        """From a folder on this disk, which addresses can't name."""
        a = repo.Address(str(self.source()), 'github.com', 'Tide'); p = mock.patch.object(repo, 'PROTOCOLS', 'file'); p.start(); self.addCleanup(p.stop)
        with mock.patch.object(repo, 'address', return_value=a): return self.fine('copy', url='x', folder='~/New', **more)['copy']
    def test_copy_then_open(self):
        c = self.copy(); self.assertEqual((c['folder'], c['name']), ('~/New/Tide', 'Tide')); then = c['rev']; c = self.copied(c['id'], 'done'); self.assertGreater(c['rev'], then); self.assertEqual(self.copied(c['id'], 'done')['rev'], c['rev']); self.assertEqual(c['brings'], {'claude': ['settings.json'], 'mcp': False, 'instructions': False, 'submodules': []}); self.assertEqual(self.everything()['projects'], []); p = self.fine('open', folder=c['folder'])['project']; self.assertEqual((p['name'], p['tasks'], p['git']), ('Tide', [], True)); self.assertEqual(self.everything()['copies'], [])
    def test_an_address_with_a_password(self): said = self.no(400, 'copy', url='https://mia:s3cret@example.com/a/b', folder='~/Projects'); self.assertEqual(said['field'], 'url'); self.assertNotIn('s3cret', json.dumps(said)); self.assertEqual(self.everything()['copies'], [])
    def test_a_taken_place(self): (self.user / 'Projects/b').mkdir(); (self.user / 'Projects/b/x').write_text(''); self.assertEqual(self.no(409, 'copy', url='https://example.com/a/b', folder='~/Projects')['field'], 'name')
    def test_what_failed(self):
        c = self.fine('copy', url='https://koi.invalid/a/b', folder='~/New')['copy']; c = self.copied(c['id'], 'failed'); self.assertEqual((c['why'], c['signin']), ('This computer can’t find that server.', False)); self.assertIn('koi.invalid', c['said']); self.assertFalse((self.user / 'New').exists()); self.fine(f"copies/{c['id']}/drop"); self.no(404, f"copies/{c['id']}/drop"); self.assertEqual(self.everything()['copies'], [])
        (self.user / 'New').mkdir(); self.everything(); self.assertTrue((self.user / 'New').exists())


if __name__ == '__main__': unittest.main()
