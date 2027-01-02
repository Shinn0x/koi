import http.client, json, os, struct, sys, threading, time, unittest, uuid
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, page
from tests.fixtures import you, bot
from tests.test_control import FAKE
from tests.test_talk import PNG
from tests.test_terminal import Base, Visitor

STAND_IN = """#!/bin/sh
echo "$@" >> "$CLAUDE_CONFIG_DIR/called"
case "$*" in
  'auth status') echo '{"email": "someone@example.com"}'; exit $(cat "$CLAUDE_CONFIG_DIR/code");;
  'auth login') printf 'Paste the code: '; read -r code; echo "got ${#code}"; echo 0 > "$CLAUDE_CONFIG_DIR/code";;
esac
"""

class Page(Base):
    """The whole way: the page server, the helper, and a stand-in for claude."""
    def setUp(self):
        super().setUp(); self.claude = Path(self.h.tmp.name) / 'claude-in'; self.claude.write_text(STAND_IN); self.claude.chmod(0o755); os.environ['CLAUDE_CONFIG_DIR'] = str(self.h.home); self.code(1)
        self.k = koi.Koi(self.h.home, self.dir, claude=[str(self.claude)]); self.addCleanup(lambda: self.k.tmux.run('kill-server')); self.k.allow(self.h.work); self.helper = koi.serve(self.k); threading.Thread(target=self.helper.serve_forever, daemon=True).start()
        web = Path(self.h.tmp.name) / 'web'; web.mkdir(); (web / 'index.html').write_text('x'); self.page = page.serve(self.dir / 'run', web, 0); threading.Thread(target=self.page.serve_forever, daemon=True).start(); self.port = self.page.server_port
        self.addCleanup(lambda: (self.page.stop(), self.helper.shutdown(), self.helper.server_close()))
    def code(self, n): (self.h.home / 'code').write_text(str(n))
    def called(self): return (self.h.home / 'called').read_text().splitlines()
    def ask(self, path, body=None, key=True):
        c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=8); head = {'Origin': f'http://127.0.0.1:{self.port}', **({'Cookie': f"koi_{self.port}={(self.dir / 'run/key').read_text().strip()}"} if key else {})}
        c.request('GET' if body is None else 'POST', '/api' + path, body if isinstance(body, bytes) else json.dumps(body) if body is not None else None, head); r = c.getresponse(); said = json.loads(r.read()); c.close(); return r.status, said


class SignIn(Page):
    def test_whether_you_are_signed_in(self):
        self.assertEqual(self.ask('/account'), (200, {'signedIn': False})); self.k.seen = (0, None); self.code(0); self.assertEqual(self.ask('/account'), (200, {'signedIn': True})); self.ask('/account'); self.assertEqual(self.called(), ['auth status'] * 2); self.k.seen = (0, None); self.code(7); self.assertEqual(self.ask('/account')[1], {'signedIn': None})
        self.k.seen = (0, None); self.k.claude = ['/nowhere']; self.assertEqual(self.ask('/account')[1], {'signedIn': None}); self.assertEqual(self.ask('/account', key=False)[0], 401); self.assertEqual(self.ask('/account/login', {}, key=False)[0], 401)
    def test_sign_in(self):
        self.ask('/account'); st, b = self.ask('/account/login', {}); self.assertEqual(st, 201); self.assertRegex(b['terminal'], r'^login-[0-9a-f]{12}$'); v = Visitor(self, self.port, f"/api/agents/{b['terminal']}/terminal"); self.assertEqual(v.status, 101); v.say(1, b'{"size":[90,20]}'); v.until(b'Paste the code'); self.assertEqual(self.ask('/account/login', {})[0], 409)
        v.say(2, b'SECRET-CODE\r'); self.assertIn((1, b'{"state": "ended"}'), v.ends()); self.assertEqual(self.called(), ['auth status', 'auth login']); self.until(lambda: not self.k.login); self.assertEqual(self.ask('/account')[1], {'signedIn': True})
        for p in self.dir.rglob('*'): p.is_file() and self.assertNotIn(b'SECRET-CODE', p.read_bytes())
    def test_each_opens_once(self):
        first = self.ask('/account/login', {})[1]['terminal']; second = self.ask('/account/login', {})[1]['terminal']; look = lambda i: Visitor(self, self.port, f'/api/agents/{i}/terminal'); self.assertEqual(look(first).status, 404); v = look(second); self.assertEqual(v.status, 101); self.assertEqual(look(second).status, 404); v.say(1, b'{"size":[90,20]}'); v.until(b'Paste'); v.s.close()
        self.until(lambda: not self.k.login); self.assertEqual(look(second).status, 404); self.assertEqual(self.ask('/account/login', {})[0], 201); self.k.login['at'] -= 100; self.assertEqual(look(self.k.login['id']).status, 404); self.assertEqual(look('login-x').status, 404)


class Doors(Page):
    def test_documents(self):
        st, d = self.ask('/projects/docs?name=Menu%20plan.pdf', b'%PDF-1.4 ' + b'0' * 3_000_000); self.assertEqual((st, d['name'], d['size'], d['kind']), (201, 'Menu plan.pdf', 3_000_009, 'doc')); at = self.dir / 'documents' / d['id'] / 'Menu plan.pdf'; self.assertEqual((at.stat().st_mode & 0o777, at.parent.stat().st_mode & 0o777), (0o600, 0o700))
        for name, data, status in (('.env', b'A=1', 415), ('server.pem', b'x', 415), ('', b'x', 400), ('..', b'x', 400), ('a.txt', b'', 400)): self.assertEqual(self.ask(f'/projects/docs?name={name}', data)[0], status, name)
        self.assertEqual(self.ask('/projects/docs?name=a.txt', b'0' * (page.PICTURE + 1)), (413, {'error': 'That file is larger than 10 MB.'})); self.assertEqual(self.ask('/projects/docs?name=a.txt', b'x', key=False)[0], 401); self.assertEqual(self.ask('/projects/docs?name=%2Fetc%2F..%2Fpasswd%00%0A.txt', b'x')[1]['name'], 'passwd.txt')
        def get(path, key=True):
            c = http.client.HTTPConnection('127.0.0.1', self.port, timeout=8); c.request('GET', '/api' + path, headers={'Cookie': f"koi_{self.port}={(self.dir / 'run/key').read_text().strip()}"} if key else {}); r = c.getresponse(); got = r.status, r.read(), dict(r.getheaders()); c.close(); return got
        st, body, head = get(f"/projects/docs/{d['id']}"); self.assertEqual((st, len(body), head['Content-Type']), (200, 3_000_009, 'application/pdf')); self.assertEqual([get(f'/projects/docs/{x}')[0] for x in ('d-000000000000', 'd-x', '..')], [410, 410, 404]); self.assertEqual(get(f"/projects/docs/{d['id']}", key=False)[0], 401)
        page_ = self.ask('/projects/docs?name=x.html', b'<script>1</script>')[1]; self.assertIn('sandbox', get(f"/projects/docs/{page_['id']}")[2]['Content-Security-Policy'])
    def test_pictures(self):
        self.k.claude = FAKE; i = self.k.start(self.h.work); self.until(lambda: self.k.agents()[0]['state'] == 'rest'); st, b = self.ask(f'/agents/{i}/pictures', PNG + b'0' * 5_000_000); self.assertEqual(st, 201); kept = self.dir / 'talk' / i / b['id']; self.assertEqual((kept.stat().st_size, kept.stat().st_mode & 0o777), (len(PNG) + 5_000_000, 0o600)); self.assertEqual(self.ask(f'/agents/{i}/send', {'text': 'look', 'pictures': [b['id']]})[0], 202)
        self.assertEqual(self.ask(f'/agents/{i}/pictures', b'<svg>')[0], 415); st, b = self.ask(f'/agents/{i}/pictures', PNG + b'0' * page.PICTURE); self.assertEqual((st, b['error']), (413, 'That picture is larger than 10 MB.')); self.assertEqual(self.ask('/agents/koi-nope/pictures', PNG)[0], 404); self.assertEqual(self.ask(f'/agents/{i}/send', b'0' * 300_000)[0], 413)
        self.assertEqual(self.ask(f'/agents/{i}/pictures', PNG, key=False)[0], 401)
    def test_old_conversations(self):
        self.k.claude = FAKE; self.k.user = Path(self.h.tmp.name).resolve(); sid = str(uuid.uuid4()); self.h.write({**you('hi'), 'cwd': str(self.h.work)}, bot('ok'), sid=sid); st, b = self.ask('/conversations', {'text': 'hi'}); self.assertEqual((st, b['conversations'][0]['id']), (200, sid)); st, b = self.ask('/agents', {'resume': sid}); self.assertEqual(st, 201); self.until(lambda: self.k.agents()[0]['state'] == 'rest')
        st, again = self.ask('/agents', {'resume': sid}); self.assertEqual((st, again['open'], again['agent']), (409, True, b['id'])); self.assertEqual(self.ask(f"/agents/{b['id']}/continue", {})[0], 409); self.assertEqual(self.ask(f"/agents/{b['id']}/complete", {'kind': 'command', 'text': 'confi'})[1]['found'][0]['name'], '/config')
    def test_other_addresses_stay_closed(self):
        for p in ('/hook', '/page', '/account/logout', '/conversations/x', '/accounts'): self.assertEqual(self.ask(p, {})[0], 404, p)


if __name__ == '__main__': unittest.main()
