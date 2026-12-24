"""The page's key, which tells the owner's browser from another account or a container of this computer, as they all reach its port.

A browser is given it once, for a code: the one in the file that `margot` opens, the one that `margot key` and `margot phone` print, or the one that the page lends its icon on an iPhone's home screen."""
import hashlib
import hmac
import html
import json
import re
import secrets
import subprocess
import sys
import time
import urllib.request

import register
import setup

KEPT = register.REGISTER.with_name("key.json")
ENTRY = register.REGISTER.with_name("open.html")
KEY = re.compile(r"[A-Za-z0-9_-]{43}")
PATH = re.compile(r"(?:/[\w.-]+)*/?")
# Where a browser enters, an address that no workspace's id takes.
DOOR = "/_key"
# A code is short enough to type on a phone, without the letters that look alike, and too long to be guessed in its ten minutes.
LETTERS, LENGTH, CODE_S = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789", 10, 600
# The browser that opens an address, as a page saved on the disk may open in an editor.
BROWSER = 'ObjC.import("AppKit"); $.NSWorkspace.sharedWorkspace.URLForApplicationToOpenURL($.NSURL.URLWithString("http://localhost")).path.js'
HEAD = '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><meta name="color-scheme" content="dark"><title>Margot</title><link rel="icon" href="/logo.svg"><link rel="apple-touch-icon" href="/icon.png"><link rel="manifest" href="/manifest.json">'
STYLE = """<style>
  body { display: grid; place-content: center; min-height: 100vh; min-height: 100dvh; margin: 0; padding: 0 24px; box-sizing: border-box; background: #090909; color: rgb(255 255 255 / .7); font: 16px/1.5 -apple-system, system-ui, sans-serif; }
  main { max-width: 380px; } h1 { margin: 20px 0 8px; color: rgb(250 250 250 / .95); font-size: 21px; line-height: 1.3; } p { margin: 0 0 20px; }
  code { padding: 2px 6px; border-radius: 6px; background: #29292c; color: #fff; font-size: 14px; } form { display: flex; gap: 8px; }
  input, button, main > a { box-sizing: border-box; height: 46px; border: 0; border-radius: 12px; font: inherit; } button, main > a { padding: 0 20px; background: linear-gradient(135deg, #ff9a5a, #e5487f); color: #090909; font-weight: 600; cursor: pointer; } main > a { display: inline-grid; place-content: center; text-decoration: none; }
  input { flex: 1; min-width: 0; padding: 0 14px; background: #19191b; color: #fff; font: 20px ui-monospace, Menlo, monospace; letter-spacing: .08em; text-transform: uppercase; } :focus-visible { outline: 2px solid #f2716c; outline-offset: 2px; }
  @media (pointer: coarse) { body { place-content: start center; padding-top: 12vh; } }  /* above the keyboard */
</style>"""
_codes = {}


def read():
    """The key, made the first time it is needed, and never over a file that is there, as the Margot that runs would not know the new one."""
    if not KEPT.exists():
        setup.keep_secret(KEPT, {"key": secrets.token_urlsafe(32)}, once=True)
    try:
        found = str(json.loads(KEPT.read_text())["key"])
    except (OSError, ValueError, LookupError, TypeError):
        found = ""
    if not KEY.fullmatch(found):
        sys.exit(f"{KEPT} holds no key: remove it, then run margot restart.")
    return found


def same(one, other):
    return hmac.compare_digest(one.encode(), other.encode())


def seen(key):
    """What the cookie holds. A browser sends it to the other ports of this computer too: it opens the page and its media, and gives no order."""
    return hashlib.sha256(f"seen {key}".encode()).hexdigest()


def proof(key, asked):
    """What only a Margot that has the key answers, and which tells nothing of it."""
    return hmac.new(key.encode(), f"proof {asked}".encode(), hashlib.sha256).hexdigest()


def new_code():
    for one, until in list(_codes.items()):
        if until < time.time():
            _codes.pop(one, None)
    made = "".join(secrets.choice(LETTERS) for _ in range(LENGTH))
    _codes[made] = time.time() + CODE_S
    return made


def is_code(said):
    """Whether it was made in the last ten minutes. It serves more than once, as a phone's browser and the page on its home screen each keep their own key."""
    said = re.sub(r"[\s-]", "", said).upper()
    return any(same(said, one) for one, until in list(_codes.items()) if time.time() < until)


def inner(path):
    """An address of the page, or its root for anything else."""
    return path if PATH.fullmatch(path) and path not in ("", DOOR) else "/"


def locked(path, wrong=False):
    """The page of a browser that has no key. It opens by itself once another tab of that browser has brought it."""
    said = "That code is wrong, or its ten minutes are over" if wrong else "This browser needs a code, once"
    return f"""{HEAD}{STYLE}<main><img src="/logo.svg" width="44" height="44" alt=""><h1>{said}</h1>
<p>Run <code>margot key</code> in a terminal of the computer, then type the code it prints.</p>
<form method="post" action="{DOOR}"><input type="hidden" name="to" value="{html.escape(inner(path))}"><input name="code" aria-label="The code" autocomplete="one-time-code" autocapitalize="characters" autocorrect="off" spellcheck="false" maxlength="12" required autofocus><button>Open</button></form></main>
<script>addEventListener('storage', (e) => e.key === 'margot:key' && location.replace({json.dumps(inner(path))}));</script>""".encode()


def entered(path, key):
    """Leaves the key with the page, whose storage no other port reads, then opens it."""
    return f"{HEAD}<script>localStorage.setItem('margot:key', {json.dumps(key)}); location.replace({json.dumps(inner(path))});</script>".encode()


def away(name, home):
    """The page of a workspace whose computer does not answer, which looks again by itself, or goes to the workspace `home` of this one."""
    return f"""{HEAD}{STYLE}<main><img src="/logo.svg" width="44" height="44" alt=""><h1>{html.escape(name)} does not answer</h1>
<p>It sleeps, its Margot is stopped, or its key has changed: <code>margot add</code> takes it again, with the address that <code>margot phone</code> gives there.</p>
<a href="/{home}">Workspaces of this computer</a></main><script>setTimeout(() => location.reload(), 10000);</script>""".encode()


def renew():
    """Another key: every browser and every phone is out, a lost one too, and asks for a code again."""
    setup.keep_secret(KEPT, {"key": secrets.token_urlsafe(32)})


def ask(address):
    """A new code of the Margot that runs, once it has proved that it has the key: another account could answer on its port in its place."""
    key, asked, here = read(), secrets.token_hex(16), urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with here.open(f"{address}{DOOR}/{asked}", timeout=10) as answer:
            if not same(answer.read(100).decode(errors="replace"), proof(key, asked)):
                raise OSError("what answers there does not have its key")
        with here.open(urllib.request.Request(f"{address}{DOOR}/code", data=b"", headers={"Origin": address, "X-Margot-Key": key}), timeout=10) as answer:
            return answer.read().decode()
    except OSError as error:
        sys.exit(f"Margot gave no code: {error}. If {KEPT} has changed, run margot restart.")


def shown(code):
    return f"{code[:5]}-{code[5:]}"


def bring(address, path=""):
    """Opens the page in the owner's browser. On a Mac, a file that only they read brings the code, as an address shows it in the list of processes; elsewhere, a browser may not be let into that file, so they type it."""
    code = ask(address)
    if sys.platform != "darwin":
        print(f"A browser that is new to the page asks for this code: {shown(code)}")
        return subprocess.run(["xdg-open", f"{address}/{path}"]).returncode
    setup.keep_secret(ENTRY, f'{HEAD}<form method="post" action="{html.escape(address)}{DOOR}"><input type="hidden" name="code" value="{code}"><input type="hidden" name="to" value="{html.escape(inner(f"/{path}"))}"></form><script>document.forms[0].submit()</script>\n')
    browser = subprocess.run(["osascript", "-l", "JavaScript", "-e", BROWSER], capture_output=True, text=True).stdout.strip()
    return subprocess.run(["open", *(["-a", browser] if browser else []), str(ENTRY)]).returncode


if __name__ == "__main__":
    verb, *rest = sys.argv[1:]
    if verb == "bring":
        sys.exit(bring(*rest))
    if verb == "renew":
        sys.exit(renew())
    print(f"{shown(ask(*rest))}, for ten minutes")
