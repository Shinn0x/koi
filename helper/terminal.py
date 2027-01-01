"""The terminal in the panel: one agent's own tmux screen, carried over a WebSocket (RFC 6455).
Nothing that passes through here is ever written to a file or a log: it can hold what someone types to sign in."""
import base64, fcntl, hashlib, json, os, select, signal, socket, struct, subprocess, termios, threading, time

TEXT, KEYS, CLOSE, ASKED, ANSWER = 1, 2, 8, 9, 10
LIMIT = 65536          # the longest message a page may send
PING, SILENT, STUCK = 20, 60, 10  # seconds: ask whether it is still there, give up on a silent one, give up on one that doesn't read
MOST = 4               # terminals open at the same time


class Broken(Exception): """The other side doesn't follow the rules."""


def accept(key): return base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()).decode()


class Frames:
    """Puts messages from the page back together."""
    def __init__(self): self.data, self.kind, self.parts = b'', None, b''

    def feed(self, new):
        """The messages that are complete now: [(kind, data)]."""
        self.data += new; out = []
        while (one := self.take()) is not None:
            fin, kind, data = one
            if kind >= 8: out.append((kind, data)); continue
            if (kind == 0) == (self.kind is None): raise Broken
            self.kind, self.parts = self.kind or kind, self.parts + data
            if len(self.parts) > LIMIT: raise Broken
            if fin: out.append((self.kind, self.parts)); self.kind, self.parts = None, b''
        return out

    def take(self):
        d = self.data
        if len(d) < 2: return None
        fin, kind, n, at = d[0] & 0x80, d[0] & 15, d[1] & 0x7f, 2
        if d[0] & 0x70 or not d[1] & 0x80 or kind not in (0, TEXT, KEYS, CLOSE, ASKED, ANSWER) or kind >= 8 and (n > 125 or not fin): raise Broken
        if n > 125:
            size = 2 if n == 126 else 8
            if len(d) < 2 + size: return None
            n, at = int.from_bytes(d[2:2 + size], 'big'), 2 + size
        if n > LIMIT: raise Broken
        if len(d) < at + 4 + n: return None
        mask, data = d[at:at + 4], d[at + 4:at + 4 + n]; self.data = d[at + 4 + n:]
        return bool(fin), kind, (int.from_bytes(data, 'big') ^ int.from_bytes((mask * (n // 4 + 1))[:n], 'big')).to_bytes(n, 'big')


def frame(kind, data):
    n = len(data); return bytes([0x80 | kind]) + (bytes([n]) if n < 126 else b'\x7e' + struct.pack('>H', n) if n < 65536 else b'\x7f' + struct.pack('>Q', n)) + data


def a_size(v): return (v[0], v[1]) if isinstance(v, list) and len(v) == 2 and all(type(n) is int for n in v) and 10 <= v[0] <= 500 and 4 <= v[1] <= 300 else None


class Terminal:
    """A program with a terminal of its own."""
    def __init__(self, argv, env, cols=80, rows=24):
        self.fd, inside = os.openpty(); self.closing = threading.Lock(); os.set_blocking(self.fd, False)
        try: self.fit(cols, rows); self.process = subprocess.Popen(argv, stdin=inside, stdout=inside, stderr=inside, env={**env, 'TERM': 'xterm-256color', 'COLORTERM': 'truecolor'}, start_new_session=True)
        except BaseException: os.close(self.fd); self.fd = None; raise
        finally: os.close(inside)

    def fit(self, cols, rows): fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack('HHHH', rows, cols, 0, 0))
    def size(self, cols, rows): self.fit(cols, rows); self.alive() and self.process.send_signal(signal.SIGWINCH)
    def alive(self): return self.process.poll() is None
    def wait(self, seconds): return self.fd is not None and bool(select.select([self.fd], [], [], seconds)[0])

    def read(self):
        """What the screen shows next. Empty when the program has ended."""
        try: return os.read(self.fd, LIMIT)
        except BlockingIOError: return b''
        except OSError: return b''  # Linux says it this way

    def write(self, data):
        end = time.monotonic() + STUCK
        while data:
            try: data = data[os.write(self.fd, data):]
            except BlockingIOError:
                if time.monotonic() > end or not self.alive(): raise Broken from None
                select.select([], [self.fd], [], .2)

    def close(self):
        """Leaves. For tmux this only takes the visitor away, the agent stays."""
        with self.closing:
            if self.fd is None: return
            os.close(self.fd); self.fd = None
        self.process.poll() is None and self.process.terminate()
        try: self.process.wait(2)
        except subprocess.TimeoutExpired: self.process.kill(); self.process.wait()


class Rooms:
    """Who looks at which terminal, so each window can say that another one types there too."""
    def __init__(self): self.lock, self.all = threading.Lock(), {}

    def come(self, name, line): self.tell(name, lambda room: room.append(line))
    def go(self, name, line): self.tell(name, lambda room: line in room and room.remove(line))
    def tell(self, name, change):
        with self.lock:
            room = self.all.setdefault(name, []); change(room); now = list(room)
            if not room: del self.all[name]
        for line in now:
            try: line.say('open', others=len(now) - 1)
            except OSError: pass  # that one is leaving


class Line:
    """One visitor: what it types goes to the terminal, what the terminal shows goes to it."""
    def __init__(self, sock): self.sock, self.frames, self.turn = sock, Frames(), threading.Lock(); sock.settimeout(STUCK)  # a visitor who stops reading holds up only itself, and is let go

    def send(self, kind, data):
        with self.turn: self.sock.sendall(frame(kind, data))
    def say(self, state, **more): self.send(TEXT, json.dumps({'state': state, **more}).encode())
    def bye(self, code=1000): self.send(CLOSE, struct.pack('>H', code))

    def heard(self):
        data = self.sock.recv(LIMIT)
        if not data: raise EOFError
        return self.frames.feed(data)

    def carry(self, start, why, opened):
        """start(cols, rows) opens the terminal once the page has said its size. why() says how it ended. opened() tells every window of this agent."""
        term, heard, asked = None, time.monotonic(), time.monotonic()
        try:
            while True:
                ready = select.select([self.sock, *([term.fd] if term else [])], [], [], min(PING, SILENT) / 2)[0]; now = time.monotonic()
                if self.sock in ready:
                    heard = now
                    for kind, data in self.heard():
                        if kind == CLOSE: return self.bye()
                        elif kind == ASKED: self.send(ANSWER, data)
                        elif kind == TEXT:
                            try: size = a_size(json.loads(data).get('size'))
                            except (ValueError, AttributeError): size = None
                            if not size: raise Broken
                            if term: term.size(*size)
                            else: term = start(*size); opened()
                        elif kind == KEYS and term: term.write(data)
                if term and term.fd in ready:
                    if data := term.read(): self.send(KEYS, data)
                    elif not term.alive() or not term.wait(.05): term.close(); self.say(why()); return self.bye()
                if now - heard > SILENT: return self.bye(1001)
                if now - asked > PING: asked = now; self.send(ASKED, b'')
        except Broken: self.bye(1002)
        except (EOFError, OSError, ValueError): pass
        finally:
            if term: term.close()
