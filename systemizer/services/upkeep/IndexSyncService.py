"""Keeps the published index in step with the systems: builds the page from what has landed, and when it is not the one last
published, publishes it where the owner chose. With no page published anywhere, it does nothing."""
import contextlib
import hashlib
import io
import json
import pathlib
import subprocess
import tarfile
import tempfile

from systemizer.services.hints.HintLogService import NAME as RECORD
from systemizer.services.pages.PagePieceService import INDEX, pieces
from systemizer.services.pages.SystemPageService import page_hash
from systemizer.services.pages.SystemPageService import published as published_file
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemPlaceService import TRUNKS
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep.AgentRunService import Failed

SLUG = "index-sync"
PROMPT = agents.PACKAGE / "constants" / "methods" / "publish.prompt.txt"
# What one session publishes at most, since it reads each file it publishes.
BATCH_SIZE, BATCH_FILES = 250_000, 200


def chosen():
    """Where the owner publishes the page, or None: their own command, or the artifact they last named to this computer. A register is
    a file others can propose edits to, so its `index` alone never sends the page anywhere."""
    here = state.here() or {}
    return here.get("publish") or here.get("index")


def adopt(page=None):
    """Takes the artifact the register names as the owner's choice of where to publish. `page` is the page they have just published."""
    index = register.registry().get("index")
    state.change(index=index)
    if page is not None:
        state.note(SLUG, page=page_hash(page), to=chosen(), seen=None, ok=True, fails=None, said="published by hand")
    return index


def published_before():
    """The page a stamp kept in the repository says was last published, or None."""
    return published_file().read_text(encoding="utf-8").strip() if published_file().is_file() else None


def landed():
    """(the commit whose systems the page shows, the systems folder in it), or (None, None) with no repository. That is the main branch
    when there is a remote: an edit still being made, or waiting in a pull request, is not published."""
    if register.git_out("rev-parse", "HEAD") is None:
        return None, None
    folder = register.home().relative_to(register.repo()).as_posix()
    for name in (*TRUNKS, "HEAD"):
        commit = (register.git_out("rev-parse", "--verify", f"{name}^{{commit}}") or "").strip()
        if commit and register.git_out("cat-file", "-e", f"{commit}:{folder}/{register.NAME}", at=register.repo()) is not None:
            return commit, folder
    raise Failed("the systems folder is in no commit yet")


@contextlib.contextmanager
def systems_folder(commit, folder):
    """The systems folder as a commit holds it, in a place of its own, or the folder itself when it is in no repository."""
    if commit is None:
        yield register.home()
        return
    done = subprocess.run(["git", "-C", str(register.repo()), "archive", commit, "--", folder], capture_output=True, timeout=agents.COMMAND_SECONDS)
    if done.returncode:
        raise Failed("the systems folder could not be read from the repository")
    with tempfile.TemporaryDirectory(prefix="systemizer-") as work:
        with tarfile.open(fileobj=io.BytesIO(done.stdout)) as held:
            held.extractall(work, filter="data")
        yield pathlib.Path(work) / folder


def facts(folder, target):
    """One value that changes when anything the page is made from does: the systems folder, the private one, Systemizer and the address."""
    data = json.loads((folder / register.NAME).read_text(encoding="utf-8"))
    private = register.private_home(data)
    if private and not (private / register.NAME).is_file():
        raise Failed("the private systems folder is not on this computer, so the page would lose those systems")
    files = [held / name for held in filter(None, (folder, private)) for name in (register.NAME, RECORD)] + sorted((folder / "page").glob("*"))
    files += sorted(path for path in agents.PACKAGE.rglob("*") if path.suffix in (".py", ".js", ".css", ".html", ".svg") and "__tests__" not in path.parts)
    seen = hashlib.sha256(target.encode())
    for path in filter(pathlib.Path.is_file, files):
        seen.update(hashlib.sha256(path.read_bytes()).digest())
    return seen.hexdigest(), data.get("index")


def sync(again=False):
    """Publishes the page when it has changed. Returns what it did, or None when there was nothing to do."""
    target = chosen()
    if not target:
        return None
    here, job = state.here(), state.job(SLUG)
    with systems_folder(*landed()) as folder:
        seen, index = facts(folder, target)
        if job.get("seen") == seen and job.get("ok") and not again:
            return None
        if not here.get("publish") and index != target:
            raise Failed(f"the register now names {index or 'no artifact'} as the index, not the one you chose; publish the page there once and run "
                         "`systemizer stamp <file>`, or run `systemizer install`, to use it")
        with tempfile.TemporaryDirectory(prefix="systemizer-") as work:
            page = pathlib.Path(work).resolve() / "index.html"
            done = agents.itself("page", str(page), at=folder)
            if done.returncode:
                raise Failed(f"the page could not be built: {agents.last_words(done)}")
            fresh = page_hash(page.read_text(encoding="utf-8"))
            if (fresh, target) == (job.get("page"), job.get("to")) and not again:
                state.note(SLUG, seen=seen)
                return None
            new = True
            if here.get("publish"):
                agents.command(target, page)
            else:
                with agents.workplace() as place:
                    new = to_artifact(pieces(page.read_text(encoding="utf-8")), place, target)
    state.note(SLUG, page=fresh, to=target, seen=seen)
    if not new:
        return f"{target} held this page already"
    return f"published the page to {'your own address' if here.get('publish') else target}"


def batches(files):
    """The names of the files to publish, a session's worth at a time. The page itself is in the last one, after all it loads."""
    out, size = [[]], 0
    for name, words in files.items():
        if out[-1] and (size + len(words) > BATCH_SIZE or len(out[-1]) == BATCH_FILES):
            out.append([])
            size = 0
        out[-1].append(name)
        size += len(words)
    return out


def to_artifact(files, folder, target):
    """Publishes the files the artifact does not hold yet and takes away the ones the page no longer loads. What went out is kept after
    each session, so a run that is cut short goes on where it stopped. Returns whether anything new went out."""
    job = state.job(SLUG)
    held = set(job.get("files") or ()) if job.get("held") == target else set()
    for name, words in files.items():
        (folder / name).parent.mkdir(parents=True, exist_ok=True)
        (folder / name).write_text(words, encoding="utf-8")
    turns = batches({name: words for name, words in files.items() if name == INDEX or name not in held})
    new = False
    for names in turns:
        last = names is turns[-1]
        gone, kept = sorted(held - set(files)) if last else [], sorted(held & set(files)) if last else []
        receipt = agents.to_artifact(PROMPT.read_text(encoding="utf-8"), folder, {
            "INDEX": target, "FILES": json.dumps(names), "REMOVE": json.dumps(gone), "KEPT": json.dumps(kept)})
        if receipt.get("missing"):
            state.note(SLUG, held=target, files=sorted(held - set(receipt["missing"])))
            raise Failed("the artifact had lost files this computer published to it; the next run puts them back")
        confirm(receipt)
        new = new or not receipt.get("same")
        held = held - set(gone) | set(names) - {INDEX}
        state.note(SLUG, held=target, files=sorted(held))
    return new


def confirm(receipt):
    """Refuses a receipt that does not show a new version of the owner's artifact."""
    if receipt.get("error"):
        raise Failed(f"the page was not published: {str(receipt['error'])[:200]}")
    version, before = receipt.get("version"), receipt.get("before")
    if not version or (version == before and not receipt.get("same")):
        raise Failed("the artifact still has the version it had, so the page was not published")
