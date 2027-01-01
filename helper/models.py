"""Which Claude model new agents start with, and how hard it thinks: one choice for every project, and one for a single project.
A choice is one word: "opus", or "opus@high" with its effort.
Koi keeps this in its own file. It never writes Claude's settings."""
import concurrent.futures, json, os, re, shutil, subprocess, threading, time
from talk import LEVELS, MODELS, Refused, private_write

ID = re.compile(r'[a-z][a-z0-9.\[\]-]{1,60}')  # opus, claude-opus-5-5
FRESH = 600  # seconds until Koi asks Claude Code again
ASK = json.dumps({'type': 'control_request', 'request_id': 'models', 'request': {'subtype': 'initialize'}}) + '\n'


def split(m):
    """opus@high: the model, and its effort or None."""
    id, _, level = m.partition('@') if isinstance(m, str) else ('', '', ''); return id, level or None
def flags(m):
    """What the claude command gets for this choice."""
    id, level = split(m); return [*(['--model', id] if id else []), *(['--effort', level] if level else [])]


def read_list(said):
    """What Claude Code offers this account, out of its first answer: [{id, name, about, old, full, efforts}] and the name of its own choice."""
    for line in said.splitlines():
        try: d = json.loads(line)
        except ValueError: continue
        if not isinstance(d, dict) or d.get('type') != 'control_response': continue
        all = ((d.get('response') or {}).get('response') or {}).get('models'); text = lambda m, k: ' '.join(str(m.get(k) or '').split())[:120]
        if not isinstance(all, list): return None
        all = [m for m in all if isinstance(m, dict) and isinstance(m.get('value'), str) and ID.fullmatch(m['value']) and text(m, 'displayName')]; own = next((m for m in all if m['value'] == 'default'), {})
        out = [{'id': m['value'], 'name': text(m, 'displayName'), 'about': text(m, 'description'), 'old': m.get('overflow') is True, 'full': m['resolvedModel'] if isinstance(m.get('resolvedModel'), str) and ID.fullmatch(m['resolvedModel']) else None,
                'efforts': [l for l in LEVELS if isinstance(m.get('supportedEffortLevels'), list) and l in m['supportedEffortLevels']]} for m in all if m['value'] != 'default']
        same = next((text(m, 'displayName') for m in all if m['value'] != 'default' and m.get('resolvedModel') and m['resolvedModel'] == own.get('resolvedModel')), None)
        return (out, same) if out else None
    return None


class Models:
    def __init__(self, koi):
        self.koi, self.path = koi, koi.folder / 'models.json'; good = lambda m: isinstance(m, str) and ID.fullmatch(split(m)[0]) and split(m)[1] in (None, *LEVELS) and m; self.list, self.own_name, self.asked, self.asking = [], None, 0, threading.Lock()
        try: d = json.loads(self.path.read_text()); self.every, self.own = good(d.get('every')) or None, {str(k): v for k, v in d.get('projects', {}).items() if good(v)}
        except (OSError, ValueError, AttributeError): self.every, self.own = None, {}

    def save(self): private_write(self.path, json.dumps({'every': self.every, 'projects': self.own}))

    # ---- what Claude Code offers
    def ask(self):
        """Claude Code's own list for this account. Nothing is sent to Claude, so it uses nothing of your plan. Without hooks and add-ons, in an empty folder."""
        if not shutil.which(self.koi.claude[0]): return None
        place = self.koi.folder / 'empty'; place.mkdir(exist_ok=True, mode=0o700)
        try: r = subprocess.run([*self.koi.claude, '-p', '--input-format', 'stream-json', '--output-format', 'stream-json', '--verbose', '--no-session-persistence', '--strict-mcp-config', '--settings', '{"disableAllHooks":true}'],
                                input=ASK.encode(), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=self.koi.clean(), cwd=place, timeout=20)
        except (OSError, subprocess.SubprocessError): return None
        return read_list(r.stdout.decode('utf-8', 'replace'))  # only the list is kept. The rest of the answer has your account in it
    def offered(self):
        """The list, at most ten minutes old. An older one is better than none."""
        with self.asking:
            if time.monotonic() - self.asked > FRESH or not self.asked:
                if got := self.ask(): (self.list, self.own_name), self.asked = got, time.monotonic()
                else: self.asked = time.monotonic() - FRESH + 20  # soon again
        return self.list
    def good(self, m):
        """Does Claude Code offer it? Koi only asks when it has to. Without a list, the four short names always work."""
        id, level = split(m); there = lambda l: any(x['id'] == id and (not level or level in x['efforts']) for x in l) or not l and id in MODELS and level in (None, *LEVELS)
        return isinstance(m, str) and (there(self.list) or there(self.offered()))
    def title(self, m): return next((x['name'] for x in self.list if x['id'] == split(m)[0]), None)
    def is_it(self, name, m):
        """Is the model with this name, as Claude Code shows it, the one you chose?"""
        m, _ = split(m)
        if t := self.title(m): return bool(name) and (name == t or name.startswith(t + ' '))
        return bool(name) and m in MODELS and name.lower().startswith(m)

    def on(self, a, m):
        """Does this agent have all of this choice already?"""
        return bool(a) and self.is_it(a['model'], m) and split(m)[1] in (None, a['effort'])

    def of(self, folder): return self.own.get(os.path.realpath(folder)) if folder else None
    def usual(self, folder):
        """One that Claude Code no longer offers would stop the agent from starting, so then it is the next best. The same goes for its effort."""
        def here(m):
            if not m or not self.list: return m
            id, level = split(m); x = next((x for x in self.list if x['id'] == id), None); return x and (m if level in (None, *x['efforts']) else id)
        return here(self.of(folder)) or here(self.every)

    def moved(self, old, new):
        """Its project's folder has another place now."""
        with self.koi.lock:
            if m := self.own.pop(os.path.realpath(old), None) if old else None: self.own[os.path.realpath(new)] = m; self.save()

    def shown(self):
        """The choice for all projects, and the one of each project that Koi knows."""
        return {'usual': self.every, 'own': (self.offered(), self.own_name)[1], 'models': self.list, 'projects': [{**{k: p[k] for k in ('project', 'name')}, 'model': self.of(os.path.expanduser(p['project']))} for p in self.koi.rules.projects()]}

    def choose(self, project, model):
        """None for a project: the same as all projects. None for all: whatever Claude Code would use itself.
        A project's choice is also for the agents that Koi runs there. Those that run elsewhere keep theirs."""
        if model is not None and not self.good(model): raise Refused(400, 'Koi doesn’t know that model.')
        if project is None:
            with self.koi.lock: self.every = model; self.save()
            return {'model': None, 'usual': model, 'changed': [], 'later': [], 'failed': []}
        folder = self.koi.rules.place('project', project)[0]
        with self.koi.lock:
            self.own.pop(folder, None)
            if model: self.own[folder] = model
            self.save(); mine = [a for a in self.koi.crew(folder) if model]
        def one(a):
            try: return a, self.koi.choose_model(a['id'], model), None
            except Refused as e: return a, None, e
        with concurrent.futures.ThreadPoolExecutor(8) as pool: done = list(pool.map(one, mine))
        return {'model': model, 'usual': self.every, 'changed': [{'id': a['id'], 'was': a['model']} for a, r, _ in done if r and (r['next'] or (r['model'], r['effort']) != (a['model'], a['effort']))], 'later': [a['id'] for a, r, _ in done if r and r['next']],
                'failed': [{'id': a['id'], 'name': a['name'], 'why': str(e), 'again': e.more.get('again') is True} for a, r, e in done if not r]}
