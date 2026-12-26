"""`margot phone relay`: the page on the owner's phone through a relay, which carries it and cannot read it.

Margot keeps a few connections open to the relay, and each takes one of the phone's. TLS ends here, with a key that never leaves this computer, and no port opens. What comes meets the door first (door.py), which the relay cannot open either."""
import asyncio
import contextlib
import fcntl
import getpass
import hashlib
import json
import os
import random
import re
import resource
import secrets
import socket
import ssl
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import acme
import key
import phone
import register
import setup

KEPT = register.REGISTER.with_name("relay.json")
# A relay that has taken this computer, until its certificate comes: the one in use stays meanwhile.
NEXT = register.REGISTER.with_name("relay.next.json")
# The place at the relay while Margot answers this computer alone.
REST = register.REGISTER.with_name("relay.off.json")
CERTIFICATE = register.REGISTER.with_name("relay.pem")
# The place at the relay once this computer has taken itself off it, and why, until its owner has it back there.
SHUT = register.REGISTER.with_name("relay.shut.json")
# What tells an impostor and could not be looked at: how many times in a row, why, and since when.
UNSEEN = register.REGISTER.with_name("relay.unseen.json")
# Where anyone finds every certificate that a browser takes, by the names it is for.
LOGS = os.environ.get("MARGOT_LOGS") or "https://api.certspotter.com/v1/issuances"
# An address has ten readings an hour there: what they still have after so many waits for the next look.
PAGES, MARK = 5, re.compile(r"[0-9a-f]{64}")
# What a certificate says once the public logs have it (RFC 6962), as browsers ask of any public authority.
LOGGED = bytes.fromhex("060a2b06010401d679020402")
HOST = socket.gethostname().partition(".")[0]
# The id of a place at a relay, then the secret that its account's key is made from.
INVITATION = re.compile(r"([a-z2-7]{26})-([a-z2-7]{26})")
# A page asks for six things at once, and the relay says every 31 to 45 s that it still holds what waits.
WAITING, QUIET_S, SLOW_S, RETRY_S = 6, 100, 10, 10
# What waits is opened again by then, and shows the relay's own certificate as it has become.
FRESH_S = 86400
# The phones' connections at once, as the relay counts them too, each of three open files. The relay is another's: whatever it sends, the page of this computer goes on.
CARRIED_MAX, FILES, LINE_MAX = 64, 2048, 1 << 16
# What is said in all to whoever has not passed the door, by TLS itself too: the relay holds as much for a phone that reads nothing, and so hears that it is over.
STRANGER_MAX = 100_000
_idle, _tasks, _refused = set(), set(), set()
# So many looks in a row without an answer, about half a day awake, and the owner is told, as nothing else would. After so many seconds, no phone is let in.
BLIND, BLIND_S = 12, 3 * 3600
_running, _seen = [], {"after": "", "late": float("inf"), "ends": "", "left": {}}


class Refusal(OSError):
    """What a relay says no to, in its own words."""


def read(file=KEPT):
    try:
        return json.loads(file.read_text())
    except (OSError, ValueError):
        return {}


def origin(on):
    """The page's origin on the phone, or None without a relay."""
    if not on:
        return None
    domain, _, port = on["relay"].partition(":")
    return f"https://{on['label']}.{on['id']}.{domain}" + (f":{port}" if port not in ("", "443") else "")


# Once, as the page: `margot phone relay` restarts Margot. What took this computer off its relay holds, whatever was written there meanwhile.
ON = {} if SHUT.exists() else read()
ORIGIN = origin(ON)


def log(said):
    """Tells the log. A full disk, which shuts it, stops nobody who speaks there."""
    with contextlib.suppress(OSError):
        print(said, file=sys.stderr, flush=True)


@contextlib.contextmanager
def alone():
    """Keeps a command and the Margot that runs from writing over each other's place and certificate. `shut` does not wait for it."""
    KEPT.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with open(KEPT.with_name("relay.lock"), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            log("Margot is having its certificate renewed: one moment.")
            fcntl.flock(lock, fcntl.LOCK_EX)
        yield


@contextlib.contextmanager
def moving():
    """Keeps a place that is put in use and one that is left from crossing each other, for the moment that this takes."""
    with open(KEPT.with_name("relay.move.lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def own_name(on):
    """What the names of this computer's addresses end with, which its certificate shows."""
    return f"{on['id']}.{on['relay'].partition(':')[0]}"


def trusted(on):
    """What checks the relay's certificate, and refuses another program in its place: the authorities of this computer, or the one that a relay under trial has."""
    return ssl.create_default_context(cadata=on.get("authority"))


def heard(line):
    """What a relay answers on a line. Raises ValueError when it is no such answer."""
    try:
        answer = json.loads(line)
    except RecursionError:
        answer = None
    if not isinstance(answer, dict):
        raise ValueError("it does not answer as a relay does")
    return answer


def refusal(answer):
    """Why the relay refuses, on one plain line whatever it sends."""
    return "".join(one for one in str(answer["error"]) if one.isprintable())[:200]


def ask(on, verb, said):
    """Asks the relay for one thing. Raises OSError with its reason when it refuses."""
    domain, _, port = on["relay"].partition(":")
    with socket.create_connection((domain, int(port or 443)), timeout=SLOW_S) as raw, trusted(on).wrap_socket(raw, server_hostname=domain) as line:
        line.sendall(json.dumps({verb: said}).encode() + b"\n")
        answer = heard(line.makefile("rb").readline(LINE_MAX) or b"{}")
    if "error" in answer:
        raise Refusal(refusal(answer))
    if not answer:
        raise OSError("it gave no answer")
    return answer


def placed(on):
    """Takes this computer's place at the relay, which is told what it knows of the invitation, and never the secret. The token was drawn here, so that asking again is answered the same when the answer was lost."""
    ask(on, "join", {"id": on["id"], "code": acme.code_from(on["invitation"]), "token": on["token"]})


def owned(on):
    """The account that alone may have certificates made for this computer, under a key drawn here: the invitation, wherever it was read on its way, is worth nothing from then on."""
    if "invitation" in on:
        on.setdefault("proof", acme.drawn_key())
        setup.keep_secret(NEXT, on)
        with contextlib.suppress(OSError):  # Done already, when an answer was lost: the account itself tells.
            acme.Account(acme.key_from(on["invitation"])).change(on["proof"])
    account = acme.Account(on["proof"])
    on["account"] = account.at
    on.pop("invitation", None)
    return account


def vouched(on, made):
    """A certificate for every address of this computer, which it has made by itself. The relay shows the proof in the DNS, and neither it nor whoever breaks into it can have one made: the DNS leaves that to this computer's account."""
    if "authority" in on:
        return ask(on, "certify", {"id": on["id"], "token": on["token"], "request": acme.requested(f"*.{own_name(on)}", made)})["certificate"]
    account = owned(on)
    acme.guard(own_name(on), account.at, f"{on['label']}.{own_name(on)}")
    return account.certificate(f"*.{own_name(on)}", acme.requested(f"*.{own_name(on)}", made), lambda proof: ask(on, "prove", {"id": on["id"], "token": on["token"], "proof": proof}))


def certified(made, given):
    """Keeps a certificate with its key, once it is one that TLS takes."""
    draft = CERTIFICATE.with_name("relay.new.pem")
    try:
        setup.keep_secret(draft, made + given)
        ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(draft)
        os.replace(draft, CERTIFICATE)
    finally:
        draft.unlink(missing_ok=True)


def own_key():
    """The key of the certificate in use."""
    return CERTIFICATE.read_text().partition("-----BEGIN CERTIFICATE-----")[0]


def mark(certificate):
    """The hash of the public key in a certificate in DER, by which the public logs and this owner's other computers know it."""
    return hashlib.sha256(acme.public_key(certificate)).hexdigest()


def own_mark():
    pem = CERTIFICATE.read_text()
    return mark(ssl.PEM_cert_to_DER_cert(pem[pem.index("-----BEGIN CERTIFICATE-----"):pem.index("-----END CERTIFICATE-----")] + "-----END CERTIFICATE-----"))


def strangers(on, mine):
    """What the public logs have for this computer's names that is not of its key. What was well once is not read again."""
    found = []
    for _ in range(PAGES):
        code, headers, text = acme.fetch(f"{LOGS}?domain={own_name(on)}&include_subdomains=true&expand=dns_names" + (f"&after={_seen['after']}" if _seen["after"] else ""))
        if code != 200:
            raise OSError(f"the public logs could not be read: {code}")
        page = json.loads(text)
        if not all(MARK.fullmatch(one["pubkey_sha256"]) for one in page):
            raise ValueError("the public logs make no sense")
        found += [", ".join(map(str, one["dns_names"])) for one in page if one["pubkey_sha256"] != mine]
        if found or not page:
            return found
        _seen["after"] = str(page[-1]["id"])
        if 'results="false"' in headers.get("Link", ""):  # Nothing follows.
            return found
    raise OSError("the public logs go on without end")


def answering(on):
    """The mark of whoever answers a phone at this very address, once a browser would take its certificate. Raises OSError when a company's own proxy stands in between, which signs whatever its computers open."""
    address = f"{on['label']}.{own_name(on)}"
    with socket.create_connection((address, int(on["relay"].partition(":")[2] or 443)), timeout=SLOW_S) as raw, trusted(on).wrap_socket(raw, server_hostname=address) as line:
        seen = line.getpeercert(True)
    if "authority" not in on and LOGGED not in seen:
        raise OSError("a certificate that no public log has, as a company's own proxy makes them")
    return mark(seen)


def impostor(on, mine=None):
    """Why someone may be posing as this computer to its owner's phones, by what is seen from outside, and whether that is sure: another key at its address, a certificate that it did not ask for, or, which may be a slip of whoever holds the domain, the locks of its name gone from the DNS. Two None when all is well. `mine` is the key that Margot serves, as a command may have put another one in the file."""
    mine = mine or own_mark()

    def key_there():
        if answering(on) != mine:
            return "its address is answered with another key"

    def certificates():
        if found := strangers(on, mine):
            return f"someone had a certificate made for {'; '.join(found)[:300]}, which only another invitation gets it away from"

    def locks_gone():
        try:
            acme.guard(own_name(on), on["account"], f"{on['label']}.{own_name(on)}")
        except acme.Unlocked as error:
            return str(error)

    was, left, found = _seen["left"] or read(UNSEEN), {}, (None, None)
    # The logs first: whoever holds the relay may make the look at the address last.
    for look in (*(() if "authority" in on else (certificates, locks_gone)), key_there):
        if found[0]:  # The rest waits for the next time, and what it could not see counts on.
            left.update({look.__name__: was[look.__name__]} if look.__name__ in was else {})
            continue
        try:
            why = look()
        except Exception as error:  # Whatever comes instead of an answer, it is looked at again within the hour.
            times, _, since = was.get(look.__name__, (0, "", round(time.time())))
            left[look.__name__] = [times + 1, f"{error!r}"[:300], since]
            continue
        if why:
            found = why, look is not locks_gone
    _seen["left"] = left
    if left != was:
        with contextlib.suppress(OSError):
            setup.keep_secret(UNSEEN, left)
    return found


def locks_unseen():
    """Whether the last look could not tell if the locks are there, which a full disk does not let it note."""
    return "locks_gone" in _seen["left"]


def unseen(least=1, by=float("inf"), but=""):
    """What could not be looked at so many times in a row, nor since then, and why."""
    return "; ".join(why for look, (times, why, since) in (_seen["left"] or read(UNSEEN)).items() if times >= least and since <= by and look != but)


def lasts(certificate):
    """Notes until when the relay's own certificate lasts. It is renewed once a third of its life is left: past a quarter, whoever runs the relay has not seen that it is not."""
    start, end = (ssl.cert_time_to_seconds(certificate[one]) for one in ("notBefore", "notAfter"))
    _seen.update(late=end - (end - start) / 4, ends=time.strftime("%Y-%m-%d", time.localtime(end)))


def trouble():
    """What the page tells its owner about the relay, or nothing when all is well."""
    if SHUT.exists():
        return "Your phones are out: margot phone relay says why, and brings them back"
    if time.time() > _seen["late"]:
        return f"The relay's own certificate ends on {_seen['ends']}, and is late: tell whoever runs it"
    return "Margot cannot see whether someone poses as this computer: its log says why" if ON and unseen(BLIND) else ""


def shut(why):
    """Takes this computer off the relay at once, with every phone it serves, until its owner has it back there by `margot phone relay`."""
    for stop in _running:  # First of all, as nothing stands in its way, a full disk for one.
        stop()
    log(f"The phones are out, as {why}.")
    with contextlib.suppress(OSError), moving():
        if read().get("id", ON.get("id")) != ON.get("id"):  # Another place has come meanwhile, of which this says nothing.
            return
        os.replace(KEPT, SHUT)
    setup.keep_secret(SHUT, {**read(SHUT), "why": why, "at": round(time.time())})


USAGE = "margot phone relay <relay> joins a relay with the invitation that it asks for, margot phone relay new changes the address and the key, margot phone <name> [colour] names this computer on the phone, margot phone relay off leaves the relay."


def rest():
    """Has the relay bring no phone, and keeps the place there for the next `margot phone`."""
    if KEPT.exists():
        os.replace(KEPT, REST)


def waiting():
    """The places that were left aside for another before they had come, the last first."""
    return sorted(NEXT.parent.glob("relay.next.*.json"), key=lambda file: file.stat().st_mtime, reverse=True)


def put(on):
    """Has another place come first, and keeps the one that was coming: its token, and the key of its account, are nowhere else."""
    if was := read(NEXT):
        setup.keep_secret(NEXT.with_name(f"relay.next.{hashlib.sha256(was['token'].encode()).hexdigest()[:12]}.json"), was)
    setup.keep_secret(NEXT, on)


@alone()
def change(*asked):
    """Joins a relay with an invitation, takes another address there, names or colours this computer, or leaves it. Without a word, keeps what is, and asks for the place or the certificate that did not come."""
    global ON
    if (came := read(NEXT)) and came["id"] == read().get("id"):  # In use already, when nothing was left to say it.
        NEXT.unlink()
    left = read(SHUT)
    here, words = read() or read(REST) or {name: value for name, value in left.items() if name not in ("why", "at")}, ()
    if asked and "." in asked[0] and len(asked) < 4:
        relay, invitation, *authority = asked if len(asked) > 1 else (asked[0], getpass.getpass("Paste the invitation, which is not shown: ").strip())
        if not (found := INVITATION.fullmatch(invitation)):
            sys.exit("This is no invitation: it is two words of 26 letters and digits, with a dash between them.")
        words = relay.lower(), *found.groups()
    # The same words again go on with the place that they have brought, which the relay gives to nobody else.
    joins = words and words[:2] != (here.get("relay"), here.get("id"))
    if asked == ("off",):
        # Whoever posed as this computer there may have the key.
        key.renew() if SHUT.exists() else key.forget()
        for file in (KEPT, NEXT, *waiting(), REST, CERTIFICATE, SHUT, UNSEEN):
            file.unlink(missing_ok=True)
        return print("The relay brings your phone here no more.")
    if SHUT.exists():
        print(f"This computer had left the relay by itself, as {left.get('why', 'its log says')}. If you do not know why, write to whoever runs the relay before you go on.", file=sys.stderr)
    if not joins:
        if SHUT.exists() and not read(NEXT):  # Another place that is coming takes this one's instead.
            if not sys.stdin.isatty():
                sys.exit("It goes back there for its owner alone: type margot phone relay in a terminal.")
            input("Press Enter to bring it back there, at another address and with every phone out until you let it in again, or Ctrl+C to stop here. ")
            # Whoever posed as this computer may have what its phones sent there, which would open it from then on.
            key.renew()
            if here:
                setup.keep_secret(KEPT, {**here, "label": acme.drawn(26)})
            for file in (REST, SHUT, UNSEEN):
                file.unlink(missing_ok=True)
        elif REST.exists() and not KEPT.exists() and not SHUT.exists():
            os.replace(REST, KEPT)
        ON = read()
    on = {} if words and not joins else read(NEXT)
    if asked == ("new",) and ON:
        # The address alone would not do: whoever sees the phone's network reads it, and a lost phone has the key.
        key.renew()
        return setup.keep_secret(KEPT, {**ON, "label": acme.drawn(26)})
    if asked and asked != ("new",) and not words:
        name, tint = phone.chosen(*asked)
        for file, kept in ((KEPT, ON), (NEXT, on)):
            if kept:
                setup.keep_secret(file, {**kept, **phone.called(kept, name or kept.get("called") or HOST, bool(name), tint)})
        return None if ON else sys.exit("Its certificate has not come yet: margot phone relay asks for it." if on else USAGE)
    if joins and (on.get("relay"), on.get("id"), on.get("invitation")) != words:
        on, aside = {"relay": words[0], "id": words[1], "invitation": words[2], "token": secrets.token_urlsafe(32), "label": acme.drawn(26), **phone.called(here, here.get("called") or HOST), **({"authority": Path(authority[0]).read_text()} if authority else {})}, None
        for file in waiting():
            if tuple(read(file).get(one) for one in ("relay", "id", "invitation")) == words:
                on, aside = read(file), file
        put(on)
        if aside:
            aside.unlink()
    elif asked == ("new",) or not (on or ON):
        sys.exit(USAGE)
    if not on and not acme.due(CERTIFICATE.read_text()):
        return None
    try:
        if "invitation" in on:
            try:
                placed(on)
            except Refusal:
                # What was refused goes, unless it had come, and what waited before it is back.
                if "key" not in on:
                    NEXT.unlink()
                    for file in waiting()[:1]:
                        os.replace(file, NEXT)
                raise
        if on:
            on.setdefault("key", acme.drawn_key())  # Kept with the place, as a certificate may be made whose answer is lost.
            setup.keep_secret(NEXT, on)
        if "authority" not in (on or ON):
            print("Its certificate comes from Let's Encrypt, whose terms apply: https://letsencrypt.org/repository/. It takes a minute at most.", file=sys.stderr, flush=True)
        made = on["key"] if on else own_key()
        certified(made, vouched(on or ON, made))
        if on:
            with moving():
                # The passkeys of its phones are for the address of before. Whoever posed as this computer there may have the key too.
                key.renew() if SHUT.exists() else key.forget()
                setup.keep_secret(KEPT, {one: value for one, value in on.items() if one not in ("key", "invitation")})
                for file in (NEXT, *waiting(), REST, SHUT, UNSEEN):
                    file.unlink(missing_ok=True)
    except (OSError, ValueError, KeyError) as error:
        if ON and not asked:  # What serves the phones goes on, and lets another one in.
            return print(f"{'The other place' if on else 'Another certificate'} did not come, and is asked for again the next time: {error}", file=sys.stderr)
        if isinstance(error, Refusal):
            sys.exit(f"The relay did not take this computer: {error}")
        sys.exit(f"This computer has no certificate from there yet: {error}\nmargot phone relay asks for it again, without the relay and the invitation{'' if here else ', and margot phone relay off gives it up'}.")


def show(port):
    """Checks that a phone reaches the page through the relay, then prints its address and a code."""
    for _ in range(30):
        try:
            said = urllib.request.urlopen(ORIGIN, timeout=SLOW_S, context=trusted(ON))
            break
        except urllib.error.HTTPError as answer:
            said = answer
            break
        except OSError as error:
            said = error
        time.sleep(0.5)
    else:
        sys.exit(f"The page does not answer through the relay: {said}")
    # A code brings a phone to whoever answers there: this computer alone, by all that is seen from outside.
    why, sure = impostor(ON)
    if sure:
        sys.exit(shut(why) or 1)
    if why:
        sys.exit(f"No phone may come in now, as {why}.")
    if said.status != 401:  # Its door, shut.
        sys.exit(f"Another page answers through the relay: {said.status}")
    try:
        proven = answering(ON) == own_mark()
    except OSError as error:
        sys.exit(f"No phone may come in now, as Margot cannot tell from this network who answers it: {error}")
    if not proven:
        sys.exit(shut("its address is answered with another key") or 1)
    if blind := unseen(by=time.time() - BLIND_S, but="key_there"):
        sys.exit(f"No phone may come in now, as Margot has not seen for hours whether someone poses as this computer: {blind}")
    if blind := unseen(but="key_there"):
        print(f"Margot could not see everything that tells whether someone poses as this computer, and looks again by itself: {blind}", file=sys.stderr)
    phone.told(ORIGIN, key.ask(f"http://localhost:{port}", door=True), "Let it make its passkey, then add the page to the home screen, and open it from there now: it opens with your face, your finger or your phone's code, and to nobody else. This code lets one phone in, within ten minutes: margot phone relay draws another, and margot phones lists those let in.")


def context():
    """What ends TLS here, for the page's own address alone."""
    one = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    one.minimum_version = ssl.TLSVersion.TLSv1_3
    one.set_alpn_protocols(["http/1.1"])
    one.load_cert_chain(CERTIFICATE)
    name = ORIGIN.removeprefix("https://").partition(":")[0]
    one.sni_callback = lambda _, asked, __: None if asked == name else ssl.ALERT_DESCRIPTION_UNRECOGNIZED_NAME
    return one


async def _copy(source, target, known=lambda: True):
    passed = 0
    try:
        while part := await source.read(1 << 16):
            passed += len(part)
            if passed > STRANGER_MAX and not known():
                break
            target.write(part)
            async with asyncio.timeout(QUIET_S):
                await target.drain()
    except TimeoutError:
        target.transport.abort()
    except OSError:
        pass
    finally:
        target.close()


async def _pass(serve, reader, writer):
    """Hands a phone's connection to the page's server, as if it had come by a port."""
    ours, theirs = socket.socketpair()
    known = serve(theirs)
    inner, back = await asyncio.open_connection(sock=ours)
    await asyncio.gather(_copy(reader, back), _copy(inner, writer, known))


async def _wait(serve, back):
    """One of the connections that wait at the relay, opened again once a phone has taken it or it was cut. The first one through wakes the others."""
    domain, _, port = ON["relay"].partition(":")
    slept = 1
    while True:
        while len(_tasks) >= CARRIED_MAX:
            await asyncio.sleep(0.5)
        writer = None
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection(domain, int(port or 443), ssl=trusted(ON), server_hostname=domain, ssl_shutdown_timeout=SLOW_S), SLOW_S)
            lasts(writer.get_extra_info("peercert"))
            # What dies while the computer sleeps is found once it wakes, a phone's connection too.
            line = writer.get_extra_info("socket")
            line.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
            line.setsockopt(socket.IPPROTO_TCP, getattr(socket, "TCP_KEEPIDLE", None) or socket.TCP_KEEPALIVE, 60)
            writer.write(json.dumps({"wait": {"id": ON["id"], "token": ON["token"], "name": ORIGIN.removeprefix("https://").partition(":")[0]}}).encode() + b"\n")
            answer = heard(await asyncio.wait_for(reader.readline(), SLOW_S))
            if "error" in answer:
                if refusal(answer) not in _refused and len(_refused) < 20:
                    log(f"The relay refuses this computer: {refusal(answer)}")
                    _refused.add(refusal(answer))
                slept = 300
            else:
                slept = 1
                back.set()
                _idle.add(writer)
                heard_at, until = -SLOW_S, time.monotonic() + FRESH_S * random.uniform(0.5, 1)
                while (said := await asyncio.wait_for(reader.read(1), QUIET_S)) == b"." and time.monotonic() < until:
                    if time.monotonic() - heard_at < SLOW_S:
                        raise ValueError("it speaks without end")
                    heard_at = time.monotonic()
                    writer.write(b".")
                    await asyncio.wait_for(writer.drain(), QUIET_S)
                if said == b"!":
                    writer.write(b"!")
                    task = asyncio.create_task(_pass(serve, reader, writer))
                    _tasks.add(task)
                    task.add_done_callback(_tasks.discard)
                    _idle.discard(writer)
                    writer = None
                    continue
        except (OSError, ValueError, TimeoutError, asyncio.TimeoutError):
            pass
        except Exception as error:  # Nothing that it sends may end this: the phone would wait for a restart.
            log(f"The relay is not understood: {error!r}"[:300])
        finally:
            _idle.discard(writer)
            if writer:
                writer.transport.abort()
        back.clear()
        try:
            await asyncio.wait_for(back.wait(), slept * random.uniform(0.5, 1))
        except (TimeoutError, asyncio.TimeoutError):
            slept = min(slept * 2, max(slept, RETRY_S))


async def _watch():
    """After the computer has slept, lets go the connections that waited: they are dead, and nothing has told them."""
    gap = time.time() - time.monotonic()
    while True:
        await asyncio.sleep(2)
        before, gap = gap, time.time() - time.monotonic()
        if gap - before > 10:
            for writer in list(_idle):
                writer.transport.abort()


async def _carry(serve):
    back, loop, task = asyncio.Event(), asyncio.get_running_loop(), asyncio.current_task()
    _running.append(lambda: loop.call_soon_threadsafe(task.cancel))
    await asyncio.gather(_watch(), *(_wait(serve, back) for _ in range(WAITING)))


def start(serve):
    """Takes what the relay brings to `serve`, for as long as Margot runs."""
    least, most = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (max(least, min(FILES, most)), most))
    def run():
        with contextlib.suppress(asyncio.CancelledError):  # By `shut`.
            asyncio.run(_carry(serve))

    threading.Thread(target=run, daemon=True).start()


@alone()
def renewed():
    """Has another certificate made for the same key once this one is due, and changes nothing else, as this computer may leave the relay meanwhile. Whether there is a new one."""
    if not acme.due(CERTIFICATE.read_text()):
        return False
    made = own_key()
    certified(made, vouched(ON, made))
    return True


if __name__ == "__main__":
    verb, *given = sys.argv[1:]
    try:
        {"change": change, "rest": rest, "serve": show}[verb](*given)
    except (KeyboardInterrupt, EOFError):
        sys.exit(1)
