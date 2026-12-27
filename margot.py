#!/usr/bin/env python3
"""Margot: one local page per workspace, with its releases, its tasks and the agents that work on them."""
import contextlib
import errno
import gzip
import http.client
import io
import json
import os
import random
import re
import secrets
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import dictation
import door
import hosted
import key
import link
import media
import others
import phone
import register
import setup
import talk
import terminal
import updates
from workspace import Workspace, load

HERE = Path(__file__).resolve().parent
REGISTER = register.REGISTER
PORT = int(sys.argv[1]) if len(sys.argv) > 1 else 4790
# Read once, so that an open page reloads on a restart and never on a half-written edit.
PAGE = (HERE / "index.html").read_text()
FILES = {f"/{name}": (kind, (HERE / "vendor" / name).read_bytes()) for name, kind in {"xterm.css": "text/css", "xterm.js": "text/javascript", "addon-fit.js": "text/javascript", "addon-unicode11.js": "text/javascript"}.items()}
KEY = key.read()
# Named by its port, as one browser may hold the keys of two servers of this computer.
COOKIE = f"margot-{PORT}={key.seen(KEY)}"
# What the page may load and run: a script of Margot's own, and never one that a title, a branch or a run would bring. The sound of a dictation goes through one that the page writes.
POLICY = "default-src 'none'; script-src 'nonce-{}' blob:; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; connect-src 'self'; manifest-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'"
OTHERS = others.known()
PAGE_VERSION = secrets.token_hex(6)  # One per start: the agent a page shows goes with the server that opened it.
VIEWS = ("ci", "releases", "tasks", "media")
READINGS = ("state.json", "setup.json", "ci.json", "search.json", "page.json")
NAME_MAX = 40
# The workspace a first start makes, so that the page opens on its setup.
FIRST = "Home"
# A view that no page reads is kept for a page that comes back to it, each costing a process of about 100 MB.
KEPT_VIEWS, KEPT_S = 6, 600


WORKSPACES = load()
_screens = {}
_screening = threading.Lock()


def prune(name=None):
    """Closes the view named, and the views no page has read for a while or beyond the few kept."""
    with _screening:
        # A page that lets a view go may still be read by it for a second. A setup's installer or download runs to its end, read or not, and what a setup said last waits for a phone that was away.
        idle = sorted((one for one in _screens.values() if not one.readers and one.id != name and (one.ended or not one.agent.startswith(("setup:install:", "setup:pull:")))), key=lambda one: one.left)
        gone = [one for one in _screens.values() if one.id == name] + [one for one in idle if one.ended and not one.agent.startswith("setup:") or time.time() - one.left > KEPT_S]
        kept = [one for one in idle if one not in gone]
        gone += kept[: max(len(kept) - KEPT_VIEWS, 0)]
        for one in gone:
            del _screens[one.id]
    for one in gone:
        one.close()
    return bool(gone)


def ended(agents, done):
    """After these conversations end, closes their views, which would otherwise attach to them again."""
    if done and agents:
        with _screening:
            gone = [one for one in _screens.values() if one.agent in agents]
            for one in gone:
                del _screens[one.id]
        for one in gone:
            one.close()
    return done


def state(workspace):
    """A workspace's state, and what the menu shows of them all."""
    prune()
    return json.dumps({**workspace.state(), "media": media.listed(workspace.id), "loaded": loaded(), **around(), "page": PAGE_VERSION}).encode()


def own():
    """The workspaces of this computer, as the menu shows them."""
    return [{"id": one.id, "name": one.name, "mark": one.mark, "icon": one.icon, "color": one.color} for one in WORKSPACES.values()]


def every():
    """Those of every computer."""
    return own() + [{**one, "away": other.away} for other in OTHERS.values() for one in other.look().all]


def running():
    """The agents of this computer: how many of each workspace wait for the owner, and those that the pages of the others list."""
    agents = {at: at.agents() for at in WORKSPACES.values()}
    cards = {(at.id, agent) for at in agents for agent in at.read("agents.json").values()}
    # One that works in the folders of two workspaces is listed where its card is, which comes last here.
    lives = sorted(({**one, "in": at.id} for at, its in agents.items() for one in at.lives(its)), key=lambda one: (one["in"], one["id"]) in cards)
    return {
        "waiting": {at.id: sum(one["status"] == "waiting" for one in its) for at, its in agents.items()},
        "lives": list({one["id"]: one for one in lives}.values()),
    }


def around():
    """What the page shows of every computer beside a workspace: the menu, the agents and who of them waits for the owner, and which computer an update is there for."""
    here = running()
    return {
        "all": every(),
        "waiting": here["waiting"] | {id: count for other in OTHERS.values() for id, count in other.waiting.items()},
        "lives": here["lives"] + [one for other in OTHERS.values() for one in other.lives],
        "updates": [{"on": name, **one} for name, one in [("", updates.look()), *((other.name, other.update) for other in OTHERS.values())] if one["behind"]],
        "phones": door.shown() if link.ON else [],
        "tailscale": bool(phone.ON),
        "relay": link.trouble(),
    }


def loaded():
    """The local models in memory, each with the agents at work on it, in any workspace, and the title of their task."""
    return [{**one, "agents": {agent: title for at in WORKSPACES.values() for agent, title in at.at_work(f"ollama/{one['name']}").items()}} for one in setup.loaded()]


def stop_model(model, agents):
    """Takes a local model out of the memory once those of `agents` at work on it are stopped, as their next step would load it again."""
    for at in WORKSPACES.values():
        for agent in at.at_work(f"ollama/{model}").keys() & set(agents):
            at.halt(agent)
    return setup.unload(model)


def tidy(name):
    return " ".join(str(name).split())[:NAME_MAX]


def create(name):
    """Makes a workspace in Margot's folder, as `margot new` does, and returns its id. None when the name gives no id, or is taken."""
    global WORKSPACES
    name = tidy(name)
    if not register.slug(name) or any(register.slug(one.name) == register.slug(name) for one in WORKSPACES.values()):
        return None
    folder = register.new(name)
    register.add(folder)
    one = Workspace(folder)
    WORKSPACES = {**WORKSPACES, one.id: one}  # A new dict, as other threads may be going through the old one.
    return one.id


def page(facts, computer):
    """The page of a workspace of any computer, drawn by this one, which whoever asks calls `computer`, and which writes down what is dictated."""
    known = {**facts, "all": every(), "dictation": dictation.ENGINE, "computer": computer}
    return PAGE.replace("/*WORKSPACE*/ null", json.dumps(known).replace("<", "\\u003c"), 1).encode()


def on_screen(name, act):
    """Passes the page's keys or size to a screen. False when it has closed."""
    try:
        act(_screens[name])
    except (KeyError, OSError):
        return False
    return True


class Handler(BaseHTTPRequestHandler):
    # What the owner's phone knows this computer by, which Tailscale and a relay may each say in their own way.
    known = phone.ON or link.ON
    files = FILES | phone.dressed(known)
    # What the address of an icon calls the code that it was added with.
    icon = "code"

    def origin(self):
        """The origin of the owner's own page, on this computer or on their phone, or None when the request is anyone else's."""
        host = self.headers.get("Host")
        # Tailscale marks what it passes, whatever host the request names: only its word on who asks counts then.
        if self.is_passed():
            return phone.origin(host, self.headers.get("Tailscale-User-Login"))
        # Another site's page could otherwise reach this server under its own name.
        return f"http://{host}" if host in (f"127.0.0.1:{PORT}", f"localhost:{PORT}") else None

    def is_passed(self):
        return "X-Forwarded-Host" in self.headers or "X-Forwarded-For" in self.headers

    def holds_key(self):
        """Whether the page asks, which adds the key to its requests: the headers above are anyone's to write, on this computer."""
        return key.same(self.headers.get("X-Margot-Key", ""), KEY)

    def has_entered(self):
        """Whether a browser that has the key asks, for what it opens without the page's help: the page itself and its media."""
        return any(key.same(one.strip(), COOKIE) for one in self.headers.get("Cookie", "").split(";"))

    def size(self):
        """How long the body is said to be, 0 for what is no length, which anyone may write."""
        said = self.headers.get("Content-Length", "")
        return int(said) if re.fullmatch(r"[0-9]{1,18}", said) else 0

    def body(self, most):
        part = self.rfile.read(min(self.size(), most))
        self.taken = len(part)
        if self.taken < min(self.size(), most):  # Whoever asks was cut in the middle of it, as one who is turned away is.
            raise ConnectionError("this order was cut")
        return part

    def guest(self):
        """Which of those that the door of a relay lets in asks, or None by any other way."""
        return None

    def enter(self, asked):
        """Gives the key to a browser that brings a code, or the page that asks for one."""
        code, icon, to = (urllib.parse.parse_qs(asked).get(name, [""])[0] for name in ("code", "icon", "to"))
        if (code or icon) and key.served(code or icon, self.guest()):
            return self.open_page(key.entered(to, KEY), keyed=True)
        if (code or icon) and self.command == "GET" and self.has_entered():  # An icon always opens with the code it was added with.
            return self.go(key.inner(to))
        if self.comes_back():
            return self.open_page(key.entered(to, KEY))
        return self.lock(to, wrong=bool(code))

    def comes_back(self):
        """Whether a browser that has lost the key still has what brings it again. None has on this computer, whose other ports are sent its cookies too."""
        return False

    def lock(self, path, wrong=False):
        """Answers a browser that has no key."""
        return self.answer(key.locked(path, wrong), "text/html; charset=utf-8", 401)

    def open_page(self, page, status=200, keyed=False):
        """Sends a page to a browser that has the key, or its cookie at least, whose cookies start their year again."""
        return self.answer(page, "text/html; charset=utf-8", status, more=[("Set-Cookie", one) for one in self.cookies(keyed)])

    def cookies(self, _):
        return [f"{COOKIE}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Lax{'; Secure' if self.is_passed() else ''}"]

    def go(self, address, more=()):
        self.send_response(302)
        for name, value in (("Location", address), ("Content-Length", "0"), *more):
            self.send_header(name, value)
        self.end_headers()

    def route(self):
        """The workspace an address names, or None, and the rest of the address."""
        first, _, rest = self.path.removeprefix("/").partition("/")
        name, _, id = first.partition(".")
        if name in OTHERS and others.ID.fullmatch(id):
            return others.Place(OTHERS[name], id), rest
        return (WORKSPACES[first], rest) if first in WORKSPACES else (None, self.path.removeprefix("/"))

    def do_POST(self):
        # Any site may post here: only Margot's own page names this origin.
        origin = self.origin()
        if origin and self.path == key.DOOR:
            return self.enter(self.body(4096).decode(errors="replace"))
        if not origin or self.headers.get("Origin") != origin:
            return self.send_error(403)
        if not self.holds_key():
            return self.send_error(401)
        if self.path == f"{key.DOOR}/code":
            return self.answer(key.new_code(by=self.guest()).encode(), "text/plain")
        if self.path == f"{key.DOOR}/door":  # A phone is let in by the relay from this computer, never from another phone.
            return self.send_error(403) if self.is_passed() else self.answer(key.new_code(door=True).encode(), "text/plain")
        if self.path == f"{key.DOOR}/again":
            return self.open_page(b"", keyed=True)
        at, path = self.route()
        if not at:
            return self.send_error(404)
        if isinstance(at, others.Place) and not path.startswith("dictate"):
            return self.pass_on(at, path)
        actions = {
            "add": lambda a: at.add(a["project"], a["text"], a["column"]),
            "move": lambda a: at.move(a["keys"], a["column"], a.get("before")),
            "arrange": lambda a: at.arrange(a["columns"]),
            "rename": lambda a: at.rename(a["column"], a["label"]),
            "workspace/rename": lambda a: at.call(tidy(a["name"])),
            "column/add": lambda a: at.add_column(a["label"], a.get("restore"), a.get("after")),
            "column/remove": lambda a: at.remove_column(a["column"]),
            "column/sort": lambda a: at.sort_column(a["column"]),
            "close": lambda a: ended(at.only(a["keys"]), at.close(a["keys"])),
            "task/rename": lambda a: at.rename_task(a["key"], a.get("text"), a.get("project")),
            "agent/open": lambda a: at.open_agent(a["keys"], a.get("subject", ""), asked=a.get("pace")),
            "agent/renew": lambda a: at.open_agent(a["keys"], a.get("subject", ""), renew=True, asked=a.get("pace")),
            "agent/pace": lambda a: at.set_pace(a["name"], a["value"]),
            "agent/stop": lambda a: at.stop_agent(a["agent"]),
            "agent/close": lambda a: ended({a["agent"]}, at.close_agent(a["agent"])),
            "agent/task": lambda a: at.adopt(a["agent"], a["text"], "wip"),
            "media/remove": lambda a: media.remove(at.id, a["ids"]),
            # A phone would open a window on a screen that nobody looks at.
            "media/reveal": lambda a: not self.is_passed() and setup.has_screen() and media.reveal(at.id, a["ids"]),
            "local/stop": lambda a: stop_model(a["model"], a["agents"]),
            "local/play": lambda a: setup.load(a["model"]),
            "update": lambda a: updates.bring(),
            "phone/remove": lambda a: door.turn_away(a["id"]),
        }
        screens = {
            "screen/type": lambda a: on_screen(a["screen"], lambda s: (terminal.PASTE in a["text"] and hosted.leave_history(s.agent), s.type(a["text"], a.get("used")))),
            "screen/size": lambda a: on_screen(a["screen"], lambda s: s.resize(a["cols"], a["rows"])),
            "screen/close": lambda a: prune(a["screen"]),
            "dictate/stop": lambda a: dictation.stop(a["dictation"]),
        }
        try:
            if path == "screen/file":
                size = self.size()
                if not 0 < size <= terminal.HANDED_MAX:
                    return self.send_error(413)
                kept = terminal.keep(urllib.parse.unquote(self.headers.get("X-Name", "")), self.body(size))
                return self.answer(json.dumps({"path": kept}).encode(), "application/json")
            if path == "dictate/audio":
                audio = self.body(dictation.AUDIO_MAX)
                return self.answer(b"", "text/plain") if dictation.hear(self.headers.get("X-Dictation", ""), audio) else self.send_error(409)
            asked = json.loads(self.body(1_000_000))
            if path == "workspace/new":
                made = create(asked["name"])
                return self.answer(json.dumps({"id": made}).encode(), "application/json") if made else self.answer(b"A workspace already has that name, or it has no letter or digit.", "text/plain; charset=utf-8", 409)
            if path == "search/said":
                return self.answer(json.dumps(talk.find(asked["agents"])).encode(), "application/json")
            if path == "screen":
                return self.show(at, asked["agent"], asked["cols"], asked["rows"], asked.get("screen"), asked.get("at", 0), asked.get("used"))
            if path == "trust":
                return self.trust(at, asked["folder"], asked["cols"], asked["rows"], asked.get("pace"))
            if path == "setup/run":
                return self.run_setup(asked)
            if path == "setup/provider":
                refused = setup.keep_provider(asked["name"], asked["url"], asked.get("key", ""), asked["models"], asked.get("was"))
                return self.answer(refused.encode(), "text/plain; charset=utf-8", 409) if refused else self.answer(json.dumps(setup.status(fresh=False)).encode(), "application/json")
            if path == "setup/provider/remove":
                setup.remove_provider(asked["id"])
                return self.answer(json.dumps(setup.status(fresh=False)).encode(), "application/json")
            if path == "dictate":
                return self.dictate(dictation.listen(asked["lang"], asked["rate"]))
            if path == "dictate/install":
                return self.dictate(dictation.install(asked["lang"]))
            if path in screens:
                return self.answer(b"", "text/plain") if screens[path](asked) else self.send_error(409)
            if path not in actions:
                return self.send_error(404)
            done = actions[path](asked)
        except terminal.Untrusted as refusal:
            return self.answer(json.dumps({"folder": refusal.folder, "text": str(refusal)}).encode(), "application/json", 428)
        except terminal.Refused as refusal:
            return self.answer(str(refusal).encode(), "text/plain; charset=utf-8", 502)
        except (ValueError, KeyError, TypeError, AttributeError):
            return self.send_error(400)
        return self.answer(state(at), "application/json") if done else self.send_error(409)

    def show(self, at, agent, cols, rows, name=None, start=0, used=False):
        """Streams an agent's terminal for as long as the page reads it: the view it names from byte `start` on, while the view holds it, or a new one."""
        prune()
        screen = _screens.get(name or "")
        if screen and screen.agent == agent and not screen.ended and screen.has(int(start)):
            screen.resize(cols, rows)
            if used:
                screen.take()
        elif at.knows(agent):
            screen, start = terminal.Screen(agent, (hosted if hosted.owns(agent) else terminal).view(agent), cols, rows), 0
            with _screening:
                _screens[screen.id] = screen
        else:
            return self.send_error(409)
        self.send_screen(screen, start)

    def trust(self, at, folder, cols, rows, pace=None):
        """Opens Claude Code in a folder whose trust prompt was never accepted, for the owner to answer it in the page, on the provider of the model the agent asks for, which needs no sign-in to Claude."""
        if not at.may_trust(folder) or not Path(folder).is_dir():
            return self.send_error(409)
        model = at.read_pace(asked=pace)["model"]
        command = [terminal.find("claude"), *(("--settings", setup.settings(model)["settings"]) if "/" in model else ())]
        screen = terminal.Screen(f"trust:{folder}", command, cols, rows, folder=folder)
        with _screening:
            _screens[screen.id] = screen
        self.send_screen(screen, 0)

    def run_setup(self, asked):
        """Runs what a button of the setup asks, an installer, a sign-in or a download, in a terminal the page shows, or says why it does not. A page that names the terminal it was cut from goes on there, or is told that it is over."""
        if asked.get("screen"):
            screen, start = _screens.get(asked["screen"]), int(asked.get("at", 0))
            if not screen or screen.ended and start == screen.size:
                return self.send_error(410)
            screen.resize(asked["cols"], asked["rows"])
            return self.send_screen(screen, start if screen.has(start) else screen.dropped)
        command = setup.command(asked["tool"], asked["act"], asked.get("model", ""), elsewhere=self.is_passed() or not setup.has_screen())
        if not command:
            said = "That is not a model's name as Ollama's library writes one, such as qwen3.5:9b." if asked["act"] == "pull" else "Margot does not run that here."
            return self.answer(said.encode(), "text/plain; charset=utf-8", 409)
        screen = terminal.Screen(f"setup:{asked['act']}:{asked['tool']}", command, asked["cols"], asked["rows"], folder=str(Path.home()))
        with _screening:
            _screens[screen.id] = screen
        self.send_screen(screen, 0)

    def begin(self):
        """Ends the head of an answer that comes by and by, until its connection closes. Gives what sends it."""
        self.send_header("Connection", "close")
        self.end_headers()
        return self.wfile.write

    def over(self):
        """Says that it has ended by itself, where a connection that is cut would look the same."""

    def send_screen(self, screen, start):
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Screen", screen.id)
            self.send_header("X-Screen-From", str(start))
            screen.stream(self.connection, self.begin(), int(start))
            self.over()
        except ConnectionError:
            pass

    def dictate(self, session):
        """Streams a dictation's or a download's events for as long as the page reads them."""
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Dictation", session.id)
            self.send_header("Connection", "close")
            self.end_headers()
            session.run(self.connection, self.wfile.write)
        except ConnectionError:
            pass

    def do_GET(self):
        if not self.origin():
            return self.send_error(403)
        if self.path in self.files:
            kind, body = self.files[self.path]
            return self.answer(body, kind)
        if self.path.partition("?")[0] == key.DOOR:
            return self.enter(self.path.partition("?")[2])
        manifest, _, code = self.path.partition("?code=")
        if manifest == "/manifest.json" and code:
            kind, body = self.files[manifest]
            return self.answer(json.dumps({**json.loads(body), **({"start_url": f"{key.DOOR}?{self.icon}={code}"} if key.is_code(code, by=self.guest()) else {})}).encode(), kind)
        if re.fullmatch(rf"{key.DOOR}/[0-9a-f]{{32}}", self.path):
            return self.answer(key.proof(KEY, self.path[-32:]).encode(), "text/plain")
        if code := re.fullmatch(rf"{key.DOOR}/([A-Z0-9]{{5}}-?[A-Z0-9]{{5}})", self.path):  # No shell takes this address for a pattern, as it would with a question mark.
            return self.enter(f"code={code[1]}")
        if self.path == f"{key.DOOR}/all":
            if not self.holds_key() and not key.served(self.headers.get("X-Margot-Code", ""), self.guest()):
                return self.send_error(401)
            return self.answer(json.dumps({"all": own(), **running(), "update": updates.look(), "key": KEY, "cookie": COOKIE, "computer": self.known.get("called") or socket.gethostname().partition(".")[0]}).encode(), "application/json")
        if not self.has_entered():
            return self.lock(self.path)
        at, path = self.route()
        if at and path in READINGS and not self.holds_key():
            return self.send_error(401)
        view, _, agent = path.partition("/")
        drawn = not path or view in VIEWS and "/" not in agent
        if isinstance(at, others.Place):
            return self.draw_there(at) if drawn else self.pass_on(at, path)
        if at and path == "page.json":
            return self.answer(json.dumps(at.page()).encode(), "application/json")
        if at and path == "state.json":
            return self.answer(state(at), "application/json")
        if at and path == "setup.json":
            with _screening:
                held = [one.id for one in _screens.values() if one.agent.startswith("setup:")]
            return self.answer(json.dumps({**setup.status(), "held": held}).encode(), "application/json")
        if at and path == "ci.json":
            return self.answer(json.dumps(at.ci()).encode(), "application/json")
        if at and path == "search.json":
            return self.answer(json.dumps({**at.search(), "media": media.listed(at.id)}).encode(), "application/json")
        if at and path.startswith("file/"):
            found = media.find(at.id, path.removeprefix("file/"))
            return self.send_file(*found) if found else self.send_error(404)
        if view == "images" and "/" not in agent:
            # The first name of Media, which an open page or a bookmark may still ask for.
            return self.go("/" + "/".join(filter(None, [at and at.id, "media", agent])))
        if drawn:
            # The page reads the view and the agent of its address by itself. Without a workspace in the address, the one opened last, which the page names in a cookie.
            last = re.search(r"workspace=([\w.-]+)", self.headers.get("Cookie", ""))
            last = last[1] if last else ""
            other = OTHERS.get(last.partition(".")[0]) if "." in last else None
            if not at and other and other.answers() and any(one["id"] == last for one in other.all):
                return self.go(f"/{last}")
            at = at or WORKSPACES.get(last) or next(iter(WORKSPACES.values()))
            return self.open_page(page(at.page(), self.known.get("called", "")))
        self.send_error(404)

    def draw_there(self, at):
        """The page of another computer's workspace: this Margot's own, on what that one says of it, as a page that it sent would run beside this one's key."""
        try:
            told = at.other.tell(f"/{at.id}/page.json") if at.other.answers() else {}
        except LookupError:
            return self.send_error(404)
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            told = {}
        if not told:
            return self.open_page(key.away(at.other.name, next(iter(WORKSPACES))), 502)
        if all(one["id"] != at.name for one in at.other.all):
            at.other.now()
        return self.open_page(page({**told, "id": at.name, "on": at.other.name}, self.known.get("called", "")))

    def pass_on(self, at, path):
        """Asks the Margot of another computer in the page's place, and passes its answer on. It lends that one's key to the page alone: a cookie opens there what it opens here."""
        size = self.size()
        if size > terminal.HANDED_MAX:
            return self.send_error(413)
        body = self.body(size) if self.command == "POST" else None
        sent = {one: self.headers[one] for one in ("Content-Type", "Range", "X-Name") if one in self.headers}
        try:
            if at.other.look().away:
                raise OSError("it did not answer a moment ago")
            with at.other.ask(self.command, f"/{at.id}/{path}", body, orders=self.holds_key(), **sent) as (said, held):
                kind = said.headers.get_content_type()
                if said.status in (200, 206) and others.passes(path, kind):
                    return self.pass_through(at.other, said, held, kind)
                if said.status == 401 or said.status < 400 and (said.status != 200 or kind != "application/json"):
                    raise OSError("it takes this computer for a stranger, or is no Margot")
                if kind == "text/plain":
                    return self.answer(said.read(others.SAID_MAX), "text/plain; charset=utf-8", said.status)
                if kind != "application/json":
                    return self.send_error(said.status)
                told = json.loads(said.read(others.SAID_MAX))
        except (OSError, ValueError, RecursionError, http.client.HTTPException):
            return self.answer(f"{at.other.name} does not answer.".encode(), "text/plain; charset=utf-8", 504)
        if path in ("workspace/new", "workspace/rename"):
            at.other.now()
        if isinstance(told, dict) and "id" in told:
            told["id"] = f"{at.other.name}.{told['id']}" if path == "workspace/new" and others.ID.fullmatch(str(told["id"])) else at.name
        if isinstance(told, dict) and "all" in told:
            told |= {**around(), "page": f"{PAGE_VERSION} {told.get('page')}"}
        self.answer(json.dumps(told).encode(), "application/json", said.status)

    def pass_through(self, other, said, held, kind):
        """Passes on what comes by and by, a terminal or a video, until its end or until the page has left, which nothing tells while an agent draws nothing. Its kind and its length are as read here: a browser could read theirs otherwise, and take what follows for a page."""
        self.send_response(said.status)
        self.send_header("Content-Type", kind)
        for one in ("Content-Range", "Accept-Ranges", "Cache-Control", "X-Screen", "X-Screen-From"):
            if (told := said.headers.get(one, "")) and told.isprintable():
                self.send_header(one, told)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'none'; sandbox")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        endless, over, whole = said.length is None, threading.Event(), False
        if endless:
            send = self.begin()
            held.settimeout(None)
        else:
            self.send_header("Content-Length", str(said.length))
            self.end_headers()
            send = self.wfile.write

        def watch():
            while not over.wait(1):
                if select.select([self.connection], [], [], 0)[0]:
                    return others.cut(held)

        if endless:
            threading.Thread(target=watch, daemon=True).start()
        try:
            while part := said.read1(1 << 16):
                send(part)
            whole = not said.length and not other.away
            if whole and endless:
                self.over()
        except (OSError, http.client.HTTPException):
            pass
        finally:
            over.set()
        if not whole:  # The page has to tell a view that was cut, which it joins again, from one that has closed.
            self.close_connection = True
            with contextlib.suppress(OSError):
                self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0))
                self.connection.close()

    def answer(self, body, kind, status=200, more=()):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if kind.startswith("text/html"):
            nonce = secrets.token_urlsafe(16)
            self.send_header("Content-Security-Policy", POLICY.format(nonce))
            body = body.replace(b"<script", f'<script nonce="{nonce}"'.encode())
        # A phone's network is slower than this computer.
        if len(body) > 1000 and self.is_passed() and "gzip" in self.headers.get("Accept-Encoding", ""):
            body = gzip.compress(body, 6)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")  # A framed page would lend its clicks to another site.
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Cross-Origin-Opener-Policy", "same-origin")
        self.send_header("Referrer-Policy", "same-origin")  # The page's address is nobody else's to know.
        self.send_header("X-Content-Type-Options", "nosniff")
        for name, value in more:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def send_file(self, file, kind):
        """Sends an image or a video, whole or the part asked for, without which Safari plays no video. Its address names it for good, so that a browser asks for it once, and no other site shows it."""
        size = file.stat().st_size
        asked = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
        first, last = asked.groups() if asked else ("", "")
        start = int(first) if first else max(size - int(last), 0) if last else 0
        end = min(int(last), size - 1) if first and last else size - 1
        if start > end:
            return self.send_error(416)
        self.send_response(206 if first or last else 200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(end - start + 1))
        self.send_header("Accept-Ranges", "bytes")
        if first or last:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Cache-Control", "private, max-age=31536000, immutable")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.end_headers()
        try:
            with file.open("rb") as source:
                source.seek(start)
                left = end - start + 1
                while left and (part := source.read(min(left, 1 << 20))):
                    self.wfile.write(part)
                    left -= len(part)
        except ConnectionError:  # A browser lets a video go as soon as it has enough of it.
            pass

    def version_string(self):
        return "Margot"

    def log_message(self, *args):
        pass


def wait(seconds):
    """Waits by the time of day, as the other clock stops while the computer sleeps: what was due by then comes within a minute."""
    end = time.time() + seconds
    for _ in range(int(seconds // 60) + 1):
        if time.time() < end:
            time.sleep(min(seconds, 60))


class Again(io.RawIOBase):
    """What the door has read of a connection, then the rest of it."""

    def __init__(self, came, line):
        self.came, self.line = came, line

    def readable(self):
        return True

    def readinto(self, room):
        if not self.came:
            return self.line.recv_into(room)
        part, self.came = self.came[:len(room)], self.came[len(room):]
        room[:len(part)] = part
        return len(part)


class Relayed(Handler):
    """What a phone asks through the relay once past the door, on connections that serve several times, as each new one takes three trips."""
    protocol_version = "HTTP/1.1"
    timeout = 60
    known = link.ON
    files = FILES | phone.dressed(known)
    # The door reads it first: an old one there is no code that someone types.
    icon = "icon"

    def __init__(self, line, came, server):
        self.came = came
        super().__init__(line, None, server)

    def setup(self):
        super().setup()
        self.rfile = io.BufferedReader(Again(self.came, self.connection))

    def begin(self):
        self.send_header("Transfer-Encoding", "chunked")
        super().begin()
        return lambda part: self.wfile.write(b"%x\r\n%b\r\n" % (len(part), part))

    def over(self):
        self.wfile.write(b"0\r\n\r\n")

    def origin(self):
        return link.ORIGIN if link.ORIGIN == f"https://{self.headers.get('Host')}" else None

    def is_passed(self):
        return True

    def guest(self):
        return self.server.guests.get(self.connection, ("",))[0]

    def back(self):
        # Safari clears what a page keeps after a week without a visit, the key with it, and no cookie that no script can read.
        return f"__Host-margot-back={key.back(KEY, self.guest())}"

    def comes_back(self):
        return any(key.same(one.strip(), self.back()) for one in self.headers.get("Cookie", "").split(";"))

    def cookies(self, keyed):
        # Never for the other cookie alone, which this computer's own page has too, and sends to its other ports.
        return [*super().cookies(keyed), *([f"{self.back()}; {door.KEPT_BY}"] if keyed or self.comes_back() else [])]

    def body(self, most):
        part = super().body(most)
        if not self.server.still_in(self.connection):  # Turned away while it was still speaking.
            raise ConnectionError("whoever asked is no longer let in")
        return part

    def send_error(self, code, message=None, explain=None):
        if code != 431:
            return super().send_error(code, message, explain)
        # Read to its end, as an answer given before may be lost.
        while self.rfile.readline(1 << 16) not in (b"\r\n", b""):
            pass
        self.go(key.inner(self.path), (("Clear-Site-Data", door.FORGET), ("Connection", "close")))

    def parse_request(self):
        # Whoever was turned away since the last request has no other.
        self.close_connection = True
        if not self.server.still_in(self.connection) or not super().parse_request():
            return False
        if self.origin() and (door.known(self.headers.get("Cookie", "")) or ("",))[0] != self.guest():
            # A browser that has lost its pass goes back to the door, which it would meet in the middle of a page otherwise, by its next connection.
            self.close_connection = True
            self.go(key.inner(self.path), (("Connection", "close"),))
            return False
        return True

    def handle_one_request(self):
        self.taken, self.headers = 0, {}
        super().handle_one_request()
        # What was left of a body would be read as the next request, which another site may have written.
        if "Transfer-Encoding" in self.headers or self.headers.get("Content-Length", "0") != str(self.taken):
            self.close_connection = True


class Server(ThreadingHTTPServer):
    request_queue_size = 128  # The five of http.server let connections drop, and a tab of videos opens more at once.

    def handle_error(self, request, client):
        if not isinstance(sys.exc_info()[1], ConnectionError):  # Whoever hangs up would fill the log.
            super().handle_error(request, client)


class Server6(Server):
    address_family = socket.AF_INET6


class Bridge(Server):
    """The server of what the relay brings, which holds no port: its connections come from inside. Whoever has not passed the door has one for 15 s in all, and they have 32 together: the relay's other places stay free for the owner's phones."""
    STRANGER_S, STRANGERS = 15, 32

    def __init__(self):
        super().__init__(("", 0), Relayed, bind_and_activate=False)
        self.socket.close()
        self.tls, self.mark = link.context(), link.own_mark()
        # A stranger learns the colour that the icon has on the home screen, never the name.
        self.door = door.Door(link.ORIGIN, link.own_name(link.ON), link.ON.get("called") or socket.gethostname().partition(".")[0], phone.dressed({"tint": link.ON.get("tint")}))
        self.strangers, self.guests, self.lock = {}, {}, threading.Lock()
        for work in (self.renew, self.watch, self.look):
            threading.Thread(target=work, daemon=True).start()

    def take(self, phone):
        """Serves a connection that the relay brings. Gives what tells whether it has passed the door."""
        known = threading.Event()
        self.process_request(phone, known)
        return known.is_set

    def finish_request(self, request, known):
        with self.tls.wrap_socket(request, server_side=True, do_handshake_on_connect=False) as inner:
            with self.lock:
                self.strangers[inner] = time.monotonic()
            self.turn_out()
            try:
                inner.settimeout(link.SLOW_S)
                inner.do_handshake()
                if passed := self.door.admit(inner):
                    with self.lock:
                        # Cut in the meantime, it has no place left among the strangers.
                        if self.strangers.pop(inner, None) is None:
                            return
                        self.guests[inner] = passed[:2]
                    known.set()
                    Relayed(inner, passed[2], self)
            finally:
                with self.lock:
                    self.strangers.pop(inner, None)
                    self.guests.pop(inner, None)

    def still_in(self, inner):
        return door.stays(door.read(), *self.guests.get(inner, ("", None)))

    def turn_out(self):
        """Cuts the strangers who came too long ago, the first ones once they are too many, and whoever is no longer let in."""
        kept = door.read()
        with self.lock:
            many = len(self.strangers) - self.STRANGERS
            late = [one for k, (one, at) in enumerate(self.strangers.items()) if k < many or time.monotonic() - at > self.STRANGER_S]
            for one in late:
                del self.strangers[one]
            late += [one for one, (id, until) in self.guests.items() if not door.stays(kept, id, until)]
        for one in late:
            others.cut(one)  # Its own thread waits on it, and closes it.

    def watch(self):
        while True:
            time.sleep(1)
            with contextlib.suppress(OSError):  # Without a file left to open, for one: the next second may have.
                self.turn_out()

    def handle_error(self, request, client):
        if not isinstance(sys.exc_info()[1], OSError):  # A phone that leaves, or a stranger to TLS.
            super().handle_error(request, client)

    def renew(self):
        while True:
            try:
                if link.renewed():
                    self.tls = link.context()
            except Exception as error:  # Whatever it is, the next try has weeks to go through.
                link.log(f"The phone's certificate: {error!r}")
            wait(6 * 3600)

    def look(self):
        """Looks from outside that nobody poses as this computer, often at first, as a new certificate takes minutes to be seen by all, then about every hour. Takes it off the relay otherwise, after a second look when it may be a slip."""
        waits, again = [5, 180, 600, 1800], False
        while True:
            wait(600 if again else waits.pop(0) if waits else 3600 * random.uniform(0.7, 1))
            with contextlib.suppress(Exception):  # Whatever it is, the next look comes.
                why, sure = link.impostor(link.ON, self.mark)
                if why and (sure or again):
                    return link.shut(why)
                # A doubt lasts until the same is looked at again, whatever could not be looked at in between.
                again = bool(why) or again and link.locks_unseen()
                if blind := link.unseen(link.BLIND):
                    link.log(f"Whether someone poses as this computer cannot be seen: {blind}")


def held(number):
    """A server on a port that this process has kept open through its restart."""
    kept = socket.socket(fileno=number)
    one = (Server6 if kept.family == socket.AF_INET6 else Server)(kept.getsockname(), Handler, bind_and_activate=False)
    one.socket.close()
    one.socket = kept
    return one


def listen():
    """Holds both addresses that a browser tries for `localhost`, as another account that held one would be brought the key."""
    if len(sys.argv) > 2:
        return [held(int(one)) for one in sys.argv[2].split(",")]
    try:
        servers = [Server(("127.0.0.1", PORT), Handler)]
        try:
            servers.append(Server6(("::1", PORT), Handler))
        except OSError as error:
            if error.errno == errno.EADDRINUSE:  # Any other says that this computer has no such address.
                raise
    except OSError as error:
        sys.exit(f"Margot cannot hold port {PORT} ({error.strerror}), and does not start beside another program there, as a browser would ask that one.")
    return servers


def restart(servers):
    """Starts over with the files of now in the same process, which keeps its port: another account could take it in between, and the open pages would give it the key."""
    for one in list(_screens.values()):
        one.process.kill()
        one.process.wait()
    for one in servers:
        one.socket.set_inheritable(True)
    left = subprocess.run(["pgrep", "-P", str(os.getpid())], capture_output=True, text=True).stdout.split()
    # A restart asked for meanwhile waits for the next one to be ready, where it would end it and free the port.
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})
    os.execv(sys.executable, [sys.executable, str(HERE / "margot.py"), str(PORT), ",".join(str(one.fileno()) for one in servers), *left])


def reap(left):
    """Waits for what the process had started before its restart, which would stay in the list of processes otherwise."""
    for one in left:
        try:
            os.waitpid(int(one), 0)
        except ChildProcessError:
            pass


if __name__ == "__main__":
    if not WORKSPACES:
        if any(Path(one).is_dir() for one in (json.loads(REGISTER.read_text()) if REGISTER.exists() else [])):
            sys.exit("Margot opened none of its workspaces: the lines above say why.")
        create(FIRST)
    try:
        os.setsid()  # Started by the command, it outlives the terminal or the session that called it.
    except PermissionError:
        pass
    servers = listen()
    signal.signal(signal.SIGUSR1, lambda *_: restart(servers))
    signal.pthread_sigmask(signal.SIG_UNBLOCK, {signal.SIGUSR1})
    threading.Thread(target=reap, args=(sys.argv[3:],), daemon=True).start()
    if link.ON:
        try:
            bridge = Bridge()
            link.start(bridge.take)
        except (OSError, ValueError) as error:  # This computer's own page needs no relay.
            print(f"The relay is left out: {error}", file=sys.stderr, flush=True)
    for one in servers[1:]:
        threading.Thread(target=one.serve_forever, daemon=True).start()
    servers[0].serve_forever()
