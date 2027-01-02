"""Made-up git projects in a temporary folder, with a made-up person, and traps that write down when something runs them."""
import contextlib, os, subprocess, sys, tempfile, time
from pathlib import Path
from unittest import mock
sys.path.insert(0, str(Path(__file__).parent.parent / 'helper'))
import repo
from tests.pace import SLOW


class Box:
    def __init__(self, test):
        t = tempfile.TemporaryDirectory(); test.addCleanup(t.cleanup); self.root = Path(t.name).resolve(); self.home = self.root / 'home'; self.home.mkdir(); self.state = self.root / 'state'; self.state.mkdir(mode=0o700); self.fired = self.root / 'fired'
        env = {k: v for k, v in os.environ.items() if not k.startswith(('GIT_', 'KOI_', 'XDG_'))} | {'HOME': str(self.home), 'GIT_CONFIG_GLOBAL': str(self.home / '.gitconfig'), 'GIT_CONFIG_NOSYSTEM': '1', 'KOI_STATE': str(self.state)}
        p = mock.patch.dict(os.environ, env, clear=True); p.start(); test.addCleanup(p.stop); self.saved = {}; self.agents = {}
        self.git(self.root, 'config', '--global', 'user.name', 'Mia Test'); self.git(self.root, 'config', '--global', 'user.email', 'mia@example.com'); self.git(self.root, 'config', '--global', 'init.defaultBranch', 'main'); self.git(self.root, 'config', '--global', 'gc.auto', '0'); self.git(self.root, 'config', '--global', 'core.fsync', 'none')  # no tidying in the background while the folder is deleted, and no waiting for the disk

    def git(self, at, *args, ok=True, input=None):
        """Plain git, as in a terminal."""
        done = subprocess.run(['git', *map(str, args)], cwd=at, capture_output=True, text=True, errors='surrogateescape', timeout=30 * SLOW, **({'stdin': subprocess.DEVNULL} if input is None else {'input': input}))
        if ok and done.returncode: raise AssertionError(f'git {args}: {done.stderr}')
        return done.stdout.rstrip('\n')

    def put(self, at, files):
        for name, words in files.items():
            p = Path(at) / name
            if words is None: p.unlink(); continue
            p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(words) if isinstance(words, bytes) else p.write_text(words)

    def make(self, files=None, name='work'):
        at = self.root / name; at.mkdir(); self.git(at, 'init', '-q'); self.save(at, {'README.md': 'Hello\n'} if files is None else files, 'Start'); return at
    def save(self, at, files=None, words='More', *add): self.put(at, files or {}); self.git(at, 'add', *(add or ['-A'])); self.git(at, 'commit', '-qm', words); return self.git(at, 'rev-parse', 'HEAD')
    def copy(self, at, name='koi-aaaaaa'):
        """An agent's own copy, made the way Claude Code makes one."""
        p = Path(at) / '.claude/worktrees' / name; self.git(at, 'worktree', 'add', '-q', '-b', f'worktree-{name}', p); (Path(at) / '.git/info/exclude').write_text('.claude/worktrees/\n'); return p

    def project(self, at, id='p1', **agents):
        self.agents = {k: v if isinstance(v, repo.Agent) else repo.Agent(k, str(v), sid=f'sid-{k}', name=k) for k, v in agents.items()}
        return repo.Project(id, at, self.state, lambda: self.saved, lambda how: how(self.saved), self.agents.get)

    def trap(self, name, through=True):
        """A program that writes its name down and then lets everything pass through."""
        p = self.root / 'traps' / name; p.parent.mkdir(exist_ok=True); p.write_text(f'#!/bin/sh\necho {name} >>"{self.fired}"\n{"[ -t 0 ] || cat" if through else ""}\nexit 0\n'); p.chmod(0o755); return p
    def ran(self): out = sorted(set(self.fired.read_text().split())) if self.fired.exists() else []; self.fired.unlink(missing_ok=True); return out

    def hostile(self, at):
        """Every way we know for a folder to name a program that reading could run."""
        c = lambda *a: self.git(at, 'config', *a); t = self.trap
        for hook in ('post-index-change', 'reference-transaction', 'pre-commit', 'post-checkout', 'pre-auto-gc'): p = Path(at) / '.git/hooks' / hook; p.parent.mkdir(exist_ok=True); p.write_bytes(t(f'hook-{hook}').read_bytes()); p.chmod(0o755)
        for key, name in (('core.fsmonitor', 'fsmonitor'), ('diff.external', 'diff-external'), ('diff.bad.command', 'diff-command'), ('diff.bad.textconv', 'diff-textconv'), ('filter.bad.clean', 'clean'), ('filter.bad.smudge', 'smudge'), ('merge.bad.driver', 'merge-driver'), ('core.pager', 'pager'), ('core.editor', 'editor'), ('credential.helper', 'credential'), ('gpg.program', 'gpg'), ('core.sshCommand', 'ssh'), ('core.askPass', 'askpass'), ('uploadpack.packObjectsHook', 'pack-objects')): c(key, t(name))
        c('filter.bad.required', 'true'); c('log.showSignature', 'true'); c('hook.sly.command', t('config-hook')); c('hook.sly.event', 'post-index-change'); c('filter.worse.process', t('process')); c('include.path', 'more'); (Path(at) / '.git/more').write_text(f'[filter "far"]\n\tclean = {t("included-clean")}\n')


def until(what, seconds=8):
    end = time.time() + seconds * SLOW
    while time.time() < end:
        if v := what(): return v
        time.sleep(.02)
    raise AssertionError('waited too long')
