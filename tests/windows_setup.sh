#!/bin/sh
# Inside WSL on GitHub's throwaway Windows computers, as root: an Ubuntu like the one people have there, with a stand-in for Claude Code.
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] && [ "$(id -u)" = 0 ] || { echo 'This only runs on GitHub’s own machines.' >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd -P); export DEBIAN_FRONTEND=noninteractive
apt-get update -qq; apt-get install -y -qq tmux python3 git curl procps xz-utils >/dev/null 2>&1; tmux -V; python3 --version; uname -r
id me >/dev/null 2>&1 || useradd -m -s /bin/bash me
at=/home/me/koi; mkdir -p $at; (cd "$root" && tar cf - --exclude=node_modules --exclude=.git .) | tar xf - -C $at
cd /tmp; base=https://nodejs.org/dist/latest-v22.x; curl -fsSLO $base/SHASUMS256.txt; file=$(grep -o 'node-v[0-9.]*-linux-x64\.tar\.xz' SHASUMS256.txt); curl -fsSLO "$base/$file"; grep " $file\$" SHASUMS256.txt | sha256sum -c - ; mkdir -p /opt/node; tar xJf "$file" -C /opt/node --strip-components=1
mkdir -p /home/me/.local/bin /home/me/.claude/sessions /home/me/.claude/projects /home/me/work; touch /home/me/.claude/ask-trust
cat >/home/me/.local/bin/claude <<'C'
#!/bin/sh
case "$1" in --version) echo "2.1.358 (Claude Code)"; exit;; auth) exit 0;; esac
export CLAUDE_CONFIG_DIR="${CLAUDE_CONFIG_DIR:-$HOME/.claude}"; exec python3 "$HOME/koi/tests/fake_claude.py" "$@"
C
chmod +x /home/me/.local/bin/claude; chown -R me:me /home/me; echo 'ready'
