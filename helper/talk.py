"""Talking with an agent: messages, the ones that wait, interrupting, its mode, its model and pictures.
Koi types into a terminal, so it looks first, every time: only an empty message box gets text, and Enter only follows when that text is there."""
import contextlib, json, os, re, secrets, shutil, sys, threading, time
from pathlib import Path
import limit, screen
from message import kind_of_picture, no_signs, plain, tight
from refused import Refused
from sent import ID, Sent

LONG, MANY = 20000, 50
MODELS = ('opus', 'sonnet', 'haiku', 'fable')  # the short names. Claude Code's own list has the versions
LEVELS = ('low', 'medium', 'high', 'xhigh', 'max')  # how hard a model thinks, in the order of Claude Code's own list
MODES = ('default', 'acceptEdits', 'plan', 'auto')  # never one that skips the questions
PICTURE, PICTURES = 10 * 1024 * 1024, 200
OURS = re.compile(r'koi-[0-9a-f]{6}(\.json(\.new)?)?')  # its own files in Koi's folder. Anything else there isn't Koi's to delete
PICTURE_ID = re.compile(r'[0-9a-f]{12}\.(png|jpg|gif|webp)')
AFTER_STEP, AFTER_ANSWER = 'It reads this after its next step.', 'It reads this after you answer its question.'
ELSEWHERE = 'Its terminal shows something else right now, so nothing was sent. Open its terminal under “…”.'
HELD = {'paused': 'You interrupted it, so these messages wait until you say so.', 'question': 'These messages wait until you answer its question.', 'draft': 'There is unfinished text in its terminal. Take it back or send it there first.', 'terminal': 'Its terminal shows something else right now. Open its terminal under “…”.',
        'asleep': 'These wait until it wakes up.', 'limit': 'These wait until you send them.', 'stale': 'These wait until it goes on.', 'before': 'These were still waiting when this conversation closed. They wait until you send them.'}
KEPT = 30 * 86400  # so long waiting messages stay for a conversation that closed


def private_write(path, text):
    path.parent.mkdir(exist_ok=True, mode=0o700); new = path.with_name(path.name + '.new')
    with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f: f.write(text)
    new.replace(path)



class Desk:
    """What Koi knows about talking with one agent. The waiting messages are in a file, so they survive a restart of the helper."""
    def __init__(self, folder, name):
        self.path, self.pictures = folder / f'{name}.json', folder / name; self.mode, self.free, self.calm, self.typed, self.last, self.sent, self.again, self.retry, self.trouble = None, False, False, None, None, 0, 0, 0, ''; d = {}; self.stay, self.anyway, self.sid, self.before, self.want = None, None, None, False, None  # want: the mode you chose while its terminal was busy. stay: the limit after which you said "don't continue". anyway: the one you send messages in spite of. typed and last: (text, pictures)
        try: d = json.loads(self.path.read_text()); self.next, self.held, self.items = int(d['next']), d['held'] is True, [i for i in d['items'] if isinstance(i['n'], int) and isinstance(i['text'], str)]
        except (OSError, ValueError, KeyError, TypeError): self.next, self.held, self.items = 1, False, []
        if isinstance(d, dict): self.sid, self.before = d.get('sid') if isinstance(d.get('sid'), str) else None, self.held and d.get('before') is True
        if isinstance(d, dict) and d.get('want') in MODES: self.want = d['want']
        self.model, self.later = d.get('model') if isinstance(d, dict) and isinstance(d.get('model'), str) else None, 0  # the model that waits until it rests
        for i in self.items: i.setdefault('id', secrets.token_hex(8))
        self.unsure = any(i.get('sending') for i in self.items); self.mail = Sent(d.get('sent') if isinstance(d, dict) else None, self.save)

    def save(self):
        self.held = self.held and bool(self.items); self.before = self.before and self.held; private_write(self.path, json.dumps({'next': self.next, 'sid': self.sid, 'held': self.held, 'before': self.before, 'want': self.want, 'model': self.model, 'items': self.items, 'sent': self.mail.items}))

    def add(self, text, pictures=(), first=False, id=None):
        item = {'n': self.next, 'id': id or secrets.token_hex(8), 'text': text, 'pictures': list(pictures)}; self.next += 1; self.held = False
        self.items.insert(sum(bool(i.get('sending')) for i in self.items) if first else len(self.items), item); self.save(); return item['n']

    def find(self, n):
        item = next((i for i in self.items if str(i['n']) == str(n)), None)
        if not item or item.get('sending'): raise Refused(409, 'The agent already has that message.')
        return item

    def recall(self, log):
        """After a restart in the middle of sending: did the message arrive? As long as it can still be on its way, it waits."""
        said = [l['t'] for l in log[-8:] if l['k'] == 'you']; keep = []
        for i in self.items:
            e = self.mail.find(i['id']) if i.get('sending') else None; state = e['state'] if e else None
            if state == 'arrived' or i.get('sending') and not e and any(tight(i['text'][:4000]) in tight(t) for t in said): continue
            if state == 'unsure': continue  # a command, and Koi can't see what it did. The page shows that, and you decide
            if state == 'failed': self.mail.drop(i['id'])
            if state != 'sent': i.pop('sending', None)
            keep.append(i)
        self.items = keep; self.unsure = any(i.get('sending') for i in keep); self.save()

    def settled(self, info): return time.time() - self.sent > 4 or int(info.get('statusUpdatedAt') or 0) / 1000 > self.sent  # it takes a moment until Claude Code says that it is busy

    def is_mine(self, have, text, pictures=()):
        """Whether the draft in the terminal is this message, typed by Koi and not sent."""
        return not pictures and tight(have) == tight(text) or self.typed == (text, list(pictures)) and (have.startswith(('[Pasted text', '[Image #')) or tight(have) in tight(text))


class Talk:
    """The part of Koi that types. Koi has the lock, the agents and tmux. A hand is taken before the lock, never after it."""
    def set_table(self):
        self.hands, self.table, self.busy_hands, self.hidden, self.sizes, self.wake = {}, {}, set(), {}, {}, threading.Event(); self.drawer = self.folder / 'talk'  # made when the first message waits

    def desk(self, name):
        with self.lock: return self.table.get(name) or self.table.setdefault(name, Desk(self.drawer, name))

    @contextlib.contextmanager
    def hand(self, name):
        """One at a time types into an agent."""
        with self.lock: hand = self.hands.setdefault(name, threading.RLock())
        with hand: yield

    def heard(self, payload):
        """Claude Code says how much fits in the conversation each time it calls Koi."""
        size = payload['context_window'].get('context_window_size') if isinstance(payload.get('context_window'), dict) else None
        if type(size) is int and size > 0 and not payload.get('agent_id'): self.sizes[payload.get('session_id')] = size
        self.wake.set()

    # ---- what the page is told
    def dress(self, a, s, shown):
        """Adds what belongs to talking to an agent's data."""
        facts = s.facts if s else None; a.update(conversation=s.sid if s else None, sending=[], modeNext=None, modelNext=None, mode=facts and facts.mode, model=facts and facts.model, effort=facts and facts.effort, context=facts.context(self.sizes.get(s.sid)) if s else None, queue=[], held=None, result=facts.result() if s and a['state'] == 'rest' else None)
        if not a['managed']: return a
        desk = self.desk(a['id']); typed = screen.prompt(shown); desk.mode = screen.mode(shown) or desk.mode; a['mode'] = desk.mode or a['mode']; a['modeNext'] = desk.want; a['modelNext'] = desk.model; desk.calm = bool(s) and not a['asks'] and not a.get('asleep') and a['state'] in ('work', 'rest') and typed is not None; status = s.info.get('status') if s else None; nap = a.get('asleep'); over = s and s.story.limit and s.story.limit['at']; stale = bool(a['ask']) and a['ask']['kind'] == 'limit'
        if nap and not nap['wakes'] and limit.menu(shown): typed = ''  # its options. Your own message closes them
        if s and desk.sid != s.sid:
            desk.sid = s.sid
            if desk.items: desk.save()
        if s: self.deliver(desk, a, s)
        if s and desk.unsure: desk.recall(s.story.log)
        if nap and not nap['wakes'] and desk.items and not desk.held and desk.anyway != over: desk.held = True; desk.save()  # it won't go on by itself, so neither do they
        ours = bool(typed and desk.typed and desk.items and desk.is_mine(typed, desk.items[0]['text'], desk.items[0].get('pictures') or ()))  # Koi typed it, but it showed too late. Only Enter is missing
        desk.free = bool(s) and not desk.unsure and not (nap and nap['wakes']) and not a['asks'] and (typed == '' or ours) and (status in ('idle', 'shell') or nap or status == 'busy' and s.story.done and not screen.working(shown))  # busy can also mean that only its sub-agents work
        if s: desk.mail.judge(int(s.info.get('statusUpdatedAt') or 0) / 1000 if a['state'] == 'rest' and typed == '' and not a['asks'] and status in ('idle', 'shell') and (not s.tail or s.tail.whole and not s.tail.behind) else None)
        why = None if not desk.items else 'before' if desk.before and desk.held else 'limit' if desk.held and over else 'paused' if desk.held else 'asleep' if nap and nap['wakes'] else 'stale' if stale else ('terminal' if a['asks'][0]['kind'] == 'terminal' else 'question') if a['asks'] else None if a['state'] != 'rest' or s.id in self.busy_hands else 'draft' if typed and not desk.typed else 'terminal' if typed is None else None
        a.update(sending=desk.mail.view(but=[i['id'] for i in desk.items], note=AFTER_ANSWER if a['asks'] else AFTER_STEP if a['state'] == 'work' else ''), queue=[{'n': i['n'], 'id': i['id'], 'text': i['text'], 'pictures': len(i.get('pictures') or ())} for i in desk.items], held={'why': why, 'text': HELD[why]} if why else None); return a

    def deliver(self, desk, a, s):
        """Finds what you sent in the conversation, and in those of its sub-agents."""
        desk.mail.match(s.story.heard); there = {x.id: x for x in s.subs.values()}
        for sub in a['subs']: desk.mail.match(there[sub['id']].story.heard, sub['id']); sub['sending'] = desk.mail.view(sub['id'])

    # ---- looking
    def watch(self, name, good, seconds=1.5):
        """Waits until good(screen) says yes. Returns that answer, or the last one."""
        end = time.time() + seconds
        while True:
            got = good(self.tmux.look(name))
            if got or time.time() > end: return got
            time.sleep(.08)

    def ready(self, name):
        a, s = self.find(name); return self.able(a, s)

    def able(self, a, s):
        if a['ask']: raise Refused(409, 'Answer its question first.', why='question')
        if not s or a['state'] not in ('work', 'rest'): raise Refused(409, 'This agent isn’t ready for messages yet.')
        return a, s

    def quiet(self, s): return (self.scan().get(s.id) or {}).get('status') in ('busy', 'idle', 'shell') and not self.open_asks(s.sid)

    def message(self, text, pictures=()):
        text = no_signs(text) if isinstance(text, str) else text
        if not isinstance(text, str) or not text.strip() and not pictures: raise Refused(400, 'Write a message first.')
        if len(text) > LONG: raise Refused(400, 'That message is too long.')
        return text.strip('\n') if text.strip() else ''

    # ---- typing
    def type(self, name, text, pictures=(), id=None):
        """Types a message now, also while the agent works. Claude Code keeps it then until the next step."""
        text = self.message(text, pictures)
        with self.hand(name): self.put(name, self.ready(name)[1], text, pictures, id)

    def put(self, name, s, text, pictures=(), id=None):
        self.awake(name, s); self.close_menu(name)
        desk = self.desk(name); have = self.watch(name, lambda t: (screen.prompt(t),), 0)[0]
        if have is None: have = self.watch(name, lambda t: (p := screen.prompt(t)) is not None and (p,), 1); have = have[0] if have else None
        if have is None: raise Refused(409, ELSEWHERE, why='terminal')
        if have and not desk.is_mine(have, text, pictures): raise Refused(409, HELD['draft'], why='draft')
        if not have:
            desk.typed, before = (text, list(pictures)), ''
            for n, picture in enumerate(pictures, 1):
                self.tmux.paste(name, str(self.picture(name, picture)))
                if not self.watch(name, lambda t: (screen.prompt(t) or '').count('[Image #') >= n, 4): self.empty(name); raise Refused(409, 'Claude Code didn’t take that picture, so nothing was sent.')
                before = screen.prompt(self.tmux.look(name))
            if text: self.tmux.paste(name, (' ' if pictures or text.startswith('!') else '') + text + (' ' if re.search(r'(^|\s)[@/]\S*$', text) else ''))  # a ! at the start would run the rest as a command, without a question. After a name, a space closes the list of suggestions, which would take the Enter
            have = self.watch(name, lambda t: (p := screen.prompt(t)) and p != before and p) if text else before
            time.sleep(.15)
        was, desk.sent = desk.sent, time.time(); self.press(desk, id); gone = lambda t: screen.prompt(t) != have
        try:
            if self.dozing(name, s): self.empty(name); self.awake(name, s)  # the limit came while Koi typed
            if not self.quiet(s): raise Refused(409, 'It just asked a question, so your message wasn’t sent. Answer the question first.', why='question')
            if not have or not screen.prompt(self.tmux.look(name)): raise Refused(409, ELSEWHERE, why='terminal')  # the last thing before the key, so a question can hardly slip in between
        except Refused: desk.sent = was; self.press(desk, id, False); raise
        for _ in range(2):
            self.tmux.key(name, 'Enter')
            if self.watch(name, gone): desk.typed, desk.last = None, (text, list(pictures)); return
        raise Refused(409, 'Claude Code didn’t take the message. It is still in its message box.', why='terminal')

    def press(self, desk, id, done=True):
        with self.lock: id and desk.mail.pressed(id, done)

    def empty(self, name):
        """Takes away what is in the message box."""
        for n in range(12):
            text = self.watch(name, screen.prompt, .2)
            if not text: break
            self.tmux.key(name, *['C-u'] * min(80, 2 * text.count('\n') + 2 ** n)); time.sleep(.15)  # each one takes a line, and more lines than you see can be there
        self.desk(name).typed = None

    def send(self, name, text, pictures=(), now=False, id=None):
        """Types the message when the agent rests. While it works, Koi keeps the message, so you can still change it.
        id comes from the page. Koi types a message only once, however often you ask."""
        pictures = [p for p in pictures if self.picture(name, p)] if isinstance(pictures, list) else []; text = self.message(text, pictures); keep, id = id is not None, self.mail_id(id)
        with self.lock:
            a, s = self.find(name); desk = self.desk(name)
            if known := self.known_mail(name, id): return known
            if s and a['ask'] and a['ask']['kind'] not in ('trust', 'limit'): n = self.wait_for(name, text, pictures, id=id); desk.mail.drop(id); return {'queued': True, 'n': n}  # it reads this after you answer
            self.able(a, s)
            if (e := desk.mail.find(id)) and e['at'] and e['stuck'] == 'terminal' and screen.prompt(self.tmux.look(name)) == '': desk.mail.taken(id); return {'queued': False, 'n': None, 'state': 'sent'}  # it was slow, and has it after all
            if not now and (desk.items or not desk.settled(s.info) or a['state'] == 'work' and not desk.free or a['asleep']): n = self.wait_for(name, text, pictures, id=id); desk.mail.drop(id); return {'queued': True, 'n': n}
            desk.mail.begin(id, text, pictures)
        with self.posting(name, id, keep): self.type(name, text, pictures, id)
        return {'queued': False, 'n': None, 'state': 'sent'}

    # ---- what was sent
    def mail_id(self, id):
        if id is not None and not (isinstance(id, str) and ID.fullmatch(id)): raise Refused(400, 'Koi couldn’t read that request.')
        return id or secrets.token_hex(8)

    def state_of(self, desk, id): return 'queued' if any(i['id'] == id for i in desk.items) else (desk.mail.find(id) or {}).get('state')

    def known_mail(self, name, id):
        """The answer for a message that the agent has already, or that is on its way. None when it can be typed."""
        desk = self.desk(name); state = self.state_of(desk, id)
        return {'queued': state == 'queued', 'n': next((i['n'] for i in desk.items if i['id'] == id), None), 'state': state} if state not in (None, 'failed', 'unsure') else None

    @contextlib.contextmanager
    def posting(self, name, id, keep=True):
        """Remembers how typing a message went. Without keep, whoever sent it takes care of one that failed."""
        mail = self.desk(name).mail
        try: yield
        except BaseException as e:
            with self.lock: mail.drop(id) if not keep else mail.failed(id, str(e), e.more.get('why')) if isinstance(e, Refused) else mail.failed(id, 'Something went wrong in Koi’s helper.')
            raise
        with self.lock: mail.done(id)

    def arrived(self, name, ids):
        """What Koi knows about messages, for a page that got no answer: {id: queued, sending, sent, arrived, failed, unsure or null}."""
        if not isinstance(ids, list) or len(ids) > 100: raise Refused(400, 'Koi couldn’t read that request.')
        with self.lock: self.find(name); desk = self.desk(name); return {i: self.state_of(desk, i) for i in ids if isinstance(i, str)}

    def forget_sent(self, name, id):
        """You take back a message that didn’t arrive."""
        with self.lock:
            self.find(name); desk = self.desk(name); state = self.state_of(desk, id)
            if state not in (None, 'failed', 'unsure'): raise Refused(409, 'The agent already has that message.')
            desk.mail.drop(id)

    # ---- messages that wait
    def wait_for(self, name, text, pictures=(), first=False, id=None):
        with self.lock:
            desk = self.desk(name)
            if len(desk.items) >= MANY: raise Refused(409, f'There are already {MANY} messages waiting.')
            n = desk.add(self.message(text, pictures), pictures, first, id); self.wake.set(); return n

    def queue_remove(self, name, n):
        with self.lock: self.find(name); desk = self.desk(name); desk.items.remove(desk.find(n)); desk.save()

    def queue_edit(self, name, n, text):
        with self.lock: self.find(name); desk = self.desk(name); item = desk.find(n); item['text'] = self.message(text, item.get('pictures')); desk.save()

    def queue_go(self, name):
        with self.lock:
            a, s = self.find(name); desk = self.desk(name)
            if a['asleep'] and a['asleep']['wakes']: raise Refused(409, limit.ASLEEP, why='asleep')
            desk.anyway = s and s.story.limit and s.story.limit['at']; desk.held, desk.again = False, 0; desk.save(); self.wake.set()

    def pump(self):
        """Gives every agent that rests its next message. True while messages are waiting."""
        with self.lock: names = [n for n, d in self.table.items() if d.items or d.want or d.model]
        if not names: return False
        self.agents()
        for name in names:
            desk = self.table.get(name)
            if desk and desk.want and desk.calm and time.time() > desk.retry: self.catch_up_mode(name, desk)
            if desk and desk.model and desk.free and time.time() > desk.later: self.catch_up_model(name, desk)
            if desk and desk.unsure and time.time() > desk.again: self.nudge(name, desk)
            elif desk and desk.free and not desk.held and time.time() > desk.again: self.hand_over(name, desk)
        return True

    def nudge(self, name, desk):
        """A message that is still in the message box, because its Enter got lost: presses Enter again, and never types it again."""
        desk.again = time.time() + 3
        with self.hand(name):
            with self.lock:
                try: _, s = self.find(name)
                except Refused: return
                item = next((i for i in desk.items if i.get('sending')), None)
            if item and not desk.held and not self.dozing(name, s) and self.quiet(s) and (have := screen.prompt(self.tmux.look(name))) and desk.is_mine(have, item['text'], item.get('pictures') or ()): self.tmux.key(name, 'Enter')

    def hand_over(self, name, desk):
        with self.hand(name):
            with self.lock:
                try: _, s = self.find(name)
                except Refused: return
                if not desk.items or desk.held or not desk.free or not desk.settled(s.info): return
                item = desk.items[0]; item['sending'] = True; desk.mail.begin(item['id'], item['text'], item.get('pictures') or ())
            done = False
            try: self.put(name, s, item['text'], item.get('pictures') or (), item['id']); done = True
            except Refused as e: desk.again = time.time() + 2; print('koi: a message waits:', e.more.get('why') or e.status, file=sys.stderr)
            finally:
                with self.lock:
                    e = desk.mail.find(item['id'])
                    if done: desk.items.remove(item); desk.mail.done(item['id'])
                    elif e and e['at']: desk.mail.done(item['id']); desk.unsure = True  # Enter was pressed, so it can have it already. The conversation tells
                    else: item.pop('sending', None); desk.mail.drop(item['id'])
                    desk.save()

    def keep_pumping(self):
        cleaned = 0
        while True:
            self.wake.wait(); self.wake.clear()
            while True:
                try:
                    if time.time() - cleaned > 60: cleaned = time.time(); self.clear_drawer()
                    if not self.pump(): break
                except Exception as e: print('koi: could not send a waiting message:', repr(e), file=sys.stderr)
                time.sleep(.5)

    def start_pumping(self):
        """Also reads what waited before the helper stopped."""
        with self.lock:
            self.clear_drawer()
            there = self.tmux.names()
            for p in self.drawer.glob('koi-*.json'): OURS.fullmatch(p.name) and (there is None or p.stem in there) and self.desk(p.stem)
        threading.Thread(target=self.keep_pumping, daemon=True).start(); self.wake.set()

    def clear_drawer(self, name=None):
        """With a name, its messages and pictures leave: you removed that agent. Without one, Koi tidies up after agents that are gone. Messages that still waited stay for a month, for when you continue the conversation.
        When tmux doesn't answer, nobody knows who left, and everything stays."""
        with self.lock:
            if name is None and (there := self.tmux.names()) is None: return
            for p in [p for p in (self.drawer.glob('*') if self.drawer.is_dir() else ()) if OURS.fullmatch(p.name)]:
                owner = p.name.split('.')[0]
                if owner != name if name else owner in there: continue
                self.table.pop(owner, None)
                if not name and self.left_over(owner): continue
                shutil.rmtree(p, ignore_errors=True) if p.is_dir() and not p.is_symlink() else p.unlink(missing_ok=True)

    def left_over(self, owner):
        """(its conversation, its waiting messages, since when) of an agent that is gone, or None."""
        p = self.drawer / f'{owner}.json'
        try:
            at = p.stat().st_mtime; d = json.loads(p.read_text()); items = d['items']
            return (d['sid'], len(items), at) if isinstance(d['sid'], str) and isinstance(items, list) and items and time.time() - at < KEPT else None
        except (OSError, ValueError, KeyError, TypeError): return None

    def waiting_for(self):
        """Messages that wait for a closed conversation: {conversation: (how many, whose they were)}."""
        with self.lock:
            if not self.drawer.is_dir() or (there := self.tmux.names()) is None: return {}
            found = [(got, p.stem) for p in self.drawer.glob('koi-*.json') if OURS.fullmatch(p.name) and p.stem not in there and (got := self.left_over(p.stem))]
            return {sid: (n, owner) for (sid, n, at), owner in sorted(found, key=lambda f: f[0][2])}

    def hand_on(self, sid, name):
        """The conversation goes on in a new agent, which gets the messages that waited. They wait until you say so."""
        with self.lock:
            _, old = self.waiting_for().get(sid, (0, None))
            if not old or old == name: return
            shots, new = self.drawer / old, self.drawer / name
            if shots.is_dir() and not shots.is_symlink() and not new.exists(): shots.replace(new)
            desk = Desk(self.drawer, old); desk.path, desk.pictures = self.drawer / f'{name}.json', new; desk.held = desk.before = True; desk.save(); self.table[name] = desk; (self.drawer / f'{old}.json').unlink(missing_ok=True)

    # ---- interrupting
    def interrupt(self, name):
        """Stops what the agent is doing now. Returns the text that came back into its message box, which is empty afterwards."""
        with self.hand(name):
            a, s = self.find(name)
            if not s: raise Refused(409, 'Answer its question first.' if a['ask'] else 'This agent is still starting.')
            for q in self.open_asks(s.sid): q.cut = True
            desk = self.desk(name); back, shots = [], []; self.awake(name, s)
            def keep(text): said, pictures = self.whole(desk, text); back.append(said); shots.extend(pictures); desk.mail.back(said)
            with self.lock:
                if desk.items: desk.held = True; desk.save()
            shown = self.tmux.look(name)
            if text := screen.prompt(shown): keep(text); self.empty(name); shown = self.tmux.look(name)  # while there is text, Claude Code doesn't say whether it works
            typed = screen.prompt(shown)
            if screen.working(shown) or typed == '' and not s.story.done and (self.scan().get(s.id) or {}).get('status') == 'busy' or typed is None and s.info.get('status') in ('busy', 'waiting'):  # Esc at rest would open its list of older messages
                self.tmux.key(name, 'Escape'); self.watch(name, lambda t: screen.prompt(t) is not None and not screen.working(t), 3); time.sleep(.3)
                if text := screen.prompt(self.tmux.look(name)): keep(text); self.empty(name)
            return {'draft': '\n'.join(b for b in back if b), **({'pictures': shots} if shots else {})}

    def whole(self, desk, text):
        """(what you wrote, its pictures). The screen shows a long message only as "[Pasted text]" and a picture as "[Image #1]", but Koi knows what it sent."""
        for said, pictures in (m for m in (desk.typed, desk.last) if m):
            shown = tight(plain(text, many=len(pictures)))
            if shown == tight(said) or shown.startswith('[Pastedtext') or len(shown) > 200 and shown in tight(said): return said, [p for p in pictures if (desk.pictures / p).is_file()]
        return text, []

    # ---- mode and model
    def set_mode(self, name, mode):
        """Shift+Tab goes round the modes. Koi looks after every press."""
        if mode not in MODES: raise Refused(400, 'Koi doesn’t offer that mode.')
        with self.hand(name):
            _, s = self.ready(name); now = None; self.awake(name, s); seen = []
            for _ in range(7):
                calm = self.quiet(s); now = self.watch(name, lambda t: screen.prompt(t) is not None and screen.mode(t), 2.5)
                if not now or not calm: raise Refused(409, 'Its terminal shows something else right now, so the mode stays as it is.', why='terminal')
                self.desk(name).mode = now
                if now == mode: return {'mode': now}
                if now in seen[:1] and len(set(seen)) > 1: break  # once round, and back at the mode it had
                seen.append(now)
                self.tmux.key(name, 'BTab'); self.watch(name, lambda t: screen.mode(t) != now, 1)
            raise Refused(409, 'Claude Code doesn’t offer that mode here.', mode=now)

    def choose_mode(self, name, mode):
        """The mode you chose: now, or as soon as its terminal is free. next: it still has to come."""
        with self.hand(name):
            desk = self.desk(name)
            try: done = self.set_mode(name, mode)
            except Refused as e:
                if e.status != 409 or 'mode' in e.more: self.wish(desk, None); raise
                self.wish(desk, None if mode == desk.mode else mode); self.wake.set(); return {'mode': desk.mode, 'next': desk.want}
            self.wish(desk, None); return {**done, 'next': None}

    def wish(self, desk, mode):
        if desk.want != mode: desk.want = mode; desk.save()

    def catch_up_mode(self, name, desk):
        desk.retry = time.time() + 3
        with self.hand(name):
            if not (mode := desk.want): return
            try: self.set_mode(name, mode); self.wish(desk, None)
            except Refused as e:
                if e.status != 409 or 'mode' in e.more: self.wish(desk, None)  # it doesn't have that mode, and waiting won't help

    def choose_model(self, name, model, sure=False):
        """The model you chose: now, or when it has finished. next: it still has to come."""
        with self.hand(name):
            desk = self.desk(name); known = self.models_of.good(model)  # so Koi knows how Claude Code calls it
            try: done = self.set_model(name, model, sure)
            except Refused as e:
                if not known or e.status != 409 or e.more: self.hope(desk, None); raise
                now = next((a for a in self.agents() if a['id'] == name), None); self.hope(desk, None if self.models_of.on(now, model) else model); self.wake.set(); return {'model': now and now['model'], 'effort': now and now['effort'], 'next': desk.model}
            self.hope(desk, None); return {**done, 'next': None}

    def hope(self, desk, model):
        if desk.model != model: desk.model = model; desk.save()

    def catch_up_model(self, name, desk):
        desk.later = time.time() + 3
        with self.hand(name):
            if not (model := desk.model): return
            try: self.set_model(name, model); self.hope(desk, None)
            except Refused as e:
                if e.status != 409 or e.more: self.hope(desk, None)  # it isn't offered, or Claude Code wants your yes first. The page says so

    @contextlib.contextmanager
    def list_of_models(self, name):
        """Opens the /model list, and always closes it again."""
        with self.hand(name):
            _, s = self.ready(name); desk = self.desk(name); self.awake(name, s)
            if not desk.free: raise Refused(409, 'Wait until it rests, then change the model.')
            with self.lock: self.busy_hands.add(s.id)
            try:
                last = desk.last; self.put(name, s, '/model'); desk.last = last
                if not self.watch(name, screen.picker, 4): raise Refused(409, 'Claude Code didn’t show its list of models. Open its terminal under “…”.', why='terminal')
                yield s
            finally:
                for _ in range(4):
                    if screen.prompt(shown := self.tmux.look(name)) is not None or not (screen.picker(shown) or screen.switch(shown)): break
                    self.tmux.key(name, 'Escape'); self.watch(name, lambda t: t != shown, 1); time.sleep(.1)
                with self.lock: self.busy_hands.discard(s.id)

    def set_model(self, name, model, sure=False):
        """For this conversation only. Enter in that list would change the default for all new ones, so Koi never presses it there.
        With "opus@high" it sets the effort too, in the same list."""
        model, _, level = model.partition('@')
        with self.list_of_models(name):
            for _ in range(40):
                shown = self.tmux.look(name); all = screen.picker(shown) or []; want = next((i for i, m in enumerate(all) if m['name'] == model or self.models_of.is_it(m['name'], model)), None); here = next((i for i, m in enumerate(all) if m['here']), len(all))
                older = screen.older(shown)
                if older and older['here']: here = older['after'] - .5  # that line stands between two models
                if want is None and older and not older['open']:  # the older ones are behind "More models"
                    self.tmux.key(name, 'Enter' if older['here'] else 'Down'); self.watch(name, lambda t: t != shown, .6); continue
                if want is None: raise Refused(409, 'Claude Code doesn’t offer that model here.', models=[m['name'] for m in all])
                if all[want]['now'] and level in ('', screen.effort(shown)): return {'model': all[want]['name'], 'effort': screen.effort(shown)}
                if want == here: break
                self.tmux.key(name, 'Down' if want > here else 'Up'); self.watch(name, lambda t: t != shown, .6)
            if want != here or not screen.session_only(shown): raise Refused(409, 'Koi couldn’t choose that model. Open its terminal under “…”.', why='terminal')
            for _ in range(8):
                have = screen.effort(shown)
                if not level or have == level: break
                if have not in LEVELS or level not in LEVELS: raise Refused(409, f"{all[want]['name']} has no such effort.", models=[])
                was = shown; self.tmux.key(name, 'Right' if LEVELS.index(level) > LEVELS.index(have) else 'Left'); self.watch(name, lambda t: t != was, .6); shown = self.tmux.look(name)
                if screen.effort(shown) == have: raise Refused(409, f"{all[want]['name']} has no such effort.", models=[])
            if not screen.session_only(shown) or level and screen.effort(shown) != level: raise Refused(409, 'Koi couldn’t choose that effort. Open its terminal under “…”.', why='terminal')
            level = screen.effort(shown); self.tmux.key(name, 's'); self.watch(name, lambda t: screen.prompt(t) is not None or screen.switch(t), 3); asked = screen.switch(self.tmux.look(name))
            if asked and not sure: raise Refused(409, asked['text'], again=True)
            if asked:
                if not asked['yes']: raise Refused(409, 'Koi couldn’t read that screen. Open its terminal under “…”.', why='terminal')
                self.tmux.key(name, 'Enter')
            if not self.watch(name, lambda t: screen.prompt(t) is not None, 4): raise Refused(409, 'Koi couldn’t see whether the model changed. Open its terminal under “…”.', why='terminal')
            return {'model': all[want]['name'], 'effort': level}

    # ---- pictures
    def add_picture(self, name, data):
        kind = kind_of_picture(data)
        if not kind: raise Refused(415, 'Koi can add PNG, JPEG, GIF and WebP pictures.')
        if len(data) > PICTURE: raise Refused(413, 'That picture is larger than 10 MB.')
        with self.lock:
            self.find(name); folder = self.desk(name).pictures; self.drawer.mkdir(exist_ok=True, mode=0o700); folder.mkdir(exist_ok=True, mode=0o700)
            if sum(1 for _ in folder.iterdir()) >= PICTURES: raise Refused(409, 'This agent already has a lot of pictures.')
            pid = f'{secrets.token_hex(6)}.{kind}'
            with open(os.open(folder / pid, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'wb') as f: f.write(data)
        return {'id': pid}

    def shown(self, name, ref):
        """A picture for the page: one of a message in the conversation, or one that you added for this agent. It asks without looking at every agent again, because a chat can show many."""
        a, s = self.known.get(name) or self.find(name, managed=False)
        if '-' in ref:
            if not s: raise Refused(404, 'Koi doesn’t know that picture.')
            return s.shot(ref)
        path = next((p for kind in ('png', 'jpg', 'gif', 'webp') if re.fullmatch('[0-9a-f]{12}', ref) and a['managed'] and (p := self.desk(name).pictures / f'{ref}.{kind}').is_file() and not p.is_symlink()), None)
        try: data = path.read_bytes() if path and path.stat().st_size <= PICTURE else b''
        except OSError: data = b''
        if not (kind := kind_of_picture(data)): raise Refused(410, 'Image not available.')
        return data, kind

    def picture(self, name, pid):
        path = self.desk(name).pictures / pid if isinstance(pid, str) and PICTURE_ID.fullmatch(pid) else None
        if not path or not path.is_file(): raise Refused(404, 'That picture isn’t there any more. Add it again.')
        return path
