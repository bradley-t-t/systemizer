# Agents

Set up any AI agent to work with the owner's systems: one from the list below, one on a local model, or any other that takes a prompt on the command line. Systemizer calls no AI itself. It starts the agent the owner already has, on the owner's own account or model.

## Agents on the list

`systemizer agents` prints this list with how each stands on this computer. `systemizer install --agent <name>` has one run the [default systems](Start.md#default-systems) and sets it up. `systemizer connect <name>` gives one more agent the skill, the session hook and the connector.

| Name | Agent | Reviews its own steps in a run with nobody there | Session hook | Its chats are read | Start the skill with | Tried |
| --- | --- | --- | --- | --- | --- | --- |
| `claude` | Claude Code, by Anthropic | Yes | Yes | Yes | `/systems` | Run with an account |
| `codex` | Codex, by OpenAI | Yes | Yes, once trusted | Yes | `$systems` | Run with a stand-in model |
| `antigravity` | Antigravity CLI, by Google | Yes, where the account has auto mode | Yes | No | `/systems` | Not run: set up from its documentation |
| `gemini` | Gemini CLI, by Google | No | Yes | Yes | `/systems` | Run with a stand-in model |
| `copilot` | GitHub Copilot CLI | Yes | Yes | Yes | `/systems` | Run with a stand-in model |
| `grok` | Grok Build, by xAI | Yes | No | Yes | `/systems` | Run with a stand-in model |
| `qwen` | Qwen Code, by Alibaba | Yes | Yes | Yes | `/systems` | Run with a stand-in model |
| `kimi` | Kimi Code, by Moonshot AI | No | Yes | Yes | `/skill:systems` | Run with a stand-in model |
| `vibe` | Mistral Vibe, by Mistral AI | Yes | No | No | `/systems` | Run with a stand-in model |
| `opencode` | OpenCode, for almost any provider | No | No | Yes | `/systems` | Run with a stand-in model |

**Run with a stand-in model** means that the agent's real program ran on a Mac and started a job, ran a command in it, read the skill, reached the connector and, where the table says so, passed on the hook's words and had its chats read. The answers came from a small test server in place of the company's model, so signing in and how well a model does the work were not tried. None of them but Claude Code has been run with an account, and none on Linux or Windows.

When no agent is named, the first on the list that is on this computer runs the jobs.

## What each part does

- **Jobs.** The timer starts the agent with a prompt when a default system has work. The agent has to be signed in, and the owner has to have opened it once in the repository and trusted the folder.
- **Review.** With nobody there to ask, an agent that reviews its own steps refuses the risky ones. The three that cannot, Gemini CLI, Kimi Code and OpenCode, carry out every step they decide on. Tell the owner so before `install`, and offer to switch off the defaults that change things: `systemizer install --without streamlining,use-check,routine-failure-door,loop-builder,result-check,owner-corrections,skill-lessons`.
- **Skill.** `/systems` goes into `~/.claude/skills` for Claude Code and into `~/.agents/skills`, which the others share.
- **Session hook.** At the first session of a day in the repository it tells the agent what waits. Without one, the same is on the index and in `systemizer hints`.
- **Connector.** Lets the agent read systems, raise alerts, ask for approvals and change systems in a way that can be put back ([Connector.md](Connector.md)). It serves one systems folder for each agent: connecting again from another repository moves it there.
- **Chats.** `owner-corrections` and `skill-lessons` learn from what the owner typed. They read the chats of every agent on this computer that the table names, not only the one that runs the jobs.

## Steps only the owner can take

- **Codex** skips a new hook until it is trusted. Ask the owner to type `/hooks` in Codex and trust it, and again after an update that changes the hook.
- **Gemini CLI** uses no connector and no hook in a folder it does not trust. Ask the owner to open it once in the repository and trust the folder.
- **OpenCode** has no command that removes a connector. After `systemizer disconnect opencode`, take `systemizer` out of `mcp` in `~/.config/opencode/opencode.json`.

## Local models

A local model works through an agent that runs on it. A model server alone, such as Ollama, LM Studio, llama.cpp or vLLM, only answers text: it cannot open a file or run a command, so it cannot do a job.

1. Pick a model that can call tools, and give it a context of at least 64,000 tokens. The prompts, the register and the files behind it do not fit in the few thousand some servers start with. Ollama takes `OLLAMA_CONTEXT_LENGTH=64000`.
2. Point an agent from the list at the server, in that agent's own settings file. The timer does not see variables set in a terminal.
3. Open the agent in the repository and ask it to run `systemizer list`. When it runs the command and reads the answer, it can do the jobs.
4. Run `systemizer install --agent <name>`.

These settings were run with a server that speaks the OpenAI API. Put in the server's address and the model's name. Ollama's usual address is `http://127.0.0.1:11434/v1`, and LM Studio's is `http://127.0.0.1:1234/v1`.

OpenCode, in `~/.config/opencode/opencode.json`:

```json
{
  "model": "local/my-model",
  "provider": { "local": {
    "npm": "@ai-sdk/openai-compatible", "name": "Local", "options": { "baseURL": "http://127.0.0.1:11434/v1" },
    "models": { "my-model": { "name": "my-model" } }
  } }
}
```

Codex, in `~/.codex/config.toml`, with a server that has the Responses API:

```toml
model = "my-model"
model_provider = "local"

[model_providers.local]
name = "local"
base_url = "http://127.0.0.1:11434/v1"
wire_api = "responses"
```

Qwen Code, in `~/.qwen/settings.json`:

```json
{
  "security": { "auth": { "selectedType": "openai" } },
  "model": { "name": "my-model" }, "env": { "LOCAL_KEY": "none" },
  "modelProviders": { "openai": [
    { "id": "my-model", "name": "my-model", "envKey": "LOCAL_KEY", "baseUrl": "http://127.0.0.1:11434/v1" }
  ] }
}
```

Mistral Vibe, in `~/.vibe/config.toml`:

```toml
active_model = "my-model"

[[providers]]
name = "local"
api_base = "http://127.0.0.1:11434/v1"
api_key_env_var = ""
api_style = "openai"
backend = "generic"

[[models]]
name = "my-model"
provider = "local"
alias = "my-model"
```

Grok Build, Kimi Code and GitHub Copilot CLI also take a server of the owner's own; their documentation has the settings.

**What to expect.** A review of whole charts, a repair and a new loop are long pieces of work, and a small model gets them wrong more often than a large one. Start with `chart-review` alone, which changes no system, and read what it finds before switching on the rest:

```bash
systemizer install --agent opencode --without all
systemizer install --with index-sync,chart-review
```

An agent that reviews its own steps asks the same model for that review. A run that takes over two hours is stopped.

## Any other agent

Name the command that starts it with nobody there. It gets the prompt on standard input, or in a file whose path takes the place of `{prompt}`:

```bash
systemizer install --agent 'my-agent run --yes'
systemizer install --agent 'my-agent run --file {prompt}'
```

It has to run in the folder it is started in, read and write files there, run commands, and end with exit code 0 when it is done. Use a mode that never stops to ask.

Then give it the method and the connector by hand:

- Skills go into the folder it reads: `systemizer install <folder>`. With no skills, add a line to its instruction file: "Before building or changing anything that runs more than once, run `systemizer method` and follow it."
- Its MCP settings take the command `systemizer connector --at <folder>`.

It has no session hook, and its chats are not read.

## Add an agent to the list

Add one entry to `systemizer/constants/agents/agents.json`. The order is the order in which `install` looks for one. Run the agent's real program before writing `account` or `stand-in` in `tried`, and bring the table above in line.

| Field | What it holds |
| --- | --- |
| `slug`, `name`, `maker`, `command` | What the owner types, what they read, and the program's name |
| `home` | Its settings folder, and the variable that moves it, or null |
| `run` | What follows the command to start it with nobody there. The prompt goes in on standard input, or in the file `{prompt}`. `{kept}` is the folder Systemizer writes to outside the repository |
| `approves` | How it reviews its steps with nobody there, or null when it does not |
| `skills`, `call` | The folder it reads skills from, and how a person starts one |
| `hook` | The file, the place in it and the entry, with `{hook}` for the command. `says` is the shape its answer takes, with `{words}`; without it, the shape Claude Code uses. `note` is a step the owner has to take. Leave `hook` out when a session start cannot tell the agent anything |
| `connect`, `disconnect` | The words of its own command, with `{server}` for the connector's, or `{program}` and `{argument}`. For an agent with no such command, the file and the place in it |
| `chats` | Where its chats are, and the `form` that reads them, a function in `ChatFormService.py`. The form leaves out sessions that a program started |
| `tried` | `account`, `stand-in` or `documentation`. Say only what was done |
