# Project

`systemizer` is a Python package with no dependencies. The method is text an agent reads, and the code draws and counts what the method asks for.

Read these when the task needs them:

- `Start.md`: before setting Systemizer up for somebody, or changing `init`, `install`, `hook`, `hints`, `streamline`, `door`, `upkeep`, `private` or a default system.
- `Publish.md`: before publishing the index, or changing `page`, `stamp` or `index-sync`.
- `Extend.md`: before adding to one setup's page, counts, prompts, repositories or labels, or changing what a setup may add.
- `Agents.md`: before setting up an agent or a local model, or changing `agents`, `connect`, `disconnect` or `constants/agents/`.
- `Connector.md`: before raising an alert or asking for an approval, or changing `services/notices/`, `connector` or `serve`.
- `systemizer/constants/methods/method.txt`: before drawing, judging or changing a system or its chart. It holds the register's fields, what every color and shape means, and each count.

## Where things live

- `systemizer/constants/methods/judge.prompt.txt` is the second reader's prompt, printed by `systemizer judge`. `recheck.prompt.txt` is the one for the few boxes whose proof changed.
- `services/proofs/` keeps the proof of each box and arrow in `proof.json`, reads the files it rests on and says what has to be compared again. It starts no agent.
- `.skills/` holds the `/systems` and `/system` skills, the only copy there is, each as `SKILL.txt`. `setup.py` carries them into the package and `systemizer install` writes each out as `SKILL.md`. Keep the line that says so in each one: install replaces no file without it. The skill only points at the command, so a change to the method reaches an agent when the package is upgraded.
- `constants/agents/agents.json` is the list of AI agents: how each is started, set up and read. `services/agents/` reads it, and no other code names an agent, except what only Claude Code has: publishing to an artifact. `services/setups/AgentSetupService.py` connects one, and `services/chats/ChatFormService.py` turns each agent's chats into the one shape the rest reads.
- `services/registers/` reads the register, lays the private folder over it and counts. `services/charts/` lays out and draws. `services/notices/` holds the connector, the items it keeps and the server behind `serve`.
- `services/hints/` finds the signs of overlap and waste, keeps the answers and changes in `streamline.json`, guards the approval gates and hands what waits to an agent. `streamline.prompt.txt` is that agent's prompt. `UseService.py` keeps what was found about each system's use, and `use.prompt.txt` is the prompt for that. `services/routines/` reads the schedules a computer keeps and holds what went wrong until a clean run (`failures.prompt.txt`). `services/chats/` reads the owner's own chats for criticism (`corrections.prompt.txt`) and for what came of a skill (`skills.prompt.txt`). `services/loops/` keeps where each missing loop stands, with `loops.prompt.txt` for the agent that builds one and `prove.prompt.txt` for the second reader, who alone rules on it. `services/results/` keeps whether each system's result is right, with `results.prompt.txt` for the agent that reads them and `result-repairs.prompt.txt` for the one that repairs, which may never record a verdict. `services/setups/` writes the skills and the session hook, and puts the default systems in place.
- `systemizer/constants/defaults/` is a whole systems folder that holds the default systems. `systemizer init` copies it, and `systemizer install` adds what is missing to a register that already exists. They are also the worked examples, so add no others. `services/upkeep/` adds them, sets the timer and runs them. `IndexPageService.py` keeps the index open on the owner's computer. `WatchService.py` sets a second timer on a script from `constants/watches/`, which must go on working when Python or Systemizer does not. `ReleaseService.py` says when a newer version is out. What one computer knows, such as where it may publish, is in `~/.local/share/systemizer/upkeep.json`. `publish.prompt.txt` is the prompt for publishing to a Claude artifact, and `notices.prompt.txt` the one that carries alerts there and answers back.
- `services/pages/` builds the index page from `constants/pages/index.html` and the styles and scripts in `parts/`. Each `PART` line takes one part, and each `SLOT` line takes a file of that name from the setup's own `page/`. `PagePieceService.py` cuts the finished page into the files a Claude artifact gets, and `pieces.html` is the script that puts them together again.

## Commands

```bash
python3 -m systemizer build --at systemizer/constants/defaults
python3 -m systemizer door --at systemizer/constants/defaults
python3 -m systemizer page index.html --at systemizer/constants/defaults
python3 -m unittest discover systemizer/services/hints/__tests__
python3 -m unittest discover systemizer/services/notices/__tests__
python3 -m unittest discover systemizer/services/registers/__tests__
python3 -m unittest discover systemizer/services/setups/__tests__
python3 -m unittest discover systemizer/services/upkeep/__tests__
```

Run `build` after any change to how a chart is drawn and commit the drawings, or `door` counts them as `undrawn`. Look at a chart too, in light and dark, and watch it run on the page: the counts read the layout, not the picture.

## Release

Raise `version` in `pyproject.toml` to release. `release.yml` publishes each version that has no release yet from `main`. It also sends it to PyPI and the MCP Registry when the repository variable `PUBLISH_PACKAGE` is `true`, and running it by hand sends the current version again. `server.json` is the registry's entry, and the workflow fills in its version.

## Rules

- Add no dependency, and use nothing newer than Python 3.11.
- Change a rule in `method.txt` and the code that counts it in the same commit.
- Make a layout come out the same on every machine and Python version, because stored charts are compared letter for letter. Round before comparing lengths, and never depend on the order of a set.
- Work out what the animation does in `parts/FlowModel.js`, which draws nothing, and draw it in `parts/ChartFlow.js`. Show only what the entry says. Change what it means in `method.txt` at the same time. Keep the reader's pause for the next visit, and start paused where the computer is set to reduce motion.
- Take a color from `SystemColorService.py`, which works it out from the arrows and `keep`, never from an entry.
- Add a new field, or a new kind of box or arrow, to `SystemShapeService.py` too: it refuses a register the other code cannot read.
- Send no part of a register anywhere, except the page, by `index-sync`, to the one place the owner chose on that computer. What a repository says never chooses it. The only thing `png` and `svg` reach for is the main branch, for a newer chart, when the checkout has a remote.
- Leave `.github/workflows/ci.yml` as it is: the maintainer shares that check across repositories.
- Put nothing about one user's setup in this repository. What one setup needs goes through its own `page/`, `ExtensionService.py`, `judge.txt`, `recheck.txt`, `streamline.txt`, `loops.txt`, `repositories`, `private` or `labels`.
- Setups run off a fixed commit of this repository. Keep the commands, the register's fields, the names of the slots and parts, and the functions `ExtensionService.py` may define working, or say in the pull request what a setup has to change.
- Keep a hint a fact that reads the same in every setup, and never let one change anything. Try a new kind, or a new limit, on a real register first: a hint that is usually wrong teaches agents to answer without reading.
- Let the session hook run only for the folder its command names, and never let it fail or hold up a session.
- Add a default system as an entry in `constants/defaults/systems.json` and a job in `UpkeepService.py`. It must do nothing until something waits, stay out of the owner's unfinished work, stop retrying, and be counted by `check` when it fails. Its loops have been carried by a real run before it ships.
- Keep the owner's own words out of every repository, page and log. What `services/chats/` keeps is in `~/.local/share/systemizer/`, readable by the owner alone.
- Never let `install` change an entry that is already in a register, or bring one back.
- Add whatever a reader can open, pick or type on the page to `parts/PageCarry.js`, so that an open page keeps it when a new version takes over.
- Use in a page part only what every setup has. A script may use what an earlier part defines.
- Build a feature for every agent on the list first. What only one of them can do is an addition, and `Agents.md` says so.
- Change `Start.md`, `Agents.md`, `Publish.md`, `Extend.md` and `Connector.md` with any command they name.

## Contributing

- Open an issue before a large change. Send a small fix straight as a pull request.
- Fork, branch from `main`, keep the pull request to one change, and say what changed, why and how it was tried.
- Leave AI tool credits out of commits, titles and descriptions: the check in `ci.yml` refuses them.
- Use only code whose license allows it in an MIT project.
- Report a security problem through the repository's private vulnerability report, never in a public issue.
