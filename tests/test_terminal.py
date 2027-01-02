import base64, json, os, socket, struct, subprocess, sys, threading, time, unittest
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import koi, page, system, terminal
from tests.fixtures import Home
from tests.pace import SLOW

KEY = 'dGhlIHNhbXBsZSBub25jZQ=='
OLD_CONF = 'set -g status off\nset -g mouse on\nset -sg escape-time 10\nset -g default-terminal tmux-256color\n'
def frame(kind, data=b'', *, masked=True, fin=True, rsv=0):
    n = len(data); head = bytes([(0x80 if fin else 0) | rsv | kind]); m = 0x80 if masked else 0
    head += bytes([m | n]) if n < 126 else bytes([m | 126]) + struct.pack('>H', n) if n < 65536 else bytes([m | 127]) + struct.pack('>Q', n)
    mask = os.urandom(4) if masked else b''; return head + mask + (bytes(b ^ mask[i % 4] for i, b in enumerate(data)) if masked else data)


class Frames(unittest.TestCase):
    def test_the_answer_from_the_standard(self): self.assertEqual(terminal.accept(KEY), 's3pPLMBiTxaQ9kYGzzhZRbK+xOo=')
    def test_messages_arrive_whole_however_they_are_cut(self):
        said = frame(2, b'hello') + frame(1, b'{"a":1}') + frame(2, b'x' * 300) + frame(2, b'ab', fin=False) + frame(9, b'p') + frame(0, b'cd'); want = [(2, b'hello'), (1, b'{"a":1}'), (2, b'x' * 300), (9, b'p'), (2, b'abcd')]
        for step in (1, 7, len(said)): f = terminal.Frames(); self.assertEqual([m for i in range(0, len(said), step) for m in f.feed(said[i:i + step])], want)
    def test_broken_ones_are_refused(self):
        for name, bad in {'not masked': frame(2, b'x', masked=False), 'reserved bits': frame(2, b'x', rsv=0x40), 'unknown kind': frame(3, b'x'), 'too long': frame(2, b'x' * 70000), 'long ping': frame(9, b'x' * 200), 'ping in parts': frame(9, b'x', fin=False), 'nothing to go on with': frame(0, b'x'), 'too long in parts': frame(2, b'x' * 60000, fin=False) + frame(0, b'x' * 60000), 'new one inside another': frame(2, b'a', fin=False) + frame(2, b'b')}.items():
            with self.subTest(name), self.assertRaises(terminal.Broken): terminal.Frames().feed(bad)
    def test_a_long_length_is_refused_before_it_arrives(self):
        with self.assertRaises(terminal.Broken): terminal.Frames().feed(bytes([0x82, 0xff]) + struct.pack('>Q', 2 ** 40))


class Base(unittest.TestCase):
    def setUp(self):
        self.h = Home(); self.addCleanup(self.h.close); self.dir = Path(self.h.tmp.name) / 'state'; self.dir.mkdir()
    def tmux(self): t = koi.Tmux(self.dir, system.here()); self.addCleanup(lambda: t.run('kill-server')); return t
    def until(self, what, seconds=6):
        end = time.time() + seconds * SLOW
        while time.time() < end:
            if v := what(): return v
            time.sleep(.03)
        self.fail('waited too long')


class Attached(Base):
    """A real tmux with a real terminal on it."""
    def setUp(self): super().setUp(); self.t = self.tmux(); self.a, self.b = (self.t.start(self.h.work, ['cat']) for _ in 'ab'); self.until(lambda: self.places()[0].count('') == 1 and all(x.endswith((' cat', ' sh')) for x in self.places()[0] if x))
    def size(self, name=None): return self.t.run('display-message', '-p', '-t', f'={name or self.a}:', '#{window_width}x#{window_height}').stdout.strip()
    def open(self, cols=100, rows=30): x = terminal.Terminal(self.t.command('attach-session', '-t', f'={self.a}'), koi.clean_env(), cols, rows); self.addCleanup(x.close); self.until(lambda: self.size() == f'{cols}x{rows}'); return x
    def drain(self, x, seconds=.25):
        out = b''
        while x.wait(seconds): out += x.read()
        return out
    def places(self): return sorted(self.t.run('list-panes', '-a', '-F', '#{session_name} #{pane_current_command}').stdout.split('\n')), self.t.run('list-clients', '-F', '#{client_session}').stdout.strip()

    WAYS = {'new window': b'\x02c', 'split': b'\x02%', 'split down': b'\x02"', 'command line': b'\x02:new-window\r', 'other agent': b'\x02)', 'pick an agent': b'\x02s\x1b[B\r', 'pick a window': b'\x02w\x1b[B\r', 'right-click menu': b'\x1b[<2;20;10M\x1b[<2;20;10mh', 'menu with alt': b'\x1b[<10;20;10M\x1b[<10;20;10mh', 'own menu': b'\x02>h', 'suspend': b'\x02\x1a',
            'search while scrolled up': b'\x1b[<64;20;10M\x13x" ; new-window ; send "\r', 'search the other way': b'\x1b[<64;20;10M/x" ; new-window ; send "\r', 'line while scrolled up': b'\x1b[<64;20;10Mg1" ; new-window ; send "\r'}
    def test_nothing_leads_out_of_the_agent(self):
        x = self.open(); before = self.places(); self.drain(x); self.assertEqual(before[1], self.a)
        for name, keys in self.WAYS.items():
            with self.subTest(name): x.write(keys); self.drain(x); self.assertEqual(self.places(), before); x.write(b'q\x1b'); self.drain(x, .1); self.t.unscroll(self.a)
        self.assertTrue(x.alive())
    def test_an_agent_from_an_older_koi_is_locked_too(self):
        self.t.run('kill-server'); self.until(lambda: self.t.run('list-sessions').returncode); self.t.sock.unlink(missing_ok=True); self.t.conf.write_text(OLD_CONF); subprocess.run(['tmux', '-S', str(self.t.sock), '-f', str(self.t.conf), 'new-session', '-d', '-s', 'koi-old', 'cat'], check=True); self.assertIn('new-window', self.t.run('list-keys').stdout)
        koi.Tmux(self.dir, system.here()); keys = self.t.run('list-keys').stdout; self.assertIn('detach-client', keys)
        for word in ('new-window', 'split-window', 'command-prompt', 'display-menu', 'choose-tree', 'switch-client', 'run-shell', 'respawn', 'confirm-before', 'copy-pipe', 'suspend-client'): self.assertNotIn(word, keys)
    def test_ctrl_b_still_reaches_claude(self): x = self.open(); self.drain(x); x.write(b'\x02\x02'); self.assertIn(b'^B', self.until(lambda: self.drain(x)))
    def test_the_screen_gets_its_size_back(self):
        x, y = self.open(60, 20), self.open(90, 25); y.close(); self.t.left(self.a); self.until(lambda: self.size() == '60x20'); x.close(); self.t.left(self.a); self.until(lambda: self.size() == '180x50'); z = self.open(70, 22); z.size(75, 23); self.until(lambda: self.size() == '75x23')
    def test_closing_leaves_the_agent_alone(self): x = self.open(); x.close(); x.close(); self.assertFalse(x.alive()); self.assertIn(self.a, [p['name'] for p in self.t.panes().values()]); self.assertEqual(self.places()[1], '')
    def test_odd_sizes_are_refused(self):
        for bad in (None, [], [80], [80, 24, 1], ['80', '24'], [0, 24], [80, 10 ** 6], [True, 24], [80.5, 24], {'a': 1}): self.assertIsNone(terminal.a_size(bad), bad)
        self.assertEqual(terminal.a_size([80, 24]), (80, 24))


class Visitor:
    """A browser's side of the connection."""
    def __init__(self, test, port, path, **change):
        self.s = socket.create_connection(('127.0.0.1', port), timeout=5); test.addCleanup(self.s.close); key = (test.dir / 'run/key').read_text().strip()
        heads = {'Host': f'localhost:{port}', 'Origin': f'http://localhost:{port}', 'Cookie': f'koi_{port}={key}', 'Upgrade': 'websocket', 'Connection': 'Upgrade', 'Sec-WebSocket-Key': KEY, 'Sec-WebSocket-Version': '13', **{k.replace('_', '-'): v for k, v in change.items()}}
        self.s.sendall((f'GET {path} HTTP/1.1\r\n' + ''.join(f'{k}: {v}\r\n' for k, v in heads.items() if v is not None) + '\r\n').encode()); head = b''
        while b'\r\n\r\n' not in head and (c := self.s.recv(1)): head += c
        self.head, self.status = head.decode(), int(head.split()[1]) if head else 0; self.buffer = b''
    def more(self, n):
        while len(self.buffer) < n:
            part = self.s.recv(65536)
            if not part: raise EOFError
            self.buffer += part
        out, self.buffer = self.buffer[:n], self.buffer[n:]; return out
    def read(self):
        a, n = self.more(2); assert not n & 0x80, 'the server must not mask'; n = struct.unpack('>H', self.more(2))[0] if n == 126 else struct.unpack('>Q', self.more(8))[0] if n == 127 else n; return a & 15, self.more(n)
    def say(self, kind, data=b'', **more): self.s.sendall(frame(kind, data, **more))
    def until(self, want):
        got = b''
        while want not in got: got += self.read()[1]
        return got
    def ends(self):
        """What it still says before it hangs up."""
        out = []
        try:
            while True: out.append(self.read())
        except (EOFError, ConnectionError): return out


class Through(Base):
    """The whole way: a visitor, the page server, the helper, tmux."""
    def setUp(self):
        super().setUp(); self.k = koi.Koi(self.h.home, self.dir); self.addCleanup(lambda: self.k.tmux.run('kill-server')); self.a = self.k.tmux.start(self.h.work, ['cat']); self.helper = koi.serve(self.k); threading.Thread(target=self.helper.serve_forever, daemon=True).start()
        web = Path(self.h.tmp.name) / 'web'; web.mkdir(); (web / 'index.html').write_text('x'); self.page = page.serve(self.dir / 'run', web, 0); threading.Thread(target=self.page.serve_forever, daemon=True).start(); self.port = self.page.server_port
        self.addCleanup(lambda: (self.page.stop(), self.helper.shutdown(), self.helper.server_close()))
    def visit(self, path=None, **change): return Visitor(self, self.port, path or f'/api/agents/{self.a}/terminal', **change)
    def clients(self): return len(self.k.tmux.run('list-clients').stdout.splitlines())

    def test_keys_and_screen(self):
        v = self.visit(); self.assertEqual(v.status, 101); self.assertIn('s3pPLMBiTxaQ9kYGzzhZRbK+xOo=', v.head); v.say(1, b'{"size":[90,20]}'); self.assertEqual(json.loads(v.read()[1]), {'state': 'open', 'others': 0}); v.say(2, 'héllo 🐟\r'.encode()); v.until('héllo 🐟'.encode())
        self.until(lambda: self.k.tmux.run('display-message', '-p', '-t', f'={self.a}:', '#{window_width}x#{window_height}').stdout.strip() == '90x20'); v.say(9, b'there?')
        while (m := v.read())[0] != 10: pass
        self.assertEqual(m[1], b'there?'); v.say(8, struct.pack('>H', 1000)); self.assertEqual(v.ends()[-1][0], 8); self.until(lambda: self.clients() == 0); self.assertIn(self.a, [p['name'] for p in self.k.tmux.panes().values()])
    def test_strangers_are_refused_before_the_helper_hears_of_it(self):
        with mock.patch.object(page, 'ToHelper', side_effect=AssertionError('asked the helper')):
            for name, status, change in (('no key', 401, {'Cookie': None}), ('wrong key', 401, {'Cookie': f'koi_{self.port}=no'}), ('no origin', 403, {'Origin': None}), ('another site', 403, {'Origin': 'http://evil.example'}), ('another port', 403, {'Origin': 'http://localhost:1'}), ('null', 403, {'Origin': 'null'}), ('another name', 403, {'Host': 'evil.example'}),
                                         ('a plain visit', 426, {'Upgrade': None}), ('old version', 426, {'Sec_WebSocket_Version': '8'}), ('no nonce', 426, {'Sec_WebSocket_Key': None}), ('odd nonce', 426, {'Sec_WebSocket_Key': 'x'}), ('a body', 400, {'Transfer_Encoding': 'chunked'})):
                with self.subTest(name): v = self.visit(**change); self.assertEqual(v.status, status); self.assertNotIn('Sec-WebSocket-Accept', v.head)
        self.assertEqual(self.clients(), 0)
    def test_only_koi_agents(self):
        self.k.tmux.run('new-session', '-d', '-s', 'mine', 'cat')
        for i in ('mine', 'koi-nope', '1-2', '='+self.a, f'..%2F{self.a}', self.a[:-1]): self.assertEqual(self.visit(f'/api/agents/{i}/terminal').status, 404, i)
        self.k.tmux.kill(self.a); self.assertEqual(self.visit().status, 404); self.assertEqual(self.clients(), 0)
    def test_the_end_of_the_agent_is_said(self):
        v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.read(); self.k.tmux.kill(self.a); said = v.ends(); self.assertIn((1, b'{"state": "ended"}'), said); self.assertEqual(said[-1][0], 8)
    def test_leaving_with_ctrl_b_d_is_not_the_end(self): v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.until(b'"others": 0'); time.sleep(.5); v.say(2, b'\x02d'); self.assertIn((1, b'{"state": "left"}'), v.ends())
    def test_each_window_knows_about_the_others(self):
        v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.until(b'"others": 0'); w = self.visit(); w.say(1, b'{"size":[80,20]}'); w.until(b'"others": 1'); v.until(b'"others": 1'); w.s.close(); v.until(b'"others": 0')
    def test_at_most_four(self):
        all_ = [self.visit() for _ in range(4)]
        for v in all_: v.say(1, b'{"size":[90,20]}'); self.assertIn(b'open', v.read()[1])
        v = self.visit(); self.assertEqual(v.status, 101); self.assertIn((1, b'{"state": "full"}'), v.ends()); all_[0].s.close(); self.until(lambda: self.clients() == 3); v = self.visit(); v.say(1, b'{"size":[90,20]}'); self.assertIn(b'open', v.read()[1])
    def test_broken_messages_end_only_that_terminal(self):
        for bad in (frame(2, b'x', masked=False), frame(2, b'x' * 70000), frame(1, b'not json'), frame(1, b'{"size":[0,0]}')): v = self.visit(); v.s.sendall(bad); self.assertEqual([m for m in v.ends() if m[0] != 8], []); self.until(lambda: self.clients() == 0)
        self.assertIn(self.a, [p['name'] for p in self.k.tmux.panes().values()])
    def test_a_silent_or_stuck_visitor_is_let_go(self):
        with mock.patch.object(terminal, 'PING', .2), mock.patch.object(terminal, 'SILENT', 1.5), mock.patch.object(terminal, 'STUCK', .5):
            v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.until(b'open'); self.until(lambda: self.clients() == 1); start = time.time(); self.assertIn(9, [m[0] for m in v.ends()]); self.assertLess(time.time() - start, 5 * SLOW); self.until(lambda: self.clients() == 0)
            v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.until(b'open'); self.until(lambda: self.clients() == 1); end = time.time() + 2.5
            while time.time() < end: v.say(10); self.assertEqual(self.clients(), 1); time.sleep(.1)
    def test_stopping_the_page_closes_terminals(self): v = self.visit(); v.say(1, b'{"size":[90,20]}'); v.read(); self.until(lambda: self.clients() == 1); self.page.stop(); v.ends(); self.until(lambda: self.clients() == 0)


if __name__ == '__main__': unittest.main()
