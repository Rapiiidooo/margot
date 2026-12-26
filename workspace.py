"""A workspace: a folder with its `workspace.json`, its tasks, and the agents that work on them."""
import json
import os
import re
import secrets
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

import hosted
import limits
import register
import repository
import setup
import talk
import terminal

SESSIONS = Path.home() / ".claude" / "sessions"
HOME = Path(__file__).resolve().parent
# The lasting agent that every workspace has, to change Margot itself.
SELF = "margot"
COLUMNS = ("later", "you", "todo", "now", "wip")
# To do holds what the trackers give, and In progress what has an agent: neither may go.
KEPT = ("todo", "wip")
# The largest model of each family, by the name its CLI takes: the first is the default.
MODELS = {"claude-opus-5-6": "Opus 5.6", "claude-fable-5-2": "Fable 5.2", "gpt-6.3-astra": "Astra 6.3", "gemini-4-neon": "Neon 4"}
EFFORTS = {"max": "Max", "xhigh": "X-high", "high": "High", "medium": "Medium", "low": "Low"}
TOOL = {"claude": "claude", "gpt": "codex", "gemini": "agy"}
NAME_MAX, LABEL_MAX, TEXT_MAX = 60, 40, 500
CLOSE_EFFORT = "medium"
CLOSE_STARTS_S = 20
FRESH_S = 4
# How old the releases and the runs that the search looks through may be.
SEARCH_S = 60
# Without it, an agent notes each part, finding and check of its task as another task.
WHOLE = "Carry this task through to its end yourself: its parts, its fixes, its checks and whatever you find on its subject are your own steps, never new tasks. Stop only for what you cannot do yourself, a go, a decision or an action of the owner's or an outside wait, and leave all of it in a single entry: this task's own, or one that starts with its subject."
# The same for an agent that has the tasks of a pile.
WHOLE_PILE = "Carry these tasks through to their end yourself: their parts, their fixes, their checks and whatever you find on their subject are your own steps, never new tasks. Stop only for what you cannot do yourself, a go, a decision or an action of the owner's or an outside wait, and leave it in the entry of the task it belongs to."


def efforts_of(model):
    """Gemini has no max, and would fall to high. A provider's model has none: Claude Code knows the efforts of Claude's alone."""
    if "/" in model:
        return {}
    return {effort: name for effort, name in EFFORTS.items() if not (effort == "max" and model.startswith("gemini-"))}


def apart(card, text):
    """The subject and the title of a tracker's entry in what is typed for it, as `Subject: title`: the subject is new when the title is the entry's own, or the one the card has."""
    if found := re.fullmatch(rf"(.+?)\s?: {re.escape(card['text'])}", text):
        return found[1], card["text"]
    if card["subject"] and (found := re.fullmatch(rf"{re.escape(card['subject'])}\s?: (.+)", text)):
        return card["subject"], found[1]
    return "", text


def starter(pace):
    """The function that opens an agent of a model's family. A model of Ollama or of the owner's providers, named `provider/model`, runs in Claude Code pointed at its provider."""
    if "/" in pace["model"]:
        run = setup.settings(pace["model"])
        return lambda folder, name, _, **more: terminal.start(folder, name, run, **more)
    return {"claude": terminal.start, "gpt": partial(hosted.start, "codex"), "gemini": partial(hosted.start, "agy")}[pace["model"].split("-")[0]]


def sessions():
    """Every agent session open on this Mac. Only Claude's public `.json` is read, never the `.key` beside it."""
    found = []
    for file in SESSIONS.glob("*.json"):
        try:
            one = json.loads(file.read_text())
            os.kill(one["pid"], 0)
        except (OSError, ValueError, KeyError):
            continue
        since = one.get("statusUpdatedAt") or one.get("startedAt") or 0
        found.append({"id": one.get("jobId"), "name": one.get("name") or "unnamed", "cwd": str(one.get("cwd", "")), "status": one.get("status", ""), "since": since // 1000})
    return found + hosted.sessions()


def load():
    """The workspaces of the register by their id, without those that do not open."""
    found = {}
    for folder in register.known():
        try:
            one = Workspace(folder)
            found[one.id] = one
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            print(f"{folder}: {error!r}", file=sys.stderr)
    return found


class Workspace:
    def __init__(self, folder):
        self.folder = Path(folder).resolve()
        config = json.loads((self.folder / "workspace.json").read_text())
        self.name = config["name"]
        self.id = register.id_of(config)
        # The page writes it in its addresses, where `/another.site` would lead its requests there, its key with them.
        if not re.fullmatch(r"[A-Za-z0-9_-]+", self.id):
            raise ValueError(f"the id {self.id!r} holds more than letters, digits and dashes")
        self.root = (self.folder / config.get("root", ".")).resolve()
        self.mark, self.icon, self.color = config.get("mark"), config.get("icon"), config.get("color", "")
        self.language = config.get("language", "the owner's language")
        self.take_role = config.get("take_role")
        self.themes = config.get("themes", {})
        self.projects = config.get("projects", [])
        self.helpers = config.get("agents", [])
        self.specs = {one["id"]: one for one in [*self.helpers, *self.projects]}
        self.specs.setdefault(SELF, {"id": SELF, "name": "Margot", "icon": "margot", "color": "linear-gradient(135deg, #ff9a5a, #e5487f)", "title": "Margot changes this page", "folder": str(HOME), "role": self.own_role()})
        self.repositories = [spec for spec in self.projects if "base" in spec]
        self.fresh = {"at": 0, "cards": {}}
        self.reading, self.arranging, self.staffing = threading.Lock(), threading.Lock(), threading.Lock()
        terminal.keep_in_place(self.folder)

    # Its files

    def path_of(self, spec):
        return (self.root / spec.get("folder", ".")).resolve()

    def named(self, file):
        """How an agent that starts at the root calls a file of this folder."""
        return os.path.relpath(self.folder / file, self.root)

    def read(self, name):
        """A JSON object of this folder, empty when it is missing or broken."""
        try:
            return json.loads((self.folder / name).read_text())
        except (OSError, ValueError):
            return {}

    def save(self, name, value):
        draft = self.folder / f"{name}.tmp"
        draft.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")
        draft.replace(self.folder / name)

    def call(self, name):
        """Gives it another name, in its file as the owner wrote it. Its id stays: its address goes by it, and what browsers remember of it."""
        if not name:
            return False
        file = (self.folder / "workspace.json").resolve()
        text = file.read_bytes().decode()  # With the ends of its lines, which read_text would change.
        config = json.loads(text)
        wanted, draft = {**config, "id": self.id, "name": name}, ""
        for found in re.finditer(r'(\s*)("name"\s*:\s*)"(?:[^"\\]|\\.)*"', text):
            id = "" if "id" in config else f'"id": {json.dumps(self.id)},{found[1] or " "}'
            draft = f"{text[:found.start()]}{found[1]}{id}{found[2]}{json.dumps(name, ensure_ascii=False)}{text[found.end():]}"
            if json.loads(draft) == wanted:
                break
        else:
            draft = json.dumps(wanted, ensure_ascii=False, indent=2) + "\n"
        made = file.with_name("workspace.json.tmp")
        made.write_bytes(draft.encode())
        made.replace(file)
        self.name = name
        return True

    def read_list(self, name, key):
        """The list that people and agents keep by hand, with a line that says so when the file is broken."""
        try:
            return json.loads((self.folder / name).read_text()).get(key, [])
        except FileNotFoundError:
            return []
        except (OSError, ValueError, AttributeError) as error:
            return [{"project": "", "text": f"Fix {self.named(name)}: {error}"}]

    def own_role(self):
        return f"""Change Margot as the owner asks: the page, how it looks and what it shows, or the {self.name} workspace. Margot is the app of this folder: read its README.md and skills/margot/SKILL.md first, then its AGENTS.md if it has one. The workspace's name, logo, projects and lasting agents are in {self.folder / "workspace.json"}; to commit there, follow that folder's own AGENTS.md or README.md. An edit of the page reaches every workspace, one of workspace.json this one alone. Run `margot restart` after either: the open pages reload and the agents go on. Answer in {self.language}."""

    # What the page draws

    def face(self, id):
        """The icon and the color of a project, its own or its theme's."""
        spec = self.specs.get(id, {})
        return {"icon": spec.get("icon", "layers"), "color": spec.get("color") or self.themes.get(spec.get("theme"), {}).get("color", "")}

    def page(self):
        """What the page needs before its first reading."""
        apps = {one["id"]: {"name": one["name"], **self.face(one["id"]), "theme": one.get("theme"), "waits": one.get("to_release", "To release"), "title": one.get("title", one["name"]), "repository": "base" in one} for one in self.specs.values()}
        themes = [{"name": theme["name"], "projects": found} for id, theme in self.themes.items() if (found := [spec["id"] for spec in self.repositories if spec.get("theme") == id])]
        return {"id": self.id, "name": self.name, "mark": self.mark, "apps": apps, "themes": themes, "starts": [id for id in self.specs if id != SELF], "own": SELF, "columns": self.column_ids(), "labels": self.read_labels(), "projects": [spec["id"] for spec in self.projects]}

    def read_cards(self, projects):
        """Every task by its key: the owner's lines first, then the trackers in their order. `state` is the column it starts in, `own` a task no tracker holds."""
        found = [{"project": y.get("project", ""), "state": "you", "text": y.get("text", ""), "file": self.named("notes.json"), "own": False} for y in self.read_list("notes.json", "you")]
        found += [{"project": t.get("project", ""), "state": "todo", "text": t.get("text", ""), "file": self.named("tasks.json"), "own": True} for t in self.read_list("tasks.json", "tasks")]
        found += [{"project": p["id"], **b, "file": f"{self.specs[p['id']].get('folder', '.')}/{b['file']}", "own": False} for p in projects for b in p.pop("backlog")]
        times, subjects = self.read("estimates.json"), self.read("subjects.json")
        return {key: {**card, "time": times.get(key, ""), "subject": subjects.get(key, "")} for card in found for key in [f"{card['project'] or 'all'}: {card['text']}"]}

    def column_ids(self, saved=None):
        """The page's own columns the owner kept, then the ones they made."""
        saved = self.read("kanban.json") if saved is None else saved
        return [name for name in COLUMNS if name not in saved.get("removed", [])] + saved.get("made", [])

    def read_moves(self, cards):
        """The columns in the owner's order, each with the cards they arranged that are still there."""
        saved = self.read("kanban.json")
        ids = self.column_ids(saved)
        names = [name for name in saved if name in ids]
        names += [name for name in ids if name not in names]
        return {name: [key for key in saved.get(name, []) if key in cards] for name in names}

    def read_labels(self):
        """The columns the owner named, with their names."""
        ids = self.column_ids()
        return {name: label for name, label in self.read("kanban.json").get("labels", {}).items() if name in ids}

    def save_kanban(self, columns, labels):
        saved = self.read("kanban.json")
        self.save("kanban.json", {"labels": labels, "made": saved.get("made", []), "removed": saved.get("removed", []), **columns})

    def add_column(self, label, restore=None, after=None):
        """Makes a column of the owner's after the column `after`, or last, or brings back one of the page's own there. False when its name is empty."""
        label = " ".join(str(label).split())[:LABEL_MAX]
        with self.arranging:
            if not self.fresh["at"] or not label:
                return False
            saved, placed = self.read("kanban.json"), self.read_moves(self.fresh["cards"])
            labels, made, removed = saved.get("labels", {}), saved.get("made", []), saved.get("removed", [])
            if restore in removed:
                name, removed = restore, [one for one in removed if one != restore]
            else:
                name = f"c-{secrets.token_hex(3)}"
                labels, made = {**labels, name: label}, [*made, name]
            order = list(placed)
            order.insert(order.index(after) + 1 if after in order else len(order), name)
            self.save("kanban.json", {"labels": labels, "made": made, "removed": removed, **{one: placed.get(one, []) for one in order}})
            return True

    def remove_column(self, name):
        """Takes a column away: its cards go back to the column their source gives them. False for To do, In progress, or a column that is not there."""
        with self.arranging:
            saved = self.read("kanban.json")
            if name in KEPT or name not in self.column_ids(saved):
                return False
            kept = {key: value for key, value in saved.items() if key != name}
            kept["labels"] = {key: value for key, value in saved.get("labels", {}).items() if key != name}
            if name in COLUMNS:
                kept["removed"] = [*saved.get("removed", []), name]
            else:
                kept["made"] = [one for one in saved.get("made", []) if one != name]
            self.save("kanban.json", kept)
            return True

    def kanban(self, cards):
        """The keys of each column: as the owner left them, a card never moved following its neighbour in the trackers, and a card with an agent in progress."""
        columns = self.read_moves(cards)
        held = [key for key in self.read("agents.json") if key in cards]
        for name in columns:
            if name != "wip":
                columns[name] = [key for key in columns[name] if key not in held]
        columns["wip"] = [key for key in held if key not in columns["wip"]] + columns["wip"]
        placed = {key: name for name, keys in columns.items() for key in keys}
        last = {}
        for key, card in cards.items():
            name = card["state"] if card["state"] in columns else "todo"
            if key not in placed:
                columns[name].insert(columns[name].index(last[name]) + 1 if name in last else 0, key)
            if placed.get(key, name) == name:
                last[name] = key
        return columns

    def state(self):
        with self.reading:
            if time.time() - self.fresh["at"] > FRESH_S:
                stores = self.read("notes.json").get("stores", {})
                with ThreadPoolExecutor(8) as pool:
                    projects = list(pool.map(lambda spec: repository.project(spec, self.path_of(spec), stores.get(spec["id"])), self.repositories))
                self.fresh.update(at=time.time(), projects=projects, cards=self.read_cards(projects))
                self.follow(self.fresh["cards"])
            cards, live, closing, renaming = self.fresh["cards"], self.agents(), self.read("closing.json"), self.read("renaming.json")
            if any(key not in cards for key in closing) or any(one.get("done") for one in renaming.values()):
                threading.Thread(target=self.settle, args=(cards, live), daemon=True).start()
            choices = self.choices()
            pace = self.read_pace(choices)
            pending = {key: {"text": one["text"], "agent": one["agent"], "at": one["at"]} for key, one in renaming.items() if not one.get("done") and key in cards}
            renamed = {key: one["to"] for key, one in renaming.items() if one.get("done") and key not in cards}
            return {**self.fresh, "agents": live, "closing": closing, "renaming": pending, "renamed": renamed, "linked": self.read("agents.json"), "pace": pace, "paces": self.read("pace.json").get("tasks", {}), "choices": choices, "kanban": self.kanban(cards), "labels": self.read_labels()}

    def ci(self):
        """The CI of the repositories on GitHub: every run under way with its jobs, the last ones over, and the self-hosted runners."""
        with ThreadPoolExecutor(8) as pool:
            found = list(pool.map(lambda spec: repository.ci(spec, self.path_of(spec)), self.repositories))
        going, over = self.sort_runs([run for one in found for run in one["runs"]])
        return {"going": going, "over": over, "runners": [host for one in found for host in one["runners"]]}

    def sort_runs(self, runs):
        """The runs under way, and the last ones over."""
        return [run for run in runs if not run["ended"]], sorted((run for run in runs if run["ended"]), key=lambda run: -run["ended"])[: repository.FINISHED]

    def search(self):
        """What the page's search looks through: the tasks with what their entries say, the agents, whose conversations are read meanwhile, the releases and the runs of the CI."""
        if time.time() - self.fresh["at"] > SEARCH_S:
            self.state()
        cards = self.read_cards([{"id": spec["id"], "backlog": repository.backlog(self.path_of(spec), whole=True)} for spec in self.repositories])
        linked, agents = self.read("agents.json"), [one for one in self.agents() if one["id"]]
        off = {agent for key, agent in linked.items() if key in cards or key == SELF} - {one["id"] for one in agents}
        agents += [{"id": one, "app": "", "name": "", "status": "off"} for one in off]
        threading.Thread(target=talk.follow, args=(self.root, [one["id"] for one in agents]), daemon=True).start()
        found = [{"key": key, "column": name, "agent": linked.get(key), **{one: cards[key].get(one, "") for one in ("project", "text", "subject", "says")}} for name, keys in self.kanban(cards).items() for key in keys]
        # The page shows the releases and the CI of a workspace that has themes.
        shown = {id for theme in self.page()["themes"] for id in theme["projects"]}
        going, over = self.sort_runs([run for spec in self.repositories if shown for run in repository.recent(spec, self.path_of(spec))])
        return {"id": self.id, "name": self.name, "apps": self.page()["apps"], "labels": self.read_labels(), "own": linked.get(SELF), "cards": found, "agents": agents, "projects": [one for one in self.fresh["projects"] if one["id"] in shown], "runs": going + over}

    # What the owner does to the tasks

    def add(self, project, text, column):
        """Writes a task of the owner's at the top of a column. False when it is empty, or there already."""
        text = " ".join(str(text).split())[:TEXT_MAX]
        key = f"{project or 'all'}: {text}"
        with self.staffing:
            if not text or column not in self.column_ids() or key in self.fresh["cards"] or project and project not in self.specs:
                return False
            kept = self.read("tasks.json")
            self.save("tasks.json", {**kept, "tasks": [*kept.get("tasks", []), {"project": project, "text": text}]})
            self.fresh["at"] = 0
        self.state()
        first = self.kanban(self.fresh["cards"])[column]
        return self.move([key], column, next((one for one in first if one != key), None))

    def move(self, keys, column, before):
        """Puts cards in `column`, in this order, ahead of the card `before` or last. False when the page showed a card that has gone."""
        if column != "wip" and self.read("agents.json").keys() & set(keys):
            # Out of progress, a card loses its conversation: the agent that takes it up later starts blank.
            with self.staffing:
                self.unlink([key for key in keys if key in self.fresh["cards"]])
        with self.arranging:
            cards = self.fresh["cards"]
            if any(key not in cards for key in keys) or column not in self.column_ids():
                return False
            # A column the owner never arranged stays out of the file, so it keeps following its source.
            columns = {name: [key for key in kept if key not in keys] for name, kept in self.read_moves(cards).items()}
            target = columns[column] = [key for key in self.kanban(cards)[column] if key not in keys]
            at = target.index(before) if before in target else len(target)
            target[at:at] = keys
            self.save_kanban(columns, self.read_labels())
            return True

    def arrange(self, names):
        """Puts the columns in this order. False when it does not name each of them once."""
        with self.arranging:
            if not self.fresh["at"] or sorted(names) != sorted(self.column_ids()):
                return False
            columns = self.read_moves(self.fresh["cards"])
            self.save_kanban({name: columns[name] for name in names}, self.read_labels())
            return True

    def sort_column(self, name):
        """Puts the cards of a column by activity, in the order of `agents`: the ones that wait for the owner, those at work, then the others from the last that worked. The cards whose agent is off, or that have none, come after them, as they were. False when there is no such column."""
        rank = {one["id"]: k for k, one in enumerate(self.agents())}
        linked = self.read("agents.json")
        with self.arranging:
            if not self.fresh["at"] or name not in self.column_ids():
                return False
            cards = self.fresh["cards"]
            columns = self.read_moves(cards)
            columns[name] = sorted(self.kanban(cards)[name], key=lambda key: rank.get(linked.get(key), len(rank)))
            self.save_kanban(columns, self.read_labels())
            return True

    def rename(self, column, label):
        """Names a column, or gives it back the page's own name when `label` is empty. False when there is no such column, or one of the owner's would lose its name."""
        with self.arranging:
            if not self.fresh["at"] or column not in self.column_ids() or not isinstance(label, str) or column not in COLUMNS and not label.strip():
                return False
            labels = {**self.read_labels(), column: " ".join(label.split())[:LABEL_MAX]}
            self.save_kanban(self.read_moves(self.fresh["cards"]), {name: text for name, text in labels.items() if text})
            return True

    def close(self, keys):
        """Closes tasks and ends the conversation that has no other: a line of `notes.json` or `tasks.json` goes at once, and one agent clears the trackers of the repositories. False when the page showed a card that has gone."""
        with self.staffing:
            cards, closing = self.fresh["cards"], self.read("closing.json")
            if not keys or any(key not in cards for key in keys):
                return False
            self.unlink(keys)
            tracked = [key for key in keys if not cards[key]["own"] and "base" in self.specs.get(cards[key]["project"], {})]
            if tracked:
                old = {closing[key]["agent"] for key in tracked if key in closing}
                closing |= dict.fromkeys(tracked, {"agent": self.start_closer([cards[key] for key in tracked]), "at": int(time.time())})
                self.save("closing.json", closing)
                for agent in old - {one["agent"] for one in closing.values()}:
                    if self.is_live(agent):
                        self.halt(agent)
            for name, lines in (("notes.json", "you"), ("tasks.json", "tasks")):
                gone = [(cards[key]["project"], cards[key]["text"]) for key in keys if cards[key]["file"] == self.named(name)]
                if gone:
                    kept = json.loads((self.folder / name).read_text())
                    kept[lines] = [one for one in kept[lines] if (one.get("project", ""), one.get("text", "")) not in gone]
                    self.save(name, kept)
            self.fresh["at"] = 0
            return True

    def rename_task(self, key, text=None, project=None):
        """Gives a task another title or another project, None keeping its own, and leaves it its column, its estimate and its agent: a line of `notes.json` or `tasks.json` at once, a tracker's entry, which stays in its repository, by an agent that commits it, unless only the subject ahead of its title changes, which the board keeps. False when the card has gone or is closing, the title is empty or another card's, or the project is not one it can take."""
        with self.staffing:
            cards = self.fresh["cards"]
            card, renaming = cards.get(key), self.read("renaming.json")
            if not card or key in self.read("closing.json"):
                return False
            text = card["text"] if text is None else " ".join(str(text).split())[:TEXT_MAX]
            project = card["project"] if project is None else project
            mine = next(((name, lines) for name, lines in (("notes.json", "you"), ("tasks.json", "tasks")) if card["file"] == self.named(name)), None)
            if mine:  # Its line takes the subject with the title.
                subject = card["subject"] if text == card["text"] else ""
            else:
                subject, text = apart(card, text)
            to = f"{project or 'all'}: {text}"
            if not text or to != key and to in cards or project != card["project"] and not (mine and (not project or project in self.specs)):
                return False
            if subject != card["subject"]:
                subjects = self.read("subjects.json")
                subjects.pop(key, None)
                self.save("subjects.json", {**subjects, **({key: subject} if subject else {})})
                self.fresh["at"] = 0
            if to == key:
                return True
            if mine:
                kept = json.loads((self.folder / mine[0]).read_text())
                line = next((one for one in kept[mine[1]] if (one.get("project", ""), one.get("text", "")) == (card["project"], card["text"])), None)
                if not line:
                    return False
                line.update(project=project, text=text)
                self.save(mine[0], kept)
                self.rekey(key, to)
                renaming[key] = {"to": to, "text": text, "agent": None, "at": int(time.time()), "done": True}
            else:
                old = renaming.get(key)
                others = [one for one, other in cards.items() if other["file"] == card["file"] and one != key]
                renaming[key] = {"to": to, "text": text, "file": card["file"], "others": others, "agent": self.start_renamer(card, text), "at": int(time.time())}
                if old and old["agent"] and self.is_live(old["agent"]):
                    self.halt(old["agent"])
            self.save("renaming.json", renaming)
            self.fresh["at"] = 0
            return True

    def rekey(self, old, new):
        """Hands a renamed card's column, estimate, subject, agent and model over to its new key."""
        with self.arranging:
            saved = self.read("kanban.json")
            if any(old in value for value in saved.values() if isinstance(value, list)):
                self.save("kanban.json", {name: [new if one == old else one for one in value] if isinstance(value, list) else value for name, value in saved.items()})
        for name in ("agents.json", "estimates.json", "subjects.json"):
            kept = self.read(name)
            if old in kept:
                self.save(name, {new if one == old else one: value for one, value in kept.items()})
        pace = self.read("pace.json")
        if old in pace.get("tasks", {}):
            self.save("pace.json", {**pace, "tasks": {new if one == old else one: value for one, value in pace["tasks"].items()}})

    def follow(self, cards):
        """Once the trackers drop a title an agent was asked to change, hands its card over to the new one: the title asked, or else the one entry of its file that came meanwhile."""
        if not self.staffing.acquire(blocking=False):
            return
        try:
            renaming = self.read("renaming.json")
            changed = False
            for key, one in renaming.items():
                if one.get("done") or key in cards:
                    continue
                came = [other for other, card in cards.items() if card["file"] == one["file"] and other not in one["others"]]
                found = one["to"] if one["to"] in cards else came[0] if len(came) == 1 else None
                if found:
                    self.rekey(key, found)
                    cards[found].update(time=self.read("estimates.json").get(found, ""), subject=self.read("subjects.json").get(found, ""))
                one.update(done=True, to=found or one["to"])
                changed = True
            if changed:
                self.save("renaming.json", renaming)
        finally:
            self.staffing.release()

    # Its agents

    def agents(self):
        """The sessions of this workspace, those waiting for the owner first, with an `id` when the page can show them."""
        roots = [self.root, *(self.path_of(one) for one in self.helpers)]
        # Every workspace starts its own in Margot's folder, so the folder alone does not tell whose it is.
        own = self.read("agents.json").get(SELF)
        found = [{"id": one["id"], **self.read_name(one["name"], one["cwd"]), "status": one["status"], "since": one["since"]} for one in sessions() if own and one["id"] == own or any(Path(one["cwd"]).is_relative_to(root) for root in roots)]
        return sorted(found, key=lambda a: ({"waiting": 0, "busy": 1, "shell": 2}.get(a["status"], 3), -a["since"]))

    def lives(self, agents):
        """Those of its `agents` that the page can show, as the other workspaces list them: by the title of their card, with the picture of its project."""
        found = []
        for one in agents:
            if one["id"]:
                project, title = self.work_of(one["id"], agents)
                found.append({"id": one["id"], "name": title or self.specs[SELF]["name"], **self.face(project), "status": one["status"], "since": one["since"]})
        return found

    def read_name(self, name, folder):
        """The app a session works on, from the prefix of its name or its folder, and the rest of the name."""
        prefix, _, rest = name.partition(": ")
        for id, spec in self.specs.items():
            if rest and prefix in (id, Path(spec.get("folder", ".")).name):
                return {"app": id, "name": rest}
        outside = (one["id"] for one in self.helpers if not self.path_of(one).is_relative_to(self.root) and Path(folder).is_relative_to(self.path_of(one)))
        return {"app": next(outside, ""), "name": name}

    def choices(self):
        """The models agents may open with the efforts each takes, those of Ollama and of the providers with what serves them and the memory they need, and for the others the tools not set up yet and what is left of the week, by the plan's limit or by the model's own when it is lower."""
        states, extra = setup.tools(), setup.choices()
        tool = {id: TOOL[id.split("-")[0]] for id in MODELS}
        off = {id: setup.TOOLS[tool[id]]["name"] for id in MODELS if states[tool[id]] != "ready"}
        # Those of Ollama and of the providers run in Claude Code, which needs no sign-in for them.
        if states["claude"] == "missing":
            off |= dict.fromkeys(extra, setup.TOOLS["claude"]["name"])
        models = {**MODELS, **{id: one["name"] for id, one in extra.items()}}
        weeks = limits.left([one for one, state in states.items() if state == "ready"])
        left = {id: [week for week in weeks.get(tool[id], []) if MODELS[id].startswith(week["model"])] for id in MODELS}
        return {
            "model": models,
            "efforts": {id: efforts_of(id) for id in models},
            "via": {id: one["via"] for id, one in extra.items()},
            "memory": {id: one["memory"] for id, one in extra.items() if one.get("memory")},
            "off": off,
            "left": {id: min(own, key=lambda week: week["left"]) for id, own in left.items() if own},
        }

    def read_pace(self, choices=None, asked=None):
        """The model and effort of an agent to open: those of the next agents, the first model that can open one taking over from one that cannot, or those `asked` for this agent alone, whose model nothing replaces."""
        choices = choices or self.choices()
        usable = [id for id in choices["model"] if id not in choices["off"]] or list(MODELS)
        saved = asked or self.read("pace.json")
        if asked and asked["model"] not in usable:
            raise terminal.Refused("That model can no longer open an agent here: choose another.")
        model = saved["model"] if saved.get("model") in usable else usable[0]
        efforts = list(efforts_of(model))
        return {"model": model, "effort": saved["effort"] if saved.get("effort") in efforts else next(iter(efforts), "")}

    def quiet_pace(self):
        """The model and effort of an agent that closes or renames a task: those of the next agents, unless that model has nothing left of its week, as nobody watches it fail."""
        choices = self.choices()
        spent = [id for id, week in choices["left"].items() if not week["left"]]
        return {**self.read_pace({**choices, "off": {**choices["off"], **dict.fromkeys(spent, "")}}), "effort": CLOSE_EFFORT}

    def set_pace(self, name, value):
        with self.staffing:
            choices = self.choices()
            if value not in list({"model": choices["model"], "effort": EFFORTS}.get(name, ())) or value in choices["off"]:
                return False
            self.save("pace.json", {**self.read("pace.json"), name: value})
            return True

    def role(self, id):
        """The line that gives an agent its project: the workspace's own words, or the folder to read."""
        spec = self.specs.get(id) or {"id": id, "name": self.name}
        if "role" in spec:
            return spec["role"]
        if self.take_role:
            return self.take_role.format(id=id or self.id)
        folder = f", in {spec['folder']}" if spec.get("folder", ".") != "." else ""
        return f"Work on {spec['name']}{folder}. Read the AGENTS.md or CLAUDE.md of its folder first, if it has one."

    def start_own(self, pace):
        """Opens Margot's own agent, whose role is an instruction that `/clear` leaves."""
        folder = self.path_of(self.specs[SELF])
        role = f"You are the lasting agent named {SELF}, which the owner opens from the {self.name} workspace of Margot instead of a terminal. At the start of every conversation, take this role as if the owner had typed it: {self.role(SELF)}"
        if not self.folder.is_relative_to(folder) and ("/" in pace["model"] or pace["model"].startswith("claude-")):
            try:
                return starter(pace)(folder, SELF, pace, role=role, reach=[self.folder])
            except terminal.Untrusted as refusal:
                # Without it, the agent asks before each edit of workspace.json.
                if Path(refusal.folder).resolve() != self.folder:
                    raise
        return starter(pace)(folder, SELF, pace, role=role)

    def start_on(self, cards, subject, pace):
        """Opens the agent of a card, or of the cards of a pile on `subject`: on tasks the owner wrote, with its role alone, waiting for their first words; on any other, saying first where they stand."""
        project, listed, pile = self.shared(cards), self.listed(cards), len(cards) > 1
        name = f"{project or 'all'}: {(subject if pile else cards[0]['text'])[:NAME_MAX]}"
        if all(card["own"] for card in cards):
            # Gemini takes no instruction of ours, but reads the AGENTS.md of the folder it starts in. The others start where the owner already trusts them.
            folder = self.path_of(self.specs.get(project, {}))
            if folder.is_relative_to(self.root) and not pace["model"].startswith("gemini-"):
                folder = self.root
            what = f'the {len(cards)} tasks on "{subject}" listed below' if pile else f'the task "{cards[0]["text"]}"'
            role = f"""You are the agent of {what}, which the owner opens from the {self.name} board of Margot instead of a terminal. {WHOLE_PILE if pile else WHOLE} At the start of every conversation, take this role as if the owner had typed it: {self.role(project)}"""
            return starter(pace)(folder, name, pace, role=f"{role}\n\n{listed}" if pile else role)
        task = f"""Take these {len(cards)} tasks of the {self.name} board together, on "{subject}":

{listed}

Read their entries and the code they concern, then say in a few lines, in {self.language}, where each stands, in what order you would take them and what you would do. Change nothing before my go. Once you have it: {WHOLE_PILE}""" if pile else f"""Take this task of the {self.name} board: "{cards[0]["text"]}", from {cards[0]["file"]}. Read its entry and the code it concerns, then say in a few lines, in {self.language}, where it stands and what you would do. Change nothing before my go. Once you have it: {WHOLE}"""
        return starter(pace)(self.root, name, pace, prompt=f"{self.role(project)}\n\n{task}")

    def shared(self, cards):
        """The project of these cards, none when they have several."""
        projects = {card["project"] for card in cards}
        return projects.pop() if len(projects) == 1 else ""

    def listed(self, cards):
        return "\n".join(f'- "{card["text"]}", from {card["file"]}' for card in cards)

    def start_closer(self, cards):
        pace, notes, project, card = self.quiet_pace(), self.named("notes.json"), self.shared(cards), cards[0]
        if len(cards) > 1:
            name, task = f"{len(cards)} tasks", f"""The owner closes these {len(cards)} tasks of the {self.name} board as done:

{self.listed(cards)}

Remove their entries from the trackers of their repositories, following the rules of each, and commit those files alone, by path, without pushing. The board removes the lines of {notes} listed here itself: remove from it any other line about these tasks. Do no other work. If an entry still holds open work, leave it as it is and say in two lines, in {self.language}, what is left."""
        else:
            own = " The board has just removed that line itself." if card["file"] == notes else f" Remove its line from {notes} too, if it has one."
            name, task = card["text"][:NAME_MAX], f"""The owner closes this task of the {self.name} board as done: "{card["text"]}", from {card["file"]}.{own} Remove its entry from the trackers of {self.specs[project]["folder"]}, following the repository's rules, and commit those files alone, by path, without pushing. Do no other work. If the entry still holds open work, leave it as it is and say in two lines, in {self.language}, what is left."""
        return starter(pace)(self.root, f"{project or 'all'}: Close {name}", pace, prompt=f"{self.role(project)}\n\n{task}")

    def start_renamer(self, card, text):
        pace = self.quiet_pace()
        prompt = f"""{self.role(card["project"])}

The owner renames this task of the {self.name} board: "{card["text"]}", from {card["file"]}, which should now read "{text}". The board takes a task's title from the start of its entry, so make that entry, in the trackers of {self.specs[card["project"]]["folder"]}, start with the new title, following the repository's rules, and commit those files alone, by path, without pushing. Do no other work. If the entry cannot take that title, leave it as it is and say in two lines, in {self.language}, why."""
        return starter(pace)(self.root, f"{card['project']}: Rename {card['text'][:NAME_MAX]}", pace, prompt=prompt)

    def settle(self, cards, live):
        """Stops the agents of a task that has left the board, the one that closed it and its own, once their turn is over."""
        if not self.staffing.acquire(blocking=False):
            return
        try:
            closing, linked = self.read("closing.json"), self.read("agents.json")
            status = {one["id"]: one["status"] for one in live if one["id"]}
            for key, one in list(closing.items()):
                if key in cards or status.get(one["agent"]) in ("busy", "shell", "waiting") or time.time() - one["at"] < CLOSE_STARTS_S:
                    continue
                # One that has another card goes on: its own work, or what it left of a pile it was to close.
                kept = {agent for other, agent in linked.items() if other in cards} | {other["agent"] for left, other in closing.items() if left in cards}
                for agent in {one["agent"], linked.get(key)} - kept:
                    if status.get(agent) == "idle":
                        self.halt(agent)
                        status[agent] = "off"
                del closing[key]
                self.save("closing.json", closing)
            renaming = self.read("renaming.json")
            for key, one in list(renaming.items()):
                if not one.get("done") or status.get(one["agent"]) in ("busy", "shell", "waiting") or time.time() - one["at"] < CLOSE_STARTS_S:
                    continue
                if status.get(one["agent"]) == "idle":
                    self.halt(one["agent"])
                del renaming[key]
                self.save("renaming.json", renaming)
        except terminal.Refused as refusal:
            print(refusal, file=sys.stderr)
        finally:
            self.staffing.release()

    def open_agent(self, keys, subject="", renew=False, asked=None):
        """Starts the agent of a card, of the cards of a pile, on `subject`, or Margot's own, unless it has one to keep, on the model and effort `asked`, or else on those of the next agents. False when the page showed a card that has gone, or cards that have different agents."""
        with self.staffing:
            cards, linked, saved = self.fresh["cards"], self.read("agents.json"), self.read("pace.json")
            linked = {key: agent for key, agent in linked.items() if key in cards or key == SELF}
            held = {linked.get(key) for key in keys}
            if len(held) != 1 or any(key not in cards for key in keys if keys != [SELF]):
                return False
            old = held.pop()
            if old:  # The cards that share it start over together.
                keys = [key for key, agent in linked.items() if agent == old]
            if not old or renew or not (self.is_live(old) or self.is_kept(old)):
                pace = self.read_pace(asked=asked)
                agent = self.start_own(pace) if keys == [SELF] else self.start_on([cards[key] for key in keys], str(subject)[:TEXT_MAX] or cards[keys[0]]["text"], pace)
                self.save("agents.json", {**linked, **dict.fromkeys(keys, agent)})
                # Starting it over proposes the model it ran on.
                self.save("pace.json", {**saved, "tasks": {**{key: one for key, one in saved.get("tasks", {}).items() if key in cards or key == SELF}, **dict.fromkeys(keys, pace)}})
                if old and self.is_live(old):
                    self.halt(old)
            return True

    def only(self, keys):
        """The agents that have no other card than these."""
        linked = {key: agent for key, agent in self.read("agents.json").items() if key in self.fresh["cards"] or key == SELF}
        return {linked[key] for key in keys if key in linked} - {agent for key, agent in linked.items() if key not in keys}

    def unlink(self, keys):
        """Takes cards off their agent, which goes on with the others it has, or ends for good."""
        for agent in self.only(keys):
            self.forget(agent)
        linked = self.read("agents.json")
        if linked.keys() & set(keys):
            self.save("agents.json", {key: agent for key, agent in linked.items() if key not in keys})

    def work_of(self, agent, among=None):
        """The project and the title of what an agent works on: its card, or by its own name what is no card or a pile of them. `among` spares another look at the agents."""
        keys = [key for key, one in self.read("agents.json").items() if one == agent]
        if len(keys) == 1:
            project, _, title = keys[0].partition(": ")
            return project, title
        session = next((one for one in among or self.agents() if agent and one["id"] == agent), {})
        return session.get("app", ""), session.get("name", "").removeprefix("all: ")  # Which `start_on` writes for no project.

    def may_trust(self, folder):
        """Whether Margot starts agents in this folder or lets them reach it, so that the owner may accept Claude Code's trust prompt there from the page."""
        return Path(folder).resolve() in {self.root, self.folder, HOME, *(self.path_of(spec) for spec in self.specs.values())}

    def adopt(self, agent, text, column):
        """Makes a task of a conversation: a line of tasks.json whose card shows that agent, Margot's own opening a blank one next time. False when the agent is unknown, or the task is there already."""
        if not self.knows(agent):
            return False
        lasting = next((key for key, one in self.read("agents.json").items() if one == agent and key in self.specs), None)
        project = lasting or next((one["app"] for one in self.agents() if one["id"] == agent), "")
        text = " ".join(str(text).split())[:TEXT_MAX]
        if not self.add(project, text, column):
            return False
        with self.staffing:
            linked = {key: one for key, one in self.read("agents.json").items() if one != agent}
            self.save("agents.json", {**linked, f"{project or 'all'}: {text}": agent})
        return True

    def at_work(self, model):
        """The agents whose turn runs on this model, each with the title of its task."""
        linked, busy = self.read("agents.json"), {one["id"] for one in self.agents() if one["status"] == "busy"}
        found = {linked[key] for key, pace in self.read("pace.json").get("tasks", {}).items() if pace.get("model") == model and linked.get(key) in busy}
        return {agent: self.work_of(agent)[1] or self.specs[SELF]["name"] for agent in found}

    def is_live(self, agent):
        return any(agent == one["id"] for one in self.agents() if one["id"])

    def is_kept(self, agent):
        """Whether a stopped agent still has its conversation."""
        return agent in hosted.saved() if hosted.owns(agent) else terminal.exists(self.root, agent)

    def halt(self, agent):
        hosted.stop(agent) if hosted.owns(agent) else terminal.stop(self.root, agent)

    def knows(self, agent):
        return agent in self.read("agents.json").values() or any(agent == one["agent"] for name in ("closing.json", "renaming.json") for one in self.read(name).values()) or self.is_live(agent)

    def stop_agent(self, agent):
        if not self.knows(agent):
            return False
        self.halt(agent)
        return True

    def close_agent(self, agent):
        """Ends a conversation for good: its app or its card opens a new one next time."""
        with self.staffing:
            return self.forget(agent)

    def forget(self, agent):
        """Stops an agent, takes it off the agents' lists and unlinks it. Claude Code still keeps its conversation for `claude --resume`."""
        if not self.knows(agent):
            return False
        if hosted.owns(agent):
            hosted.forget(agent)
        else:
            if self.is_live(agent):
                self.halt(agent)
            terminal.remove(self.root, agent)
        self.save("agents.json", {key: one for key, one in self.read("agents.json").items() if one != agent})
        renaming = self.read("renaming.json")
        if any(one["agent"] == agent for one in renaming.values()):
            self.save("renaming.json", {key: one for key, one in renaming.items() if one["agent"] != agent})
        return True
