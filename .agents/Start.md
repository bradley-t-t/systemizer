# Start

Set Systemizer up for the owner, the person its systems work for, then keep the setup true.

## Set up

1. Install the command. It needs Python 3.11 or newer and nothing else:

   ```bash
   uv tool install git+https://github.com/bradley-t-t/systemizer
   ```

   Without `uv`, give `pipx install` the same address.
2. Run `systemizer init` from the top of the repository that holds the setup. It writes `systems/` with the [default systems](#default-systems), which are also the examples to learn from.
3. Give the agent the method. For Claude Code, run `systemizer install` in the same place. It writes the `/systems` skill and its short name `/system` into `~/.claude/skills/`, adds one hook to `~/.claude/settings.json` ([Keep systems simple](#keep-systems-simple-on-their-own)) and starts the default systems. Tell the owner about the hook and the timer. What only this owner needs goes in a `SETUP.md` beside `systems/SKILL.md`, which the skill reads first and no install touches. For an agent that reads skills from another folder, name it: `systemizer install <folder>`. For an agent with no skills, add a line to its instruction file: "Before building or changing anything that runs more than once, run `systemizer method` and follow it."
4. Look at a default system before drawing anything: `systemizer build`, then `systemizer png index-sync`. The picture needs Chrome, Chromium or Edge; the `.svg` files in `systems/drawings/` do not.
5. Run `systemizer method` and read all of it.
6. List what the owner runs more than once: scheduled jobs, timers, hooks, skills, workflows. Read the files of the one that matters most and write its entry in `systems/systems.json`, in the shape the default systems have. Name its `project` in `categories`, and leave the default systems in place. When the owner wants one gone, take its link out of `overview` too.
7. Run `systemizer build` and `systemizer check` until every count but `untested` is 0. For `unanswered`, read the files behind each hint and answer it with `systemizer connector answer_hint`, as the method's Streamline section says.
8. Commit, then tell the owner what the [default systems](#default-systems) do, that seven of them use their AI plan, that two read their Claude Code chats on this computer, that `loop-builder` writes new code in the repository, and how to switch any of them off. When the owner already runs `systemizer judge` or `systemizer streamline` on a schedule of their own, switch that default off or remove the schedule, so nothing runs twice. What the second reader needs to know about this setup goes in `judge.txt` ([Extend.md](Extend.md#add-to-a-prompt)).
9. Run the door on every pull request, with the full history checked out so it can see what changed:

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

10. Offer to connect the agent to the owner's Alerts and Approvals pages, as [Connector.md](Connector.md) says.

Every command reads `systems/` in the folder it runs in. Add `--at <folder>` for another one. Run `systemizer` alone to list them all.

## Default systems

`systemizer init` starts a new `systems.json` with these, each with its chart, under the project Upkeep. `systemizer install` starts them, and adds them to a register that does not have them. They are entries like any other, so the owner can read, edit or remove them. A second install or an update adds only a default that is new, and never changes an entry or brings back one that was removed.

| System | What it does | When | Costs AI usage |
| --- | --- | --- | --- |
| `index-sync` | Publishes the index page again after a change to the systems has landed on the main branch | Looks every 10 minutes | Only to publish to a Claude artifact, for [what changed](#publish-the-page) |
| `chart-review` | Has a second reader compare every chart with the real files. In between, a script looks for a box whose proof changed, and only that box is read again | Every chart once every 3 days. The script looks every 12 hours, and an agent starts only when it finds something | Yes |
| `streamlining` | Has an agent settle signs of overlap and waste | Once a day, when something waits | Yes |
| `use-check` | Has an agent compare when each system should have run with what it left behind. It fixes what let work go around a system, and puts a "Not in Use" note on the index for one nothing needs. It removes nothing, and being rarely called is no fault. | Once a day, up to 10 systems, when one is due for a look. A finding stands for up to 60 days | Yes |
| `routine-failure-door` | Reads the schedule this computer keeps and finds each of the owner's jobs that failed, never started or leaves no word of how it ended. An agent repairs it, and it closes only when the schedule shows a clean run. After three repairs that did not hold, the owner gets an alert | Looks every 10 minutes | Only for a repair |
| `result-check` | Has an agent look at what each system left behind, and not only whether it ran. A second agent repairs a wrong result, and it closes only when a later look finds it right. After three repairs that did not hold, the owner gets an alert | Once a day, up to 10 systems, when one was last read over 3 days ago. A [command](Extend.md#judge-a-result-with-a-command) in the entry is run every hour | Yes, apart from a command |
| `owner-corrections` | Has an agent read what the owner typed in their Claude Code chats, and change the system behind each criticism so it is not needed twice | Once a day, when there are new messages | Yes |
| `skill-lessons` | Has an agent look at what came of each run of the owner's skills. It writes what a run showed in `lessons.md` beside the skill, and makes a rule in the skill of a lesson seen on two days | Once a day, when a run is over a day old | Yes |
| `loop-builder` | Has an agent build the feedback loops the charts say are missing, worst first. A second agent rules on each one, and a loop counts as working only once a real run has shown it | Each of the two once a day, when a loop waits for it | Yes |

One timer on the computer starts them all: `systemizer upkeep`, through launchd on a Mac, cron on Linux or Task Scheduler on Windows. It ends at once when nothing is due. The computer has to be on. **A second timer watches the first.** Every hour a short script that needs neither Python nor Systemizer looks at when the upkeep last ran. After two hours of silence it starts the timer again. When that does not help, it shows the owner a notification on the computer, once a day at most, and on Linux it also prints one for cron to mail. It does the same when alerts cannot reach the owner's index. `install` sets it and `--without all` takes it away with the timer. It cannot see a computer that is off. **New versions:** once a day the upkeep reads the names of the releases on GitHub. When a newer one is out, `check` counts `behind` and the session hook tells the agent, which offers the owner the update. An update that needs `systemizer install` again is counted the same way. Nothing updates itself.

**Switch them** by name, or `all`:

```bash
systemizer install --without chart-review,owner-corrections
systemizer install --with chart-review
systemizer install --hours chart-review=12
```

`--hours` sets the pace of one that uses an agent, in hours between two runs, and `chart-review=usual` goes back to the table. For `chart-review` it is the time between two looks at the proof, and every chart is read whole no more often than every 3 days. While an agent works, `index-sync` still looks every 10 minutes.

**One computer runs them.** The first one to install does, and `defaults` in `systems.json` records it by a made-up id. `systemizer install --here` moves them to the computer it is run on, once that change has landed. In a git worktree `install` adds the entries and sets no timer, so run it again in the repository's own folder after the change has landed.

**The agent** is Claude Code in auto mode when it is on this computer. For any other, name a command that reads a prompt on standard input: `systemizer install --agent '<command>'`. Claude Code has to be signed in, and the owner has to have opened it once in the repository and trusted it. An agent never starts while the repository has uncommitted work or is on another branch than main. Its last report is in `~/.local/share/systemizer/`.

**Jobs it watches.** `routine-failure-door` reads launchd on a Mac, cron and systemd on Linux and Task Scheduler on Windows. It watches a job that runs a script or program of the owner's, or that an entry's `files` name, and leaves those that programs set up for themselves. `systemizer routines` lists them with how each last ended. Cron keeps no record of that, so the first repair adds an ending to each crontab line, after the command, which runs as before: `0 2 * * * /home/me/backup.sh ; systemizer ran backup $?`. This sees only the computer it runs on, and no job kept by a web service. A repair never sends, pays or deletes to try a job out. **Results it looks at:** `result-check` opens what a system made: the file, the page, the rows. It changes nothing and starts nothing. What it saw stays in `~/.local/share/systemizer/`, outside every repository. Systemizer's own systems are left out, since `check` counts them, and so is one whose job is failing, until that is repaired. An agent learns from the files what a right result looks like. Say it in the entry's [`result`](../systemizer/constants/methods/method.txt) when that is not enough.

**Chats it reads.** `owner-corrections` and `skill-lessons` read `~/.claude/projects` on this computer: what the owner typed over the last 7 days, and the skills that ran over the last 14. They go to the owner's own agent and nowhere else. The rulings, with the words of a criticism that led to a change, stay in `~/.local/share/systemizer/`, outside every repository. Other agents keep their chats elsewhere, so with them these two find nothing to do. Only skills in `~/.claude/skills` and in the repository's `.claude/skills` are changed, never a plugin's, and a copy is kept first.

**Loops it builds.** `chart-review` draws a loop a system lacks as a dashed box, and `loop-builder` takes the worst of them, at most two in a run. Each is a [change that can be put back](Connector.md#change-a-system-safely), and it lands the way the repository lands any other work. A loop that would contact anyone waits for a yes on the Approvals page. One that costs more than the harm it stops is turned down, and the second agent can overrule that. After three tries that did not work a loop rests for 30 days. `check` names it, and one that has waited 14 days with nothing done about it. To have the charts drawn and nothing built, use `systemizer install --without loop-builder`. A register that already has a system named `loop-builder` keeps its own, and the default stays off.

**When something fails,** it is tried again, and after three failures in a row only once a day. `systemizer check` then counts `upkeep` and says why, and the session hook tells the agent. The same count shows a timer that has stopped. `streamlining` and `use-check` also stop when three runs in a row leave the same work waiting. They rest until that work changes or a week is over, and `check` says so.

**A pinned setup** that starts Systemizer another way says how: `systemizer install --command 'uvx --from git+https://github.com/bradley-t-t/systemizer@v0.8.4 systemizer'`.

## Keep systems simple on their own

Systemizer looks for systems that do one job twice and for parts that do nothing, and the owner's own agent fixes them. The method's Streamline section holds the rules. This is what runs, and when:

| Part | What it does | Costs AI usage |
| --- | --- | --- |
| The hook | At the first Claude Code session of a day in this repository, tells the agent what waits, what is wrong with the upkeep and whether a newer version is out. It says nothing when nothing does, and skips sessions that a program starts. | Only when something waits |
| `systemizer hints` | Lists the signs of overlap and waste, and changes nothing | No |
| `systemizer streamline` | Prints the steps for an agent, with what waits | Only when an agent follows it |
| `systemizer door` | Fails a pull request that brings in a hint, or edits a system that has one, until it is answered | No |

The agent does not ask the owner. Each change is copied first, watched for 7 days, and put back when a result is gone. Copies are kept in `~/.local/share/systemizer/kept`, and nothing deletes them. `"kept"` in `systems.json` names another folder.

**Look first.** On a setup with systems already in it, run `systemizer hints` and read what it finds before the first change is made.

**It also runs on a schedule,** as the default system `streamlining`. While that is on, the hook leaves the hints to it. `SYSTEMIZER_ALONE`, which the timer sets, says that no owner is there: the run can then neither quote a yes nor take a gate off. A schedule of the owner's own sets it too:

```bash
export SYSTEMIZER_ALONE=1
prompt="$(systemizer streamline)" && claude -p "$prompt"
```

**Have the agent ask first** about a system that matters: the owner says that nobody changes the backup without a yes, and the agent puts an approval gate on it with `add_gate`. The chart then shows a lock. Only the owner's word takes it off.

**Turn it off.** `systemizer install --no-hook` takes the hook out, and it stays out through updates until `systemizer install --hook`. `"streamline": "off"` in `systems.json` turns off the hints and their part of the check for everyone who uses the register. The hook then still says when the upkeep is broken. Approval gates still hold.

Limits to tell the owner about: the hook works in Claude Code only, and only for the repository where `install` was run. With `streamlining` switched off, an agent that is never used does nothing. The script misses overlap that shows in no goal, step or file. A gate is a rule agents follow and a pull request check, not a lock on the files.

## Keep some systems private

Keep secrets, names of people and names of clients out of a register that others can read. Put the systems nobody else should see in a folder outside the repository, and name it in `systems.json`, as `"private": "~/.config/systems"`. That path is public, so give the folder a name that says nothing. Put a `systems.json` of the same shape there, with only what is private:

- a whole entry, for a system nobody else should know of;
- a category or project of its own, for those entries;
- a `slug` and the fields to add, for a public system whose chart should link to a private one.

It is laid over the public register: entries match by `slug`, earlier charts by `until`, boxes by their id and arrows by their two ends. Charts that show anything private are drawn into that folder's own `drawings/`. The page and `check` on the owner's computer show everything; `door` reads the public part alone, which has to pass without the folder.

To let a private entry's `files` name private files, end the private folder in the same path the systems folder has in the repository, such as `~/private/systems` for `systems`. The folder above it then stands for the repository, and files there count as the system's own.

## Publish the page

1. Run `systemizer page <file>` on a computer that has the private folder, if there is one. Give each run a path of its own when several sessions publish, because `stamp` records what the file holds when it runs.
2. Put that one file on any web host, or open it from disk. It holds every system the computer can see, the private ones too, so publish it only where the right people can read it. Its font and icons come from the web, and it works without them.
3. For a Claude artifact, put its link in `systems.json` as `index` and commit it.
4. Run `systemizer stamp <file>` with the file you published, on the computer that runs the [default systems](#default-systems).

From then on `index-sync` publishes the page there whenever a change lands. For any other web host, skip the steps above and give the command that puts the file there. It then publishes the first page too: `systemizer install --publish 'scp {page} me@example.com:/var/www/systems/index.html'`

Index sync publishes only where the owner chose on that computer. When somebody changes `index` in the repository, it stops and says so. It also stops when the private folder is missing, because the page would lose those systems. To a Claude artifact it publishes the page in pieces: a small `index.html`, and a file for each system, the lists, the styles and the script. A change then sends only the pieces it touched, which matters because Claude reads every file it publishes. The first time, and after an update that changes how charts are drawn, it sends all of them, a few at a time, and the page switches over with the last. With about 60 systems that is some 4 MB in under 20 short sessions; a change to one system is about 200 KB in one. Sonnet does this work, from a folder it makes in the repository, keeps out of Git and removes again, because Claude Code works only in folders you trust. Open Claude Code there once and accept its question if you never have. Each session is removed when it is done and leaves nothing in your list of sessions; what a failed one did is kept as `<id>-publish-failed.txt` in `~/.local/share/systemizer`.

An artifact with a public link needs a person's yes for every change, so publish that one by hand.

With `index-sync` off, publish and stamp by hand after each change. `stamp` then writes `published.txt`, and `check` counts `unpublished` when the page has changed since. Remove that file once `index-sync` is on, because other computers cannot see what it has published.

To show the page with live alerts and approvals, choose where they are kept in [Connector.md](Connector.md) first.

### Install the page as an app

The Claude desktop app can install a Claude artifact as an app of its own. Declare two capabilities for the artifact, each with no settings. `desktop` gives the app the page's icon: the Systemizer logo, or [the setup's own](Extend.md#shape-the-page). `artifact` keeps the app up to date by itself: without it, the Claude app holds a new version back from a page somebody has used and asks them to reload. It also lets the page save versions of itself for people who may edit the artifact, which this page never does. A declaration replaces the whole set, so name the ones the artifact already has too, such as `db` for alerts and approvals. Neither needs permission from the owner, and publishing again keeps them. The app takes a new icon the next time it opens, and the version that adds `artifact` is the last one it may ask about. An open page that moves to a new version keeps the reader's place, filters, search and full-screen chart, the items they had open, and what they typed but have not sent.

## Update

```bash
uv tool upgrade systemizer
systemizer install
systemizer build
systemizer check
```

`install` also adds any default system that is new. Commit the charts with the update, because a new version may draw them differently. To hold a setup at one version, install its [release](https://github.com/bradley-t-t/systemizer/releases), `git+https://github.com/bradley-t-t/systemizer@v<version>`, and use the same one in the pull request workflow.
