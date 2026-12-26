"""`margot phone`: the page on the owner's phone, which Tailscale carries there, naming who asks for it."""
import json
import os
import pwd
import re
import shutil
import socket
import subprocess
import sys
import time
import zlib
from pathlib import Path

import key
import qr
import register
import setup
import terminal

HERE = Path(__file__).resolve().parent
KEPT = register.REGISTER.with_name("phone.json")
NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
INSTALLER = "brew install --cask tailscale-app" if sys.platform == "darwin" else "curl -fsSL https://tailscale.com/install.sh | sh"
# The two ends of the logo's colour, and of those that tell this Margot from another of the same owner on their phone.
OWN = ("#ff9a5a", "#e5487f")
TINTS = {"blue": ("#5aa2ff", "#5b4be5"), "graphite": ("#98a1b3", "#434a5a"), "green": ("#4fd18b", "#0e8f8a")}
COLOURS = ("orange", *TINTS)


def read():
    try:
        return json.loads(KEPT.read_text())
    except (OSError, ValueError):
        return {}


ON = read()  # Once, as the page: `margot phone` restarts Margot.


def chosen(name="", tint="", *more):
    """The name and the colour that the owner gives this computer on their phone. A colour alone leaves its name."""
    if name in COLOURS and not tint:
        name, tint = "", name
    if name and not NAME.fullmatch(name):
        sys.exit("A computer's name on the phone takes small letters, digits and dashes.")
    if more or tint and tint not in COLOURS:
        sys.exit(f"A computer's colour on the phone is {', '.join(COLOURS[:-1])} or {COLOURS[-1]}.")
    return name, tint


def called(was, name, given=False, tint=""):
    """What `margot phone` notes for the phone's home screen, where another Margot of the same owner may stand: Margot's own name and colour, unless the owner gives others to this computer, now or before, or it has no screen."""
    screen = setup.has_screen()
    tint = tint or was.get("tint") or ("" if screen else sorted(TINTS)[zlib.crc32(name.encode()) % len(TINTS)])
    return {**({"called": name} if given or was.get("called") or not screen else {}), **({"tint": tint} if tint else {})}


def dressed(on):
    """The logo, the icon and the name that a browser and a phone's home screen show, those of this computer once it has its own."""
    logo, icon, manifest = (HERE / "logo.svg").read_text(), HERE / "icon.png", json.loads((HERE / "manifest.json").read_text())
    if on.get("tint") in TINTS:
        icon = HERE / "icons" / f"{on['tint']}.png"
        for own, its in zip(OWN, TINTS[on["tint"]]):
            logo = logo.replace(own, its)
    manifest["name"] = on.get("called") or manifest["name"]
    return {"/logo.svg": ("image/svg+xml", logo.encode()), "/icon.png": ("image/png", icon.read_bytes()), "/manifest.json": ("application/manifest+json", json.dumps(manifest).encode())}


def origin(host, login):
    """The page's origin on the owner's phone, for a request that Tailscale passed, or None when it comes from anyone else."""
    return ON["origin"] if ON and login == ON["login"] and f"//{host}" == ON["origin"].partition(":")[2] else None


def tailscale(*args, **more):
    return subprocess.run([terminal.find("tailscale"), *args], **more)


def status():
    try:
        return json.loads(tailscale("status", "--json", capture_output=True, text=True, timeout=10).stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return {}


def label(now):
    """The name that this computer's address starts with in Tailscale, empty before it is signed in."""
    return now.get("Self", {}).get("DNSName", "").partition(".")[0]


def published(name, *before):
    """Has the owner agree to what nothing undoes."""
    if sys.stdin.isatty():
        print(*before, f"The certificate of its address makes this name public for good: {name}. margot phone <name> gives another.", sep="\n")
        input("Press Enter to go on, or Ctrl+C to stop here. ")


def agreed(name):
    """Has Tailscale here, by its official installer, once the owner knows which name becomes public. Returns that name."""
    here = shutil.which(terminal.find("tailscale"))
    kept = ON["origin"].removeprefix("https://").partition(".")[0] if ON else ""
    if not here and (not sys.stdin.isatty() or sys.platform == "darwin" and not setup.installed("brew")):
        sys.exit(f"Install Tailscale first ({INSTALLER}, or https://tailscale.com/download), then run margot phone again.")
    name = name or kept or label(status()) or re.sub(r"[^a-z0-9]+", "-", socket.gethostname().partition(".")[0].lower()).strip("-")
    if not here or name != kept:
        published(name, "Your phone opens this page through Tailscale, a private network between your own devices, free for personal use.", *([] if here else [f"Its official installer runs first, and asks for your password: {INSTALLER}"]))
    if not here and (subprocess.run(["/bin/sh", "-c", INSTALLER]).returncode or not shutil.which(terminal.find("tailscale"))):
        sys.exit("Tailscale is not installed. margot phone tries again.")
    return name


def allowed():
    """Lets this account command Tailscale, which obeys root alone at first on Linux. Gives the setting that says so."""
    if sys.platform == "darwin" or not os.getuid():
        return []
    mine = f"--operator={pwd.getpwuid(os.getuid()).pw_name}"
    if tailscale("set", mine, capture_output=True).returncode:
        print("Tailscale takes its orders from root alone at first: sudo lets this account give them too.", flush=True)
        if subprocess.run(["sudo", terminal.find("tailscale"), "set", mine]).returncode:
            sys.exit(1)
    return [mine]


def joined(settings=()):
    """Tailscale's state once this computer is signed in to it, which only the owner can do."""
    now = status()
    if now.get("BackendState") != "Running":
        if sys.platform == "darwin":
            print("Sign in to Tailscale in the window it opens, and allow what it asks: this goes on by itself.", flush=True)
            subprocess.run(["open", "-a", "Tailscale"])
        else:
            stopped = now.get("BackendState") == "Stopped"
            if not stopped:
                print("Sign in to Tailscale by this code or this address: this goes on by itself.", flush=True)
            # Beside an option, it wants every setting it has told again, a name given before for one. Alone, it signs in with them all, by an address.
            if (stopped or tailscale("up", "--qr", *settings).returncode) and tailscale("up").returncode:
                sys.exit(1)
        while (now := status()).get("BackendState") != "Running":
            time.sleep(2)
    return now


def named(name):
    """Tailscale's state once this computer's address has the name, with a number after it when another device has it too."""
    for _ in range(20):
        now = status()
        if re.fullmatch(rf"{name}(-\d+)?", label(now)):
            return now
        time.sleep(0.5)
    sys.exit(f"Tailscale does not give this computer the name {name}: run margot phone {name} again, or margot phone to keep the name it has.")


def on(port, *given):
    """Notes the page's address in Tailscale and who may ask there, for Margot to read before Tailscale passes anything on."""
    name, tint = chosen(*given)
    told = agreed(name)
    now = joined(allowed())
    if now["Self"].get("Tags"):
        sys.exit("Tailscale holds this computer under a tag, as nobody's own, and Margot answers one person's devices alone: sign it in as yourself, then run margot phone again.")
    if name:
        if now["Self"]["HostName"] != name and tailscale("set", f"--hostname={name}").returncode:
            sys.exit(1)
        now = named(name)
    if not re.fullmatch(rf"{re.escape(told)}(-\d+)?", label(now)):
        published(label(now))
    me = now["Self"]
    setup.keep_secret(KEPT, {"origin": f"https://{me['DNSName'].rstrip('.')}:{port}", "login": now["User"][str(me["UserID"])]["LoginName"], **called(ON, label(now), bool(name), tint)})


def off(port):
    if shutil.which(terminal.find("tailscale")):
        tailscale("serve", f"--https={port}", "off", capture_output=True)
    KEPT.unlink(missing_ok=True)
    print("Margot answers this computer alone again.")


def told(origin, code, last, *first):
    """Draws the page's address for the phone, its code in it, among the steps that come before and after there."""
    address = f"{origin}{key.DOOR}/{code}"
    steps = [*first, "Scan this with your phone: Margot opens, its code filled in."]
    print("", *(f"{n}. {step}" for n, step in enumerate(steps, 1)), "", qr.drawn(address), "", f"   Or open this there: {address}", sep="\n")
    print(f"{len(steps) + 1}. {last}")


def serve(port):
    """Has Tailscale pass the page on, for which it first fetches a certificate, then prints its address for the phone."""
    # On its own port, as another app of the owner's may be served on the usual one. Tailscale says where to allow certificates, once.
    if tailscale("serve", "--bg", "--yes", f"--https={port}", f"http://127.0.0.1:{port}", stdout=subprocess.DEVNULL if status().get("CertDomains") else None).returncode:
        sys.exit(1)
    address = f"{ON['origin']}/"
    seen = subprocess.run(["curl", "-sS", "--max-time", "90", "-o", os.devnull, "-w", "%{http_code}", address], capture_output=True, text=True)
    if seen.stdout != "401":  # Its page without the key.
        print(f"Margot did not answer there yet: {seen.stderr.strip() or f'error {seen.stdout}'}. If that lasts, run margot restart.")
    code = key.ask(f"http://localhost:{port}")
    told(ON["origin"], code, f"Add it to the home screen, and open it from there now. If it asks for a code, it is {key.shown(code)} for ten minutes, and margot key prints another.", f"On your phone, install the Tailscale app and sign in to it as {ON['login']}.")


if __name__ == "__main__":
    verb, *rest = sys.argv[1:]
    try:
        {"on": on, "off": off, "serve": serve}[verb](*rest)
    except (KeyboardInterrupt, EOFError):
        sys.exit(1)
