#!/usr/bin/env python3
"""Koi's page server: checks the key, serves the page, and passes /api to the helper on this computer.
It runs inside the helper, and by itself in Docker, so there is only one set of checks."""
import hashlib, hmac, http.client, http.server, json, os, re, select, signal, socket, socketserver, sys, threading, urllib.parse
from pathlib import Path

TYPES = {'html': 'text/html; charset=utf-8', 'css': 'text/css; charset=utf-8', 'js': 'text/javascript; charset=utf-8', 'svg': 'image/svg+xml', 'png': 'image/png', 'woff2': 'font/woff2', 'txt': 'text/plain; charset=utf-8'}
VIEW = {**dict.fromkeys(('md', 'txt', 'csv', 'tsv'), TYPES['txt']), 'html': TYPES['html'], 'svg': TYPES['svg'], 'png': 'image/png', 'jpg': 'image/jpeg', 'jpeg': 'image/jpeg', 'gif': 'image/gif', 'webp': 'image/webp', 'pdf': 'application/pdf'}
SEEN = ('image/avif', 'image/bmp', 'image/x-icon')  # more kinds of pictures in a review
PAGE_RULES = "default-src 'none'; script-src 'self'; style-src 'self' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; img-src 'self' data: blob:; connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
# A file an agent made may hold anything: it can show itself, but not load things from elsewhere. Only a web page can run scripts.
FILE_RULES = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:; font-src data:; frame-ancestors 'self'"
# A web page may run its own scripts, in a box of its own: no cookies, no way to Koi's page, and nothing to or from the network except the fonts Koi uses too.
HTML_RULES = "sandbox allow-scripts allow-forms; default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline' https://fonts.googleapis.com; img-src data: blob:; media-src data: blob:; font-src data: https://fonts.gstatic.com; form-action 'none'; base-uri 'none'; frame-ancestors 'self'"
PDF_RULES = "frame-ancestors 'self'"  # browsers' own PDF viewers don't start inside a sandbox
LOCKED_RULES = "default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'"
LOCKED = """<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>Koi needs its key</title><style>html{-webkit-user-select:none;user-select:none}code{-webkit-user-select:text;user-select:text}::selection{background:#a8d4ec;color:#1a1a1a}body{font:1rem/1.6 Inter,system-ui,sans-serif;color:#1a1a1a;background:#fff;display:grid;place-content:center;min-height:90vh;margin:0;padding:1rem}main{max-width:26rem;border:1.5px solid #1a1a1a;border-radius:24px;padding:2rem;box-shadow:-8px 8px 0 #ffb08a}h1{font-size:1.75rem;line-height:1.1;letter-spacing:-.025em;margin:0 0 .75rem}p{margin:.5rem 0;color:#57534e}code{background:#f5f5f4;color:#1a1a1a;border-radius:8px;padding:.15rem .5rem}</style><main><h1>Koi needs its key</h1><p>In a terminal on the computer where Koi runs, type:</p><p><code>koi url</code></p><p>Then open the address it shows.</p></main></html>"""
LIMIT, PICTURE = 200000, 10 * 1024 * 1024
NONCE = re.compile(r'[A-Za-z0-9+/]{22}==')
HOST = re.compile(r'(localhost|127\.0\.0\.1|\[::1\])(:[0-9]+)?')  # names that always mean this computer, so another site can't point its own name here
API = re.compile(r'/api/(events|folders|conversations|account(/login)?|model|rules/(read|save|undo|projects|write(/look|/stop)?|old|old/text)|alerts(/[A-Za-z0-9_-]+)*|github(/login)?|(agents|projects)(/[A-Za-z0-9_-]+)*)')  # only these go through. /hook, /told and /page, which are not for the page, must not
TERMINAL = re.compile(r'/api/agents/[A-Za-z0-9_-]+/terminal')
CHANGES = re.compile(r'/api/agents/[A-Za-z0-9_-]+/changes(/file|/picture)?')  # the only ones that take more after a ?
EARLIER = re.compile(r'/api/agents/[A-Za-z0-9_-]+/earlier')  # older messages of a chat, and from where
PICTURES = re.compile(r'/api/agents/[A-Za-z0-9_-]+/pictures')
DOCS = re.compile(r'/api/projects/docs')  # a document for a task. Its name comes after the ?
FILE = re.compile(r'/agents/[^/]+/files/[^/]+|/projects/docs/[^/]+')
SHOT = re.compile(r'/agents/[^/]+/pictures/[A-Za-z0-9_-]+')  # a picture in one of your messages
SHOTS = {f'image/{k}': k for k in ('png', 'jpeg', 'gif', 'webp')}

same = lambda a, b: hmac.compare_digest(hashlib.sha256(a.encode()).digest(), hashlib.sha256(b.encode()).digest())


class ToHelper(http.client.HTTPConnection):
    def __init__(self, path): super().__init__('koi'); self.path = str(path)
    def connect(self): self.sock = self.line = socket.socket(socket.AF_UNIX); self.sock.connect(self.path)
    def hang_up(self):
        try: self.line.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError): pass


class Page(http.server.BaseHTTPRequestHandler):
    protocol_version = 'HTTP/1.1'
    timeout = 30  # a visitor who stops halfway through a request is let go
    unread = 0

    def log_message(self, *a): pass
    def do_GET(self): self.answer()
    do_HEAD = do_POST = do_GET
    def send_error(self, code, message=None, explain=None):
        """Python's own refusals: broken requests and methods Koi doesn't have."""
        self.close_connection = True; self.sorry(405 if code == 501 else code, 'Koi doesn’t do that.' if code == 501 else 'Koi couldn’t read that request.')

    # ---- answers
    def begin(self, status, headers):
        self.send_response_only(status); self.send_header('Date', self.date_time_string())
        for k, v in {'Content-Security-Policy': PAGE_RULES, 'Cache-Control': 'no-store', 'X-Content-Type-Options': 'nosniff', 'Referrer-Policy': 'no-referrer', 'Cross-Origin-Resource-Policy': 'same-origin', **headers}.items():
            for one in v if isinstance(v, list) else [v]: self.send_header(k, one)
        if self.close_connection: self.send_header('Connection', 'close')
        self.end_headers()

    def send(self, status, body=b'', **headers):
        self.skip_unread(); body = body.encode() if isinstance(body, str) else body; self.begin(status, {'Content-Length': str(len(body)), **{k.replace('_', '-'): v for k, v in headers.items()}})
        if getattr(self, 'command', '') != 'HEAD': self.wfile.write(body)

    def sorry(self, status, error): self.send(status, json.dumps({'error': error}, ensure_ascii=False), Content_Type='application/json')

    def skip_unread(self):
        """A refused message still has to be read, or its rest would look like the next request."""
        if self.unread > PICTURE * 2: self.close_connection = True; self.unread = 0
        while self.unread > 0:
            part = self.rfile.read(min(self.unread, 65536)); self.unread = self.unread - len(part) if part else 0

    # ---- questions
    def key(self):
        try: return (self.server.run / 'key').read_text().strip()
        except OSError: return ''

    def allowed(self, given): k = self.key(); return bool(k) and bool(given) and same(given, k)

    def answer(self):
        if self.request_version == 'HTTP/0.9': self.unread = 0; self.close_connection = True; return  # it has no headers to check
        self.unread = 0; lengths = self.headers.get_all('Content-Length') or []
        if self.headers.get('Transfer-Encoding') or len(lengths) > 1 or lengths and not re.fullmatch('[0-9]{1,15}', lengths[0]): self.close_connection = True; return self.sorry(400, 'Koi couldn’t read that request.')
        self.unread = int(lengths[0]) if lengths else 0; host = self.headers.get('Host', '')
        if not HOST.fullmatch(host): return self.sorry(403, 'Open Koi at localhost.')
        raw, _, query = self.path.partition('?'); asked = urllib.parse.parse_qs(query, keep_blank_values=True); path = urllib.parse.unquote(raw); port = re.search(r':([0-9]+)$', host)

        # A browser sends a cookie to every port of one name, and previews run at 127.0.0.1. So the page is only at localhost, and the key never stays at another name.
        if not host.startswith('localhost') and self.command != 'POST' and not path.startswith('/api/'):
            return self.send(303, Location=f"http://localhost{port[0] if port else ''}{self.path}", Set_Cookie=[f'{c}=; HttpOnly; SameSite=Strict; Path=/; Max-Age=0' for c in sorted(set(re.findall(r'(?:^|;\s*)(koi_[0-9]+)=', self.headers.get('Cookie', ''))))])
        if path == '/' and self.allowed(asked.get('key', [''])[0]): return self.send(303, Location='/', Set_Cookie=f'koi_{port[1] if port else 80}={self.key()}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000')
        api = path.startswith('/api/')
        # Browsers share cookies between ports, so each Koi has its own name and looks for its own key.
        if not any(self.allowed(c) for c in re.findall(r'(?:^|;\s*)koi_[0-9]+=([^;]*)', self.headers.get('Cookie', ''))):
            return self.sorry(401, 'Koi needs its key. Run koi url and open the address it shows.') if api else self.send(401, LOCKED, Content_Type=TYPES['html'], Content_Security_Policy=LOCKED_RULES)
        if not api:
            if self.command == 'POST': return self.sorry(405, 'Koi doesn’t do that.')
            found = self.server.files.get('/index.html' if path == '/' else path)
            return self.send(200, found[1], Content_Type=found[0], Cache_Control='no-cache') if found else self.sorry(404, 'Not found.')

        if not (API.fullmatch(raw) or raw == '/api/usage' and self.command != 'POST'): return self.sorry(404, 'Koi doesn’t know that address.')
        if TERMINAL.fullmatch(raw): return self.terminal(raw[4:], host)
        if not query.isascii(): return self.sorry(400, 'Koi couldn’t read that request.')
        if self.command != 'POST': return self.pass_on(raw[4:] + (f'?{query}' if query and (CHANGES.fullmatch(raw) or EARLIER.fullmatch(raw)) else ''), 'download' in asked)
        if self.headers.get('Origin') != f'http://{host}': return self.sorry(403, 'That request came from another site.')
        photo, doc = PICTURES.fullmatch(raw), DOCS.fullmatch(raw)
        if self.unread > (PICTURE if photo or doc else LIMIT): return self.sorry(413, 'That picture is larger than 10 MB.' if photo else 'That file is larger than 10 MB.' if doc else 'That message is too long.')
        body = self.rfile.read(self.unread); short = len(body) < self.unread; self.unread = 0
        if short: self.close_connection = True; return
        self.pass_on(raw[4:] + (f'?{query}' if query and doc else ''), False, body)

    # ---- the helper
    def pass_on(self, path, download, body=None):
        up = ToHelper(self.server.run / 'koi.sock')
        try: up.request(self.command, path, body, {'Content-Type': 'application/json'} if body is not None else {}); r = up.getresponse()
        except (OSError, http.client.HTTPException): up.close(); return self.sorry(503, 'Koi’s helper isn’t running. Start it with: koi up')
        try:
            if path == '/events' and r.status == 200: return self.stream(up, r)
            if SHOT.fullmatch(path) and self.command == 'GET' and r.status == 200: return self.shot(r, download)
            if (m := CHANGES.fullmatch('/api' + path.partition('?')[0])) and m[1] == '/picture' and r.status == 200: kind = r.getheader('Content-Type'); return self.send(200, r.read(), Content_Type=kind if kind in VIEW.values() or kind in SEEN else 'application/octet-stream', Content_Security_Policy=FILE_RULES)
            if not (FILE.fullmatch(path) and r.status == 200): return self.send(r.status, r.read(), Content_Type=r.getheader('Content-Type') or 'application/json')
            self.skip_unread(); self.begin(200, self.file_headers(r, download)); left = 0 if self.command == 'HEAD' else int(r.getheader('Content-Length') or 0)
            while left > 0:
                part = r.read(min(left, 65536))
                if not part: self.close_connection = True; break
                self.wfile.write(part); left -= len(part)
        finally: r.close(); up.close()

    def shot(self, r, download):
        """Only a real picture gets through, and never as something a browser would run."""
        kind = r.getheader('Content-Type'); data = r.read(PICTURE + 1)
        if kind not in SHOTS or len(data) > PICTURE: return self.sorry(410, 'Image not available.')
        self.send(200, data, Content_Type=kind, Content_Security_Policy=FILE_RULES, Content_Disposition=f"{'attachment' if download else 'inline'}; filename=picture.{SHOTS[kind].replace('jpeg', 'jpg')}")

    def terminal(self, path, host):
        """Browsers let any site open a WebSocket to this computer, so it must come from Koi's own page. Then the bytes only pass through."""
        ask = self.headers.get
        if ask('Origin') != f'http://{host}': return self.sorry(403, 'That request came from another site.')
        if self.command != 'GET' or self.unread or (ask('Upgrade') or '').lower() != 'websocket' or ask('Sec-WebSocket-Version') != '13' or not NONCE.fullmatch(ask('Sec-WebSocket-Key') or ''): return self.sorry(426, 'This address is for the terminal.')
        up = ToHelper(self.server.run / 'koi.sock')
        try:
            up.request('GET', path, headers={'Upgrade': 'websocket', 'Connection': 'Upgrade', 'Sec-WebSocket-Key': ask('Sec-WebSocket-Key')}); there = up.line; there.settimeout(20); head = b''
            while not head.endswith(b'\r\n\r\n') and len(head) < 4096 and (c := there.recv(1)): head += c  # not one byte more: what follows is the terminal
            status = int(head.split()[1])
        except (OSError, http.client.HTTPException, ValueError, IndexError): up.close(); return self.sorry(503, 'Koi’s helper isn’t running. Start it with: koi up')
        try:
            if status != 101: return self.sorry(status, 'That agent has no terminal here.' if status == 404 and '/login-' not in path else 'That sign-in is over. Start it again.' if status == 404 else 'The terminal didn’t open. Try again.')
            self.close_connection = True; here = self.connection; here.settimeout(20); here.sendall(head)
            while True:
                for s in select.select([here, there], [], [])[0]:
                    part = s.recv(65536)
                    if not part: return
                    (there if s is here else here).sendall(part)
        except (OSError, ValueError): pass
        finally: up.hang_up(); up.close()

    def file_headers(self, r, download):
        m = re.search(r"filename\*=UTF-8''(\S+)", r.getheader('Content-Disposition') or ''); name = m[1] if m else 'file'; kind = VIEW.get(name.rsplit('.', 1)[-1].lower())
        return {'Content-Type': kind or 'application/octet-stream', 'Content-Length': r.getheader('Content-Length') or '0', 'Content-Disposition': f"{'inline' if kind and not download else 'attachment'}; filename*=UTF-8''{name}", 'Content-Security-Policy': PDF_RULES if kind == VIEW['pdf'] else HTML_RULES if kind == VIEW['html'] else FILE_RULES}

    def stream(self, up, r):
        """Live updates, until one side leaves."""
        self.close_connection = True; self.begin(200, {'Content-Type': 'text/event-stream'}); over = threading.Event()
        def watch():
            while not over.is_set():
                try:
                    if select.select([self.connection], [], [], 5)[0]: break  # the page has nothing more to say, so this means it left
                except (OSError, ValueError): break
            up.hang_up()
        threading.Thread(target=watch, daemon=True).start()
        try:
            while part := r.read1(65536): self.wfile.write(part); self.wfile.flush()
        except (OSError, ValueError, http.client.HTTPException): pass
        finally: over.set()

    def handle(self):
        try: super().handle()
        except (ConnectionError, TimeoutError): pass


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True; request_queue_size = 64
    def __init__(self, run, web, port, host):
        self.run, web = Path(run), Path(web)
        # The page's own files are read once. Nothing else on the disk can ever be asked for.
        self.files = {'/' + f.relative_to(web).as_posix(): (TYPES.get(f.suffix[1:], 'application/octet-stream'), f.read_bytes()) for f in web.rglob('*') if f.is_file()}
        if '/index.html' not in self.files: raise FileNotFoundError(f'Koi’s page isn’t in {web}')
        self.guests, self.door = set(), threading.Lock(); super().__init__((host, port), Page)
    def server_bind(self): socketserver.TCPServer.server_bind(self); self.server_name, self.server_port = self.server_address[:2]  # without asking the network for this computer's name
    def process_request(self, request, address):
        with self.door: self.guests.add(request)
        super().process_request(request, address)
    def shutdown_request(self, request):
        with self.door: self.guests.discard(request)
        super().shutdown_request(request)
    def stop(self):
        """Closes the page for everyone, live updates too."""
        self.shutdown(); self.server_close()
        with self.door: guests = list(self.guests)
        for g in guests:
            try: g.shutdown(socket.SHUT_RDWR)
            except OSError: pass


def serve(run, web, port, host='127.0.0.1'): return Server(run, web, port, host)


def main(args):
    here, env = Path(__file__).resolve().parent, os.environ.get
    if args == ['install']: import pack; return pack.main([])
    signal.signal(signal.SIGTERM, lambda *a: os._exit(0)); s = serve(env('KOI_RUN') or '/koi', env('KOI_WEB') or here.parent / 'web/dist', int(env('KOI_PORT') or 4747), env('KOI_HOST') or '127.0.0.1')
    print(f'Koi’s page is ready on port {s.server_port}. Run koi url to see its address.', flush=True); s.serve_forever()


if __name__ == '__main__':
    try: sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt: sys.exit(130)
