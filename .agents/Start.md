# Start

Set Systemizer up for the owner, the person its systems work for, then keep the setup true.

## Set up

1. Install the command. It needs Python 3.11 or newer and nothing else:

   ```bash
   uv tool install git+https://github.com/bradley-t-t/systemizer
   ```

   Without `uv`, give `pipx install` the same address.
2. Give the agent the method. For Claude Code, run `systemizer install`, which writes the `/systems` skill and its short name `/system` into `~/.claude/skills/`. What only this owner needs goes in a `SETUP.md` beside `systems/SKILL.md`, which the skill reads first and no install touches. For an agent that reads skills from another folder, name it: `systemizer install <folder>`. For an agent with no skills, add a line to its instruction file: "Before building or changing anything that runs more than once, run `systemizer method` and follow it."
3. Run `systemizer init` from the top of the repository that holds the setup. It writes `systems/` with three worked examples.
4. Look at an example before drawing anything: `systemizer build`, then `systemizer png nightly-backup`. The picture needs Chrome, Chromium or Edge; the `.svg` files in `systems/drawings/` do not.
5. Run `systemizer method` and read all of it.
6. List what the owner runs more than once: scheduled jobs, timers, hooks, skills, workflows. Read the files of the one that matters most and write its entry in `systems/systems.json`, in the shape the examples have. Name its `project` in `categories`.
7. Delete the three examples. In `overview`, keep only links to systems the register still holds, or leave `overview` out.
8. Run `systemizer build` and `systemizer check` until every count but `untested` is 0.
9. Run the second reader on a schedule, in the repository that holds the register and never in the session that made the edits. With Claude Code: `claude -p "$(systemizer judge)"`.
10. Run the door on every pull request, with the full history checked out so it can see what changed:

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

11. Offer to connect the agent to the owner's Alerts and Approvals pages, as [Connector.md](Connector.md) says.

Every command reads `systems/` in the folder it runs in. Add `--at <folder>` for another one. Run `systemizer` alone to list them all.

## Keep some systems private

Keep secrets, names of people and names of clients out of a register that others can read. Put the systems nobody else should see in a folder outside the repository, and name it in `systems.json`:

```json
"private": "~/.config/systems"
```

That path is public, so give the folder a name that says nothing. Put a `systems.json` of the same shape there, with only what is private:

- a whole entry, for a system nobody else should know of;
- a category or project of its own, for those entries;
- a `slug` and the fields to add, for a public system whose chart should link to a private one.

It is laid over the public register: entries match by `slug`, earlier charts by `until`, boxes by their id and arrows by their two ends. Charts that show anything private are drawn into that folder's own `drawings/`. The page and `check` on the owner's computer show everything; `door` reads the public part alone, which has to pass without the folder.

To let a private entry's `files` name private files, end the private folder in the same path the systems folder has in the repository, such as `~/private/systems` for `systems`. The folder above it then stands for the repository, and files there count as the system's own.

## Publish the page

1. Run `systemizer page <file>` on a computer that has the private folder, if there is one. Give each run a path of its own when several sessions publish, because `stamp` records what the file holds when it runs.
2. Put that one file on any web host, or open it from disk. It holds every system the computer can see, the private ones too, so publish it only where the right people can read it. Its font and icons come from the web, and it works without them.
3. Run `systemizer stamp <file>` with the file you published, so an edit made in the meantime still counts. From then on `check` counts `unpublished` when the page has changed since.

To show the page with live alerts and approvals, choose where they are kept in [Connector.md](Connector.md) first.

## Update

```bash
uv tool upgrade systemizer
systemizer install
systemizer build
```

Commit the charts with the update, because a new version may draw them differently. To hold a setup at one version, install its [release](https://github.com/bradley-t-t/systemizer/releases), `git+https://github.com/bradley-t-t/systemizer@v<version>`, and use the same one in the pull request workflow.
