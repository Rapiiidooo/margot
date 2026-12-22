"""`margot show`: the images that agents show the owner, which the page lists by conversation."""
import json
import os
import re
import secrets
import sys
import time
from pathlib import Path

import register
from workspace import load

# Beside the list of workspaces, and out of any repository: an image may show anything of the owner's.
FOLDER = register.REGISTER.with_name("images")
KEPT, KEPT_S = 200, 30 * 86400
SIZE_MAX, TITLE_MAX = 50 << 20, 200
ID = re.compile(r"[0-9a-f]{16}")
STARTS = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"GIF8": "image/gif"}


def kind(data):
    """The type of an image, by how its file starts. None for anything else, such as an SVG, whose scripts would run as the page's own."""
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    return next((one for start, one in STARTS.items() if data.startswith(start)), None)


def listed(workspace):
    """The images of a workspace, the last one first."""
    found = []
    for file in (FOLDER / workspace).glob("*.json"):
        try:
            found.append({"id": file.stem, **json.loads(file.read_text())})
        except (OSError, ValueError):  # Removed meanwhile.
            continue
    return sorted(found, key=lambda one: one["at"], reverse=True)


def find(workspace, id):
    """An image and its type, or None once it is gone."""
    try:
        data = (FOLDER / workspace / id).read_bytes() if ID.fullmatch(id) else b""
    except OSError:
        return None
    return (data, kind(data)) if kind(data) else None


def remove(workspace, ids):
    for id in filter(ID.fullmatch, ids):
        for name in (f"{id}.json", id):
            (FOLDER / workspace / name).unlink(missing_ok=True)
    return True


def keep(workspace, data, about):
    """Keeps a copy of an image with what the page says of it, and lets the oldest go."""
    folder, id = FOLDER / workspace, secrets.token_hex(8)
    for one in (FOLDER, folder):
        one.mkdir(mode=0o700, parents=True, exist_ok=True)
    (folder / id).write_bytes(data)
    # The page lists it by this file, which comes once the image is whole.
    draft = folder / f"{id}.tmp"
    draft.write_text(json.dumps({**about, "at": round(time.time(), 3)}, ensure_ascii=False) + "\n")
    draft.replace(folder / f"{id}.json")
    remove(workspace, [one["id"] for k, one in enumerate(listed(workspace)) if k >= KEPT or time.time() - one["at"] > KEPT_S])


def whose(agent, here):
    """The workspace of the conversation that shows an image, with its project and its task: by its agent, or else by the folder it works in."""
    known = load().values()
    for at in known:
        key = next((key for key, one in at.read("agents.json").items() if agent and one == agent), None)
        if key:
            project, _, task = key.partition(": ")
            return at, project, task
    at = max((one for one in known if here.is_relative_to(one.root)), key=lambda one: len(one.root.parts), default=None)
    session = next((one for one in at.agents() if agent and one["id"] == agent), {}) if at else {}
    return at, session.get("app", ""), session.get("name", "")


def show(path, title=""):
    file = Path(path).expanduser()
    try:
        data = file.read_bytes()
    except OSError as error:
        sys.exit(f"{file}: {error.strerror}.")
    if not kind(data) or len(data) > SIZE_MAX:
        sys.exit(f"{file}: Margot shows a PNG, a JPEG, a WebP or a GIF, of 50 MB at most.")
    # Claude Code names the folder of a background session by its id, and `hosted.py` names the others.
    agent = os.environ.get("MARGOT_AGENT") or Path(os.environ.get("CLAUDE_JOB_DIR", "")).name
    at, project, task = whose(agent, Path.cwd())
    if not at:
        sys.exit("No workspace of Margot has this folder: run it from one.")
    keep(at.id, data, {"title": " ".join(title.split())[:TITLE_MAX] or file.name, "agent": agent, "project": project, "task": task})
    print(f"In the Images tab of {at.name}{f', under {task}' if task else ''}.")


if __name__ == "__main__":
    if not 2 <= len(sys.argv) <= 3:
        sys.exit("margot show <image> [title]")
    show(*sys.argv[1:])
