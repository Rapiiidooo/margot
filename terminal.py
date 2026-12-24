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
import time
from pathlib import Path

import register

# Where the official installers put a command, which the PATH of a server started elsewhere may lack.
BINS = (Path.home() / ".local" / "bin", Path("/opt/homebrew/bin"), Path("/usr/local/bin"))
AGENT = re.compile(r"[0-9a-f]{8}")
# A server started from a Claude session would hand that session's identity to its agents, and its terminal's habits to the page.
ENV = {k: v for k, v in os.environ.items() if not k.startswith(("CLAUDE", "TERM", "TMUX", "ITERM", "LC_TERMINAL"))}
ENV |= {"TERM": "xterm-256color", "COLORTERM": "truecolor"}
# Claude Code keeps a background session out of the shared checkout until it moves to a worktree, but the owner drives
# Margot's agents from the page as from a terminal, and their work, and their trackers' closing, is in that checkout.
IN_PLACE = json.dumps({"worktree": {"bgIsolation": "none"}})
LOCAL_SETTINGS = Path(".claude") / "settings.local.json"
# What a view keeps of its agent's drawing while no page reads it, for the page that comes back.
KEPT_BYTES = 4 << 20
# Safari holds the end of a stream back until more comes: an empty byte this long after a drawing brings it, which the page drops.
NUDGE, NUDGE_S = b"\0", 0.04
PASTE = "\x1b[200~"  # What opens one, for an agent.
# The view that sized each agent last, for which Claude Code draws it, and how long it takes to see a change.
_sized, RESIZED_S = {}, 0.1
# `preexec_fn` may deadlock in a threaded server, so the child takes its terminal itself.
TAKE_TERMINAL = "import os, sys; os.login_tty(0); os.execv(sys.argv[1], sys.argv[1:])"


# Files the owner hands an agent, kept a day in a folder of theirs alone.
HANDED = register.REGISTER.with_name("handed")
HANDED_S = 86400
HANDED_MAX = 50 << 20


def keep(name, data):
    """Keeps a file pasted or dropped on an agent's view and returns its path, which a terminal would type for it."""
    HANDED.mkdir(mode=0o700, parents=True, exist_ok=True)
    for old in HANDED.iterdir():
        if time.time() - old.stat().st_mtime > HANDED_S:
            old.unlink(missing_ok=True)
    stem = re.sub(r"[^\w-]+", "-", Path(name).stem).strip("-")[:60] or "pasted"
    suffix = re.sub(r"[^\w.]", "", Path(name).suffix)[:10]
    file = HANDED / f"{secrets.token_hex(4)}-{stem}{suffix}"
    file.write_bytes(data)
    return str(file)


class Refused(Exception):
    """What Claude Code or tmux answered instead of doing what the board asked."""


class Untrusted(Refused):
    """Claude Code's refusal of a folder whose trust prompt was never accepted, which only the owner may accept."""

    def __init__(self, said, folder):
        super().__init__(said)
        self.folder = folder


UNTRUSTED = (re.compile(r"Run `claude` in (.+?) once and accept"), re.compile(r"Added folder not trusted: (.+?)\. Leave out"))


def refusal(said):
    found = next((one for pattern in UNTRUSTED if (one := pattern.search(said))), None)
    return Untrusted(said, found[1]) if found else Refused(said)


def keep_in_place(folder):
    """Writes IN_PLACE into a folder's local settings, which Claude Code reads live, for the sessions started there without it. An owner's own choice stays."""
    file = Path(folder) / LOCAL_SETTINGS
    try:
        kept = json.loads(file.read_text()) if file.exists() else {}
        worktree = kept.setdefault("worktree", {})
        if "bgIsolation" in worktree:
            return
        worktree["bgIsolation"] = "none"
        file.parent.mkdir(exist_ok=True)
        draft = file.with_name(f".{file.name}.tmp")
        draft.write_text(json.dumps(kept, ensure_ascii=False, indent=2) + "\n")
        draft.replace(file)
    except (OSError, ValueError, AttributeError, TypeError) as error:
        print(f"{file}: {error!r}", file=sys.stderr)


def find(name):
    """A command's path, looked for at each use so that one installed while Margot runs needs no restart, or its bare name when it is nowhere."""
    return shutil.which(name) or next((str(one / name) for one in BINS if os.access(one / name, os.X_OK)), name)


def claude(root, *args):
    try:
        done = subprocess.run([find("claude"), *args], cwd=root, env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise Refused(str(error)) from error
    if done.returncode:
        raise refusal((done.stderr or done.stdout).strip())
    return done.stdout


def start(folder, name, pace, prompt="", role="", reach=()):
    """Opens a session and returns its id, which outlives `/clear` and a stop. `reach` names the other folders it may edit, and a pace's `settings` a provider to run its model, which takes no effort."""
    more = [*(["--append-system-prompt", role] if role else []), *([prompt] if prompt else [])]
    effort = ["--effort", pace["effort"]] if pace.get("effort") else []
    said = claude(folder, "--bg", "--settings", pace.get("settings") or IN_PLACE, *(arg for one in reach for arg in ("--add-dir", str(one))), "--model", pace["model"], *effort, f"--name={name}", *more)
    found = re.search(rf"claude attach ({AGENT.pattern})", said)
    if not found:
        raise refusal(said.strip())
    return found[1]


def exists(root, agent):
    """Whether Claude Code still holds the conversation of an agent, stopped or not."""
    return any(one.get("id") == agent for one in json.loads(claude(root, "agents", "--json", "--all")))


def conversations(root):
    """The conversation that each agent of Claude Code holds now, stopped or not, by the agent."""
    return {one["id"]: one["sessionId"] for one in json.loads(claude(root, "agents", "--json", "--all")) if one.get("id") and one.get("sessionId")}


def stop(root, agent):
    claude(root, "stop", agent)


def remove(root, agent):
    """Takes a stopped agent off Claude Code's list, its conversation left to `claude --resume`; Claude keeps one whose worktree holds unsaved work."""
    try:
        claude(root, "rm", agent)
    except Refused:
        pass


def view(agent):
    return [find("claude"), "attach", agent]


class Screen:
    """One view of an agent, which keeps drawing while no page reads it. Closing it leaves the agent running."""

    def __init__(self, agent, command, cols, rows, folder=None):
        self.id = secrets.token_hex(8)
        self.agent = agent
        self.lock = threading.Lock()
        self.open = True
        self.drawn, self.dropped, self.ended = bytearray(), 0, False
        self.changed = threading.Condition()
        self.readers, self.left = 0, time.time()
        self.sizing, self.fitted = threading.Lock(), None
        self.fd, end = pty.openpty()
        self.resize(cols, rows)
        self.process = subprocess.Popen([sys.executable, "-c", TAKE_TERMINAL, *command], stdin=end, stdout=end, stderr=end, env=ENV, cwd=folder)
        os.close(end)
        self.reading = threading.Thread(target=self.read, daemon=True)
        self.reading.start()

    @property
    def size(self):
        """How many bytes the agent has drawn since the view opened."""
        return self.dropped + len(self.drawn)

    def read(self):
        while True:
            try:
                data = os.read(self.fd, 65536)
            except OSError:
                data = b""
            with self.changed:
                if not data:
                    self.ended, self.left = True, time.time()
                    self.changed.notify_all()
                    return
                self.drawn += data.replace(NUDGE, b"")
                if len(self.drawn) > KEPT_BYTES:
                    cut = len(self.drawn) - KEPT_BYTES
                    del self.drawn[:cut]
                    self.dropped += cut
                self.changed.notify_all()

    def has(self, at):
        """Whether the view still holds what it drew from byte `at` on."""
        with self.changed:
            return self.dropped <= at <= self.size

    def resize(self, cols, rows):
        self.shape = min(max(int(cols), 20), 500), min(max(int(rows), 5), 500)
        with self.sizing:
            self.fit(*self.shape)

    def fit(self, cols, rows):
        with self.lock:
            if self.open and self.fitted != (cols, rows):  # The agent hears of a change alone.
                fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, cols, 0, 0))
                self.fitted, _sized[self.agent] = (cols, rows), self.id

    def take(self):
        """Sizes the agent for this view, which the owner uses, after another has sized it, as on their phone: a change it hears of, then the size."""
        with self.sizing:
            if _sized.get(self.agent) != self.id:
                cols, rows = self.shape
                self.fit(cols, rows - 1)
                time.sleep(RESIZED_S)
                self.fit(*self.shape)

    def type(self, text, used=False):
        """Types a text, of the owner's hand when the view is `used`, or of the terminal's own when it answers the agent."""
        if used:
            self.take()
        data = text.encode()
        with self.lock:
            while data and self.open:
                data = data[os.write(self.fd, data):]

    def stream(self, client, send, at=0):
        """Sends what the agent draws from byte `at` on, until the page leaves or the view ends."""
        with self.changed:
            self.readers += 1
        nudged = True
        try:
            while True:
                with self.changed:
                    self.changed.wait_for(lambda: self.size > at or self.ended, timeout=1 if nudged else NUDGE_S)
                    data = bytes(self.drawn[max(at - self.dropped, 0):])
                    at, ended = self.size, self.ended
                if select.select([client], [], [], 0)[0]:  # The page sends nothing more on this connection: it has left.
                    return
                if data:
                    send(data)
                    nudged = False
                elif ended:
                    return
                elif not nudged:
                    send(NUDGE)
                    nudged = True
        finally:
            with self.changed:
                self.readers -= 1
                self.left = time.time()

    def close(self):
        # Killed first: a write the agent never reads would otherwise hold the lock.
        self.process.kill()
        self.process.wait()
        self.reading.join(2)
        with self.lock:
            self.open = False
            os.close(self.fd)
