#!/usr/bin/env bash
# Installs Margot in ~/margot, or brings up to date the one that is here:  curl -fsSL https://margot.life/install.sh | bash
# MARGOT_HOME is another folder for it. Only Tailscale asks for a password, once you agree, on a computer without a screen.
set -euo pipefail

stop() {
  echo "$1" >&2
  exit 1
}

# The way this computer installs what is missing, for its owner to run.
how() {
  if [ "$(uname)" = Darwin ]; then
    echo "brew install $1"
  elif command -v apt-get >/dev/null; then
    echo "sudo apt-get install -y $1"
  elif command -v dnf >/dev/null; then
    echo "sudo dnf install -y $1"
  elif command -v pacman >/dev/null; then
    echo "sudo pacman -S $1"
  else
    echo "with your system's packages: $1"
  fi
}

main() {
  local from=${MARGOT_FROM:-https://github.com/Rapiiidooo/margot.git} bin=$HOME/.local/bin later="put a later python3 first in your PATH" link home
  # The Margot that is here, wherever its owner put it.
  link=$(command -v margot || echo "$bin/margot")
  home=$(dirname "$(readlink -f "$link" || echo /none)")
  [ -e "$home/margot.py" ] || home=$HOME/margot
  home=${MARGOT_HOME:-$home}
  [ "$(uname)" != Darwin ] || later=$(how python3)
  command -v git >/dev/null || stop "Margot needs Git first: $(how git)"
  command -v python3 >/dev/null || stop "Margot needs Python 3.11 or later first: $(how python3)"
  python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || stop "Margot needs Python 3.11 or later, and $(command -v python3) is $(python3 -V | cut -d' ' -f2): $later"
  if [ -e "$home/.git" ] && [ -e "$home/margot.py" ]; then
    git -C "$home" pull -q --ff-only || stop "$home has changes of its own: bring it up to date yourself, with git pull there."
  elif [ -e "$home" ]; then
    stop "$home is there already, and is not Margot: choose another folder with MARGOT_HOME."
  else
    git clone -q "$from" "$home"
  fi
  home=$(cd "$home" && pwd)
  # Its tasks and its log are nobody else's to read on a computer with several accounts.
  chmod go= "$home"
  [ "$link" -ef "$home/margot" ] || { mkdir -p "$bin" && ln -sfn "$home/margot" "$bin/margot"; }
  "$home/margot" restart >/dev/null
  echo "Margot is installed in $home."
  command -v tmux >/dev/null || echo "Codex and Antigravity also need tmux: $(how tmux)"
  command -v margot >/dev/null || echo "In this terminal, call it $bin/margot. The next ones find it as margot once $bin is in their PATH."
  # The terminal is asked, as this script may come by the input.
  if { : </dev/tty; } 2>/dev/null; then
    "$home/margot" </dev/tty || echo "margot goes on from there."
  else
    "$home/margot"
  fi
}

# Read whole before anything runs, as the network may cut it short.
main "$@"
