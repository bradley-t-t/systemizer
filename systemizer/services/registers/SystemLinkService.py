"""Finds the links the charts lack: systems whose files name or share each other's with no box that joins them."""
import collections
import os
import re

import systemizer.services.charts.SystemNetworkService as network
import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.registers.SystemExtensionService import added
from systemizer.services.registers.SystemPlaceService import own

# Files that talk about every system, so a name in them is not a connection.
QUIET = (register.NAME, "lessons.txt", "published.txt", "streamline.json", "proof.json")


def owned_files(systems, tracked):
    """slug -> the tracked files its entry names, by their own path or by a folder's."""
    path_of = added("own_path") or own
    return {s["slug"]: {f for name in filter(None, map(path_of, s["files"])) for f in tracked
                        if f == name or name.endswith("/") and f.startswith(name)} for s in systems}


def unlinked(systems, projects, overview=None):
    """Every link that is missing or leads nowhere, as one line each."""
    slugs = {s["slug"] for s in systems}
    joined = set(network.pairs(systems)) | {frozenset((s["slug"], other)) for s in systems for other, _ in s.get("apart", [])}
    found = [f'{a} has a box that points to {b}, which is {"itself" if a == b else "no system"}'
             for a, b, *_ in network.links(systems + ([dict(overview, now=overview)] if overview else [])) if a == b or b not in slugs]
    found += [f'{s["slug"]} has no project in any category' for s in systems if s.get("project") not in projects]
    tracked = [f for f in register.tracked() if "/drawings/" not in f and os.path.basename(f) not in QUIET]
    owners = collections.defaultdict(set)
    for slug, files in owned_files(systems, tracked).items():
        for f in files:
            owners[f].add(slug)
    # Only a file name no other file has can be told from a plain word.
    same = collections.Counter(os.path.basename(f) for f in tracked)
    names = {os.path.basename(f): held for f, held in owners.items() if same[os.path.basename(f)] == 1}
    for f, name in (added("other_names") or dict)().items():
        if f in owners:
            names[name] = owners[f]
    if added("unlinked"):
        found += added("unlinked")(systems, joined)
    for f, mine in owners.items():
        text = register.read(f)
        for name, theirs in names.items():
            apart = not mine & theirs and not any(frozenset((a, b)) in joined for a in mine for b in theirs)
            if apart and re.search(r"(?<![\w.-])" + re.escape(name) + r"(?![\w-])", text):
                found.append(f'{"/".join(sorted(mine))} names {name} of {"/".join(sorted(theirs))} in {f}')
    shared = collections.defaultdict(set, {f: set(held) for f, held in owners.items()})
    for s in systems:
        for name in s["files"]:
            shared[name].add(s["slug"])
    for f, group in shared.items():
        reached, queue = set(), [min(group)]
        while queue:
            one = queue.pop()
            reached.add(one)
            queue += [other for other in group - reached if frozenset((one, other)) in joined]
        found += [f"{slug} shares {f} with {min(group)}" for slug in sorted(group - reached)]
    return sorted(set(found))
