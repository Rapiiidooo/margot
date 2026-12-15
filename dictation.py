"""Dictation done on this computer: Apple's speech model on a Mac that has it, Vosk's elsewhere, each downloaded once when the owner agrees.

The page sends the microphone's sound, and a helper, `dictate.swift` or `dictate.py`, answers with one JSON line per event:
a state, the words heard so far, the words made final, a missing model, a download's progress, or an error.
"""
import hashlib
import json
import os
import platform
import queue
import re
import secrets
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from functools import partial
from pathlib import Path

HERE = Path(__file__).resolve().parent
SYSTEM, MACHINE = platform.system(), platform.machine().lower()
LANG = re.compile(r"[A-Za-z]{2,3}(?:[-_][A-Za-z0-9]{1,8})*")
AUDIO_MAX = 4 << 20
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def cache_folder():
    if SYSTEM == "Darwin":
        return Path.home() / "Library" / "Caches" / "margot"
    if SYSTEM == "Windows":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "margot"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "margot"


CACHE = cache_folder()
VOSK = CACHE / "vosk"
SWIFT = HERE / "dictate.swift"
# Vosk's library comes in its wheels on PyPI, whose files never change: each one's address, size and SHA-256.
MAC_WHEEL = ("https://files.pythonhosted.org/packages/44/19/5e8299237bc2005c3d155d3b48adba6fd6484465ad5c970302fc1d37947d/vosk-0.3.44-py3-none-macosx_10_6_universal2.whl", 4710953, "029d0b3d6a5cff874c575b8a5814a4cccfb37608cff52e846c02a8c67a882801")
WHEELS = {
    ("Darwin", "arm64"): MAC_WHEEL,
    ("Darwin", "x86_64"): MAC_WHEEL,
    ("Linux", "x86_64"): ("https://files.pythonhosted.org/packages/fc/ca/83398cfcd557360a3d7b2d732aee1c5f6999f68618d1645f38d53e14c9ff/vosk-0.3.45-py3-none-manylinux_2_12_x86_64.manylinux2010_x86_64.whl", 7173758, "25e025093c4399d7278f543568ed8cc5460ac3a4bf48c23673ace1e25d26619f"),
    ("Linux", "aarch64"): ("https://files.pythonhosted.org/packages/a4/23/3130a69fa0bf4f5566a52e415c18cd854bf561547bb6505666a6eb1bb625/vosk-0.3.45-py3-none-manylinux2014_aarch64.whl", 2368543, "54efb47dd890e544e9e20f0316413acec7f8680d04ec095c6140ab4e70262704"),
    ("Linux", "armv7l"): ("https://files.pythonhosted.org/packages/32/6d/728d89a4fe8d0573193eb84761b6a55e25690bac91e5bbf30308c7f80051/vosk-0.3.45-py3-none-linux_armv7l.whl", 2388263, "4221f83287eefe5abbe54fc6f1da5774e9e3ffcbbdca1705a466b341093b072e"),
    ("Windows", "amd64"): ("https://files.pythonhosted.org/packages/c0/4c/deb0861f7da9696f8a255f1731bb73e9412cca29c4b3888a3fcb2a930a59/vosk-0.3.45-py3-none-win_amd64.whl", 13997596, "6994ddc68556c7e5730c3b6f6bad13320e3519b13ce3ed2aa25a86724e7c10ac"),
}
LIBRARY = {"Darwin": "libvosk.dyld", "Windows": "libvosk.dll"}.get(SYSTEM, "libvosk.so")
MODELS = "https://alphacephei.com/vosk/models/model-list.json"
# Vosk names a few languages its own way.
ALIASES = {"en": "en-us", "zh": "cn", "uk": "ua", "kk": "kz", "vi": "vn"}


def has_apple():
    """SpeechAnalyzer came with macOS 26, and Apple's command line tools compile its helper."""
    if SYSTEM != "Darwin" or int((platform.mac_ver()[0] or "0").split(".")[0]) < 26:
        return False
    try:
        return subprocess.run(["xcode-select", "-p"], capture_output=True).returncode == 0
    except OSError:
        return False


ENGINE = "apple" if has_apple() else "vosk" if (SYSTEM, MACHINE) in WHEELS else None
_sessions = {}
_guard = threading.Lock()
_compiling = threading.Lock()


def event(**fields):
    return json.dumps(fields).encode() + b"\n"


class Session:
    """A dictation or a download, for as long as the page reads it: its leaving stops the helper."""

    def __init__(self, steps):
        self.id = secrets.token_hex(8)
        self.process = None
        self.writing = threading.Lock()
        self.steps = steps(self)

    def run(self, client, send):
        with _guard:
            _sessions[self.id] = self
        try:
            for line in self.steps:
                if select.select([client], [], [], 0)[0]:  # The page sends nothing more on this connection: it has left.
                    return
                if line:
                    send(line)
        except ConnectionError:
            raise
        except OSError as error:
            send(event(error=f"Dictation stopped: {error}"))
        finally:
            self.steps.close()
            with _guard:
                _sessions.pop(self.id, None)
            if self.process:
                self.process.kill()
                self.process.wait()


def listen(lang, rate):
    """A dictation in a language, of mono 16-bit sound at a rate."""
    lang, rate = checked(lang), int(rate)
    if not 8000 <= rate <= 192000:
        raise ValueError(rate)
    return Session(lambda one: apple(one, lang, str(rate)) if ENGINE == "apple" else vosk(one, lang, str(rate)))


def install(lang):
    """The download of a language's model."""
    lang = checked(lang)
    return Session(lambda one: apple(one, "--install", lang) if ENGINE == "apple" else vosk_install(lang))


def checked(lang):
    if not ENGINE or not LANG.fullmatch(str(lang)):
        raise ValueError(lang)
    return str(lang)


def hear(name, audio):
    """Passes the page's sound to its dictation. False once it has ended."""
    one = _sessions.get(name)
    try:
        with one.writing:
            one.process.stdin.write(audio)
            one.process.stdin.flush()
    except (AttributeError, OSError, ValueError):
        return False
    return True


def stop(name):
    """Ends a dictation's sound: its helper makes the last words final, then ends."""
    one = _sessions.get(name)
    try:
        with one.writing:
            one.process.stdin.close()
    except (AttributeError, OSError):
        return False
    return True


def relay(session, command):
    """Starts a helper and yields its lines, or nothing each second, so that the page's leaving is seen."""
    session.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NO_WINDOW)
    lines = queue.Queue()

    def read():
        for line in session.process.stdout:
            lines.put(line)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    told = False
    while (line := next_line(lines)) is not None:
        told = told or line.startswith(b'{"error"')
        yield line
    if session.process.wait() and not told:
        yield event(error="Dictation stopped: its helper failed")


def next_line(lines):
    try:
        return lines.get(timeout=1)
    except queue.Empty:
        return b""


def apple(session, *arguments):
    """Apple's helper, compiled once per version of its source. Its file stays `dictate`, the name macOS keeps its models under."""
    built = CACHE / hashlib.sha256(SWIFT.read_bytes()).hexdigest()[:12] / "dictate"
    if not built.exists():
        yield event(state="preparing")
        with _compiling:
            if not built.exists():
                CACHE.mkdir(parents=True, exist_ok=True)
                with tempfile.TemporaryDirectory(dir=CACHE) as work:
                    done = subprocess.run(["swiftc", "-O", "-parse-as-library", "-swift-version", "5", "-o", f"{work}/dictate", str(SWIFT)], capture_output=True, text=True)
                    if done.returncode:
                        print(done.stderr or done.stdout, file=sys.stderr)
                        yield event(error="dictate.swift did not compile: margot.log says why")
                        return
                    built.parent.mkdir(exist_ok=True)
                    Path(work, "dictate").replace(built)
    yield from relay(session, [str(built), *arguments])


def tongues(lang):
    """The codes of Vosk's models that may serve a language, the closest first."""
    tag = lang.lower().replace("_", "-")
    first = tag.split("-")[0]
    return list(dict.fromkeys([tag, first, ALIASES.get(first, first)]))


def vosk(session, lang, rate):
    model = next((one for code in tongues(lang) if (one := VOSK / "models" / code).is_dir()), None)
    if not model or not (VOSK / "lib" / LIBRARY).exists():
        yield event(missing=lang)
        return
    yield from relay(session, [sys.executable, "-I", str(HERE / "dictate.py"), str(VOSK / "lib" / LIBRARY), str(model), rate])


def vosk_install(lang):
    """Downloads Vosk's library and the small model of a language, each checked against its digest."""
    try:
        with urllib.request.urlopen(MODELS, timeout=30) as answer:
            listed = json.load(answer)
    except (OSError, ValueError) as error:
        yield event(error=f"Vosk's list of models did not load: {error}")
        return
    model = next((one for code in tongues(lang) for one in listed if one.get("lang") == code and one.get("type") == "small" and one.get("obsolete") == "false"), None)
    if not model:
        yield event(error=f"Vosk has no speech model for {lang}")
        return
    parts = [] if (VOSK / "lib" / LIBRARY).exists() else [(*WHEELS[(SYSTEM, MACHINE)], "sha256", unpack_library)]
    parts.append((model["url"], int(model["size"]), model["md5"], "md5", partial(unpack_model, model["lang"])))
    total, before, shown = sum(part[1] for part in parts), 0, 0.0
    VOSK.mkdir(parents=True, exist_ok=True)
    try:
        with tempfile.TemporaryDirectory(dir=VOSK) as work:
            for address, size, digest, kind, unpack in parts:
                file = Path(work) / "download"
                for got in download(address, file, kind, digest):
                    if time.monotonic() - shown < 0.5:
                        yield b""
                        continue
                    shown = time.monotonic()
                    yield event(progress=round(min((before + got) / total, 1), 3))
                before += size
                unpack(file, Path(work))
    except (OSError, ValueError, zipfile.BadZipFile) as error:
        yield event(error=f"The speech model did not download: {error}")
        return
    yield event(state="installed")


def download(address, file, kind, digest):
    """Yields how many bytes have come, then checks them against their digest."""
    check, got = hashlib.new(kind), 0
    with urllib.request.urlopen(address, timeout=60) as answer, open(file, "wb") as out:
        while chunk := answer.read(1 << 16):
            out.write(chunk)
            check.update(chunk)
            got += len(chunk)
            yield got
    if check.hexdigest() != digest:
        raise ValueError(f"{address.rsplit('/', 1)[-1]} does not match its digest")


def unpack_library(wheel, work):
    """Keeps the wheel's native libraries: Vosk's, and on Windows the runtime beside it."""
    into = work / "lib"
    into.mkdir()
    with zipfile.ZipFile(wheel) as archive:
        for name in archive.namelist():
            folder, _, file = name.partition("/")
            if folder == "vosk" and "/" not in file and file.endswith((".so", ".dyld", ".dll")):
                (into / file).write_bytes(archive.read(name))
    settle(into, VOSK / "lib")


def unpack_model(code, archive_file, work):
    """Unpacks a model, whose files sit in one folder of its archive, into the folder of its language."""
    into = work / "model"
    with zipfile.ZipFile(archive_file) as archive:
        for member in archive.infolist():
            inner = Path(*Path(member.filename).parts[1:])
            if member.is_dir() or not inner.parts or inner.is_absolute() or ".." in inner.parts:
                continue
            (into / inner).parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member) as source, open(into / inner, "wb") as target:
                shutil.copyfileobj(source, target)
    settle(into, VOSK / "models" / code)


def settle(folder, place):
    if place.exists():
        shutil.rmtree(place)
    place.parent.mkdir(parents=True, exist_ok=True)
    folder.replace(place)
