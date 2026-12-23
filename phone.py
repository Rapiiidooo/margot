"""`margot phone`: the page on the owner's phone, which Tailscale carries there, naming who asks for it."""
import json
import os
import re
import shutil
import subprocess
import sys
import time

import key
import register
import setup
import terminal

KEPT = register.REGISTER.with_name("phone.json")
NAME = re.compile(r"[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?")
INSTALL = "Install Tailscale first (brew install --cask tailscale-app on a Mac, or https://tailscale.com/download), then run margot phone again."
# CoreImage draws the code, two of its rows in each line of text.
QR = """ObjC.import("AppKit"); ObjC.import("CoreImage");
function run() {
  const text = $.NSString.alloc.initWithDataEncoding($.NSFileHandle.fileHandleWithStandardInput.readDataToEndOfFile, 4);
  const made = $.CIFilter.filterWithName("CIQRCodeGenerator");
  made.setValueForKey(text.dataUsingEncoding(4), "inputMessage");
  const bits = $.NSBitmapImageRep.alloc.initWithCIImage(made.outputImage);
  const [wide, high] = [Number(bits.pixelsWide), Number(bits.pixelsHigh)];
  const light = (x, y) => y >= high || bits.colorAtXY(x, y).redComponent > 0.5;
  return Array.from({ length: Math.ceil(high / 2) }, (_, k) => Array.from({ length: wide }, (_, x) => " ▄▀█"[2 * light(x, 2 * k) + light(x, 2 * k + 1)]).join("")).join("\\n");
}"""


def read():
    try:
        return json.loads(KEPT.read_text())
    except (OSError, ValueError):
        return {}


ON = read()  # Once, as the page: `margot phone` restarts Margot.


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


def joined():
    """Tailscale's state once this computer is signed in to it, which only the owner can do."""
    now = status()
    if now.get("BackendState") != "Running":
        if sys.platform == "darwin":
            print("Sign in to Tailscale in the window it opens, and allow what it asks: this goes on by itself.", flush=True)
            subprocess.run(["open", "-a", "Tailscale"])
        elif tailscale("up").returncode:
            sys.exit(1)
        while (now := status()).get("BackendState") != "Running":
            time.sleep(2)
    return now


def named(name):
    """Tailscale's state once this computer's address has the name, with a number after it when another device has it too."""
    for _ in range(20):
        now = status()
        if re.fullmatch(rf"{name}(-\d+)?", now.get("Self", {}).get("DNSName", "").partition(".")[0]):
            return now
        time.sleep(0.5)
    sys.exit(f"Tailscale does not give this computer the name {name}: run margot phone {name} again, or margot phone to keep the name it has.")


def on(port, name=""):
    """Notes the page's address in Tailscale and who may ask there, for Margot to read before Tailscale passes anything on."""
    if not shutil.which(terminal.find("tailscale")):
        sys.exit(INSTALL)
    if name and not NAME.fullmatch(name):
        sys.exit("A computer's name in Tailscale takes small letters, digits and dashes.")
    now = joined()
    if name:
        if now["Self"]["HostName"] != name and tailscale("set", f"--hostname={name}").returncode:
            sys.exit(1)
        now = named(name)
    me = now["Self"]
    setup.keep_secret(KEPT, {"origin": f"https://{me['DNSName'].rstrip('.')}:{port}", "login": now["User"][str(me["UserID"])]["LoginName"]})


def off(port):
    if shutil.which(terminal.find("tailscale")):
        tailscale("serve", f"--https={port}", "off", capture_output=True)
    KEPT.unlink(missing_ok=True)
    print("Margot answers this computer alone again.")


def serve(port):
    """Has Tailscale pass the page on, for which it first fetches a certificate, then prints its address for the phone."""
    # On its own port, as another app of the owner's may be served on the usual one. Tailscale says where to allow certificates, once.
    if tailscale("serve", "--bg", "--yes", f"--https={port}", f"http://127.0.0.1:{port}", stdout=subprocess.DEVNULL if status().get("CertDomains") else None).returncode:
        sys.exit(1)
    address = f"{ON['origin']}/"
    seen = subprocess.run(["curl", "-sS", "--max-time", "90", "-o", os.devnull, "-w", "%{http_code}", address], capture_output=True, text=True)
    if seen.stdout != "401":  # Its page without the key.
        print(f"Margot did not answer there yet: {seen.stderr.strip() or f'error {seen.stdout}'}")
    code = key.ask(f"http://localhost:{port}")
    # The code goes by the input, as an argument would show in the list of processes.
    drawn = subprocess.run(["osascript", "-l", "JavaScript", "-e", QR], input=f"{address.rstrip('/')}{key.DOOR}?code={code}", capture_output=True, text=True).stdout.rstrip("\n") if sys.platform == "darwin" else ""
    for line in drawn.splitlines():
        print(f"\033[97;40m{line}\033[0m")
    print(f"{address}\nOpen it on your phone, signed in to Tailscale as {ON['login']}, then add it to the home screen, which asks for this code once: {key.shown(code)}. It lasts ten minutes, and margot key prints another.")


if __name__ == "__main__":
    verb, *rest = sys.argv[1:]
    try:
        {"on": on, "off": off, "serve": serve}[verb](*rest)
    except KeyboardInterrupt:
        sys.exit(1)
