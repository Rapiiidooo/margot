"""The local models worth an agent, as Hugging Face and Ollama's library say today: each family's newest version that Ollama holds, the memory it takes and its score."""
import http.client
import json
import math
import re
import struct
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import dictation

# Families of models worth an agent, each by a version on Hugging Face whose `new_version` links lead to the newest.
FAMILIES = (
    "thinkingmachines/Inkling-2-Mini",
    "ornith-ai/Ornith-1.5-35B-A3B",
    "ornith-ai/Ornith-1.5-9B",
    "mistralai/Mistral-Medium-3.5-128B",
    "Qwen/Qwen3.5-27B",
    "RecursiveSI/flint-v1.1",
    "meta-models/Muse-Glimmer-30B",
    "Qwen/Qwen3.5-35B-A3B",
    "Qwen/Qwen3.5-122B-A10B",
    "poolside/Laguna-XS-2.1",
    "Qwen/Qwen3-Coder-Next",
    "CohereLabs/North-Mini-Code-1.0",
    "openai/gpt-oss-120b",
    "openai/gpt-oss-20b",
    "zai-org/GLM-4.7-Flash",
    "Qwen/Qwen3.5-9B",
    "Qwen/Qwen3.5-4B",
)
HUB = "https://huggingface.co/api/models"
LIBRARY = "https://registry.ollama.ai/v2/library"
MANIFEST = "application/vnd.docker.distribution.manifest.v2+json"
SCORE = "SWE-bench/SWE-bench_Verified"
CONTEXT = 65536
# Ollama keeps a context's keys and values at two bytes each, and needs about a gigabyte of buffers beside.
VALUE_BYTES, BUFFERS = 2, 10**9
HOPS, HEAD, HEAD_MAX = 5, 2 << 20, 32 << 20
FRESH_S, RETRY_S, WEB_S = 86400, 600, 20
CACHE = dictation.CACHE / "models.json"
# What the network, a server or a page cut short may raise during a lookup.
FAILURES = (OSError, ValueError, LookupError, TypeError, AttributeError, struct.error, http.client.HTTPException)
_looking, _tried = threading.Lock(), [0.0]


def fetch(url, headers=None, limit=None):
    """An address's answer, `limit` bytes at most: a server that ignores a range would otherwise send a whole model."""
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "margot", **(headers or {})}), timeout=WEB_S) as answer:
        return answer.read() if limit is None else answer.read(limit)


def hub(repo):
    return json.loads(fetch(f"{HUB}/{repo}?expand%5B%5D=cardData&expand%5B%5D=evalResults&expand%5B%5D=safetensors"))


def versions(repo):
    """A model's versions on Hugging Face, from the one named to the newest, with what each page says, and whether a newer one's page could not be read."""
    found = []
    while repo and len(found) <= HOPS and repo not in (one["id"] for one in found):
        try:
            page = hub(repo)
        except FAILURES as error:
            # A model taken down or kept to some ends the line; any other failure may pass.
            if isinstance(error, urllib.error.HTTPError) and error.code in (401, 403, 404):
                return found, False
            if not found:
                raise
            return found, True
        found.append({"id": repo, "page": page})
        repo = (page.get("cardData") or {}).get("new_version")
    return found, False


def tags_of(repo):
    """The names Ollama may give a model of Hugging Face: `Qwen3.6-35B-A3B` is `qwen3.6:35b` or `qwen3.6:35b-a3b`, and `flint-v1.1`, without a size, `flint-1.1:latest`."""
    name = re.sub(r"-v(\d)", r"-\1", repo.split("/")[-1].lower())
    found = re.match(r"(.+?)-(\d+(?:\.\d+)?b)(?:-(a\d+(?:\.\d+)?b))?(?:-|$)", name)
    if not found:
        return [f"{name}:latest"]
    family, size, active = found.groups()
    return [f"{family}:{size}", *([f"{family}:{size}-{active}"] if active else [])]


def manifest(tag):
    name, _, version = tag.partition(":")
    try:
        return json.loads(fetch(f"{LIBRARY}/{name}/manifests/{version}", {"Accept": MANIFEST}))
    except urllib.error.HTTPError as error:
        if error.code == 404:
            return None
        raise


def metadata(head):
    """The key-value pairs at the head of a GGUF file, as far as `head` goes."""
    at, found = 24, {}
    kinds = {0: "<B", 1: "<b", 2: "<H", 3: "<h", 4: "<I", 5: "<i", 6: "<f", 7: "<?", 10: "<Q", 11: "<q", 12: "<d"}

    def take(size):
        nonlocal at
        if at + size > len(head):
            raise EOFError
        at += size
        return head[at - size : at]

    def number(kind):
        return struct.unpack(kind, take(struct.calcsize(kind)))[0]

    def value(kind):
        if kind == 8:
            return take(number("<Q")).decode("utf-8", "replace")
        if kind == 9:
            inner, count = number("<I"), number("<Q")
            return [value(inner) for _ in range(count)]
        return number(kinds[kind])

    if head[:4] != b"GGUF":
        raise ValueError("not a GGUF file")
    try:
        for _ in range(struct.unpack("<Q", head[16:24])[0]):
            key = take(number("<Q")).decode("utf-8", "replace")
            found[key] = value(number("<I"))
    except EOFError:
        pass
    return found


def context_bytes(meta):
    """What an agent's context costs: the keys and values of the layers that attend, as the recurrent ones keep a state of fixed size."""
    arch = meta["general.architecture"]

    def get(key, other=None):
        return meta.get(f"{arch}.{key}", other)

    blocks = get("block_count")
    heads = get("attention.head_count")
    heads = max(heads) if isinstance(heads, list) else heads
    shared = get("attention.head_count_kv", heads)
    shared = shared if isinstance(shared, list) else [shared] * blocks
    key = get("attention.key_length") or get("embedding_length") // heads
    value = get("attention.value_length") or key
    recurrent, interval = get("attention.recurrent_layers"), get("full_attention_interval")
    attends = (lambda i: not recurrent[i]) if recurrent else (lambda i: (i + 1) % interval == 0) if interval else (lambda i: True)
    layers = [i for i in range(blocks) if attends(i) and shared[i]]
    if arch == "gpt-oss":  # every other layer looks back 128 tokens only
        layers = layers[::2]
    lora = get("attention.kv_lora_rank")
    per_token = len(layers) * (lora + get("rope.dimension_count", 64)) if lora else sum(shared[i] * (key + value) for i in layers)
    return per_token * VALUE_BYTES * CONTEXT


def measure(tag, model):
    """The memory a model takes with an agent's context, its head read from the library as far as needed."""
    name = tag.partition(":")[0]
    for size in (HEAD, HEAD_MAX):
        meta = metadata(fetch(f"{LIBRARY}/{name}/blobs/{model['digest']}", {"Range": f"bytes=0-{size - 1}"}, size))
        if f"{meta.get('general.architecture')}.block_count" in meta:
            return context_bytes(meta)
    raise ValueError(f"{tag}: no architecture in its first {HEAD_MAX} bytes")


def about(repo, page):
    """A model's size, as its name gives it, or else as its weights count."""
    found = re.search(r"(\d+(?:\.\d+)?)b(?:-a(\d+(?:\.\d+)?)b)?", repo.split("/")[-1].lower())
    if found:
        return f"{found[1]}B, {found[2]}B active" if found[2] else f"{found[1]}B"
    total = (page.get("safetensors") or {}).get("total")
    return f"{round(total / 1e9)}B" if isinstance(total, (int, float)) else ""


def score(page):
    """SWE-bench Verified, as the model's page on Hugging Face gives it: the best of its settings, as a model may report one per effort."""
    found = [data["value"] for one in page.get("evalResults") or [] if ((data := one.get("data") or {}).get("dataset") or {}).get("id") == SCORE and isinstance(data.get("value"), (int, float))]
    return max(found, default=None)


def offered(version, measured):
    """A version as Ollama's library holds it, with its size, its memory and its score, or None, and whether a lookup failed on the way."""
    failed = False
    for tag in tags_of(version["id"]):
        try:
            found = manifest(tag)
            layers = {layer["mediaType"].rsplit(".", 1)[-1]: layer for layer in found["layers"]} if found else {}
            # A name the library does not hold, or holds for its cloud alone, has no weights to download.
            if "model" not in layers:
                continue
            model = layers["model"]
            # The memory a model takes depends on the context counted.
            measuring = f"{model['digest']}:{CONTEXT}"
            if measuring not in measured:
                measured[measuring] = measure(tag, model)
            weights = model["size"] + layers.get("projector", {}).get("size", 0)
            return {"name": tag, "repo": version["id"], "about": about(version["id"], version["page"]), "download": round(weights / 10**9), "memory": math.ceil((weights + measured[measuring] + BUFFERS) / 10**9), "score": score(version["page"])}, failed
        except FAILURES as error:
            print(f"{tag}: {error!r}", file=sys.stderr)
            failed = True
    return None, failed


def newest(family, measured):
    """A family's newest version that Ollama's library holds with a score, as a newer one may publish none yet, or else its newest it holds, and whether a lookup failed on the way."""
    chain, failed = versions(family)
    held = None
    for version in reversed(chain):
        found, missed = offered(version, measured)
        failed |= missed
        if found and found["score"] is not None:
            return found, failed
        held = held or found
    return held, failed


def read():
    try:
        kept = json.loads(CACHE.read_text())
    except (OSError, ValueError):
        return {}
    return kept if isinstance(kept, dict) else {}


def look():
    """Looks the families up again and keeps what it found beside Margot's other caches: a family that failed keeps what was found before, and is looked up again within minutes, not the next day."""
    kept = read()
    measured = kept["measured"] if isinstance(kept.get("measured"), dict) else {}
    before = {one.get("family"): one for one in kept.get("models", []) if isinstance(one, dict)}

    def one(family):
        try:
            return newest(family, measured)
        except Exception as error:  # Whatever one family meets, the others are kept.
            print(f"{family}: {error!r}", file=sys.stderr)
            return None, True

    with ThreadPoolExecutor(len(FAMILIES)) as pool:
        found = list(pool.map(one, FAMILIES))
    models = []
    for family, (model, failed) in zip(FAMILIES, found):
        if failed and family in before:
            models.append(before[family])
        elif model:
            models.append({**model, "family": family})
    if models:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        draft = CACHE.with_suffix(".tmp")
        draft.write_text(json.dumps({"at": 0 if any(failed for _, failed in found) else time.time(), "families": list(FAMILIES), "models": models, "measured": measured}, indent=1) + "\n")
        draft.replace(CACHE)


def models(refresh=True):
    """The models found last, and whether Margot looks them up again, which `refresh` does in the background once they are a day old or FAMILIES changed."""
    kept = read()
    stale = (time.time() - kept.get("at", 0) > FRESH_S or kept.get("families") != list(FAMILIES)) and time.time() - _tried[0] > RETRY_S
    if refresh and stale and _looking.acquire(blocking=False):
        _tried[0] = time.time()

        def again():
            try:
                look()
            finally:
                _looking.release()

        threading.Thread(target=again, daemon=True).start()
    return [one for one in kept.get("models", []) if isinstance(one, dict) and {"name", "about", "download", "memory", "score"} <= one.keys()], _looking.locked()
