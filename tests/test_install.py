import fcntl, fnmatch, json, os, re, shlex, shutil, signal, subprocess, sys, threading, time, unittest
from tests.computer import Computer, OLD_KOI, ROOT, SERVICES, packed

TMUX = 'tmux/tmux-builds/releases/download/v3.8a/tmux-3.8a-{}.tar.gz'
PYTHON = 'astral-sh/python-build-standalone/releases/download/20261215/cpython-3.14.11+20261215-{}-install_only_stripped.tar.gz'
SUMS = {'linux-x86_64': '246a351ab97115f5ed73b76e34cf483e7fdfbee36ba0b1d2ccac6b3210b59c20', 'linux-arm64': '8ded7724c932105d36caa6a3ba841f9dd4f31ae825c4c5e1edce8fd9a30ecca2', 'macos-x86_64': 'd672f75b75151c27554ba0bd2ed18077db3d4117546381ec38ae5e669b2a2aba', 'macos-arm64': '548ea629c0439c44d8fdae413af509aa26e1ede9fc579fd9bdd731ef7d918aa9',
        'x86_64-unknown-linux-gnu': 'af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19', 'aarch64-unknown-linux-gnu': '0d5e1d3b73331d78d11d2d8653f20fb6efb1ac2fac62845cd7fdd87dc2da2758', 'x86_64-apple-darwin': '9e108fdb39f20ebcd1e618c3ece8d34e9b98731429e5f81729c867e94604b191', 'aarch64-apple-darwin': '31560ea435133f1f81691492e56a84471e618ce242a835eb87e24c79c57c993c'}
BASH_FILE = '~/.bash_profile' if sys.platform == 'darwin' else '~/.bashrc'  # a Mac's Terminal reads only the first
OWN_PYTHON = {'python/bin/python3': f'#!/bin/sh\nexec "{sys.executable}" "$@"\n'}
OWN_TMUX = {'tmux': '#!/bin/sh\necho "tmux 3.8a, Koi’s own"\n'}


class Install(Computer):
    def on(self, system, machine): self.stub('uname', f'case "$1" in -s) echo {system};; -m) echo {machine};; *) echo {system};; esac')
    def nothing_changed(self, before, r, *words):
        self.assertNotEqual(r.returncode, 0, r.stdout)
        for w in words: self.assertIn(w, r.stderr)
        self.assertEqual(self.tree(), before)

    # ---- two at once, and stopped halfway
    def test_two_installs_at_once(self):
        """The second one stops before it downloads anything, and its cleaning up doesn't touch the first one's work."""
        self.serve(); self.on('Linux', 'x86_64'); self.without('tmux'); self.offer(TMUX.format('linux-x86_64'), packed(OWN_TMUX), SUMS['linux-x86_64']); real = shutil.which('curl'); self.stub('curl', f'sleep 1.5; exec "{real}" "$@"'); script = self.installer()
        a = subprocess.Popen(['sh'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=self.env, cwd=self.top); a.stdin.write(script); a.stdin.close(); self.until(lambda: self.calls('curl')); b = self.install(script); a.wait(30); said = a.stdout.read(), a.stderr.read(); a.stdout.close(); a.stderr.close()
        self.assertEqual(b.returncode, 1); self.assertIn('already being installed', b.stderr); self.assertEqual(a.returncode, 0, said); self.assertIn('Koi is installed', said[0]); self.assertEqual(self.calls('curl').count('\n'), 1); self.assertTrue((self.share / 'tools/tmux-3.8a/tmux').exists()); self.assertTrue(self.state.is_dir()); self.assertEqual([p.name for p in self.share.iterdir() if p.name.startswith('.')], [])
    def test_an_install_that_was_killed_does_not_block_the_next(self):
        gone = subprocess.Popen(['true']); gone.wait()
        for text in (str(gone.pid), str(os.getpid()), ''):
            with self.subTest(pid=text): (self.share / '.lock').mkdir(parents=True, exist_ok=True); (self.share / '.lock/pid').write_text(text); self.fine(self.install()); self.assertFalse((self.share / '.lock').exists())
    def test_stopping_a_first_install_leaves_no_service(self):
        self.services(); self.env['KOI_WAIT'] = '20'; p = self.src / 'helper/koi.py'; p.write_text(p.read_text().replace('def main(args):\n', "def main(args):\n    if args == ['helper']: time.sleep(60)\n", 1)); files = lambda: {k: v for k, v in self.tree().items() if v is not None}; before = files(); script = self.top / 'i.sh'; script.write_text(self.installer())
        for how in (signal.SIGINT, signal.SIGHUP):
            with self.subTest(how=how):
                a = subprocess.Popen(['sh', str(script)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, cwd=self.top, start_new_session=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL)); self.until(lambda: (self.notes / 'pid').exists()); time.sleep(.4); os.killpg(a.pid, how); self.assertNotEqual(a.wait(20), 0)
                self.assertEqual(files(), before); self.assertFalse((self.notes / 'pid').exists()); self.assertIn('disable', self.calls('systemctl')) if sys.platform != 'darwin' else None
    def test_nohup_goes_on_without_its_terminal(self):
        script = self.top / 'i.sh'; script.write_text(self.installer()); self.serve(); self.services(); self.stub('systemctl', '[ "$2" != daemon-reload ] || sleep 1\n' + SERVICES); self.stub('launchctl', '[ "$1" != print ] || sleep .5\n' + SERVICES)
        a = subprocess.Popen(['sh', str(script)], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=self.env, cwd=self.top, start_new_session=True, preexec_fn=lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)); self.until(self.koi.exists); os.killpg(a.pid, signal.SIGHUP); self.assertEqual(a.wait(20), 0); self.assertTrue(self.koi.exists())
    def test_a_service_of_another_program_is_left_alone(self):
        self.service.parent.mkdir(parents=True); self.service.write_text('[Unit]\nDescription=Koi pond pump\n'); before = self.tree(); self.nothing_changed(before, self.install(), str(self.service), 'another program')

    # ---- a normal install
    def test_installs_into_a_home_with_a_space(self):
        r = self.fine(self.install()); name = os.readlink(self.current); self.assertEqual(self.versions(), [name]); self.assertTrue((self.current / 'web/index.html').exists()); self.assertFalse((self.current / 'pack.py').exists() and (self.current / 'install.sh').exists())
        self.assertEqual(self.fine(self.run_koi('version')).stdout.strip(), name.split('-')[0]); self.assertEqual((self.share / 'source').read_text().split()[0], 'release')
        unit = self.service.read_text(); self.assertIn(str(self.koi), unit); self.assertIn(str(self.programs), unit); self.assertIn(str(self.state), unit); self.assertNotIn('CLAUDE_CONFIG_DIR', unit); self.assertIn('koi up', r.stdout); self.assertIn(BASH_FILE, r.stdout); self.assertEqual([p.name for p in self.share.iterdir() if p.name.startswith('.')], [])

    def test_every_shell(self):
        shells = [s for s in (['dash'], ['bash', '--posix'], ['busybox', 'sh'], *(x.split() for x in os.environ.get('KOI_SHELLS', '').split(':') if x)) if shutil.which(s[0])]; script = self.installer()
        for s in shells:
            with self.subTest(shell=s): self.fine(self.install(script, s)); self.assertTrue(self.koi.exists()); shutil.rmtree(self.home); self.home.mkdir()

    def test_claude_settings_folder_reaches_the_service(self): self.fine(self.install(CLAUDE_CONFIG_DIR='/some where')); self.assertIn('/some where', self.service.read_text())

    def test_the_command_tells_koi_where_everything_is(self):
        self.stub('tmux'); self.fine(self.install(self.installer('--image', 'someone/their-koi'))); real = self.current.resolve(); (real / 'koi.py').write_text('import json, os, sys; print(json.dumps([sys.argv[1:], {k: v for k, v in os.environ.items() if k.startswith("KOI_") or k == "PATH"}, os.getcwd()]))')
        args, env, at = json.loads(self.run_koi('a b', "c'd", '').stdout); self.assertEqual(args, ['a b', "c'd", '']); self.assertEqual((env['KOI_BIN'], env['KOI_WEB'], env['KOI_IMAGE'], env['PATH'], at), (str(self.koi), str(real / 'web'), 'someone/their-koi', str(self.programs), str(self.top)))

    def test_a_call_that_began_with_the_old_koi_still_works(self):
        """Linux had already picked Python for the old file when the new one took its place."""
        self.fine(self.install()); r = subprocess.run([sys.executable, str(self.koi), 'version'], capture_output=True, text=True, env=self.env); self.assertEqual((r.returncode, r.stderr), (0, '')); self.assertRegex(r.stdout, r'^[0-9.]+$')

    def test_no_user_services(self): r = self.fine(self.install()); self.assertIn('koi up will start the helper', r.stdout); self.assertFalse((self.state / 'run/koi.sock').exists())
    def test_with_services_the_helper_answers(self): self.services(); r = self.fine(self.install()); self.assertNotIn('koi up will start', r.stdout); self.assertTrue((self.state / 'run/koi.sock').exists())

    def test_path_hint_fits_the_shell(self):
        for shell, line in {'/bin/zsh': '~/.zshrc', '/usr/bin/fish': 'fish_add_path', '/bin/bash': BASH_FILE}.items(): self.assertIn(line, self.install(SHELL=shell).stdout)
        self.assertNotIn('Add it to your path', self.install(PATH=f'{self.programs}:{self.koi.parent}').stdout)

    def test_a_damaged_koi_is_repaired(self):
        script = self.installer(); self.fine(self.install(script)); (self.current / 'koi.py').write_text('broken'); self.fine(self.install(script)); self.assertEqual(self.fine(self.run_koi('version')).returncode, 0); self.assertEqual(len(self.versions()), 1)

    def test_a_slip_after_the_install_does_not_undo_its_tools(self):
        p = self.src / 'helper/system.py'; p.write_text(p.read_text().replace('def notes(self):', 'def notes(self): raise KeyError(1)\n    def unused(self):')); self.without('tmux'); self.on('Linux', 'x86_64'); self.offer(TMUX.format('linux-x86_64'), packed(OWN_TMUX), SUMS['linux-x86_64']); self.serve(); r = self.fine(self.install()); self.assertIn('koi up', r.stdout); self.assertTrue((self.share / 'tools/tmux-3.8a/tmux').exists())

    def test_two_updates_at_once(self):
        script = self.installer(); self.fine(self.install(script)); at = os.open(self.share, os.O_RDONLY); self.addCleanup(os.close, at); fcntl.flock(at, fcntl.LOCK_EX); before = self.tree(); self.nothing_changed(before, self.install(script), 'another window')

    # ---- the old one-file Koi, and other programs
    def test_the_old_koi_is_replaced_while_an_agent_can_still_ask(self):
        self.koi.parent.mkdir(parents=True); self.koi.write_text(OLD_KOI); self.koi.chmod(0o755)
        helper = subprocess.Popen([str(self.koi), 'helper'], env={**self.env, 'KOI_BIN': str(self.koi)}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); self.addCleanup(lambda: (helper.kill(), helper.wait())); sock = self.state / 'run/koi.sock'; self.until(sock.exists); script = self.installer(); bad = []; over = threading.Event(); asked = [0]
        def keep_asking():
            while not over.is_set():
                r = subprocess.run([str(self.koi), 'hook'], input='{"tool_name": "ExitPlanMode"}', capture_output=True, text=True, env=self.env); asked[0] += 1
                if (r.returncode, r.stdout, r.stderr) != (0, '', ''): bad.append(r)
        threads = [threading.Thread(target=keep_asking) for _ in range(3)]; [t.start() for t in threads]
        try: self.fine(self.install(script)); self.assertEqual(helper.wait(5), 0, "it stopped when it was asked"); self.fine(self.install(script))
        finally: time.sleep(.3); over.set(); [t.join() for t in threads]
        self.assertEqual(bad, []); self.assertGreater(asked[0], 3); self.assertIn('# Koi: start Claude Code agents', self.koi.read_text())
        # a real question reaches the new helper through the same path, and waits for the page
        q = subprocess.Popen([str(self.koi), 'hook'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=self.env); q.stdin.write(b'{"session_id": "s", "tool_name": "Bash", "tool_input": {"command": "ls"}}'); q.stdin.close(); time.sleep(.6); self.assertIsNone(q.poll()); q.kill(); q.wait(); q.stdout.close()

    def test_another_program_called_koi_is_left_alone(self):
        self.koi.parent.mkdir(parents=True); self.koi.write_text('#!/bin/sh\necho mine\n'); before = self.tree(); self.nothing_changed(before, self.install(), 'another program')
        self.koi.unlink(); self.koi.symlink_to('/nowhere/koi'); before = self.tree(); self.nothing_changed(before, self.install(), 'another program')
        self.koi.unlink(); self.koi.mkdir(); before = self.tree(); self.nothing_changed(before, self.install(), 'another program')

    # ---- refusals
    def test_not_with_sudo_or_as_root(self): self.nothing_changed({}, self.install(SUDO_USER='someone'), 'without sudo'); self.stub('id', 'echo 0'); self.nothing_changed({}, self.install(), 'without sudo')
    def test_other_systems(self): self.on('FreeBSD', 'amd64'); self.nothing_changed({}, self.install(), 'WSL 2')
    def test_a_system_koi_cannot_use_yet(self): self.old_system(); self.env.pop('KOI_STATE'); r = self.install(); self.env['KOI_STATE'] = str(self.home / '.local/state/koi'); self.nothing_changed({}, r, 'WSL 1')
    def test_missing_claude_code_is_named(self): self.without('claude'); self.nothing_changed({}, self.install(), 'curl -fsSL https://claude.ai/install.sh | bash')
    def test_claude_code_that_is_not_on_the_path_yet(self):
        self.without('claude'); p = self.home / '.local/bin/claude'; p.parent.mkdir(parents=True); p.write_text('#!/bin/sh\n'); p.chmod(0o755); r = self.fine(self.install()); self.assertIn(f'{self.programs}:{p.parent}', self.service.read_text()); self.assertIn(BASH_FILE, r.stdout)
    def test_a_very_long_home(self):
        long = self.top / ('h' * 90); long.mkdir(); self.home = long; self.env.update(HOME=str(long), KOI_STATE=str(long / '.local/state/koi')); self.env.pop('KOI_STATE'); r = self.install(); self.env['KOI_STATE'] = str(long / '.local/state/koi'); self.nothing_changed({}, r, 'too long', 'KOI_STATE')

    # ---- what is missing is fetched
    def test_missing_tmux_is_fetched(self):
        self.without('tmux'); self.on('Linux', 'aarch64'); self.offer(TMUX.format('linux-arm64'), packed(OWN_TMUX), SUMS['linux-arm64']); self.serve(); r = self.fine(self.install()); own = self.share / 'tools/tmux-3.8a'
        self.assertIn('Getting tmux 3.8a (1 MB)', r.stdout); self.assertTrue((own / 'tmux').exists()); self.assertIn('koi/tools/tmux-3.8a', self.koi.read_text()); self.assertNotIn(str(own), self.service.read_text())
        self.env['PATH'] = f'{own}:{self.programs}'; self.env['KOI_FILES'] = 'http://127.0.0.1:1'; r = self.fine(self.install()); self.assertNotIn('Getting', r.stdout)  # koi update runs with it on the path: it is kept and not fetched again
        self.assertTrue((own / 'tmux').exists()); self.stub('tmux'); self.fine(self.install()); self.assertNotIn('koi/tools', self.koi.read_text())

    def test_missing_python_is_fetched(self):
        self.without('python3', *(['curl'] if shutil.which('wget') else [])); self.on('Linux', 'x86_64'); self.offer(PYTHON.format('x86_64-unknown-linux-gnu'), packed(OWN_PYTHON), SUMS['x86_64-unknown-linux-gnu']); self.serve(); r = self.fine(self.install()); own = self.share / 'tools/python-3.14.11/bin/python3'
        self.assertIn('Getting Python 3.14.11 (33 MB)', r.stdout); self.assertTrue(own.exists()); self.assertIn(shlex.quote(str(own)), self.koi.read_text()); self.fine(self.run_koi('version'))

    def test_a_python_that_is_too_old_is_not_used(self):
        self.stub('python3', 'exit 1'); self.on('Linux', 'x86_64'); self.offer(PYTHON.format('x86_64-unknown-linux-gnu'), packed(OWN_PYTHON), SUMS['x86_64-unknown-linux-gnu']); self.serve(); self.fine(self.install()); self.assertTrue((self.share / 'tools/python-3.14.11/bin/python3').exists())

    def test_a_python_inside_a_project_is_not_remembered(self):
        venv = self.top / 'venv'; subprocess.run([sys.executable, '-m', 'venv', '--without-pip', str(venv)], check=True); self.fine(self.install(PATH=f'{venv}/bin:{self.programs}')); self.assertNotIn(f'{venv}/bin/python', self.koi.read_text().replace(str(venv) + '/bin:', '')); shutil.rmtree(venv); self.fine(self.run_koi('version'))

    @unittest.skipUnless(os.path.exists('/usr/bin/python3'), 'needs /usr/bin/python3')
    def test_a_clean_mac_never_sees_the_install_window(self):
        for machine, arch in (('arm64', 'aarch64'), ('x86_64', 'x86_64')):
            self.on('Darwin', machine); self.stub('xcode-select', 'exit 2'); self.without('python3'); (self.programs / 'python3').symlink_to('/usr/bin/python3'); self.offer(PYTHON.format(f'{arch}-apple-darwin'), packed(OWN_PYTHON), SUMS[f'{arch}-apple-darwin']); self.serve()
            r = self.install(shell=('sh', '-x'), PATH=f'{self.programs}:/usr/bin'); self.assertEqual(r.returncode, 0, r.stderr[-2000:]); ran = [l for l in r.stderr.splitlines() if re.match(r"\++ (\S+=\S* )*'?(/usr/bin|" + re.escape(str(self.programs)) + r")/python3", l)]; self.assertEqual(ran, []); self.assertIn(shlex.quote(str(self.share / 'tools/python-3.14.11/bin/python3')), self.koi.read_text()); shutil.rmtree(self.share)

    def test_a_mac_with_developer_tools_uses_its_python(self): self.on('Darwin', 'arm64'); self.stub('xcode-select'); self.fine(self.install()); self.assertFalse((self.share / 'tools').exists())

    def test_a_bad_download_changes_nothing(self):
        self.without('tmux', 'python3'); self.on('Linux', 'x86_64'); py = self.offer(PYTHON.format('x86_64-unknown-linux-gnu'), packed(OWN_PYTHON), SUMS['x86_64-unknown-linux-gnu']); tm = self.offer(TMUX.format('linux-x86_64'), packed(OWN_TMUX), SUMS['linux-x86_64']); self.serve(); script = self.installer(); good = {p: p.read_bytes() for p in (py, tm)}
        for p in (py, tm):
            for data in (good[p][:len(good[p]) // 2], good[p] + b'x', b''): p.write_bytes(data); self.nothing_changed({}, self.install(script), 'nothing was changed')
            p.unlink(); self.nothing_changed({}, self.install(script), 'nothing was changed'); p.write_bytes(good[p])
        self.fine(self.install(script)); before = self.tree(); shutil.rmtree(self.share / 'tools/tmux-3.8a'); before = self.tree(); tm.write_bytes(b'no'); self.nothing_changed(before, self.install(script), 'nothing was changed')

    def test_a_failure_after_the_downloads_changes_nothing(self):
        self.without('tmux', 'python3'); self.on('Linux', 'x86_64'); self.offer(PYTHON.format('x86_64-unknown-linux-gnu'), packed(OWN_PYTHON), SUMS['x86_64-unknown-linux-gnu']); self.offer(TMUX.format('linux-x86_64'), packed(OWN_TMUX), SUMS['linux-x86_64']); self.serve(); self.old_system(); self.env.pop('KOI_STATE'); r = self.install(); self.env['KOI_STATE'] = str(self.home / '.local/state/koi'); self.nothing_changed({}, r, 'WSL 1')

    def test_nothing_to_download_with(self): self.without('tmux', 'curl', 'wget'); self.on('Linux', 'x86_64'); r = self.install(); self.nothing_changed({}, r, 'curl or wget'); self.assertNotIn('Getting', r.stdout)
    def test_alpine_uses_its_own_python(self): self.on('Linux', 'x86_64'); self.stub('ldd', 'echo "musl libc (x86_64)" >&2; exit 1'); self.without('python3'); self.nothing_changed({}, self.install(), 'apk add python3')
    def test_a_machine_without_ready_made_programs(self): self.on('Linux', 'riscv64'); self.without('tmux'); self.nothing_changed({}, self.install(), 'riscv64', 'tmux')

    def test_half_a_script_does_nothing(self):
        script = self.installer(); size = len(script); starts = script.index('main() {')
        for cut in (100, starts + 50, starts + 2000, script.index('koi_files() {') + 40, size // 2, size - 400, size - 24, len(script.rstrip()) - 12):
            with self.subTest(cut=cut): self.install(script[:cut]); self.assertEqual(self.tree(), {}); self.assertEqual(self.calls('systemctl') + self.calls('launchctl'), '')

    # ---- the packer
    def test_packing_twice_gives_the_same_file(self): a = self.installer(); time.sleep(1.1); [os.utime(p) for p in self.src.rglob('*')]; self.assertEqual(a, self.installer()); self.assertLess(len(a), 400000)
    def test_the_page_must_be_built_first(self): shutil.rmtree(self.src / 'web/dist'); r = self.pack(); self.assertEqual((r.returncode, r.stdout), (1, '')); self.assertIn('node web/build.mjs', r.stderr)
    def test_says_when_the_image_comes_from_the_surroundings(self): r = self.pack(KOI_IMAGE='someone/their-koi'); self.assertEqual(r.returncode, 0); self.assertIn('updates will come from the Docker image someone/their-koi', r.stderr); self.assertEqual(self.pack('--image', 'someone/their-koi').stderr, '')
    def test_images(self):
        out = self.installer('--image', 'someone/their-koi:2'); self.assertIn("from='image someone/their-koi:2'", out); self.assertEqual(self.pack(KOI_IMAGE='someone/their-koi:2').stdout, out); r = self.pack(KOI_IMAGE="x'; rm"); self.assertNotEqual(r.returncode, 0); self.assertEqual(r.stdout, ''); self.assertNotEqual(self.pack('--what').returncode, 0)
        r = subprocess.run([sys.executable, str(self.src / 'helper/page.py'), 'install'], capture_output=True, text=True, env={**os.environ, 'KOI_IMAGE': 'someone/their-koi:2'}); self.assertEqual((r.returncode, r.stdout), (0, out))

class Image(unittest.TestCase):
    def test_docker_gets_every_file_the_page_is_built_from(self):
        lets = [l[1:] for l in (ROOT / '.dockerignore').read_text().splitlines() if l.startswith('!')]; build = (ROOT / 'web/build.mjs').read_text(); named = {f for f in re.findall(r"'([\w./-]+\.(?:css|html|svg|js))'", build) if not f.startswith(('dist/', 'extra/', 'node_modules/')) and f[0] != '.'} | {'build.mjs', 'package.json', 'package-lock.json'}
        self.assertIn('LICENSE', lets); self.assertIn('\nCOPY LICENSE /LICENSE\n', (ROOT / 'Dockerfile').read_text())  # build.mjs reads it one folder up
        self.assertIn('review.css', named); self.assertEqual([f for f in sorted(named) if not any(fnmatch.fnmatch(f'web/{f}', l) for l in lets)], [])

if __name__ == '__main__': unittest.main()
