#!/usr/bin/env python3
"""Checks Koi with real Claude Code agents, through the real container. Uses a little of your Claude usage.
Run:  tests/real.py <a folder Claude Code already trusts> [image]"""
import http.client, json, os, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; KOI = str(ROOT / 'helper/koi.py'); image = sys.argv[2] if len(sys.argv) > 2 else 'shin31/koi:dev'; PORT = 4748
work = Path(sys.argv[1]).resolve() / f'koi-check-{os.getpid()}'; work.mkdir(); state = Path(tempfile.mkdtemp(prefix='koi-real-'))
(state / 'bin').mkdir(); (state / 'bin/claude').write_text(f"#!/bin/sh\nexec '{shutil.which('claude')}' --model haiku --permission-mode default --allowedTools='Bash(sleep:*)' \"$@\"\n"); (state / 'bin/claude').chmod(0o755)  # small model, and it asks before writing
for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, lambda *a: sys.exit('stopped early'))
env = {**os.environ, 'KOI_STATE': str(state), 'KOI_PORT': str(PORT), 'KOI_IMAGE': image, 'KOI_NAME': f'koi-check-{os.getpid()}', 'PATH': f"{state}/bin:{os.environ['PATH']}"}; bad = []; agents = {}; seen_down = []
def koi(*a): return subprocess.run([sys.executable, KOI, *a], cwd=work, env=env, capture_output=True, text=True)
def helper(): return subprocess.Popen([sys.executable, KOI, 'helper'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def ok(name, v): print(('PASS ' if v else 'FAIL ') + name, flush=True); v or bad.append(name)
def ask(method, path, body=None):
    c = http.client.HTTPConnection('localhost', PORT, timeout=20); c.request(method, path, json.dumps(body or {}) if method == 'POST' else None, {'Cookie': f'koi_{PORT}={key}', 'Origin': f'http://localhost:{PORT}'}); r = c.getresponse(); d = r.read(); return r.status, d
def post(path, **b): s, d = ask('POST', '/api' + path, b); return s, json.loads(d or b'{}')
def follow():
    while not done:
        try:
            c = http.client.HTTPConnection('localhost', PORT, timeout=40); c.request('GET', '/api/events', headers={'Cookie': f'koi_{PORT}={key}'}); r = c.getresponse(); kind = None
            if r.status != 200: raise OSError
            while line := r.readline().decode():
                if line.startswith('event: '): kind = line[7:].strip()
                elif line.startswith('data: '):
                    d = json.loads(line[6:])
                    if kind == 'all': agents.clear(); agents.update({a['id']: a for a in d})
                    elif kind == 'agent': agents[d['id']] = d
                    else: agents.pop(d, None)
        except OSError: pass
        seen_down.append(time.time()); time.sleep(.5)
def until(f, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        try: v = f()
        except (KeyError, StopIteration, IndexError, OSError): v = None
        if v: return v
        time.sleep(.2)
said = lambda i, k='bot': ' | '.join(l['t'] for l in agents[i]['log'] if l['k'] == k); st = lambda i, s: agents[i]['state'] == s
def start(**b): s, d = post('/agents', **{'folder': str(work), **b}); return d.get('id')

def settled(i):
    """Starting up. A trust question is the user's to answer, never this script's."""
    v = until(lambda: 'READY' in said(i) and st(i, 'rest') or (agents[i]['ask'] or {}).get('kind'))
    if v is not True: raise SystemExit(f'agent is not ready: {v or agents.get(i)}')
    return True

def one():
    i = start(task='Reply with only the word READY.', kind='website'); ok('agent starts and answers', settled(i)); ok('it is a website builder', agents[i]['kind'] == 'website')
    post(f'/agents/{i}/send', text='Use the AskUserQuestion tool to ask me one question: which colour, with the choices Red and Blue. Then reply with only COLOUR= and my answer.'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'question' and a); ok('asks with choices', q and len(q['questions'][0]['options']) >= 2)
    post(f'/agents/{i}/answer', ask=q['id'], yes=True, answers={q['questions'][0]['question']: 'Green'}); ok('gets my answer', until(lambda: 'Green' in said(i) and st(i, 'rest'))); ok('my answer is in the chat', 'Green' in said(i, 'answer')); post(f'/agents/{i}/done', done=True); ok('done, and still takes messages', until(lambda: agents[i]['done'], 5))
    post(f'/agents/{i}/send', text='Use the Write tool to make a file named hello.md with exactly this text:\nHello "Koi" & $HOME'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'permission' and a); ok('asks before writing', q and 'hello.md' in q['detail']); ok('no typing while it asks', post(f'/agents/{i}/send', text='x')[0] == 409)
    ok('yes', post(f'/agents/{i}/answer', ask=q['id'], yes=True)[0] == 200); f = until(lambda: next(f for f in agents[i]['files'] if f['name'] == 'hello.md')); ok('file is in Results', f); s, d = ask('GET', f"/api/agents/{i}/files/{f['id']}?download=1"); ok('download is right', s == 200 and b'Hello "Koi" & $HOME' in d); until(lambda: st(i, 'rest'))
    post(f'/agents/{i}/send', text='Run this Bash command: touch nope.txt'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'permission' and a); post(f'/agents/{i}/answer', ask=q['id'], yes=False); ok('no stops it', until(lambda: st(i, 'rest')) and not (work / 'nope.txt').exists())
    post(f'/agents/{i}/send', text='Run this Bash command in the foreground: sleep 50'); until(lambda: any('sleep' in l['t'].lower() or l['k'] == 'step' for l in agents[i]['log'][-1:]) and st(i, 'work')); time.sleep(2); ok('a working agent is not removed', post(f'/agents/{i}/remove')[0] == 409); t = time.time(); post(f'/agents/{i}/stop'); ok('stop', until(lambda: st(i, 'rest'), 15) and time.time() - t < 15); return i
def two():
    new = work / 'new project'; ok('no new folder unless asked', post('/agents', folder=str(new))[0] == 404 and not new.exists()); i = start(task='Reply with only the word READY.', folder=str(new), create=True); ok('starts in a new folder, without koi allow', i and new.is_dir()); settled(i); s, d = post(f'/agents/{i}/subs', task='Run the Bash command "sleep 55" in the foreground, then reply with only the word SLOW', type='general-purpose'); k = until(lambda: next(x for x in agents[i]['subs'] if x['state'] == 'work')); ok('sub-agent starts', k); until(lambda: any(l['k'] == 'step' for l in agents[i]['subs'][0]['log']))
    until(lambda: agents[i]['log'][-1]['k'] == 'bot'); post(f"/agents/{i}/subs/{k['id']}/stop"); ok('stop only the sub-agent', until(lambda: next(x for x in agents[i]['subs'] if x['id'] == k['id'])['stopped'])); until(lambda: st(i, 'rest')); ok('remove it', post(f"/agents/{i}/subs/{k['id']}/remove")[0] == 200 and until(lambda: not any(x['id'] == k['id'] for x in agents[i]['subs']), 10))
    post(f'/agents/{i}/subs', task='Reply with only the word FIRST', type='general-purpose'); k = until(lambda: next(x for x in agents[i]['subs'] if x['id'] != k['id'] and x['state'] == 'rest')); ok('sub-agent finishes', k); until(lambda: st(i, 'rest')); post(f"/agents/{i}/subs/{k['id']}/send", text='Now reply with only the word SECOND'); ok('message a finished sub-agent', until(lambda: any(l['k'] == 'bot' and 'SECOND' in l['t'] for l in next(x for x in agents[i]['subs'] if x['id'] == k['id'])['log']))); until(lambda: st(i, 'rest')); return i

done = False; h = helper(); time.sleep(1)
try:
    up = koi('up'); ok('koi up', up.returncode == 0 and f'localhost:{PORT}/?key=' in up.stdout); up.returncode and print(up.stderr); key = (state / 'run/key').read_text().strip(); ok('page answers as soon as koi up is done', ask('GET', '/')[0] == 200); threading.Thread(target=follow, daemon=True).start(); until(lambda: agents, 5)
    ok('plain claude shows, view only', any(not a['managed'] for a in list(agents.values())) or not subprocess.run(['pgrep', '-x', 'claude'], capture_output=True).stdout)
    got = {}
    def run(n, f):
        try: got[n] = f()
        except (Exception, SystemExit) as e: ok(f'{n}: {e!r}', False)
    ts = [threading.Thread(target=run, args=(n, f), daemon=True) for n, f in (('one', one), ('two', two))]; [t.start() for t in ts]; [t.join(100) for t in ts]
    h.send_signal(signal.SIGTERM); h.wait(); n = len(seen_down); until(lambda: len(seen_down) > n, 10); agents.clear(); h = helper(); ok('helper restart: page recovers, agents still there', until(lambda: all(i in agents for i in got.values() if i), 15))
    for i in got.values(): ok('remove', post(f'/agents/{i}/remove')[0] == 200 and until(lambda: i not in agents, 10))
finally:
    done = True; koi('down'); subprocess.run(['tmux', '-S', str(state / 'tmux.sock'), 'kill-server'], capture_output=True); h.terminate(); h.wait(); shutil.rmtree(work); shutil.rmtree(state)
print('ALL PASS' if not bad else f'{len(bad)} FAILED'); sys.exit(bool(bad))
