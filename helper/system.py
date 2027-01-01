"""The platform layer: everything that differs between Linux, WSL 2 and macOS. Nothing else in Koi names a system's own commands."""
import html, os, platform, plistlib, pwd, re, secrets, shutil, socket, struct, subprocess, threading, time, unicodedata
from pathlib import Path


class Unsupported(Exception):
    """A system Koi can't run on, with a sentence for the user."""


def here():
    """The system this computer runs."""
    u = os.uname()
    if u.sysname == 'Darwin': return Mac()
    if u.sysname != 'Linux': raise Unsupported(f'Koi works on Linux, macOS and Windows with WSL 2, but not on {u.sysname}.')
    if u.release.endswith('-Microsoft'): raise Unsupported(f"Koi needs WSL 2, and this is WSL 1. In PowerShell, run: wsl --set-version {os.environ.get('WSL_DISTRO_NAME') or '<name>'} 2")  # WSL 2 writes a small m
    return Wsl() if 'microsoft' in u.release.lower() else Linux()


def state_folder(env=os.environ): return Path(env.get('KOI_STATE') or Path.home() / '.local/state/koi')


def run(*args, **more):
    """Runs a system command. One that is missing or hangs has simply failed."""
    try: return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors='replace', **{'timeout': 30, **more})
    except (OSError, subprocess.TimeoutExpired) as e: return subprocess.CompletedProcess(args, 127, '', str(e))


def service_env(env):
    """What the helper has to know. Nothing else is written down, because an environment can hold secrets."""
    return {k: env[k] for k in ('PATH', 'CLAUDE_CONFIG_DIR', 'KOI_STATE') if env.get(k)}


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True); new = path.with_name(path.name + '.new'); new.write_bytes(data); new.chmod(0o644); new.replace(path)


class System:
    name = title = ''; places = ('Documents', 'Music', 'Pictures', 'Videos', 'Downloads', 'Desktop', 'Projects'); docker = False; service_file = None; bash_file = '~/.bashrc'

    def service_mine(self):
        """Whether the service file is Koi's, or free to use. Another program can have one with the same name."""
        try: return self.wrote(self.service_file.read_bytes())
        except FileNotFoundError: return True
        except (OSError, ValueError): return False

    def scope(self, run): return ()
    def hidden(self, parts):
        """Whether a folder, given by its parts inside the home folder, is closed to the page."""
        return any(p.startswith('.') for p in parts)
    def hold(self): return True  # only WSL shuts itself down
    def release(self): pass
    def notes(self): return []
    def git(self): return shutil.which('git')

    # ---- alerts. A system that can't show any (Windows, until it has its own) keeps these answers
    alert_fix = None
    def can_notify(self): return False
    def notify(self, title, text, url=None, sound=False):
        """Shows an alert, and opens url when it is clicked, where that works. The words go in as data, never as part of a script. False when the system didn't take it."""
        return False

    # ---- running programs
    def words(self, pid):
        """The command a program was started with, in words. Empty when it is gone."""
        return run('ps', '-o', 'command=', '-p', str(pid)).stdout.split()
    def children(self, pid):
        """Every program that this one started, and what those started."""
        pairs = [tuple(map(int, l.split())) for l in run('ps', '-A', '-o', 'pid=,ppid=').stdout.splitlines()]; found = [pid]
        for one in found: found += [p for p, parent in pairs if parent == one]
        return found[1:]
    def left(self, pid): return run('ps', '-o', 'stat=', '-p', str(pid)).stdout.strip().startswith('Z')
    def began(self, pid): return ''  # when it started, as Claude Code writes it down. Empty: nobody knows
    def gone(self, pid):
        """A stopped program can stay on the list as a zombie until its parent looks. That counts as gone."""
        try: os.kill(pid, 0)
        except ProcessLookupError: return True
        except PermissionError: pass
        return self.left(pid)


class Linux(System):
    name, docker = 'linux', True

    def __init__(self): self.service = os.environ.get('KOI_SERVICE') or 'koi'; self.service_file = Path(os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config') / 'systemd/user' / f'{self.service}.service'

    @property
    def title(self):
        try: about = platform.freedesktop_os_release()
        except OSError: return 'Linux'
        return f"{about.get('NAME', 'Linux')} {about.get('VERSION_ID', '')}".strip()

    def scope(self, run):
        """Newer tmux closes its windows together with the service it was started from, so the first
        start gets a systemd scope of its own. Then agents outlive the helper and the terminal."""
        scope = ('systemd-run', '--user', '--scope', '--quiet', '--collect')
        if run('list-sessions').returncode == 0 or not shutil.which(scope[0]): return ()
        return scope if subprocess.run([*scope, 'true'], capture_output=True).returncode == 0 else ()

    def peer(self, sock): return struct.unpack('3i', sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))[0]  # the process at the other end
    def words(self, pid):
        try: return Path(f'/proc/{pid}/cmdline').read_bytes().decode(errors='replace').replace('\0', ' ').split()
        except OSError: return []
    def left(self, pid):
        try: return Path(f'/proc/{pid}/stat').read_text(errors='replace').rsplit(')', 1)[1].split()[0] == 'Z'
        except OSError: return True
    def began(self, pid):
        try: return Path(f'/proc/{pid}/stat').read_text(errors='replace').rsplit(')', 1)[1].split()[19]
        except (OSError, IndexError): return ''

    # ---- alerts
    alert_fix = 'Install the package libnotify, or libnotify-bin on Ubuntu and Debian'; following = 0
    def can_notify(self): return bool(shutil.which('notify-send'))

    def notify(self, title, text, url=None, sound=False):
        tool = shutil.which('notify-send'); words = ('--app-name=Koi', '--hint=string:sound-name:message-new-instant' if sound else '--hint=boolean:suppress-sound:true', '--', title, html.escape(text, quote=False))  # many desktops read the text as simple HTML
        if not tool: return False
        if url and self.following < 20:
            try: p = subprocess.Popen([tool, '--action=default=Open', *words], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
            except OSError: return False
            threading.Thread(target=self.follow, args=(p, url), daemon=True).start()  # with an action, notify-send stays until the alert is closed or clicked
            try:
                if p.wait(1) == 0: return True
            except subprocess.TimeoutExpired: return True
        return run(tool, *words, timeout=5).returncode == 0  # an older notify-send has no actions

    def follow(self, p, url):
        self.following += 1
        try:
            if p.communicate()[0].strip() == 'default': self.open_page(url)
        finally: self.following -= 1

    def open_page(self, url):
        """The helper may be older than your desktop session, so it asks systemd where the screen is."""
        shown = dict(l.split('=', 1) for l in self.ctl('show-environment').stdout.splitlines() if l.startswith(('DISPLAY=', 'WAYLAND_DISPLAY=', 'XAUTHORITY=', 'XDG_CURRENT_DESKTOP=')))
        run('xdg-open', url, env={**shown, **os.environ})

    def ctl(self, *args): return run('systemctl', '--user', *args)
    def does(self, *args): return self.ctl(*args).returncode == 0

    def service_install(self, command, env):
        quote = lambda text: re.sub(r'([\\"])', r'\\\1', str(text)).replace('%', '%%')  # in a unit file, % and \ and " have special meanings
        lines = ['[Unit]', 'Description=Koi helper for Claude Code agents', '', '[Service]', f'ExecStart="{quote(command)}" helper', *(f'Environment="{k}={quote(v)}"' for k, v in service_env(env).items()),
                 'KillMode=process', 'Restart=on-failure', 'RestartSec=2', '', '[Install]', 'WantedBy=default.target']  # only the helper restarts, the agents it started keep running
        write(self.service_file, os.fsencode('\n'.join(lines) + '\n')); return self.does('daemon-reload') and self.does('enable', self.service) and self.does('restart', self.service)

    def wrote(self, data): return b'Description=Koi helper for Claude Code agents\n' in data
    def service_start(self): return self.does('start', self.service)
    def service_restart(self): return self.does('restart', self.service)
    def service_stop(self): self.ctl('stop', self.service)
    def service_remove(self): self.ctl('disable', '--now', self.service); (self.service_file.parent / 'default.target.wants' / self.service_file.name).unlink(missing_ok=True); self.service_file.unlink(missing_ok=True); self.ctl('daemon-reload')

    def service_state(self):
        said = self.ctl('show', self.service, '--property=LoadState,ActiveState').stdout.split()
        return 'none' if 'LoadState=loaded' not in said else 'running' if 'ActiveState=active' in said else 'stopped'

    def notes(self):
        me = pwd.getpwuid(os.getuid()).pw_name
        if not os.environ.get('SSH_CONNECTION') or run('loginctl', 'show-user', me, '--property=Linger', '--value').stdout.strip() != 'no': return []
        return [('note', 'On a server, agents stop when you log out', f'sudo loginctl enable-linger {me}')]


class Wsl(Linux):
    name, docker = 'wsl', False; WSL = '/mnt/c/Windows/System32/wsl.exe'; BOOTED = Path('/run/systemd/system')  # that folder is there when systemd runs

    @property
    def title(self): return f'{super().title} in WSL 2'

    def windows(self): return shutil.which('wsl.exe') or self.WSL

    @staticmethod
    def _waiting(mark):
        """The Linux side of the held process, found by its own unusual number of seconds, so a reused process number can't be mistaken for it."""
        found = []
        for pid in filter(str.isdigit, os.listdir('/proc') if mark else ()):
            try: args = os.fsdecode(Path('/proc', pid, 'cmdline').read_bytes()).split('\0')[:-1]
            except OSError: continue
            if len(args) > 1 and args[-1] == mark and os.path.basename(args[-2]) == 'sleep' and not any(a.endswith('wsl.exe') for a in args): found.append(int(pid))
        return found

    def _record(self):
        """The mark of the process Koi holds. The open file is also the lock, so two calls can't both start one."""
        import fcntl
        state_folder().mkdir(parents=True, exist_ok=True, mode=0o700); f = open(state_folder() / 'wsl-hold', 'a+'); fcntl.flock(f, fcntl.LOCK_EX); f.seek(0); return f, f.read().strip()

    def hold(self):
        """WSL shuts Linux down soon after its last window closes, unless a wsl.exe is still open on the Windows side.
        The Linux half of wsl.exe leaves together with this terminal while the Windows half stays, so only
        what runs inside it says whether it is still there. It gets no terminal, so Windows shows no window."""
        distro = os.environ.get('WSL_DISTRO_NAME'); f, mark = self._record()
        with f:
            if self._waiting(mark): return True
            if not distro: return False
            mark = str(2_000_000_000 + secrets.randbelow(100_000_000)); f.truncate(0); f.write(mark); f.flush()  # about 63 years
            try: held = subprocess.Popen([self.windows(), '--distribution', distro, '--user', pwd.getpwuid(os.getuid()).pw_name, '--exec', 'sleep', mark], cwd='/', stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            except OSError: return False
            end = time.time() + 10
            while time.time() < end and not held.poll():
                if self._waiting(mark): return True
                time.sleep(.05)
            if held.poll() is None: held.terminate()
            return False

    def release(self):
        f, mark = self._record()
        with f:
            for pid in self._waiting(mark):
                try: os.kill(pid, 15)
                except ProcessLookupError: pass
            f.truncate(0)

    def notes(self):
        out = []
        if not self.BOOTED.is_dir(): out.append(('note', 'WSL runs without systemd, so the helper only starts with koi up', 'Add these two lines to /etc/wsl.conf, then run wsl --shutdown in PowerShell:\n[boot]\nsystemd=true'))
        if not os.environ.get('WSL_DISTRO_NAME') or run(self.windows(), '--version', timeout=10).returncode == 127: out.append(('note', 'Koi can’t keep WSL open from here, so agents stop soon after the last WSL window closes', 'Keep a WSL window open while agents work'))
        return out


class Mac(System):
    name, bash_file = 'macos', '~/.bash_profile'; places = tuple('Movies' if p == 'Videos' else p for p in System.places)

    def __init__(self): label = os.environ.get('KOI_SERVICE') or 'koi.helper'; self.label, self.domain = label, f'gui/{os.getuid()}'; self.target = f'{self.domain}/{label}'; self.service_file = Path.home() / 'Library/LaunchAgents' / f'{label}.plist'

    @property
    def title(self): return f"macOS {run('sw_vers', '-productVersion').stdout.strip() or platform.mac_ver()[0]}".strip()

    def hidden(self, parts):
        """~/Library holds keychains, cookies and mail. Mac disks ignore case, and older ones also characters that can't be seen."""
        parts = [''.join(c for c in p if unicodedata.category(c) != 'Cf') for p in parts]
        return super().hidden(parts) or bool(parts) and parts[0].casefold() == 'library'

    def git(self):
        """Without the developer tools, /usr/bin/git is a stand-in that opens a window and asks to install them."""
        path = shutil.which('git'); return path if path != '/usr/bin/git' or run('xcode-select', '-p').returncode == 0 else None

    def peer(self, sock): return struct.unpack('i', sock.getsockopt(0, 2, 4))[0]  # SOL_LOCAL and LOCAL_PEERPID, which Python has no names for

    # ---- alerts. A click on one can't be noticed from a script, so url isn't used
    alert_fix = 'osascript is part of macOS. Check that /usr/bin is on your PATH'
    def can_notify(self): return bool(shutil.which('osascript'))
    def notify(self, title, text, url=None, sound=False):
        return run('osascript', '-e', 'on run argv', '-e', 'display notification (item 2 of argv) with title (item 1 of argv)' + (' sound name "Ping"' if sound else ''), '-e', 'end run', '--', title, text, timeout=5).returncode == 0

    def ctl(self, *args): return run('launchctl', *args)
    def does(self, *args): return self.ctl(*args).returncode == 0
    def loaded(self): return self.does('print', self.target)

    def load(self):
        """Hands the file to launchd, which starts the helper. Over SSH with nobody at the screen there is no gui domain to put it in."""
        if not self.service_file.exists() or not self.does('print', self.domain): return False
        for _ in range(10):
            if self.does('bootstrap', self.domain, str(self.service_file)): return True
            self.ctl('enable', self.target); time.sleep(.3)  # it was turned off before, or launchd isn't done with the old one
        return False

    def unload(self):
        """bootout returns before the service is gone, and loading it again too early fails."""
        if not self.loaded(): return
        self.ctl('bootout', self.target); end = time.time() + 15
        while self.loaded() and time.time() < end: time.sleep(.1)

    def service_install(self, command, env):
        env = service_env(env); state = state_folder({**os.environ, **env}); state.mkdir(parents=True, exist_ok=True, mode=0o700); log = str(state / 'helper.log')
        write(self.service_file, plistlib.dumps({
            'Label': self.label, 'ProgramArguments': [str(command), 'helper'], 'EnvironmentVariables': env, 'StandardOutPath': log, 'StandardErrorPath': log,
            'RunAtLoad': True, 'KeepAlive': {'SuccessfulExit': False}, 'ThrottleInterval': 2,
            'AbandonProcessGroup': True,  # only the helper stops, the agents it started keep running
            'ProcessType': 'Interactive'}))  # otherwise macOS slows down the helper, and the agents it started
        self.unload(); return self.load()

    def wrote(self, data):
        try: args = plistlib.loads(data)['ProgramArguments']; return len(args) == 2 and args[0].endswith('koi') and args[1] == 'helper'
        except (KeyError, TypeError, AttributeError, plistlib.InvalidFileException): return False

    def service_start(self):
        if not self.loaded(): return self.load()
        return self.service_state() == 'running' or self.does('kickstart', self.target)

    def service_restart(self): return self.does('kickstart', '-k', self.target) if self.loaded() else self.load()
    def service_stop(self): self.unload()  # it comes back at the next login, or with service_start
    def service_remove(self): self.unload(); self.service_file.unlink(missing_ok=True)

    def service_state(self):
        seen = self.ctl('print', self.target)
        if seen.returncode == 0: return 'running' if re.search(r'^\s*state = running$', seen.stdout, re.M) else 'stopped'
        return 'stopped' if self.service_file.exists() and self.does('print', self.domain) else 'none'

    def notes(self): return [('note', 'macOS may block Documents, Desktop and Downloads', 'If an agent can’t open them, allow python3 and tmux in\nSystem Settings > Privacy & Security > Files and Folders')]
