import os, stat, subprocess, tempfile, unittest
from pathlib import Path
ROOT = Path(__file__).parent.parent

class Install(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup); self.home = Path(t.name) / 'my home'; self.stubs = Path(t.name) / 'stubs'; self.home.mkdir(); self.stubs.mkdir(); self.calls = Path(t.name) / 'calls'
        for name in ('systemctl', 'claude', 'docker'): self.stub(name)
        self.script = subprocess.run(['node', str(ROOT / 'server' / 'installer.mjs')], capture_output=True, text=True, check=True).stdout
    def stub(self, name, code='exit 0'): p = self.stubs / name; p.write_text(f'#!/bin/sh\necho "{name} $*" >> "{self.calls}"\n{code}\n'); p.chmod(0o755)
    def run_it(self, **env):
        base = {k: v for k, v in os.environ.items() if k not in ('SUDO_USER', 'CLAUDE_CONFIG_DIR', 'XDG_CONFIG_HOME', 'SSH_CONNECTION')}
        return subprocess.run(['sh'], input=self.script, capture_output=True, text=True, env={**base, 'HOME': str(self.home), 'PATH': f"{self.stubs}:{os.environ['PATH']}", **env})
    @property
    def koi(self): return self.home / '.local/bin/koi'

    def test_installs_the_command_and_service(self):
        r = self.run_it(); self.assertEqual((r.returncode, r.stderr), (0, '')); self.assertEqual(self.koi.read_text(), (ROOT / 'helper/koi.py').read_text()); self.assertTrue(self.koi.stat().st_mode & stat.S_IXUSR)
        unit = (self.home / '.config/systemd/user/koi.service').read_text(); self.assertIn('KillMode=process', unit); self.assertIn(f'ExecStart="{self.koi}" helper', unit); self.assertIn(f'Environment="PATH={self.stubs}:', unit)
        calls = self.calls.read_text(); self.assertIn('systemctl --user enable koi', calls); self.assertIn('systemctl --user restart koi', calls); self.assertIn('koi up', r.stdout); self.assertIn('.local/bin', r.stdout)

    def test_each_image_installs_a_koi_that_uses_that_image(self):
        ask = lambda **env: subprocess.run(['node', str(ROOT / 'server' / 'installer.mjs')], capture_output=True, text=True, env={**os.environ, **env})
        out = ask(KOI_IMAGE='someone/their-koi').stdout; self.assertIn("'KOI_IMAGE', 'someone/their-koi'", out); self.assertNotIn("'shin31/koi'", out); self.assertIn("'KOI_IMAGE', 'shin31/koi'", ask(KOI_IMAGE='').stdout); self.assertNotEqual(ask(KOI_IMAGE="x'; rm").returncode, 0)

    def test_running_it_again_updates(self): self.run_it(); self.koi.write_text(self.koi.read_text() + '# old\n'); self.assertEqual(self.run_it().returncode, 0); self.assertNotIn('# old', self.koi.read_text())
    def test_another_koi_program_is_left_alone(self): self.koi.parent.mkdir(parents=True); self.koi.write_text('#!/bin/sh\necho mine\n'); r = self.run_it(); self.assertEqual(r.returncode, 1); self.assertIn('another program', r.stderr); self.assertIn('mine', self.koi.read_text())
    def test_missing_program_is_named_and_nothing_is_installed(self):
        only = Path(self.stubs.parent / 'few'); only.mkdir()
        for name in ('sh', 'uname', 'id', 'cat', 'python3', 'grep'): os.symlink(subprocess.run(['sh', '-c', f'command -v {name}'], capture_output=True, text=True).stdout.strip(), only / name)
        r = self.run_it(PATH=str(only)); self.assertEqual(r.returncode, 1)
        for name in ('tmux', 'docker', 'claude'): self.assertIn(name, r.stderr)
        self.assertFalse(self.koi.exists())
    def test_not_with_sudo(self): r = self.run_it(SUDO_USER='someone'); self.assertEqual(r.returncode, 1); self.assertIn('without sudo', r.stderr)
    def test_no_user_services_still_installs(self): self.stub('systemctl', 'exit 1'); r = self.run_it(); self.assertEqual(r.returncode, 0); self.assertIn('koi up', r.stdout); self.assertTrue(self.koi.exists())

if __name__ == '__main__': unittest.main()
