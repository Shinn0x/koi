import http.client, http.server, json, os, socket, stat, subprocess, sys, threading, time, unittest
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi
from tests.fixtures import made
from tests import test_control
ROOT = Path(__file__).parent.parent
KOI = Path(__file__).parent.parent / 'helper' / 'koi.py'

class Wire(http.client.HTTPConnection):
    def __init__(self, path): super().__init__('koi', timeout=8); self.path = str(path)
    def connect(self): self.sock = socket.socket(socket.AF_UNIX); self.sock.settimeout(8); self.sock.connect(self.path)

class Api(unittest.TestCase):  # borrows helpers, not tests, from Control
    until, get, in_state, start, refused = (getattr(test_control.Control, n) for n in ('until', 'get', 'in_state', 'start', 'refused'))
    def setUp(self):
        test_control.Control.setUp(self); self.server = koi.serve(self.k, every=.1); threading.Thread(target=self.server.serve_forever, daemon=True).start(); self.sock = self.dir / 'run' / 'koi.sock'
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close())); os.environ['KOI_STATE'] = str(self.dir)
    def call(self, method, path, body=None, raw=None):
        c = Wire(self.sock); c.request(method, path, raw if raw is not None else json.dumps(body) if body is not None else None); r = c.getresponse(); data = r.read(); c.close()
        return r.status, json.loads(data) if 'json' in (r.getheader('Content-Type') or '') else data, dict(r.getheaders())
    def events(self):
        c = Wire(self.sock); c.request('GET', '/events'); r = c.getresponse(); self.addCleanup(c.close)
        def nxt():
            kind = None
            while True:
                line = r.readline().decode().rstrip('\n')
                if line.startswith('event: '): kind = line[7:]
                elif line.startswith('data: '): return kind, json.loads(line[6:])
        return nxt

    def test_only_you_can_reach_it(self):
        self.assertEqual(stat.S_IMODE((self.dir / 'run').stat().st_mode), 0o700); key = self.dir / 'run' / 'key'; self.assertEqual(stat.S_IMODE(key.stat().st_mode), 0o600); self.assertGreaterEqual(len(key.read_text().strip()), 32)

    def test_live_updates(self):
        nxt = self.events(); self.assertEqual(nxt(), ('all', [])); i = self.start('work', 'work')
        while True:
            kind, a = nxt(); self.assertEqual((kind, a['id']), ('agent', i))
            if a['state'] == 'work': break
        self.k.stop(i); self.assertEqual(nxt()[1]['state'], 'rest'); self.k.remove(i); self.assertEqual(nxt(), ('gone', i))

    def test_second_page_does_not_steal_updates_from_the_first(self):
        i = self.start(); f = self.server.feed; f.every = 60; time.sleep(.3); first = f.join(); self.assertEqual(first.get(timeout=2)[0], 'all'); self.k.send(i, 'news'); self.until(lambda: any(l['t'] == 'news' for l in self.get(i)['log'])); second = f.join()
        kind, a = first.get(timeout=2); self.assertEqual((kind, a['log'][-2]['t']), ('agent', 'news')); self.assertEqual(second.get(timeout=2)[0], 'all')

    def test_page_that_fell_behind_gets_everything_again(self):
        f = self.server.feed; f.every = 60; time.sleep(.3); page = f.join(); page.get(); i = self.start()
        while not page.full(): page.put(('agent', {}))
        f.tick(); kind, agents = page.get(timeout=2); self.assertEqual((kind, [a['id'] for a in agents], page.empty()), ('all', [i], True))

    def test_every_action(self):
        self.assertEqual(self.call('GET', '/folders')[:2], (200, [{'path': str(self.h.work.resolve()), 'label': str(self.h.work.resolve())}])); st, b, _ = self.call('POST', '/folders', {'at': str(self.h.work), 'name': ''}); self.assertEqual((st, b['state']), (200, 'folder')); self.assertEqual(self.call('POST', '/folders', {'recent': True})[1]['state'], 'recent'); self.assertEqual(self.call('POST', '/agents', {'folder': str(self.h.work / 'no'), 'create': True})[0], 403); st, b, _ = self.call('POST', '/agents', {'folder': str(self.h.work), 'task': 'work', 'kind': 'game'}); self.assertEqual(st, 201); i = b['id']; self.assertEqual(self.in_state(i, 'work')['kind'], 'game')
        self.assertEqual(self.call('POST', f'/agents/{i}/done', {'done': True})[0], 200); self.assertTrue(self.get(i)['done'])
        self.assertEqual(self.call('POST', f'/agents/{i}/send', {'text': 'hi'})[0], 202); st, b, _ = self.call('POST', f'/agents/{i}/remove', {}); self.assertEqual(st, 409); self.assertIn('Stop it before', b['error'])
        self.assertEqual(self.call('POST', f'/agents/{i}/stop', {})[0], 200); self.in_state(i, 'rest'); self.assertEqual(self.call('POST', f'/agents/{i}/subs', {'task': 'x', 'type': None})[0], 202)
        self.assertEqual(self.call('POST', f'/agents/{i}/subs/none/send', {'text': 'x'})[0], 404); self.assertEqual(self.call('POST', f'/agents/{i}/subs/none/stop', {})[0], 404); self.assertEqual(self.call('POST', f'/agents/{i}/subs/none/remove', {})[0], 404); self.assertEqual(self.call('POST', f'/agents/{i}/answer', {'ask': 'x', 'yes': True})[0], 409)
        self.assertEqual(self.call('POST', f'/agents/{i}/remove', {})[0], 200); self.until(lambda: self.get(i) is None)

    def test_bad_requests(self):
        for method, path, raw, status in (('POST', '/agents', '{nope', 400), ('POST', '/agents', '[]', 400), ('POST', '/agents', json.dumps({'folder': '/etc'}), 403), ('GET', '/nothing', None, 404), ('POST', '/agents/koi-x/explode', '{}', 404), ('POST', '/agents/koi-x/send', '{"text":"x"}', 404), ('POST', '/agents', '"' + 'x' * 300000 + '"', 413)):
            with self.subTest(path + str(status)): st, b, _ = self.call(method, path, raw=raw); self.assertEqual(st, status); self.assertTrue(b['error'])

    def test_files(self):
        i = self.start(); (self.h.work / 'résumé 1.md').write_text('# Hi'); sid = next(iter(koi.scan(self.h.home).values()))['sessionId']
        with open(self.h.home / 'projects' / 'slug' / f'{sid}.jsonl', 'a') as f: f.write(json.dumps(made(self.h.work / 'résumé 1.md')) + '\n')
        fid = self.until(lambda: self.get(i)['files'])[0]['id']; st, body, head = self.call('GET', f'/agents/{i}/files/{fid}'); self.assertEqual((st, body, head['X-Koi-Kind']), (200, b'# Hi', 'doc')); self.assertIn("filename*=UTF-8''r%C3%A9sum%C3%A9%201.md", head['Content-Disposition'])
        (self.h.work / 'résumé 1.md').unlink(); self.assertEqual(self.call('GET', f'/agents/{i}/files/{fid}')[0], 410)

    def hook(self, **more): return subprocess.Popen([sys.executable, str(KOI), 'hook'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env={**os.environ, **more})
    def ask(self, p, tool='Bash'): p.stdin.write(json.dumps({'hook_event_name': 'PermissionRequest', 'session_id': next(iter(koi.scan(self.h.home).values()))['sessionId'], 'tool_name': tool, 'tool_input': {'command': 'npm i'}})); p.stdin.close()
    def asked(self, i): return self.until(lambda: (q := self.get(i)['ask']) and q['kind'] == 'permission' and q)
    def test_hook_waits_for_the_page(self):
        i = self.start('ask', 'need'); p = self.hook(); self.ask(p); q = self.asked(i); self.assertIsNone(p.poll()); self.call('POST', f'/agents/{i}/answer', {'ask': q['id'], 'yes': True})
        self.assertEqual(json.loads(p.stdout.read()), {'hookSpecificOutput': {'hookEventName': 'PermissionRequest', 'decision': {'behavior': 'allow'}}}); self.assertEqual(p.wait(3), 0); p.stdout.close(); p.stderr.close()
    def test_hook_killed_by_a_terminal_answer(self):
        i = self.start('ask', 'need'); p = self.hook(); self.ask(p); self.asked(i); p.kill(); p.wait(); p.stdout.close(); p.stderr.close(); self.until(lambda: self.get(i)['ask']['kind'] == 'terminal')
    def test_hook_stays_out_of_the_way(self):
        i = self.start('ask', 'need')
        for tool, env in (('AskUserQuestion', {}), ('Bash', {'KOI_STATE': '/nowhere'})): p = self.hook(**env); self.ask(p, tool); self.assertEqual((p.stdout.read(), p.stderr.read(), p.wait(3)), ('', '', 0)); p.stdout.close(); p.stderr.close()

    def koi(self, *args, cwd=None, **env): return subprocess.run([sys.executable, str(KOI), *args], capture_output=True, text=True, cwd=cwd, env={**os.environ, **env})
    def test_commands(self):
        new = self.h.work / 'new project'; new.mkdir(); self.assertIn('new project', self.koi('allow', cwd=new).stdout); self.assertEqual(self.k.folders()[0]['path'], str(new.resolve()))
        i = self.start('work', 'work'); out = self.koi('ls').stdout; self.assertIn(i, out); self.assertIn('working', out)
        key = (self.dir / 'run' / 'key').read_text().strip(); self.assertEqual(self.koi('url').stdout.strip(), f'http://localhost:4747/?key={key}'); r = self.koi('dance'); self.assertEqual(r.returncode, 2); self.assertIn('koi up', r.stderr); self.assertIn('koi-nope', self.koi('attach', 'koi-nope').stderr)
    def test_koi_starts_an_agent_in_this_folder(self):
        new = self.h.work / 'fresh'; new.mkdir(); self.k.tmux.run('kill-server'); name = koi.begin(self.k, new); self.in_state(name, 'rest'); self.assertEqual(self.get(name)['folder'], str(new.resolve())); self.assertIn(str(new.resolve()), [f['path'] for f in self.k.folders()])

    def test_container_command(self):
        cmd = koi.container(self.k, image='shin31/koi', port=4747, selinux=False); text = ' '.join(cmd)
        for part in ('-p 127.0.0.1:4747:4747', '--read-only', '--cap-drop ALL', '--security-opt no-new-privileges', f'--user {os.getuid()}:{os.getgid()}', f'-v {self.dir}/run:/koi:ro', '--restart unless-stopped'): self.assertIn(part, text)
        self.assertEqual(text.count(' -v '), 1); self.assertNotIn('label=disable', text); self.assertNotIn((self.dir / 'run' / 'key').read_text().strip(), text); self.assertIn('label=disable', ' '.join(koi.container(self.k, 'x', 1, True))); self.assertIn('--name mine ', ' '.join(koi.container(self.k, 'x', 1, False, name='mine'))); self.assertIn('--name koi ', text); self.assertIn('--user 0:0', ' '.join(koi.container(self.k, 'x', 1, False, rootless=True)))

    def test_missing_claude_is_explained(self):
        self.k.claude = ['no-such-claude']; self.assertIn('Claude Code', self.refused(500, self.k.start, self.h.work, ''))

    def test_helper_running(self):
        self.assertTrue(koi.answering(self.k)); self.server.shutdown(); self.server.server_close(); self.assertTrue(self.sock.exists()); self.assertFalse(koi.answering(self.k))

    def test_up_waits_for_the_page(self):
        late = http.server.HTTPServer(('127.0.0.1', 0), http.server.BaseHTTPRequestHandler); self.addCleanup(late.server_close); port = late.server_port; late.RequestHandlerClass.log_message = lambda *a: None
        t = threading.Timer(.5, late.serve_forever); t.daemon = True; began = time.time(); t.start(); self.assertTrue(koi.page_ready(port, 5)); self.assertGreater(time.time() - began, .4); late.shutdown()
        self.assertFalse(koi.page_ready(1, .3))

if __name__ == '__main__': unittest.main()
