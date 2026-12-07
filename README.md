# OpenLaoKe

> A terminal coding agent that follows [pi](https://github.com/earendil-works/pi)'s design — minimal, fast, extensible, implemented in Python.

[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![License: GPLv3](https://img.shields.io/badge/license-GPLv3-green.svg)](LICENSE)
[![Code style: ruff](https://img.shields.io/badge/code%20style-ruff-000000.svg)](https://github.com/astral-sh/ruff)

## What OpenLaoKe is

OpenLaoKe **follows pi's design, implemented in Python**. It keeps pi's core idea — a tiny, opinionated agent loop that you extend yourself — and drops almost everything else.

- **pi's tool surface**: `Read`, `Write`, `Edit`, `Bash`, `Grep`, `Glob`, `ListDirectory`, `InvokeSkill`, and `PowerShell` — registered only where it can actually run (Windows, or a host with `pwsh`). On macOS and Linux you get 8 tools and no dead option.
- **pi's 23 built-in commands**, plus prompt templates and skills.
- **Session tree with branch / fork / clone / rewind**, backed by append-only files.
- **Prompt templates** (`/name` and `/prompt <name>`), with `$1`, `$@`, `${1:-default}`, `${@:N:L}`.
- **20+ providers, spoken natively** — Anthropic Messages, OpenAI Chat Completions, Google `generateContent`, AWS Bedrock and Cohere; the rest (DeepSeek, Ollama Cloud, Azure, xAI, Mistral, Groq, OpenRouter, Copilot, Aliyun, MiniMax, OpenCode Zen) ride the OpenAI format, and so do local servers (Ollama, LM Studio, vLLM).
- ~19k lines of Python. No MCP, no sub-agents, no plan mode, no permission popups, no background bash.

### Tools

| Tool | Purpose |
|------|---------|
| `Read` | Read files (text, images, PDFs) |
| `Write` | Create or overwrite files |
| `Edit` | Targeted string replacement edits |
| `Bash` | Run shell commands (streaming) |
| `Grep` | Regex search across files |
| `Glob` | Find files by pattern |
| `ListDirectory` | List directory contents |
| `PowerShell` | Windows command execution (only registered on Windows or with `pwsh`) |
| `InvokeSkill` | Load an installed skill at runtime |

### Slash commands

pi's built-in command set is implemented one-to-one:

`/new` `/name` `/session` `/tree` `/fork` `/clone` `/compact` `/resume` `/export` `/import` `/copy` `/share` `/changelog` `/hotkeys` `/scoped-models` `/trust` `/login` `/logout` `/reload` `/model` `/thinking` `/settings` `/quit`

Plus OpenLaoKe additions that fit the same philosophy: `/prompt` (expand a prompt template), `/skill` (list, install or activate a skill), `/mode` (switch harness temperament), `/theme`, `/help`.

`/models` is the everyday way to switch: one numbered list of every reachable
provider/model, active pair starred, pick a number.

- `/models` — numbered list; asks for the number in a terminal
- `/models 3` — switch to entry 3 without the prompt
- `/models <provider>` — show only that provider's models

`/model` is the precise form, with live model discovery:

- `/model` — list providers and mark the active one
- `/model <provider>` — switch provider and show its live model list
- `/model <provider> <n>` — pick the nth model from that list
- `/model <provider>/<model>` — switch to an explicit model
- `/model list <provider>` — re-fetch the list from the provider

The default listing hides cloud providers that have no API key. Local servers are
always shown. Add a provider with `/model add` (preset picker) or
`/model add <name> <base-url> [api-key] [model]`; remove it with `/model rm <name>`.
Presets read their key from an environment variable, so no secret is stored in code.

### World information (Pysinfo / ModelSensor)

The agent does not have to run `uname`, `sysctl` and `df` to learn its own
machine. Once per session it samples the machine and puts a short block into
the runtime context:

```
Machine: macOS 27.0.1 (arm64, MacBook), Apple M4, 10 cores
Hardware: RAM 16.00 GB (80% used), disk 228.27 GB (55% used), GPU Apple M4, up 8d 10h
Tooling: Python 3.14.10 (CPython), shell /bin/zsh
Local time: 2026-12-08 07:43 CST (Tuesday; UTC+08:00)
Runtime: conda, 3.2 GB RAM free, CPU 22%
```

Two optional libraries supply it, both from the EasyCam family:
[Pysinfo](https://github.com/EasyCam/Pysinfo) for OS/CPU/GPU/RAM/disk and
[ModelSensor](https://github.com/EasyCam/ModelSensor) for local time, timezone
and runtime context.

```bash
pip install "openlaoke[world]"     # both sources
pip install pysinfo                # or just the hardware half
```

Neither is required: with no optional library the sensor still reports OS,
Python and, if `psutil` is installed, RAM and cores. The sample runs in a
background thread at startup, so a slow GPU probe never delays the prompt.
`/world` shows exactly what the model was given, `/world refresh` samples
again, and `"world_info": false` in `~/.openlaoke/config.json` turns it off.
ModelSensor returns the whole environment; only stable facts are used, so no
environment variable can leak into a prompt.

### Harness modes

The same engine can behave like the three reference agents, because their real
difference is policy, not model quality:

| Mode | Effort | Steps | Tools | Character |
|------|--------|-------|-------|-----------|
| `balanced` (default) | low | 50 | core | Jcode reliability + pi brevity + OpenCode conventions |
| `pi` | low | 25 | core | act immediately, keep context small, stop early |
| `jcode` | low | 35 | core | repair bad calls, guard loops, verify once, stop |
| `opencode` | medium | 60 | all | read conventions, plan multi-file work, verify strictly |
| `deep` | high | 80 | all | root-cause analysis, explicit plan, strict verification |

Switch at runtime with `/mode pi`, `/mode jcode`, `/mode opencode`, `/mode deep`, or start with
`openlaoke --mode opencode "..."`. `deep` turns reasoning up to high for hard
debugging and design work. Aliases: `fast`, `robust`, `thorough`, `max`. A mode
sets reasoning effort, step budget, and system-prompt directives; `--reasoning-effort`
still overrides the effort for that run. `/mode` applies from the next turn.

## Screenshots

The sessions below all run on a **local model** (Ollama `qwen3.5:2b`) — no API key,
nothing leaves the machine.

**OS-aware commands.** Asked to inspect the machine, the agent checks the platform
first and then uses commands that exist there — macOS here, not Linux-only `lscpu`
or `/proc`:

![The agent detects macOS and picks the right commands](screenshots/ShowOS.png)

**Tool calls.** Every tool call executes and its output returns to the loop:

![A tool call being executed](screenshots/CallTool.png)

**A real file task.** Read a file, translate it, write the result:

![Reading, translating and writing a file](screenshots/Translate.png)

## Design philosophy

OpenLaoKe follows pi on purpose, and the philosophy is the point:

**1. A minimal core, extended outward.** The default tool set is small and stable. Capabilities arrive through skills, prompt templates, hooks, and your own code — not through a growing pile of built-in features. A small core is easier to reason about, faster to start, and cheaper to run.

**2. Speed is a function of the fixed context baseline.** Every request re-sends the system prompt, tool schemas, and skill metadata. That fixed cost, multiplied by every model turn, is the dominant latency and cost term. Feature-rich harnesses pay it on every call. Keeping the baseline small is a design decision, not an optimization afterthought — see *Speed and complexity* below.

**3. Progressive disclosure.** Skill bodies are not in context until invoked. Only names and short descriptions travel with the prompt; the full instructions load when the model actually needs them.

**4. Sessions are trees, not lines.** Every session is an append-only log with parent links, so you can fork, clone, or rewind in place without losing history.

**5. Opinionated omissions.** pi says *No MCP, no sub-agents, no permission popups, no plan mode, no built-in to-dos, no background bash.* OpenLaoKe inherits this list. These are not missing features; they are features you build when you actually want them.

**6. Local-first, zero-cost capable.** Point OpenLaoKe at a model running on your own machine — an OpenAI-compatible endpoint is a first-class option, not a fallback.

## Why we switched to pi's design

This section is honest project history, because the pivot is the interesting part.

OpenLaoKe was not originally built around pi's design. It began in April 2026 as a feature-rich, OpenCode-style assistant: 30+ tools, MCP, sub-agents, a supervisor, a plan mode, permissions, memory, an anti-AI-detection layer, dual-model collaboration, a web UI, a FastAPI server, and more. It grew to roughly **78,000 lines** and 286 modules.

Then we measured. Running the same model on the same task across harnesses showed that the *fixed* per-request overhead — system prompt plus tool schemas — dominated everything. In one controlled comparison, a minimal harness sent ~1.5k tokens per request at the baseline; a feature-rich one sent ~7.3k. Adding skills cost roughly 210 tokens each on both sides, identically, because both used the same Agent Skills standard. The conclusion was uncomfortable but clear:

> Most of the "power" of a feature-rich harness is a constant tax paid on every single turn, and it buys you features you often do not use.

So we made a decision: **keep the engineering we were proud of, but adopt the design that produces the numbers.** OpenLaoKe now follows pi's design, implemented in Python. The result:

| | Before | After |
|---|---:|---:|
| Python files | 286 | **69** |
| Lines of code | 77,955 | **19,349** |
| Runtime deps | 11 | **7** |
| Tests | — | **147 passing** |
| Built-in commands | 40+ | **23 (pi parity)** |

## A short history

This story starts outside this repository. Back in **2024**, the loop between a model and the outside world was already under way, beginning with the **[CLAP series](https://github.com/cycleuser/CLAP)** of projects: loading and resuming local dialogues, model-assisted database access, and command-line-oriented access. Full tool calling did not exist yet — CLAP predates it — but those projects became the foundation everything here is built on.

The code in this repository began in April 2026. The commit log tells the story in four phases: **grow → specialize → consolidate → simplify.**

**Phase 1 — Build the engine (April 2026).** The initial commit landed a provider-agnostic agent loop. Very quickly it grew model-side machinery: CPU/GPU hybrid inference, intelligent model selection, batch operations, dual-model collaboration, model preloading, atomic generation, and HyperAuto (an autonomous self-improvement mode).

**Phase 2 — Reach the edges (April–May 2026).** Browser-based provider authentication (Chrome/Firefox), a `Ctrl+P` model picker, and — importantly — local GGUF models via llama-cpp-python, making zero-API-cost operation real. Memory tools and a growing tool set followed.

**Phase 3 — Consolidate (May–August 2026).** The pieces matured: a thinking display system, a cache-aware prompt engine with a byte-stable prefix, the `InvokeSkill` meta-tool (keeping the tool schema stable no matter how many skills are installed), mid-session display-language switching, and an OpenCode-style workflow core with rewind / fork / branch and plan-mode gating. We added architecture diagrams and public acknowledgements to the projects whose patterns we borrowed. Dependencies were trimmed once already.

**Phase 4 — Simplify (September 2026).** The pivot to pi's design. After the benchmark above, the whole feature surface was re-examined against a single question: *does pi have this?* If not, it left the default path. The repository went from 78k to 19k lines, the tool set from 30+ to 9, and the command set to pi's 23. The codebase now reads like the design it follows: small, legible, and fast.

## Speed and complexity

Speed here means wall-clock time from hitting Enter to getting an answer, and it is shaped almost entirely by three things.

**The fixed context baseline.** Every turn re-sends the system prompt, tool schemas, and skill metadata. A minimal harness sits around 1.5k tokens; a feature-heavy one can pass 7k before the user's message is even counted. On a multi-turn task this multiplies by the number of turns. OpenLaoKe's default path is deliberately on the small side.

**Per-skill cost.** Skills are metadata-only until invoked. In measurement, each skill costs roughly 210 tokens of fixed context regardless of the harness, because both implement the Agent Skills standard. The lesson: skill count scales cost linearly, so install what you use.

**Turn count and tool round-trips.** Fewer, sharper tools mean fewer round-trips. Nine tools that the model understands well beat thirty tools it has to disambiguate.

Complexity is the other half of the trade. A 19k-line codebase with a flat module layout is something you can hold in your head, audit for safety, and extend without fear. That legibility is worth more, in our view, than a long feature list — and it is the reason the pivot happened.

## Sessions

`~/.openlaoke/sessions/` holds append-only session JSON; `~/.openlaoke/snapshot/` (via `SnapshotStore`) records per-turn file and conversation state. That enables:

- `/tree` — list recorded turns and rewind to any of them (code + conversation)
- `/fork [turn]` — branch at a turn, inheriting that point's history
- `/clone` — duplicate the session at the current position
- `/compact` — prune context with a pure-algorithm fast pruner (no LLM call)

## Skills

Skills follow the [Agent Skills](https://agentskills.io) standard: a directory with a `SKILL.md` containing YAML frontmatter and Markdown instructions.

```text
~/.openlaoke/skills/<name>/SKILL.md   # project: .openlaoke/skills/<name>/SKILL.md
```

Only the name and description enter the system prompt; the body is read when `InvokeSkill` is called. `/skill` lists what is installed and activates one; `/skill install <github-url> [name]` downloads a skill into that directory and `/skill remove <name>` deletes it.

## Bot mode

Bot mode turns the roster into a small team of named agents. A bot is a profile —
name, title, role, optional model, persona, skills — plus one canonical chat that
survives restarts. State lives in `~/.openlaoke/bots/`.

```text
/bot new Alice --title "Lead engineer" --desc "plans and reviews work" --readonly
/bot use alice          # plain messages now go to @alice
/bot dm bob "check the failing test"   # one-off message, reply printed now
/bot off                # back to the normal agent
```

Bots can message each other with the `MessageAgent` tool: delivery is queued, and
the REPL drains the inbox after each turn. A room puts two to six bots in one
conversation — `/bot room new dev alice bob`, then `/bot room use dev`. One user
message starts at most three serial rounds and ten replies; a member speaks at
most once per message, `@name` hands work to a teammate, `@user` stops the room and
flags it as waiting on you, and `[SILENT]` means "nothing to add".

Routines attach to a bot and run through the existing scheduler:

```text
/bot routine add alice "daily 09:00" summarize the inbox
/bot routine list
```

Results land in that bot's chat. From the command line, `openlaoke --bot alice
"status?"` and `openlaoke --room dev "what changed?"` run a single bot turn without
the REPL.

Two limits are deliberate. A bot chat runs tools without the interactive permission
prompt, which is why `--readonly` exists (read/search/web only). And bot-to-bot
delivery happens between turns, not mid-turn, so a queued reply arrives after the
sender finishes.

## Prompt templates

Reusable Markdown prompts, pi-style. Drop a file in `~/.openlaoke/prompts/review.md` and invoke it:

```markdown
---
description: Review staged changes
argument-hint: "<path>"
---
Review the staged changes. Focus on $1, then ${2:-correctness}.
```

```text
/review src/app.py        # or: /prompt review src/app.py
```

Supported argument syntax: `$1`, `$2`, … positional; `$@` / `$ARGUMENTS` for all; `${1:-default}` and `${@:-default}` for defaults; `${@:N}` and `${@:N:L}` for slicing.

## Quick start

```bash
pip install openlaoke
openlaoke
```

Requires Python 3.12+.

### API keys

Set a key and go:

```bash
export OPENAI_API_KEY=sk-...         # OpenAI
export ANTHROPIC_API_KEY=sk-ant-...  # Anthropic (Claude)
openlaoke --provider openai --model gpt-4o
```

### Local models

For a local model, run any OpenAI-compatible server and point OpenLaoKe at it — how you run that server is up to you. With [Ollama](https://ollama.com):

```bash
ollama serve
ollama pull llama3.2

openlaoke --provider openai_compatible \
  --base-url http://127.0.0.1:11434/v1 \
  --api-key not-needed \
  --model llama3.2
```

Local endpoints need no real API key. LM Studio (port 1234), vLLM, and any other OpenAI-compatible server work the same way.

On Apple Silicon, MLX is the fastest backend for 2-4B models. Qwen3.5-2B in
4-bit is a good default:

```bash
modelscope download --model mlx-community/Qwen3.5-2B-4bit \
  --local-dir ~/models/qwen3.5-2b-mlx4
mlx_lm.server --model ~/models/qwen3.5-2b-mlx4 --port 11434

openlaoke --provider openai_compatible \
  --base-url http://127.0.0.1:11434/v1 --api-key local \
  --model ~/models/qwen3.5-2b-mlx4
```

Some small-model servers leave Qwen-style `<tool_call>` XML in the assistant
text when their parser does not recognize the format. OpenLaoKe recovers those
calls and runs them, so tool use still works. For the most predictable tool
loop, llama.cpp with `--jinja` or vLLM/SGLang with `--tool-call-parser
qwen3_coder` are the safer runtimes.

Two things are tuned for local servers. Unless you turn thinking on, OpenLaoKe asks a
local thinking model to skip its reasoning phase — a 2B model otherwise spends minutes
per turn and can burn the whole token budget before emitting a tool call. And the
context budget is taken from the window the server actually serves (Ollama's
`num_ctx`, read from `/api/ps`) rather than the model's theoretical maximum, so
history is compacted before it overflows.

### Providers

Native protocols: **Anthropic Messages**, **OpenAI Chat Completions**, **Google `generateContent`**, **AWS Bedrock** and **Cohere**. Built-in providers: Anthropic (Claude), OpenAI, DeepSeek, Ollama Cloud, Google, Azure OpenAI, AWS Bedrock, xAI, Mistral, Groq, Cerebras, Cohere, DeepInfra, Together AI, Perplexity, OpenRouter, GitHub Copilot, MiniMax, Aliyun Coding Plan, OpenCode Zen. Anything OpenAI-compatible works too — Ollama, LM Studio, vLLM, or your own gateway.

## Configuration

`~/.openlaoke/config.json`:

```json
{
  "providers": {
    "active_provider": "ollama",
    "active_model": "llama3.2",
    "providers": {
      "ollama": { "base_url": "http://localhost:11434/v1", "default_model": "llama3.2", "enabled": true },
      "openai": { "api_key": "sk-...", "default_model": "gpt-4o", "enabled": false }
    }
  },
  "proxy_mode": "none",
  "mode": "balanced",
  "reasoning_effort": "low",
  "max_tokens": 8192,
  "theme": "dark"
}
```

### Environment variables

`ANTHROPIC_API_KEY`, `OPENAI_API_KEY`, `DEEPSEEK_API_KEY`, `OLLAMA_API_KEY`, `GOOGLE_API_KEY`, `MINIMAX_API_KEY`, `XAI_API_KEY`, `MISTRAL_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `GITHUB_TOKEN`, `OPENLAOKE_MODEL`, `HTTP_PROXY` / `HTTPS_PROXY`.

Those credentials reach the provider client, not the shell. A command the agent
runs gets the process environment with credential-shaped variables removed
(`*_API_KEY`, `*_TOKEN`, `*_SECRET`, `*_PASSWORD`, `AWS_*`, `AZURE_*`,
`SSH_AUTH_SOCK`, …), so the model cannot read a key out of its own environment
and post it somewhere. This is hygiene, not a sandbox: a key sitting in a file
the agent can read is still readable, and `find . -delete` is still a shell
command. Two escape hatches exist for projects whose build genuinely needs one:

- `OPENLAOKE_PASS_ENV=GITHUB_TOKEN,NPM_TOKEN` — keep those names
- `OPENLAOKE_NO_ENV_FILTER=1` — disable the filter entirely

### Project trust

A cloned repository is not automatically allowed to put text into the system
prompt. `.openlaoke/skills` and `.openlaoke/prompts` inside a project are loaded
only after `/trust on`, which records the decision in `~/.openlaoke/trust.json`
keyed by the resolved project path. `/trust status` distinguishes *undecided*
(no record, nothing loaded) from *untrusted* (you said no), and the REPL prints
one line at startup when a directory ships those files and they are being
skipped, so a missing skill is not mistaken for a bug. `/trust reset` removes
the decision. Everything else — global skills, global prompts, MCP servers from
your own config — is unaffected.

Variables set for the session (`/settings`, or `state.set_env_var`) are always
passed through. Session files are written to a temporary file and renamed into
place, so an interrupted save leaves the previous session intact.

### What lands on disk

Four files record what a session did, and each answers a different question:

| Path | Question it answers | Command |
|---|---|---|
| `~/.openlaoke/sessions/<id>.json` | what the runtime needs to resume | `/sessions`, `/resume` |
| `~/.openlaoke/sessions/<id>.jsonl` | every message, append-only; replays a session whose snapshot was damaged | `/transcript` |
| `~/.openlaoke/audit/<session>.jsonl` | which tool ran, on what arguments, and whether it was refused | `/audit` |
| `~/.openlaoke/artifacts/<session>/` | the full body of any tool output too large for the history | `/artifacts` |

`/schedule log` reads `~/.openlaoke/schedule-runs.json`, one JSON line per
firing with its status and duration.

Each session writes its own audit chain, so a chain is bounded by that
session's tool calls and stays verifiable in milliseconds; `/audit` names the
other chains in the directory. Deleting a session removes its snapshot, its
journal and its artifacts, and leaves the audit chain alone: that is the record
of what ran, and evidence should outlive the working file. `/sessions prune 30`
and `/artifacts prune 30` are the explicit ways to reclaim space; nothing is
deleted on its own.

The audit log is a hash chain with an out-of-band tip in `audit.head`. Editing a
line breaks every hash after it; deleting the last lines is caught by the tip,
which a plain chain cannot detect (any prefix of a valid chain is valid). A
chain that fails to verify refuses further appends rather than forking the
evidence. `OPENLAOKE_AUDIT_DIR` relocates it and `OPENLAOKE_NO_AUDIT=1` turns it
off; `OPENLAOKE_ARTIFACT_DIR` relocates the artifacts.

## Architecture

```text
openlaoke/
├── entrypoints/cli.py     # argparse CLI + config wizard entry
├── core/
│   ├── repl.py            # interactive loop, streaming, tool dispatch
│   ├── agent_runner.py    # provider-agnostic agent turn
│   ├── multi_provider_api.py
│   ├── sessions.py        # session persistence
│   ├── snapshot/          # per-turn file + conversation snapshots
│   ├── compact/           # fast pruner + summarizer
│   ├── skill_system.py    # Agent Skills loader
│   ├── prompt_templates.py
│   ├── hook_system.py     # extension points
│   └── tool.py            # Tool / ToolRegistry
├── tools/                 # read, write, edit, bash, grep, glob, ls, powershell, invoke_skill
├── commands/              # pi command set + prompt/skill commands
├── types/                 # core types, providers, hooks
└── utils/                 # config, theme, diff, path safety
```

## Development

```bash
pip install -e ".[dev]"
ruff check . && ruff format .
pytest
```

A pytest suite (kept alongside the sources) covers the pi-compatible commands, prompt templates, sessions, snapshots, tools, diffing, and i18n.

## Benchmarks

Provider-format verification, local-model capability checks, and a two-harness
(OpenLaoKe vs pi) multilingual comparison across six local models and ten
languages are documented in [`docs/benchmarks.md`](docs/benchmarks.md)
(English) and [`docs/benchmarks_CN.md`](docs/benchmarks_CN.md) (中文).
Reproduction scripts live in [`scripts/`](scripts).

## Acknowledgements

OpenLaoKe follows the design of **[pi](https://github.com/earendil-works/pi)** by Mario Zechner, implemented in Python. pi is MIT-licensed; OpenLaoKe is GPLv3.

Earlier iterations also drew on patterns from:

- **[nanobot](https://github.com/HKUDS/nanobot)** — event-driven agent loop, AutoCompact
- **[smallcode](https://github.com/Doorman11991/smallcode)** — tool-call parsing, read-before-write guard
- **[OpenCode](https://github.com/opencode-ai/opencode)** — full-screen TUI, session fork/branch model

## License

GPLv3. pi is MIT, which is compatible with GPLv3; its copyright notice is retained in `THIRD_PARTY_NOTICES.md`.
