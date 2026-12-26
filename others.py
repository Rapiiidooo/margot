"""The owner's Margots on other computers, whose workspaces this page shows after its own. This one holds their keys and asks them in the page's place: they hold nothing of it."""
import contextlib
import http.client
import json
import re
import select
import socket
import ssl
import sys
import threading
import time
import urllib.parse

import key
import link
import register
import setup

KEPT = register.REGISTER.with_name("others.json")
# The key that each of those behind a door has answered with, apart from the rest, which the version before must still read.
MARKS = register.REGISTER.with_name("others.marks.json")
# An address as `margot phone` draws it there, with its code or without, or as its page has it.
LINK = re.compile(r"(?:(https?)://)?([a-z0-9.-]+(?::\d{1,5})?)(?:/_key(?:/|\?code=)([A-Z0-9]{5}-?[A-Z0-9]{5}))?(?:/.*)?")
# One called as Margot's own address would bring this page the key of the other computer.
ID, COOKIE = re.compile(rf"(?!{key.DOOR[1:]}$)[A-Za-z0-9_-]+"), re.compile(r"margot-\d{1,5}=[0-9a-f]{64}")
# What the door of a relay lets this computer in by, there.
PASS = re.compile(r"__Host-margot=[0-9a-f]{16}\.0\.[0-9a-f]{64}")
# What goes to the page as it comes, by the address asked: a terminal, or a file of Media.
STREAMS, PICTURES = {"screen", "screen/type", "screen/size", "screen/close", "setup/run", "trust"}, {"image/png", "image/jpeg", "image/gif", "image/webp", "video/mp4", "video/webm"}
# How long what one said of its workspaces holds, how long a page waits to know whether it answers, how long it has to take a call, then to answer what the page asks, an order last, which may start an agent.
FRESH_S, WAIT_S, SLOW_S, ANSWER_S, ORDER_S = 8, 3, 5, 60, 300
# The connections to one that wait for the next request, how long they do, and the most it may say at once.
IDLE_MAX, IDLE_S, SAID_MAX = 4, 20, 1 << 25


class Other:
    def __init__(self, name, origin, key="", cookie="", all=(), mark=""):
        self.name, self.origin, self.key, self.cookie, self.mark = name, origin, key, cookie, mark
        self.all, self.waiting, self.lives, self.update, self.away = self.listed(all), {}, [], {"behind": 0}, False
        self.looked, self.looking, self.idle, self.busy = 0, threading.Lock(), [], set()
        self.trust = ssl.create_default_context()

    def listed(self, all):
        """Its workspaces, as the menu shows them."""
        return [{**{name: one.get(name) for name in ("name", "mark", "icon", "color")}, "id": f"{self.name}.{one['id']}", "on": self.name} for one in all if ID.fullmatch(one["id"])]

    def running(self, lives):
        """Its agents, as the list of a panel shows them. An older Margot tells none."""
        known = {one["id"] for one in self.all}
        found = [{**{name: one.get(name) for name in ("id", "name", "icon", "color", "status")}, "since": int(one["since"]), "in": f"{self.name}.{one['in']}"} for one in lives if ID.fullmatch(one["id"])]
        return [one for one in found if one["in"] in known]

    def line(self):
        """A connection to it, and whether it has served already: a new one takes three trips."""
        while self.idle:
            line, since = self.idle.pop()
            # One that has something to say has been closed there.
            if time.time() - since < IDLE_S and not select.select([line.sock], [], [], 0)[0]:
                return line, True
            line.close()
        at = urllib.parse.urlsplit(self.origin)
        line = http.client.HTTPConnection(at.hostname, at.port, timeout=SLOW_S) if at.scheme == "http" else http.client.HTTPSConnection(at.hostname, at.port, timeout=SLOW_S, context=self.trust)
        line.connect()
        if PASS.search(self.cookie) and link.mark(line.sock.getpeercert(True)) != self.mark:
            line.close()
            raise OSError("someone else answers at its address")
        return line, False

    @contextlib.contextmanager
    def ask(self, method, path, body=None, orders=True, wait=None, **headers):
        """Its answer, still to read, and the socket it comes by. It is asked as by its own page, with its key for one that may give orders."""
        while True:
            line, again = self.line()
            held = line.sock
            self.busy.add(held)
            try:
                held.settimeout(wait or (ORDER_S if method == "POST" else ANSWER_S))
                line.request(method, path, body, {"Cookie": self.cookie, "Origin": self.origin, **({"X-Margot-Key": self.key} if orders else {}), **headers})
                said = line.getresponse()
                break
            except (OSError, ValueError, http.client.HTTPException):
                self.busy.discard(held)
                line.close()
                if not again or method != "GET" or self.away:  # An order may have been heard, though its answer is lost.
                    raise
        try:
            yield said, held
        finally:
            self.busy.discard(held)
            if said.isclosed() and not said.will_close and len(self.idle) < IDLE_MAX:
                self.idle.append((line, time.time()))
            else:
                said.close()
                line.close()

    def tell(self, path, **headers):
        """A JSON object that it answers at once. Raises LookupError for an address it has not, OSError or ValueError for anything else."""
        with self.ask("GET", path, wait=SLOW_S, **headers) as (said, _):
            if said.status == 404:
                raise LookupError("it has no such page")
            if said.status != 200 or said.headers.get_content_type() != "application/json":
                raise PermissionError("it asks for a code") if said.status == 401 else OSError(f"it answers {said.status}")
            told = json.loads(said.read(SAID_MAX))
        if not isinstance(told, dict):
            raise ValueError("it does not answer as a Margot does")
        return told

    def enter(self, code):
        """Has the door of a relay let this computer in for a code. Gives another code, for what is behind it, or this one when it has no such door."""
        asked = json.dumps({"code": code, "name": link.HOST}).encode()
        with self.ask("POST", "/_key/computer", asked, orders=False, wait=SLOW_S, **{"Content-Type": "application/json"}) as (said, held):
            if "X-Margot-Door" not in said.headers:
                return code
            mark = link.mark(held.getpeercert(True))
            told = json.loads(said.read(SAID_MAX)) if said.status == 200 else {}
        if not PASS.fullmatch(str(told.get("cookie", ""))):
            raise PermissionError("it asks for a code")
        # From then on, no other key is taken for its own, whoever vouches for it.
        self.cookie, self.mark = told["cookie"], mark
        return str(told["code"])

    def look(self):
        """What it last said of itself, asked again beside: a computer that sleeps slows nobody."""
        if time.time() - self.looked > FRESH_S and self.looking.acquire(blocking=False):
            threading.Thread(target=self.look_again, daemon=True).start()
        return self

    def answers(self):
        """Whether it answers, as seen in the last seconds or asked now."""
        self.look()
        if self.looking.acquire(timeout=WAIT_S):
            self.looking.release()
        return not self.away and time.time() - self.looked < FRESH_S + WAIT_S

    def look_again(self):
        """Ends what `look` or `now` has begun."""
        try:
            told = self.tell("/_key/all")
            self.all, self.away = self.listed(told["all"]), False
            self.waiting = {one["id"]: int(told["waiting"].get(one["id"].partition(".")[2], 0)) for one in self.all}
            self.lives = self.running(told.get("lives", []))
            self.update = {"behind": int(told["update"]["behind"]), "refused": bool(told["update"]["refused"])}
        except Exception:  # Whatever it says instead, it is no Margot that this one can show.
            self.waiting, self.lives, self.update, self.away = {}, [], {"behind": 0}, True
            while self.idle:
                self.idle.pop()[0].close()
            for held in list(self.busy):  # Those that wait for it hold as many connections of the browser.
                cut(held)
        finally:
            self.looked = time.time()
            self.looking.release()

    def now(self):
        """Asks it at once, after an order that changed its workspaces."""
        self.looking.acquire()
        self.look_again()


def cut(held):
    """Ends the reading under way on a connection, past TLS, whose own way would break it."""
    with contextlib.suppress(OSError):
        socket.socket.shutdown(held, socket.SHUT_RDWR)


def passes(path, kind):
    """Whether an answer goes to the page unread. Any other must be JSON, whose addresses are written here: one that says to be a text would lead the page elsewhere."""
    return kind in PICTURES if path.startswith("file/") else path in STREAMS and kind in ("application/octet-stream", "text/plain")


class Place:
    """A workspace of another Margot, by the name it has in the addresses of this one."""

    def __init__(self, other, id):
        self.other, self.id, self.name = other, id, f"{other.name}.{id}"


def kept():
    try:
        return json.loads(KEPT.read_text())
    except (FileNotFoundError, ValueError):
        return []


def known():
    marks = link.read(MARKS)
    return {one["name"]: Other(**one, mark=marks.get(one["origin"], "")).look() for one in kept()}


def add(address, called=""):
    """Takes the Margot of another computer, by the address and the code that `margot phone` gives there."""
    found = LINK.fullmatch(address)
    if not found:
        sys.exit(f"{address} is not the address of a Margot, such as https://work.example.ts.net:4790")
    here = found[2].partition(":")[0] in ("localhost", "127.0.0.1")
    if found[1] == "http" and not here:
        sys.exit("Its key would cross the network for all to read: only an https address will do.")
    one = Other("", f"{found[1] or ('http' if here else 'https')}://{found[2]}")
    code = found[3] or (input("The code that margot phone prints there: ").strip() if sys.stdin.isatty() else "")
    try:
        code = one.enter(code)
        told = one.tell("/_key/all", **{"X-Margot-Code": code})
        if not key.KEY.fullmatch(told["key"]) or not COOKIE.fullmatch(told["cookie"]):
            raise ValueError("it gives no key")
        name = register.slug(called or told["computer"])
        one.listed(told["all"])
    except PermissionError:
        sys.exit("It takes no such code. margot phone prints one there, or margot phone relay for the address of a relay, for ten minutes, once its Margot is up to date: the line that installed it does that too.")
    except (OSError, ValueError, LookupError, TypeError, http.client.HTTPException) as error:
        sys.exit(f"{one.origin} does not answer as a Margot does: {error}")
    if told["key"] == key.read():
        sys.exit("That is this Margot.")
    if not name:
        sys.exit("Its name has no letter or digit: give it one after the address.")
    # The same computer at another address has the same key, unless that was changed too.
    left = [other for other in kept() if other["origin"] != one.origin and other["key"] != told["key"]]
    if any(other["name"] == name for other in left):
        sys.exit(f"Another computer is called {name} here. If it is this one, at the address that it had before, run margot remove {name} first. If not, give another name after the address. Both take a new code from there.")
    setup.keep_secret(KEPT, [*left, {"name": name, "origin": one.origin, "key": told["key"], "cookie": "; ".join(filter(None, (told["cookie"], one.cookie))), "all": told["all"]}])
    setup.keep_secret(MARKS, {**link.read(MARKS), one.origin: one.mark})
    print(f"The workspaces of {name} are in the menu of this page.")


def remove(name):
    left = [one for one in kept() if one["name"] != name]
    if len(left) == len(kept()):
        sys.exit(f"No computer is called {name} here: {', '.join(one['name'] for one in left) or 'there is none'}.")
    setup.keep_secret(KEPT, left)
    print(f"The workspaces of {name} have left the menu. If this computer is no longer yours, run margot key new there too, as its key was here.")


if __name__ == "__main__":
    verb, *rest = sys.argv[1:]
    if not 1 <= len(rest) <= (2 if verb == "add" else 1):
        sys.exit("margot add <address> [name], or margot remove <name>")
    try:
        {"add": add, "remove": remove}[verb](*rest)
    except (KeyboardInterrupt, EOFError):
        sys.exit(1)
