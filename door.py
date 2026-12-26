"""The door of what a relay brings. Nobody goes past it without the passkey of a phone that the owner let in, by a code from this computer, once.

It stands on this computer, so that whoever runs the relay, or breaks into it, cannot open it. It comes before anything else of Margot's reads a word: a stranger who has the address meets these few lines alone. Margot asks for its own key behind them, which this door never gives: it only passes on a code from this computer, so that neither lock opens the other."""
import base64
import contextlib
import hashlib
import hmac
import json
import re
import secrets
import sys
import threading
import time
import urllib.parse

import acme
import key
import phone
import register
import setup

KEPT = key.PHONES
# A browser takes a cookie of such a name from its own address alone, never from another customer's of the same relay.
COOKIE = "__Host-margot"
# It outlives the pass in it, so that one who comes back long after they were turned away is told to forget what they had.
KEPT_BY = "Path=/; Max-Age=31536000; Secure; HttpOnly; SameSite=Strict"
# What a browser is told when another customer's page has filled the cookies that it sends here, until no request passes, and when it was turned away.
FORGET, FORGET_ALL = '"cookies"', '"cache", "cookies", "storage"'
PASS = re.compile(r"([0-9a-f]{16})\.(\d{1,12})\.[0-9a-f]{64}", re.ASCII)
CREDENTIAL = re.compile(r"[A-Za-z0-9_-]{16,1400}")
ASKED = re.compile(rb"(GET|POST) (/[!-~]*) HTTP/1\.1")
FIELD, VALUE = re.compile(rb"[!#$%&'*+.^_`|~0-9A-Za-z-]+"), re.compile(rb"[ -~\t\x80-\xff]*")
# A public key of the only kind that this door takes, P-256, up to its two numbers.
P256 = bytes.fromhex("3059301306072a8648ce3d020106082a8648ce3d03010703420004")
# What a phone may say before it is let in, and how much is read of what another customer's page made its cookies hold, to have it answered.
HEAD_MAX, BODY_MAX, COOKIES_MAX = 1 << 14, 1 << 14, 1 << 20
# Two numbers of 32 bytes and what holds them: a longer one would wait in the pipe that takes it to openssl.
SIGNATURE_MAX = 72
# How long a phone has to sign what it is asked, and how long it then comes and goes.
ASK_S, STAY_S = 300, 86400
WRONG = "That code is wrong, has been used, or its ten minutes are over."
KINDS = ("iPhone", "iPad", "Android", "Mac", "Windows", "Linux")
_process, _used, _reading, _writing = secrets.token_bytes(32), {}, [None, None], threading.Lock()


class Refused(Exception):
    """Why the door stays shut, in words for whoever stands there."""


# Of the key that Margot runs with, though `margot key new` may have written another one since.
OF = key.of()


def read():
    """Who is let in, read again once the file has changed, as `margot phones` writes it too. Whoever came in by the key before is not, even at the last moment of the Margot that had it."""
    try:
        seen = KEPT.stat()
        at = seen.st_ino, seen.st_mtime_ns, seen.st_size
        if _reading[0] != at:
            _reading[:] = at, json.loads(KEPT.read_text())
        if _reading[1]["of"] == OF:
            return _reading[1]
    except (FileNotFoundError, ValueError, KeyError):  # Nobody, then: what does not read lets no one in.
        pass
    return {"secret": "", "of": OF, "all": {}}


@contextlib.contextmanager
def changed():
    """What is kept, to be changed by one at a time."""
    with _writing, key.alone():
        kept = json.loads(json.dumps(read()))
        yield kept
        kept["secret"] = kept["secret"] or secrets.token_urlsafe(32)
        setup.keep_secret(KEPT, kept)


def sha(data):
    return hashlib.sha256(data).digest()


def unb64(text):
    return base64.urlsafe_b64decode(str(text) + "=" * (-len(str(text)) % 4))


def sealed(secret, said):
    return f"{said}.{hmac.new(secret, said.encode(), hashlib.sha256).hexdigest()}"


def pass_for(kept, id, until):
    """What a phone shows from then on, until a time, or a computer for as long as it is let in."""
    return sealed(f"door {kept['secret']}".encode(), f"{id}.{until}")


def known(cookies):
    """Who shows a pass, and until when it holds, or None."""
    kept = read()
    for one in cookies.split(";"):
        name, _, shown = one.strip().partition("=")
        found = PASS.fullmatch(shown) if name == COOKIE else None
        if found and found[1] in kept["all"] and hmac.compare_digest(shown, pass_for(kept, found[1], found[2])):
            until = int(found[2]) or None
            if stays(kept, found[1], until):
                return found[1], until
    return None


def was_known(cookies):
    """Whether a browser shows the pass of one who is no longer let in, which no other site can have left there."""
    return any(name == COOKIE and (found := PASS.fullmatch(shown)) and found[1] not in read()["all"] for name, _, shown in (one.strip().partition("=") for one in cookies.split(";")))


def stays(kept, id, until):
    """Whether one that was let in still is. Only a computer has a pass without an end, as nobody is there to show their face."""
    return id in kept["all"] and (time.time() < until if until else kept["all"][id]["kind"] == "computer")


def challenge():
    """What a phone is asked to sign, which this process alone can have made."""
    return acme.b64(sealed(_process, f"{int(time.time())}.{secrets.token_hex(16)}").encode())


def is_fresh(asked):
    """Whether this was asked less than five minutes ago and never answered, which this counts for an answer."""
    said = unb64(asked).decode()
    at, nonce, _ = said.split(".")
    now = time.time()
    if not hmac.compare_digest(said, sealed(_process, f"{at}.{nonce}")) or not 0 <= now - int(at) < ASK_S:
        return False
    with _writing:
        for one in [one for one, since in _used.items() if now - since > ASK_S]:
            del _used[one]
        if nonce in _used:
            return False
        _used[nonce] = now
    return True


class Door:
    """The door of one address, which gives the same page, name and files to whoever comes."""

    def __init__(self, origin, name, called, files):
        self.origin, self.host, self.name, self.called, self.files = origin, origin.removeprefix("https://"), name, called, files

    def admit(self, line):
        """Reads the first request of a connection. Gives who comes, until when, and what was read, for Margot to read again, or None once a stranger has their answer."""
        came, end = bytearray(), -1
        while end < 0 and len(came) <= COOKIES_MAX:
            looked = max(len(came) - 3, 0)
            if not (part := line.recv(1 << 16)):
                return None
            came += part
            end = came.find(b"\r\n\r\n", looked)
        if not 0 <= end <= HEAD_MAX:
            return self.answer(line, 431, self.page("/"), more=(f"Clear-Site-Data: {FORGET}",))
        came = bytes(came)
        rest = came[end + 4:]
        asked, fields = self.parsed(came[:end])
        if not asked or fields.get("host") != self.host:
            return self.answer(line, 400, b"", "text/plain")
        if found := known(fields.get("cookie", "")):
            return *found, came
        gone = (f"Clear-Site-Data: {FORGET_ALL}",) if was_known(fields.get("cookie", "")) else ()
        method, path = asked[1].decode(), asked[2].decode()
        if method == "POST" and path in (f"{key.DOOR}/new", f"{key.DOOR}/in", f"{key.DOOR}/computer"):
            return self.hear(line, path, fields, rest)
        path, _, more = path.partition("?")
        if path in self.files:
            kind, body = self.files[path]
            return self.answer(line, 200, body, kind)
        return self.answer(line, 401, self.page(path, more), more=gone)

    def parsed(self, head):
        """The first line of a request and its fields, or two empty ones for what no browser sends."""
        first, *lines = head.split(b"\r\n")
        fields = {}
        for one in lines:
            name, told, value = one.partition(b":")
            if not told or not FIELD.fullmatch(name) or not VALUE.fullmatch(value) or name.lower().decode() in fields:
                return None, {}
            fields[name.lower().decode()] = value.strip(b" \t").decode("latin-1")
        return ASKED.fullmatch(first), fields

    def hear(self, line, path, fields, body):
        """What a phone or a computer says to be let in, and the answer."""
        size = fields.get("content-length", "")
        if fields.get("origin") != self.origin or not re.fullmatch(r"\d{1,5}", size, re.ASCII) or int(size) > BODY_MAX or "transfer-encoding" in fields:
            return self.answer(line, 400, b"", "text/plain")
        while len(body) < int(size):
            if not (part := line.recv(1 << 14)):
                return None
            body += part
        if len(body) > int(size):
            return self.answer(line, 400, b"", "text/plain")
        try:
            said = json.loads(body)
            what = {"new": self.let_in, "in": self.recognize, "computer": self.let_computer_in}[path.rpartition("/")[2]]
            told, cookie = what(said, fields.get("user-agent", ""))
        except Refused as refusal:
            return self.answer(line, 403, json.dumps({"why": str(refusal), "challenge": challenge()}).encode(), "application/json")
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, OSError):
            return self.answer(line, 400, b"{}", "application/json")
        return self.answer(line, 200, json.dumps(told).encode(), "application/json", more=(f"Set-Cookie: {cookie}; {KEPT_BY}",) if cookie else ())

    def signed(self, said, act):
        """What the phone's browser has signed and what its passkey says, once both are about this address, asked here, and shown a face, a finger or the phone's code."""
        client, about = unb64(said["client"]), unb64(said["about"])
        told = json.loads(client)
        if told["type"] != act or told["origin"] != self.origin or told.get("crossOrigin") or "topOrigin" in told:
            raise Refused("This is not the page that your phone was asked to open.")
        if len(about) < 37 or about[:32] != sha(self.name.encode()) or about[32] & 5 != 5:
            raise Refused("Your phone did not check that it is you.")
        if not is_fresh(told["challenge"]):
            raise Refused("That took too long. Try again.")
        return client, about

    def let_in(self, said, agent):
        """A new phone, which brings a code and the public key of a passkey that it has just made."""
        if not key.is_code(str(said["code"]), door=True):  # Said before anything is kept of what a stranger sends.
            raise Refused(WRONG)
        client, about = self.signed(said, "webauthn.create")
        public, credential = unb64(said["key"]), said["id"]
        if len(public) != len(P256) + 64 or not public.startswith(P256) or not CREDENTIAL.fullmatch(credential) or not holds(about, unb64(credential), public[len(P256):]):
            raise Refused("This phone makes no passkey that Margot knows.")
        kind = next((one for one in KINDS if one in agent), "Phone")
        id = self.kept(said["code"], kind, "phone", credential=credential, key=acme.b64(public), count=int.from_bytes(about[33:37], "big"), shared=bool(about[32] & 8))
        return self.opened(id, said, key.new_code(by=id))

    def let_computer_in(self, said, _):
        """Another computer of the owner's, whose page is to show this one's workspaces."""
        id = self.kept(said["code"], register.slug(str(said["name"]))[:40] or "computer", "computer")
        return {"cookie": f"{COOKIE}={pass_for(read(), id, 0)}", "code": key.new_code(by=id)}, None

    def kept(self, code, name, kind, **more):
        """Lets one in for a code, which is then worth nothing."""
        if not key.spend(str(code)):
            raise Refused(WRONG)
        with changed() as kept:
            if more and any(one.get("credential") == more["credential"] for one in kept["all"].values()):
                raise Refused("This phone was let in already: open the page without a code.")
            names, id, called, k = {one["name"] for one in kept["all"].values()}, secrets.token_hex(8), name, 1
            while called in names:
                k += 1
                called = f"{name} {k}"
            kept["all"][id] = {"name": called, "kind": kind, "since": round(time.time()), "seen": round(time.time()), **more}
        return id

    def recognize(self, said, _):
        """A phone that was let in before, by what its passkey signs."""
        id, one = next(((id, one) for id, one in read()["all"].items() if one["kind"] == "phone" and one["credential"] == said["id"]), (None, None))
        if not one:
            raise Refused("This phone was never let in here, or is no longer.")
        client, about = self.signed(said, "webauthn.get")
        count, signature = int.from_bytes(about[33:37], "big"), unb64(said["signature"])
        if len(signature) > SIGNATURE_MAX or not verified(unb64(one["key"]), about + sha(client), signature):
            raise Refused("This is not the passkey that was let in.")
        with changed() as kept:
            if not (one := kept["all"].get(id)):
                raise Refused("This phone is no longer let in here.")
            # A count that goes back tells the copy of a passkey, but for one that the devices of an account share, each with its own.
            if not one["shared"] and (count or one["count"]) and count <= one["count"]:
                raise Refused("This is not the passkey that was let in.")
            one |= {"count": count, "seen": round(time.time())}
        # A device that has the passkey by its account comes in with a code of this computer's, or with the one that the page lent its icon.
        brought, icon = key.spend(str(said.get("code", ""))), str(said.get("icon", ""))
        return self.opened(id, said, key.new_code(by=id) if brought else icon if key.is_code(icon, by=id) else "")

    def opened(self, id, said, code):
        """Where the phone goes from here, with its pass, and what brings it Margot's own key when it has come with a code. It has that key otherwise, or Margot asks for a code."""
        to = key.inner(str(said.get("to", "")))
        return {"to": f"{key.DOOR}?{urllib.parse.urlencode({'code': code, 'to': to}, safe='/')}" if code else to}, f"{COOKIE}={pass_for(read(), id, round(time.time()) + STAY_S)}"

    def page(self, path, more=""):
        """What a stranger is shown, whatever they ask for. It opens to a phone that is known, or to one that brings a code."""
        asked = urllib.parse.parse_qs(more)
        found = re.fullmatch(rf"{key.DOOR}/([A-Za-z0-9-]{{10,11}})", path)
        code = found[1] if found else asked.get("code", [""])[0]
        good = bool(code) and key.is_code(code, door=True)
        said = {"rp": self.name, "challenge": challenge(), "to": key.inner(asked.get("to", [""])[0] if path.startswith(key.DOOR) else path), "code": code if good else "", "icon": asked.get("icon", [""])[0][:key.LENGTH], "door": key.DOOR}
        if good:
            said |= {"user": acme.b64(sha(f"margot {self.name}".encode())[:16]), "called": self.called, "known": [one["credential"] for one in read()["all"].values() if one["kind"] == "phone"]}
            title, text, button = "Let this phone in", "It makes a passkey, which stays with you. From now on, Margot opens here with your face, your finger or the code of your phone, and to nobody else.", "Continue"
        else:
            title, text, button = WRONG[:-1] if code else "Is it you?", "If you did not use it yourself, run <code>margot phones</code> on the computer: it lists who was let in." if code else "Margot opens to the phones that its owner has let in.", "Open"
        form = "" if good else '<p>A new one needs a code: run <code>margot phone relay</code> on the computer, and scan what it draws, or type its code.</p><form><input name="code" aria-label="The code" autocomplete="off" autocapitalize="characters" autocorrect="off" spellcheck="false" maxlength="12"><button class="quiet">Let in</button></form>'
        told = json.dumps(said).replace("<", "\\u003c")
        return f'{key.HEAD}{key.STYLE}{STYLE}<main><img src="/logo.svg" width="44" height="44" alt=""><h1>{title}</h1><p>{text}</p><button id="open">{button}</button><p id="why" role="alert"></p>{form}</main><script>const said = {told};\n{SCRIPT}</script>'.encode()

    def answer(self, line, status, body, kind="text/html; charset=utf-8", more=()):
        """Says one thing, the last on its connection."""
        nonce = secrets.token_urlsafe(16)
        body = body.replace(b"<script", f'<script nonce="{nonce}"'.encode()) if kind.startswith("text/html") else body
        head = (
            f"HTTP/1.1 {status} {'OK' if status == 200 else 'Closed'}",
            f"Content-Type: {kind}",
            f"Content-Length: {len(body)}",
            f"Content-Security-Policy: default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; img-src 'self'; connect-src 'self'; manifest-src 'self'; form-action 'none'; base-uri 'none'; frame-ancestors 'none'",
            "X-Margot-Door: closed", "X-Frame-Options: DENY", "X-Content-Type-Options: nosniff", "Referrer-Policy: no-referrer", "Cross-Origin-Opener-Policy: same-origin", "Cross-Origin-Resource-Policy: same-origin", "Cache-Control: no-store", "Connection: close", *more,
        )
        line.sendall("\r\n".join((*head, "", "")).encode() + body)


def holds(about, credential, point):
    """Whether what a new passkey says of itself has its id and its public key, as the page gave them apart."""
    size = int.from_bytes(about[53:55], "big")
    return bool(about[32] & 64) and about[55:55 + size] == credential and all(part in about[55 + size:] for part in (point[:32], point[32:]))


def verified(public, data, signature):
    """Whether a key signed this, by openssl itself."""
    try:
        return acme.openssl("dgst", "-sha256", "-verify", public, "-keyform", "DER", "-signature", signature, asked=data).startswith(b"Verified OK")
    except OSError:
        return False


STYLE = """<style>
  #open { display: block; width: 100%; } #why:empty { display: none; } #why { margin: 16px 0 0; color: #ff9a8a; } main > form, #why + p { margin-top: 28px; }
  .quiet { background: #29292c; color: #fff; }
</style>"""
SCRIPT = """
const bytes = (text) => Uint8Array.from(atob(text.replaceAll('-', '+').replaceAll('_', '/')), (c) => c.charCodeAt(0));
const text = (buffer) => btoa(String.fromCharCode(...new Uint8Array(buffer))).replaceAll('+', '-').replaceAll('/', '_').replaceAll('=', '');
const why = document.getElementById('why'), button = document.getElementById('open');
const send = async (act, asks) => {
  const r = await fetch(`${said.door}/${act}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ to: said.to, icon: said.icon, ...asks }) });
  // Its pass was good, and only a link from another site had come without it: what answers is Margot.
  if (!r.headers.get('X-Margot-Door')) return location.replace(said.to);
  const told = await r.json();
  if (r.ok) return location.replace(told.to);
  said.challenge = told.challenge ?? said.challenge;
  throw new Error(told.why ?? 'Margot did not understand this phone.');
};
const make = async () => {
  const { rawId, response } = await navigator.credentials.create({ publicKey: {
    rp: { id: said.rp, name: 'Margot' }, user: { id: bytes(said.user), name: said.called, displayName: said.called }, challenge: bytes(said.challenge),
    pubKeyCredParams: [{ type: 'public-key', alg: -7 }], excludeCredentials: said.known.map((id) => ({ type: 'public-key', id: bytes(id) })), authenticatorSelection: { residentKey: 'required', requireResidentKey: true, userVerification: 'required' }, attestation: 'none', timeout: 240000 } });
  await send('new', { code: said.code, id: text(rawId), client: text(response.clientDataJSON), about: text(response.getAuthenticatorData()), key: text(response.getPublicKey()) });
};
const show = async () => {
  const { rawId, response } = await navigator.credentials.get({ publicKey: { rpId: said.rp, challenge: bytes(said.challenge), userVerification: 'required', timeout: 240000 } });
  await send('in', { code: said.code, id: text(rawId), client: text(response.clientDataJSON), about: text(response.authenticatorData), signature: text(response.signature) });
};
let mine = !said.code;
const open = async (asked) => {
  why.textContent = '';
  if (!window.PublicKeyCredential) return why.textContent = 'This browser has no passkeys. Open this address in the browser of your phone.';
  button.disabled = true;
  try { await (mine ? show() : make()); }
  catch (e) {
    // It has a passkey for here, by another device of the same account: a second one would take its place on both, unknown to the list.
    if (!mine && e.name === 'InvalidStateError') { mine = true; return await open(asked); }
    if (asked || e.name !== 'NotAllowedError') why.textContent = e.name === 'NotAllowedError' ? 'Your phone did not check that it is you. Try again.' : e.message;
  } finally { button.disabled = false; }
};
button.onclick = () => open(true);
document.querySelector('form')?.addEventListener('submit', (e) => { e.preventDefault(); const code = e.target.code.value.replace(/[^a-z0-9]/gi, '').toUpperCase(); if (code) location.replace(`${said.door}?${new URLSearchParams({ code, to: said.to })}`); });
// Once the page is drawn: a phone asks for a face over it, not over nothing.
if (mine) addEventListener('load', () => setTimeout(open, 400, false));
"""


def called(one):
    """A line of the list. A passkey that several devices share opens for them all, whichever made it."""
    return one["name"] + " and its account" * one.get("shared", False)


def shown():
    """Those let in, as the page lists them."""
    return [{"id": id, "name": called(one), "kind": one["kind"], "seen": one["seen"]} for id, one in read()["all"].items()]


def turn_away(*ids):
    """Lets them in no more, and has them cut where they are. Whether any was there."""
    with changed() as kept:
        return any([kept["all"].pop(id, None) for id in ids])


def listed():
    kept = read()["all"].values()
    for one in kept:
        print(f"{called(one):<27} let in {time.strftime('%Y-%m-%d', time.localtime(one['since']))}" + (f", last opened {time.strftime('%Y-%m-%d %H:%M', time.localtime(one['seen']))}" if one["kind"] == "phone" else ", a computer that shows this one's workspaces"))
    if any(one.get("shared") for one in kept):
        print("An account is the Apple or Google one that shares the passkey: each of its devices comes in by that line.")
    if not kept:
        print("No phone is let in by the relay. margot phone relay lets one in.")


def remove(name):
    """Turns one away by its name, whatever its capitals."""
    gone = turn_away(*(id for id, one in read()["all"].items() if name.lower() in (one["name"].lower(), called(one).lower())))
    way = " It may still come by Tailscale: margot phone off shuts that way, and margot key new turns everyone away." if gone and phone.ON else ""
    print(f"{name} is out, with every device that shares its passkey. Take a lost phone out of your Apple or Google account too, as it would share the next one.{way}" if gone else f"Nothing is called {name}: margot phones lists who is let in. A device may come in by the line of another one of its Apple or Google account.")


if __name__ == "__main__":
    verb, *given = sys.argv[1:] or ["list"]
    {"list": listed, "remove": lambda *name: remove(" ".join(name))}[verb](*given)
