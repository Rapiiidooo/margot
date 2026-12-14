#!/usr/bin/env python3
"""Margot: one local page per workspace, with its releases, its tasks and the agents that work on them."""
import json
import os
import re
import secrets
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import hosted
import terminal
from workspace import Workspace

HERE = Path(__file__).resolve().parent
REGISTER = Path(os.environ.get("MARGOT_REGISTER") or Path.home() / ".config" / "margot" / "workspaces.json")
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 4790
# Read once, so that an open page reloads on a restart and never on a half-written edit.
PAGE = (HERE / "index.html").read_text()
FILES = {f"/{name}": (kind, (HERE / "vendor" / name).read_bytes()) for name, kind in {"xterm.css": "text/css", "xterm.js": "text/javascript", "addon-fit.js": "text/javascript", "addon-unicode11.js": "text/javascript"}.items()}
PAGE_VERSION = secrets.token_hex(6)  # One per start: the agent a page shows goes with the server that opened it.
VIEWS = ("releases", "tasks")


def load():
    found = {}
    for folder in json.loads(REGISTER.read_text()):
        try:
            one = Workspace(folder)
            found[one.id] = one
        except (OSError, ValueError, KeyError) as error:
            print(f"{folder}: {error!r}", file=sys.stderr)
    return found


WORKSPACES = load()
_screens = {}


def state(workspace):
    """A workspace's state, and for each of them how many agents wait for the owner."""
    waiting = {one.id: sum(a["status"] == "waiting" for a in one.agents()) for one in WORKSPACES.values()}
    return json.dumps({**workspace.state(), "waiting": waiting, "page": PAGE_VERSION}).encode()


def page(workspace):
    known = {**workspace.page(), "all": [{"id": one.id, "name": one.name, "mark": one.mark, "icon": one.icon, "color": one.color} for one in WORKSPACES.values()]}
    return PAGE.replace("/*WORKSPACE*/ null", json.dumps(known).replace("</", "<\\/"), 1).encode()


def on_screen(name, act):
    """Passes the page's keys or size to a screen. False when it has closed."""
    try:
        act(_screens[name])
    except (KeyError, OSError):
        return False
    return True


class Handler(BaseHTTPRequestHandler):
    def is_local(self):
        # Another site's page could otherwise reach this server under its own name.
        return self.headers.get("Host") in (f"127.0.0.1:{PORT}", f"localhost:{PORT}")

    def route(self):
        """The workspace an address names, or None, and the rest of the address."""
        first, _, rest = self.path.removeprefix("/").partition("/")
        return (WORKSPACES[first], rest) if first in WORKSPACES else (None, self.path.removeprefix("/"))

    def do_POST(self):
        # Any site may post here: only Margot's own page names this origin.
        if not self.is_local() or self.headers.get("Origin") != f"http://{self.headers['Host']}":
            return self.send_error(403)
        at, path = self.route()
        if not at:
            return self.send_error(404)
        actions = {
            "add": lambda a: at.add(a["project"], a["text"], a["column"]),
            "move": lambda a: at.move(a["key"], a["column"], a.get("before")),
            "arrange": lambda a: at.arrange(a["columns"]),
            "rename": lambda a: at.rename(a["column"], a["label"]),
            "close": lambda a: at.close(a["key"]),
            "agent/open": lambda a: at.open_agent(a["key"]),
            "agent/renew": lambda a: at.open_agent(a["key"], renew=True),
            "agent/pace": lambda a: at.set_pace(a["name"], a["value"]),
            "agent/stop": lambda a: at.stop_agent(a["agent"]),
            "agent/close": lambda a: at.close_agent(a["agent"]),
        }
        screens = {
            "screen/type": lambda a: on_screen(a["screen"], lambda s: s.type(a["text"])),
            "screen/size": lambda a: on_screen(a["screen"], lambda s: s.resize(a["cols"], a["rows"])),
        }
        try:
            asked = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length", 0)), 1_000_000)))
            if path == "screen":
                return self.show(at, asked["agent"], asked["cols"], asked["rows"])
            if path in screens:
                return self.answer(b"", "text/plain") if screens[path](asked) else self.send_error(409)
            if path not in actions:
                return self.send_error(404)
            done = actions[path](asked)
        except terminal.Refused as refusal:
            return self.answer(str(refusal).encode(), "text/plain; charset=utf-8", 502)
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_error(400)
        return self.answer(state(at), "application/json") if done else self.send_error(409)

    def show(self, at, agent, cols, rows):
        """Streams an agent's terminal for as long as the page reads it."""
        if not at.knows(agent):
            return self.send_error(409)
        screen = terminal.Screen((hosted if hosted.owns(agent) else terminal).view(agent), cols, rows)
        _screens[screen.id] = screen
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Screen", screen.id)
            self.end_headers()
            screen.stream(self.connection, self.wfile.write)
        except ConnectionError:
            pass
        finally:
            del _screens[screen.id]
            screen.close()

    def do_GET(self):
        if not self.is_local():
            return self.send_error(403)
        if self.path in FILES:
            kind, body = FILES[self.path]
            return self.answer(body, kind)
        at, path = self.route()
        if at and path == "state.json":
            return self.answer(state(at), "application/json")
        if path in ("", *VIEWS):
            # Without a workspace in the address, the one opened last, which the page names in a cookie.
            last = re.search(r"workspace=([a-z0-9-]+)", self.headers.get("Cookie", ""))
            at = at or WORKSPACES.get(last[1] if last else "") or next(iter(WORKSPACES.values()))
            return self.answer(page(at), "text/html; charset=utf-8")
        self.send_error(404)

    def answer(self, body, kind, status=200):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")  # A framed page would lend its clicks to another site.
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    if not WORKSPACES:
        sys.exit("Margot has no workspace yet: margot new <name> makes one.")
    try:
        os.setsid()  # Started by the command, it outlives the terminal or the session that called it.
    except PermissionError:
        pass
    ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
