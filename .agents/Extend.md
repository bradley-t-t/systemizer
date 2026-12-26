# Extend

Add what only one setup needs in its own systems folder, never in the engine. An update to Systemizer leaves all of it in place.

## Shape the page

Put files in `systems/page/`:

| File | Where it goes |
| --- | --- |
| `Head.html` | in the head |
| `Tabs.html` | after the last tab in the bar |
| `Needs.html` | first among the cards at the top of the home page |
| `Beside.html` | beside those cards |
| `Views.html` | as further views, each a `<section class="view" id="view-name" data-view="name">` |
| `Dialogs.html` | after the views |
| `Styles.css`, `Widths.css` | after the page's styles, and after its rules for narrow screens |
| `Scripts.js` | after the page's scripts, inside the same block |

- To give the page an icon of its own, add `icon.svg` or `icon.png`, square and up to 256 KB. It is the picture of the browser tab and of the [installed app](Publish.md#install-the-page-as-an-app), used as drawn: neither rounds its corners. Without one it is the Systemizer logo, which gets a tile in the page's own color as the icon of the installed app.
- To replace one of the engine's own parts, such as `PageTheme.css` for the colors and the font, give a file its name. The parts are in `systemizer/constants/pages/parts/`.
- To split a large file, name the pieces in it, one to a line: `/*PART Clock.js*/`.
- Name every file somewhere. One that nothing names stops the build, so none is left behind unused.

## Add counts

Put `ExtensionService.py` in the systems folder. Each function in it is optional:

```python
def counts(systems, at_door):
    """One line for each system with no owner's file."""
    return {"unowned": [s["slug"] for s in systems if not s["files"]]}
```

The count joins the first line of `check`, and of `door` when `at_door` is true. Take the other functions it may define, which change how `files` paths are tested and which links count as missing, from the top of `systemizer/services/registers/SystemExtensionService.py`. Read an `ExtensionService.py` before copying it: it runs as code on every `check` and `door`.

## Judge a result with a command

Give an entry a `look` in its `result` when a script can tell whether what the system left behind is right:

```json
"result": {
  "shows": "A backup from last night that opens and holds every table.",
  "read": "~/backups/, the newest file",
  "look": "test -n \"$(find ~/backups -name '*.gz' -mtime -2 -size +1k)\" || { echo 'No backup from the last two days holds anything.'; exit 1; }"
}
```

It runs every hour from the top of the repository on the computer that runs the upkeep. It ends with 0 for a right result, and with 1 and a line on standard output for a wrong one. Two wrong ones in a row open a problem. Any other end means that it could not tell, and after a day `check` says so. It may only read, and it has a minute. Read the `look` lines of a register before you use it as your own, because they run as code.

## Watch files on another computer

The proof of a chart is watched in every file this computer can read: in this repository, in the others `repositories` names, and at `~/` and `/`. For any other `files` line, such as one on a server, return its text from `ExtensionService.py`:

```python
def texts(names):
    """{name: the file's text, "" when it is gone, None when it could not be asked}"""
    return {name: over_ssh(name) for name in names if name.startswith("server:")}
```

It is asked for all of them in one call. Without it, a box that rests on such a file is compared again only when its whole chart is read. The text stays on this computer: `proof.json` holds fingerprints of the lines.

## Guard what judges the charts

A pull request that dates a chart as read may not also change the systems folder's own rules or a workflow, and `door` counts it as `overreach`. When other files say how charts are judged, name them in `ExtensionService.py`:

```python
def judged_by():
    return ["docs/chart-rules.md"]
```

## Add to a prompt

Put `judge.txt`, `recheck.txt`, `streamline.txt`, `use.txt`, `loops.txt`, `prove.txt`, `results.txt` or `result-repairs.txt` in the systems folder. The last two reach the agents that read and repair results. `systemizer judge`, `systemizer recheck`, `systemizer streamline`, `systemizer use`, `systemizer loops` and `systemizer prove` print it after their own steps, under "What this setup adds". Say there where the logs and tickets are, how a fault is reported, how the work lands and which jobs may never be touched. Leave out what the prompt already says: a copied rule stays behind when the engine's own improves.

## Cover several repositories

Name each repository in `systems.json`, with the folders a checkout of it may be in on any computer, and `"."` for the one that holds the systems folder:

```json
"repositories": {"setup": ["."], "website": ["~/code/website", "~/work/website"]}
```

A `files` line such as `website:jobs/report.py` is then looked for on that repository's main branch, in the first checkout found. A line this computer cannot look up, such as a file on another computer, is counted as `untested` and not as `stale`.

## Fix the labels of a box

Give a box that means the same thing on every chart its labels in `systems.json`:

```json
"labels": {"Lessons": ["Leaves lessons", "Is read first"]}
```

Every arrow into a box with that heading must then say "Leaves lessons", and the arrow back says "Is read first".
