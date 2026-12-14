"""What a repository says of itself: its Git, its releases on GitHub and its trackers."""
import json
import re
import subprocess
import threading
import time
from datetime import datetime

PAUSED_DAYS = 14
REMOTE_EVERY_S = 150
NOTES = [".", ":(exclude)tasks", ":(exclude)docs", ":(exclude)*.md"]
LISTS = ("todo", "todo-backlog", "milestones")  # Trackers that hold many subjects: any other is one.
LATER = re.compile(r"parked|blocked|waiting|later|optional|proposal|deferral|\bheld\b|after the 20", re.I)
OWNER = re.compile(r"\([^)]*\bowner\b|owner's decisions", re.I)


def git(repo, *args):
    # Without optional locks, `status` never holds the index while another session commits.
    done = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True, timeout=20)
    return done.stdout.strip() if done.returncode == 0 else ""


def count(repo, *args):
    return int(git(repo, "rev-list", "--count", *args) or 0)


def is_note(path):
    return path.endswith(".md") or path.startswith(("tasks/", "docs/", ".claude/"))


def worktrees(repo):
    """(path, branch) of the main checkout and of each worktree beside it that holds a branch."""
    found, path = [], None
    for line in git(repo, "worktree", "list", "--porcelain").splitlines():
        if line.startswith("worktree "):
            path = line[9:]
        elif line.startswith("branch ") and path and path.startswith(str(repo.parent)):
            found.append((path, line.removeprefix("branch refs/heads/")))
    return found


_known, _known_lock = {}, threading.Lock()


def from_github(key, ask, every=REMOTE_EVERY_S):
    """The last answer to a question GitHub is slow to answer, asked again in the background. Only the first is waited for."""
    with _known_lock:
        at, value = _known.get(key, (0, None))
        if time.time() - at < every:
            return value
        _known[key] = (time.time(), value)

    def run():
        answer = ask()
        if answer is not None:
            with _known_lock:
                _known[key] = (time.time(), answer)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    if not at:
        thread.join(4)
        with _known_lock:
            value = _known[key][1]
    return value


def remote_is_ahead(repo, branch):
    """Whether GitHub holds a commit of `branch` this Mac never fetched."""

    def ask():
        sha = git(repo, "ls-remote", "origin", f"refs/heads/{branch}").split("\t")[0]
        return bool(sha) and subprocess.run(["git", "-C", str(repo), "cat-file", "-e", sha], capture_output=True).returncode != 0

    return bool(from_github(("ahead", repo.name, branch), ask))


def is_public(repo):
    """Whether anyone can read the repository on GitHub, None while GitHub has not said."""

    def ask():
        try:
            done = subprocess.run(["gh", "repo", "view", "--json", "visibility"], cwd=repo, capture_output=True, text=True, timeout=20)
            return json.loads(done.stdout)["visibility"] == "PUBLIC"
        except (OSError, ValueError, KeyError, subprocess.TimeoutExpired):
            return None

    return from_github(("public", repo.name), ask, every=3600)


def last_release(repo, workflow, ref):
    """`{number, sha, at}` of the last run of `workflow` that released `ref`, whose end is when the release went out."""

    def ask():
        command = ["gh", "run", "list", "--workflow", workflow, "--branch", ref, "--status", "success", "--limit", "1", "--json", "number,headSha,updatedAt"]
        try:
            done = subprocess.run(command, cwd=repo, capture_output=True, text=True, timeout=20)
            one = json.loads(done.stdout)[0]
        except (OSError, ValueError, IndexError, subprocess.TimeoutExpired):
            return None
        return {"number": one["number"], "sha": one["headSha"], "at": int(datetime.fromisoformat(one["updatedAt"]).timestamp())}

    return from_github(("release", repo.name, ref), ask) or {}


def version_at(repo, ref, file):
    found = re.search(r'(?:"version":|versionName =)\s*"([^"]+)"', git(repo, "show", f"{ref}:{file}"))
    return found.group(1) if found else ""


def plain(text):
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text).replace("`", "").replace("**", "").strip(" .:;")
    return text[:1].upper() + text[1:] if re.match(r"[a-z]+(?![\w.-])", text) else text  # A name such as project-docs keeps its case.


def backlog(repo):
    """The open work the trackers name, as `{state, text, file}`, `state` being `you` (the owner), `todo` or `later`."""
    found = []

    def add(text, file, state=None, cut=r" \("):
        state = state or ("later" if LATER.search(text) else "you" if OWNER.search(text) else "todo")
        text = plain(re.split(cut, text)[0])
        if all(one["text"] != text for one in found):
            found.append({"state": state, "text": text, "file": str(file.relative_to(repo))})

    for file in sorted([*repo.glob("tasks/todo*.md"), *repo.glob("docs/milestones.md")]):
        lines = file.read_text().splitlines()
        if not lines or file.name == "todo-prod-deploy.md":  # Checks that follow a release, not work.
            continue
        title, many = lines[0].removeprefix("# "), file.stem in LISTS
        boxes = any(line.startswith("- [ ] ") for line in lines)
        if not many:
            add(title, file, "later" if any(line.startswith("Parked") for line in lines[1:4]) else None)
        section = ""
        for line in lines[1:]:
            heading = re.match(r"#+ (.+)", line)
            item = re.match(r"(?:- (?:\[ \] )?|\d+\. )(.+)", line)
            if heading:
                section = heading[1]
                if many and not boxes and file.stem != "milestones" and not re.match(r"(Parked|Later)\b", section):
                    add(section, file)
            elif item and (owner := re.match(r"Owner(?: decisions)?: (.+)", item[1])):
                for part in owner[1].split(". ")[0].split("; "):
                    add(part if many or len(title) > 20 else f"{title}: {part}", file, "you")
            elif item and (section == "Open decisions" or section == "Owner decisions" and line.startswith("- [ ] ")):
                add(item[1], file, "you", r" \(|[:.;] ")
            elif item and many and re.match(r"(Parked|Later)\b", section):
                add(item[1], file, "later", r" \(|[:.;,] ")
            elif line.startswith("- [ ] ") and many:
                bold = re.match(r"\*\*.+?\*\*(?: \([^)]*)?", item[1])
                add(bold[0], file) if bold else add(item[1], file, "later" if "parked" in line else "todo", r" \(|[:.;] ")
    return found


def project(spec, repo, store):
    """Where the work of a project stands, from a file not committed to what its users have. `store` says what Git can't: what an app store holds."""
    base, prose = spec["base"], spec.get("prose", False)
    live = spec.get("live") or (git(repo, "describe", "--tags", "--abbrev=0", f"--match={spec['live_tag']}", base) if "live_tag" in spec else "")
    paths = [] if prose else ["--", *NOTES]

    places = []
    for path, branch in worktrees(repo):
        files = [line[3:] for line in git(path, "status", "--porcelain").splitlines()]
        code = [f for f in files if not f.startswith(".claude/")] if prose else [f for f in files if not is_note(f)]
        if files:
            places.append({"branch": branch, "files": len(code), "notes": len(files) - len(code)})

    branches = []
    for line in git(repo, "for-each-ref", "--format=%(refname:short)%09%(committerdate:unix)%09%(contents:subject)", "refs/heads").splitlines():
        name, at, subject = line.split("\t", 2)
        if name in ("main", "dev"):
            continue
        commits = count(repo, "--cherry-pick", "--right-only", f"{base}...{name}")
        if commits and (not live or count(repo, f"{live}..{name}")):
            pushed = git(repo, "rev-parse", "-q", "--verify", f"origin/{name}") == git(repo, "rev-parse", name)
            paused = time.time() - int(at) > PAUSED_DAYS * 86400
            branches.append({"name": name, "commits": commits, "at": int(at), "subject": subject, "pushed": pushed, "paused": paused})
    active = [b["name"] for b in branches if not b["paused"]]

    merged = {"commits": 0, "subjects": []}
    if live:
        merged["commits"] = count(repo, f"{live}..{base}", *paths)
        merged["subjects"] = git(repo, "log", "--format=%s", "-6", f"{live}..{base}", *paths).splitlines()

    staging = None
    if "staging" in spec and (release := last_release(repo, spec["deploy"], base)):
        sha = release["sha"]
        staging = {"site": spec["staging"], "version": version_at(repo, sha, spec["version"]), "at": release["at"], "behind": count(repo, f"{sha}..{base}", *paths)}

    if store:
        online = {"version": store.get("version", ""), "text": store.get("text", ""), "at": None, "published": bool(store.get("published"))}
    else:
        online = {"version": "", "text": "", "at": None, "published": bool(live)}
        if "version" in spec:
            online["version"] = version_at(repo, live or base, spec["version"])
        if live:
            release = last_release(repo, spec["deploy"], live.removeprefix("origin/")) if "deploy" in spec else {}
            online["at"] = release.get("at") or int(git(repo, "log", "-1", "--format=%ct", live) or 0)
            if "live_tag" in spec:
                online["version"] = live.rsplit("-v", 1)[-1]
            elif "run_version" in spec:  # An image tagged with the number of the run that built it.
                online["version"] = spec["run_version"].format(number=release["number"]) if release else "version unknown"

    return {
        "id": spec["id"],
        "writing": {"files": sum(p["files"] for p in places), "places": places},
        "waiting": {"commits": count(repo, *active, "--not", base) if active else 0, "branches": branches},
        "merged": merged,
        "staging": staging,
        "unpushed": count(repo, f"origin/{base}..{base}"),
        "behind": remote_is_ahead(repo, base),
        "public": is_public(repo),
        "online": online,
        "backlog": backlog(repo),
    }
