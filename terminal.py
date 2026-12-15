"""Claude Code's background sessions, and the pseudo-terminals that show an agent in the page."""
import fcntl
import json
import os
import pty
import re
import secrets
import select
import shutil
import struct
import subprocess
import sys
import termios
import threading
from pathlib import Path

CLAUDE = shutil.which("claude") or str(Path.home() / ".local" / "bin" / "claude")
AGENT = re.compile(r"[0-9a-f]{8}")
# A server started from a Claude session would hand that session's identity to its agents, and its terminal's habits to the page.
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "TERM", "TMUX", "ITERM", "LC_TERMINAL"))}
ENV |= {"TERM": "xterm-256color", "COLORTERM": "truecolor"}
# `preexec_fn` may deadlock in a threaded server, so the child takes its terminal itself.
TAKE_TERMINAL = "import os, sys; os.login_tty(0); os.execv(sys.argv[1], sys.argv[1:])"


class Refused(Exception):
    """What Claude Code or tmux answered instead of doing what the board asked."""


def claude(root, *args):
    try:
        done = subprocess.run([CLAUDE, *args], cwd=root, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(str(error)) from error
    if done.returncode:
        raise Refused((done.stderr or done.stdout).strip())
    return done.stdout


def start(folder, name, pace, prompt="", role="", reach=()):
    """Opens a session and returns its id, which outlives `/clear` and a stop. `reach` names the other folders it may edit."""
    more = [*(["--append-system-prompt", role] if role else []), *([prompt] if prompt else [])]
    said = claude(folder, "--bg", *(arg for one in reach for arg in ("--add-dir", str(one))), "--model", pace["model"], "--effort", pace["effort"], f"--name={name}", *more)
    found = re.search(rf"claude attach ({AGENT.pattern})", said)
    if not found:
        raise Refused(said.strip())
    return found[1]


def exists(root, agent):
    """Whether Claude Code still holds the conversation of an agent, stopped or not."""
    return any(one.get("id") == agent for one in json.loads(claude(root, "agents", "--json", "--all")))


def stop(root, agent):
    claude(root, "stop", agent)


def view(agent):
    return [CLAUDE, "attach", agent]


class Screen:
    """One view of an agent. Closing it leaves the agent running."""

    def __init__(self, command, cols, rows):
        self.id = secrets.token_hex(8)
        self.lock = threading.Lock()
        self.open = True
        self.fd, end = pty.openpty()
        self.resize(cols, rows)
        self.process = subprocess.Popen([sys.executable, "-c", TAKE_TERMINAL, *command], stdin=end, stdout=end, stderr=end, env=ENV)
        os.close(end)

    def resize(self, cols, rows):
        size = struct.pack("HHHH", min(max(int(rows), 5), 500), min(max(int(cols), 20), 500), 0, 0)
        with self.lock:
            if self.open:
                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, size)

    def type(self, text):
        data = text.encode()
        with self.lock:
            while data and self.open:
                data = data[os.write(self.fd, data):]

    def stream(self, client, send):
        """Sends what the agent draws until the page leaves or the view ends."""
        while True:
            ready = select.select([self.fd, client], [], [])[0]
            if client in ready:  # The page sends nothing more on this connection: it has left.
                return
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                return
            if not data:
                return
            send(data)

    def close(self):
        # Killed first: a write the agent never reads would otherwise hold the lock.
        self.process.kill()
        self.process.wait()
        with self.lock:
            self.open = False
            os.close(self.fd)
