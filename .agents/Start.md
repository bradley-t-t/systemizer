# Start

Set Systemizer up for the owner, the person its systems work for, then keep the setup true.

## Set up

1. Install the command. It needs Python 3.11 or newer and nothing else:

   ```bash
   uv tool install git+https://github.com/bradley-t-t/systemizer
   ```

   Without `uv`, give `pipx install` the same address.
2. Run `systemizer init` from the top of the repository that holds the setup. It writes `systems/` with the [default systems](#default-systems), which are also the examples to learn from.
3. Find yourself in the list that `systemizer agents` prints, and run `systemizer install --agent <name>` in the same place, such as `systemizer install --agent codex`. It does four things:

   - writes the `/systems` skill and its short name `/system` where you read skills;
   - adds a hook to your settings that says what waits at the start of a session, when you can have one ([Keep systems simple](#keep-systems-simple-on-their-own));
   - sets the timer that runs the [default systems](#default-systems), with you as the agent that does the work;
   - opens the [index](#the-index) on this computer and keeps it open.

   Then run `systemizer connect <name>`, so you can raise alerts and ask for approvals. If you are not on the list, or run on a local model, follow [Agents.md](Agents.md). It also says what each agent cannot do and which steps only the owner can take. What only this owner needs goes in a `SETUP.md` beside `systems/SKILL.md` in your skills folder, which the skill reads first and no install touches.
4. Look at a default system before drawing anything: `systemizer build`, then `systemizer png index-sync`. The picture needs Chrome, Chromium or Edge; the `.svg` files in `systems/drawings/` do not.
5. Run `systemizer method` and read all of it.
6. List what the owner runs more than once: scheduled jobs, timers, hooks, skills, workflows. Read the files of the one that matters most and write its entry in `systems/systems.json`, in the shape the default systems have. Name its `project` in `categories`, and leave the default systems in place. When the owner wants one gone, take its link out of `overview` too.
7. Run `systemizer build` and `systemizer check` until every count but `untested` is 0. For `unanswered`, read the files behind each hint and answer it with `systemizer connector answer_hint`, as the method's Streamline section says.
8. Commit, then tell the owner where their index is, by the address `install` printed, and that their alerts and approvals are answered there. Tell them about the hook and the timer, what the [default systems](#default-systems) do, that seven of them use their AI plan or model, that two read the chats they had with their agents on this computer, that `loop-builder` writes new code in the repository, and how to switch any of them off. When the owner already runs `systemizer judge` or `systemizer streamline` on a schedule of their own, switch that default off or remove the schedule, so nothing runs twice. What the second reader needs to know about this setup goes in `judge.txt` ([Extend.md](Extend.md#add-to-a-prompt)).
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

10. When the owner uses more than one agent on this computer, run `systemizer connect <name>` for each of the others.

Every command reads `systems/` in the folder it runs in. Add `--at <folder>` for another one. Run `systemizer` alone to list them all.

## The index

The index is a page with every system, its chart, and the alerts and approvals that wait on the owner. `systemizer install` opens it at `http://127.0.0.1:8787`, or at the next free port, and prints the address. It works with every agent and needs no account. The upkeep looks at it every 10 minutes and starts it again after a restart of the computer or an update. New items and changes to the systems show without publishing anything. While something waits there, the computer shows a notification.

```bash
systemizer install --page 9000   # another port
systemizer install --page off    # close it, and keep it closed
systemizer install --page on     # open it again
```

**Only this computer can open it.** [Publish.md](Publish.md) says how the owner opens it on a phone, through a private network or, for owners who use Claude, as a Claude artifact. Once `systems.json` names an artifact as `index`, alerts and approvals are kept there and the page on this computer closes.

## Default systems

`systemizer init` starts a new `systems.json` with these, each with its chart, under the project Upkeep. `systemizer install` starts them, and adds them to a register that does not have them. They are entries like any other, so the owner can read, edit or remove them. A second install or an update adds only a default that is new, and never changes an entry or brings back one that was removed.

| System | What it does | When | Costs AI usage |
| --- | --- | --- | --- |
| `index-sync` | For an index that is [published](Publish.md), publishes it again after a change to the systems has landed on the main branch | Looks every 10 minutes | Only to publish to a Claude artifact, for [what changed](Publish.md) |
| `chart-review` | Has a second reader compare every chart with the real files. In between, a script looks for a box whose proof changed, and only that box is read again | Every chart once every 3 days. The script looks every 12 hours, and an agent starts only when it finds something | Yes |
| `streamlining` | Has an agent settle signs of overlap and waste | Once a day, when something waits | Yes |
| `use-check` | Has an agent compare when each system should have run with what it left behind. It fixes what let work go around a system, and puts a "Not in Use" note on the index for one nothing needs. It removes nothing, and being rarely called is no fault. | Once a day, up to 10 systems, when one is due for a look. A finding stands for up to 60 days | Yes |
| `routine-failure-door` | Reads the schedule this computer keeps and finds each of the owner's jobs that failed, never started or leaves no word of how it ended. An agent repairs it, and it closes only when the schedule shows a clean run. After three repairs that did not hold, the owner gets an alert | Looks every 10 minutes | Only for a repair |
| `result-check` | Has an agent look at what each system left behind, and not only whether it ran. A second agent repairs a wrong result, and it closes only when a later look finds it right. After three repairs that did not hold, the owner gets an alert | Once a day, up to 10 systems, when one was last read over 3 days ago. A [command](Extend.md#judge-a-result-with-a-command) in the entry is run every hour | Yes, apart from a command |
| `owner-corrections` | Has an agent read what the owner typed in the chats with their agents, and change the system behind each criticism so it is not needed twice | Once a day, when there are new messages | Yes |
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

**The agent** is the one named with `--agent`: a name from `systemizer agents`, or a command of the owner's own ([Agents.md](Agents.md#any-other-agent)). With none named, it is the first on that list that is on this computer. It has to be signed in, and the owner has to have opened it once in the repository and trusted it. An agent never starts while the repository has uncommitted work or is on another branch than main. Its last report is in `~/.local/share/systemizer/`.

**Jobs it watches.** `routine-failure-door` reads launchd on a Mac, cron and systemd on Linux and Task Scheduler on Windows. It watches a job that runs a script or program of the owner's, or that an entry's `files` name, and leaves those that programs set up for themselves. `systemizer routines` lists them with how each last ended. Cron keeps no record of that, so the first repair adds an ending to each crontab line, after the command, which runs as before: `0 2 * * * /home/me/backup.sh ; systemizer ran backup $?`. This sees only the computer it runs on, and no job kept by a web service. A repair never sends, pays or deletes to try a job out. **Results it looks at:** `result-check` opens what a system made: the file, the page, the rows. It changes nothing and starts nothing. What it saw stays in `~/.local/share/systemizer/`, outside every repository. Systemizer's own systems are left out, since `check` counts them, and so is one whose job is failing, until that is repaired. An agent learns from the files what a right result looks like. Say it in the entry's [`result`](../systemizer/constants/methods/method.txt) when that is not enough.

**Chats it reads.** `owner-corrections` and `skill-lessons` read the chats that the agents on this computer keep: what the owner typed over the last 7 days, and the skills that ran over the last 14. `install` names the agents it found chats of, and [Agents.md](Agents.md#agents-on-the-list) says which can be read. They go to the agent that runs the jobs and nowhere else: with two agents of different companies, that one sees what was typed to the other. The rulings, with the words of a criticism that led to a change, stay in `~/.local/share/systemizer/`, outside every repository. Only the owner's own skills are changed, in the folders their agents read and in the repository's `.claude/skills` and `.agents/skills`, never a plugin's, and a copy is kept first.

**Loops it builds.** `chart-review` draws a loop a system lacks as a dashed box, and `loop-builder` takes the worst of them, at most two in a run. Each is a [change that can be put back](Connector.md#change-a-system-safely), and it lands the way the repository lands any other work. A loop that would contact anyone waits for a yes on the Approvals page. One that costs more than the harm it stops is turned down, and the second agent can overrule that. After three tries that did not work a loop rests for 30 days. `check` names it, and one that has waited 14 days with nothing done about it. To have the charts drawn and nothing built, use `systemizer install --without loop-builder`. A register that already has a system named `loop-builder` keeps its own, and the default stays off.

**When something fails,** it is tried again, and after three failures in a row only once a day. `systemizer check` then counts `upkeep` and says why, and the session hook tells the agent. The same count shows a timer that has stopped. `streamlining` and `use-check` also stop when three runs in a row leave the same work waiting. They rest until that work changes or a week is over, and `check` says so.

**A pinned setup** that starts Systemizer another way says how: `systemizer install --command 'uvx --from git+https://github.com/bradley-t-t/systemizer@v0.8.4 systemizer'`.

## Keep systems simple on their own

Systemizer looks for systems that do one job twice and for parts that do nothing, and the owner's own agent fixes them. The method's Streamline section holds the rules. This is what runs, and when:

| Part | What it does | Costs AI usage |
| --- | --- | --- |
| The hook | At the first session of a day in this repository, tells the agent what waits, what is wrong with the upkeep and whether a newer version is out. It says nothing when nothing does, and skips sessions that a program starts. | Only when something waits |
| `systemizer hints` | Lists the signs of overlap and waste, and changes nothing | No |
| `systemizer streamline` | Prints the steps for an agent, with what waits | Only when an agent follows it |
| `systemizer door` | Fails a pull request that brings in a hint, or edits a system that has one, until it is answered | No |

The agent does not ask the owner. Each change is copied first, watched for 7 days, and put back when a result is gone. Copies are kept in `~/.local/share/systemizer/kept`, and nothing deletes them. `"kept"` in `systems.json` names another folder.

**Look first.** On a setup with systems already in it, run `systemizer hints` and read what it finds before the first change is made.

**It also runs on a schedule,** as the default system `streamlining`. While that is on, the hook leaves the hints to it. `SYSTEMIZER_ALONE`, which the timer sets, says that no owner is there: the run can then neither quote a yes nor take a gate off. A schedule of the owner's own sets it too, here with Claude Code:

```bash
export SYSTEMIZER_ALONE=1
prompt="$(systemizer streamline)" && claude -p "$prompt"
```

**Have the agent ask first** about a system that matters: the owner says that nobody changes the backup without a yes, and the agent puts an approval gate on it with `add_gate`. The chart then shows a lock. Only the owner's word takes it off.

**Turn it off.** `systemizer install --no-hook` takes the hook out, and it stays out through updates until `systemizer install --hook`. `"streamline": "off"` in `systems.json` turns off the hints and their part of the check for everyone who uses the register. The hook then still says when the upkeep is broken. Approval gates still hold.

Limits to tell the owner about: some agents [have no session hook](Agents.md#agents-on-the-list), and it works only for the repository where `install` was run. With `streamlining` switched off, an agent that is never used does nothing. The script misses overlap that shows in no goal, step or file. A gate is a rule agents follow and a pull request check, not a lock on the files.

## Keep some systems private

Keep secrets, names of people and names of clients out of a register that others can read. Put the systems nobody else should see in a folder outside the repository, and name it in `systems.json`, as `"private": "~/.config/systems"`. That path is public, so give the folder a name that says nothing. Put a `systems.json` of the same shape there, with only what is private:

- a whole entry, for a system nobody else should know of;
- a category or project of its own, for those entries;
- a `slug` and the fields to add, for a public system whose chart should link to a private one.

It is laid over the public register: entries match by `slug`, earlier charts by `until`, boxes by their id and arrows by their two ends. Charts that show anything private are drawn into that folder's own `drawings/`. The page and `check` on the owner's computer show everything; `door` reads the public part alone, which has to pass without the folder.

To let a private entry's `files` name private files, end the private folder in the same path the systems folder has in the repository, such as `~/private/systems` for `systems`. The folder above it then stands for the repository, and files there count as the system's own.

## Update

```bash
uv tool upgrade systemizer
systemizer install
systemizer build
systemizer check
```

`install` also adds any default system that is new, and brings the skills and hooks of every connected agent up to date. Commit the charts with the update, because a new version may draw them differently. To hold a setup at one version, install its [release](https://github.com/bradley-t-t/systemizer/releases), `git+https://github.com/bradley-t-t/systemizer@v<version>`, and use the same one in the pull request workflow.
