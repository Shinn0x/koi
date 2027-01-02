#!/usr/bin/env python3
"""Checks Koi with real Claude Code agents. Uses a little of your Claude usage.
Run:  tests/real.py <a folder Claude Code already trusts> [a Docker image, to show the page from Docker]
REPO=<a Git project to try things out in, also trusted> adds the check of the board with one agent and three tasks"""
import http.client, json, os, shutil, signal, subprocess, sys, tempfile, threading, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent)); from apart import forget, stay_apart
ROOT = Path(__file__).resolve().parent.parent; KOI = str(ROOT / 'helper/koi.py'); image = sys.argv[2] if len(sys.argv) > 2 else ''; PORT = 4748 if image else 4749
work = Path(sys.argv[1]).resolve() / f'koi-check-{os.getpid()}'; work.mkdir(); state = Path(tempfile.mkdtemp(prefix='koi-real-'))
(state / 'bin').mkdir(); (state / 'bin/claude').write_text(f"#!/bin/sh\nexec '{shutil.which('claude')}' --model haiku --permission-mode default --allowedTools='Bash(sleep:*)' \"$@\"\n"); (state / 'bin/claude').chmod(0o755)  # small model, and it asks before writing
(state / 'bin/notify-send').write_text(f'#!/bin/sh\nfor w; do last2=$last; last=$w; done; echo "$last2 | $last" >> "{state}/shown"\n'); (state / 'bin/notify-send').chmod(0o755)  # alerts of this test are written down, not shown on your screen
stay_apart(work, *([os.environ['REPO']] if os.environ.get('REPO') else []))
env = {**os.environ, 'KOI_STATE': str(state), 'KOI_PORT': str(PORT), 'KOI_IMAGE': image, 'KOI_NAME': f'koi-check-{os.getpid()}', 'KOI_SERVICE': f'koi-check-{os.getpid()}', 'PATH': f"{state}/bin:{os.environ['PATH']}"}; bad = []; agents = {}; seen_down = []; told = []
def koi(*a): return subprocess.run([sys.executable, KOI, *a], cwd=work, env=env, capture_output=True, text=True)
def helper(): return subprocess.Popen([sys.executable, KOI, 'helper'], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
def ok(name, v): print(('PASS ' if v else 'FAIL ') + name, flush=True); v or bad.append(name); v or print('  waiting for an answer:', asking(), flush=True); return bool(v)
def asking(): return [(a['name'], a['ask']['text'], a['ask'].get('detail')) for a in agents.values() if a.get('ask')]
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
                    elif kind == 'alert': told.append(d)
                    elif kind == 'gone': agents.pop(d, None)  # other news, such as the usage numbers, isn't about agents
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
    post(f'/agents/{i}/send', text='Use the Write tool to make a file named hello.md with exactly this text:\nHello "Koi" & $HOME'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'permission' and a); ok('asks before writing', q and 'hello.md' in q['detail']); got = post(f'/agents/{i}/send', text='x'); ok('a message waits while it asks', got[0] == 202 and got[1]['queued'] and post(f"/agents/{i}/queue/{got[1]['n']}/remove")[0] == 200)
    ok('yes', post(f'/agents/{i}/answer', ask=q['id'], yes=True)[0] == 200); f = until(lambda: next(f for f in agents[i]['files'] if f['name'] == 'hello.md')); ok('file is in Results', f); s, d = ask('GET', f"/api/agents/{i}/files/{f['id']}?download=1"); ok('download is right', s == 200 and b'Hello "Koi" & $HOME' in d); until(lambda: st(i, 'rest'))
    post(f'/agents/{i}/send', text='Run this Bash command: touch nope.txt'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'permission' and a); post(f'/agents/{i}/answer', ask=q['id'], yes=False); ok('no stops it', until(lambda: st(i, 'rest')) and not (work / 'nope.txt').exists())
    post(f'/agents/{i}/send', text='Run this Bash command in the foreground: sleep 50'); until(lambda: any('sleep' in l['t'].lower() or l['k'] == 'step' for l in agents[i]['log'][-1:]) and st(i, 'work')); time.sleep(2); ok('a working agent is not removed', post(f'/agents/{i}/remove')[0] == 409); t = time.time(); post(f'/agents/{i}/stop'); ok('stop', until(lambda: st(i, 'rest'), 15) and time.time() - t < 15); return i
def usage():
    s, d = ask('GET', '/api/usage'); u = json.loads(d); return s == 200 and (u['key'] or u['at'] and (u['session'] or u['week'])) and u
def two():
    new = work / 'new project'; ok('no new folder unless asked', post('/agents', folder=str(new))[0] == 404 and not new.exists()); i = start(task='Reply with only the word READY.', folder=str(new), create=True); ok('starts in a new folder, without koi allow', i and new.is_dir()); settled(i); s, d = post(f'/agents/{i}/subs', task='Run the Bash command "sleep 55" in the foreground, then reply with only the word SLOW', type='general-purpose'); k = until(lambda: next(x for x in agents[i]['subs'] if x['state'] == 'work')); ok('sub-agent starts', k); until(lambda: any(l['k'] == 'step' for l in agents[i]['subs'][0]['log']))
    until(lambda: agents[i]['log'][-1]['k'] == 'bot'); post(f"/agents/{i}/subs/{k['id']}/stop"); ok('stop only the sub-agent', until(lambda: next(x for x in agents[i]['subs'] if x['id'] == k['id'])['stopped'])); until(lambda: st(i, 'rest')); ok('remove it', post(f"/agents/{i}/subs/{k['id']}/remove")[0] == 200 and until(lambda: not any(x['id'] == k['id'] for x in agents[i]['subs']), 10))
    post(f'/agents/{i}/subs', task='Reply with only the word FIRST', type='general-purpose'); k = until(lambda: next(x for x in agents[i]['subs'] if x['id'] != k['id'] and x['state'] == 'rest')); ok('sub-agent finishes', k); ok('and says how', k['end'] == 'done'); until(lambda: st(i, 'rest')); post(f"/agents/{i}/subs/{k['id']}/send", text='Now reply with only the word SECOND'); ok('message a finished sub-agent', until(lambda: any(l['k'] == 'bot' and 'SECOND' in l['t'] for l in next(x for x in agents[i]['subs'] if x['id'] == k['id'])['log']))); until(lambda: st(i, 'rest')); return i

def words():
    """What you write for a sub-agent reaches it as you wrote it, through its main agent: the first words, and a message later."""
    i = start(task='Reply with only the word READY.'); settled(i); hard = 'Reply with only the word GOT.\n\nhlep  teh "agnet" \U0001F41F don\'t fix this: `code`, $HOME & <b>\n- one\n- two'; later = 'Now reply with only the word LATER.\n"quotes",  two spaces,\nand a typo: recieve'
    for n, (task, kind) in enumerate(((hard, None), ('look arround and reply with only the word SEEN', 'Explore'))):
        post(f'/agents/{i}/subs', task=task, type=kind); k = until(lambda: next(x for x in agents[i]['subs'] if x['asked'] == task)); ok(f'sub-agent {n + 1} has exactly my words', k and k['words'] == 'same' and next(l['t'] for l in k['log'] if l['k'] == 'lead') == task) or print('  it got:', k and [l['t'] for l in k['log'] if l['k'] == 'lead'], flush=True)
        if n == 0: one_ = k['id']; until(lambda: next(x for x in agents[i]['subs'] if x['id'] == one_)['state'] == 'rest'); until(lambda: st(i, 'rest')); post(f'/agents/{i}/subs/{one_}/send', text=later); it = lambda: next(x for x in agents[i]['subs'] if x['id'] == one_)['log']; ok('and a later message too', until(lambda: any(l['t'] == later for l in it() if l['k'] == 'you'))); ok('and it answers', until(lambda: any('LATER' in l['t'] for l in it() if l['k'] == 'bot'))); until(lambda: st(i, 'rest')); print('  it got:', [l['t'] for l in it() if l['k'] != 'bot'], flush=True)
    return i

def alerts():
    """What an agent needs, finishes or loses is said once: by the page that takes it, otherwise by the computer."""
    on = post('/alerts', on=True, need=True, done=True, failed=True, computer=True, sound=False)[1]; ok('alerts are on, and this computer can show them', on['on'] and on['can']); i = start(task='Reply with only the word READY.'); settled(i)
    mine = lambda kind: [t for t in told if t['agent'] == i and t['kind'] == kind]; shown = lambda: (state / 'shown').read_text() if (state / 'shown').exists() else ''; ok('finished', until(lambda: len(mine('done')) == 1, 10)); ok('the computer shows it when no page does', until(lambda: mine('done')[0]['title'] in shown(), 10))
    post(f'/agents/{i}/send', text='Run this Bash command: touch nope.txt'); q = until(lambda: (a := agents[i]['ask']) and a['kind'] == 'permission' and a); ok('needs you', until(lambda: len(mine('need')) == 1, 10)); a = mine('need')[0]; ok('nothing private in it', 'nope' not in json.dumps(a) and 'needs you' in a['title']); first = post(f"/alerts/{a['id']}/claim")[1]; ok('one page takes it, a second one does not', first['yours'] and not post(f"/alerts/{a['id']}/claim")[1]['yours']); time.sleep(8); post(f'/agents/{i}/answer', ask=q['id'], yes=False); until(lambda: st(i, 'rest')); time.sleep(5); ok('and it is not said again, also after the answer', len(mine('need')) == 1 and a['title'] not in shown()); n = len(mine('done')); post(f'/agents/{i}/subs', task='Run the Bash command "sleep 12" in the foreground, then reply with only the word SLOW', type='general-purpose'); k = until(lambda: next(x for x in agents[i]['subs'] if x['state'] == 'work')); until(lambda: agents[i]['subs'][0]['state'] != 'work' or not time.sleep(.3) and len(mine('done')) > n); early = agents[i]['subs'][0]['state'] == 'work'; ok('not finished while its sub-agent works', k and not early); ok('finished after it', until(lambda: len(mine('done')) > n, 20))
    until(lambda: st(i, 'rest')); os.kill(int(subprocess.run(['tmux', '-S', str(state / 'tmux.sock'), 'list-panes', '-t', i, '-F', '#{pane_pid}'], capture_output=True, text=True).stdout), signal.SIGKILL); ok('closed by itself', until(lambda: any('closed by itself' in t['title'] for t in mine('failed')), 15)); print('  the computer showed:', shown().strip().split('\n'), flush=True)

def docs():
    """A document that you give to a task. The agent reads it without asking you."""
    c = http.client.HTTPConnection('localhost', PORT, timeout=20); c.request('POST', '/api/projects/docs?name=Fruit%20list.md', b'# Fruit\n\nThe fruit of this week is the PAPAYA.\n', {'Cookie': f'koi_{PORT}={key}', 'Origin': f'http://localhost:{PORT}'}); r = c.getresponse(); d = json.loads(r.read()); ok('a document arrives', r.status == 201)
    at = work / 'docs'; at.mkdir(); p = post('/projects/open', folder=str(at))[1]['project']; board = lambda: next(x for x in json.loads(ask('GET', '/api/projects')[1])['projects'] if x['id'] == p['id']); post(f"/projects/{p['id']}/tasks", rev=board()['rev'], title='Reply with only the name of the fruit of this week', docs=[d['id']]); t = lambda: board()['tasks'][-1]; ok('the task has it', t()['docs'] == [{k: d[k] for k in ('id', 'name', 'size')}])
    post(f"/projects/{p['id']}/tasks/{t()['id']}/start", rev=board()['rev']); asked = []; ok('the agent read it', until(lambda: (asked.extend(asking()), t()['col'] == 'review')[1], 70) and until(lambda: 'PAPAYA' in said(t()['agent']['id']).upper(), 5)); ok('and never asked you', not [a for a in asked if 'Fruit' in str(a)]); return t()['agent']['id']

def three():
    """One agent does three tasks in its own copy of a Git project. The second needs a file that is newer than the copy, and the third waits for the second."""
    at = Path(repo).resolve(); late = f'later-{os.getpid()}.txt'; git = lambda *a: subprocess.run(['git', '-c', 'user.name=Koi', '-c', 'user.email=koi@example.com', *a], cwd=at, capture_output=True, text=True, check=True).stdout.strip()
    d = post('/projects/open', folder=str(at))[1]; id = d['project']['id']; board = lambda: next(x for x in json.loads(ask('GET', '/api/projects')[1])['projects'] if x['id'] == id); do = lambda t, what, **b: post(f'/projects/{id}/tasks/{t}/{what}', rev=board()['rev'], **b); card = lambda t: next(x for x in board()['tasks'] if x['id'] == t); who = lambda: json.loads(ask('GET', f'/api/projects/{id}/agents')[1])
    def new(title): post(f'/projects/{id}/tasks', rev=board()['rev'], title=title); return board()['tasks'][-1]['id']
    a, b, c = new('Reply with only the word ONE'), new(f'Open {late} in your folder with the Read tool, without any other tool, and reply with only the word in it'), new('Reply with only the word THREE'); ok('a board suggests a new agent first', who()['best'] is None); do(a, 'start'); ok('first task', until(lambda: card(a)['col'] == 'review', 60)); i = card(a)['agent']['id']; ok('in its own copy', agents[i]['copy'])
    (at / late).write_text('PELICAN'); git('add', late); git('commit', '-qm', 'Later'); ok('not suggested while its task waits for you', who()['best'] is None); do(a, 'move', to='done'); ok('then Koi suggests it', who()['best'] == i); ok('it gets the second task', do(b, 'start', agent=i)[0] == 200); ok('the third waits for it', do(c, 'wait', agent=i)[0] == 200)
    ok('the second task saw the newest file', until(lambda: card(b)['col'] == 'review', 60) and until(lambda: 'PELICAN' in said(i), 5)); ok('the third began by itself, with the same agent', until(lambda: card(c)['col'] == 'review', 60) and card(c)['agent']['id'] == i and card(c)['turns'] == 1); ok('one agent for three tasks', len(who()['agents']) == 1); do(b, 'move', to='done'); do(c, 'move', to='done'); ok('and now it can be tidied up', who()['agents'][0]['tidy']); return i

repo = os.environ.get('REPO')  # a Git project to try out things in, which Claude Code already trusts. The check adds a commit and a copy to it. Without it, part three is left out
only = os.environ.get('ONLY')  # ONLY=three runs one of them, and nothing after it
done = False; h = helper(); time.sleep(1)
try:
    up = koi('up', '--docker' if image else '--no-docker'); ok('koi up', up.returncode == 0 and f'localhost:{PORT}/?key=' in up.stdout); up.returncode and print(up.stderr); key = (state / 'run/key').read_text().strip(); ok('page answers as soon as koi up is done', ask('GET', '/')[0] == 200); threading.Thread(target=follow, daemon=True).start(); until(lambda: agents, 5)
    ok('plain claude shows, view only', any(not a['managed'] for a in list(agents.values())) or not subprocess.run(['pgrep', '-x', 'claude'], capture_output=True).stdout)
    got = {}
    def run(n, f):
        try: got[n] = f()
        except (Exception, SystemExit) as e: ok(f'{n}: {e!r}', False)
    ts = [threading.Thread(target=run, args=(n, f), daemon=True) for n, f in (('one', one), ('two', two), ('words', words), ('alerts', alerts), ('docs', docs), ('three', three)) if (not only or n == only) and (n != 'three' or repo)]; [t.start() for t in ts]; [t.join(100) for t in ts]
    if only: raise SystemExit('ALL PASS' if not bad else f'{len(bad)} FAILED')
    u = until(usage, 10); ok(f'usage numbers arrive from the official status line: {u}', u)
    i = got.get('one'); s, d = post('/projects/open', folder=agents[i]['folder'], agents=True); p = d.get('project') or {}; card = lambda: next((t for t in next(x for x in json.loads(ask('GET', '/api/projects')[1])['projects'] if x['id'] == p['id'])['tasks'] if (t['agent'] or {}).get('id') == i), None)
    ok('a board takes in an agent that was there first', s == 201 and card() and card()['col'] == 'doing'); post(f'/agents/{i}/send', text='Reply with only the word BOARD.'); ok('and its task goes to Review when it has finished', until(lambda: card()['col'] == 'review'))
    h.send_signal(signal.SIGTERM); h.wait(); n = len(seen_down); until(lambda: len(seen_down) > n, 10); agents.clear(); h = helper(); ok('helper restart: page recovers, agents still there', until(lambda: all(i in agents for i in got.values() if i), 15))
    for i in filter(None, got.values()): ok('remove', post(f'/agents/{i}/remove')[0] == 200 and until(lambda: i not in agents, 10))
finally:
    done = True; koi('down'); subprocess.run(['tmux', '-S', str(state / 'tmux.sock'), 'kill-server'], capture_output=True); h.terminate(); h.wait(); shutil.rmtree(work); shutil.rmtree(state); forget(work)
print('ALL PASS' if not bad else f'{len(bad)} FAILED'); sys.exit(bool(bad))
