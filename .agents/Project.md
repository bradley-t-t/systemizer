# Project

`systemizer` is a Python package with no dependencies. The method is text an agent reads, and the code draws and counts what the method asks for.

## Where things live

- `systemizer/constants/methods/method.txt` is the method, `judge.prompt.txt` beside it is the second reader's prompt, and `constants/skills/skill.txt` becomes `SKILL.md` on `systemizer install`. The skill only points at the command, so a change to the method reaches an agent when the package is upgraded.
- `systemizer/constants/examples/` is a whole systems folder. `systemizer init` copies it.
- `services/registers/` reads and counts the register, `services/charts/` lays out and draws, `services/pages/` builds the index page, and `services/notices/` holds the connector, the items it keeps and the server behind `systemizer serve`.
- `constants/pages/index.html` is the page's shell and `parts/` holds its styles and scripts. Each `PART` line takes one part, and each `SLOT` line takes a file of that name from the user's own `page/`.
- `HowItWorks.md`, `HowToUse.md`, `Extend.md` and `Connector.md` are for the people who use Systemizer.

## Commands

```bash
python3 -m systemizer build --at systemizer/constants/examples
python3 -m systemizer door --at systemizer/constants/examples
python3 -m systemizer page index.html --at systemizer/constants/examples
python3 -m unittest discover systemizer/services/notices/__tests__
python3 -m unittest discover systemizer/services/registers/__tests__
```

Run `build` after any change to how a chart is drawn and commit the drawings, or `door` counts them as `undrawn`. Look at a chart too, in light and dark, and watch it run on the page: the counts read the layout, not the picture.

## Rules

- Add no dependency, and use nothing newer than Python 3.11.
- A rule in `method.txt` and the code that counts it change in the same commit.
- A layout must come out the same on every machine and Python version, because stored charts are compared letter for letter. Round before comparing lengths, and never depend on the order of a set.
- The animation works out what happens in `parts/FlowModel.js`, which draws nothing, and `parts/ChartFlow.js` draws it. What it shows comes from the entry alone. What it means is in `method.txt`, and the two change together.
- A color comes from `SystemColorService.py`, worked out from the arrows and `keep`, never from an entry.
- `SystemShapeService.py` refuses a register the other code cannot read. A new field, or a new kind of box or arrow, is added there too.
- `.github/workflows/ci.yml` is the check the maintainer shares across repositories. Leave it as it is.
- Examples hold made-up systems only, and nothing here is about one user's setup. What one setup needs goes through its own `page/`, `ExtensionService.py`, `private` or `labels`.
- Setups run off a fixed commit of this repository. Keep the commands, the register's fields, the names of the slots and parts, and the functions `ExtensionService.py` may define working, or say in the pull request what a setup has to change.
- The connector never offers a tool that answers an item, and the page never reads an item as markup. The fields in `Connector.md` are read by other people's jobs, so add to them and never rename one.
- A page part uses only what every setup has. A script may use what an earlier part defines.
- `Start.md` is for an agent setting Systemizer up for somebody. Change it, `HowToUse.md` and `Extend.md` with any command they name.

## Contributing

- Open an issue before a large change. A small fix goes straight to a pull request.
- Fork, branch from `main`, keep the pull request to one change, and say what changed, why and how it was tried.
- Leave AI tool credits out of commits, titles and descriptions: `check` refuses them.
- Use only code whose license allows it in an MIT project.
- Report a security problem through the repository's private vulnerability report, never in a public issue.
