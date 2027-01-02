import hashlib, json, os, pty, re, select, shutil, signal, subprocess, sys, time, unittest
from pathlib import Path
from unittest import mock
from tests.computer import Computer, ROOT, free
sys.path.insert(0, str(ROOT / 'helper'))
import setup, system

PUMP = '[Unit]\nDescription=Koi pond pump\n\n[Service]\nExecStart=/usr/bin/pump\n'
BROKEN = lambda text: text.replace('def main(args):\n', "def main(args):\n    if args == ['helper']: sys.exit(1)\n", 1)
DOCKER = 'case "$*" in "context inspect"*) echo unix:///x;; "pull "*|*" pull "*) [ ! -e "$N/offline" ];; *"run --rm"*) cat "$N/image";; "inspect "*|*" inspect "*) [ -e "$N/box" ] || exit 1; cat "$N/box";; "rm "*) rm -f "$N/box";; *) exit 1;; esac'


class Released(Computer):
    def setUp(self): super().setUp(); self.version('1.0.0'); self.serve()
    def release(self, number, change=None, bad_sum=False):
        """Puts a newer Koi on the local server, as a GitHub release would have it."""
        self.version(number, change); text = self.installer(); at = self.site / 'koi'; at.mkdir(exist_ok=True); (at / 'install.sh').write_text(text); (at / 'install.sh.sha256').write_text(f"{hashlib.sha256((b'x' if bad_sum else b'') + text.encode()).hexdigest()}  install.sh\n")
    def number(self): return self.fine(self.run_koi('version')).stdout.strip()
    def helper(self): return setup.helper(mock.Mock(folder=self.state, system=system.here()))
    def get(self, port):
        import http.client
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=3)
        try: c.request('GET', '/', headers={'Host': 'localhost:1', 'Cookie': f"koi_1={(self.state / 'run/key').read_text().strip()}"}); return c.getresponse().read().decode()
        except OSError: return None
        finally: c.close()


class Update(Released):
    def test_update_keeps_agents_key_port_and_page(self):
        self.services(); self.fine(self.install()); k, agent = self.agent(); port = free(); self.fine(self.run_koi('up', KOI_PORT=str(port))); key, page, old, folders = ((self.state / n).read_text() for n in ('run/key', 'page.json', 'hooks.json', 'folders')); was = self.helper(); self.assertTrue(was)
        (self.src / 'web/dist/index.html').write_text('<title>New</title>'); self.release('1.1.0'); self.env.pop('KOI_PORT'); r = self.fine(self.run_koi('update')); self.assertIn('Koi is updated to 1.1.0', r.stdout); self.assertEqual(self.number(), '1.1.0')
        self.assertEqual((key, page, old, folders), tuple((self.state / n).read_text() for n in ('run/key', 'page.json', 'hooks.json', 'folders'))); self.assertNotIn(self.helper(), (None, was)); self.assertIn('New', self.get(port)); self.assertEqual([a['id'] for a in k.agents()], [agent]); self.assertEqual(len(self.versions()), 2)
        self.release('1.2.0'); self.fine(self.run_koi('update')); self.assertEqual([v.split('-')[0] for v in self.versions()], ['1.1.0', '1.2.0'])  # one old version stays

    def test_without_services_the_running_helper_is_replaced(self):
        self.fine(self.install()); self.fine(self.run_koi('up', KOI_PORT=str(free()))); was = self.helper(); self.release('1.1.0'); self.fine(self.run_koi('update')); self.assertNotIn(self.helper(), (None, was)); self.assertRaises(ProcessLookupError, os.kill, was, 0)

    def test_nothing_newer(self):
        self.fine(self.install()); self.release('1.0.0'); before = self.tree(); r = self.fine(self.run_koi('update')); self.assertIn('already have the newest Koi, 1.0.0', r.stdout); self.assertEqual(self.tree(), before); self.release('0.9'); self.assertIn('already', self.fine(self.run_koi('update')).stdout); self.assertEqual(self.number(), '1.0.0')

    def test_update_brings_back_what_is_missing(self):
        from tests.test_install import OWN_TMUX, SUMS, TMUX, packed
        self.on_linux(); self.offer(TMUX.format('linux-x86_64'), packed(OWN_TMUX), SUMS['linux-x86_64']); self.release('1.0.0'); self.fine(self.install()); self.without('tmux'); r = self.run_koi('update'); self.assertIn('Getting tmux', r.stdout + r.stderr); self.assertEqual(r.returncode, 0, r.stderr); self.assertTrue((self.share / 'tools/tmux-3.8a/tmux').exists()); self.assertIn('already', self.fine(self.run_koi('update')).stdout)
    def on_linux(self): self.stub('uname', 'case "$1" in -m) echo x86_64;; *) echo Linux;; esac')

    def test_an_old_page_in_docker_is_named_with_the_way_to_renew_it(self):
        self.stub('docker', DOCKER); self.fine(self.install()); (self.notes / 'box').write_text('1\n'); self.release('1.1.0'); self.assertIn('docker pull shin31/koi', self.fine(self.run_koi('update')).stdout)

    def test_an_image_updates_from_the_same_image(self):
        self.stub('docker', DOCKER); self.fine(self.install(self.installer('--image', 'someone/their-koi'))); self.version('1.1.0'); (self.notes / 'image').write_text(self.installer('--image', 'someone/their-koi')); r = self.fine(self.run_koi('update')); self.assertIn('1.1.0', r.stdout); self.assertIn('pull -q someone/their-koi', self.calls('docker')); self.assertIn('run --rm someone/their-koi install', self.calls('docker')); self.assertEqual((self.share / 'source').read_text(), 'image someone/their-koi\n')
        (self.notes / 'offline').touch(); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertIn('Docker couldn’t get', r.stderr); self.without('docker'); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertIn('Docker isn’t installed', r.stderr)

    def test_a_koi_from_the_source_folder_cannot_update(self): r = subprocess.run([sys.executable, str(self.src / 'helper/koi.py'), 'update'], capture_output=True, text=True, env=self.env); self.assertEqual(r.returncode, 1); self.assertIn('Run the installer', r.stderr)
    def test_setup_is_only_for_the_installer(self): r = subprocess.run([sys.executable, str(self.src / 'helper/koi.py'), 'setup'], capture_output=True, text=True, env=self.env); self.assertEqual(r.returncode, 1); self.assertIn('koi update', r.stderr); self.assertFalse(self.koi.exists())


class GoBack(Released):
    def test_closing_the_terminal_during_an_update_goes_back(self):
        """A hang-up ends the whole group of programs at once, so nobody is left to clean up after the installer."""
        self.env.update(KOI_WAIT='20', CLAUDE_CONFIG_DIR=str(self.home / 'claude files')); self.services(); self.fine(self.install()); self.fine(self.run_koi('up', KOI_PORT=str(free()))); k, agent = self.agent(); old, unit = os.readlink(self.current), self.service.read_bytes(); self.release('1.1.0', BROKEN)
        p = subprocess.Popen([str(self.koi), 'update'], env=self.env, cwd=self.top, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True); self.until(lambda: os.readlink(self.current) != old); time.sleep(.6); os.killpg(p.pid, signal.SIGHUP); p.wait(10)
        self.until(lambda: os.readlink(self.current) == old and setup.answers(mock.Mock(folder=self.state)), 15); self.assertEqual((self.number(), self.service.read_bytes(), [a['id'] for a in k.agents()]), ('1.0.0', unit, [agent])); self.assertEqual(len(self.versions()), 1)

    def test_a_version_that_does_not_work_is_taken_back(self): self.taken_back()
    def test_a_version_that_does_not_work_as_a_service_is_taken_back(self): self.services(); self.taken_back()
    def taken_back(self):
        self.env['KOI_WAIT'] = '2'; self.fine(self.install()); self.fine(self.run_koi('up', KOI_PORT=str(free()))); k, agent = self.agent(); before = os.readlink(self.current), self.koi.read_bytes(), (self.share / 'source').read_text()
        self.release('1.1.0', BROKEN); r = self.run_koi('update'); self.assertEqual(r.returncode, 1, r.stdout); self.assertIn('went back to the old one. ', r.stderr); self.assertEqual((os.readlink(self.current), self.koi.read_bytes(), (self.share / 'source').read_text()), before); self.assertEqual(self.versions(), [before[0]]); self.assertEqual(self.number(), '1.0.0'); self.assertTrue(self.helper()); self.assertEqual([a['id'] for a in k.agents()], [agent])

    def test_a_helper_started_by_hand_gives_way_to_the_service(self):
        port = free(); self.fine(self.install()); self.fine(self.run_koi('up', KOI_PORT=str(port))); was = self.helper(); self.services(); self.release('1.1.0'); self.fine(self.run_koi('update')); self.assertNotIn(self.helper(), (None, was)); self.assertRaises(ProcessLookupError, os.kill, was, 0); self.until(lambda: self.get(port))

    def test_a_version_that_cannot_even_start_changes_nothing(self):
        self.fine(self.install()); before = self.tree(); self.release('1.1.0', lambda t: t + '\nthis is not python\n'); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertEqual(self.tree(), before)

    def test_a_bad_download_changes_nothing(self):
        self.fine(self.install()); self.release('1.1.0', bad_sum=True); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertIn('Koi stays as it is', r.stderr); self.assertEqual(self.number(), '1.0.0')
        shutil.rmtree(self.site / 'koi'); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertIn('couldn’t get', r.stderr)
        (self.site / 'koi').mkdir(); (self.site / 'koi/install.sh').write_text('echo hi\n'); (self.site / 'koi/install.sh.sha256').write_text(hashlib.sha256(b'echo hi\n').hexdigest()); r = self.run_koi('update'); self.assertEqual(r.returncode, 1); self.assertIn('isn’t Koi’s installer', r.stderr); self.assertNotIn('hi', r.stdout)


class Uninstall(Computer):
    def others(self):
        """Things next to Koi's that must survive."""
        for p, text in {'.claude/settings.json': 'mine', '.claude/projects/x/a.jsonl': 'mine', 'a project/index.html': 'mine', '.local/bin/other': 'mine', '.local/share/other/x': 'mine', '.local/state/other/x': 'mine'}.items(): p = self.home / p; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
        return self.tree()
    def left(self): return {k: v for k, v in self.tree().items() if v is not None}

    def test_removes_everything_of_koi_and_nothing_else(self):
        for services in (False, True):
            with self.subTest(services=services):
                (self.services() if services else None); before = {k: v for k, v in self.others().items() if v is not None}; self.fine(self.install()); self.fine(self.run_koi('up', KOI_PORT=str(free()))); r = self.fine(self.run_koi('uninstall', '--yes'))
                for p in (self.koi, self.share, self.state, self.service): self.assertIn(str(p), r.stdout); self.assertFalse(p.exists(), p)
                self.assertEqual(self.left(), before); self.assertIn('Koi is removed', r.stdout); self.assertNotIn('Docker', r.stdout); self.assertEqual([l for l in subprocess.run(['ps', '-axo', 'command='], capture_output=True, text=True).stdout.splitlines() if str(self.share) in l], [])

    def test_refuses_while_agents_run_and_names_them(self):
        self.fine(self.install()); k, agent = self.agent(); before = self.tree(); r = self.run_koi('uninstall', '--yes'); self.assertEqual(r.returncode, 1); self.assertIn(agent, r.stderr); self.assertIn('a project', r.stderr); self.assertEqual(self.tree(), before); self.assertTrue(k.agents())
        k.tmux.kill(agent); self.fine(self.run_koi('uninstall', '--yes')); self.assertFalse(self.koi.exists()); self.assertTrue((self.home / 'a project').is_dir())

    def test_unknown_agents_stop_it_too(self): self.fine(self.install()); k, agent = self.agent(); self.stub('tmux', 'echo "protocol version mismatch" >&2; exit 1'); r = self.run_koi('uninstall', '--yes'); self.assertEqual(r.returncode, 1); self.assertIn('can’t see', r.stderr); self.assertTrue(self.koi.exists())

    def test_asks_first(self):
        self.fine(self.install()); r = self.run_koi('uninstall'); self.assertEqual(r.returncode, 1); self.assertIn('--yes', r.stderr); self.assertIn(str(self.share), r.stdout); self.assertTrue(self.koi.exists())
        for said, stays in (('n', True), ('', True), ('y', False)): code, out = self.typed(said); self.assertIn('Remove Koi?', out); self.assertEqual((code, self.koi.exists(), self.share.exists(), self.state.exists()), (int(stays), stays, stays, stays), out)
    def typed(self, answer):
        """koi uninstall in a real terminal, with this answer typed in."""
        me, other = pty.openpty(); p = subprocess.Popen([str(self.koi), 'uninstall'], stdin=other, stdout=other, stderr=other, env=self.env, cwd=self.top, start_new_session=True); os.close(other); out = b''; sent = False; stop = time.time() + 15
        while time.time() < stop:
            if not select.select([me], [], [], .1)[0]:
                if p.poll() is not None: break
                continue
            try: part = os.read(me, 4096)
            except OSError: break
            if not part: break
            out += part
            if b'[y/N]' in out and not sent: os.write(me, answer.encode() + b'\n'); sent = True
        os.close(me); return p.wait(5), out.decode()

    def test_a_page_in_docker_is_removed_and_its_image_named(self):
        self.stub('docker', DOCKER); self.fine(self.install(self.installer('--image', 'someone/their-koi'))); (self.notes / 'box').write_text('1\n'); r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn(self.env['KOI_NAME'], r.stdout); self.assertIn(f"rm -f {self.env['KOI_NAME']}", self.calls('docker')); self.assertFalse((self.notes / 'box').exists()); self.assertIn('docker image rm someone/their-koi', r.stdout); self.assertNotIn('image rm', self.calls('docker'))
    def test_another_container_with_the_same_name_stays(self): self.stub('docker', DOCKER); self.fine(self.install()); (self.notes / 'box').write_text('\n'); self.fine(self.run_koi('uninstall', '--yes')); self.assertTrue((self.notes / 'box').exists())

    def test_what_is_not_koi_stays(self):
        self.fine(self.install()); (self.share / 'my notes.txt').write_text('mine'); mine = self.home / 'mine'; mine.mkdir(); (mine / 'x').write_text('mine'); (self.share / '9.9.9-abcdef12').symlink_to(mine); r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn('isn’t Koi’s', r.stdout); self.assertEqual((self.share / 'my notes.txt').read_text(), 'mine'); self.assertEqual((mine / 'x').read_text(), 'mine'); self.assertFalse((self.share / 'current').is_symlink())
    def test_a_state_folder_of_your_own_keeps_your_files(self):
        own = self.home / 'stuff'; own.mkdir(); (own / 'thesis.txt').write_text('mine'); self.env['KOI_STATE'] = str(own); self.fine(self.install()); (own / 'talk/koi-00dead').mkdir(parents=True); (own / 'talk/koi-00dead/00112233aabb.png').write_text('x'); (own / 'talk/koi-00dead.json').write_text('{}'); self.fine(self.run_koi('up', KOI_PORT=str(free()))); self.fine(self.run_koi('uninstall', '--yes')); self.assertEqual([p.name for p in own.iterdir()], ['thesis.txt'])
    def test_backups_and_copies_are_named(self):
        for own in (False, True):
            with self.subTest(own=own):
                state = self.home / 'stuff2' if own else self.state
                if own: state.mkdir(); (state / 'undo').mkdir(); (state / 'undo/mine.git').write_text('mine'); self.env['KOI_STATE'] = str(state)
                self.fine(self.install()); copy = self.home / 'a project/.claude/worktrees/koi-abcdef'; copy.mkdir(parents=True, exist_ok=True); (copy / 'x').write_text('mine')
                for name, text in {'records/f-0123456789.json': json.dumps({'folder': str(self.home / 'a project')}), 'undo/f-0123456789.git/HEAD': 'x', 'review/f-0123456789-sha256.git/HEAD': 'x', 'starts/koi-abcdef.json': '{}', 'hooks-copy.json': '{}', 'documents/d-0123456789ab/Menu plan.pdf': 'x'}.items(): p = state / name; p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
                r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn(f'{state}/undo  (backups of what you undid)', r.stdout); self.assertIn(f'  {copy}\n', r.stdout); self.assertEqual((copy / 'x').read_text(), 'mine')
                self.assertEqual([str(p.relative_to(state)) for p in state.rglob('*') if p.is_file()] if state.exists() else [], ['undo/mine.git'] if own else [], r.stdout)
    def test_a_state_folder_of_your_own_keeps_what_only_shares_a_name(self):
        own = self.home / 'stuff'; (own / 'run').mkdir(parents=True); (own / 'run/results.csv').write_text('mine'); (own / 'folders').mkdir(); (own / 'folders/x').write_text('mine'); self.env['KOI_STATE'] = str(own); self.fine(self.install())
        self.run_koi('uninstall', '--yes'); self.assertEqual(((own / 'run/results.csv').read_text(), (own / 'folders/x').read_text()), ('mine', 'mine')); self.assertFalse((own / 'run/key').exists()); self.assertFalse(self.koi.exists())
    def test_old_versions_of_rules_are_named_and_removed(self):
        own = self.home / 'stuff'; shelf = own / 'rules' / ('a' * 16); shelf.mkdir(parents=True); (shelf / '1790000000000-0123abcd.md').write_text('old rules'); (own / 'rules/thesis.md').write_text('mine'); self.env['KOI_STATE'] = str(own); self.fine(self.install())
        r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn(f'{own}/rules  (old versions of Claude’s rules)', r.stdout); self.assertFalse(shelf.exists()); self.assertEqual((own / 'rules/thesis.md').read_text(), 'mine')
    def test_boards_are_named_and_removed(self):
        own = self.home / 'stuff'; files = ('drafts/d-0123ab.json', 'drafts/d-0123ab.json.bak', 'projects/p-0123abcd.json', 'projects/p-0123abcd.json.broken-1790000000000', 'projects/p-0123abcd.where', 'projects/forgotten/p-00000000.json', 'copies/0123456789ab.json'); mine = ('projects/thesis.md', 'drafts/letter.json')
        for f in (*files, *mine): (own / f).parent.mkdir(parents=True, exist_ok=True); (own / f).write_text('{}')
        (own / 'desk').mkdir(); self.env['KOI_STATE'] = str(own); self.fine(self.install()); r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn(f'{own}/projects  (your projects’ tasks)', r.stdout); self.assertEqual(sorted(str(p.relative_to(own)) for p in own.rglob('*') if p.is_file()), sorted(mine)); self.assertFalse((own / 'desk').exists() or (own / 'copies').exists())
    def test_the_home_folder_as_state_folder(self):
        (self.home / 'letter.txt').write_text('mine'); self.env['KOI_STATE'] = str(self.home); self.fine(self.install()); r = self.fine(self.run_koi('uninstall', '--yes')); self.assertIn('Koi is removed', r.stdout); self.assertEqual({k for k in self.left() if 'koi' in k.lower() or k.startswith('run')}, set()); self.assertEqual((self.home / 'letter.txt').read_text(), 'mine')
    def test_a_service_that_is_not_koi_stays(self):
        self.fine(self.install()); self.service.parent.mkdir(parents=True, exist_ok=True); self.service.write_text(PUMP); r = self.fine(self.run_koi('uninstall', '--yes')); self.assertEqual(self.service.read_text(), PUMP); self.assertNotIn(str(self.service), r.stdout)
    def test_a_new_terminal_finds_the_same_folders(self):
        """KOI_STATE was set for the installation only. Without this, uninstall saw no agents and removed Koi under them."""
        own = self.home / "my koi's"; self.env['KOI_STATE'] = str(own); self.fine(self.install()); k, agent = self.agent(); self.fine(self.install()); self.assertIn('claude files', self.koi.read_text()); unit = self.service.read_bytes() if self.service.exists() else b''
        none = {'KOI_STATE': '', 'CLAUDE_CONFIG_DIR': ''}  # as a terminal that never heard of them
        self.assertIn(agent, self.fine(self.run_koi('ls', **none)).stdout); r = self.run_koi('uninstall', '--yes', **none); self.assertEqual(r.returncode, 1); self.assertIn(agent, r.stderr); self.fine(self.install(**none)); self.assertEqual(self.service.read_bytes(), unit); self.assertIn(agent, self.fine(self.run_koi('ls', **none)).stdout)
        self.assertFalse((self.home / '.local/state/koi/run').exists())
    def test_another_koi_command_stays(self): self.fine(self.install()); self.koi.write_text('#!/bin/sh\necho mine\n'); r = subprocess.run([sys.executable, str(self.current / 'koi.py'), 'uninstall', '--yes'], capture_output=True, text=True, env=self.env); self.assertEqual(r.returncode, 0, r.stderr); self.assertIn('mine', self.koi.read_text()); self.assertFalse(self.share.exists())

    def test_deleting_never_leaves_the_folder(self):
        root = self.home / 'share'; (root / 'a/b').mkdir(parents=True); out = self.home / 'out'; out.mkdir(); (out / 'x').write_text('x'); (root / 'link').symlink_to(out)
        with mock.patch.dict(os.environ, HOME=str(self.home)):
            for name in ('', '.', '..', '../out', 'a/b', '/etc', str(out)): self.assertRaises(ValueError, setup.away, root, name)
            for folder in (self.home, self.home.parent, Path('/')): self.assertRaises(ValueError, setup.away, folder, 'share')
            setup.away(root, 'link'); setup.away(root, 'a'); setup.away(root, 'not there')
        self.assertEqual(list(root.iterdir()), []); self.assertEqual((out / 'x').read_text(), 'x')


if __name__ == '__main__': unittest.main()
