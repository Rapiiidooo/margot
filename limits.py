"""What is left of the weekly limits of each tool that runs agents, as the tool itself says it, without a model's answer.

A tool gives a list of them, each with the `model` it is for, empty when it holds for the whole plan, the percentage `left` and when it `resets`."""
import json
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import terminal

# A reading takes seconds and changes little in minutes. One that fails leaves the last one in place, unless it is an hour old.
READ_S, ANSWER_S, KEPT_S = 300, 30, 3600
WEEK_MIN = 7 * 24 * 60
WHOLE_TRIES = 3
_found, _read, _reading = {}, 0, threading.Lock()


def run(tool, *args):
    """What a tool prints. It runs in a folder of its own, as Claude Code lists a session there meanwhile, which a workspace would take for an agent."""
    with tempfile.TemporaryDirectory() as folder:
        return subprocess.run([terminal.find(tool), *args], cwd=folder, env=terminal.ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=ANSWER_S).stdout


def moment(said):
    return int(datetime.fromisoformat(said).timestamp()) if said else None


def limit(left, resets, model=""):
    return {"model": model, "left": min(max(left, 0), 100), "resets": resets}


def claude():
    said = run("claude", "-p", "/usage", "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--safe-mode")
    report = next(one["usage_report"] for one in map(json.loads, said.splitlines()) if "usage_report" in one)
    found = []
    for one in report["rate_limits"]["limits"]:
        # The plan's own has no scope, and a scope without a model is not about the agents.
        model = one["scope"]["model"] if one["scope"] else {"display_name": ""}
        if one["group"] == "weekly" and model:
            found.append(limit(100 - one["percent"], moment(one["resets_at"]), model["display_name"]))
    return found


def codex():
    """Asks Codex's app server, which stops with its input, before it has answered."""
    asked = ({"id": 1, "method": "initialize", "params": {"clientInfo": {"name": "margot", "version": "1"}}}, {"method": "initialized"}, {"id": 2, "method": "account/rateLimits/read"})
    server = subprocess.Popen([terminal.find("codex"), "app-server"], env=terminal.ENV, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    late = threading.Timer(ANSWER_S, server.kill)
    late.start()
    try:
        with server:
            server.stdin.write("".join(f"{json.dumps(one)}\n" for one in asked))
            server.stdin.flush()
            said = next(one["result"]["rateLimits"] for one in map(json.loads, server.stdout) if one.get("id") == 2)
    finally:
        late.cancel()
    week = next(one for one in (said["primary"], said["secondary"]) if one and one["windowDurationMins"] == WEEK_MIN)
    return [limit(100 - week["usedPercent"], week["resetsAt"])]


def agy():
    """Asks again when Antigravity says that the week is whole: now and then it does by mistake, and its next answer is right."""
    for _ in range(WHOLE_TRIES):
        groups = json.loads(run("agy", "usage", "--json"))["command"]["data"]["groups"]
        week = next(one for group in groups for one in group["buckets"] if one["id"] == "gemini-weekly")
        if (share := round(100 * week["remaining_fraction"])) < 100:
            break
    return [limit(share, moment(week.get("reset_time")))]


READERS = {"claude": claude, "codex": codex, "agy": agy}


def read(tool):
    """A tool's weekly limits, none when it gives none, as on a plan that has no such limit."""
    try:
        return READERS[tool]()
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError, AttributeError, StopIteration):
        return []


def left(tools):
    """The weekly limits of each of `tools` that says them: the last reading, another starting in the background once it is minutes old."""
    if tools and time.time() - _read > READ_S and _reading.acquire(blocking=False):

        def again():
            global _found, _read
            try:
                with ThreadPoolExecutor(len(tools)) as pool:
                    said = dict(zip(tools, pool.map(read, tools)))
                _read = time.time()
                known = {**_found, **{tool: (_read, one) for tool, one in said.items() if one}}
                _found = {tool: one for tool, one in known.items() if _read - one[0] < KEPT_S}
            finally:
                _reading.release()

        threading.Thread(target=again, daemon=True).start()
    return {tool: _found[tool][1] for tool in tools if tool in _found}
