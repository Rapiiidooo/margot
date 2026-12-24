"""`margot new` and `margot add`: makes a workspace, and tells Margot where it is."""
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Absolute, as the files kept beside it are named to Claude Code, which starts elsewhere; a link stays one, its folder kept.
REGISTER = Path(os.environ.get("MARGOT_REGISTER") or Path.home() / ".config" / "margot" / "workspaces.json").expanduser().absolute()

AGENTS = """# {name}

A workspace of Margot, the board the owner works from. Its files are yours to keep true, and the page follows within ten seconds.

- `workspace.json`: the projects, each with an `id`, a `name`, an `icon` and the `folder` it works in. `margot restart` takes an edit.
- `tasks.json`: the open tasks, as `{{"project": "<id>", "text": "<one short action>"}}`. Add one when the owner asks, never for a part of the task you are on, and remove it once done.
- `notes.json`: `you` holds what only the owner can do or decide, in the same form, one line per subject, as `Subject: action`. Before ending a turn that leaves them something, complete the line its subject has, or add one.
- The page piles up the cards of a column whose titles start with the same subject, up to a comma, a colon or a parenthesis.
- An image or a video for the owner, a screenshot most often: `margot show <file> "<title>"` puts it in the page's Media tab. Never open a window for it.
- `kanban.json`, `agents.json`, `closing.json`, `renaming.json` and `pace.json` are Margot's own: never edit them.
"""


def slug(name):
    """The id of a name, its accents dropped."""
    plain = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", plain.lower()).strip("-")


def id_of(config):
    """A workspace's id, which its name gave when its file tells none."""
    return config.get("id") or re.sub(r"[^a-z0-9]+", "-", config["name"].lower()).strip("-")


def known():
    """The folders of the workspaces that Margot knows."""
    return json.loads(REGISTER.read_text()) if REGISTER.exists() else []


def opened():
    """The id and the name of each workspace that Margot knows, by its folder, without those that do not open."""
    found = {}
    for folder in known():
        try:
            config = json.loads((Path(folder) / "workspace.json").read_text())
            found[folder] = id_of(config), config["name"]
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            pass
    return found


def write(file, value):
    if not file.exists():
        file.write_text(value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def new(name, folder=None):
    """Makes a workspace, or finds the one of that name. Its id is the first of its kind that is free, as a renamed one keeps the id of its former name."""
    here = opened()
    folder = Path(folder).expanduser().resolve() if folder else next((Path(at) for at, (_, called) in here.items() if slug(called) == slug(name)), None)
    id, k = slug(name), 1
    while any(id == of for at, (of, _) in here.items() if at != str(folder)):
        k += 1
        id = f"{slug(name)}-{k}"
    folder = folder or HERE / "workspaces" / id
    folder.mkdir(parents=True, exist_ok=True)
    write(folder / "workspace.json", {"id": id, "name": name, "icon": "star", "color": "#e0734f", "projects": [{"id": "general", "name": "General", "icon": "checklist", "color": "#3f8f6b"}]})
    write(folder / "tasks.json", {"tasks": []})
    write(folder / "notes.json", {"you": []})
    write(folder / "AGENTS.md", AGENTS.format(name=name))
    if not (folder / "CLAUDE.md").exists():
        (folder / "CLAUDE.md").symlink_to("AGENTS.md")
    return folder


def add(folder):
    folder = Path(folder).expanduser().resolve()
    if not (folder / "workspace.json").is_file():
        sys.exit(f"{folder} has no workspace.json.")
    if str(folder) not in known():
        try:
            id = id_of(json.loads((folder / "workspace.json").read_text()))
        except (ValueError, KeyError, AttributeError) as error:
            sys.exit(f"{folder}/workspace.json does not open: {error!r}")
        if any(id == of for of, _ in opened().values()):
            sys.exit(f"Another workspace has the id {id}: give this one an id of its own in {folder}/workspace.json.")
        REGISTER.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        REGISTER.write_text(json.dumps([*known(), str(folder)], indent=2) + "\n")
    print(f"Margot knows {folder}.")


if __name__ == "__main__":
    verb, rest = sys.argv[1], sys.argv[2:]
    if not rest or len(rest) > (2 if verb == "new" else 1):
        sys.exit("margot new <name> [folder], or margot add <folder>")
    if verb == "new" and not slug(rest[0]):
        sys.exit("A workspace's name needs a letter or a digit.")
    add(new(*rest) if verb == "new" else rest[0])
