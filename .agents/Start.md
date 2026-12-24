# Start

Set Systemizer up for the person who gave you this file. [HowItWorks.md](HowItWorks.md) explains the parts, and [HowToUse.md](HowToUse.md) covers what comes after the setup.

1. Install the command. It needs Python 3.11 or newer and nothing else:

   ```bash
   uv tool install git+https://github.com/bradley-t-t/systemizer
   ```

   Without `uv`, use `pipx install git+https://github.com/bradley-t-t/systemizer`.
2. Give the agent the method. For Claude Code, run `systemizer install`, which writes `~/.claude/skills/systemizer/SKILL.md`. For an agent that reads skills from another folder, name it: `systemizer install <folder>`. For an agent with no skills, add a line to its instruction file: "Before building or changing anything that runs more than once, run `systemizer method` and follow it."
3. Start a register. From the top of the repository that holds the person's setup, run `systemizer init`. It writes `systems/` with three worked examples.
4. Look at an example before drawing anything: `systemizer build`, then `systemizer png nightly-backup`. The picture needs Chrome, Chromium or Edge; the `.svg` files in `systems/drawings/` do not.
5. Run `systemizer method` and read all of it.
6. List what the person runs more than once: scheduled jobs, timers, hooks, skills, workflows. Read the files of the one that matters most, replace the three examples with its entry, and in `overview` keep only links to systems the register still holds, or leave `overview` out. Run `systemizer build` and `systemizer check` until every count but `untested` is 0.
7. Set up the second reader. `systemizer judge` prints its prompt. Run it on a schedule as an agent of its own, in the repository that holds the register.
8. Add the door. In the pull request workflow, check out with full history (`fetch-depth: 0`), install the command and run `systemizer door`.
9. Offer to connect the agent to the owner's Alerts and Approvals pages, as [Connector.md](Connector.md) says. Put a notification card only on a system that has something to ask.

Keep secrets, names of people and names of clients out of a register that others can read. When the person has systems nobody else should see, put them in a private folder as HowToUse.md says.
