"""Keeps the index open on this computer: starts the page's own server when it is not running, starts it again after an update, and stops
it when the owner has an index elsewhere or switched it off."""
import json
import os
import re
import secrets
import socket
import subprocess
import sys
import threading
import time
import urllib.request

from systemizer.services.notices import IndexServerService as server
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.upkeep import AgentRunService as agents
from systemizer.services.upkeep import ReleaseService as release
from systemizer.services.upkeep import UpkeepStateService as state
from systemizer.services.upkeep.AgentRunService import Failed
from systemizer.services.upkeep.DefaultSystemService import running

SLUG = "index-page"
OFF = "off"
# How many ports to try past the usual one, and how long the first page may take to be drawn.
PORTS, START_SECONDS, ASK_SECONDS = 20, 120, 5
# The server ends itself once its place in this computer's record has been gone for this many looks, one a minute.
LOOK_SECONDS, GONE_AFTER = 60, 5
HOST = re.compile(r"[a-z0-9-]+(\.[a-z0-9-]+)*(:\d{1,5})?")
TOLD = "SYSTEMIZER_PAGE"


def chosen(page, also):
    """The owner's choices as `install` was given them, once they hold up."""
    if page is not None and page not in ("on", OFF) and not (page.isdecimal() and 0 < int(page) < 65536):
        sys.exit("--page is on, off or the number of a port.")
    if also is not None and also != OFF and not HOST.fullmatch(also.lower()):
        sys.exit("--also-at is the one name another device opens the page at, such as my-computer.example.ts.net, or off.")
    return {**({"page": None if page == "on" else page} if page is not None else {}),
            **({"also": None if also == OFF else also.lower()} if also is not None else {})}


def wanted():
    """Whether this computer keeps the page open: it runs the defaults, and the owner has no index anywhere else."""
    here = state.here()
    return bool(here and here.get("page") != OFF and not store.index() and running())


def held():
    return (state.here() or {}).get("shown") or {}


def address():
    """Where the owner opens the page, or None when it is not kept open."""
    return f"http://{server.HERE}:{held()['port']}" if held().get("token") else None


def asked(word, method="GET"):
    """What the page's own server answers, or None when it is not there. Only the one this computer started knows the token."""
    if not address():
        return None
    call = urllib.request.Request(f"{address()}/{word}", method=method, data=b"" if method == "POST" else None, headers={server.TOKEN: held()["token"]})
    try:
        # The owner's proxy has no part in a call to this computer.
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(call, timeout=ASK_SECONDS) as answer:
            return json.loads(answer.read())
    except (OSError, ValueError):
        return None


def free(port):
    with socket.socket() as one:
        one.settimeout(ASK_SECONDS)
        # A program that listens on every address of the computer would not stop the bind below on every system.
        if not one.connect_ex((server.HERE, port)):
            return False
    with socket.socket() as one:
        if os.name != "nt":
            # As the server itself binds, or a port it left a moment ago would count as taken.
            one.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            one.bind((server.HERE, port))
        except OSError:
            return False
    return True


def port():
    """The port to use: the owner's own, the one the page had before, or the first free one."""
    own = (state.here() or {}).get("page")
    if own:
        return int(own) if free(int(own)) else None
    usual = range(server.PORT, server.PORT + PORTS)
    return next((one for one in dict.fromkeys([held().get("port", server.PORT), *usual]) if free(one)), None)


def as_now():
    return {"version": release.version(), "also": (state.here() or {}).get("also")}


def log_file():
    return state.folder() / f"{state.key()}-page.txt"


def start():
    at = port()
    if at is None:
        raise Failed("the port you chose for the index is taken by another program; name another with `systemizer install --page <port>`"
                     if (state.here() or {}).get("page") else "no port is free for the index; name one with `systemizer install --page <port>`")
    token = secrets.token_urlsafe(24)
    state.change(shown={"port": at, "token": token})
    # The owner is there when they open the page, unlike on the upkeep's own runs.
    env = {name: value for name, value in agents.environment(PYTHONPATH=agents.search_path()).items() if name not in agents.ALONE}
    apart = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    with open(log_file(), "w", encoding="utf-8") as log:
        begun = subprocess.Popen([sys.executable, "-m", "systemizer", "serve", str(at), "--at", str(register.home())], cwd=state.folder(), text=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log, env={**env, TOLD: json.dumps({"token": token, **as_now()})}, **apart)
    limit = threading.Timer(START_SECONDS, begun.kill)
    limit.start()
    try:
        # The server says its address once it is open, or ends without a word there.
        if begun.stdout.readline() and asked("alive"):
            return
    finally:
        limit.cancel()
        begun.stdout.close()
    begun.kill()
    state.change(shown={"port": at})
    said = " ".join(log_file().read_text(encoding="utf-8").split())[-300:]
    raise Failed(f"the index could not be opened: {said or 'it did not answer'}")


def stop():
    """Stops the page this computer keeps open. The port is remembered, so the owner's bookmark holds."""
    if not address():
        return
    asked("stop", "POST")
    state.change(shown={"port": held()["port"]})


def keep(again=False):
    """Brings the page in line with what the owner chose. `again` starts one that runs already anew."""
    if not wanted():
        stop()
        return
    if asked("alive") == as_now() and not again:
        return
    stop()
    start()


def still_wanted(token):
    """Whether this server is still the one this computer keeps."""
    try:
        return held().get("token") == token and (register.home() / register.NAME).is_file()
    except (SystemExit, OSError):
        return False


def end_when_gone(ends, token):
    """Ends a server nobody would ever stop, once its record or its systems folder is gone."""
    missed = 0
    while missed < GONE_AFTER:
        time.sleep(LOOK_SECONDS)
        missed = 0 if still_wanted(token) else missed + 1
    ends()


def serve(at=None):
    """Shows the page until it is stopped. With no port named, one that is open already is the answer."""
    told = json.loads(os.environ.pop(TOLD, "null"))
    if told:
        token = told.pop("token")
        server.serve(at, token, told, lambda ends: threading.Thread(target=end_when_gone, args=(ends, token), daemon=True).start())
    elif at is None and asked("alive"):
        print(f"index: {address()} is open already, and stays open")
    else:
        server.serve(at or server.PORT)
