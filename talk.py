"""What the owner and their agents said to each other, for the search: read from the files where Claude Code and Codex keep their conversations, and held in memory alone."""
import json
import re
import threading
import unicodedata
from datetime import datetime
from pathlib import Path

import hosted
import terminal
from repository import bare

CLAUDE = Path.home() / ".claude" / "projects"
# A line with none of these has nobody say anything: most of a file is what the tools answered.
SAYS = (b'"type":"text"', b'"role":"user"', b'"queued_command"', b'"type":"message"')
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>", re.S)
# What the tools write in the owner's name.
ASIDE = re.compile(r"\s*(?:<(?:command-|local-command-|bash-|task-notification|environment_context|user_instructions)|# AGENTS\.md|\[Image: )")
_known, _reading = {}, threading.Lock()


def plain(text):
    """A text without its capitals nor its accents, as the page has the words it looks for."""
    return (text if text.isascii() else re.sub(r"[\u0300-\u036f]", "", unicodedata.normalize("NFD", text))).lower()


def heard(line):
    """What a line of a conversation has the owner or the agent say, as `(when, by the owner, text)`, or None."""
    if b'"tool_use_id"' in line or not any(one in line for one in SAYS):
        return None
    row = json.loads(line)
    kind, said, origin = row.get("type"), row.get("message") or {}, row.get("origin") or {}
    if kind == "response_item":
        said = row["payload"]
        kind = said.get("role") if said.get("type") == "message" else ""
    elif kind == "attachment" and row["attachment"].get("commandMode") == "prompt":  # Typed while the agent worked.
        kind, said, origin = "user", {"content": row["attachment"].get("prompt")}, row["attachment"].get("origin") or {}
    if kind not in ("user", "assistant") or origin.get("kind", "human") != "human" or any(row.get(one) for one in ("isMeta", "isSidechain", "isCompactSummary")):
        return None
    parts = said.get("content") or []
    texts = [parts] if isinstance(parts, str) else [one["text"] for one in parts if one.get("text")]
    if kind == "user":
        texts = [one for one in (REMINDER.sub("", one) for one in texts) if not ASIDE.match(one)]
    text = "\n".join(texts).strip()
    return (int(datetime.fromisoformat(row["timestamp"]).timestamp()), kind == "user", text) if text else None


class Talk:
    """A conversation, read on from where its last reading stopped."""

    def __init__(self, file):
        self.file, self.at, self.said = file, 0, []

    def read(self):
        try:
            if self.file.stat().st_size == self.at:
                return
            with self.file.open("rb") as source:
                source.seek(self.at)
                for line in source:
                    if not line.endswith(b"\n"):  # Still being written.
                        break
                    self.at += len(line)
                    try:
                        one = heard(line)
                    except (ValueError, KeyError, TypeError, AttributeError):  # Of a version that writes it otherwise.
                        continue
                    if one:
                        self.said.append((*one, plain(one[2])))
        except OSError:  # Removed meanwhile.
            pass


def file_of(agent, conversation):
    """Where the conversation of an agent is kept, None for an agent of Antigravity, which writes none that Margot reads."""
    if hosted.owns(agent):
        thread = hosted.saved().get(agent, {}).get("thread")
        return next(hosted.ROLLOUTS.glob(f"*/*/*/rollout-*-{thread}.jsonl"), None) if thread else None
    return next(CLAUDE.glob(f"*/{conversation}.jsonl"), None) if conversation else None


def follow(root, agents):
    """Reads what these agents and the owner have said until now, all of it the first time."""
    with _reading:
        try:
            held = terminal.conversations(root)
        except (terminal.Refused, ValueError) as error:
            return print(f"The conversations cannot be found: {error}")
        for agent in agents:
            file = file_of(agent, held.get(agent))
            if file and (agent not in _known or _known[agent].file != file):  # `/clear` starts another.
                _known[agent] = Talk(file)
            if agent in _known:
                _known[agent].read()


def find(asked):
    """For each of these agents, the last thing said that has all the words asked of its conversation: its line that has the most of them, when it was said, and whether by the owner."""
    found = {}
    with _reading:
        for agent, words in asked.items():
            if agent not in _known or not words:
                continue
            _known[agent].read()
            last = next((one for one in reversed(_known[agent].said) if all(word in one[3] for word in words)), None)
            if last:
                at, mine, text, _ = last
                line = max(text.splitlines(), key=lambda one: sum(word in plain(one) for word in words))
                found[agent] = {"at": at, "mine": mine, "text": bare(line)}
    return found
