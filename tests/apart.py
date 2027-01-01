"""For tests with real agents: your own Koi never shows them, and they leave nothing behind, also when the test is stopped in the middle."""
import atexit, os, re, shutil, signal, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / 'helper')); import system

def stay_apart(*folders):
    """Writes down the folders of this test for your Koi, which leaves them out while this program runs (apart() in helper/koi.py)."""
    def stop(*a):
        for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, signal.SIG_IGN)  # a second signal must not cut the cleaning up short
        sys.exit('stopped early')
    for s in (signal.SIGTERM, signal.SIGINT): signal.signal(s, stop)
    mine = system.state_folder()
    if mine.is_dir(): note = mine / 'apart' / str(os.getpid()); note.parent.mkdir(mode=0o700, exist_ok=True); note.write_text(''.join(f'{Path(f).resolve()}\n' for f in folders)); atexit.register(note.unlink, missing_ok=True)

def forget(folder):
    """Removes the conversations that agents had in a folder this test made itself."""
    slug = re.sub(r'[^A-Za-z0-9]', '-', str(Path(folder).resolve())); home = Path(os.environ.get('CLAUDE_CONFIG_DIR') or Path.home() / '.claude') / 'projects'
    for p in home.glob(slug + '*'): shutil.rmtree(p, ignore_errors=True)
