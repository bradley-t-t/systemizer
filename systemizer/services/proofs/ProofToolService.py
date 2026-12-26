"""The connector's tools for the proof of a chart: which lines show that a box or an arrow is true, and that a chart was read whole."""
from systemizer.services.notices.NoticeService import SYSTEM, limited, shape
from systemizer.services.notices.NoticeStoreService import Refused
from systemizer.services.proofs import ProofService as proofs
from systemizer.services.proofs.ProofSourceService import is_private, texts
from systemizer.services.registers import SystemRegistryService as register
from systemizer.services.registers.SystemChangeService import base_register, charts_and_dates

QUOTE_LIMIT, WHY_LIMIT = 1500, 300
# The most of one file's sentences a claim may rest on. Past it, a claim is on the whole file and any edit would wake it.
MOST_LINES = 8


def chart_of(values):
    slug = values["system"]
    system = proofs.charts().get(slug)
    if not system:
        raise Refused(f"No system is named {slug}. Call list_systems for the names.")
    return slug, system


def fingerprints(file, quote, text):
    """The fingerprints of the lines a quote is in, checked against the file when it can be read here."""
    if not isinstance(quote, str) or not quote.strip() or len(quote) > QUOTE_LIMIT:
        raise Refused(f"a quote from {file} is missing or over {QUOTE_LIMIT} characters")
    parts = [part for line in quote.splitlines() for part in proofs.telling(line)]
    if not parts:
        raise Refused(f"the quote \"{quote.strip()[:60]}\" is too short to know again; copy a line that says more")
    if text is None:
        return [proofs.mark(part) for part in parts]
    known, out = proofs.marks(text), []
    for part in parts:
        # A quote may be a part of a sentence. The whole sentence is what is watched.
        found = proofs.mark(part) if proofs.mark(part) in known else next((print_ for print_, (_, words) in known.items() if part in words), None)
        if found is None:
            raise Refused(f"{file} does not hold \"{part[:80]}\"; copy it word for word")
        out.append(found)
    if len(set(out)) > MOST_LINES:
        raise Refused(f"more than {MOST_LINES} lines of {file} are quoted; keep the ones that decide it")
    return list(dict.fromkeys(out))


def proven(claim, words, found):
    """One claim's record from what the agent sent."""
    if claim.get("unseen"):
        if claim.get("lines"):
            raise Refused("give lines or `unseen`, not both")
        return {"words": proofs.mark(words), "unseen": " ".join(str(claim["unseen"]).split())[:WHY_LIMIT]}
    if not claim.get("lines"):
        raise Refused("it has no lines; copy the ones that show it, or say in `unseen` why no file can")
    lines = {}
    for line in claim["lines"]:
        file = line.get("file")
        lines[file] = list(dict.fromkeys([*lines.get(file, []), *fingerprints(file, line.get("quote"), found.get(file))]))
    return {"words": proofs.mark(words), "lines": lines}


def keep(slug, records, public):
    """Writes each record where it may be seen. A box others can see that rests on a private file leaves only its words' fingerprint in the
    repository, so the door knows that it has proof."""
    hidden = {name for name, one in records.items() if name not in public or any(is_private(file) for file in one.get("lines", {}))}
    open_ = {name: one if name not in hidden else {"words": one["words"], "at": one["at"], "private": True} for name, one in records.items() if name in public}
    if open_:
        with proofs.writing(False) as data:
            data.setdefault(slug, {}).setdefault("claims", {}).update(open_)
    before = next((proofs.read(folder).get(slug, {}).get("claims", {}) for folder, own in proofs.folders() if own), {})
    if hidden or before.keys() & open_.keys():
        with proofs.writing(True) as data:
            claims = data.setdefault(slug, {}).setdefault("claims", {})
            for name in open_:
                claims.pop(name, None)
            claims.update({name: records[name] for name in hidden})


def record_proof(values):
    slug, system = chart_of(values)
    have, kept = proofs.claims(system), proofs.whole().get(slug, {"claims": {}})["claims"]
    given = values["claims"]
    if not isinstance(given, list) or not all(isinstance(one, dict) and all(isinstance(line, dict) and isinstance(line.get("file"), str) for line in one.get("lines") or []) for one in given):
        raise Refused("claims is a list of {claim, lines: [{file, quote}]} or {claim, unseen}")
    found = texts(sorted({line["file"] for one in given for line in one.get("lines") or []}))
    public = next((proofs.claims(one) for one in register.registry(private=False)["systems"] if one["slug"] == slug and "now" in one), {})
    done, refused = {}, {}
    for one in given:
        name = one.get("claim")
        if name not in have:
            refused[str(name)] = "it is no box or arrow of this chart that needs proof; an arrow is named from>to"
            continue
        try:
            record = proven(one, have[name], found)
        except Refused as why:
            refused[name] = str(why)
            continue
        old = kept.get(name)
        # Words that replaced others are the writer's own until another reader has compared them.
        fresh = old and (old["words"] != record["words"] or old.get("new") and proofs.lately(old.get("at")))
        done[name] = {**record, "at": proofs.stamp(), **({"new": True} if fresh else {})}
    keep(slug, done, {name for name, words in have.items() if public.get(name) == words})
    listed = [line.partition(" (")[0] for line in system["files"]]
    apart = sorted(file for file in {file for record in done.values() for file in record.get("lines", {})} if not any(file == line or line.endswith("/") and file.startswith(line) for line in listed))
    left = [name for name in have if name not in kept and name not in done]
    return {"recorded": len(done), **({"refused": refused} if refused else {}), **({"without_proof": left} if left else {}),
            **({"not_in_files": apart, "next": "Add each of these to the system's `files`: it rests on them."} if apart else {})}


def edited(slug):
    """Whether this branch changes what a chart says, so whoever is at work on it is no second reader."""
    now = charts_and_dates(register.registry(private=False)).get(slug)
    base, fault = base_register()
    return bool(now) and not fault and charts_and_dates(base).get(slug, (None, None))[0] != now[0]


def record_reading(values):
    slug, system = chart_of(values)
    held = proofs.whole().get(slug, {"read": {}, "claims": {}})
    have, last = proofs.claims(system), held["read"]
    found = {file: None if text is None else proofs.marks(text) for file, text in texts(sorted(proofs.lines_of({slug: held}))).items()}
    open_ = {name: why for name, words in have.items() for why in [proofs.fault(words, held["claims"].get(name), found)] if why and "reworded" not in why}
    if open_:
        raise Refused(f"These still have no proof that stands, so the chart is not right yet: {'; '.join(f'{name}, {why}' for name, why in open_.items())}. Call record_proof first.")
    if edited(slug) or any(one.get("new") and proofs.lately(one.get("at")) for one in held["claims"].values()):
        raise Refused(f"{slug} was edited in this change. Leave its reading, and its `checked` date, to a reader that did not make the edit.")
    same = last.get("shape") == proofs.shape(system)
    if same and proofs.lately(last.get("at")):
        return {"recorded": True, "times": last["times"], "note": "It was read a short while ago, so this counts as the same reading."}
    times = min(last.get("times", 0) + 1, proofs.READINGS) if same else 1
    private = slug != proofs.OVERVIEW and slug not in {one["slug"] for one in register.registry(private=False)["systems"] if "now" in one}
    with proofs.writing(private) as data:
        data.setdefault(slug, {})["read"] = {"shape": proofs.shape(system), "times": times, "at": proofs.stamp()}
    for own in (False, True):
        if any(is_own == own and any(one.get("new") for one in proofs.read(folder).get(slug, {}).get("claims", {}).values()) for folder, is_own in proofs.folders()):
            with proofs.writing(own) as data:
                for one in data[slug]["claims"].values():
                    one.pop("new", None)
    return {"recorded": True, "times": times, "next": "Set `checked` to today for this chart, and commit proof.json with the register."}


LINES = {"type": "array", "maxItems": 12, "description": "The lines that show it, each copied word for word.",
         "items": {"type": "object", "properties": {"file": {"type": "string", "description": "The file, named as `files` names one, such as scripts/backup.sh or website:jobs/report.py."},
                                                    "quote": {"type": "string", "description": "The line or lines, word for word."}}, "required": ["file", "quote"], "additionalProperties": False}}
# name: (what does it, what it is for, what it takes, whether it only reads)
TOOLS = {
    "record_proof": (record_proof, "Keep the lines that show each box and arrow is true, after comparing its words with them. A script watches those lines from then on, and "
                     "the box is read again when one changes. Never record proof for words the lines do not bear out: correct the words first.",
                     shape(("system", "claims"), system=SYSTEM, claims={"type": "array", "minItems": 1, "description": "One for each box or arrow.", "items": {
                         "type": "object", "properties": {"claim": {"type": "string", "description": "A box's id, or an arrow as from>to."}, "lines": LINES,
                                                          "unseen": limited(WHY_LIMIT, "Instead of lines, why no file can show it, such as a step only a person takes.")},
                         "required": ["claim"], "additionalProperties": False}}), False),
    "record_reading": (record_reading, "Say that you compared a whole chart with its files and found it right. Never for a chart you edited: another reader does that.",
                       shape(("system",), system=SYSTEM), False),
}
