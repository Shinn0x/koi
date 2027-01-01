#!/bin/sh
# Installs Koi for the current user: the koi command, its page and a small background helper.
# It needs no admin rights and never changes your Claude Code settings.
# Everything runs from the last line, so a download that stops halfway does nothing.
set -eu

version='@@VERSION@@'
from='@@FROM@@'
github="${KOI_FILES:-https://github.com}"

say() { printf '%s\n' "$*"; }
stop() { printf '%s\n' "$*" >&2; exit 1; }

# Koi itself, as text
koi_files() {
cat <<'KOI_ENDS_HERE'
@@KOI@@
KOI_ENDS_HERE
}

# Leaves nothing behind when something goes wrong. Every path here has a fixed part of Koi's own,
# so an empty variable can never make it point at anything else, and rmdir only takes empty folders.
new='' made='' placed=''
clean() {
  code=$?; trap - EXIT
  [ -z "$new" ] || rm -rf "${HOME:?}/.local/share/koi/.new-$new"
  rm -f "${HOME:?}/.local/share/koi/.lock/pid"; rmdir "${HOME:?}/.local/share/koi/.lock" 2>/dev/null || :
  if [ "$code" != 0 ]; then
    for name in $placed; do rm -rf "${HOME:?}/.local/share/koi/tools/$name"; done
    case " $made " in *' state/koi '*) rm -f "${HOME:?}/.local/state/koi/tmux.conf" ;; esac
    for part in $made; do rmdir "${HOME:?}/.local/$part" 2>/dev/null || :; done
    case " $made " in *' all '*) rmdir "${HOME:?}/.local" 2>/dev/null || : ;; esac
  fi
  exit "$code"
}

# One installation at a time, from before the first download. One that was killed leaves its lock behind, so its number is checked.
lock() {
  for turn in 1 2 3; do
    if mkdir "$share/.lock" 2>/dev/null; then echo $$ >"$share/.lock/pid"; return 0; fi
    other=$(cat "$share/.lock/pid" 2>/dev/null || :)
    if [ -z "$other" ] && [ "$turn" = 1 ]; then sleep 1; continue; fi
    if [ -n "$other" ] && kill -0 "$other" 2>/dev/null; then  # the number may belong to another program by now. A ps that can't tell says nothing
      case "$(ps -p "$other" -o command= 2>/dev/null || :)" in '' | *sh | *sh\ *) stop 'Koi is already being installed in another window.' ;; esac
    fi
    rm -f "${HOME:?}/.local/share/koi/.lock/pid"; rmdir "$share/.lock" 2>/dev/null || :
  done
  stop "Koi can't write to $share."
}

# Whether this file is Koi's own command: the starter, or the older Koi that was one Python file
is_koi() { [ -f "$1" ] && grep -q -e '^# Koi: start Claude Code agents' -e '^"""Koi: start Claude Code agents' "$1"; }

# On a Mac without developer tools, /usr/bin/python3 only opens an install window, so it must not even be tried
safe_python() {
  [ "$os" = macos ] || return 0
  xcode-select -p >/dev/null 2>&1 && return 0
  real=$1; turns=0
  while [ -L "$real" ] && [ "$turns" -lt 20 ]; do
    to=$(readlink "$real"); case "$to" in /*) real=$to ;; *) real=$(dirname "$real")/$to ;; esac; turns=$((turns + 1))
  done
  real=$(cd -P "$(dirname "$real")" 2>/dev/null && pwd -P)/$(basename "$real")
  case "$real" in /usr/bin/*) return 1 ;; esac
  [ "$(head -c 2 "$real" 2>/dev/null)" != '#!' ]  # a script may start any other python
}

# The python to remember. One inside a project's venv, or a script that picks a version per folder, isn't there tomorrow.
which_python='import http.server, json, os, sys, tarfile
if sys.version_info < (3, 10): sys.exit(1)
path = sys.argv[1]
if sys.prefix != sys.base_prefix:
    base = getattr(sys, "_base_executable", None) or path
    path = base if not base.startswith(sys.prefix + os.sep) else os.path.realpath(path)
elif open(path, "rb").read(2) == b"#!": path = sys.executable
print(path)'

find_python() {
  for name in python3 python3.14 python3.15 python3.13 python3.12 python3.11 python3.10; do
    found=$(command -v "$name" 2>/dev/null) || continue
    case "$found" in /*) ;; *) continue ;; esac
    safe_python "$found" || continue
    python=$("$found" -I -c "$which_python" "$found" 2>/dev/null) && [ -x "$python" ] && return 0
  done
  return 1
}

is_musl() { case "$(ldd --version 2>&1 || :)" in *musl*) return 0 ;; *) return 1 ;; esac; }

checksum() { if command -v sha256sum >/dev/null 2>&1; then sha256sum <"$1"; else shasum -a 256 <"$1"; fi | sed 's/ .*//'; }

# get <what> <size> <project> <path in the project's releases> <checksum> <file>
get() {
  command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || stop "Koi needs curl or wget to get $1."
  say "Getting $1 ($2) from github.com/$3. Only Koi will use it."
  url="$github/$3/releases/download/$4"; ok=''
  if command -v curl >/dev/null 2>&1; then
    if [ -t 2 ]; then bar=-#; else bar=-sS; fi
    curl -fL "$bar" --connect-timeout 20 --speed-limit 500 --speed-time 60 -o "$6" "$url" && ok=1
  else wget -q -O "$6" "$url" && ok=1; fi
  [ -n "$ok" ] || stop "Koi couldn't get $1, so nothing was changed. Check your internet connection, then try again."
  [ "$(checksum "$6")" = "$5" ] || stop "The download of $1 is not complete or not the right file, so nothing was changed. Try again."
}

# Moves a fetched program to its place, beside other versions of it
place() { mkdir -p "$share/tools"; rm -rf "${HOME:?}/.local/share/koi/tools/$1"; mv "$work/$1" "$share/tools/$1"; placed="$placed $1"; }

main() {
  [ -n "${HOME:-}" ] && [ -d "$HOME" ] || stop "Koi can't find your home folder."
  if [ "$(id -u)" = 0 ] || [ -n "${SUDO_USER:-}" ]; then stop 'Run this without sudo, and not as root. Koi belongs to the user who runs Claude Code.'; fi
  case "$(uname -s)" in
    Linux) os=linux ;;
    Darwin) os=macos ;;
    *) stop 'Koi works on Linux and macOS, and on Windows inside WSL 2.' ;;
  esac
  bin="$HOME/.local/bin" share="$HOME/.local/share/koi"
  if [ -e "$bin/koi" ] || [ -L "$bin/koi" ]; then is_koi "$bin/koi" || stop "$bin/koi is another program. Move it first, then run this again."; fi
  command -v claude >/dev/null 2>&1 || [ -x "$bin/claude" ] || stop 'Koi needs Claude Code first. Install it with:
  curl -fsSL https://claude.ai/install.sh | bash
Then run this again.'

  # Folders that were chosen for an earlier installation still count, also in a terminal that doesn't know them
  if [ -f "$bin/koi" ]; then eval "$(sed -n -e '/^\[ -n "\${KOI_STATE:-}" \] || /p' -e '/^\[ -n "\${CLAUDE_CONFIG_DIR:-}" \] || /p' "$bin/koi")"; fi

  # What Koi may fetch when it is missing. The checksums are the ones both projects publish at GitHub.
  tmux_name=tmux-3.8a python_name=python-3.14.11 machine=$(uname -m) tmux_for='' python_for=''
  case "$os-$machine" in
    linux-x86_64 | linux-amd64)
      tmux_for=linux-x86_64 tmux_sum=246a351ab97115f5ed73b76e34cf483e7fdfbee36ba0b1d2ccac6b3210b59c20
      python_for=x86_64-unknown-linux-gnu python_size='33 MB' python_sum=af8720bd1e0d71d84f3da6cbf0d8ac93fc1bc381e868f173c880a3f134bd0b19 ;;
    linux-aarch64 | linux-arm64)
      tmux_for=linux-arm64 tmux_sum=8ded7724c932105d36caa6a3ba841f9dd4f31ae825c4c5e1edce8fd9a30ecca2
      python_for=aarch64-unknown-linux-gnu python_size='28 MB' python_sum=0d5e1d3b73331d78d11d2d8653f20fb6efb1ac2fac62845cd7fdd87dc2da2758 ;;
    macos-x86_64)
      tmux_for=macos-x86_64 tmux_sum=d672f75b75151c27554ba0bd2ed18077db3d4117546381ec38ae5e669b2a2aba
      python_for=x86_64-apple-darwin python_size='24 MB' python_sum=9e108fdb39f20ebcd1e618c3ece8d34e9b98731429e5f81729c867e94604b191 ;;
    macos-arm64)
      tmux_for=macos-arm64 tmux_sum=548ea629c0439c44d8fdae413af509aa26e1ede9fc579fd9bdd731ef7d918aa9
      python_for=aarch64-apple-darwin python_size='24 MB' python_sum=31560ea435133f1f81691492e56a84471e618ce242a835eb87e24c79c57c993c ;;
  esac

  # koi update runs with Koi's own tmux on the path. Look only at what the computer itself has.
  rest="$PATH:" path=''
  while [ -n "$rest" ]; do
    part=${rest%%:*} rest=${rest#*:}
    case "$part" in "$share"/*) ;; *) path="$path:$part" ;; esac
  done
  PATH=${path#:}; export PATH

  [ -d "$HOME/.local" ] || made=all
  for part in bin share share/koi share/koi/tools state state/koi; do [ -d "$HOME/.local/$part" ] || made="$part $made"; done
  mkdir -p "$share"; lock; trap clean EXIT; trap 'exit 130' INT; trap 'exit 143' TERM HUP
  work=$(mktemp -d "$share/.new-XXXXXX"); new=${work##*/.new-}

  python='' own_tmux=''
  if ! find_python; then
    python="$share/tools/$python_name/bin/python3"
    if ! "$python" -I -c "$which_python" "$python" >/dev/null 2>&1; then
      if [ "$os" = linux ] && is_musl; then stop 'Koi needs Python 3.10 or newer first. On Alpine: apk add python3'; fi
      [ -n "$python_for" ] || stop "Koi needs Python 3.10 or newer first, and there is no ready-made one for $machine."
      get 'Python 3.14.11' "$python_size" astral-sh/python-build-standalone "20261215/cpython-3.14.11%2B20261215-$python_for-install_only_stripped.tar.gz" "$python_sum" "$work/python.tar.gz"
      python=''
    fi
  fi
  if ! tmux -V >/dev/null 2>&1; then
    own_tmux="$share/tools/$tmux_name"
    if ! "$own_tmux/tmux" -V >/dev/null 2>&1; then
      [ -n "$tmux_for" ] || stop "Koi needs tmux first, and there is no ready-made one for $machine."
      get 'tmux 3.8a' '1 MB' tmux/tmux-builds "v3.8a/tmux-3.8a-$tmux_for.tar.gz" "$tmux_sum" "$work/tmux.tar.gz"
    fi
  fi

  # Both downloads are fine, so now they may take their place
  if [ -z "$python" ]; then
    tar -xzf "$work/python.tar.gz" -C "$work"; mv "$work/python" "$work/$python_name"; place "$python_name"
    python="$share/tools/$python_name/bin/python3"
    "$python" -I -c "$which_python" "$python" >/dev/null || stop "Koi's own Python doesn't run on this computer. Install Python 3.10 or newer, then run this again."
  fi
  if [ -f "$work/tmux.tar.gz" ]; then
    mkdir "$work/$tmux_name"; tar -xzf "$work/tmux.tar.gz" -C "$work/$tmux_name"; place "$tmux_name"
    "$own_tmux/tmux" -V >/dev/null || stop "Koi's own tmux doesn't run on this computer. Install tmux, then run this again."
  fi

  koi_files | "$python" -I -c 'import base64, io, sys, tarfile
tar = tarfile.open(fileobj=io.BytesIO(base64.b64decode(sys.stdin.buffer.read())))
tar.extractall(sys.argv[1], **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))' "$work/koi"
  KOI_PYTHON="$python" KOI_TMUX="$own_tmux" KOI_FROM="$from" KOI_VERSION="$version" "$python" -E "$work/koi/koi.py" setup
}

main "$@" </dev/null
