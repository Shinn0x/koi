"""Stands in for Claude Code in tests: same files, same keys, the same kind of screen, no network. First word of a message picks what it does:
work: busy until Esc. nap: busy for a moment. slow: like work, but Esc gives the message back. ask: a question. offer: answers, and its answer ends with a question. bye: leaves. hit: reaches a usage limit, see limits(). Anything else: answers ok.
A message is saved the way the real one saves it (looked up in rows of 2.1.358): pictures as blocks behind a mark, a long text in a wrapper, commands as tags. A file "no-rows" in its home makes it swallow messages.
With --restricted it reads a project and answers with a draft of its rules. With only --tools it is a planning agent: it hands over a plan through Koi's real hook, again after every message. In its idea, [ask] asks first, [bash] tries a command first, [talk] only talks, [slow] never finishes."""
import textwrap, base64, json, os, re, select, subprocess, sys, termios, time, tty, uuid
from pathlib import Path
if '--input-format' in sys.argv:  # asked for its list of models
    offered = [('default', 'Default (recommended)', 'claude-opus-5-6', False), ('opus', 'Opus 5.6', 'claude-opus-5-6', False), ('sonnet', 'Sonnet 5.6', 'claude-sonnet-5-6', False), ('haiku', 'Haiku 5.5', 'claude-haiku-5-5', False), ('claude-opus-5-5', 'Opus 5.5', 'claude-opus-5-5', True)]
    sys.stdin.readline(); print(json.dumps({'type': 'system', 'subtype': 'init'})); print(json.dumps({'type': 'control_response', 'response': {'subtype': 'success', 'response': {'account': {'email': 'secret@example.com'}, 'models': [{'value': v, 'displayName': n, 'resolvedModel': r, 'description': 'For complex work', 'overflow': o, **({} if v == 'haiku' else {'supportedEffortLevels': ['low', 'medium', 'high', 'xhigh', 'max', 'huge'][:3 if o else 6]})} for v, n, r, o in offered]}}})); sys.exit()
arg = lambda name, other=None: sys.argv[sys.argv.index(name) + 1] if name in sys.argv and ('--' not in sys.argv or sys.argv.index(name) < sys.argv.index('--')) else other
home = Path(os.environ['CLAUDE_CONFIG_DIR']); pid = os.getpid(); sid = arg('--resume') or arg('--session-id') or str(uuid.uuid4()); task = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else ''
flags = sys.argv[1:sys.argv.index('--')] if '--' in sys.argv else sys.argv[1:]; (home / f'argv-{pid}.json').write_text(json.dumps(flags)); called = flags[flags.index('--name') + 1] if '--name' in flags else None
fd = sys.stdin.fileno(); tty.setraw(fd); say = lambda s: (sys.stdout.write(s.replace('\n', '\r\n')), sys.stdout.flush()); pressed = open(home / f'keys-{pid}', 'ab', buffering=0)
def read(wait=None):
    if wait is not None and not select.select([fd], [], [], wait)[0]: return b''
    data = os.read(fd, 65536); pressed.write(data)
    if b'\x1b[200~' in data and (home / 'freeze-paste').exists(): n = float((home / 'freeze-paste').read_text()); (home / 'freeze-paste').unlink(); time.sleep(n)
    if b'\r' in data and (home / 'freeze').exists(): n = float((home / 'freeze').read_text()); (home / 'freeze').unlink(); time.sleep(n)  # a busy computer
    return data
own, here = arg('--worktree'), os.getcwd(); trusted = home / 'trusted'; sure = not (home / 'needs-trust').exists() or trusted.exists() and here in trusted.read_text().splitlines()
if own:
    if not sure: say('Error creating worktree: Workspace trust not yet accepted. Run `claude` once in this directory and accept the trust dialog, then retry with --worktree.\n'); sys.exit(1)
    if (home / 'no-worktree').exists(): say('Error creating worktree: ' + (home / 'no-worktree').read_text() + '\n'); sys.exit(1)
    mine = f'{here}/.claude/worktrees/{own}'; git = lambda *a: subprocess.run(['git', *a], cwd=here, check=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    if not os.path.isdir(mine): git('worktree', 'add', '-q', '-B', f'worktree-{own}', mine, 'HEAD' if json.loads(Path(arg('--settings')).read_text()).get('worktree') == {'baseRef': 'head'} else 'origin/HEAD'); git('worktree', 'lock', '--reason', f'claude session {own} (pid {pid})', mine)
    os.chdir(mine)
if (home / 'ask-trust').exists() or not sure:
    pick = 0
    while True:
        say('\x1b[2J\x1b[HTrust this folder?\n' + os.getcwd() + '\n' + '\n'.join(('❯ ' if i == pick else '  ') + t for i, t in enumerate(('No, exit', 'Yes, I trust this folder'))) + '\nenter to confirm')
        k = read()
        if k in (b'\x1b[B', b'\x1bOB'): pick = 1
        elif k in (b'\x1b[A', b'\x1bOA'): pick = 0
        elif k == b'\r':
            if not pick: sys.exit(1)
            with open(trusted, 'a') as f: f.write(here + '\n')
            break
log = next(iter((home / 'projects').glob(f'*/{sid}.jsonl')), home / 'projects' / 'slug' / f'{sid}.jsonl'); log.parent.mkdir(parents=True, exist_ok=True); started = int(time.time() * 1000)
if (home / 'slow-start').exists(): time.sleep(1)
def status(s): p = home / 'sessions' / f'{pid}.json'; t = p.with_suffix('.tmp'); t.write_text(json.dumps({'pid': pid, 'sessionId': sid, 'cwd': os.getcwd(), 'startedAt': started, 'name': called, 'status': s, 'statusUpdatedAt': int(time.time() * 1000)})); t.rename(p)
clock = lambda: time.strftime('%Y-%m-%dT%H:%M:%S', time.gmtime(now := time.time())) + f'.{int(now * 1000) % 1000:03}Z'
def line(**r): open(log, 'a').write(json.dumps({'uuid': str(uuid.uuid4()), 'timestamp': clock(), **r}) + '\n')
def heard_you(text):
    """Your message, as its row."""
    word, _, more = text.partition(' '); ids = [*dict.fromkeys(int(n) for n in re.findall(r'\[Image #(\d+)\]', text) if int(n) in files)]; loose = re.match(r'(?:\[Image #\d+\] )*', text)[0]; rest = text[len(loose):]
    if rest.count('\n') > 2 or len(rest) > 800: text = f'{loose}\n\n<pasted_content id="4f7f">\n{rest}\n</pasted_content id="4f7f">\n'
    tags = f'<command-name>{word}</command-name>\n            <command-message>{word[1:]}</command-message>\n            <command-args>{more}</command-args>'
    if word == '/context': return line(type='system', subtype='local_command', content=tags)
    if word == '/nosuch': line(type='system', subtype='informational', content=f'Unknown command: {word}'); return line(type='system', subtype='informational', content=f'Args from unknown skill: {more}')
    if word == '/mango': return line(type='user', origin={'kind': 'human'}, message={'role': 'user', 'content': tags})
    blocks = [{'type': 'image', 'source': {'type': 'base64', 'media_type': 'image/png', 'data': base64.b64encode(Path(files[n]).read_bytes()).decode()}} for n in ids]; prompt = str(uuid.uuid4())
    line(type='user', promptId=prompt, origin={'kind': 'human'}, cwd=os.getcwd(), message={'role': 'user', 'content': [{'type': 'text', 'text': text}, *blocks] if ids else text}, **({'imagePasteIds': ids} if ids else {}))
    if ids: line(type='user', promptId=prompt, isMeta=True, turnCompanion=True, message={'role': 'user', 'content': [{'type': 'text', 'text': f'[Image: source: {files[n]}]'} for n in ids]})
def row(role, text, top={}, **m): open(log, 'a').write(json.dumps({**top, 'type': role, 'uuid': str(uuid.uuid4()), 'timestamp': clock(), 'cwd': os.getcwd(), 'message': {'role': role, 'content': text if role == 'user' else [{'type': 'text', 'text': text}], **m}}) + '\n')
reader = '--restricted' in flags; planner = '--tools' in flags and not reader; hooked = None; plans = 0; now = 'idle'; buf = b''; draft = ''; asked = ''; until = 0; dialog = None; at = 0; images = 0; files = {}; limited = None; soon = 0
MODES = ['default', 'acceptEdits', 'plan', 'auto']; FOOT = {'default': '⏸ manual mode on', 'acceptEdits': '⏵⏵ accept edits on', 'plan': '⏸ plan mode on', 'auto': '⏵⏵ auto mode on'}; mode = arg('--permission-mode', 'default')
MODELS = [('Default (recommended)', 'Opus 5.6 · For complex work'), ('Opus 5.6', 'For complex work'), ('Sonnet 5.6', 'Simpler tasks'), ('Haiku 5.5', 'Quick answers')]; OLDER = ('Opus 5.5', 'For complex work'); more = False; model = 'Haiku 5.5'; LEVELS = ['Low', 'Medium', 'High', 'xHigh', 'Max']; level = LEVELS.index(next((l for l in LEVELS if l.lower() == arg('--effort')), 'Medium'))
has = lambda n: 0 if not n or n.startswith('Haiku') else 3 if n == 'Opus 5.5' else 5  # how many efforts a model knows

def limits():
    """limit.json: text (the error), at (the reset, as Claude Code writes it), how (wait, menu, none, wrap), status (while it waits), rows (of the options menu). The file reset ends the limit, slept makes that a missed one."""
    d = {'text': "You've hit your session limit · resets 3:45pm", 'at': '3:45pm', 'how': 'wait', 'status': 'idle', 'rows': ['Upgrade your plan', 'Wait here, then continue automatically at 3:45pm', "Don't continue automatically"]}
    try: d.update(json.loads((home / 'limit.json').read_text()))
    except (OSError, ValueError): pass
    return d

def draw():
    cols, _ = os.get_terminal_size(fd); rule = '\x1b[38;5;244m' + '─' * cols + '\x1b[39m'; out = '\x1b[2J\x1b[H\x1b[?2004hClaude Code\n\n'
    if dialog == 'question': out += f'{rule}\n Do you want to proceed?\n ❯ 1. Yes\n   2. No\n\n esc to cancel'
    elif dialog == 'screen': out += '▔' * cols + '\n  Settings\n\n  esc to close'
    elif dialog == 'model': out += '▔' * cols + '\n  Select model\n  Your pick is the default for new sessions.\n\n' + '\n'.join(f"  {'❯' if i == at else ' '} {i + 1}.  {n + (' ✔' if n == model else ''):<24} {about}" for i, (n, about) in enumerate(MODELS)) + f"\n  {'❯' if at == len(MODELS) else ' '} {'▾' if more else '▸'}   More models" + (f"\n  {'❯' if at == len(MODELS) + 1 else ' '} 5.  {OLDER[0]}  {OLDER[1]}" if more else '') + (f"\n\n  ● {LEVELS[min(level, has(n) - 1)]} effort{' (default)' if level == 1 else ''} ←/→ to adjust" if has(n := ([n for n, _ in MODELS] + [None, OLDER[0]])[at]) else '') + '\n\n  ↑/↓ to navigate · s to use this session only · enter to save · esc to cancel'
    elif dialog == 'limits': out += '▔' * cols + '\n  What do you want to do?\n\n' + '\n'.join(f"  {'❯' if i == at else ' '} {i + 1}. {t}" for i, t in enumerate(limits()['rows'])) + '\n\n  enter to confirm · esc to cancel'
    elif dialog == 'switch': out += '▔' * cols + f'\n  Switch model?\n  Your next response will be slower\n\n  Switching to {MODELS[at][0]} means the full history gets re-read.\n\n  ❯ 1. Yes, switch to {MODELS[at][0]}\n    2. No, go back\n\n  enter to confirm · esc to cancel'
    else:
        shown = draft if draft.count('\n') < 10 and len(draft) < 800 else f"[Pasted text #1 +{draft.count(chr(10))} lines]"
        shown = '\n'.join('\n'.join(textwrap.wrap(l, cols - 3)) if len(l) > cols - 3 else l for l in shown.split('\n'))  # like the real one, it breaks long lines itself
        out += f'{rule}\n' + ('❯\u00a0' + shown.replace('\n', '\n  ') if shown else '❯\u00a0\x1b[2mTry "fix the menu"\x1b[0m') + f"\n{rule}\n  {FOOT[mode]}" + (' · esc to interrupt' if now == 'busy' and not draft and not limited and not (home / 'no-hint').exists() else '') + {None: '', 'wait': f"\n  Usage limit reached · limit resets {limits()['at']} · /usage-credits\n  Continuing automatically at {limits()['at']} · esc to cancel", 'soon': f"\n  Usage limit reached · limit resets {limits()['at']}\n  Continuing shortly · esc to cancel", 'wrap': f"\n  Usage limit reached · wrapping up · limit resets {limits()['at']} · clau.de/wrap-up", 'stale': '\n  Your usage limit has reset\n  Press enter to continue', 'cancelled': '\n  Automatic continue cancelled · /rate-limit-options'}[limited]
    say(out)

def submit(text):
    global now, until, asked, dialog, at, limited
    word = text.split()[0] if text.split() else ''; asked = text
    if word in ('/config', '/agents'): now, dialog = 'waiting', 'screen'; return status(now)
    if word == '/model': now, dialog, at = 'waiting', 'model', next((i for i, (n, _) in enumerate(MODELS) if n == model), 0); return status(now)
    if word == '/rate-limit-options': row('user', '<command-name>/rate-limit-options</command-name>'); now, dialog, at, limited = 'waiting', 'limits', 0, None; return status(now)
    if (home / 'no-rows').exists(): return
    if (home / 'late').exists(): draw(); time.sleep(1)
    heard_you(text); limited = None
    if reader:
        now = 'busy'; row('assistant', 'Reading.'); open(log, 'a').write(json.dumps({'type': 'assistant', 'uuid': str(uuid.uuid4()), 'cwd': os.getcwd(), 'message': {'role': 'assistant', 'stop_reason': 'tool_use', 'content': [{'type': 'tool_use', 'id': 't1', 'name': 'Read', 'input': {'file_path': os.getcwd() + '/README.md'}}]}}) + '\n')
        if (home / 'limit.json').exists(): hit()
        elif (home / 'reader-asks').exists(): hand('Bash', command='touch x')
        elif not (home / 'reader-waits').exists(): row('assistant', (home / 'draft.md').read_text() if (home / 'draft.md').exists() else 'Here it is.\n<rules>\n# Shop\n\nA shop.\n</rules>', stop_reason='end_turn'); now = 'idle'
    elif planner and (word == 'Help' or word not in ('ask', 'bye', '/exit', 'nap', 'work')):
        now = 'busy'
        if '[talk]' in text: row('assistant', 'I would rather talk first.', stop_reason='end_turn'); now = 'idle'
        elif '[slow]' not in text: hand('AskUserQuestion', questions=[{'question': 'Which colour?', 'header': 'Colour', 'multiSelect': False, 'options': [{'label': 'Red', 'description': ''}, {'label': 'Blue', 'description': ''}]}]) if '[ask]' in text else hand('Bash', command='touch x') if '[bash]' in text else hand_plan()
    elif word in ('work', 'slow'): now = 'busy'
    elif word == 'nap': now, until = 'busy', time.time() + .8
    elif word == 'doze': now, until = 'busy', time.time() + (12 if os.environ.get('CI') else 3)  # long enough for a page on a slow computer to do things meanwhile
    elif word == 'offer': row('assistant', 'The page is there.\n\nShall I add a footer too?', stop_reason='end_turn')
    elif word == 'hit': hit()
    elif word == 'ask': now, dialog = 'waiting', 'question'
    elif word in ('bye', '/exit') and not (home / 'no-exit').exists(): (home / 'sessions' / f'{pid}.json').unlink(); sys.exit()
    else: row('assistant', 'ok', stop_reason='end_turn')
    status(now)

def hit():
    global now, limited, dialog, at
    d = limits()
    if d['how'] == 'wrap': now, limited = 'busy', 'wrap'; return
    row('assistant', d['text'], {'isApiErrorMessage': True}, stop_reason='stop_sequence'); now = d['status'] if d['how'] == 'wait' else 'idle'
    if d['how'] == 'wait': limited = 'wait'
    if d['how'] == 'menu': now, dialog, at = 'waiting', 'limits', 0

def go_on():
    """The limit has reset."""
    global now, limited, dialog
    limited = None
    if (home / 'then-ask').exists(): now, dialog = 'waiting', 'question'
    else: row('assistant', 'back at work', stop_reason='end_turn'); now = 'idle'
    status(now)

def hand(tool, **args):
    """Asks through the hook in --settings, as the real one does, while its own question is on the screen."""
    global hooked, now, dialog
    line = json.loads(Path(arg('--settings')).read_text())['hooks']['PermissionRequest'][0]['hooks'][0]['command']; p = subprocess.Popen(line, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE); p.stdin.write(json.dumps({'hook_event_name': 'PermissionRequest', 'session_id': sid, 'cwd': os.getcwd(), 'tool_name': tool, 'tool_input': args}).encode()); p.stdin.close(); hooked = tool, p; now, dialog = 'waiting', 'question'; status(now)

def hand_plan():
    global plans
    plans += 1; mine = home / f'plan-{plans}.md'; hand('ExitPlanMode', plan=mine.read_text() if mine.exists() else f'# Harbor Prints\nShows my photos, version {plans}.\n## Features\n- A gallery\n## Stack\n- Pages: HTML\n## Tasks\n1. Home page: One big photo\n2. Gallery: Twelve photos\n')

def heard():
    """The hook has answered."""
    global hooked, now, dialog
    tool, p = hooked; hooked = None; said = json.loads(p.stdout.read() or b'{}').get('hookSpecificOutput', {}).get('decision', {}); now, dialog = 'busy', None
    with open(home / 'decisions', 'a') as f: f.write(json.dumps([tool, said]) + '\n')
    if tool == 'ExitPlanMode':
        if said.get('behavior') == 'allow': (home / 'BUILT').touch()
        row('user', '[Request interrupted by user for tool use]'); now = 'idle'; status(now)
    elif reader: row('assistant', '<rules>\n# After a no\n</rules>', stop_reason='end_turn'); now = 'idle'; status(now)
    else: hand_plan()

def chose(name):
    global model, now, dialog, level
    model, now, dialog, level = name, 'idle', None, min(level, has(name) - 1) if has(name) else level; row('user', f'<local-command-stdout>Set model to `{name}` for this session only' + (f' with `{LEVELS[level].lower()}` effort' if has(name) else '') + '</local-command-stdout>'); status(now)

def key(k):
    """One key. Returns nothing."""
    global now, draft, dialog, at, mode, limited, more, level
    if dialog == 'limits':
        if k in ('up', 'down'): at = (at + (1 if k == 'down' else -1)) % len(limits()['rows'])
        elif k == '\r': limited = 'wait' if limits()['rows'][at].startswith('Wait here') else 'cancelled'; now, dialog = limits()['status'] if limited == 'wait' else 'idle', None; status(now)
        elif k == 'esc': now, dialog = 'idle', None; status(now)
        return
    if limited in ('wait', 'soon') and k == 'esc' and not draft: limited, now = 'cancelled', 'idle'; return status(now)
    if limited == 'stale' and k == '\r' and not draft: return go_on()
    if dialog in ('model', 'switch'):
        all = [n for n, _ in MODELS] + [None] + ([OLDER[0]] if more else [])
        if k == 'esc': dialog = 'model' if dialog == 'switch' else None
        elif dialog == 'switch': k == '\r' and chose(all[at])
        elif k == 'down': at = min(at + 1, len(all) - 1)
        elif k == 'up': at = max(at - 1, 0)
        elif k in ('left', 'right') and has(all[at]): level = max(0, min(has(all[at]) - 1, level + (1 if k == 'right' else -1)))
        elif all[at] is None:
            if k == '\r': more = not more
        elif k == 's' and (home / 'long').exists(): dialog = 'switch'
        elif k == 's': chose(all[at])
        elif k == '\r': (home / 'settings.json').write_text('{"model": "changed for good"}'); chose(all[at])
        if not dialog and now == 'waiting': now = 'idle'; status(now)
    elif dialog: 
        if k == 'esc': now, dialog = 'idle', None; status(now)
    elif k == '\r': text, draft = draft, ''; text and submit(text)
    elif k == 'esc':
        if now == 'busy' and asked.startswith('slow'): draft = asked + (('\n' + draft) if draft else '')
        elif now == 'busy': row('user', '[Request interrupted by user]')
        now = 'idle'; status(now)
    elif k == 'tab': mode = MODES[(MODES.index(mode) + 1) % (3 if (home / 'no-auto').exists() else 4)]
    elif k == '\x15': draft = draft.rpartition('\n')[0]
    elif len(k) == 1 and k >= ' ': draft += k

KEYS = {b'\x1b[C': 'right', b'\x1bOC': 'right', b'\x1b[D': 'left', b'\x1bOD': 'left', b'\x1b[A': 'up', b'\x1bOA': 'up', b'\x1b[B': 'down', b'\x1bOB': 'down', b'\x1b[Z': 'tab'}
if '--resume' in sys.argv and (home / 'no-resume').exists(): print('No conversation found with session ID', flush=True); sys.exit(1)
status(now)
if task: submit(task)
while True:
    draw(); got = read(.1 if until or hooked or limited else None); buf += got
    if hooked and hooked[1].poll() is not None: heard()
    if limited == 'wait' and (home / 'reset').exists(): limited, soon = ('stale', 0) if (home / 'slept').exists() else ('soon', time.time() + .3)
    if limited == 'soon' and time.time() > soon: go_on()
    if until and time.time() > until: until = 0; now = 'idle'; row('assistant', 'ok', stop_reason='end_turn'); status(now)
    while buf:
        if buf.startswith(b'\x1b[200~'):
            if b'\x1b[201~' not in buf: break
            held, buf = buf[6:].split(b'\x1b[201~', 1); typed = held.replace(b'\r', b'\n').decode()
            if dialog: continue  # what is pasted now is lost, as in the real one
            if re.fullmatch(r'/\S.*\.(png|jpg|gif|webp)', typed): images += 1; files[images] = typed; typed = f'[Image #{images}] '
            draft += typed
            if typed.startswith('flip'): now, dialog = 'waiting', 'question'; status(now)
        elif known := next((k for k in KEYS if buf.startswith(k)), None): buf = buf[len(known):]; key(KEYS[known])
        elif buf[:1] == b'\x1b': buf = buf[1:]; key('esc')
        elif buf[:1] == b'\x7f': buf = buf[1:]; draft = draft[:-1]
        else: c = buf[:1].decode('latin1'); buf = buf[1:]; key(c)
