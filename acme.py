"""Certificates from Let's Encrypt (RFC 8555) for the names that a record in the DNS proves. It takes the request alone: the key of a certificate stays where it was made."""
import base64
import hashlib
import http.client
import json
import os
import secrets
import ssl
import subprocess
import time
import urllib.error
import urllib.request

DIRECTORY = os.environ.get("MARGOT_ACME") or "https://acme-v02.api.letsencrypt.org/directory"
RESOLVER = os.environ.get("MARGOT_RESOLVER") or "https://cloudflare-dns.com/dns-query"
CNAME, CAA = 5, 257
SLOW_S, SETTLED_S = 20, 120


def openssl(*args, asked=None):
    """Runs openssl, which reads an argument in bytes as a file: a key is never written on the disk for it, nor shown in the list of processes."""
    pipes, said = [], []
    for one in args:
        if isinstance(one, bytes):
            read, write = os.pipe()
            pipes.append(read)
            os.write(write, one)
            os.close(write)
            one = f"/dev/fd/{read}"
        said.append(one)
    try:
        done = subprocess.run(["openssl", *said], input=asked.encode() if isinstance(asked, str) else asked, capture_output=True, pass_fds=pipes)
    finally:
        for one in pipes:
            os.close(one)
    if done.returncode:
        raise OSError(f"openssl {args[0]} failed: {done.stderr.decode(errors='replace').strip()[-300:]}")
    return done.stdout


def drawn(size):
    """A word that nobody guesses, once it is long enough, and that a name in the DNS may hold."""
    return "".join(secrets.choice("abcdefghijklmnopqrstuvwxyz234567") for _ in range(size))


def drawn_key():
    return openssl("ecparam", "-name", "prime256v1", "-genkey", "-noout").decode()


def key_from(secret):
    """The key that the secret of an invitation stands for, always the same."""
    number = hashlib.sha256(f"account {secret}".encode()).digest()
    return openssl("ec", "-inform", "DER", asked=bytes.fromhex("30310201010420") + number + bytes.fromhex("a00a06082a8648ce3d030107")).decode()


def code_from(secret):
    """What a relay is told of that secret, which it knows again, and which leads to nothing else."""
    return hashlib.sha256(f"join {secret}".encode()).hexdigest()


def requested(name, key):
    """What asks for a certificate of a key, for a name."""
    return openssl("req", "-new", "-sha256", "-key", key.encode(), "-subj", f"/CN={name}", "-addext", f"subjectAltName=DNS:{name}").decode()


def public_key(certificate):
    """The public key in a certificate in DER, as the public logs give its hash."""
    def parts(data):
        at = 0
        while at < len(data):
            size, start = data[at + 1], at + 2
            if size & 0x80:
                start += size & 0x7F
                size = int.from_bytes(data[at + 2:start], "big")
            yield data[at], data[at:start + size], data[start:start + size]
            at = start + size

    body = next(parts(next(parts(certificate))[2]))[2]
    # Its version, which it may leave out, then its number, the way it is signed, who signed it, its dates, whom it names, and the key.
    return [whole for tag, whole, _ in parts(body) if tag != 0xA0][5]


def due(certificate):
    """Whether two thirds of a certificate's life are over."""
    start, end = (ssl.cert_time_to_seconds(line.partition("=")[2]) for line in openssl("x509", "-noout", "-dates", asked=certificate).decode().splitlines())
    return time.time() > start + (end - start) * 2 / 3


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def flat(signature):
    """The two numbers of an openssl signature side by side, as this protocol writes them."""
    at, numbers = 2, b""
    for _ in range(2):
        end = at + 2 + signature[at + 1]
        numbers += signature[at + 2:end].lstrip(b"\0").rjust(32, b"\0")
        at = end
    return numbers


def fetch(asked):
    """An answer's code, headers and text, whatever the code. A network that fails raises OSError, however it does."""
    try:
        try:
            answer = urllib.request.urlopen(asked, timeout=SLOW_S)
        except urllib.error.HTTPError as refusal:
            answer = refusal
        with answer:
            return answer.status, answer.headers, answer.read().decode()
    except http.client.HTTPException as error:
        raise OSError(f"the answer was cut: {error!r}")


def named(key):
    """A public key as this protocol writes it."""
    public = openssl("ec", "-in", key.encode(), "-pubout", "-outform", "DER")[-64:]
    return {"crv": "P-256", "kty": "EC", "x": b64(public[:32]), "y": b64(public[32:])}


def sealed(key, head, said):
    """A message signed with a key, its text empty when there is nothing to say."""
    head, body = b64(json.dumps({"alg": "ES256", **head}).encode()), b64(b"" if said is None else json.dumps(said).encode())
    return {"protected": head, "payload": body, "signature": b64(flat(openssl("dgst", "-sha256", "-sign", key.encode(), asked=f"{head}.{body}")))}


class Account:
    """An account at the authority, which its key alone opens. A `new` one accepts the authority's terms; without it, a key that has no account raises OSError."""

    def __init__(self, key, new=False):
        self.key, self.nonce, self.at, self.public = key, None, None, named(key)
        self.mark = b64(hashlib.sha256(json.dumps(self.public, separators=(",", ":")).encode()).digest())
        self.places = json.loads(fetch(DIRECTORY)[2])
        self.at = self.post(self.places["newAccount"], {"termsOfServiceAgreed": True} if new else {"onlyReturnExisting": True})[0]

    def post(self, url, said=None):
        """Signs one request, which only reads when it says nothing. Gives where the answer lives, then its text."""
        for _ in range(4):
            if not self.nonce:
                self.nonce = fetch(urllib.request.Request(self.places["newNonce"], method="HEAD"))[1]["Replay-Nonce"]
            sent = sealed(self.key, {"nonce": self.nonce, "url": url, **({"kid": self.at} if self.at else {"jwk": self.public})}, said)
            code, headers, text = fetch(urllib.request.Request(url, json.dumps(sent).encode(), {"Content-Type": "application/jose+json"}))
            self.nonce = headers.get("Replay-Nonce")
            if code < 400:
                return headers.get("Location"), text
            why = json.loads(text)
            if not why.get("type", "").endswith(":badNonce"):  # It forgets the old ones, and has just given another.
                break
        raise OSError(f"Let's Encrypt refused: {why.get('detail', code)}")

    def change(self, key):
        """Puts the account under another key: whoever had the one before can do nothing with it from then on."""
        url = self.places["keyChange"]
        self.post(url, sealed(key, {"jwk": named(key), "url": url}, {"account": self.at, "oldKey": self.public}))

    def settled(self, url, *good):
        """What the authority has made of a proof or an order, once it is valid, or as far as that."""
        end = time.monotonic() + SETTLED_S
        while (one := json.loads(self.post(url)[1]))["status"] in ("pending", "processing") and time.monotonic() < end:
            time.sleep(1)
        if one["status"] not in (good or ("valid",)):
            why = [part["error"].get("detail", "") for part in (one, *one.get("challenges", [])) if "error" in part]
            raise OSError(f"Let's Encrypt found it {one['status']}: {' '.join(why)}")
        return one

    def certificate(self, name, request, place):
        """The certificate of a request, which must ask for this very name, with those that vouch for it. `place` has the DNS show a text as the name's proof."""
        at, order = self.post(self.places["newOrder"], {"identifiers": [{"type": "dns", "value": name}]})
        order = json.loads(order)
        for url in order["authorizations"]:
            proof = json.loads(self.post(url)[1])
            if proof["status"] == "valid":  # It remembers for a while.
                continue
            challenge = next((one for one in proof["challenges"] if one["type"] == "dns-01"), None)
            if not challenge:
                raise OSError("Let's Encrypt offers no proof by the DNS")
            place(b64(hashlib.sha256(f"{challenge['token']}.{self.mark}".encode()).digest()))
            self.post(challenge["url"], {})
            self.settled(url)
        if self.settled(at, "ready", "valid")["status"] == "ready":
            self.post(order["finalize"], {"csr": b64(openssl("req", "-outform", "DER", asked=request))})
        return self.post(self.settled(at)["certificate"])[1]


def locks(name):
    """Who the DNS lets have certificates made for a name, by the records that it finds there or behind the name that this one stands for, which name that is, and whether they are signed. Raises OSError when it does not say."""
    code, _, text = fetch(urllib.request.Request(f"{RESOLVER}?name={name}&type=CAA", headers={"Accept": "application/dns-json"}))
    said = json.loads(text) if code == 200 else {}
    if said.get("Status") not in (0, 3):  # Found, or no such name.
        raise OSError(f"the DNS could not be read: {code} {said.get('Status', '')}")
    found = said.get("Answer", [])
    return sorted(plain(one["data"]) for one in found if one["type"] == CAA), [name, *(one["data"].lower().rstrip(".") for one in found if one["type"] == CNAME)][-1], said.get("AD") is True


def plain(record):
    """A CAA record as its owner writes it, which a resolver may give in hexadecimal."""
    if not record.startswith("\\#"):
        return record
    said = bytes.fromhex("".join(record.split()[2:]))
    end = 2 + said[1]
    return f'{said[0]} {said[2:end].decode(errors="replace")} "{said[end:].decode(errors="replace")}"'


def lock(account):
    """The record that leaves an account alone to have certificates made, and only by the DNS: whoever holds the server that the names lead to has neither."""
    return f'0 issue "letsencrypt.org; validationmethods=dns-01; accounturi={account}"'


# What leaves nobody at all.
SHUT = '0 issue ";"'


class Unlocked(OSError):
    """The DNS lets someone else have a certificate."""


def guard(name, account, address):
    """Raises Unlocked unless the DNS leaves this account alone to have certificates made for a computer's name, and nobody for its addresses, which all lead to the relay: the one that its phones open, and another that nothing asks for by itself."""
    gate = f"gate.{name.partition('.')[2]}"
    for asked, wanted, end in ((name, lock(account), name), (address, SHUT, gate), (f"{secrets.token_hex(13)}.{name}", SHUT, gate)):
        found, leads, signed = locks(asked)
        what = "its address" if asked == address else asked
        if found != [wanted]:
            raise Unlocked(f"someone else could have a certificate made for this computer: the DNS says {' and '.join(found) or 'nothing'} for {what}, where it should say {wanted}")
        if leads != end:
            raise Unlocked(f"its phones could be brought elsewhere: the DNS leads {what} to {leads}, where it should lead to {end}")
        if not signed:  # Whoever stands between Let's Encrypt and the DNS could then answer it in its place.
            raise Unlocked(f"someone else could have a certificate made for this computer: the DNS of {name} is not signed (DNSSEC)")
