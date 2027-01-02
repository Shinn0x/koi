"""koi doctor: looks at everything Koi needs, and says what is missing and how to fix it. It only looks. It changes nothing."""
import http.client, os, queue, re, shutil, subprocess, sys, threading, time
from pathlib import Path
import koi as program

PATIENCE = 10  # seconds for one program to answer
SOCKET_ROOM = 103  # macOS allows the fewest letters in a socket's path


def ask(*command):
    """The exit code and first line of a program. None when it doesn't answer in time."""
    try: r = subprocess.run(command, capture_output=True, text=True, errors='replace', stdin=subprocess.DEVNULL, timeout=PATIENCE)
    except (subprocess.TimeoutExpired, OSError): return None, ''
    return r.returncode, (r.stdout.strip().splitlines() or [''])[0]


def python(koi, system): yield 'ok', f'Python {sys.version_info[0]}.{sys.version_info[1]}', None


def tmux(koi, system):
    if not shutil.which('tmux'): return (yield 'missing', 'tmux isn’t installed. Agents run inside it', 'Install Koi again, it brings its own: koi update')
    code, said = ask('tmux', '-V'); yield ('ok', said, None) if code == 0 else ('missing', 'tmux is there but doesn’t start', 'See why with: tmux -V')


def claude(koi, system):
    if not shutil.which('claude'): return (yield 'missing', 'Claude Code isn’t installed', 'Run: curl -fsSL https://claude.ai/install.sh | bash')
    code, said = ask('claude', '--version'); version = re.match(r'[0-9][0-9.]*', said)
    if code != 0: return (yield 'missing', 'Claude Code is there but doesn’t answer', 'See why with: claude --version')
    name = f'Claude Code {version[0]}' if version else 'Claude Code'; code, _ = ask('claude', 'auth', 'status')  # what it prints holds your email, so only its exit code is used
    if code is None: yield 'note', f'{name} didn’t say whether you are signed in', 'Check with: claude auth status'
    else: yield ('ok', f'{name}, signed in', None) if code == 0 else ('missing', f'{name} is not signed in', 'Run: claude auth login')


def git(koi, system):
    if (found := getattr(system, 'git', lambda: shutil.which('git'))()):
        said = ask(found, '--version')[1]; v = re.search(r'(\d+)\.(\d+)', said)
        if v and (int(v[1]), int(v[2])) < (2, 38): yield 'note', f'{said.capitalize()} is too old for one thing: adding an agent’s work to your project needs Git 2.38 or newer', 'On Ubuntu: sudo add-apt-repository ppa:git-core/ppa, then sudo apt update, then sudo apt install git\nOn a Mac: brew install git'
        else: yield 'ok', said.capitalize() or 'Git', None
    else: yield 'note', 'Git isn’t installed. Copying a project, and reviewing and saving work, need it', 'On a Mac: xcode-select --install\nOn Linux: install git with your package manager'
    if not shutil.which('gh'): yield 'note', 'GitHub’s own program, gh, isn’t installed. Only the GitHub buttons need it', 'Get it from https://cli.github.com, then run: gh auth login'


def path(koi, system):
    command = Path(program.command())
    if command.name == 'koi' and shutil.which('koi') != str(command): yield 'note', f'The word koi alone doesn’t start this Koi, because {command.parent} isn’t first on your PATH', f'Use {command}, or add that folder to your PATH'


def room(koi, system):
    sock = koi.folder / 'run' / 'koi.sock'
    if len(os.fsencode(sock)) > SOCKET_ROOM: yield 'missing', f'Koi’s folder has too long a path: {koi.folder}', 'Choose a shorter one by setting KOI_STATE, then install again'


def helper(koi, system):
    if not program.answering(koi): return (yield 'missing', 'Koi’s helper isn’t running', 'Run: koi up')
    if system.service_state() == 'none': yield 'note', 'Koi’s helper is running, but doesn’t start by itself when you log in', 'After a restart, run: koi up'
    else: yield 'ok', 'Koi’s helper is running, and starts when you log in', None


def page(koi, system):
    saved, box = program.page_saved(koi.folder), program.Box(); docker = saved.get('mode') == 'docker' or not saved and box.ours; port = saved.get('port') or box.port() or 4747
    if docker and not box.d: return (yield 'missing', 'The page is set to run in Docker, but Docker isn’t installed', 'Run: koi up --no-docker')
    yield ('ok', 'Docker, for the page', None) if docker else ('not used', 'Docker', None)
    if not docker and not program.answering(koi): return  # the helper serves the page, and that is already on the list
    if not docker and not saved.get('on'): return (yield 'note', 'The page is closed', 'Open it with: koi up')
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=min(PATIENCE, 5))
    try: c.request('GET', '/', headers={'Host': f'localhost:{port}'}); r = c.getresponse(); mine = r.status == 401 and b'koi url' in r.read(20000)
    except (OSError, http.client.HTTPException): return (yield 'missing', f'The page doesn’t answer on port {port}', 'Run: koi up')
    finally: c.close()
    if mine and program.taken(port, '::1'): return (yield 'missing', f'Port {port} is also used by another program, and your browser may open that one', f'Run: KOI_PORT={port + 1 if port < 65535 else 4747} koi up')
    yield ('ok', f'The page answers at http://localhost:{port}', None) if mine else ('missing', f'Port {port} is used by another program', f'Run: KOI_PORT={port + 1 if port < 65535 else 4747} koi up')


def alert(koi, system): yield ('ok', 'This computer can show Koi’s alerts', None) if system.can_notify() else ('note', 'This computer can’t show Koi’s alerts itself. The page can still show them while it is open', system.alert_fix)


def notes(koi, system): yield from system.notes()


CHECKS = (('Python', python), ('tmux', tmux), ('Claude Code', claude), ('Git', git), ('the koi command', path), ('Koi’s folder', room), ('Koi’s helper', helper), ('the page', page), ('alerts', alert), ('this computer', notes))


def look(koi, system):
    """Runs all checks at once, so one that hangs or breaks can't hide the others."""
    done = queue.Queue(); found = {}
    def one(i, name, check):
        said = []
        try: said.extend(check(koi, system))
        except Exception as e: said.append(('note', f'Koi couldn’t check {name} ({type(e).__name__})', None))  # the error's own text could hold something private
        done.put((i, said))
    for i, (name, check) in enumerate(CHECKS): threading.Thread(target=one, args=(i, name, check), daemon=True).start()
    end = time.monotonic() + PATIENCE * 2 + 3
    while len(found) < len(CHECKS):
        try: i, said = done.get(timeout=max(0, end - time.monotonic())); found[i] = said
        except queue.Empty: break
    return [line for i, (name, _) in enumerate(CHECKS) for line in found.get(i, [('note', f'Koi couldn’t check {name}: no answer', None)])]


def run(koi, system):
    print(f'Koi {program.VERSION} on {system.title}\n'); lines = look(koi, system)
    for kind, text, fix in lines:
        print(f'{kind:<9}{text}')
        for part in (fix or '').splitlines(): print(f'{"":<9}{part}')
    bad = sum(kind == 'missing' for kind, *_ in lines); print('\nEverything Koi needs is here.' if not bad else f"\n{bad} thing{'s' if bad > 1 else ''} to fix."); return 1 if bad else 0
