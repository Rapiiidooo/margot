"""What is left of the week on the plan of each tool that runs agents, as the tool itself says it, without a model's answer."""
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
_found, _read, _reading = {}, 0, threading.Lock()


def run(tool, *args):
    """What a tool prints. It runs in a folder of its own, as Claude Code lists a session there meanwhile, which a workspace would take for an agent."""
    with tempfile.TemporaryDirectory() as folder:
        return subprocess.run([terminal.find(tool), *args], cwd=folder, env=terminal.ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=ANSWER_S).stdout


def moment(said):
    return int(datetime.fromisoformat(said).timestamp()) if said else None


def claude():
    said = run("claude", "-p", "/usage", "--output-format", "stream-json", "--verbose", "--no-session-persistence", "--safe-mode")
    report = next(one["usage_report"] for one in map(json.loads, said.splitlines()) if "usage_report" in one)
    week = next(one for one in report["rate_limits"]["limits"] if one["kind"] == "weekly_all")
    return 100 - week["percent"], moment(week["resets_at"])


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
    return 100 - week["usedPercent"], week["resetsAt"]


def agy():
    groups = json.loads(run("agy", "usage", "--json"))["command"]["data"]["groups"]
    week = next(one for group in groups for one in group["buckets"] if one["id"] == "gemini-weekly")
    return round(100 * week["remaining_fraction"]), moment(week.get("reset_time"))


READERS = {"claude": claude, "codex": codex, "agy": agy}


def read(tool):
    """A tool's reading, None when it gives none, as on a plan without a weekly limit."""
    try:
        left, resets = READERS[tool]()
    except (OSError, subprocess.SubprocessError, ValueError, LookupError, TypeError, AttributeError, StopIteration):
        return None
    return {"left": min(max(left, 0), 100), "resets": resets}


def left(tools):
    """The percentage left of the week for each of `tools` that says it, and when it starts over: the last reading, another starting in the background once it is minutes old."""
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
