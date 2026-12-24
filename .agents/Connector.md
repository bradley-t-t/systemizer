# Connector

Read the register and check its charts with `systemizer connector`, put an alert or an approval request in front of the owner, and act on the answer. Raise an **alert** for a problem only the owner can settle, and an **approval** for something to do only after a yes. `systemizer method` says when each is right.

## Connect an agent

Run the connector, an MCP server, on the computer that holds the systems folder. It speaks over standard input and output, so an agent on another computer cannot reach it. For Claude Code, from the top of the repository that holds the setup:

```bash
claude mcp add systemizer -- systemizer connector --at "$PWD/systems"
```

Give any other MCP client the same command, `systemizer connector --at <folder>`. In a script, name a tool and give its arguments as JSON, with no MCP client. A refused call prints the reason and exits with 1:

```bash
systemizer connector read_answers
```

Give the connector only to agents already trusted on that computer. No tool answers an item, but nothing stops a program with access to the files from editing them.

## Read and check systems

Call `list_systems` for the names and goals, `read_system` before changing anything a system runs, and `picture_system` for its chart as a PNG. After an edit to the register or a system's files, call `check_systems` and fix each fault it lists. These read the private folder too.

## Raise an item and act on the answer

1. Put a notification card on the box that raises the item, once, and only on a system that has something to ask. A system without a card can raise nothing. `list_cards` gives the systems with a card and those without. Then run `systemizer build` and `systemizer check`, and commit the register with its charts.

   ```bash
   systemizer connector install_card '{"system": "nightly-backup", "page": "alerts", "box": "copy"}'
   ```

2. Raise the item with `raise_alert` or `ask_approval`. Keep `id` the same for the same matter, so a second run updates the open item instead of adding another. Give an alert at most four `choices`.

   ```bash
   systemizer connector raise_alert '{
     "system": "nightly-backup",
     "id": "disk-full",
     "problem": "The backup disk is almost full",
     "harm": "From Friday, new work is no longer copied.",
     "needs": "Say which old copies may go.",
     "choices": [{"label": "Delete Copies Over 90 Days", "does": "Frees about 400 GB tonight."}]
   }'
   ```

   When one system watches others, give the system the item is about as `system` and the one that raises it as `by`. The one that raises it has the card and acts on the answer, and the cards of both count the item.

3. At the start of the next run, call `read_answers` and do what each one says. Then call `finish` with its `page`, `id`, `asked` and `answer`. To withdraw an item that no longer matters, call `finish` without `answer`.

## Choose where items are kept

- **On one computer.** Run `systemizer serve`. It shows the index at `http://127.0.0.1:8787` to that computer only, and new items appear within a few seconds. Name another port with `systemizer serve <port>`. Items are files in `systems/notices/`, which Git ignores. To keep them elsewhere, name a folder in `systems.json`: `"notices": "~/.config/notices"`. The disk must have file locks: on one that reports it has none, every write is refused, and a network disk that locks for each computer alone protects only the agents on one computer.
- **In a Claude artifact,** to let the owner answer from any device. Publish the page with the `db` capability and put its link in `systems.json`: `"index": "https://claude.ai/artifact/..."`. Use a private artifact, or set the store's rules so that only the owner can write. The connector cannot sign in to Claude: it checks each item and returns the exact write, which the agent sends with its artifact tools. An agent without those tools cannot raise anything there, and `serve` refuses to run.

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

- Never offer a tool that answers an item, and never let the page read an item as markup.
- Add to the fields above and never rename one: jobs outside this repository read them.
- Change an item only inside `held()`, and `systems.json` only inside `locked()` on it, with every read the change rests on inside too. Both locks are the system's own, so one ends when its holder dies.
- Never delete `.lock` in the notices folder: two writers could then lock two files of that name.
