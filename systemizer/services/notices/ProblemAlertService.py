"""The alert a default system keeps for one problem it watches: whether it waits, what the owner answered, and taking it back."""
import contextlib
import re

from systemizer.services.notices import NoticeService as notices
from systemizer.services.notices import NoticeStoreService as store
from systemizer.services.notices.NoticeStoreService import Refused

PAGE = "alerts"


def name_of(kind, key):
    """The id of the alert about one problem, always the same for the same problem."""
    return (f"{kind}-" + re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-"))[:store.ID_LIMIT].strip("-")


def waits(name):
    """Whether this alert is with the owner."""
    item = store.read(PAGE, name)
    return bool(item and not item.get("carried"))


def withdraw(name):
    """Takes the alert of a problem that is over off the page."""
    item = store.read(PAGE, name)
    if item and not item.get("carried"):
        with contextlib.suppress(Refused):
            notices.finish({"page": PAGE, "id": name, "asked": item.get("asked"), "answer": item.get("answer")})


def heard(name):
    """(the owner's answer, all they said in one line) for an alert nobody has acted on yet, or None. Call `withdraw` once it is acted on."""
    item = store.read(PAGE, name)
    if not item or item.get("carried") or not notices.answered(PAGE, item):
        return None
    answer = item["answer"]
    choice = next((c["does"] for c in item.get("choices") or [] if c["label"] == answer), "")
    return answer, " ".join(filter(None, [answer + ".", choice, item.get("words")]))
