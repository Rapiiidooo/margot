"""What the agents need on this computer: the tools they run in, signed in, a local model server, and the owner's own providers."""
import hashlib
import http.client
import json
import os
import platform
import re
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import catalog
import register
import terminal

TOOLS = {
    "claude": {"name": "Claude Code", "install": "curl -fsSL https://claude.ai/install.sh | bash", "signin": ["auth", "login"]},
    "codex": {"name": "Codex", "install": "curl -fsSL https://chatgpt.com/codex/install.sh | sh", "signin": ["login"], "signin_elsewhere": ["login", "--device-auth"]},
    "agy": {"name": "Antigravity", "install": "curl -fsSL https://antigravity.google/cli/install.sh | bash", "signin": ["login"], "signin_elsewhere": ["login", "--no-browser"]},
}
SIGNED_IN = {"claude": ["auth", "status", "--json"], "codex": ["login", "status"], "agy": ["login", "--status"]}
OLLAMA_INSTALL = "curl -fsSL https://ollama.com/install.sh | sh"
# A model's download, its name as $1: Ollama installed first when it is missing, and started when it does not answer.
PULL = f"""set -o pipefail
export PATH="$PATH:/usr/local/bin:/opt/homebrew/bin:$HOME/.local/bin"
command -v ollama >/dev/null || {{ {OLLAMA_INSTALL} || exit 1; }}
ollama list >/dev/null 2>&1 || {{ [ "$(uname)" = Darwin ] && open -a Ollama 2>/dev/null; }} || (nohup ollama serve >/dev/null 2>&1 &)
for _ in $(seq 30); do ollama list >/dev/null 2>&1 && break; sleep 1; done
ollama pull "$1"
"""
PROPOSED = 3
# What the system and the apps beside a model keep of the memory.
RESERVE = 8 * 2**30
# Ollama on this computer, never through a proxy of the environment.
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PROVIDERS = register.REGISTER.parent / "providers.json"
SETTINGS = register.REGISTER.parent / "claude"
# The models Claude Code asks for by role, all pointed at the one chosen, as a provider has none of Claude's.
ROLES = ("ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")
# Off for a local model: what Claude Code asks of it by itself, a suggestion after each turn and a recap minutes later, works this computer hard and loads the model again.
QUIET = {"CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false", "CLAUDE_CODE_ENABLE_AWAY_SUMMARY": "0"}
MODEL_NAME = re.compile(r"\w[\w.:/-]{0,99}")
NAME_MAX, MODELS_MAX = 40, 20
TOOLS_S, RECHECK_S, LOCAL_S, LOADED_S, CHECK_S, OLLAMA_S, DEVICE_S = 60, 4, 20, 4, 15, 2, 60
# A model leaves the memory at once unless an answer is under way: the page waits two seconds for it, then says so.
UNLOAD_TRIES = 10
# A model loads from the disk in seconds, or in minutes from a slow one.
LOAD_S = 300
_tools, _local, _loaded, _device, _capabilities = (0, {}), (0, {}), (0, []), (0, {}), {}
_checking, _keeping = threading.Lock(), threading.Lock()


def ollama_address(value):
    """Where Ollama listens, from `OLLAMA_HOST` read as Ollama reads it: port 11434 unless a port, or a scheme's own, says otherwise."""
    scheme, found, rest = value.strip().partition("://")
    if not found:
        scheme, rest = "http", value.strip()
    split = urllib.parse.urlsplit(f"//{rest}")
    try:
        port = split.port
    except ValueError:
        port = None
    port = port or ({"http": 80, "https": 443}.get(scheme, 11434) if found else 11434)
    # An address that means every interface to a server is this computer to a client.
    host = {"": "127.0.0.1", "0.0.0.0": "127.0.0.1", "::": "::1"}.get(split.hostname or "", split.hostname)
    return f"{scheme}://{f'[{host}]' if ':' in host else host}:{port}{split.path.rstrip('/')}"


OLLAMA_URL = ollama_address(os.environ.get("OLLAMA_HOST", ""))


def packaged(name):
    """The command that installs a package on this Linux, for its owner to run as it asks for their password."""
    how = {"apt-get": "apt-get install -y", "dnf": "dnf install -y", "pacman": "pacman -S"}
    return next((f"sudo {how[one]} {name}" for one in how if installed(one)), "")


def has_screen():
    """Whether a browser can open here, for whoever runs the command."""
    return platform.system() == "Darwin" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def installed(name):
    return os.sep in terminal.find(name)


def signed_in(tool):
    """Whether a tool is signed in, None when it does not say, which counts as signed in."""
    try:
        done = subprocess.run([terminal.find(tool), *SIGNED_IN[tool]], env=terminal.ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=CHECK_S)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if tool == "claude":
        try:
            return bool(json.loads(done.stdout)["loggedIn"])
        except (ValueError, KeyError, TypeError):
            return None
    return {0: True, 1: False}.get(done.returncode)


def state_of(tool):
    if not installed(tool):
        return "missing"
    # Codex and Antigravity have no background sessions: Margot keeps each of their agents in a tmux.
    if tool != "claude" and not installed("tmux"):
        return "tmux"
    return "signed-out" if signed_in(tool) is False else "ready"


def check():
    global _tools
    with ThreadPoolExecutor(len(TOOLS)) as pool:
        _tools = (time.time(), dict(zip(TOOLS, pool.map(state_of, TOOLS))))


def tools(fresh=False):
    """Each tool's state, `ready`, `missing`, `signed-out` or `tmux`, as a check takes seconds: `fresh` waits for states a few seconds old at most, as the setup asks, and a board takes the last ones, read again in the background once a minute old."""
    if fresh and time.time() - _tools[0] > RECHECK_S or not _tools[1]:
        with _checking:
            if time.time() - _tools[0] > RECHECK_S or not _tools[1]:
                check()
    elif time.time() - _tools[0] > TOOLS_S and _checking.acquire(blocking=False):

        def again():
            try:
                check()
            finally:
                _checking.release()

        threading.Thread(target=again, daemon=True).start()
    return _tools[1]


def ollama(path, asked=None, timeout=OLLAMA_S):
    body = json.dumps(asked).encode() if asked is not None else None
    try:
        with LOCAL.open(urllib.request.Request(f"{OLLAMA_URL}{path}", data=body, headers={"Content-Type": "application/json"}), timeout=timeout) as answer:
            return json.loads(answer.read())
    except http.client.HTTPException as error:  # what another server on Ollama's port may answer
        raise OSError(error) from error


def in_memory():
    """The models Ollama holds in memory, each with what it takes and when it leaves unless an agent uses it again, none when it does not say."""
    try:
        return [{"name": one["name"], "memory": one.get("size", 0), "until": int(datetime.fromisoformat(one["expires_at"]).timestamp())} for one in ollama("/api/ps")["models"]]
    except (OSError, ValueError, LookupError, TypeError, AttributeError, OverflowError):
        return []


def loaded():
    """What `in_memory` says, asked again once a few seconds old, and nothing while Ollama does not answer."""
    global _loaded
    if local()["state"] != "ready":
        return []
    if time.time() - _loaded[0] > LOADED_S:
        _loaded = (time.time(), in_memory())
    return _loaded[1]


def unload(model):
    """Takes a model out of the memory, once the answer it is giving is over. False when Ollama no longer holds it there."""
    global _loaded, _local
    if not any(one["name"] == model for one in in_memory()):
        return False
    try:
        ollama("/api/generate", {"model": model, "keep_alive": 0})
    except (OSError, ValueError):
        return False
    for _ in range(UNLOAD_TRIES):
        if not any(one["name"] == model for one in in_memory()):
            break
        time.sleep(0.2)
    _loaded, _local = (0, []), (0, {})
    return True


def load(model):
    """Puts a model that calls tools in the memory before its agent needs it. False when Ollama does not hold it, or did not load it."""
    global _loaded, _local
    if not any(one["name"] == model for one in local(fresh=True)["models"]):
        return False
    try:
        ollama("/api/generate", {"model": model}, timeout=LOAD_S)
    except (OSError, ValueError):
        return False
    _loaded, _local = (0, []), (0, {})
    return True


def local(fresh=False):
    """Ollama's state, the models it holds that call tools, as an agent must, with the memory each takes, what Ollama gives it when it runs or else what the catalog says, and those that make images."""
    global _local
    if not fresh and time.time() - _local[0] < LOCAL_S:
        return _local[1]
    try:
        held = ollama("/api/tags")["models"]
        running = {one["name"]: one for one in in_memory()}
        catalogued = catalog.models(refresh=False)
        known = {one["name"]: one["memory"] * 10**9 for one in [*catalogued["models"], *catalogued["uncensored"]]}
        models, images = [], []
        for one in held:
            if one.get("digest") not in _capabilities:
                try:
                    _capabilities[one.get("digest")] = ollama("/api/show", {"model": one["name"]}).get("capabilities") or []
                except (OSError, ValueError, LookupError, AttributeError):
                    continue
            if "tools" in _capabilities[one.get("digest")]:
                models.append({"name": one["name"], "size": one.get("size", 0), "running": one["name"] in running, "memory": known.get(one["name"], 0), **running.get(one["name"], {})})
            elif "image" in _capabilities[one.get("digest")]:
                images.append({"name": one["name"], "size": one.get("size", 0)})
        found = {"state": "ready", "models": models, "images": images}
    except (OSError, ValueError, LookupError, TypeError, AttributeError):
        found = {"state": "stopped" if installed("ollama") or Path("/Applications/Ollama.app").exists() else "missing", "models": [], "images": []}
    _local = (time.time(), found)
    return found


def sysctl(name):
    try:
        return subprocess.run(["sysctl", "-n", name], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return ""


def cards():
    """The NVIDIA cards, as a name and their memory in bytes, or None."""
    if not installed("nvidia-smi"):
        return None
    try:
        lines = subprocess.run([terminal.find("nvidia-smi"), "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout.splitlines()
        found = [(name.strip(), int(mib) * 2**20) for name, mib in (line.rsplit(",", 1) for line in lines if "," in line)]
    except (OSError, subprocess.TimeoutExpired, ValueError):
        return None
    return (found[0][0] if len(found) == 1 else f"{len(found)} × {found[0][0]}", sum(size for _, size in found)) if found else None


def device():
    """This computer, and the room a model has on it, read again each minute: on a Mac, the memory its GPU may use, three quarters unless `iogpu.wired_limit_mb` says; an NVIDIA card's own; or else the memory the system leaves."""
    global _device
    if time.time() - _device[0] < DEVICE_S:
        return _device[1]
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    name, room, video = "This computer", memory - RESERVE, False
    if platform.system() == "Darwin":
        name = sysctl("machdep.cpu.brand_string") or "This Mac"
        if platform.machine() == "arm64":
            room = min(int(sysctl("iogpu.wired_limit_mb") or 0) * 2**20 or memory * 3 // 4, room)
    elif found := cards():
        (name, memory), video = found, True
        room = memory - 2**30
    _device = (time.time(), {"name": name, "memory": round(memory / 2**30), "video": video, "room": room})
    return _device[1]


def providers():
    try:
        return [one for one in json.loads(PROVIDERS.read_text()).get("providers", []) if isinstance(one, dict) and re.fullmatch(r"[a-z0-9-]+", str(one.get("id"))) and one.get("models")]
    except (OSError, ValueError, AttributeError):
        return []


def keep_secret(file, value, once=False):
    """Writes a file that only the owner reads, whole or not at all, and with `once` only when there is none."""
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    made, draft = tempfile.mkstemp(dir=file.parent, prefix=f".{file.name}.", suffix=".tmp")
    try:
        with os.fdopen(made, "w") as out:
            out.write(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        if not once:
            return os.replace(draft, file)
        try:
            os.link(draft, file)
        except FileExistsError:
            pass
        os.unlink(draft)
    except BaseException:
        Path(draft).unlink(missing_ok=True)
        raise


def keep_provider(name, address, key, models, was=None):
    """Keeps a provider, or changes the one whose id is `was`, its id, which its models' ids hold, and its key staying. Returns the reason it was refused, or None."""
    name = " ".join(str(name).split())[:NAME_MAX]
    slug, address, key = register.slug(name), str(address).strip().rstrip("/"), str(key).strip()
    models = list(dict.fromkeys(re.findall(r"[^\s,]+", str(models))))[:MODELS_MAX]
    if not slug:
        return "Its name needs a letter or a digit."
    if not re.fullmatch(r"https?://[^\s/?#]+(/[^\s?#]*)?", address):
        return "Its address starts with http:// or https://."
    if not models:
        return "Name at least one of its models."
    with _keeping:
        kept = providers()
        old = next((one for one in kept if one["id"] == was), None)
        if slug == "ollama" or any(slug in (other["id"], register.slug(other["name"])) for other in kept if other is not old):
            return "A provider already has that name."
        one = {"id": old["id"] if old else slug, "name": name, "url": address, "key": key or (old or {}).get("key", ""), "models": models}
        keep_secret(PROVIDERS, {"providers": [one if other is old else other for other in kept] if old else [*kept, one]})
        # The agents started on its models keep their settings, which take its new address and key.
        for model in old["models"] if old else ():
            file = settings_file(one["id"], model)
            if model not in models:
                file.unlink(missing_ok=True)
            elif file.exists():
                write_settings(file, one["url"], one["key"] or "none", model)
    return None


def remove_provider(id):
    with _keeping:
        kept = providers()
        if any(one["id"] == id for one in kept):
            keep_secret(PROVIDERS, {"providers": [one for one in kept if one["id"] != id]})
            forget_settings(id)


def forget_settings(id):
    """Removes the settings that hold a provider's key: its next agent writes them again."""
    for file in SETTINGS.glob(f"{id}.*.json"):
        file.unlink(missing_ok=True)


def choices():
    """The models of Ollama and of the owner's providers, by id, each with its name, what serves it and, for one of this computer out of memory, what it will take there."""
    found = {f"ollama/{one['name']}": {"name": one["name"], "via": "Ollama", "memory": 0 if one["running"] else one["memory"]} for one in local()["models"]}
    for provider in providers():
        found |= {f"{provider['id']}/{model}": {"name": model, "via": provider["name"]} for model in provider["models"]}
    return found


def settings_file(id, model):
    return SETTINGS / f"{id}.{hashlib.sha256(model.encode()).hexdigest()[:12]}.json"


def write_settings(file, address, key, model, more=None):
    keep_secret(file, {**json.loads(terminal.IN_PLACE), "env": {"ANTHROPIC_BASE_URL": address, "ANTHROPIC_AUTH_TOKEN": key, "ANTHROPIC_API_KEY": "", **dict.fromkeys(ROLES, model), **(more or {})}})


def settings(model):
    """The pace that opens a provider's model in Claude Code: its settings point the session at the provider, in a file only the owner reads, as it holds the key."""
    id, _, name = model.partition("/")
    file = settings_file(id, name)
    if id == "ollama":
        write_settings(file, OLLAMA_URL, "ollama", name, QUIET)
    else:
        # Under the lock that removes a provider, which leaves no key of it behind.
        with _keeping:
            provider = next((one for one in providers() if one["id"] == id and name in one["models"]), None)
            if not provider:
                raise KeyError(model)
            write_settings(file, provider["url"], provider.get("key") or "none", name)
    return {"model": name, "effort": "", "settings": str(file)}


def command(tool, act, model="", elsewhere=False):
    """What a button of the setup runs in its terminal: an official installer, a sign-in or a model's download. None for anything else. `elsewhere` says that the owner's browser is not on this computer, where Codex would wait for it."""
    if act == "install" and tool in TOOLS:
        return ["/bin/bash", "-c", TOOLS[tool]["install"]]
    if act == "install" and tool == "ollama":
        return ["/bin/bash", "-c", OLLAMA_INSTALL]
    if act == "install" and tool == "tmux" and installed("brew"):
        return [terminal.find("brew"), "install", "tmux"]
    if act == "signin" and tool in TOOLS and installed(tool):
        return [terminal.find(tool), *(elsewhere and TOOLS[tool].get("signin_elsewhere") or TOOLS[tool]["signin"])]
    if act == "pull" and tool == "ollama" and MODEL_NAME.fullmatch(str(model)):
        return ["/bin/bash", "-c", PULL, "pull", model]
    return None


def status(fresh=True):
    """What the setup shows, the tools read afresh unless only a provider changed. A provider's key never leaves this module."""
    states, held, room = tools(fresh), local(fresh=True), device()
    catalogued, names = catalog.models(), {one["name"] for one in [*held["models"], *held["images"]]}

    def unheld(one):
        return not {one["name"], f"{one['name']}:latest"} & names

    def fitting(models):
        """Those that fit this computer, the best scored first, and of those not held the first few."""
        fit = sorted((one for one in models if one["memory"] * 10**9 <= room["room"]), key=lambda one: (one["score"] is None, -(one["score"] or 0), -one["memory"]))
        return fit, [one for one in fit if unheld(one)][:PROPOSED]

    (fit, proposed), (_, uncensored) = fitting(catalogued["models"]), fitting(catalogued["uncensored"])
    # Ollama makes images on macOS alone, for now.
    drawing = [one for one in catalogued["images"] if platform.system() == "Darwin" and one["memory"] * 10**9 <= room["room"] and unheld(one)]

    return {
        "tools": [{"id": id, "name": one["name"], "state": states[id], "install": one["install"]} for id, one in TOOLS.items()],
        "screen": has_screen(),
        "brew": installed("brew"),
        "tmux": packaged("tmux"),
        "ollama": {**held, "install": OLLAMA_INSTALL, "device": room, "known": bool(catalogued["models"]), "looking": catalogued["looking"], "fits": bool(fit), "proposed": proposed, "uncensored": uncensored, "drawing": drawing},
        "providers": [{"id": one["id"], "name": one["name"], "url": one["url"], "models": one["models"], "key": bool(one.get("key"))} for one in providers()],
    }
