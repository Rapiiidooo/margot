"""Whether a newer Margot is published. This one follows the branch it was cloned from, as long as it has no work of its own, and `margot update` brings it."""
import os
import subprocess
import threading
import time
from pathlib import Path

HOME = Path(__file__).resolve().parent
# What was last published, and what did not start here, apart from what the owner's own Git commands read and write.
LATEST, REFUSED = "refs/margot/latest", "refs/margot/refused"
EVERY_S = 1800
_looking, _seen = threading.Lock(), {"at": 0, "behind": 0, "refused": False}


def git(*asked):
    """What Git says in Margot's folder. Raises SubprocessError when it refuses."""
    return subprocess.run(["git", "-C", str(HOME), *asked], capture_output=True, text=True, check=True, timeout=60, stdin=subprocess.DEVNULL, env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_OPTIONAL_LOCKS": "0"}).stdout.strip()


def look():
    """How many changes a newer Margot holds, and whether it was tried here in vain, as last seen: asked again beside, every half hour while a page shows."""
    if time.time() - _seen["at"] > EVERY_S and _looking.acquire(blocking=False):
        threading.Thread(target=_look_again, daemon=True).start()
    return {"behind": _seen["behind"], "refused": _seen["refused"]}


def _look_again():
    found = {"behind": 0, "refused": False}
    try:
        remote, branch = git("for-each-ref", "--format=%(upstream:remotename) %(upstream:remoteref)", git("symbolic-ref", "HEAD")).split()
        git("fetch", "-q", "--no-tags", "--no-write-fetch-head", "--no-auto-maintenance", "--refmap=", remote, f"+{branch}:{LATEST}")
        own, behind = map(int, git("rev-list", "--left-right", "--count", f"HEAD...{LATEST}").split())
        if behind and not own and not git("status", "--porcelain", "--untracked-files=no"):
            found = {"behind": behind, "refused": git("for-each-ref", "--format=%(objectname)", REFUSED) == git("rev-parse", LATEST)}
    except (OSError, ValueError, subprocess.SubprocessError):
        pass  # Without Git, the network or a branch to follow, there is nothing to offer.
    finally:
        _seen.update(found, at=time.time())
        _looking.release()


def bring():
    """Runs `margot update` apart from this process, which it starts over."""
    return subprocess.run(["sh", "-c", '"$0" update > "$1" 2>&1 < /dev/null &', str(HOME / "margot"), str(HOME / "update.log")], start_new_session=True).returncode == 0
