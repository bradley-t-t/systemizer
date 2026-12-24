# The Connector

How an agent puts an alert or an approval request in front of the owner, and gets the answer back.

- An **alert** is a problem only the owner can settle. It says what goes wrong, what it needs, and up to four answers to pick from.
- An **approval** is something an agent will do only after a yes.

Both have a page of their own in the index. A system reaches them through a **notification card** on its chart, attached to the box that raises the item. The card shows how many items wait, and a click on it opens them. A system without a card can raise nothing, so the charts always show which systems can ask for the owner's time.

## Connect an agent

The connector is an MCP server that runs on the computer that holds your systems folder. For Claude Code, from the top of that repository:

```bash
claude mcp add systemizer -- systemizer connector --at "$PWD/systems"
```

Any other MCP client takes the same command, `systemizer connector --at <folder>`. It runs over standard input and output, so an agent on another computer cannot reach it.

A script needs no MCP client. It names a tool and gives its arguments as JSON:

```bash
systemizer connector read_answers
```

A refused call prints the reason and exits with 1.

## The tools

| Tool | What it does |
| --- | --- |
| `list_cards` | Lists the systems with a card, and those without one |
| `install_card` | Puts a card on a box of a system's chart |
| `raise_alert` | Adds an alert, or updates the open one with the same `id` |
| `ask_approval` | Adds an approval request, or updates the open one with the same `id` |
| `read_answers` | Gives the answers nobody has acted on yet |
| `finish` | Marks an answer as acted on, or withdraws an item with no answer |

A run goes like this:

1. Install the card once, then run `systemizer build` and commit the register with its charts.

   ```bash
   systemizer connector install_card '{"system": "nightly-backup", "page": "alerts", "box": "copy"}'
   ```

2. Raise the item. Keep `id` the same for the same problem, so a second run updates it instead of adding another.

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

   When one system watches others, give the system the item is about as `system` and the one that raises it as `by`. The card sits on the one that raises it, the cards and counts of both include the item, and the one that raised it acts on the answer.

3. At the start of the next run, call `read_answers`, do what each one says, then call `finish` with its `page`, `id`, `asked` and `answer`.

No tool answers an item. Nothing stops a program with access to your files from editing them, though, so give the connector only to agents you already trust on that computer.

## Where items are kept

Nothing is sent to Systemizer or its author. Where your items live depends on how you open the index.

**On your computer.** `systemizer serve` shows the index at `http://127.0.0.1:8787`, to that computer only, and new items appear within a few seconds. Items are files in `systems/notices/`, which Git ignores. To keep them elsewhere, name a folder in `systems.json`: `"notices": "~/.config/notices"`.

**As a Claude artifact.** The page uses the artifact's own store, so you can answer from any device. Publish the page with the `db` capability, then put its link in `systems.json`:

```json
"index": "https://claude.ai/artifact/..."
```

The connector cannot sign in to Claude for you. It checks each item, and returns the exact write for the agent to send with its artifact tools. An agent without those tools cannot raise anything there. Use a private artifact, or set the store's rules so that only you can write.

**As a plain file or on a web host.** The page has no store there, so its Alerts and Approvals pages say how to open the index with them.

## What an item holds

A job that writes an artifact's store itself uses these fields. The id is the document's name.

| | `alerts/<id>` | `approvals/<id>` |
| --- | --- | --- |
| From the agent | `system`, `problem`, `harm`, `needs`, `asked`, and optionally `by`, `choices` (`label`, `does`), `tried` (`route`, `tried`, `got`), `url` | `system`, `title`, `does`, `why`, `asked`, and optionally `by`, `contacts`, `url` |
| From the owner | `answer`, `words`, `answered` | `decision` (`approved` or `declined`), `words`, `decided` |
| Once acted on | `carried` | `carried` |

`answer` is the label of a choice, `Do Nothing`, or `In My Own Words` with the text in `words`. `asked` is a UTC time and never changes while an item is open. `answered`, `decided` and `carried` are dates.
