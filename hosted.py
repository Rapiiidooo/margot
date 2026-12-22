"""The agents of Codex and Antigravity. Neither CLI has background sessions, so each agent lives in a tmux that only Margot uses, and `hosted.json` keeps what resumes it."""
import json
import secrets
import shlex
import subprocess
import sys
import threading
import time
from pathlib import Path

import terminal

HERE = Path(__file__).resolve().parent
TMUX = ["-L", "margot", "-f", str(HERE / "tmux.conf")]
ROLLOUTS = Path.home() / ".codex" / "sessions"
SAVED = HERE / "hosted.json"
# Both CLIs write in the title of their terminal what they do and which conversation they hold, as `state | id`.
CODEX_TITLE = 'tui.terminal_title=["status","thread-id"]'
AGY_TITLE = {"title": {"type": "command", "command": shlex.join([sys.executable, str(HERE / "agy_title.py")])}}
BUSY = ("Starting", "Working", "Thinking", "Waiting", "Undoing")
STARTS_S = 10
ID_LENGTH = 36
_since, _lock = {}, threading.Lock()


def tmux(*args):
    try:
        done = subprocess.run([terminal.find("tmux"), *TMUX, *args], env=terminal.ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise terminal.Refused(str(error)) from error
    if done.returncode:
        raise terminal.Refused((done.stderr or done.stdout).strip())
    return done.stdout


def saved():
    try:
        return json.loads(SAVED.read_text())
    except (OSError, ValueError):
        return {}


def save(agents):
    draft = SAVED.with_suffix(".tmp")
    draft.write_text(json.dumps(agents, ensure_ascii=False, indent=2) + "\n")
    draft.replace(SAVED)


def owns(agent):
    """Whether an id is one of this module: Claude Code's have no dash."""
    return "-" in agent


def codex(one, resume, prompt):
    role = ["-c", f"developer_instructions={json.dumps(one['role'])}"] if one["role"] else []
    command = [terminal.find("codex"), *(["resume", resume] if resume else []), "-m", one["model"], "-c", f"model_reasoning_effort={json.dumps(one['effort'])}", "-c", CODEX_TITLE, *role]
    return [*command, "--", prompt] if prompt else command


def agy(one, resume, prompt):
    command = [terminal.find("agy"), "--model", one["model"], "--effort", one["effort"], "--settings", json.dumps(AGY_TITLE)]
    return [*command, *(["--conversation", resume] if resume else []), *(["--prompt-interactive", prompt] if prompt else [])]


COMMANDS = {"codex": codex, "agy": agy}


def run(agent, one, resume="", prompt=""):
    command = COMMANDS[agent.split("-")[0]](one, resume, prompt)
    tmux("new-session", "-d", "-s", agent, "-e", f"MARGOT_AGENT={agent}", "-x", "120", "-y", "40", "-c", one["folder"], *command)


def start(cli, folder, name, pace, prompt="", role=""):
    agent = f"{cli}-{secrets.token_hex(4)}"
    one = {"name": name, "folder": str(folder), "model": pace["model"], "effort": pace["effort"], "role": role, "thread": ""}
    run(agent, one, prompt=prompt)
    with _lock:
        save({**saved(), agent: one})
    return agent


def panes():
    """The live sessions, as `{agent: (title, created, active)}`."""
    try:
        lines = tmux("list-panes", "-a", "-F", "#{session_name}\t#{session_created}\t#{window_activity}\t#{pane_title}").splitlines()
    except terminal.Refused:  # No session, no server.
        return {}
    return {agent: (title, int(created), int(active)) for agent, created, active, title in (line.split("\t", 3) for line in lines)}


def sessions():
    """The live sessions as Claude's are listed, noting the conversation each holds, which `/clear` changes."""
    with _lock:
        agents, found, changed = saved(), [], False
        for agent, (title, created, active) in panes().items():
            if agent not in agents:
                continue
            one = agents[agent]
            state, _, thread = title.partition(" | ")
            thread = thread.rstrip(".")
            if thread and not (one["thread"] and one["thread"].startswith(thread)):
                # Codex cuts the id, and the file that has it whole comes with the first message.
                file = None if len(thread) == ID_LENGTH else next(ROLLOUTS.glob(f"*/*/*/rollout-*-{thread}*.jsonl"), None)
                if file or len(thread) == ID_LENGTH:
                    one["thread"], changed = file.stem[-ID_LENGTH:] if file else thread, True
            status = "idle" if state == "Ready" else "busy" if state in BUSY or time.time() - created < STARTS_S else "waiting"
            if _since.get(agent, ("", 0))[0] != status:
                _since[agent] = (status, time.time() if agent in _since else active)
            found.append({"id": agent, "name": one["name"], "cwd": one["folder"], "status": status, "since": int(_since[agent][1])})
        if changed:
            save(agents)
        return found


def view(agent):
    """The command that shows an agent, resumed first when it is off."""
    if agent not in panes():
        one = saved()[agent]
        run(agent, one, resume=one["thread"])
    return [terminal.find("tmux"), *TMUX, "attach", "-t", f"={agent}"]


def leave_history(agent):
    """Brings an agent back to its prompt from its history, where tmux drops a paste."""
    if agent in saved():
        tmux("if", "-F", "-t", f"={agent}:", "#{pane_in_mode}", f"send -X -t ={agent}: cancel")


def stop(agent):
    sessions()
    tmux("kill-session", "-t", f"={agent}")


def forget(agent):
    """Stops an agent and lets its conversation go: nothing resumes it any more."""
    if agent in panes():
        stop(agent)
    with _lock:
        save({one: kept for one, kept in saved().items() if one != agent})
