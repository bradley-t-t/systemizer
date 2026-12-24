# How to Use It

To have an agent do the setup, give it [Start.md](Start.md). [HowItWorks.md](HowItWorks.md) explains what the parts are.

## Install

It needs Python 3.11 or newer.

```bash
uv tool install git+https://github.com/bradley-t-t/systemizer
```

`pipx install` takes the same address. Then run `systemizer install` to give your agent the method. It writes a skill for Claude Code; for another agent, name its skills folder: `systemizer install <folder>`.

## Start a register

From the top of the repository that holds your setup:

```bash
systemizer init
```

You now have `systems/` with three made-up systems. Draw them and look:

```bash
systemizer build
systemizer page index.html
```

Open `index.html` in a browser. The examples show the shape an entry takes, and you replace them with your own.

## Add your first system

With an agent, say what you want in your own words: "chart the nightly backup as a system" or "build a system that keeps the inbox empty". The skill has it read your files, design against the ten tests, write the entry and run the check.

By hand, add an entry to `systems` in `systems/systems.json`:

```json
{
  "slug": "photo-import",
  "name": "Photo Import",
  "project": "Files",
  "goal": "Make sure every photo taken ends up in the library.",
  "stock": "A loose photo is one on the camera or the phone that is not in the library. The system wants none.",
  "keep": "low",
  "files": ["scripts/import-photos.sh"],
  "checked": "2026-01-15",
  "now": {
    "nodes": [
      ["shoot", "New Photos\nPhotos are taken through the day.", 0, 0],
      ["stock", "Loose Photos\nThey are photos the library lacks.", 1, 0, "stock"],
      ["import", "Import Script\nIt copies each one into the library.", 2, 0],
      ["count", "Loose Photo Count\nIt counts photos with no copy.", 1, 1, "check"],
      ["miss", "Full Disk\nNothing notices when the disk is full.", 2, 1, "miss"]
    ],
    "edges": [
      ["shoot", "stock", "Adds photos"],
      ["stock", "import", "Is imported"],
      ["stock", "count", "Is checked", "info"],
      ["count", "stock", "Counts", "info"],
      ["miss", "import", "Never warned", "miss"]
    ]
  }
}
```

Set `checked` to today, the day you drew it. `project` has to be named in `categories` at the top of the file. A box is `[id, label, column, row, kind, link]`, where column and row only say the order, and an arrow is `[from, to, label, kind]`. `systemizer method` has every field and rule.

Then draw it and check it:

```bash
systemizer build
systemizer check
```

Fix what `check` lists until every count but `untested` is 0. Delete the three examples, and their links in `overview`, once you have a system of your own.

## Every day

| To | Run |
| --- | --- |
| List your systems and their goals | `systemizer list` |
| See one system's chart | `systemizer png <slug>` |
| Redraw after an edit | `systemizer build` |
| Find what is wrong | `systemizer check` |
| Write the page | `systemizer page index.html` |
| Open the page with its alerts and approvals | `systemizer serve` |

Every command reads `systems/` in the folder you are in. Add `--at <folder>` for another one. `systemizer` alone lists them all.

When what a system does changes, copy its `now` to the front of `prior` with an `until` date and a `why`, then edit `now`. The page then shows the two side by side and marks the system Updated.

## Keep it true

- **The door.** Run it on every pull request, with the full history checked out so it can see what changed:

  ```yaml
  - uses: actions/checkout@v4
    with:
      fetch-depth: 0
  - uses: actions/setup-python@v5
    with:
      python-version: "3.13"
  - run: pip install git+https://github.com/bradley-t-t/systemizer
  - run: systemizer door
  ```

- **The second reader.** Run an agent on a schedule with the prompt `systemizer judge` prints, never in the session that made the edits. With Claude Code: `claude -p "$(systemizer judge)"`.
- **Lessons.** `systems/lessons.txt` holds what runs taught, at most 20 lines. The agent reads it first.

## Keep some systems private

When others can read your repository, keep the systems they should not see in a folder outside it, and name that folder in `systems.json`:

```json
"private": "~/.config/systems"
```

Put a `systems.json` there with the same shape. It holds only what is private:

- a whole entry, for a system nobody else should know of;
- a category or project of its own, for those entries;
- a `slug` and the fields to add, for a public system whose chart should link to a private one.

Entries match by `slug`, earlier charts by `until`, boxes by their id and arrows by their two ends. Charts that show anything private are drawn into that folder's own `drawings/`. The folder's path is in the public file, so give it a name that says nothing. The public register has to pass the door without it.

A `files` path in a private entry can point at a private file too. When the private folder ends in the same path the systems folder has in the repository, such as `~/private/systems` for `systems`, the folder above it stands for the repository, and files there count as the system's own.

## Let agents ask you things

The index has an Alerts page for problems only you can settle, and an Approvals page for things an agent does only after your yes. Connect your agents once with `claude mcp add systemizer -- systemizer connector --at "$PWD/systems"`. Then ask an agent to put a notification card on the system that should reach you, and open the index with `systemizer serve`. [Connector.md](Connector.md) has the tools, the fields and how it works on a published page.

## Publish the page

`index.html` is one file. Put it on any web host, or open it from disk. It holds every system your computer can see, the private ones too, so publish it only where the right people can read it.

After publishing, run `systemizer stamp index.html`. Name the file you published, so an edit made in the meantime still counts. When several sessions publish, write the page to a path of its own each time, because `stamp` records what the file holds now. From then on `check` counts `unpublished` when the page has changed since. Run it on a computer that has your private folder, if you use one.

## Make it yours

Add views and styles to the page, counts of your own and fixed labels, all without changing Systemizer: [Extend.md](Extend.md).

## Update

```bash
uv tool upgrade systemizer
systemizer build
```

A new version may draw charts differently, so build and commit them together. To hold a setup at one version, install a commit instead: `git+https://github.com/bradley-t-t/systemizer@<commit>`. Use the same one in your pull request workflow.
