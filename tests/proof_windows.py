"""Can psmux stand in for tmux on Windows? Runs on GitHub's Windows machine, without any secret and without a signed-in Claude.
Every line says PASS, FAIL or NOTE. Run: python tests/proof_windows.py   (it calls itself as the stand-in agent and as the startup task)"""
import ctypes, hashlib, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request, zipfile
from pathlib import Path
URL, SUM = 'https://github.com/psmux/psmux/releases/download/v3.4.0/psmux-v3.4.0-windows-x64.zip', 'a66b6be7c13c6fa0dc3660a267b9e34eaa91a4eb7f07fbd55a0468018bd0f721'


def stand_in(log, *args):
    """Writes down its arguments and every character it gets, and shows a screen like an agent does."""
    k = ctypes.windll.kernel32; k.GetStdHandle.restype = ctypes.c_void_p; i, o = k.GetStdHandle(-10), k.GetStdHandle(-11); mode = ctypes.c_uint32(); k.GetConsoleMode(ctypes.c_void_p(o), ctypes.byref(mode)); k.SetConsoleMode(ctypes.c_void_p(o), mode.value | 4); k.SetConsoleMode(ctypes.c_void_p(i), 0x200); k.SetConsoleOutputCP(65001)
    sys.stdout.reconfigure(encoding='utf-8'); print('\x1b[?2004h\x1b[2J\x1b[Hcaf\u00e9 \u2714 \u2502\u2500\u256e \x1b[31mred\x1b[0m', flush=True); put = lambda kind, data: open(log, 'a', encoding='utf-8').write(json.dumps([kind, data]) + '\n')
    put('args', args); put('cwd', os.getcwd()); buf, n = ctypes.create_unicode_buffer(4096), ctypes.c_uint32()
    while k.ReadConsoleW(ctypes.c_void_p(i), buf, 4000, ctypes.byref(n), None):
        text = buf[:n.value]; put('in', text); print(f'got {len(text)}', flush=True)
        if 'QUIT' in text: return


def main():
    bad = []; top = Path(tempfile.mkdtemp()) / 'Koi t\u00e9st folder'; top.mkdir(); data = top / 'data'; data.mkdir(); work = top / 'my w\u00f6rk'; work.mkdir()
    def say(name, v, more=''): print(f"{'PASS' if v else 'FAIL'} {name} {more if not v or more else ''}".rstrip(), flush=True); v or bad.append(name)
    def check(name, f):
        try: r = f(); say(name, *(r if isinstance(r, tuple) else (r,)))
        except Exception as e: say(name, False, repr(e)[:600])
    z = top / 'p.zip'; urllib.request.urlretrieve(URL, z); say('checksum', hashlib.sha256(z.read_bytes()).hexdigest() == SUM); zipfile.ZipFile(z).extractall(top / 'psmux 3.4'); exe = next((top / 'psmux 3.4').rglob('psmux.exe'))
    plain = {k: v for k, v in os.environ.items() if k.upper() != 'PSMODULEPATH'}  # PowerShell 7 leaves its own, and then 5.1 misses commands
    ps = lambda text: subprocess.run(['powershell', '-NoProfile', '-Command', text], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=90, env=plain)
    sign = ps(f"$s = Get-AuthenticodeSignature '{exe}'; \"$($s.Status) $($s.SignerCertificate.Subject)\""); said = sign.stdout.strip(); say('signature', said.startswith('Valid'), said + sign.stderr[:400])
    conf = top / 'psmux.conf'; conf.write_text('set -g status off\nset -g history-limit 20000\nset -s escape-time 0\nset -g prefix C-b\n', encoding='utf-8'); env = {**{k: v for k, v in os.environ.items() if k not in ('TMUX', 'TMUX_PANE')}, 'PSMUX_DATA_DIR': str(data), 'PSMUX_NO_WARM': '1', 'PSMUX_CONFIG_FILE': str(conf)}
    def mux(*a, to=None, **more): return subprocess.run([str(exe), '-f', str(conf), *a], capture_output=True, text=True, encoding='utf-8', errors='replace', env={**env, **({'PSMUX_SESSION_NAME': to} if to else {})}, timeout=30, **more)
    def heard(log): return [json.loads(l) for l in log.read_text(encoding='utf-8').splitlines()] if log.exists() else []
    def until(f, seconds=10):
        end = time.time() + seconds
        while time.time() < end:
            if v := f(): return v
            time.sleep(.1)
    def start(name, *args, log=None): log = log or top / f'{name}.log'; r = mux('new-session', '-d', '-s', name, '-x', '180', '-y', '50', '-c', str(work), '--', sys.executable, str(Path(__file__).resolve()), 'stand-in', str(log), *args); until(lambda: len(heard(log)) > 1, 15); return log, r
    print('NOTE', mux('-V').stdout.strip(), sys.version.split()[0], sys.getwindowsversion().build, flush=True)
    odd = ['say "hi"', 'a & b', '%PATH%', 'one; two;', 'line 1\nline 2', 'fish \U0001f41f', 'C:\\end\\', "it's", '$env:PATH', '', '--model']; log, r = start('koi-one', *odd); h = dict(heard(log)[:2])
    check('starts in a folder with a space and an accent', lambda: (h.get('cwd') == str(work), f"{h.get('cwd')} {r.stderr[:300]}")); check('arguments arrive exactly', lambda: (h.get('args') == odd, json.dumps([x for x in zip(odd, h.get('args') or []) if x[0] != x[1]] or h.get('args'))))
    for k, v in (('@koi_kind', 'website'), ('@koi_name', 'Caf\u00e9 "one"'), ('@koi_done', '1')): mux('set-option', '-t', 'koi-one', k, v)
    def panes(): l = mux('list-panes', '-a', '-F', '#{pane_pid}\t#{session_name}\t#{session_created}\t#{@koi_kind}\t#{@koi_done}\t#{@koi_name}').stdout.splitlines(); return [x.split('\t') for x in l]
    alive = lambda pid: str(pid) in subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout
    start('koi-two', 'x'); mux('set-option', '-t', 'koi-two', '@koi_kind', 'api')
    def listed(): p = panes(); d = {x[1]: x for x in p}; return d['koi-one'][3:] == ['website', '1', 'Caf\u00e9 "one"'] and d['koi-two'][3] == 'api' and all(alive(x[0]) for x in p), json.dumps(p)
    check('list-panes keeps our marks, and numbers of living programs', listed)
    def name_of(): pid = panes()[0][0]; return 'python' in subprocess.run(['tasklist', '/FI', f'PID eq {pid}', '/NH'], capture_output=True, text=True).stdout.lower(), pid
    check('the number is the program itself', name_of); check('exact names work: -t =name:', lambda: (mux('has-session', '-t', '=koi-one').returncode == 0 and mux('has-session', '-t', '=koi-on').returncode != 0, mux('has-session', '-t', '=koi-one').stderr[:200]))
    got = lambda: ''.join(x[1] for x in heard(log) if x[0] == 'in')
    def paste(): text = 'line one\nline "two" \u2714\nline three'; n = len(got()); a = mux('load-buffer', '-t', 'koi-one', '-b', 'b1', '-', input=text); b = mux('paste-buffer', '-p', '-d', '-b', 'b1', '-t', 'koi-one'); until(lambda: len(got()) >= n + len(text), 6); time.sleep(.5); g = got()[n:]; return g.replace('\r\n', '\n').replace('\r', '\n') == f'\x1b[200~{text}\x1b[201~', f'{g!r} {a.stderr[:200]} {b.stderr[:200]}'
    check('a message with three lines arrives in one piece', paste)
    for key, want in (('Enter', '\r'), ('Escape', '\x1b'), ('C-x', '\x18'), ('C-k', '\x0b'), ('BTab', '\x1b[Z'), ('Up', '\x1b[A')):
        def press(): n = len(got()); mux('send-keys', '-t', 'koi-one', key); until(lambda: len(got()) > n, 4); time.sleep(.3); return got()[n:] == want, repr(got()[n:])
        check(f'key {key}', press)
    def screen(): s = mux('capture-pane', '-p', '-t', 'koi-one').stdout; return 'caf\u00e9 \u2714 \u2502\u2500\u256e red' in s, repr(s.strip()[:300])
    check('the screen with accents and lines', screen); check('the screen with colours', lambda: ('31mred' in mux('capture-pane', '-e', '-p', '-t', 'koi-one').stdout, repr(mux('capture-pane', '-e', '-p', '-t', 'koi-one').stdout.strip()[:200])))
    def control():
        p = subprocess.Popen([str(exe), '-CC', 'attach-session', '-t', 'koi-one'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env={**env, 'PSMUX_SESSION_NAME': 'koi-one', 'PSMUX_TARGET_SESSION': 'koi-one'}); out = []; import threading; threading.Thread(target=lambda: [out.append(c) for c in iter(lambda: p.stdout.read1(4096), b'')], daemon=True).start(); time.sleep(1); n = len(got()); p.stdin.write(b'send-keys -t koi-one -l hello\n'); p.stdin.flush(); until(lambda: 'hello' in got()[n:], 6); time.sleep(1); p.kill(); s = b''.join(out)
        return b'%output' in s and 'hello' in got()[n:], repr(s[-500:])
    check('live output and keys for the Terminal tab', control)
    def doors():
        files = {p.name: p for p in data.rglob('*') if p.is_file()}; ports = [(n, int(p.read_text().strip())) for n, p in files.items() if n.endswith('.port')]; net = subprocess.run(['netstat', '-ano', '-p', 'TCP'], capture_output=True, text=True).stdout; lines = [l.split() for l in net.splitlines() if 'LISTENING' in l]; mine = [l[1] for l in lines if any(l[1].endswith(f':{p}') for _, p in ports)]
        with socket.create_connection(('127.0.0.1', ports[0][1]), 5) as s: s.settimeout(3); s.sendall(b'AUTH wrong\nlist-sessions\n'); answer = b''.join(iter(lambda: read(s), b''))
        return bool(mine) and all(m.startswith('127.0.0.1:') for m in mine) and b'koi-' not in answer, f'{mine} {answer[:120]!r} files: {sorted(files)}'
    def read(s):
        try: return s.recv(4096)
        except OSError: return b''
    check('only on this computer, and a wrong key gets nothing', doors)
    def task():
        name = f'KoiProof{os.getpid()}'; out = top / 'task.log'; cmd = f"$a = New-ScheduledTaskAction -Execute '{sys.executable}' -Argument '\"{Path(__file__).resolve()}\" task \"{exe}\" \"{conf}\" \"{data}\" \"{out}\"'; $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -Priority 5; Register-ScheduledTask -TaskName {name} -Action $a -Settings $s | Out-Null; Start-ScheduledTask -TaskName {name}"; r = ps(cmd)
        try:
            born = until(lambda: len(heard(out)) > 1, 30); running = ps(f'(Get-ScheduledTask -TaskName {name}).State').stdout.strip(); ps(f'Stop-ScheduledTask -TaskName {name}'); time.sleep(3); p = [x for x in panes() if x[1] == 'koi-task']; return bool(born and p and alive(p[0][0])), f'started={bool(born)} state={running} left={p} {r.stderr[:400]}'
        finally: ps(f'Unregister-ScheduledTask -TaskName {name} -Confirm:$false')
    check('an agent outlives the startup task that began it', task)
    def killed(): out = top / 'killed.log'; p = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'task', str(exe), str(conf), str(data), str(out), 'koi-killed']); until(lambda: len(heard(out)) > 1, 20); subprocess.run(['taskkill', '/F', '/PID', str(p.pid)], capture_output=True); time.sleep(2); x = [x for x in panes() if x[1] == 'koi-killed']; return bool(x and alive(x[0][0])), str(x)
    check('an agent outlives a killed helper', killed)
    def end(): pid = next(x[0] for x in panes() if x[1] == 'koi-two'); mux('kill-session', '-t', 'koi-two'); return bool(until(lambda: not alive(pid), 8)) and mux('has-session', '-t', 'koi-one').returncode == 0
    check('closing one agent leaves the others', end)
    def claude():
        home = top / 'claude home'; home.mkdir(); r = subprocess.run(['powershell', '-NoProfile', '-Command', 'irm https://claude.ai/install.ps1 | iex'], capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=240, env=plain); c = Path.home() / '.local/bin/claude.exe'
        if not c.exists(): return False, r.stdout[-300:] + r.stderr[-300:]
        mux('new-session', '-d', '-s', 'koi-claude', '-x', '120', '-y', '40', '-c', str(work), '--', str(c)); s = until(lambda: (s := mux('capture-pane', '-p', '-t', 'koi-claude').stdout) and ('Welcome' in s or 'text style' in s or 'Claude Code' in s) and s, 40) or mux('capture-pane', '-p', '-t', 'koi-claude').stdout; return 'Claude' in s or 'text style' in s, '\n' + '\n'.join('     | ' + l for l in s.splitlines() if l.strip())[:1500]
    check('the official claude.exe shows its first screen', claude)
    mux('kill-server'); time.sleep(1); print('NOTE still running after kill-server:', panes()); print('ALL PASS' if not bad else f'{len(bad)} FAILED: ' + ', '.join(bad)); return len(bad) > 0


if __name__ == '__main__':
    match sys.argv[1:]:
        case ['stand-in', log, *args]: stand_in(log, *args)
        case ['task', exe, conf, data, log, *name]:
            subprocess.run([exe, '-f', conf, 'new-session', '-d', '-s', (name or ['koi-task'])[0], '-c', str(Path(log).parent), '--', sys.executable, str(Path(__file__).resolve()), 'stand-in', log], env={**os.environ, 'PSMUX_DATA_DIR': data, 'PSMUX_NO_WARM': '1'}); time.sleep(120)
        case _: sys.stdout.reconfigure(encoding='utf-8'); sys.exit(main())
