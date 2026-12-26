# Connector

Read the register and check its charts with `systemizer connector`, put an alert or an approval request in front of the owner, act on the answer, and change systems in a way that can be put back. Raise an **alert** for a problem only the owner can settle, and an **approval** for something to do only after a yes. `systemizer method` says when each is right.

## Connect an agent

The connector is an MCP server on the computer that holds the systems folder. It speaks over standard input and output, so an agent on another computer cannot reach it. From the top of the repository that holds the setup, add it to an agent on [the list](Agents.md#agents-on-the-list):

```bash
systemizer connect codex
```

This also gives that agent the skill and the session hook. `systemizer disconnect codex` takes the hook and the connector out again. Give any other MCP client the command `systemizer connector --at <folder>`. In a script, name a tool and give its arguments as JSON, with no MCP client. A refused call prints the reason and exits with 1:

```bash
systemizer connector read_answers
```

Give the connector only to agents already trusted on that computer. No tool answers an item, but nothing stops a program with access to the files from editing them.

## Read and check systems

Call `list_systems` for the names and goals, `read_system` before changing anything a system runs, and `picture_system` for its chart as a PNG. After an edit to the register or a system's files, call `check_systems` and fix each fault it lists. These read the private folder too.

## Raise an item and act on the answer

1. Put a notification card on the box that raises the item, once, and only on a system that has something to ask. A system without a card can raise nothing. `list_cards` gives the systems with a card and those without. Then run `systemizer build` and `systemizer check`, and commit the register with its charts.

   ```bash
   systemizer connector install_card '{"system": "index-sync", "page": "alerts", "box": "limit"}'
   ```

2. Raise the item with `raise_alert` or `ask_approval`. Keep `id` the same for the same matter, so a second run updates the open item instead of adding another. Give an alert at most four `choices`.

   ```bash
   systemizer connector raise_alert '{
     "system": "index-sync",
     "id": "page-stuck",
     "problem": "The systems page has stopped updating",
     "harm": "Since Friday it shows your systems as they were.",
     "needs": "Say whether to keep trying the same address.",
     "choices": [{"label": "Stop Publishing", "does": "The page stays as it is until you name a new address."}]
   }'
   ```

   When one system watches others, give the system the item is about as `system` and the one that raises it as `by`. The one that raises it has the card and acts on the answer, and the cards of both count the item.

   Follow [Write for the owner](#write-for-the-owner) in every field.

3. At the start of the next run, call `read_answers` and do what each one says. Then call `finish` with its `page`, `id`, `asked` and `answer`. To withdraw an item that no longer matters, call `finish` without `answer`.

An agent the default systems' timer starts has no tools for a Claude artifact. When the index is one, what such an agent raises is kept on its computer, and the timer has it carried to the index within ten minutes and asks for answers every three hours while something waits.

## Write for the owner

The owner reads an item on a phone, with nothing else in front of them. A closed item shows only its `problem` or `title`, and the `harm` or `does` under it.

- Say what is wrong and what it does to somebody, in everyday words. "The backup has had no clean run since 2026-12-18" says neither. "Your files have not been backed up since December 18" says both.
- Put the fact first, in short sentences. Say who does what.
- Name things as the owner does. Leave out code, paths, file names, ticket numbers and the names of an agent's own steps.
- Write a date as "December 18" and a time in the owner's time zone.
- Keep every number, name and date true to its source. Never add a reason you have not checked.
- Put the finished words through the humanizer skill when you have it, then read them once more for facts that moved.

The connector refuses a text that is too long, or that holds code, a path, a file name, a link, a ticket number, a date such as 2026-12-18, a dash between clauses or a sentence of over 30 words. A job that writes a store itself has to check this too.

## Change a system safely

The method's Streamline and Approval gates sections say when to use each of these. `systemizer connector` with a tool's name and no arguments says what it needs.

| Tool | What it does |
| --- | --- |
| `list_hints` | Gives the hints with no answer, the questions waiting on the owner and the changes being proved |
| `answer_hint` | Records `keep`, `fix` or `ask` for one hint, with the reason and the files read |
| `start_change` | Copies the files a change will touch and records the results it has to keep |
| `seal_change` | Marks the change as made, so later edits by others can be told apart |
| `hold_change` | Ends the proof, once its days are over, with what was seen for each result |
| `undo_change` | Puts the files back, and gives the old entries and the words for the rest |
| `rule_corrections` | Records what an agent ruled on each message the owner typed. `owner-corrections` hands them out |
| `read_skill_runs`, `keep_lesson` | Records what came of a skill's run, or writes the lesson it taught beside the skill |
| `make_rule`, `drop_lesson` | Turns a lesson seen on two days into a rule in the skill, or takes a lesson out |
| `record_use` | Records whether a system is used, bypassed, unused or unknown, with what was seen |
| `record_result` | Records whether what a system left behind is right. Only the reader that `result-check` starts can call it |
| `record_loop` | Records what the builder did about a missing loop: built, declined, or waiting on the owner |
| `rule_loop` | Records what a second reader found about that loop. The run that builds loops is refused |
| `record_proof` | Keeps the lines that show a box or an arrow is true, after checking that the files hold them |
| `record_reading` | Records that a second reader compared a whole chart with its files and found it right |
| `add_gate`, `remove_gate` | Puts an approval gate on a system or one box, or takes it off, in the owner's words |

A change from start to end:

```bash
systemizer connector start_change '{
  "id": "one-nightly-copy",
  "systems": ["file-backup", "photo-backup"],
  "does": "The nightly copy also takes the photos, and the photo copy is switched off.",
  "results": ["Every changed file has a copy by morning", "Every new photo has a copy by morning"],
  "files": ["jobs/nightly-copy.sh", "jobs/photo-copy.sh"],
  "undo": "Put back the line for photo-copy.sh in the crontab: 0 3 * * * jobs/photo-copy.sh"
}'
# make the change, then:
systemizer connector seal_change '{"id": "one-nightly-copy"}'
# after 7 days, with both results seen:
systemizer connector hold_change '{"id": "one-nightly-copy", "saw": ["412 of 412 files copied on the 9th", "38 new photos copied on the 9th"]}'
# or, the moment one is gone:
systemizer connector undo_change '{"id": "one-nightly-copy", "why": "Photos taken after midnight were missed."}'
```

A system with an approval gate can call `ask_approval` with no card. After the yes, give its id to `start_change` as `approval`. When the index is an artifact, the connector cannot read the answer itself, so read it there first.

## Choose where items are kept

- **On the owner's computer,** the usual place, with any agent. `systemizer install` keeps [the index](Start.md#the-index) open there, and new items appear within a few seconds. Without the default systems, `systemizer serve` shows it until it is stopped. Items are files in `systems/notices/`, which Git ignores. To keep them elsewhere, name a folder in `systems.json`: `"notices": "~/.config/notices"`. The disk must have file locks: on one that reports it has none, every write is refused, and a network disk that locks for each computer alone protects only the agents on one computer.
- **In a Claude artifact,** for owners who use Claude and want to answer from any device. Publish the page with the `db` capability and put its link in `systems.json`: `"index": "https://claude.ai/artifact/..."`. [Publish.md](Publish.md) says how it then stays in step. Use a private artifact, or set the store's rules so that only the owner can write. The connector cannot sign in to Claude: it checks each item and returns the exact write, which the agent sends with its artifact tools. An agent without those tools cannot raise anything there, and `serve` refuses to run.

A page opened as a plain file or from a web host has no store, so its Alerts and Approvals pages only say how to open the index with them.

## What an item holds

Use these fields in a job that writes an artifact's store itself. The id is the document's name.

| | `alerts/<id>` | `approvals/<id>` |
| --- | --- | --- |
| From the agent | `system`, `problem`, `harm`, `needs`, `asked`, and optionally `by`, `choices` (`label`, `does`), `tried` (`route`, `tried`, `got`), `url` | `system`, `title`, `does`, `why`, `asked`, and optionally `by`, `contacts`, `url` |
| From the owner | `answer`, `words`, `answered` | `decision` (`approved` or `declined`), `words`, `decided` |
| Once acted on | `carried` | `carried` |

`answer` is the label of a choice, `Do Nothing`, or `In My Own Words` with the text in `words`. `asked` is a UTC time and never changes while an item is open. `answered`, `decided` and `carried` are dates.

## Change the connector

- Never offer a tool that takes an approval gate off without the owner's words, or one that deletes a kept copy.
- Never offer a tool that answers an item, and never let the page read an item as markup.
- Add to the fields above and never rename one: jobs outside this repository read them.
- Change an item only inside `held()`, and `systems.json` only inside `locked()` on it, with every read the change rests on inside too. Both locks are the system's own, so one ends when its holder dies.
- Never delete `.lock` in the notices folder: two writers could then lock two files of that name.
