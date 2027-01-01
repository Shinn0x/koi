import os, plistlib, re, shutil, subprocess, sys, tempfile, time, unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest import mock
ROOT = Path(__file__).parent.parent; sys.path.insert(0, str(ROOT / 'helper'))
import koi, system
from tests.pace import SLOW

def uname(name, release): return mock.patch('os.uname', return_value=os.uname_result((name, 'pc', release, 'v1', 'x86_64')))
WSL2 = '6.6.87.2-microsoft-standard-WSL2'

class Base(unittest.TestCase):
    """A home folder, a state folder and stand-in commands of its own. The real services are never touched."""
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.at = Path(t.name).resolve(); self.home = self.at / 'my home'; self.state = self.at / 'state'; self.stubs = self.at / 'stubs'; self.calls = self.at / 'calls'
        for p in (self.home, self.stubs): p.mkdir()
        env = {k: v for k, v in os.environ.items() if k not in ('CLAUDE_CONFIG_DIR', 'XDG_CONFIG_HOME', 'SSH_CONNECTION', 'WSL_DISTRO_NAME', 'KOI_SERVICE')}
        self.env(clear=True, **{**env, 'HOME': str(self.home), 'KOI_STATE': str(self.state), 'PATH': f"{self.stubs}:{os.environ['PATH']}"})
        for name in ('systemctl', 'systemd-run', 'loginctl', 'launchctl', 'wsl.exe'): self.stub(name, 'exit 1')
    def env(self, clear=False, **more): p = mock.patch.dict(os.environ, more, clear=clear); p.start(); self.addCleanup(p.stop)
    def stub(self, name, code='exit 0'): p = self.stubs / name; p.write_text(f'#!/bin/sh\nD="{self.at}"\necho "{name} $*" >> "$D/calls"\n{code}\n'); p.chmod(0o755)
    def said(self): text = self.calls.read_text() if self.calls.exists() else ''; self.calls.unlink(missing_ok=True); return text.splitlines()

class Programs(Base):
    """The running programs of this very computer, whichever of the systems it is."""
    def test_who_is_behind_a_socket(self):
        import socket
        a = socket.socket(socket.AF_UNIX); at = tempfile.mkdtemp(dir='/tmp'); self.addCleanup(shutil.rmtree, at); a.bind(f'{at}/s'); a.listen(); c = socket.socket(socket.AF_UNIX); c.connect(f'{at}/s'); self.addCleanup(a.close); self.addCleanup(c.close)
        self.assertEqual(system.here().peer(c), os.getpid())
    def test_words_of_a_program(self):
        p = subprocess.Popen(['sleep', '61']); self.addCleanup(p.wait); self.addCleanup(p.kill); end = time.time() + 5 * SLOW
        while not system.here().words(p.pid) and time.time() < end: time.sleep(.01)  # a program that is only just starting has no words yet
        self.assertEqual(system.here().words(p.pid)[-2:], ['sleep', '61'])
    def test_children(self):
        p = subprocess.Popen(['sh', '-c', 'sleep 63 & sleep 63']); self.addCleanup(p.wait); self.addCleanup(p.kill); end = time.time() + 5 * SLOW
        while len(found := system.here().children(p.pid)) < 2 and time.time() < end: time.sleep(.02)
        for pid in found: self.addCleanup(os.kill, pid, 9)
        self.assertEqual(len(found), 2); self.assertEqual(system.System().children(p.pid), found)
    def test_gone(self):
        s = system.here(); p = subprocess.Popen(['sleep', '62']); self.assertFalse(s.gone(p.pid)); p.kill(); end = time.time() + 5 * SLOW
        while not s.gone(p.pid) and time.time() < end: time.sleep(.02)
        self.assertTrue(s.gone(p.pid), 'a stopped program nobody looked at yet counts as gone'); p.wait(); self.assertTrue(s.gone(p.pid)); self.assertEqual(s.words(p.pid), [])
    def test_the_file_bash_reads(self): self.assertEqual((system.Linux().bash_file, system.Mac().bash_file), ('~/.bashrc', '~/.bash_profile'))
    def test_no_other_file_knows_the_systems(self):
        for p in (ROOT / 'helper').glob('*.py'):
            if p.name != 'system.py': self.assertNotRegex(p.read_text(), r"sys\.platform|/proc/|systemctl|launchctl|os\.uname", p.name)

class Here(Base):
    def test_picks_the_system(self):
        for name, release, want, docker in (('Linux', '7.3.9-300.fc45.x86_64', 'linux', True), ('Linux', WSL2, 'wsl', False), ('Linux', '4.19.84-microsoft-standard', 'wsl', False), ('Darwin', '25.1.0', 'macos', False)):
            with uname(name, release): s = system.here()
            self.assertEqual((s.name, s.docker), (want, docker), release); self.assertIn('Movies' if want == 'macos' else 'Videos', s.places); self.assertNotIn('Videos' if want == 'macos' else 'Movies', s.places)
    def test_refuses_the_rest_and_says_what_to_do(self):
        self.env(WSL_DISTRO_NAME='Debian')
        with uname('Linux', '4.4.0-22621-Microsoft'), self.assertRaises(system.Unsupported) as e: system.here()
        self.assertIn('wsl --set-version Debian 2', str(e.exception))
        with uname('FreeBSD', '15.0'), self.assertRaises(system.Unsupported) as e: system.here()
        self.assertIn('FreeBSD', str(e.exception))
    def test_koi_says_it_in_one_line(self):
        code = "import os, runpy, sys; os.uname = lambda: os.uname_result(('FreeBSD', 'pc', '15', 'v', 'x')); sys.argv = ['koi', 'ls']; runpy.run_path(os.environ['PROGRAM'], run_name='__main__')"
        r = subprocess.run([sys.executable, '-c', code], capture_output=True, text=True, env={**os.environ, 'PYTHONPATH': str(ROOT / 'helper'), 'PROGRAM': str(ROOT / 'helper/koi.py')}); self.assertEqual(r.returncode, 1); self.assertIn('FreeBSD', r.stderr); self.assertNotIn('Traceback', r.stderr)
    def test_titles_for_people(self):
        self.stub('sw_vers', 'echo 26.1'); self.assertEqual(system.Mac().title, 'macOS 26.1')
        with mock.patch('platform.freedesktop_os_release', return_value={'NAME': 'Ubuntu', 'VERSION_ID': '24.04'}): self.assertEqual((system.Linux().title, system.Wsl().title), ('Ubuntu 24.04', 'Ubuntu 24.04 in WSL 2'))
        with mock.patch('platform.freedesktop_os_release', side_effect=OSError): self.assertEqual(system.Linux().title, 'Linux')
    def test_the_stand_in_for_git_on_a_mac_is_not_git(self):
        for there, code, want in (('/usr/bin/git', 2, None), ('/usr/bin/git', 0, '/usr/bin/git'), ('/opt/homebrew/bin/git', 2, '/opt/homebrew/bin/git'), (None, 2, None)):
            with mock.patch('shutil.which', return_value=there), mock.patch('system.run', return_value=subprocess.CompletedProcess((), code, '', '')): self.assertEqual(system.Mac().git(), want)
    def test_only_the_platform_layer_names_system_commands(self):
        for p in (ROOT / 'helper').glob('*.py'):
            if p.name != 'system.py': self.assertEqual(re.findall(r'systemctl|systemd-run|loginctl|launchctl|wsl\.exe', p.read_text()), [], p.name)

class Shows(Base):
    """Alerts of the computer, with stand-ins that write down what they get."""
    NAME = '"; touch /tmp/koi-was-here; $(id) <b>x</b> \\" & do shell script "id"'
    def record(self, name, code='exit 0'): self.stub(name, f'n=$(ls "$D" | grep -c "^got-"); printf "%s\\0" "$@" > "$D/got-$n"\n{code}')
    def got(self): return [f.read_text().split('\0')[:-1] for f in sorted(self.at.glob('got-*'))]
    def until(self, what): end = time.time() + 5 * SLOW; [time.sleep(.02) for _ in iter(lambda: not what() and time.time() < end, False)]; self.assertTrue(what())
    def without(self): self.env(PATH=str(self.stubs))

    def test_linux(self):
        self.record('notify-send'); s = system.Linux(); self.assertTrue(s.can_notify()); self.assertTrue(s.notify(self.NAME, 'Open it in Koi')); g, = self.got(); self.assertEqual(g[-3:], ['--', self.NAME, 'Open it in Koi']); self.assertIn('--app-name=Koi', g); self.assertIn('--hint=boolean:suppress-sound:true', g)
        s.notify('-x', 'y', sound=True); self.assertEqual(self.got()[1][-3:], ['--', '-x', 'y']); self.assertFalse(any('suppress' in w for w in self.got()[1]))
    def test_a_click_opens_koi_at_the_agent(self):
        self.record('notify-send', 'sleep 1.3; echo default'); self.stub('xdg-open'); began = time.time(); self.assertTrue(system.Linux().notify('a', 'b', 'http://localhost:4747/#agent=koi-1')); self.assertLess(time.time() - began, 1.25); self.until(lambda: self.calls.exists() and 'xdg-open http://localhost:4747/#agent=koi-1' in self.calls.read_text()); self.assertEqual(len(self.got()), 1)
    def test_a_name_is_never_markup(self): self.record('notify-send'); self.assertTrue(system.Linux().notify('a <b>', '<a href="x">R&D</a> sleeps')); self.assertEqual(self.got()[0][-2:], ['a <b>', '&lt;a href="x"&gt;R&amp;D&lt;/a&gt; sleeps'])
    def test_closing_it_opens_nothing(self): self.record('notify-send'); self.stub('xdg-open'); self.assertTrue(system.Linux().notify('a', 'b', 'http://x')); time.sleep(.2); self.assertNotIn('xdg-open', self.calls.read_text())
    def test_an_older_notify_send(self): self.record('notify-send', 'case "$1" in --action*) exit 1;; esac'); self.assertTrue(system.Linux().notify('a', 'b', 'http://x')); self.assertEqual(len(self.got()), 2)
    def test_nobody_shows_alerts_here(self): self.record('notify-send', 'exit 1'); self.assertFalse(system.Linux().notify('a', 'b', 'http://x')); self.assertFalse(system.Linux().notify('a', 'b'))
    def test_no_program_for_it(self):
        self.without()
        for s in (system.Linux(), system.Mac(), system.System()): self.assertFalse(s.can_notify()); self.assertFalse(s.notify('a', 'b', 'http://x'))
        self.assertIn('libnotify', system.Linux().alert_fix)
    def test_mac(self):
        self.record('osascript'); s = system.Mac(); self.assertTrue(s.can_notify()); self.assertTrue(s.notify(self.NAME, 'Open it in Koi', 'http://x')); self.assertTrue(s.notify('-e', 'y', sound=True)); a, b = self.got(); self.assertEqual(a[-3:], ['--', self.NAME, 'Open it in Koi']); self.assertEqual(a[:-3], ['-e', 'on run argv', '-e', 'display notification (item 2 of argv) with title (item 1 of argv)', '-e', 'end run']); self.assertIn('sound name', ' '.join(b)); self.assertEqual(b[-2:], ['-e', 'y'])
        self.record('osascript', 'exit 1'); self.assertFalse(s.notify('a', 'b'))

class LinuxService(Base):
    UNIT = '''[Unit]
Description=Koi helper for Claude Code agents

[Service]
ExecStart="/a \\"b\\" 5%%/koi" helper
Environment="PATH=/x\\\\y:/bin"
Environment="CLAUDE_CONFIG_DIR=/c d"
KillMode=process
Restart=on-failure
RestartSec=2

[Install]
WantedBy=default.target
'''
    def test_unit_file_is_the_one_koi_always_had(self):
        self.stub('systemctl'); s = system.Linux(); self.assertTrue(s.service_install(Path('/a "b" 5%/koi'), {'PATH': '/x\\y:/bin', 'CLAUDE_CONFIG_DIR': '/c d', 'MY_TOKEN': 'x'}))
        self.assertEqual(s.service_file, self.home / '.config/systemd/user/koi.service'); self.assertEqual(s.service_file.read_text(), self.UNIT); self.assertEqual(self.said(), [f'systemctl --user {x}' for x in ('daemon-reload', 'enable koi', 'restart koi')])
    def test_other_names_and_places(self): self.env(KOI_SERVICE='koi-test-1', XDG_CONFIG_HOME=str(self.at / 'cfg')); s = system.Linux(); self.assertEqual(s.service_file, self.at / 'cfg/systemd/user/koi-test-1.service'); s.service_start(); self.assertEqual(self.said(), ['systemctl --user start koi-test-1'])
    def test_without_user_services(self):
        s = system.Linux(); self.assertFalse(s.service_install(Path('/k'), {'PATH': '/bin'})); self.assertTrue(s.service_file.exists()); self.assertEqual((s.service_start(), s.service_restart(), s.service_state()), (False, False, 'none')); s.service_stop()
        with mock.patch.dict(os.environ, PATH=str(self.at / 'empty')): self.assertEqual((s.service_start(), s.service_state()), (False, 'none')); s.service_remove()
        self.assertFalse(s.service_file.exists())
    def test_state(self):
        for load, active, want in (('loaded', 'active', 'running'), ('loaded', 'inactive', 'stopped'), ('loaded', 'failed', 'stopped'), ('loaded', 'activating', 'stopped'), ('not-found', 'inactive', 'none')): self.stub('systemctl', f'echo ActiveState={active}; echo LoadState={load}'); self.assertEqual(system.Linux().service_state(), want, active)
    def test_remove(self): self.stub('systemctl'); s = system.Linux(); s.service_install(Path('/k'), {'PATH': '/bin'}); self.said(); s.service_remove(); self.assertFalse(s.service_file.exists()); self.assertEqual(self.said(), ['systemctl --user disable --now koi', 'systemctl --user daemon-reload'])
    def test_scope(self):
        no, yes = (lambda *a: subprocess.CompletedProcess(a, 1)), (lambda *a: subprocess.CompletedProcess(a, 0)); s = system.Linux(); self.assertEqual(s.scope(no), ()); self.stub('systemd-run'); self.assertEqual(s.scope(no), ('systemd-run', '--user', '--scope', '--quiet', '--collect')); self.assertEqual(s.scope(yes), ()); self.assertEqual(system.Mac().scope(no), ())
    def test_servers_are_told_about_logging_out(self):
        s = system.Linux(); self.stub('loginctl', 'echo no'); self.assertEqual(s.notes(), []); self.env(SSH_CONNECTION='1 2 3 4'); (kind, text, fix), = s.notes(); self.assertEqual(kind, 'note'); self.assertIn('log out', text); self.assertIn('loginctl enable-linger', fix)
        for code in ('echo yes', 'exit 1'): self.stub('loginctl', code); self.assertEqual(s.notes(), [])
    def test_nothing_to_hold(self):
        for s in (system.Linux(), system.Mac()): self.assertTrue(s.hold()); s.release()
        self.assertEqual(self.said(), [])

class MacService(Base):
    """A stand-in launchctl that, like the real one, lets go of a service a moment after bootout returns."""
    def setUp(self):
        super().setUp(); self.s = system.Mac(); self.me = f'gui/{os.getuid()}'
        self.stub('launchctl', '''case "$1 $2" in
  "print gui/"*/*) [ -e "$D/loaded" ] || exit 113; printf '%s = {\\n\\tactive count = 1\\n\\tstate = %s\\n}\\n' "$2" "$(cat "$D/loaded")" ;;
  print*) [ ! -e "$D/nogui" ] || exit 125 ;;
  bootstrap*) [ ! -e "$D/nogui" ] || exit 125; [ ! -e "$D/loaded" ] && [ ! -e "$D/disabled" ] || exit 5; echo running > "$D/loaded" ;;
  bootout*) [ -e "$D/loaded" ] || exit 3; (sleep .3; rm -f "$D/loaded") >/dev/null 2>&1 & ;;
  kickstart*) [ -e "$D/loaded" ] || exit 113; echo running > "$D/loaded" ;;
  enable*) rm -f "$D/disabled" ;;
esac''')
    def install(self, **env): return self.s.service_install(Path('/a & <b>/koi'), {'PATH': '/opt/claude bin:/bin', 'CLAUDE_CONFIG_DIR': '/c d', 'MY_TOKEN': 'x', **env})
    def did(self): return [l.split()[1] for l in self.said() if ' print ' not in l]

    def test_launchd_file(self):
        self.assertTrue(self.install()); f = self.s.service_file; self.assertEqual(f, self.home / 'Library/LaunchAgents/koi.helper.plist'); self.assertEqual(f.stat().st_mode & 0o777, 0o644); p = plistlib.loads(f.read_bytes())
        self.assertEqual((p['Label'], p['ProgramArguments'], p['RunAtLoad'], p['KeepAlive'], p['AbandonProcessGroup']), ('koi.helper', ['/a & <b>/koi', 'helper'], True, {'SuccessfulExit': False}, True)); self.assertEqual(p['EnvironmentVariables'], {'PATH': '/opt/claude bin:/bin', 'CLAUDE_CONFIG_DIR': '/c d'})
        self.assertEqual({p['StandardOutPath'], p['StandardErrorPath']}, {str(self.state / 'helper.log')}); self.assertTrue(self.state.is_dir())
        if shutil.which('plutil'): r = subprocess.run(['plutil', '-lint', str(f)], capture_output=True, text=True); self.assertEqual(r.returncode, 0, r.stdout)
    def test_its_own_state_folder_goes_along(self): self.install(KOI_STATE=str(self.at / 'other')); p = plistlib.loads(self.s.service_file.read_bytes()); self.assertEqual(p['EnvironmentVariables']['KOI_STATE'], str(self.at / 'other')); self.assertEqual(p['StandardOutPath'], str(self.at / 'other/helper.log'))
    def test_another_label(self): self.env(KOI_SERVICE='koi.test.1'); s = system.Mac(); self.assertEqual(s.service_file.name, 'koi.test.1.plist'); s.service_install(Path('/k'), {'PATH': '/bin'}); self.assertIn(f'launchctl bootstrap {self.me} {s.service_file}', self.said()); s.service_stop(); self.assertIn(f'launchctl bootout {self.me}/koi.test.1', self.said())
    def test_installing_again_waits_for_the_old_one_to_leave(self): self.assertTrue(self.install()); self.did(); self.assertTrue(self.install()); self.assertEqual(self.did(), ['bootout', 'bootstrap']); self.assertEqual(self.s.service_state(), 'running')
    def test_stop_start_restart_remove(self):
        self.assertEqual((self.s.service_state(), self.s.service_start()), ('none', False)); self.install(); self.did(); self.s.service_stop(); self.assertEqual((self.s.service_state(), self.did()), ('stopped', ['bootout'])); self.assertTrue(self.s.service_start()); self.assertEqual((self.s.service_state(), self.did()), ('running', ['bootstrap']))
        self.assertTrue(self.s.service_start()); self.assertEqual(self.did(), []); self.assertTrue(self.s.service_restart()); self.assertIn(f'launchctl kickstart -k {self.me}/koi.helper', self.said())
        (self.at / 'loaded').write_text('not running'); self.assertEqual(self.s.service_state(), 'stopped'); self.assertTrue(self.s.service_start()); self.assertEqual((self.s.service_state(), self.did()), ('running', ['kickstart'])); self.s.service_remove(); self.assertEqual((self.s.service_state(), self.s.service_file.exists()), ('none', False))
    def test_a_service_you_turned_off_comes_back(self): (self.at / 'disabled').touch(); self.assertTrue(self.install()); self.assertEqual(self.did(), ['bootstrap', 'enable', 'bootstrap'])
    def test_over_ssh_with_nobody_at_the_screen(self): (self.at / 'nogui').touch(); self.assertFalse(self.install()); self.assertTrue(self.s.service_file.exists()); self.assertEqual((self.s.service_start(), self.s.service_restart(), self.s.service_state()), (False, False, 'none')); self.assertNotIn('bootstrap', self.did())
    def test_folder_permissions_are_a_note(self): (kind, text, fix), = self.s.notes(); self.assertEqual(kind, 'note'); self.assertIn('Documents, Desktop and Downloads', text); self.assertIn('System Settings > Privacy & Security > Files and Folders', fix)

class MacFolders(Base):
    def setUp(self):
        super().setUp()
        with uname('Darwin', '25.1.0'): self.k = koi.Koi(self.home, self.state)
        for p in ('Library/Keychains', 'Movies', 'Videos', 'code/Library'): (self.home / p).mkdir(parents=True)
        (self.home / 'code/lib').symlink_to(self.home / 'Library')
    def test_hidden(self):
        mac, linux = system.Mac(), system.Linux()
        for parts in (('.ssh',), ('code', '.git'), ('Library',), ('library', 'x'), ('LIBRARY',), ('Lib\u200drary',), ('\u200d.ssh',)): self.assertTrue(mac.hidden(parts), parts)
        for parts in (('code',), ('code', 'Library'), ('Library2',)): self.assertFalse(mac.hidden(parts), parts)
        self.assertTrue(linux.hidden(('a', '.b'))); self.assertFalse(linux.hidden(('Library',)))
    def test_library_stays_closed(self):
        for at in ('~/Library', '~/library', '~/LIBRARY/Keychains', '~/Library/Keychains', '~/Library/new', '~/code/lib', '~/code/lib/Keychains', '~/code/lib/new', str(self.home / 'Library')):
            r = self.k.look(at, files=True); self.assertEqual((r['state'], r['folders'], r['target']), ('blocked', [], None), at); self.assertNotIn('files', r)
            with self.assertRaises(koi.Refused) as e: self.k.start(at, '', None, True)
            self.assertEqual(e.exception.status, 403)
        for at, name in (('~', 'Library'), ('~', 'library'), ('~/code', 'lib')): self.assertIsNone(self.k.look(at, name, True)['target'], name)
        self.assertEqual([f['name'] for f in self.k.look('~')['folders']], ['code', 'Movies', 'Videos']); self.assertEqual([f['name'] for f in self.k.look('~/code')['folders']], ['Library']); self.assertFalse((self.home / 'Library/new').exists())
    def test_a_folder_you_allowed_still_works(self): self.k.allow(self.home / 'Library/Keychains'); self.assertEqual(self.k.look('~/Library/Keychains')['target'], {'label': '~/Library/Keychains', 'exists': True}); self.assertEqual(self.k.look('~/Library')['state'], 'blocked')
    def test_places(self): self.assertEqual([p['name'] for p in self.k.places()], ['Home', 'Movies'])

class Wake(Base):
    """koi up without the service: the helper is started by itself."""
    def setUp(self): super().setUp(); self.k = koi.Koi(self.home, self.state); self.env(KOI_BIN=str(self.stubs / 'koi-bin')); self.stub('koi-bin')
    def test_uses_the_service(self): self.k.system = mock.Mock(); up = iter((False, False, True)); self.assertTrue(self.woken(up)); self.k.system.service_start.assert_called_once_with(); self.assertEqual(self.said(), [])
    def test_starts_the_helper_when_there_is_none(self):
        self.k.system = mock.Mock(service_start=lambda: False); self.assertTrue(self.woken(iter((False, False, False, False, True)))); end = time.time() + 5 * SLOW
        while not self.calls.exists() and time.time() < end: time.sleep(.02)
        self.assertEqual(self.said(), ['koi-bin helper'])
    def woken(self, answers):
        with mock.patch.object(koi, 'answering', lambda k: next(answers)): return koi.wake(self.k)

@unittest.skipUnless(os.path.exists('/proc/self/cmdline'), 'WSL is a Linux')
class WslHold(Base):
    """The stand-in wsl.exe runs the command it gets, like the real one. gone=True also leaves like the
    real one does on the Linux side when the terminal it was started from closes."""
    def setUp(self): super().setUp(); self.env(WSL_DISTRO_NAME='My Ubuntu'); self.s = system.Wsl(); self.wsl(); self.addCleanup(self.s.release)
    def wsl(self, gone=False): self.stub('wsl.exe', '[ "$1" != --version ] || exit 0; while [ "$1" != --exec ]; do shift; done; shift; ' + ('setsid "$@" >/dev/null 2>&1 &' if gone else 'exec "$@"'))
    def running(self): return self.s._waiting((self.state / 'wsl-hold').read_text().strip())
    def until(self, what):
        end = time.time() + 5 * SLOW
        while not (v := what()) and time.time() < end: time.sleep(.02)
        return v

    def test_one_process_and_never_a_second(self):
        for gone in (False, True):
            self.wsl(gone); self.assertTrue(self.s.hold()); first = self.running(); self.assertEqual(len(first), 1); self.assertTrue(self.s.hold()); self.assertTrue(system.Wsl().hold()); self.assertEqual(self.running(), first)
            call, = self.said(); self.assertRegex(call, r'^wsl\.exe --distribution My Ubuntu --user \S+ --exec sleep \d+$'); self.assertNotEqual(os.getsid(first[0]), os.getsid(0)); self.s.release(); self.assertTrue(self.until(lambda: not self.s._waiting(call.split()[-1])))
    def test_at_the_same_time(self):
        with ThreadPoolExecutor(6) as pool: self.assertEqual(list(pool.map(lambda _: system.Wsl().hold(), range(6))), [True] * 6)
        self.assertEqual(len(self.said()), 1)
    def test_release_ends_only_its_own(self):
        other = subprocess.Popen(['sleep', '2000000001']); self.addCleanup(other.wait); self.addCleanup(other.kill); self.s.release(); self.s.hold(); mine = (self.state / 'wsl-hold').read_text().strip(); self.s.release(); self.assertTrue(self.until(lambda: not self.s._waiting(mine))); self.assertIsNone(other.poll()); self.s.release()
    def test_after_windows_restarted_it_starts_again(self): self.state.mkdir(); (self.state / 'wsl-hold').write_text(str(os.getpid())); self.assertTrue(self.s.hold()); self.assertEqual(len(self.running()), 1)
    def test_when_windows_cant_be_reached(self):
        self.stub('wsl.exe', 'exit 1'); self.assertFalse(self.s.hold()); (self.stubs / 'wsl.exe').write_bytes(b'MZ\0\0'); self.assertFalse(self.s.hold())
        with mock.patch.object(system.Wsl, 'WSL', str(self.at / 'nothing')): (self.stubs / 'wsl.exe').unlink(); self.assertFalse(self.s.hold()); self.assertIn('last WSL window', ' '.join(n[1] for n in self.s.notes()))
        self.wsl(); del os.environ['WSL_DISTRO_NAME']; self.assertFalse(self.s.hold())
    def test_found_without_the_windows_path(self):
        far = self.at / 'far'; far.mkdir(); shutil.move(self.stubs / 'wsl.exe', far / 'wsl.exe')
        with mock.patch.object(system.Wsl, 'WSL', str(far / 'wsl.exe')): self.assertTrue(self.s.hold())
    def test_notes(self):
        with mock.patch.object(system.Wsl, 'BOOTED', self.at): self.assertEqual(self.s.notes(), [])
        with mock.patch.object(system.Wsl, 'BOOTED', self.at / 'no'): (kind, text, fix), = self.s.notes(); self.assertEqual(kind, 'note'); self.assertIn('systemd', text); self.assertIn('/etc/wsl.conf', fix)

if __name__ == '__main__': unittest.main()
