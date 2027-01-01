"""Questions from Claude Code that wait for an answer on the page: may I run this, is this plan good, which one do you want."""
import json, re, secrets, threading, time, unicodedata
import repo
from refused import Refused

WHOLE = 20000  # what doesn't fit on the page can't get a yes there
QUESTIONS = {'Bash': ('Can I run this command?', 'command'), 'Write': ('Can I write this file?', 'file_path'), 'Edit': ('Can I change this file?', 'file_path'), 'MultiEdit': ('Can I change this file?', 'file_path'), 'NotebookEdit': ('Can I change this file?', 'notebook_path'), 'Read': ('Can I read this file?', 'file_path'), 'WebFetch': ('Can I open this page?', 'url'), 'WebSearch': ('Can I search the web for this?', 'query')}
SECRET = re.compile(rf'(^|/)(?!{repo.EXAMPLE}$)({repo.PRIVATE})$', re.I)
BLANK = '\u00a0\u115f\u1160\u2800\u3164\uffa0'  # these look like a space, or like nothing
PLAN_MODES = ('default', 'acceptEdits')
SLOW = 10  # seconds after which an answer that changed nothing is a problem
STUCK = 'Your answer was sent, but it still waits. Answer it in its terminal.'
SKIPPED = 'The user skipped these questions. Go on with your own best suggestions.'


def is_odd(c, before):
    """Characters that can't be seen, or that change how the text around them looks."""
    if c in '\n\t' or ' ' <= c <= '~': return False
    if c == '\ufe0f' or c == '\u200d' and before and (unicodedata.category(before) == 'So' or before == '\ufe0f' or '\U0001f3fb' <= before <= '\U0001f3ff'): return False  # part of an emoji
    return c in BLANK or unicodedata.category(c) in ('Cc', 'Cf', 'Co', 'Cs', 'Cn', 'Zl', 'Zp', 'Zs') and c != ' ' or '\ufe00' <= c <= '\ufe0e' or '\U000e0100' <= c <= '\U000e01ef'


class Marks:
    """Puts a visible mark in place of every odd character, and remembers which ones there were."""
    def __init__(self): self.odd, self.rtl, self.size = {}, False, 0

    def __call__(self, text):
        text = str(text); self.size += len(text); out, before = [], ''
        if text.isascii() and text.isprintable(): return text
        for c in text:
            if is_odd(c, before): code = f'U+{ord(c):04X}'; self.odd[code] = unicodedata.name(c, 'CONTROL CHARACTER' if unicodedata.category(c) == 'Cc' else 'UNKNOWN CHARACTER'); out.append(f'⟦{code}⟧')
            else: self.rtl = self.rtl or unicodedata.bidirectional(c) in ('R', 'AL', 'AN'); out.append(c)
            before = c
        return ''.join(out)

    def view(self): return {'odd': [f'{code} {name}' for code, name in self.odd.items()], 'rtl': self.rtl}


def change(tool, args, mark):
    """What would change in a file, or None for other tools."""
    text = lambda v: mark(v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
    part = lambda e: {'before': text(e.get('old_string', '')), 'after': text(e.get('new_string', '')), 'all': e.get('replace_all') is True}
    if tool == 'Write': return {'file': text(args.get('file_path', '')), 'text': text(args.get('content', '')), 'parts': []}
    if tool == 'Edit': return {'file': text(args.get('file_path', '')), 'text': None, 'parts': [part(args)]}
    if tool == 'MultiEdit': return {'file': text(args.get('file_path', '')), 'text': None, 'parts': [part(e) for e in args.get('edits') or [] if isinstance(e, dict)]}
    if tool == 'NotebookEdit': how = args.get('edit_mode') or 'replace'; return {'file': text(args.get('notebook_path', '')), 'text': text(args.get('new_source', '')) if how != 'delete' else None, 'parts': [], 'cell': text(args.get('cell_id') or ''), 'how': text(how)}


def session_rules(suggestions):
    """Claude Code's own "don't ask again", but only ever for this conversation. Other suggestions, like a new mode, are left out."""
    out = []
    for s in suggestions if isinstance(suggestions, list) else ():
        if not isinstance(s, dict) or s.get('type') != 'addRules' or s.get('behavior') != 'allow' or not isinstance(s.get('rules'), list): continue
        rules = [{k: r[k] for k in ('toolName', 'ruleContent') if k in r} for r in s['rules'] if isinstance(r, dict) and isinstance(r.get('toolName'), str) and r['toolName'] and isinstance(r.get('ruleContent', ''), str)]
        if rules and len(rules) == len(s['rules']): out.append({'type': 'addRules', 'rules': rules, 'behavior': 'allow', 'destination': 'session'})
    return out


class Ask:
    """One question. hidden says why the page can't show it whole, and then only the terminal can answer it."""
    def __init__(self, payload):
        self.id, self.session, self.event, self.decision, self.at, self.hidden, self.cut = secrets.token_hex(6), payload.get('session_id'), threading.Event(), None, 0, '', False; self.waited, self.listed, self.left = False, False, None
        self.tool = str(payload.get('tool_name')); self.input = args = payload.get('tool_input') if isinstance(payload.get('tool_input'), dict) else {}; text, key = QUESTIONS.get(self.tool, (f"Can I use {self.tool.split('__')[-1].replace('_', ' ')}?", None))
        sub = payload.get('agent_id'); sub = sub if isinstance(sub, str) else None; self.rules = session_rules(payload.get('permission_suggestions')); mark = Marks()
        self.view = {'id': self.id, 'sub': sub, 'from': sub, 'tool': self.tool, 'text': mark(text), 'detail': mark(args.get(key) if key else json.dumps(args, ensure_ascii=False)), 'kind': 'permission', 'about': mark(args['description']) if isinstance(args.get('description'), str) else '', 'folder': mark(payload.get('cwd') or ''),
                     'change': change(self.tool, args, mark), 'always': bool(self.rules), 'rules': [mark(r['toolName'] + (f"({r['ruleContent']})" if r.get('ruleContent') else '')) for a in self.rules for r in a['rules']]}
        if self.tool == 'AskUserQuestion':
            qs = self.choices(args.get('questions')); n = len(qs or ()); self.view.update(kind='question', questions=qs, text='Claude has a question for you' if n == 1 else f'Claude has {n} questions for you', always=False, rules=[])
            if not qs: self.hidden = 'This question needs its terminal.'
        if self.tool == 'ExitPlanMode':
            plan = args.get('plan') if isinstance(args.get('plan'), str) else ''; self.view.update(kind='plan', plan=mark(plan), text='Claude has a plan. Shall it start building?', detail='', always=False, rules=[])
            if not plan.strip(): self.hidden = 'This plan needs its terminal.'
        self.view.update(mark.view())
        if self.view['change'] and SECRET.search(self.view['change']['file']): self.hidden = 'This change is in a file that can hold passwords or keys, so it isn’t shown here. Answer it in its terminal.'
        elif mark.size > WHOLE: self.hidden = 'This question is too long to show here. Answer it in its terminal.'

    @staticmethod
    def choices(questions):
        """Claude's own questions with their choices, or None when they aren't as expected."""
        try:
            out = [{'question': q['question'], 'header': str(q.get('header') or ''), 'multi': q.get('multiSelect') is True, 'options': [{'label': o['label'], 'description': str(o.get('description') or '')} for o in q['options']]} for q in questions]
            return out if out and all(isinstance(t, str) and t.strip() for q in out for t in (q['question'], *(o['label'] for o in q['options']))) and all(q['options'] for q in out) else None
        except (TypeError, KeyError, AttributeError): return None

    def decide(self, **decision): self.at = time.time(); self.decision = decision; self.event.set()

    def reply(self, answers):
        """Gives Claude the chosen answers. Every question needs one."""
        said = {}
        for q in self.view['questions']:
            a = answers.get(q['question']) if isinstance(answers, dict) else None; parts = a if q['multi'] and isinstance(a, list) else [a]
            if not parts or not all(isinstance(p, str) and p.strip() and len(p) <= 2000 for p in parts): raise Refused(400, 'Answer every question first.')
            said[q['question']] = ', '.join(p.strip() for p in parts)
        self.decide(behavior='allow', updatedInput={**self.input, 'answers': said})

    def answer(self, yes, answers=None, always=False, mode=None):
        kind = self.view['kind']
        if kind == 'question': return self.reply(answers) if yes else self.decide(behavior='deny', message=SKIPPED)
        if not yes: return self.decide(behavior='deny', message='The user wants to keep planning.' if kind == 'plan' else 'The user said no from Koi.', interrupt=True)
        if kind == 'plan':  # Claude Code only takes a yes that sends the plan back
            if (mode or 'default') not in PLAN_MODES: raise Refused(400, 'Koi can start building in two ways: ask first, or accept changes.')
            return self.decide(behavior='allow', updatedInput=self.input, updatedPermissions=[{'type': 'setMode', 'mode': mode or 'default', 'destination': 'session'}])
        if mode: raise Refused(400, 'Only a plan can choose how to go on.')
        if always and not self.rules: raise Refused(400, 'Claude Code doesn’t offer “don’t ask again” for this one.')
        self.decide(behavior='allow', **({'updatedPermissions': self.rules} if always else {}))


def elsewhere(s):
    """What an agent in your own terminal asks, read from its conversation. None when Koi can't be sure which step it means. Only that terminal can answer it."""
    open = [t for story in (s.story, *(x.story for x in s.subs.values())) for t in story.open.items()]; sure = [t for t in open if t[1][0] in ('AskUserQuestion', 'ExitPlanMode')] or open
    if len(sure) != 1: return None
    id, (tool, args) = sure[0]; had = getattr(s, 'elsewhere', None)
    if not had or had[0] != id: q = Ask({'session_id': s.sid, 'cwd': s.info.get('cwd'), 'tool_name': tool, 'tool_input': args}); had = s.elsewhere = id, None if q.hidden else {**q.view, 'id': None, 'there': True, 'always': False, 'rules': []}
    return had[1]


class Asks:
    """The part of Koi that keeps these questions. Koi has the lock, the agents and the terminals."""
    def asked(self, payload):
        """A question to hold open for the page, or None when only the terminal can answer it."""
        q = Ask(payload)
        with self.lock:
            if self.projects.drafts.asked(q, payload) or self.writer.asked(q, payload): return q  # a planning agent or one that writes rules, and Koi has said no
            self.asks = {k: v for k, v in self.asks.items() if not v.at or time.time() - v.at < 60}
            if q.hidden: self.hidden[q.session] = time.time(), q.hidden; return None
            self.asks[q.id] = q
        return q

    def forget(self, q):
        with self.lock:
            if not q.event.is_set() and self.asks.pop(q.id, None): self.note(q, 'cut' if q.cut else 'there')

    def settle(self, s):
        """Closes what somebody answered in the terminal. Claude Code can leave the hook running then, so this looks at the agent itself: it stopped waiting, or that step has its result."""
        waits = s.info.get('status') == 'waiting'; steps = [t for story in (s.story, *(x.story for x in s.subs.values())) for t in story.open.values()]
        for q in self.open_asks(s.sid):
            listed = (q.tool, q.input) in steps; q.waited, q.listed = q.waited or waits, q.listed or listed; q.left = None if waits or not q.waited else q.left or time.time()
            if q.listed and not listed or q.left and time.time() - q.left > 1: self.forget(q); q.event.set()

    def note(self, q, how): self.over.setdefault(q.session, {})[q.id] = [how, time.time()]

    def answered(self, a, s, asking):
        """What became of each answer: sent, on (it goes on), stuck (it still waits), there (answered in its terminal) or cut (you interrupted it)."""
        mine = self.over.get(s.sid, {})
        for o in mine.values():
            if o[0] in ('sent', 'stuck') and a['state'] != 'need': o[:] = 'on', time.time()
            elif o[0] == 'sent' and asking: o[1] = time.time()  # it waits for another answer
            elif o[0] == 'sent' and time.time() - o[1] > SLOW: o[0] = 'stuck'
        for id in [id for id, o in mine.items() if o[0] != 'stuck' and time.time() - o[1] > 60]: del mine[id]
        a['answered'] = {id: o[0] for id, o in mine.items()}; return mine.values()

    def open_asks(self, sid): return [q for q in self.asks.values() if q.session == sid and not q.event.is_set()]

    def question(self, a, s):
        """Puts the open questions of an agent on its data. ask is the first one, for pages from before asks."""
        a['ask'], a['asks'] = None, []; self.settle(s); now = self.open_asks(s.sid); over = [o[0] for o in self.answered(a, s, bool(now))]
        if any(x['state'] == 'work' for x in a['subs']) and a['state'] == 'rest': a['state'] = 'work'
        asking = {q.view['from'] for q in now} - {None}
        for x in a['subs']:
            if x['id'] in asking: x['state'], x['end'], x['quiet'] = 'need', None, False
        a['subs'].sort(key=lambda x: x['state'] != 'need')
        if now: a['state'], a['asks'] = 'need', [q.view for q in now]
        elif a['state'] == 'need':
            if s.id in self.busy_hands or 'sent' in over and s.sid not in self.hidden: a['state'] = 'work'
            elif not a['managed'] and (there := elsewhere(s)): a['asks'] = [there]
            else: a['asks'] = [{'id': None, 'sub': None, 'from': None, 'tool': None, 'text': self.hidden.get(s.sid, (0, STUCK if 'stuck' in over else 'This question needs its terminal.'))[1], 'detail': a['attach'] or a['folder'], 'kind': 'terminal'}]
        if a['state'] != 'need' and time.time() - self.hidden.get(s.sid, (time.time(),))[0] > 5: self.hidden.pop(s.sid, None)
        a['ask'] = a['asks'][0] if a['asks'] else None

    def answer(self, agent_id, ask_id, yes, answers=None, always=False, mode=None, why=''):
        """why goes to Claude as a message of its own afterwards: a reason inside the answer looks odd to it, and it doesn't follow it."""
        if not isinstance(why, str) or len(why) > WHOLE: raise Refused(400, 'That message is too long.')
        with self.lock:
            a, s = self.find(agent_id); ask = next((x for x in a['asks'] if x['id'] and x['id'] == ask_id), None)
            if not ask: raise Refused(409, 'That question was already answered.', why='answered')
            if ask['kind'] != 'trust':
                if ask['kind'] == 'plan' and (d := self.projects.drafts.planner(agent_id)):
                    if yes: raise Refused(409, 'Approve this plan in the New window.', draft=d['id'])
                    if why.strip(): return self.projects.drafts.change(d['id'], why)
                self.asks[ask_id].answer(yes, answers, always, mode); self.note(self.asks[ask_id], 'sent')
                if not yes and why.strip(): self.wait_for(agent_id, why, first=True)
                return
        self.answer_trust(agent_id, yes)  # it types, so it waits for its turn without holding up everybody else
