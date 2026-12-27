"""Finds the signs of overlap and waste in a register: facts that mean the same in every setup. A hint is where to look, never
a verdict: an agent reads the real files and answers it (HintAnswerService.py)."""
import collections
import hashlib
import itertools
import json
import math
import os
import re
import statistics

import systemizer.services.registers.SystemRegistryService as register
from systemizer.services.charts import SystemNetworkService as network
from systemizer.services.registers.DefaultListService import switched_on as defaults
from systemizer.services.registers.SystemLinkService import QUIET, owned_files

# How alike the words of two goals with their stocks must be, of two boxes, and of two lessons in one file, from 0 to 1.
GOALS_ALIKE, BOXES_ALIKE, LESSONS_ALIKE = 0.22, 0.6, 0.22
# The fewest telling words two goals or two boxes must share, so two short lines never match on one word.
SHARED_WORDS = 4
# Two systems run on the same files when they name at least this many together, and this share of what the smaller one names.
SAME_FILES, SAME_SHARE = 2, 0.5
# A file this many systems name is one they all stand on, such as a scheduler, and says nothing about any two of them.
COMMON = 3
# A chart is far bigger than the rest past this many times the middle one, and never below the least.
FAR_BIGGER, LEAST_BIG = 1.75, 14
# An answer holds until a chart has grown by about this many boxes more.
SIZE_STEP = 5
# The lines in a row two files must share to count as one copied from the other, and the letters a line needs to be counted.
COPIED_LINES, LINE_LETTERS = 12, 4
# Data repeats itself by nature, and a file past this size is not one somebody wrote.
DATA, MOST_BYTES = (".json", ".jsonl", ".csv", ".tsv", ".svg", ".lock", ".map", ".snap", ".xml", ".plist"), 200000
# How the id of a hint about lessons that repeat each other starts.
REPEATS = "lessons:"
# What a file of lessons is called, and each lesson in it: a line that starts with a dash and all under it, up to the next one or a heading.
LESSONS = ("lessons.txt", "lessons.md")
LESSON = re.compile(r"^[-*] +(.*(?:\n(?![-*] |#).*)*)", re.M)
# The words of a lesson a hint shows.
LESSON_START = 60
# A `files` line that names no path.
IN_WORDS = "other:"
WORD = re.compile(r"[a-z0-9]+")
PLAIN = frozenset("a about after all an and any are as at back be been before between but by can do each every for from go has have in into is it its "
                  "job keep keeps kept less make makes more most never new no none not of off on once one only or other out over own run runs so "
                  "still system than that the them then there these they thing things this those through time to too tries try two until up want "
                  "wants was what when where which while who whose will with without yet".split())


def hint(kind, systems, says, facts, detail=""):
    """One hint. Its id says what it is about and stays the same; `seen` changes with the facts it rests on, which reopens it."""
    name = ":".join(filter(None, [kind, "+".join(sorted(systems)), detail]))
    return {"id": name, "seen": hashlib.sha256(json.dumps(facts, sort_keys=True).encode()).hexdigest()[:12],
            "systems": sorted(systems), "says": says}


def telling(text):
    """The words of a text that say what it is about, without the ones every text has and without a plural's ending."""
    return {re.sub(r"(?<=[a-z]{3})(es|s)$", "", word) for word in WORD.findall(text.lower()) if word not in PLAIN and len(word) > 2}


def weights(texts):
    """How telling each word is: a word most of the texts use says little."""
    count = collections.Counter(word for text in texts for word in text)
    return {word: math.log((len(texts) + 1) / (held + 0.5)) for word, held in count.items()}


def alike(a, b, weight):
    """How alike two sets of words are, from 0 to 1, the rare ones counting most."""
    square = lambda words: sum(weight[word] ** 2 for word in sorted(words))
    whole = math.sqrt(square(a) * square(b))
    return round(square(a & b) / whole, 4) if whole else 0


def paired(found, limit):
    """Every pair of keys whose words are alike past the limit."""
    weight = weights(list(found.values()))
    return [(one, two) for one, two in itertools.combinations(sorted(found), 2)
            if len(found[one] & found[two]) >= SHARED_WORDS and alike(found[one], found[two], weight) >= limit]


def same_goal(systems):
    """Two systems whose goals and stocks are worded much alike."""
    said = {s["slug"]: telling(f'{s["goal"]} {s["stock"]}') for s in systems}
    return [hint("goal", pair, f"{pair[0]} and {pair[1]} describe much the same goal and stock", sorted(said[pair[0]] & said[pair[1]]))
            for pair in paired(said, GOALS_ALIKE)]


def same_step(systems):
    """Boxes that say they do the same thing, in two systems or twice in one. A box that stands for another system is a link,
    not a copy, and a missing loop does nothing yet."""
    boxes = {(s["slug"], node[0]): node[1] for s in systems for node in s["now"]["nodes"]
             if (node[4] if len(node) > 4 else "part") not in ("stock", "miss") and not (len(node) > 5 and node[5])}
    between, within = collections.defaultdict(list), collections.defaultdict(list)
    for one, two in paired({key: telling(text) for key, text in boxes.items()}, BOXES_ALIKE):
        (within if one[0] == two[0] else between)[tuple(sorted({one[0], two[0]}))].append((one, two))
    heading = lambda key: f'"{boxes[key].partition(chr(10))[0]}"'
    return [hint("step", pair, f'{" and ".join(pair)} {"both do" if len(pair) > 1 else "does twice"} what reads as one step: '
                 + "; ".join(f"{heading(a)} and {heading(b)}" for a, b in twins), sorted(twins))
            for found in (between, within) for pair, twins in sorted(found.items())]


def same_files(systems):
    """Two systems that name mostly the same files."""
    count = collections.Counter(name for s in systems for name in set(s["files"]))
    named = {s["slug"]: {name for name in s["files"] if not name.startswith(IN_WORDS) and count[name] < COMMON} for s in systems}
    found = []
    for one, two in itertools.combinations(sorted(named), 2):
        both, least = sorted(named[one] & named[two]), min(len(named[one]), len(named[two]))
        if len(both) >= SAME_FILES and len(both) >= least * SAME_SHARE:
            found.append(hint("files", (one, two), f"{one} and {two} run on {len(both)} of the same files: {', '.join(both[:4])}", both))
    return found


def far_bigger(systems):
    """A chart with far more boxes than the rest."""
    # The small charts Systemizer comes with would make the owner's own look big.
    sizes = {s["slug"]: len(s["now"]["nodes"]) for s in systems if s["slug"] not in defaults()}
    if len(sizes) < 3:
        return []
    middle = statistics.median(sizes.values())
    most = max(LEAST_BIG, middle * FAR_BIGGER)
    return [hint("size", [s["slug"]], f'{s["slug"]} has {sizes[s["slug"]]} boxes, where the middle chart has {middle:g}',
                 sizes[s["slug"]] // SIZE_STEP) for s in systems if sizes.get(s["slug"], 0) > most]


def idle_loops(systems):
    """Feedback loops whose entry never says what they correct: no arrow leaves one, no flow meets it and it stands for no other system."""
    found = []
    for s in systems:
        busy = {end for e in s["now"]["edges"] for end in (e[:1] if len(e) > 3 and e[3] != "flow" else e[:2])}
        loops = [node for node in s["now"]["nodes"] if len(node) > 4 and node[4] == "check" and not node[5:] and node[0] not in busy]
        found += [hint("idle", [s["slug"]], f'{s["slug"]} has a feedback loop that corrects nothing its chart names: "{node[1].partition(chr(10))[0]}"',
                       node[0], node[0]) for node in loops]
    return found


def all_goals(systems):
    """The one hint no word count can give: whether two systems do one job in different words. It opens again when the set of systems changes."""
    # The ones Systemizer comes with were read side by side before they were shipped, so adding them opens nothing.
    names = sorted(s["slug"] for s in systems if s["slug"] not in defaults())
    return [hint("goals", [], f"{len(names)} systems have goals nobody has read side by side since the last one was added or removed", names)] * (len(names) > 1)


def lines_of(text):
    """The lines worth comparing, without their indents."""
    return [line for line in map(str.strip, text.splitlines()) if sum(c.isalnum() for c in line) >= LINE_LETTERS]


def copied(owners, read):
    """Files that share a run of lines, as {(file, file): how many lines}."""
    at, shared, numbers = collections.defaultdict(set), collections.defaultdict(set), {}
    for path in owners:
        if path.endswith(DATA):
            continue
        text = read(path)
        if len(text) > MOST_BYTES or "\0" in text:
            continue
        # A number for each line, so a run is quick to compare.
        lines = [numbers.setdefault(line, len(numbers)) for line in lines_of(text)]
        for start in range(len(lines) - COPIED_LINES + 1):
            run = tuple(lines[start:start + COPIED_LINES])
            # A run of one line over and over is a table or a rule, not work.
            if len(set(run)) > COPIED_LINES / 2:
                at[run].add((path, start))
    for places in at.values():
        for (one, a), (two, _) in itertools.combinations(sorted(places), 2):
            if one != two:
                shared[one, two].update(range(a, a + COPIED_LINES))
    return {pair: len(lines) for pair, lines in shared.items()}


def same_lines(systems, tracked, read):
    """Files of the systems' own that hold the same run of lines."""
    owners = collections.defaultdict(set)
    for slug, files in owned_files(systems, tracked).items():
        for path in files:
            owners[path].add(slug)
    groups = collections.defaultdict(list)
    for (one, two), many in copied(owners, read).items():
        groups[tuple(sorted(owners[one] | owners[two]))].append((one, two, many))
    return [hint("copy", held, f'{" and ".join(held)}: ' + "; ".join(f"{one} and {two} share {many} lines" for one, two, many in sorted(found)),
                 sorted((one, two, many.bit_length()) for one, two, many in found)) for held, found in sorted(groups.items())]


def same_lesson(tracked, read):
    """Files of lessons where two say much the same thing. The file is in the id and no system is, since a lesson serves every run that reads it."""
    found = []
    for path in tracked:
        if os.path.basename(path) not in LESSONS:
            continue
        told = [" ".join(text.split()) for text in LESSON.findall(read(path))]
        pairs = [(told[one], told[two]) for one, two in paired({at: telling(text) for at, text in enumerate(told)}, LESSONS_ALIKE)]
        if pairs:
            start = lambda text: f'"{text[:LESSON_START].rstrip()}{"..." * (len(text) > LESSON_START)}"'
            found.append(hint("lessons", [], f"{path} may say one thing twice: " + "; ".join(f"{start(a)} and {start(b)}" for a, b in pairs),
                              sorted(map(sorted, pairs)), path))
    return found


def hints(systems, tracked, read):
    """Every hint these systems give, in order of id."""
    lessons = same_lesson(tracked, read)
    tracked = [path for path in tracked if "/drawings/" not in path and os.path.basename(path) not in QUIET]
    found = (all_goals(systems) + same_goal(systems) + same_step(systems) + same_files(systems) + idle_loops(systems) + far_bigger(systems)
             + same_lines(systems, tracked, read) + lessons)
    shipped = lambda one: one["systems"] and set(one["systems"]) <= set(defaults())
    return sorted((one for one in found if not shipped(one)), key=lambda one: one["id"])
