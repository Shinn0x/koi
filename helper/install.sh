#!/bin/sh
# Installs Koi for the current user: the koi command and a small background helper.
# It never needs root and never changes your Claude Code settings.
set -eu

stop() { printf '%s\n' "$*" >&2; exit 1; }

koi_program() {
cat <<'KOI_PROGRAM_ENDS_HERE'
@@KOI@@
KOI_PROGRAM_ENDS_HERE
}

main() {
  [ "$(uname -s)" = Linux ] || stop 'Koi works on Linux only.'
  [ -z "${SUDO_USER:-}" ] || stop 'Run this without sudo. Koi belongs to the user who runs Claude Code.'

  missing=''
  for name in python3 tmux docker claude; do command -v "$name" >/dev/null 2>&1 || missing="$missing $name"; done
  [ -z "$missing" ] || stop "Koi needs these first:$missing
Fedora:         sudo dnf install python3 tmux
Ubuntu, Debian: sudo apt install python3 tmux
Docker:         https://docs.docker.com/engine/install/
Claude Code:    https://code.claude.com/docs"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 10))' || stop 'Koi needs Python 3.10 or newer.'

  bin="$HOME/.local/bin"; units="${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user"
  if [ -e "$bin/koi" ] && ! grep -q '^"""Koi: start Claude Code agents' "$bin/koi"; then stop "$bin/koi is another program. Move it first, then run this again."; fi

  mkdir -p "$bin" "$units"
  koi_program > "$bin/koi.new"; chmod 755 "$bin/koi.new"; mv "$bin/koi.new" "$bin/koi"

  # In a unit file, % and \ and " have special meanings
  quote() { printf '%s' "$1" | sed 's/[\\"]/\\&/g; s/%/%%/g'; }
  {
    printf '[Unit]\nDescription=Koi helper for Claude Code agents\n\n[Service]\n'
    printf 'ExecStart="%s" helper\n' "$(quote "$bin/koi")"
    printf 'Environment="PATH=%s"\n' "$(quote "$PATH")"
    [ -z "${CLAUDE_CONFIG_DIR:-}" ] || printf 'Environment="CLAUDE_CONFIG_DIR=%s"\n' "$(quote "$CLAUDE_CONFIG_DIR")"
    # Only the helper restarts. The agents it started keep running.
    printf 'KillMode=process\nRestart=on-failure\nRestartSec=2\n\n[Install]\nWantedBy=default.target\n'
  } > "$units/koi.service"

  if systemctl --user daemon-reload >/dev/null 2>&1 && systemctl --user enable koi >/dev/null 2>&1 && systemctl --user restart koi >/dev/null 2>&1; then :
  else echo 'This computer has no user services, so koi up will start the helper each time.'; fi

  echo 'Koi is installed.'
  case ":$PATH:" in *":$bin:"*) ;; *) printf 'Add it to your path, then open a new terminal:\n  echo '\''export PATH="$HOME/.local/bin:$PATH"'\'' >> ~/.bashrc\n' ;; esac
  if [ -n "${SSH_CONNECTION:-}" ]; then printf 'On a server, let agents keep running after you log out:\n  sudo loginctl enable-linger %s\n' "$(id -un)"; fi
  printf '\nStart the page:            koi up\nStart an agent in a folder: koi\n'
}

main
