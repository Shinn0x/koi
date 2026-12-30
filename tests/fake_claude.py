"""Stands in for Claude Code in tests: same files, same keys, no network. First word of a message picks what it does."""
import json, os, re, select, sys, termios, time, tty, uuid
from pathlib import Path
home = Path(os.environ['CLAUDE_CONFIG_DIR']); pid = os.getpid(); sid = str(uuid.uuid4()); task = sys.argv[sys.argv.index('--') + 1] if '--' in sys.argv else ''
fd = sys.stdin.fileno(); tty.setraw(fd); say = lambda s: (sys.stdout.write(s.replace('\n', '\r\n')), sys.stdout.flush()); pressed = open(home / f'keys-{pid}', 'ab', buffering=0)
def read(wait=None):
    if wait is not None and not select.select([fd], [], [], wait)[0]: return b''
    data = os.read(fd, 65536); pressed.write(data); return data
if (home / 'ask-trust').exists():
    pick = 0
    while True:
        say('\x1b[2J\x1b[HTrust this folder?\n' + os.getcwd() + '\n' + '\n'.join(('❯ ' if i == pick else '  ') + t for i, t in enumerate(('No, exit', 'Yes, I trust this folder'))) + '\nenter to confirm')
        k = read()
        if k in (b'\x1b[B', b'\x1bOB'): pick = 1
        elif k in (b'\x1b[A', b'\x1bOA'): pick = 0
        elif k == b'\r':
            if not pick: sys.exit(1)
            break
say('\x1b[2J\x1b[H\x1b[?2004h> ')
log = home / 'projects' / 'slug' / f'{sid}.jsonl'; log.parent.mkdir(parents=True, exist_ok=True); started = int(time.time() * 1000)
def status(s): p = home / 'sessions' / f'{pid}.json'; t = p.with_suffix('.tmp'); t.write_text(json.dumps({'pid': pid, 'sessionId': sid, 'cwd': os.getcwd(), 'startedAt': started, 'name': None, 'status': s, 'statusUpdatedAt': int(time.time() * 1000)})); t.rename(p)
def row(role, text, **m): open(log, 'a').write(json.dumps({'type': role, 'uuid': str(uuid.uuid4()), 'message': {'role': role, 'content': text if role == 'user' else [{'type': 'text', 'text': text}], **m}}) + '\n')
now = 'idle'; buf = b''
def submit(text):
    global now
    row('user', text); word = text.split()[0] if text.split() else ''
    if word == 'work': now = 'busy'
    elif word == 'ask': now = 'waiting'
    elif word == 'bye': (home / 'sessions' / f'{pid}.json').unlink(); sys.exit()
    else: row('assistant', 'ok', stop_reason='end_turn')
    status(now)
status(now)
if task: submit(task)
while True:
    buf += read()
    while buf:
        if buf.startswith(b'\x1b[200~'):
            if b'\x1b[201~' not in buf: break
            held, buf = buf[6:].split(b'\x1b[201~', 1); typed = held.replace(b'\r', b'\n').decode(); globals()['draft'] = globals().get('draft', '') + typed; typed.startswith('flip') and (globals().update(now='waiting'), status('waiting'))
        elif buf[:1] == b'\r': buf = buf[1:]; d = globals().pop('draft', ''); d and submit(d)
        elif buf[:1] == b'\x1b': buf = b''; now = 'idle'; status(now)
        else: globals()['draft'] = globals().get('draft', '') + buf[:1].decode('latin1'); buf = buf[1:]
