"""A whole Koi for browser tests: the real helper and the real page server, in front of a stand-in for Claude Code. Prints {"port", "key", "home"} and stops when its input closes."""
import json, os, sys, threading
from pathlib import Path
sys.path[:0] = [str(Path(__file__).parent.parent / 'helper'), str(Path(__file__).parent.parent)]
import koi, page, sent
sent.WAIT = 5  # the real one waits longer before it says Failed
from tests.fixtures import Home
h = Home(); os.environ['CLAUDE_CONFIG_DIR'] = str(h.home); state = Path(h.tmp.name) / 'state'; os.environ['KOI_STATE'] = str(state)
k = koi.Koi(h.home, state, claude=[sys.executable, str(Path(__file__).parent / 'fake_claude.py')]); k.allow(h.work); k.start_pumping(); s = koi.serve(k, .3); threading.Thread(target=s.serve_forever, daemon=True).start()
p = page.serve(state / 'run', Path(__file__).parent.parent / 'web/dist', 0); threading.Thread(target=p.serve_forever, daemon=True).start()
try: k.start(h.work, ''); print(json.dumps({'port': p.server_port, 'key': (state / 'run/key').read_text().strip(), 'home': str(h.home)}), flush=True); sys.stdin.read()
finally: k.tmux.run('kill-server'); p.stop(); s.shutdown(); h.close()
