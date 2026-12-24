"""What a repository says of itself: its Git, its releases and its CI on GitHub, and its trackers."""
import json
import re
import statistics
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from fnmatch import fnmatch

PAUSED_DAYS = 14
REMOTE_EVERY_S = 150
RUNS_EVERY_S, RUNS_READ, TIMED_BY = 10, 30, 5
JOBS_EVERY_S, RUNNERS_EVERY_S, WORKFLOWS_EVERY_S, REFUSED_S = 10, 30, 3600, 3600
JOBS_TIMED_BY, FINISHED = 3, 15
NEVER = 10**9  # The jobs of a run that is over no longer change.
UNDER_WAY = ("queued", "in_progress", "waiting", "pending", "requested")
FAILED = ("failure", "timed_out", "startup_failure")
NOTES = [".", ":(exclude)tasks", ":(exclude)docs", ":(exclude)*.md"]
LISTS = ("todo", "todo-backlog", "milestones")  # Trackers that hold many subjects: any other is one.
LATER = re.compile(r"parked|blocked|waiting|later|optional|proposal|deferral|\bheld\b|\bafter (?:the )?20\d\d", re.I)
OWNER = re.compile(r"\([^)]*\bowner\b|owner's decisions", re.I)


def git(repo, *args):
    # Without optional locks, `status` never holds the index while another session commits.
    done = subprocess.run(["git", "--no-optional-locks", "-C", str(repo), *args], capture_output=True, text=True, timeout=20)
    return done.stdout.strip() if done.returncode == 0 else ""


def ref(name):
    """A branch, a tag or a commit, as an argument of Git's: one that starts with a dash would be an option, which may write a file."""
    return "" if name.startswith("-") else name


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


def from_github(key, ask, every=REMOTE_EVERY_S, wait=4):
    """The last answer to a question GitHub is slow to answer, asked again in the background. Only the first is waited for, `wait` seconds at most."""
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
    if not at and wait:
        thread.join(wait)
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


def stamp(text):
    return int(datetime.fromisoformat(text).timestamp())


_tags, _refused = {}, {}


def tagged(repo, path, pick, every, final=False, wait=4):
    """What `pick` keeps of a GitHub API answer, asked again in the background with the tag of the last one, which GitHub does not count when nothing changed. {} when GitHub refuses, for an hour."""
    key = (repo.name, path)
    if time.time() - _refused.get(key, 0) < REFUSED_S:
        return {}

    def ask():
        known, found = _tags.get(key, ("", None))
        command = ["gh", "api", "-i", path, *(["-H", f"If-None-Match: {known}"] if known else [])]
        try:
            done = subprocess.run(command, cwd=repo, capture_output=True, text=True, timeout=20)
        except (OSError, subprocess.TimeoutExpired):
            return None
        head, _, body = done.stdout.replace("\r\n", "\n").partition("\n\n")
        status = "".join(head.split(" ", 2)[1:2])
        if status == "304":
            return found
        if status in ("403", "404") and "rate limit" not in body.lower():
            _refused[key] = time.time()
            return {}
        try:
            found = json.loads(body) if status == "200" else None
        except ValueError:
            return None
        if not isinstance(found, dict):
            return None
        found = pick(found)
        tag = re.search(r"(?im)^etag: *(.+)$", head)
        _tags[key] = (tag[1].strip() if tag else "", found)
        return found

    return from_github(("tagged", *key, final), ask, every, wait)


def workflow_runs(repo):
    """The last runs of the repository's workflows, without those GitHub starts for features of its own."""
    path = f"repos/{{owner}}/{{repo}}/actions/runs?per_page={RUNS_READ}"
    return tagged(repo, path, lambda body: [one for one in body.get("workflow_runs", []) if one.get("event") != "dynamic"], RUNS_EVERY_S) or []


def workflow_names(repo, wait=4):
    """Each workflow's name by its id: a run's own `name` is its run-name when the workflow sets one."""
    return tagged(repo, "repos/{owner}/{repo}/actions/workflows?per_page=100", lambda body: {one["id"]: one["name"] for one in body.get("workflows", [])}, WORKFLOWS_EVERY_S, wait=wait) or {}


def since(run):
    """When a run's latest attempt began, queued or not."""
    return stamp(run.get("run_started_at") or run["created_at"])


def title(run):
    """What a run is about: its commit's or its pull request's title, unless its run-name took that place."""
    text = run.get("display_title") or ""
    if text == run.get("name") and run.get("event") == "push":
        text = ((run.get("head_commit") or {}).get("message") or "").split("\n")[0]
    return text


def took(found):
    """How long the last successes of each workflow took, by workflow and branch, and by workflow alone."""
    spans = {}
    for one in found:
        if one.get("conclusion") == "success" and one.get("run_started_at"):
            for key in ((one["workflow_id"], one["head_branch"]), one["workflow_id"]):
                spans.setdefault(key, []).append(stamp(one["updated_at"]) - stamp(one["run_started_at"]))
    return spans


def usual(spans, run):
    """The median time of the last successes of a run's workflow, on its own branch when it has some."""
    found = spans.get((run["workflow_id"], run["head_branch"])) or spans.get(run["workflow_id"])
    return int(statistics.median(found[:TIMED_BY])) if found else None


def under_way(found, stop_of, names):
    """The runs not over yet, as Releases shows them under the stop each works for."""
    spans = took(found)
    return [{
        "name": names.get(one["workflow_id"]) or one.get("name") or "Workflow",
        "branch": one.get("head_branch") or "",
        "title": title(one),
        "status": one["status"],
        "stop": stop_of(one.get("head_branch") or ""),
        "since": since(one),
        "usual": usual(spans, one),
        "url": one["html_url"],
    } for one in found if one.get("status") in UNDER_WAY]


def job(one):
    """A job as the CI view draws it, with the step it runs, or the step that failed."""
    steps = one.get("steps") or []
    step = next((s for s in steps if s.get("status") == "in_progress"), None) or next((s for s in steps if s.get("conclusion") == "failure"), None)
    started = one["status"] in ("in_progress", "completed") and one.get("started_at")
    labels = one.get("labels") or []
    return {
        "name": one.get("name") or "Job",
        "status": one["status"],
        "conclusion": one.get("conclusion"),
        "queued": stamp(one["created_at"]),
        "started": stamp(started) if started else None,
        "ended": stamp(one["completed_at"]) if one.get("completed_at") else None,
        "runner": one.get("runner_name") or "",
        "labels": labels,
        "hosted": "self-hosted" not in [label.lower() for label in labels],
        "step": re.sub(r"^Run ", "", step["name"]) if step else "",
        "url": one.get("html_url") or "",
    }


def run_jobs(repo, run):
    """The jobs of a run's latest attempt, asked again while the run goes on and once when it is over. GitHub lists a job once it is queued."""
    final = run["status"] == "completed"
    path = f"repos/{{owner}}/{{repo}}/actions/runs/{run['id']}/attempts/{run.get('run_attempt') or 1}/jobs?per_page=100"
    return tagged(repo, path, lambda body: [job(one) for one in body.get("jobs", [])], NEVER if final else JOBS_EVERY_S, final) or []


def wins_of(found, run):
    """The last successes of a run's workflow, on its own branch when it has some."""
    wins = [one for one in found if one["workflow_id"] == run["workflow_id"] and one.get("conclusion") == "success"]
    return ([one for one in wins if one["head_branch"] == run["head_branch"]] or wins)[:JOBS_TIMED_BY]


def job_times(wins, jobs_of):
    """The median time of each job of these successes, by its name, in the order the last one ran them."""
    spans = {}
    for one in wins:
        for each in sorted(jobs_of.get(one["id"], []), key=lambda j: j["started"] or 0):
            if each["conclusion"] == "success" and each["started"] and each["ended"]:
                spans.setdefault(each["name"], []).append(each["ended"] - each["started"])
    return {name: int(statistics.median(times)) for name, times in spans.items()}


def runner(one):
    return {"name": one["name"], "os": one.get("os") or "", "online": one.get("status") == "online", "busy": bool(one.get("busy")), "labels": [label["name"] for label in one.get("labels") or []]}


def runners(repo):
    """The repository's self-hosted runners, none when GitHub does not show them, as it does only to an admin."""
    return tagged(repo, "repos/{owner}/{repo}/actions/runners?per_page=100", lambda body: [runner(one) for one in body.get("runners", [])], RUNNERS_EVERY_S) or []


def listed(spec, one, names):
    """A run as the page names it, without its jobs."""
    return {
        "project": spec["id"],
        "id": one["id"],
        "workflow": names.get(one["workflow_id"]) or one.get("name") or "Workflow",
        "branch": one.get("head_branch") or "",
        "event": one.get("event") or "",
        "title": title(one),
        "status": one["status"],
        "conclusion": one.get("conclusion"),
        "number": one.get("run_number"),
        "attempt": one.get("run_attempt") or 1,
        "since": since(one),
        "ended": stamp(one["updated_at"]) if one["status"] == "completed" else None,
        "url": one["html_url"],
    }


def recent(spec, repo):
    """The runs of a repository that `ci` gives, without their jobs, from what GitHub said last."""
    found, names = workflow_runs(repo), workflow_names(repo, wait=0)
    over = [one for one in found if one.get("status") == "completed"][:FINISHED]
    return [listed(spec, one, names) for one in found if one.get("status") in UNDER_WAY] + [listed(spec, one, names) for one in over]


def ci(spec, repo):
    """The CI of a repository on GitHub: its runs under way with their jobs, its last runs over, the jobs of those that failed, and its self-hosted runners."""
    found = workflow_runs(repo)
    if not found:
        return {"runs": [], "runners": []}
    going = [one for one in found if one.get("status") in UNDER_WAY]
    over = [one for one in found if one.get("status") == "completed"][:FINISHED]
    wins = {one["id"]: wins_of(found, one) for one in going}
    shown = [*going, *(one for one in over if one.get("conclusion") in FAILED)]
    asked = {one["id"]: one for one in [*shown, *(win for some in wins.values() for win in some)]}
    with ThreadPoolExecutor(8) as pool:
        hosts, names = pool.submit(runners, repo), pool.submit(workflow_names, repo)
        jobs_of = dict(zip(asked, pool.map(lambda one: run_jobs(repo, one), asked.values())))
    spans, names, shown = took(found), names.result(), {one["id"] for one in shown}
    runs = []
    for one in going + over:
        run = {**listed(spec, one, names), "usual": usual(spans, one)}
        if one["id"] in shown:
            times = job_times(wins.get(one["id"], []), jobs_of)
            run["jobs"] = [{**each, "usual": times.get(each["name"])} for each in jobs_of[one["id"]]]
            have = {each["name"] for each in run["jobs"]}
            run["next"] = [{"name": name, "usual": spent} for name, spent in times.items() if name not in have] if not run["ended"] else []
        runs.append(run)
    return {"runs": runs, "runners": [{**host, "project": spec["id"]} for host in hosts.result()]}


def version_at(repo, ref, file):
    found = re.search(r'(?:"version":|versionName =)\s*"([^"]+)"', git(repo, "show", f"{ref}:{file}"))
    return found.group(1) if found else ""


def bare(text):
    """A line of Markdown without its marks."""
    return re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", re.sub(r"^\s*(?:#+ |- (?:\[[ x]\] )?|\d+\. )", "", text)).replace("`", "").replace("**", "").strip()


def plain(text):
    text = bare(text).strip(" .:;")
    return text[:1].upper() + text[1:] if re.match(r"[a-z]+(?![\w.-])", text) else text  # A name such as my-app keeps its case.


def entry(lines, at, end=r"#|- |\d+\. "):
    """The lines of an entry, down to the next one."""
    return lines[at : next((k for k in range(at + 1, len(lines)) if re.match(end, lines[k])), len(lines))]


def backlog(repo, whole=False):
    """The open work the trackers name, as `{state, text, file}`, `state` being `you` (the owner), `todo` or `later`, with what each entry `says` when `whole`."""
    found = []

    def add(text, file, state=None, cut=r" \(", says=()):
        state = state or ("later" if LATER.search(text) else "you" if OWNER.search(text) else "todo")
        text = plain(re.split(cut, text)[0])
        if all(one["text"] != text for one in found):
            found.append({"state": state, "text": text, "file": str(file.relative_to(repo)), **({"says": "\n".join(filter(None, map(bare, says)))} if whole else {})})

    for file in sorted([*repo.glob("tasks/todo*.md"), *repo.glob("docs/milestones.md")]):
        lines = file.read_text().splitlines()
        if not lines or file.name == "todo-prod-deploy.md":  # Checks that follow a release, not work.
            continue
        title, many = lines[0].removeprefix("# "), file.stem in LISTS
        boxes = any(line.startswith("- [ ] ") for line in lines)
        if not many:
            add(title, file, "later" if any(line.startswith("Parked") for line in lines[1:4]) else None, says=lines[1:])
        section = ""
        for at, line in enumerate(lines[1:], 1):
            heading = re.match(r"#+ (.+)", line)
            item = re.match(r"(?:- (?:\[ \] )?|\d+\. )(.+)", line)
            if heading:
                section = heading[1]
                if many and not boxes and file.stem != "milestones" and not re.match(r"(Parked|Later)\b", section):
                    add(section, file, says=entry(lines, at, "#"))
            elif item and (owner := re.match(r"Owner(?: decisions)?: (.+)", item[1])):
                for part in owner[1].split(". ")[0].split("; "):
                    add(part if many or len(title) > 20 else f"{title}: {part}", file, "you", says=entry(lines, at))
            elif item and (section == "Open decisions" or section == "Owner decisions" and line.startswith("- [ ] ")):
                add(item[1], file, "you", r" \(|[:.;] ", entry(lines, at))
            elif item and many and re.match(r"(Parked|Later)\b", section):
                add(item[1], file, "later", r" \(|[:.;,] ", entry(lines, at))
            elif line.startswith("- [ ] ") and many:
                bold = re.match(r"\*\*.+?\*\*(?: \([^)]*)?", item[1])
                add(bold[0], file, says=entry(lines, at)) if bold else add(item[1], file, "later" if "parked" in line else "todo", r" \(|[:.;] ", entry(lines, at))
    return found


def project(spec, repo, store):
    """Where the work of a project stands, from a file not committed to what its users have. `store` says what Git can't: what an app store holds."""
    base, prose = ref(spec["base"]), spec.get("prose", False)
    live = ref(spec.get("live") or (git(repo, "describe", "--tags", "--abbrev=0", f"--match={spec['live_tag']}", base) if "live_tag" in spec else ""))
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
        if name in ("main", "dev") or not ref(name):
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

    def stop_of(branch):
        """The stop a run works for, counted from In progress: Live for what users have, Staging or To release for the shared branch, To merge for any other."""
        if live and branch == live.removeprefix("origin/") or "live_tag" in spec and fnmatch(branch, spec["live_tag"]):
            return 5
        return (3 if "staging" in spec else 4) if branch == base else 2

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
        "runs": under_way(workflow_runs(repo), stop_of, workflow_names(repo, wait=0)),
        "backlog": backlog(repo),
    }
