"""`margot show`: the images and the videos that agents show the owner, which the page lists by conversation."""
import contextlib
import itertools
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from pathlib import Path

import register
from workspace import load

# Beside the list of workspaces, and out of any repository: what an agent shows may hold anything of the owner's.
FOLDER = register.REGISTER.with_name("media")
# In the folder of a workspace, the one that the owner opens to take a file elsewhere.
OUT = "Media"
KEPT, KEPT_S, KEPT_BYTES = 200, 30 * 86400, 3 << 30
IMAGE_MAX, VIDEO_MAX, TITLE_MAX = 50 << 20, 500 << 20, 200
ID = re.compile(r"[0-9a-f]{16}")
STARTS = {b"\x89PNG\r\n\x1a\n": "image/png", b"\xff\xd8\xff": "image/jpeg", b"GIF8": "image/gif"}
SUFFIXES = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif", "image/webp": ".webp", "video/mp4": ".mp4", "video/webm": ".webm"}
# What starts as an MP4 or a MOV does and is no video: the photos of a phone, an AVIF, a sound.
NO_VIDEO = (b"heic", b"heix", b"heim", b"heis", b"hevc", b"hevx", b"mif1", b"msf1", b"avif", b"avis", b"M4A ", b"M4B ")


def kind(file):
    """The type of an image or a video, by how its file starts. None for anything else, such as an SVG, whose scripts would run as the page's own."""
    with file.open("rb") as source:
        head = source.read(64)
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "image/webp"
    if head[:4] == b"\x1aE\xdf\xa3" and b"webm" in head:
        return "video/webm"
    # Browsers play a MOV that holds what an MP4 does, once it is called one.
    if head[4:8] == b"ftyp" and head[8:12] not in NO_VIDEO:
        return "video/mp4"
    return next((one for start, one in STARTS.items() if head.startswith(start)), None)


def listed(workspace):
    """What the agents of a workspace show, the last one first."""
    found = []
    for file in (FOLDER / workspace).glob("*.json"):
        try:
            found.append({"id": file.stem, **json.loads(file.read_text())})
        except (OSError, ValueError):  # Removed meanwhile.
            continue
    return sorted(found, key=lambda one: one["at"], reverse=True)


def find(workspace, id):
    """The file of an image or a video and its type, or None once it is gone."""
    file = FOLDER / workspace / id
    try:
        return (file, kind(file)) if ID.fullmatch(id) and kind(file) else None
    except OSError:
        return None


def copies(workspace, id):
    """What the owner's folder still holds of a file, whatever they call it there. One that they edited is theirs alone."""
    with contextlib.suppress(FileNotFoundError):
        was = (FOLDER / workspace / id).stat()
        return [Path(one) for one in os.scandir(FOLDER / workspace / OUT) if (now := one.stat(follow_symlinks=False)).st_mtime_ns == was.st_mtime_ns and now.st_size == was.st_size]
    return []


def take_out(workspace, id):
    """Puts a copy of a file under its title in the owner's folder, unless it is there, and gives its path."""
    if found := copies(workspace, id):
        return found[0]
    file, what = find(workspace, id)
    title = json.loads(file.with_name(f"{id}.json").read_text())["title"]
    # Without what a system or a synchronized folder refuses in a name, nor the ending that the title of a file shown without one has.
    stem = re.sub(r"(?i)\.(png|jpe?g|gif|webp|mp4|m4v|mov|webm)$", "", " ".join(re.sub(r'[\\/:*?"<>|\x00-\x1f]', " ", title).split()))
    stem = stem.strip(". ").encode()[:200].decode(errors="ignore").strip() or "Untitled"
    with file.open("rb") as source:
        suffix = ".mov" if source.read(12)[4:] == b"ftypqt  " else SUFFIXES[what]
    folder = file.parent / OUT
    folder.mkdir(mode=0o700, exist_ok=True)
    one = next(one for k in itertools.count(1) if not (one := folder / f"{stem}{f' {k}' if k > 1 else ''}{suffix}").exists())
    if sys.platform == "darwin":  # A clone, which takes neither time nor room.
        subprocess.run(["cp", "-cp", file, one], check=True)
    else:
        shutil.copy2(file, one)
    return one


def reveal(workspace, ids):
    """Shows files in the owner's folder, on the screen of this computer."""
    files = [take_out(workspace, id) for id in ids if find(workspace, id)]
    if files:
        subprocess.Popen(["open", "-R", *files] if sys.platform == "darwin" else ["xdg-open", files[0].parent], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return bool(files)


def remove(workspace, ids):
    for id in filter(ID.fullmatch, ids):
        for one in (*copies(workspace, id), FOLDER / workspace / f"{id}.json", FOLDER / workspace / id):
            one.unlink(missing_ok=True)
    return True


def keep(workspace, file, about):
    """Keeps a copy of a file with what the page says of it, and lets the oldest go."""
    folder, id = FOLDER / workspace, secrets.token_hex(8)
    for one in (FOLDER, folder):
        one.mkdir(mode=0o700, parents=True, exist_ok=True)
    shutil.copyfile(file, folder / id)
    # The page lists it by this file, which comes once the copy is whole.
    draft = folder / f"{id}.tmp"
    draft.write_text(json.dumps({**about, "at": round(time.time(), 3)}, ensure_ascii=False) + "\n")
    draft.replace(folder / f"{id}.json")
    room = KEPT_BYTES
    for k, one in enumerate(listed(workspace)):
        copy = folder / one["id"]
        room -= copy.stat().st_size if copy.exists() else 0
        if k >= KEPT or time.time() - one["at"] > KEPT_S or room < 0:
            remove(workspace, [one["id"]])


def whose(agent, here):
    """The workspace of the conversation that shows something, with its project and its task: by its agent, or else by the folder it works in."""
    known = load().values()
    for at in known:
        if agent and agent in at.read("agents.json").values():
            return at, *at.work_of(agent)
    at = max((one for one in known if here.is_relative_to(one.root)), key=lambda one: len(one.root.parts), default=None)
    return at, *(at.work_of(agent) if at else ("", ""))


def show(path, title=""):
    file = Path(path).expanduser()
    try:
        what, size = kind(file), file.stat().st_size
    except OSError as error:
        sys.exit(f"{file}: {error.strerror}.")
    video = bool(what) and what.startswith("video/")
    if not what or size > (VIDEO_MAX if video else IMAGE_MAX):
        sys.exit(f"{file}: Margot shows a PNG, a JPEG, a WebP or a GIF of 50 MB at most, and an MP4, a MOV or a WebM of 500 MB at most.")
    # Claude Code names the folder of a background session by its id, and `hosted.py` names the others.
    agent = os.environ.get("MARGOT_AGENT") or Path(os.environ.get("CLAUDE_JOB_DIR", "")).name
    at, project, task = whose(agent, Path.cwd())
    if not at:
        sys.exit("No workspace of Margot has this folder: run it from one.")
    keep(at.id, file, {"title": " ".join(title.split())[:TITLE_MAX] or file.name, "kind": "video" if video else "image", "agent": agent, "project": project, "task": task})
    print(f"In the Media tab of {at.name}{f', under {task}' if task else ''}.")


if __name__ == "__main__":
    if not 2 <= len(sys.argv) <= 3:
        sys.exit("margot show <image or video> [title]")
    show(*sys.argv[1:])
