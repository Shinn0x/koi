#!/usr/bin/env python3
"""Stands in for ssh in tests: runs git's own server program on a bare project below $GH_FAKE/repos. Every call is written to ssh-calls.
Files that change it: ssh-off (no answer), ssh-lost (does the push, then loses the connection), ssh-lost-off (after that nothing answers any more)."""
import os, shlex, subprocess, sys
from pathlib import Path
root = Path(os.environ['GH_FAKE']); a = sys.argv[1:]
while a and a[0].startswith('-'): a = a[2:] if a[0] in ('-o', '-p') else a[1:]
with open(root / 'ssh-calls', 'a') as f: f.write(' '.join(a) + '\n')
if (root / 'ssh-off').exists(): print('ssh: connect to host github.com port 22: Connection timed out', file=sys.stderr); sys.exit(255)
what, path = shlex.split(a[1])[:2]; at = root / 'repos' / (path.lstrip('/').removesuffix('.git') + '.git')
if what not in ('git-upload-pack', 'git-receive-pack') or not at.is_dir(): print('ERROR: Repository not found.', file=sys.stderr); sys.exit(1)
if what == 'git-receive-pack' and (root / 'ssh-lost').exists():
    p = subprocess.Popen([what, str(at)], stdout=subprocess.PIPE)
    while (n := p.stdout.read(4)) != b'0000': sys.stdout.buffer.write(n + p.stdout.read(int(n, 16) - 4))  # what is there now comes through, how it ended doesn't
    sys.stdout.buffer.write(n); sys.stdout.flush(); p.stdout.read(); code = p.wait()
else: code = subprocess.run([what, str(at)]).returncode
if what == 'git-receive-pack' and (root / 'ssh-lost-off').exists(): (root / 'ssh-off').touch()
sys.exit(255 if what == 'git-receive-pack' and (root / 'ssh-lost').exists() else code)
