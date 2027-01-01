"""Signing in to Claude. Koi only asks Claude Code whether you are signed in, and shows its own sign-in.
What that says about you, and what you type there, goes straight to the page and is never kept."""
import json, secrets, subprocess, threading, time
import terminal
from refused import Refused

WAITS = 60  # seconds until a sign-in that nobody opened is forgotten


class Account:
    def set_door(self): self.door, self.login, self.seen = threading.Lock(), None, (0, None); self.paid = None

    def account(self):
        """The exit code says it: 0 is signed in, 1 is not. From the rest only the kind of account is kept, one word. The other parts could name you."""
        at, known = self.seen
        if time.monotonic() - at < (30 if known else 3) and at: return {'signedIn': known}
        try: r = subprocess.run([*self.claude, 'auth', 'status'], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.clean(), timeout=20); code = r.returncode; self.paid = self.kind_of(r.stdout)
        except (OSError, subprocess.TimeoutExpired): code = None
        self.seen = (time.monotonic(), {0: True, 1: False}.get(code)); return {'signedIn': self.seen[1]}

    def kind_of(self, said):
        try: return next((k for k in ('api_key', 'api_key_helper', 'third_party') if json.loads(said).get('authMethod') == k), None)
        except (ValueError, AttributeError): return None

    def used(self, ask=True):
        """The usage ring's numbers. key: you pay for what you use, so there is no limit to show."""
        if ask: self.account()
        now = self.usage.view(); return {**now, 'key': self.paid in ('api_key', 'api_key_helper') or self.paid == 'third_party' and not now['at']}  # behind a gateway there can be limits

    def login_open(self, program=None):
        """program: what to run instead of Claude's own sign-in. Only github.py gives one, and it is always the same."""
        with self.door:
            if self.login and self.login['used']: raise Refused(409, 'A sign-in is already open in another window.')
            self.login = {'id': f'login-{secrets.token_hex(6)}', 'at': time.monotonic(), 'used': False, 'run': program or [*self.claude, 'auth', 'login']}; return {'terminal': self.login['id']}

    def login_take(self, name):
        """Each sign-in can be opened once."""
        with self.door:
            if not self.login or self.login['id'] != name or self.login['used'] or time.monotonic() - self.login['at'] > WAITS: raise Refused(404, 'That sign-in is over. Start it again.')
            self.login['used'] = True

    def login_run(self, cols, rows): return terminal.Terminal(self.login['run'], self.clean(), cols, rows)

    def login_over(self):
        with self.door: self.login, self.seen = None, (0, None)
