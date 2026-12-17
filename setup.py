"""What the agents need on this computer: the tools they run in, signed in, a local model server, and the owner's own providers."""
import functools
import hashlib
import json
import os
import platform
import re
import subprocess
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import register
import terminal

# Each tool's official installer, and the arguments that sign it in.
TOOLS = {
    "claude": {"name": "Claude Code", "install": "curl -fsSL https://claude.ai/install.sh | bash", "signin": ["auth", "login"]},
    "codex": {"name": "Codex", "install": "curl -fsSL https://chatgpt.com/codex/install.sh | sh", "signin": ["login"]},
    "agy": {"name": "Antigravity", "install": "curl -fsSL https://antigravity.google/cli/install.sh | bash", "signin": ["login"]},
}
SIGNED_IN = {"claude": ["auth", "status", "--json"], "codex": ["login", "status"], "agy": ["login", "--status"]}
OLLAMA_INSTALL = "curl -fsSL https://ollama.com/install.sh | sh"
# Models worth an agent, the largest first: their size, their download and the GB of memory they take with an agent's context of 64k
# tokens, from their GGUF header (weights, vision, the context's keys and values at two bytes, 1 GB of buffers). Edit it as better ones come out.
LOCAL_MODELS = (
    ("qwen3.5:122b", "122B, 10B active", 81, 84),
    ("gpt-oss:120b", "117B, 5.1B active", 65, 69),
    ("qwen3.5:35b-a3b-q8_0", "35B, 3B active, 8-bit", 39, 42),
    ("qwen3.5:35b", "35B, 3B active", 22, 25),
    ("qwen3.5:27b", "27B", 17, 23),
    ("gpt-oss:20b", "21B, 3.6B active", 14, 17),
    ("qwen3.5:9b", "9B", 7, 10),
    ("qwen3.5:4b", "4B", 3, 7),
)
PROPOSED = 3
# What the system and the apps beside a model keep of the memory.
RESERVE = 8 * 2**30
OLLAMA = (os.environ.get("OLLAMA_HOST") or "127.0.0.1:11434").replace("0.0.0.0", "127.0.0.1").rstrip("/")
OLLAMA_URL = OLLAMA if "://" in OLLAMA else f"http://{OLLAMA}"
# Ollama on this computer, never through a proxy of the environment.
LOCAL = urllib.request.build_opener(urllib.request.ProxyHandler({}))
PROVIDERS = register.REGISTER.parent / "providers.json"
SETTINGS = register.REGISTER.parent / "claude"
# The models Claude Code asks for by role, all pointed at the one chosen, as a provider has none of Claude's.
ROLES = ("ANTHROPIC_DEFAULT_OPUS_MODEL", "ANTHROPIC_DEFAULT_SONNET_MODEL", "ANTHROPIC_DEFAULT_HAIKU_MODEL", "CLAUDE_CODE_SUBAGENT_MODEL")
MODEL_NAME = re.compile(r"\w[\w.:/-]{0,99}")
NAME_MAX, MODELS_MAX = 40, 20
TOOLS_S, LOCAL_S, CHECK_S, OLLAMA_S = 60, 20, 15, 2
_tools, _local, _capabilities = (0, {}), (0, {}), {}
_checking, _keeping = threading.Lock(), threading.Lock()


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


def tools(fresh=False):
    """Each tool's state, `ready`, `missing`, `signed-out` or `tmux`, kept a minute, as every page asks it every few seconds."""
    global _tools
    with _checking:
        if fresh or time.time() - _tools[0] > TOOLS_S:
            with ThreadPoolExecutor(len(TOOLS)) as pool:
                _tools = (time.time(), dict(zip(TOOLS, pool.map(state_of, TOOLS))))
        return _tools[1]


def ollama(path, asked=None):
    body = json.dumps(asked).encode() if asked is not None else None
    with LOCAL.open(urllib.request.Request(f"{OLLAMA_URL}{path}", data=body, headers={"Content-Type": "application/json"}), timeout=OLLAMA_S) as answer:
        return json.loads(answer.read())


def local(fresh=False):
    """Ollama's state, and the models it holds that call tools, as an agent must, with the memory each takes: what Ollama gives it when it runs, or else what LOCAL_MODELS says."""
    global _local
    if not fresh and time.time() - _local[0] < LOCAL_S:
        return _local[1]
    try:
        held = ollama("/api/tags")["models"]
    except (OSError, ValueError, KeyError, TypeError):
        found = {"state": "stopped" if installed("ollama") or Path("/Applications/Ollama.app").exists() else "missing", "models": []}
    else:
        try:
            running = {one["name"]: one.get("size", 0) for one in ollama("/api/ps").get("models", [])}
        except (OSError, ValueError, AttributeError):
            running = {}
        known = {name: memory * 10**9 for name, _, _, memory in LOCAL_MODELS}
        models = []
        for one in held:
            if one.get("digest") not in _capabilities:
                try:
                    _capabilities[one.get("digest")] = ollama("/api/show", {"model": one["name"]}).get("capabilities", [])
                except (OSError, ValueError, KeyError, AttributeError):
                    continue
            if "tools" in _capabilities[one.get("digest")]:
                models.append({"name": one["name"], "size": one.get("size", 0), "running": one["name"] in running, "memory": running.get(one["name"]) or known.get(one["name"], 0)})
        found = {"state": "ready", "models": models}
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


@functools.cache
def device():
    """This computer, and the room a model has on it: on a Mac, the memory its GPU may use, three quarters unless `iogpu.wired_limit_mb` says; an NVIDIA card's own; or else the memory the system leaves."""
    memory = os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES")
    name, room, video = "This computer", memory - RESERVE, False
    if platform.system() == "Darwin":
        name = sysctl("machdep.cpu.brand_string") or "This Mac"
        if platform.machine() == "arm64":
            room = min(int(sysctl("iogpu.wired_limit_mb") or 0) * 2**20 or memory * 3 // 4, room)
    elif found := cards():
        (name, memory), video = found, True
        room = memory - 2**30
    return {"name": name, "memory": round(memory / 2**30), "video": video, "room": room}


def providers():
    try:
        return [one for one in json.loads(PROVIDERS.read_text()).get("providers", []) if isinstance(one, dict) and one.get("id") and one.get("models")]
    except (OSError, ValueError, AttributeError):
        return []


def keep_secret(file, value):
    """Writes a file that only the owner reads, whole or not at all."""
    file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    draft = file.with_name(f".{file.name}.tmp")
    draft.unlink(missing_ok=True)
    with os.fdopen(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        out.write(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
    draft.replace(file)


def keep_provider(name, address, key, models, was=None):
    """Keeps a provider, or changes the one whose id is `was`, its key staying when none is given. Returns the reason it was refused, or None."""
    name = " ".join(str(name).split())[:NAME_MAX]
    id, address, key = register.slug(name), str(address).strip().rstrip("/"), str(key).strip()
    models = list(dict.fromkeys(re.findall(r"[^\s,]+", str(models))))[:MODELS_MAX]
    with _keeping:
        kept = providers()
        old = next((one for one in kept if one["id"] == was), None)
        if not id:
            return "Its name needs a letter or a digit."
        if id == "ollama" or any(one["id"] == id for one in kept if one is not old):
            return "A provider already has that name."
        if not re.fullmatch(r"https?://[^\s/?#]+(/[^\s?#]*)?", address):
            return "Its address starts with http:// or https://."
        if not models:
            return "Name at least one of its models."
        one = {"id": id, "name": name, "url": address, "key": key or (old or {}).get("key", ""), "models": models}
        keep_secret(PROVIDERS, {"providers": [one if other is old else other for other in kept] if old else [*kept, one]})
        if old:
            forget_settings(old["id"])
    return None


def remove_provider(id):
    with _keeping:
        keep_secret(PROVIDERS, {"providers": [one for one in providers() if one["id"] != id]})
        forget_settings(id)


def forget_settings(id):
    """Removes the settings that hold a provider's key: its next agent writes them again."""
    for file in SETTINGS.glob(f"{id}.*.json"):
        file.unlink(missing_ok=True)


def choices():
    """The models of Ollama and of the owner's providers, by id, each with its name and what serves it."""
    found = {f"ollama/{one['name']}": (one["name"], "Ollama") for one in local()["models"]}
    for provider in providers():
        found |= {f"{provider['id']}/{model}": (model, provider["name"]) for model in provider["models"]}
    return found


def settings(model):
    """The pace that opens a provider's model in Claude Code: its settings point the session at the provider, in a file only the owner reads, as it holds the key."""
    id, _, name = model.partition("/")
    if id == "ollama":
        address, key = OLLAMA_URL, "ollama"
    else:
        provider = next((one for one in providers() if one["id"] == id and name in one["models"]), None)
        if not provider:
            raise KeyError(model)
        address, key = provider["url"], provider.get("key") or "none"
    file = SETTINGS / f"{id}.{hashlib.sha256(name.encode()).hexdigest()[:12]}.json"
    keep_secret(file, {**json.loads(terminal.IN_PLACE), "env": {"ANTHROPIC_BASE_URL": address, "ANTHROPIC_AUTH_TOKEN": key, "ANTHROPIC_API_KEY": "", **dict.fromkeys(ROLES, name)}})
    return {"model": name, "effort": "", "settings": str(file)}


def command(tool, act, model=""):
    """What a button of the setup runs in its terminal: an official installer, a sign-in or a model's download. None for anything else."""
    if act == "install" and tool in TOOLS:
        return ["/bin/bash", "-c", TOOLS[tool]["install"]]
    if act == "install" and tool == "ollama":
        return ["/bin/bash", "-c", OLLAMA_INSTALL]
    if act == "install" and tool == "tmux" and installed("brew"):
        return [terminal.find("brew"), "install", "tmux"]
    if act == "signin" and tool in TOOLS and installed(tool):
        return [terminal.find(tool), *TOOLS[tool]["signin"]]
    if act == "pull" and tool == "ollama" and installed("ollama") and MODEL_NAME.fullmatch(str(model)):
        return [terminal.find("ollama"), "pull", model]
    return None


def status(fresh=True):
    """What the setup shows, the tools read afresh unless only a provider changed. A provider's key never leaves this module."""
    states, held, room = tools(fresh), local(fresh=True), device()
    names = {one["name"] for one in held["models"]}
    fitting = [{"name": name, "about": about, "download": download, "memory": memory} for name, about, download, memory in LOCAL_MODELS if memory * 10**9 <= room["room"]]
    return {
        "tools": [{"id": id, "name": one["name"], "state": states[id], "install": one["install"]} for id, one in TOOLS.items()],
        "brew": installed("brew"),
        "ollama": {**held, "install": OLLAMA_INSTALL, "device": room, "fits": bool(fitting), "proposed": [one for one in fitting if not {one["name"], f"{one['name']}:latest"} & names][:PROPOSED]},
        "providers": [{"id": one["id"], "name": one["name"], "url": one["url"], "models": one["models"], "key": bool(one.get("key"))} for one in providers()],
    }
