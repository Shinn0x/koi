#!/bin/sh
# Installs, updates and removes Koi for real, with the system's own service manager and a stand-in for Claude Code.
# It replaces this computer's Koi, so it only runs on GitHub's throwaway machines.
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] && [ "${RUNNER_ENVIRONMENT:-}" = github-hosted ] || { echo 'This only runs on GitHub’s own machines.' >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd -P); t=$(mktemp -d); t=$(cd "$t" && pwd -P); mkdir -p "$HOME/koi-work" "$t/bin" "$t/claude/sessions"
printf '#!/bin/sh\ncase "$1" in --version) echo "2.1.358 (Claude Code)"; exit;; auth) exit 0;; esac\nexec python3 "%s/tests/fake_claude.py" "$@"\n' "$root" >"$t/bin/claude"; chmod +x "$t/bin/claude"
export PATH="$t/bin:$HOME/.local/bin:$PATH" CLAUDE_CONFIG_DIR="$t/claude"
state="$HOME/.local/state/koi"; step() { printf '\n== %s\n' "$*"; }; bad() { printf 'FAIL %s\n' "$*"; exit 1; }
wait_for() { n=0; until eval "$1"; do n=$((n + 1)); [ "$n" -lt 100 ] || { cat "$state/helper.log" 2>/dev/null || :; bad "$2"; }; sleep .2; done; echo "ok   $2"; }
page() { [ "$(curl -s -o /dev/null -w '%{http_code}' -H "Cookie: koi_4747=$(cat "$state/run/key")" http://localhost:4747/api/folders)" = "$1" ]; }
start() { (cd "$HOME/koi-work" && python3 - "$1" <<'P'
import importlib.machinery, importlib.util, os, sys
from pathlib import Path
sys.path.insert(0, os.path.dirname(os.path.realpath(sys.argv[1]))); sys.dont_write_bytecode = True
l = importlib.machinery.SourceFileLoader('koi', sys.argv[1]); koi = importlib.util.module_from_spec(importlib.util.spec_from_loader('koi', l)); l.exec_module(koi)
k = koi.Koi(os.environ['CLAUDE_CONFIG_DIR'], Path.home() / '.local/state/koi'); k.start(k.allow(os.getcwd()), 'hi')
P
); }

if [ "$(uname)" = Linux ]; then
    step 'The older Koi, with an agent'
    docker run --rm shin31/koi:1.0.0 install | sh; start "$HOME/.local/bin/koi"; wait_for 'koi ls | grep -q resting' 'an agent runs in the older Koi'; key=$(cat "$state/run/key"); agent=$(koi ls | cut -d" " -f1)
fi

step 'Install'
python3 "$root/helper/pack.py" >"$t/install.sh"; sh "$t/install.sh"
if [ "$(uname)" = Linux ]; then [ "$key" = "$(cat "$state/run/key")" ] || bad 'the key changed'; koi ls | grep -q "^$agent .*resting" || bad 'the agent is gone'; echo 'ok   the agent and the key are still there'
else koi up >/dev/null; start "$HOME/.local/share/koi/current/koi.py"; wait_for 'koi ls | grep -q resting' 'an agent starts'; agent=$(koi ls | cut -d" " -f1); fi

step 'Page and doctor'
koi up | sed 's/key=.*/key=.../'; wait_for 'page 200' 'the page answers'; koi doctor; koi doctor | grep -q 'starts when you log in' || bad 'the service is not there'

step 'The service restarts'
if [ "$(uname)" = Linux ]; then systemctl --user restart koi; else launchctl kickstart -k "gui/$(id -u)/koi.helper"; fi
sleep 1; wait_for 'page 200' 'the page comes back by itself'; koi ls | grep -q "^$agent .*resting" || bad 'the agent is gone'; echo 'ok   the agent is still there'

step 'Install again over a running one'
sh "$t/install.sh"; wait_for 'page 200' 'the page answers'; koi ls | grep -q "^$agent " || bad 'the agent is gone'

step 'Remove'
! koi uninstall --yes || bad 'it did not stop for a running agent'; [ -x "$HOME/.local/bin/koi" ] || bad 'it removed something'
tmux -S "$state/tmux.sock" kill-server; sleep 1; koi uninstall --yes
for left in "$HOME/.local/bin/koi" "$HOME/.local/share/koi" "$state" "$HOME/.config/systemd/user/koi.service" "$HOME/Library/LaunchAgents/koi.helper.plist"; do [ ! -e "$left" ] || bad "still there: $left"; done
[ -d "$HOME/koi-work" ] && [ -d "$t/claude/projects" ] || bad 'it removed something of yours'; ! curl -s -o /dev/null http://localhost:4747/ || bad 'the page still answers'
echo; echo 'ALL PASS'
