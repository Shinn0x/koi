"""Agents that a usage limit stopped. Claude Code waits and goes on by itself, so Koi only shows that, keeps its hands off, and presses the keys you ask for.
Whether an agent sleeps is what the agent itself says, on its screen and in its conversation. The numbers of the usage ring never decide it.
The words come from code.claude.com/docs (interactive-mode, "Wait for a usage limit to reset", and errors). What isn't recognized gets no key."""
import datetime, re, time
import screen
from refused import Refused

HIT = re.compile(r'^\W*You[’\']ve hit your (\w[\w .-]{0,30}?) limit\b(?:[ \t]*·[ \t]*resets[ \t]+([^\n·]{1,60}))?')
SAYS = (('Continuing automatically', 'waits'), ('Continuing shortly', 'soon'), ('Your usage limit has reset', 'stale'), ('Automatic continue cancelled', 'cancelled'), ('Automatic continue stopped after repeated', 'stopped'))
WAIT, DONT = 'Wait here, then continue automatically', 'Don’t continue automatically'
DAYS, MONTHS = ('mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'), ('jan', 'feb', 'mar', 'apr', 'may', 'jun', 'jul', 'aug', 'sep', 'oct', 'nov', 'dec')
TIME = re.compile(r'(?:(?P<day>[A-Za-z]{3})[a-z]*(?:\s+(?P<date>\d{1,2}))?(?:,|\s+at|,?\s)\s*)?(?P<hour>\d{1,2})(?::(?P<minute>\d\d))?\s*(?P<half>[ap]m)?(?:\s*\((?P<zone>[\w/+-]+)\))?', re.I)
WINDOW = {'session': 'session', 'weekly': 'week'}
FAR, SETTLE = 24 * 3600, 3  # Claude Code doesn't wait longer than a day by itself. Seconds until it has drawn whether it waits
ASLEEP = 'It is asleep until its limit resets. This would end that. Choose “Don’t continue” first.'
STALE = 'The limit has reset. Shall it go on?'
clock = time.time


# ---------------------------------------------------------------- reading
def hit(row):
    """The usage limit in a conversation's error, or None. A busy server is another error and has other words."""
    if row.get('isApiErrorMessage') is not True: return None
    parts = (row.get('message') or {}).get('content'); m = HIT.match(''.join(str(b.get('text', '')) for b in parts if isinstance(b, dict))) if isinstance(parts, list) else None
    if not m: return None
    try: at = datetime.datetime.fromisoformat(str(row.get('timestamp')).replace('Z', '+00:00')).timestamp()
    except ValueError: at = clock()
    return {'name': m[1], 'resets': (m[2] or '').strip(), 'at': at}


def when(text, base):
    """The next time after base that "3:45pm", "Mon 12:00am" or "Jan 7, 9am" can mean. None when it can't be read."""
    m = TIME.fullmatch(text.strip())
    if not m or not (m['half'] or m['minute']): return None
    try:
        zone = None
        if m['zone']: import zoneinfo; zone = datetime.timezone.utc if m['zone'] == 'UTC' else zoneinfo.ZoneInfo(m['zone'])
        hour = int(m['hour'])
        if m['half']:
            if not 1 <= hour <= 12: return None
            hour = hour % 12 + 12 * (m['half'].lower() == 'pm')
        start = datetime.datetime.fromtimestamp(base, zone); t = start.replace(hour=hour, minute=int(m['minute'] or 0), second=0, microsecond=0); day = (m['day'] or '').lower()
        if m['date']:
            t = t.replace(month=MONTHS.index(day) + 1, day=int(m['date']))
            if t < start: t = t.replace(year=t.year + 1)
        else:
            t += datetime.timedelta(days=(DAYS.index(day) - t.weekday()) % 7 if day else 0)
            if t < start: t += datetime.timedelta(days=7 if day else 1)
        return t.timestamp()
    except (ValueError, OSError, KeyError, ImportError): return None


def look(shown, known):
    """What Claude Code says at the bottom: waits, soon, stale, cancelled, stopped or None. known: the conversation ends with a limit. Only then lines above the message box count too, because an agent can write anything there."""
    found = screen.box(shown)
    if not found: return None
    lines = found[1]
    if known:
        all = [p for p, _ in screen.rows(shown)]; ends = [i for i, p in enumerate(all) if len(p) > 9 and not p.strip('─')]; above = [p for p in all[:ends[-2] if len(ends) > 1 else 0] if p.strip()][-12:]; last = max((i for i, p in enumerate(above) if HIT.match(p)), default=-1); lines = above[last + 1:] + lines
    said = [re.sub(r'^\W+', '', p) for p in lines]; return next((what for p in reversed(said) for words, what in SAYS if p.startswith(words)), None)


def menu(shown):
    """Claude Code's own options at a limit: where the arrow is, and which line waits. None when that isn't open."""
    if screen.box(shown): return None
    lines = [re.sub(r'^\s*(❯)?\s*(\d+\.\s+)?', lambda m: m[1] or '', p).replace("'", '’') for p, _ in screen.rows(shown)]; find = lambda words: next((i for i in range(len(lines) - 1, -1, -1) if lines[i].removeprefix('❯').startswith(words)), None); want = find(WAIT)
    return None if want is None and find(DONT) is None else {'here': next((i for i in range(len(lines) - 1, -1, -1) if lines[i].startswith('❯')), None), 'want': want}


# ---------------------------------------------------------------- in the helper
class Sleep:
    """The part of Koi for sleeping agents. The same rule as for messages: look first, then one key, then look again."""
    def doze(self, a, s, shown):
        """Says on an agent's data whether it sleeps: until when, whether it goes on by itself, and if not, why."""
        a['asleep'] = None; h = s and s.story.limit
        if not s or any(q.get('id') for q in a['asks']): return  # a real question comes first
        says = look(shown, bool(h)) if a['managed'] else None
        if says == 'stale':
            a['state'] = 'need'; a['asks'] = [{'id': None, 'sub': None, 'from': None, 'tool': None, 'text': STALE, 'detail': '', 'kind': 'limit'}]; a['ask'] = a['asks'][0]; return
        until = self.until_reset(h) if h else None; one = lambda wakes, why=None: a.update(state='rest', ask=None, asks=[], asleep={'name': h['name'] if h else 'usage', 'until': until and int(until * 1000), 'wakes': wakes, 'why': why})
        if says in ('waits', 'soon'): return one(True)
        status = s.info.get('status')
        if not h or status == 'busy' or status == 'waiting' and not menu(shown) or any(x['state'] == 'work' for x in a['subs']) or until and clock() >= until: return
        if clock() - h['at'] < SETTLE and says is None and not menu(shown): a['state'] = 'work'; return
        one(False, 'you' if says == 'cancelled' or self.desk(a['id']).stay == h['at'] else 'again' if says == 'stopped' else 'far' if until and until - clock() > FAR else None)

    def until_reset(self, h):
        """The status line knows it to the second. It counts when it means the same time as the error."""
        read, told = when(h['resets'], h['at']), self.usage.resets(WINDOW.get(h['name'])); return told if told and (read is None or abs(told - read) < 300) else read

    def dozing(self, name, s):
        """Whether a key would end the wait. Looks at the screen of this very moment."""
        known = bool(s and s.story.limit)
        for n in range(3 if known else 1):  # a limit is known, but the screen may just be drawn again
            if n: time.sleep(.1)
            if look(self.tmux.look(name), known) in ('waits', 'soon', 'stale'): return True
        return False

    def awake(self, name, s):
        if self.dozing(name, s): raise Refused(409, ASLEEP, why='asleep')

    def keep(self, name, stay, hold):
        """What happens to the messages that wait."""
        with self.lock:
            desk = self.desk(name); desk.stay = stay
            if desk.items: desk.held = hold; desk.save()

    def stay_asleep(self, name):
        """Don't continue: one Esc, only at an empty message box while it says that it waits. At any other moment Esc would do something else."""
        with self.hand(name):
            _, s = self.find(name); known = bool(s and s.story.limit); shown = self.tmux.look(name)
            if look(shown, known) not in ('waits', 'soon'): raise Refused(409, 'It isn’t asleep any more.')
            if screen.prompt(shown): raise Refused(409, 'There is unfinished text in its terminal. Clear it there first.', why='draft')
            self.tmux.key(name, 'Escape')
            if not self.watch(name, lambda t: screen.prompt(t) is not None and look(t, known) not in ('waits', 'soon'), 3): raise Refused(409, 'Claude Code still waits. Open its terminal under “…”.', why='terminal')
            self.keep(name, s.story.limit and s.story.limit['at'], True)

    def go_on(self, name):
        """The computer slept over the reset. Then Claude Code wants an Enter."""
        with self.hand(name):
            _, s = self.find(name); known = bool(s and s.story.limit); shown = self.tmux.look(name)
            if look(shown, known) != 'stale': raise Refused(409, 'It doesn’t wait for that any more.')
            if screen.prompt(shown): raise Refused(409, 'There is unfinished text in its terminal. Clear it there first.', why='draft')
            self.tmux.key(name, 'Enter')
            if not self.watch(name, lambda t: look(t, known) != 'stale', 3): raise Refused(409, 'Claude Code didn’t go on. Open its terminal under “…”.', why='terminal')

    def wake_up(self, name):
        """Picks Claude Code's own "Wait here, then continue automatically"."""
        with self.hand(name):
            a, s = self.find(name)
            if not s or not a['asleep']: raise Refused(409, 'It isn’t asleep any more.')
            if a['asleep']['wakes']: return
            with self.lock: self.busy_hands.add(s.id)
            try:
                if not menu(self.tmux.look(name)):
                    desk = self.desk(name); last = desk.last; self.put(name, s, '/rate-limit-options'); desk.last = last
                    if not self.watch(name, menu, 4): raise Refused(409, 'Claude Code didn’t show its options. Open its terminal under “…”.', why='terminal')
                for _ in range(15):
                    shown = self.tmux.look(name); m = menu(shown)
                    if not m: raise Refused(409, 'Koi couldn’t read that screen. Open its terminal under “…”.', why='terminal')
                    if m['want'] is None: raise Refused(409, 'Claude Code doesn’t offer that here.')
                    if m['here'] is None or m['here'] == m['want']: break
                    self.tmux.key(name, 'Down' if m['want'] > m['here'] else 'Up'); self.watch(name, lambda t: t != shown, .8)
                if m['here'] != m['want']: raise Refused(409, 'Koi couldn’t choose that. Open its terminal under “…”.', why='terminal')
                self.tmux.key(name, 'Enter')
                if not self.watch(name, lambda t: look(t, True) in ('waits', 'soon'), 5): raise Refused(409, 'Koi couldn’t see whether it waits now. Open its terminal under “…”.', why='terminal')
                self.keep(name, None, False)
            finally:
                self.close_menu(name)
                with self.lock: self.busy_hands.discard(s.id)

    def close_menu(self, name):
        if menu(self.tmux.look(name)): self.tmux.key(name, 'Escape'); self.watch(name, lambda t: screen.prompt(t) is not None, 2)
