"""Alerts: when an agent needs you, finishes or fails. The helper decides, once for all browsers. An open page may show the alert, otherwise the computer does."""
import json, os, secrets, shlex, socket, sys, threading, time
from pathlib import Path

ANSWER, SETTLE, CLAIM, GONE, HINT, LIMIT = 2, 3, 3, 2, 10, 5  # seconds: to answer by yourself, until a rest counts as the end, for a page to take an alert, until a closed agent counts, for the status to show a question its hook already told, for a limit to show that the agent sleeps
PAUSE = 3600
START = {'on': False, 'need': True, 'done': True, 'failed': True, 'computer': True, 'name': True, 'sound': False, 'offered': False}
WORDS = {'need': 'needs you', 'done': 'finished', 'failed': 'failed', 'gone': 'closed by itself'}
LOOK = 'Open it in Koi'
WHY = {'rate_limit': 'Claude’s limit is reached.', 'authentication_failed': 'Claude Code isn’t signed in any more.', 'cloud_credential_error': 'Claude Code isn’t signed in any more.', 'oauth_org_not_allowed': 'Your organization doesn’t allow this account.', 'account_on_hold': 'There is a problem with your Claude account.', 'billing_error': 'There is a problem with your Claude account.',
       'model_not_found': 'Its model isn’t available.', 'server_error': 'Claude’s servers have a problem.', 'max_output_tokens': 'Its answer became too long.', 'invalid_request': 'Claude couldn’t accept its request.'}  # Claude Code's own error text could hold anything, so it never goes into an alert


# ---------------------------------------------------------------- what Claude Code tells Koi
NEEDS = ('permission_prompt', 'elicitation_dialog', 'elicitation_url_dialog')

def hooks(command, version):
    """More events for Koi's own agents. A Claude Code from before 2.1.335 has no Interrupt and would warn about it. There the conversation says it. Stop already comes through koi hook."""
    one = lambda **more: [{**({'matcher': m} if (m := more.pop('matcher', None)) else {}), 'hooks': [{'type': 'command', 'command': f'{shlex.quote(command)} tell || true', 'timeout': 5, **more}]}]
    out = {'Notification': one(matcher='|'.join(NEEDS), **{'async': True}), 'StopFailure': one(**{'async': True}), 'SessionEnd': one()}  # at the end nothing may run on in the background, so that one is waited for
    return {**out, 'Interrupt': one()} if version and version >= (2, 1, 335) else out


def facts(p):
    """The few facts Koi needs from an event. Nothing an agent wrote leaves here."""
    event, text = p.get('hook_event_name'), lambda k: str(p.get(k) or '')[:60]
    if p.get('agent_id') and event != 'Notification': return None  # sub-agents don't send alerts, their agent does
    more = {'Notification': lambda: {'type': text('notification_type')}, 'StopFailure': lambda: {'error': text('error')}, 'SessionEnd': lambda: {'reason': text('reason')}, 'Interrupt': dict,
            'Stop': lambda: {'busy': sum(not isinstance(t, dict) or t.get('status') not in ('completed', 'failed', 'killed', 'stopped') for t in p.get('background_tasks') or ())}}.get(event)
    return {'event': event, 'session': str(p.get('session_id')), **more()} if more else None


def tell(folder):
    """Runs inside Claude Code's events: says it and leaves, without waiting for an answer."""
    try:
        said = facts(json.loads(sys.stdin.buffer.read()))
        if not said: return 0
        body = json.dumps(said).encode()
        with socket.socket(socket.AF_UNIX) as s: s.settimeout(.8); s.connect(str(folder / 'run' / 'koi.sock')); s.sendall(b'POST /told HTTP/1.0\r\nContent-Length: %d\r\n\r\n%s' % (len(body), body))
    except (OSError, ValueError, AttributeError, TypeError): pass
    return 0


# ---------------------------------------------------------------- when to say something
class Watched:
    """What Koi knew about one agent at its last look."""
    def __init__(self, old): self.state, self.old, self.ask, self.asked, self.told, self.since, self.busy, self.turn, self.lost, self.sid, self.quits, self.name, self.hint, self.tells, self.run, self.nap, self.late = None, old, None, None, False, 0, False, (), None, None, False, '', None, False, None, old, None; self.answered = 0

    def look(self, a, s, said, now):
        """Compares with the last look, and gives what should be said now."""
        was, state, story, out = self.state, a['state'], s and s.story, []; ask = (a['ask'] or {}).get('id') if state == 'need' else None; turn = story and story.start
        self.lost, self.name, self.sid = None, a['name'], s.sid if s else self.sid; self.run = s.id if s else self.run; self.quits = str(ask).startswith('trust-')
        if state == 'unknown' and was: return out  # its session file was just being written
        self.state = state
        # needs you
        if state == 'need':
            if was != 'need' or ask and self.ask and ask != self.ask: self.told, self.since = self.old or bool(ask) and ask == self.asked or self.hint is not None and now - self.hint < HINT, now
            self.ask = ask or self.ask
            hint = said.pop('need', None)  # Claude Code says it some seconds later too. That is the same question, not a new one
            if not self.told and (hint or now - self.since >= ANSWER): self.told = True; out.append(('need', None))
            if self.told: self.asked = self.ask or self.asked
        else:
            if was == 'need':
                self.ask, self.answered = None, now
                if self.told: self.told = False; out.append(('clear', None))
            if said.pop('need', None) and now - self.answered >= SETTLE: self.hint = now; out.append(('need', None))  # a question the status doesn't show, or not yet
        self.old = False
        # asleep because of a usage limit. That is no failure: Claude Code goes on by itself, or you choose it
        nap, was_nap, self.nap = a.get('asleep'), self.nap, bool(a.get('asleep'))
        if nap:
            self.busy, self.late = False, None; [said.pop(k, None) for k in ('failed', 'stop')]
            return out if was_nap or not a['managed'] else [*out, ('asleep', nap)]
        if said.get('failed') == 'rate_limit':
            self.late = self.late or now
            if now - self.late < LIMIT: return out
        else: self.late = None
        # finished or failed, once for each request
        if state == 'work' or state == 'need' and s: self.busy = True
        more = a.get('background') or a.get('queue') and not a.get('held')  # a message you wrote for later goes out in a moment
        if state == 'rest' and was != 'rest' or more: self.since = now
        over = said.get('failed') is not None or said.get('stop') and state == 'rest' and not more
        if said.get('cut') or story and story.cut or said.get('held'): self.busy = False
        elif over and turn != self.turn: self.busy, self.turn = False, turn; out.append(('failed', said['failed']) if said.get('failed') is not None else ('done', None))
        elif over: self.busy = False
        elif state == 'rest' and self.busy and not more and now - self.since >= SETTLE and turn != self.turn:
            if story and story.broke: self.busy, self.turn = False, turn; out += [('failed', '')] if a['managed'] else []
            elif story and story.done: self.busy, self.turn = False, turn; out.append(('done', None))
        return out


class Alerts:
    def __init__(self, folder, pages, notify, clock=time.time, can=lambda: True):
        """pages(kind, data) reaches every open page. notify(title, text, agent, sound) asks the computer and says whether it could."""
        self.file, self.pages, self.notify, self.clock, self.lock, self.wake = Path(folder) / 'alerts.json', pages, notify, clock, threading.RLock(), threading.Event(); self.can = can
        self.watched, self.said, self.closed, self.waiting = None, {}, set(), {}; self.naps, self.napped = {}, []
        try: d = json.loads(self.file.read_text()); d = d if isinstance(d, dict) else {}
        except (OSError, ValueError): d = {}
        self.set = {**START, **{k: v for k, v in d.items() if k in START and type(v) is bool}}; self.until = d['until'] if type(d.get('until')) in (int, float) else 0

    @property
    def on(self): return self.set['on']

    # ---- your choices, the same for every browser
    def settings(self, change=None):
        with self.lock:
            if change:
                new = {k: v for k, v in change.items() if k in START and type(v) is bool}
                if new.get('on') and not self.on: self.watched = None  # what happened while alerts were off is old news
                self.set.update(new)
                if not self.on: self.waiting.clear()
                if type(change.get('pause')) is bool: self.until = self.clock() + PAUSE if change['pause'] else 0
                part = self.file.with_name(f'alerts.json.{os.getpid()}'); part.write_text(json.dumps({**self.set, 'until': self.until})); part.replace(self.file)
            out = {**self.set, 'paused': int(self.until * 1000) if self.clock() < self.until else 0, 'can': self.can()}
        if change: self.pages('alerts', out)
        return out

    # ---- what happens
    def told(self, said):
        """An event from an agent's own hook. It counts for the request the agent is on, so look() takes it from here."""
        kind, sid = said.get('event'), str(said.get('session'))
        if not self.on: return False
        mark = {'Notification': lambda: {'need': True} if said.get('type') in NEEDS else {}, 'Stop': lambda: {'held': bool(said.get('busy')), 'stop': not said.get('busy')}, 'StopFailure': lambda: {'failed': str(said.get('error') or '')},
                'Interrupt': lambda: {'cut': True}, 'SessionEnd': lambda: {} if said.get('reason') in ('clear', 'resume') else {'ended': True}}.get(kind, dict)()
        with self.lock:
            if 'ended' in mark: mark['ended'] = next((w.run for w in (self.watched or {}).values() if w.sid == sid), True)  # this program only: after a restart the same conversation runs in a new one
            if mark: old = self.said.setdefault(sid, {}); old.update(mark); old['new'] = {*old.get('new', ()), *mark}  # new: Koi hasn't looked since
            for old in list(self.said)[:-200]: del self.said[old]
        return bool(mark)

    def closing(self, agent):
        """You removed it on the page."""
        with self.lock: self.closed.add(agent)

    def look(self, known, tells):
        """known: every agent as {id: (what the page gets, its session or None)}. tells: the ones that say when they close."""
        if not self.on: self.watched = None; self.said.clear(); return
        now, out = self.clock(), []
        with self.lock:
            first = self.watched is None; seen = self.watched = self.watched or {}
            for i, (a, s) in known.items():
                w = seen.get(i) or seen.setdefault(i, Watched(first)); said = self.said.get(s.sid, {}) if s else {}; turn = s and s.story.start
                if 'turn' in said and said['turn'] != turn: said = self.said[s.sid] = {k: v for k, v in said.items() if k == 'ended' or k in said.get('new', ())}  # that was about an earlier request, but what is new belongs to this one
                if said: said['turn'] = turn; said.pop('new', None)
                w.tells = i in tells; out += [(i, w.name, *n) for n in w.look(a, s, said, now)]
            for i in [i for i in seen if i not in known]:
                w = seen[i]; w.lost = w.lost or now
                if now - w.lost < GONE: continue
                if w.told and w.state == 'need': out.append((i, w.name, 'clear', None))
                if w.tells and i not in self.closed and not w.quits and self.said.get(w.sid, {}).get('ended', False) not in (True, w.run): out.append((i, w.name, 'failed', 'gone'))
                del seen[i]; self.closed.discard(i); self.said.pop(w.sid, None)
        for i, name, kind, code in out: self.cleared(i) if kind == 'clear' else self.nap(i, name, code) if kind == 'asleep' else self.event({'id': i, 'name': name}, kind, code)
        for key in [k for k, (at, _, _) in self.naps.items() if now - at >= SETTLE]: self.slept(key, *self.naps.pop(key)[1:])

    # ---- a usage limit stops all agents at once, so they share one alert
    def nap(self, i, name, how):
        key = how['name'], how['wakes'], how['until'] and round(how['until'] / 6e5)
        if key not in self.napped: self.naps.setdefault(key, (self.clock(), how, {}))[2][i] = name

    def slept(self, key, how, who):
        self.napped = [*self.napped[-20:], key]
        if not self.set['failed'] or self.clock() < self.until: return
        one = len(who) == 1; name = self.called(next(iter(who.values()))) if one else f'{len(who)} agents'; until = how['until'] and how['until'] / 1000; far = until and until - self.clock() > 86400
        at = time.strftime('%a, %b ' if far else '', time.localtime(until)) + (f'{time.localtime(until).tm_mday} at ' if far else '') + time.strftime('%I:%M %p', time.localtime(until)).lstrip('0') if until else 'the reset'
        said = f"{name} sleep{'s' if one else ''} until {at}." if how['wakes'] else f"{name} won’t go on by {'itself' if one else 'themselves'}. Open {'it in ' if one else ''}Koi to wake {'it' if one else 'them'} up at the reset."
        self.send(next(iter(who)) if one else None, 'failed', f"Claude’s {how['name']} limit is reached", said)

    def called(self, name):
        name = ' '.join(''.join(c if c.isprintable() else ' ' for c in str(name)).split()); name = name if len(name) <= 50 else name[:49] + '…'; return name if self.set['name'] and name else 'An agent'

    def event(self, agent, kind, code=None):
        """One alert: 'need', 'done' or 'failed'. It holds the agent's name and one fact, nothing else."""
        if not self.set[kind] or self.clock() < self.until: return
        self.send(agent['id'], kind, f"{self.called(agent['name'])} {WORDS['gone' if code == 'gone' else kind]}", WHY.get(code, ''))

    def test(self): self.send(None, 'test', 'Koi: this is a test', 'Alerts work.')

    def send(self, agent, kind, title, text):
        one = {'id': secrets.token_hex(8), 'agent': agent, 'kind': kind, 'title': title, 'text': text}
        with self.lock: self.waiting[one['id']] = (self.clock(), one)
        self.pages('alert', one); self.wake.set()

    def cleared(self, agent):
        """You answered, so nobody has to say it any more."""
        with self.lock: self.waiting = {i: w for i, w in self.waiting.items() if (w[1]['agent'], w[1]['kind']) != (agent, 'need')}
        self.pages('quiet', {'agent': agent})

    # ---- exactly one shows it
    def claim(self, i):
        """True for the first page that asks, False for all others."""
        with self.lock: return self.waiting.pop(i, None) is not None

    def tick(self):
        """What no page took goes to the computer."""
        with self.lock: late = [w[1] for w in self.waiting.values() if self.clock() - w[0] >= CLAIM]; [self.waiting.pop(a['id']) for a in late]
        for a in late:
            if not (self.set['computer'] and self.notify(a['title'], a['text'] or LOOK, a['agent'], self.set['sound'])) and a['kind'] == 'test': self.pages('unshown', {'id': a['id']})

    def run(self):
        """Sleeps until there is an alert, so it costs nothing while all is quiet."""
        while True:
            self.wake.wait(); self.wake.clear()
            while self.waiting:
                time.sleep(.2)
                try: self.tick()
                except Exception as e: print('koi: could not show an alert:', repr(e), file=sys.stderr)
