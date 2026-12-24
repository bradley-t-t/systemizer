# How It Works

Systemizer keeps one true chart of everything you run more than once, and counts what each one lacks. [HowToUse.md](HowToUse.md) shows how to build your own.

## The idea

A system is anything built to run more than once: a scheduled job, an agent routine, a skill, a hook, a pipeline. Each one looks after a single thing, its stock. Something adds to the stock, something takes from it, and feedback loops notice when it goes wrong and push it back. A nightly backup looks after unsaved work: the day's edits add to it, the copy takes from it, and a restore check is the loop that notices a bad copy.

Most setups that disappoint have the parts and lack the loops. The charts make a missing loop something you can see, and the counts make it something a script can refuse.

## The parts

| Part | What it is |
| --- | --- |
| The method | The rules for understanding, judging, building, changing and deleting a system. `systemizer method` prints them, and your agent follows them. |
| The register | `systems.json` in your systems folder. It has one entry per system: its goal, its stock, the files it lives in, its chart and up to three earlier charts. |
| The charts | One picture per system in `drawings/`, drawn from the register. Nobody places a line or picks a color by hand. |
| The counts | `systemizer check` reads the register, the charts and your files, and counts every rule that is broken. Done means every count but `untested` is 0. |
| The door | `systemizer door` runs on a pull request and fails it when the change itself breaks a rule. |
| The second reader | An agent on a schedule, started with the prompt `systemizer judge` prints. It compares each chart with the real files and dates the ones it found right. |
| The connector | `systemizer connector` lets agents raise alerts and ask for approvals, and read your answers. [Connector.md](Connector.md) covers it. |
| The page | `systemizer page` writes the Systems Index: every system, its chart, what changed, and how the systems connect. |

## How a change travels

1. You or your agent change a system, then edit its entry in `systems.json`.
2. `systemizer build` lays out and draws every chart again.
3. `systemizer check` counts what is wrong. Each fault prints on its own line.
4. `systemizer door` stops the pull request when a count it covers is above 0.
5. The second reader compares the chart with the files later and sets its `checked` date. Whoever edits a chart never dates it.

## Reading a chart

- Green helps the goal and red works against it. Which is which is worked out from the arrows and the entry's `keep`.
- Blue is a feedback loop, amber with a dashed edge is a loop the system lacks, and gray is a tool. A box with an arrow in its corner opens another system.
- A pipe with two walls is a flow, which moves things. A thin line is feedback, which only says something.
- The heavy box is the stock, drawn as a tank. Its fill is how much it holds.
- A gate has pointed sides and stands on a flow. What it lets through goes on under Yes, and what it stops goes back under No. A check only looks.

## Watching a chart run

On the page a chart runs, and it follows the entry. A dot is one thing in the system: it starts where the flow starts, waits while a box acts, and raises the stock's level when it goes in. Feedback loops act at the same time, each when the box it reads does, and a small ring carries what they say. A gate shows a check mark or an x for each thing. A missing loop starts and never finishes.

The entry holds no speeds or counts, so those are made up and the same on every chart. Pause stops it, the choice is kept, and a computer set to reduce motion starts paused.

## Notification cards

A card attached to a box shows that the system can raise an alert there or ask for an approval. On the index it counts what waits, and a click opens those items. The card is part of the system's entry, so it is reviewed like the rest of the chart. The items are not, and stay out of the repository.

## What stays yours

Systemizer holds only the engine, the method and made-up examples. Your systems are files in your own repository, and no command sends them anywhere.

A repository that others can read can still keep some systems out of it. The register's `private` names a second folder on your computer, and the entries, links and charts there are laid over the public ones. The page and the check on your computer show everything. The door, the repository and anyone who clones it see the public part alone.

The engine asks the main branch for its newest chart before it shows you one, and only when your checkout has a remote. The page loads its font and icons from the web and works without them.

## Where your setup adds to it

Three things in the systems folder change what the engine does, and none of them needs a change to Systemizer:

- `page/` adds to the page or replaces a part of it.
- `ExtensionService.py` adds counts of your own.
- `labels` in the register fixes the arrow labels of a box that means the same thing on every chart.

A setup can run off one fixed version of Systemizer, so an update reaches it only when you ask for it. [Extend.md](Extend.md) covers the first three, and [HowToUse.md](HowToUse.md) the fixed version.

## In the code

- `services/registers/` reads the register, lays the private folder over it and counts.
- `services/charts/` lays out and draws. The same register gives the same chart, letter for letter, on every computer, which is how `undrawn` can compare them.
- `services/pages/` puts the page together from `constants/pages/`.
- `constants/methods/` holds the method and the second reader's prompt.

[Project.md](Project.md) has the rules for changing Systemizer itself.
