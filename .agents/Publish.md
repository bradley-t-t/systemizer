# Publish

Let the owner open the index on more than one device. It is optional: the [index](Start.md#the-index) on their computer has everything. Publish it as a Claude artifact to answer alerts and approvals from anywhere, or put a copy of the charts on a web host, where those two do not work.

## Open it on a phone

The page that `install` keeps open answers only on its own computer. To open it on the owner's phone too, use a private network that both are on, such as Tailscale. Have it pass the page on, then say under which name:

```bash
tailscale serve --bg 8787
systemizer install --also-at my-computer.my-network.ts.net
```

Anyone who can open the page can answer an approval, so share it with the owner's own devices alone and never put it on the internet. `--also-at off` ends it.

## Publish the page

1. Run `systemizer page <file>` on a computer that has the private folder, if there is one. Give each run a path of its own when several sessions publish, because `stamp` records what the file holds when it runs.
2. Put that one file on any web host, or open it from disk. It holds every system the computer can see, the private ones too, so publish it only where the right people can read it. Its font and icons come from the web, and it works without them.
3. For a Claude artifact, put its link in `systems.json` as `index` and commit it.
4. Run `systemizer stamp <file>` with the file you published, on the computer that runs the [default systems](Start.md#default-systems).

From then on `index-sync` publishes the page there whenever a change lands. For any other web host, skip the steps above and give the command that puts the file there. It then publishes the first page too: `systemizer install --publish 'scp {page} me@example.com:/var/www/systems/index.html'`

Index sync publishes only where the owner chose on that computer. When somebody changes `index` in the repository, it stops and says so. It also stops when the private folder is missing, because the page would lose those systems. To a Claude artifact it publishes the page in pieces: a small `index.html`, and a file for each system, the lists, the styles and the script. A change then sends only the pieces it touched, which matters because Claude reads every file it publishes. The first time, and after an update that changes how charts are drawn, it sends all of them, a few at a time, and the page switches over with the last. With about 60 systems that is some 4 MB in under 20 short sessions; a change to one system is about 200 KB in one. Sonnet does this work, from a folder it makes in the repository, keeps out of Git and removes again, because Claude Code works only in folders you trust. Open Claude Code there once and accept its question if you never have. Each session is removed when it is done and leaves nothing in your list of sessions; what a failed one did is kept as `<id>-publish-failed.txt` in `~/.local/share/systemizer`.

An artifact with a public link needs a person's yes for every change, so publish that one by hand.

With `index-sync` off, publish and stamp by hand after each change. `stamp` then writes `published.txt`, and `check` counts `unpublished` when the page has changed since. Remove that file once `index-sync` is on, because other computers cannot see what it has published.

To show the page with live alerts and approvals, choose where they are kept in [Connector.md](Connector.md) first.

## Install the page as an app

The Claude desktop app can install a Claude artifact as an app of its own. Declare two capabilities for the artifact, each with no settings. `desktop` gives the app the page's icon: the Systemizer logo, or [the setup's own](Extend.md#shape-the-page). `artifact` keeps the app up to date by itself: without it, the Claude app holds a new version back from a page somebody has used and asks them to reload. It also lets the page save versions of itself for people who may edit the artifact, which this page never does. A declaration replaces the whole set, so name the ones the artifact already has too, such as `db` for alerts and approvals. Neither needs permission from the owner, and publishing again keeps them. The app takes a new icon the next time it opens, and the version that adds `artifact` is the last one it may ask about. An open page that moves to a new version keeps the reader's place, filters, search and full-screen chart, the items they had open, and what they typed but have not sent.
