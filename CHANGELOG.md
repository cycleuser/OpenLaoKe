# Changelog

All notable changes to OpenLaoKe will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.52] - 2026-12-08

### Added
- **GitHub Actions CI** (`.github/workflows/ci.yml`): ruff and pytest on Python
  3.12, 3.13 and 3.14 for every push and pull request.
- **Headless runs finish the way interactive ones do** (`core/engine.py`): the
  tool-round budget and the empty-answer fallback that ask a local model for a
  final answer now exist in `run_loop` too, not only in the REPL.

### Changed
- **`local_reasoning_effort` is validated** (`utils/config.py`): only `none`,
  `low`, `medium` and `high` survive a load; anything else falls back to the
  default instead of being forwarded to the server.
- Python 3.14 is listed in the package classifiers.
- The PDF generators resolve the repository root from their own location
  instead of an absolute path under one user's home.
- Benchmark docs describe the private endpoint generically rather than naming
  the host.

### Fixed
- The two benchmark scripts now pass `ruff check .`: a stray import, an import
  placed below a dataclass, and a loop lambda that captured the wrong variable.

## [0.1.51] - 2026-12-08

### Removed
- **Private CycleUser endpoints are no longer provider presets**
  (`core/provider_presets.py`): `cycleuser-llm`, `cycleuser-ai`,
  `cycleuser-work` and `cycleuser-work-gemma` are gone from the setup wizard and
  `/model add`. Private endpoints belong in a user's own
  `~/.openlaoke/config.json`, not in the package defaults. A config that already
  contains those provider entries keeps working; nothing is deleted from it.

## [0.1.50] - 2026-12-08

### Added
- **Terminal markdown tables** (`utils/markdown_render.py`): GFM pipe tables are
  parsed and drawn with `rich.table` — a header rule, aligned columns, CJK widths
  measured in cells, and cells folding to the terminal width. Prose and code stay
  on rich's Markdown renderer. The headless `-y` path renders the same way.
- **Optional local GGUF helper** (`scripts/local_gguf.py`, `docs/local-gguf.md`):
  downloads a GGUF from ModelScope with resumable transfers, serves it with
  `llama-server`, and registers the endpoint as an OpenAI-compatible local
  provider. `--file` serves an existing `.gguf` without touching the network.
  Standard library only: OpenLaoKe never imports it and never probes for
  llama.cpp at startup.
- **`local_reasoning_effort`** (`types/providers.py`, `utils/config.py`): a
  per-provider override for the effort sent to local endpoints. LFM3's
  thinkclose build answers directly with `none`, while its imend build returns
  an empty reply with the same value, so the choice belongs in config.

### Changed
- **Thinking stays hidden until asked** (`core/state.py`, `core/repl.py`):
  display defaults to off and prints nothing at all — no summary line, no
  "hidden characters" note. `Ctrl+G` toggles both directions; `/thinking
  on|off|show` still works.
- **Local turns end with an answer** (`core/repl.py`): when a local model hits
  the tool-call ceiling, returns empty text, or runs past its tool-round budget,
  the loop asks for a final answer with tools removed instead of breaking
  silently mid-turn.
- `--thinking-budget` is now applied before the session config is built, so it
  actually reaches the request.

### Fixed
- **Read-only macOS commands were "unrecognised"**
  (`utils/permissions/command_risk.py`): `sysctl`, `sw_vers`,
  `system_profiler`, `vm_stat`, `ioreg`, `uptime`, `ps`, `top`, `htop` and
  friends now classify as safe; `sysctl -w` still needs confirmation.
- **An empty answer no longer pastes the reasoning** (`core/repl.py`): with
  thinking hidden, a response with no text prints nothing instead of showing the
  chain of thought as if it were the answer.

## [0.1.49] - 2026-12-08

### Added
- **World information from Pysinfo and ModelSensor** (`core/world_sensor.py`,
  `core/repl.py`): once per session the agent is given a short block describing
  its machine — OS, CPU, cores, RAM, disk, GPUs, uptime, Python, shell, local
  time with timezone, and whether it runs under conda or docker. Before this it
  learned the same facts by running `uname`/`sysctl`/`df` on the first turn of
  every session, if at all. Both `pysinfo` (EasyCam/Pysinfo) and `modelsensor`
  (EasyCam/ModelSensor) are used when installed and are declared as the
  optional extra `openlaoke[world]`; with neither installed the sensor falls
  back to `platform` plus `psutil`. The sample runs in a background thread, so
  a slow GPU probe never delays the prompt; it is cached and refreshed on a TTL.
  ModelSensor returns `os.environ` in its payload — only stable fields are
  copied, so no secret can reach a prompt.
- **`/world`** (`commands/base.py`): shows exactly the block the model was
  given, `/world refresh` samples again, and a missing sensor explains the
  `world_info` switch.
- **`world_info` config flag** (`utils/config.py`, `core/state.py`): default on,
  persisted, and wired from the CLI into the session.

## [0.1.48] - 2026-12-08

### Fixed
- **The model was never told which model it is** (`core/multi_provider_api.py`):
  the runtime context block — date, current model, working directory, git
  branch, memory digest, small-model guidance, background-task notices — was
  assembled as a user turn marked `system_injected` and then dropped by both
  message converters before the request went out. The comment said it
  "travels separately", but nothing else carried it, so every OpenAI-compatible
  and Anthropic session ran without it: asked "which model are you", a session
  on `halogen-flash-v2` answered `claude-opus-4-8`, and another answered
  `kapi-mate`, both invented. The block now stays in the conversation as a user
  turn; `enforce_role_alternation` merges it into the neighbouring user message,
  so the provider still sees legal alternation. Cache markers still skip it.

## [0.1.47] - 2026-12-08

### Added
- **`/models` is its own command, and it is a number** (`commands/base.py`):
  `/models` lists every reachable provider/model as one numbered list, with the
  active pair starred and display labels shown, and asks for a number in a
  terminal; `/models 3` switches without the prompt, `/models work` narrows the
  list to one provider. `/model <provider>/<model>` still works for scripts.
  `/models` used to be only an alias of `/model`, which meant the everyday move
  ("just pick a model") needed a model id with a slash in it.
- **The model is named in the prompt** (`core/system_prompt.py`): the
  environment block now carries `Model: <id>`, so the agent can answer "which
  model are you" instead of hedging.
- **README documents `/models`** (`README.md`, `README_CN.md`): the numbered
  picker comes first, `/model` stays as the precise form.

### Fixed
- **A quoted pipe is an argument, not a pipe** (`utils/permissions/command_risk.py`):
  the classifier split on `|`, `;`, `&&` and newlines without looking at
  quoting, so `jq '.providers | keys'` became two commands, the second one
  called `keys`, and the whole call was refused as "unrecognised command". The
  split (and redirect scanning) now runs over a copy with quoted spans masked;
  command substitution is still detected inside double quotes but no longer
  inside single quotes, where it is literal text.
- **Inline code says why it needs a justification**
  (`utils/permissions/command_risk.py`): `python3 -c '…'` and `node -e '…'`
  report "runs inline code" instead of "unrecognised command", which is what a
  model needs to re-issue the call with a justification. Read-only commands
  `printenv`, `id`, `df`, `file`, `diff`, `cmp`, `xxd`, `base64`, `column`,
  `od`, `strings`, `shasum`, `nl`, `cut`, `tr`, `seq`, `realpath` and friends
  join the safe list.
- **`~` means home in every tool path** (`utils/path_safety.py`):
  `~/.openlaoke/config.json` was joined onto the working directory and looked
  for in `<cwd>/~/.openlaoke/`, so Grep said "Directory not found" at a path
  nobody asked for.
- **Credential stores are refused to read tools** (`utils/path_safety.py`):
  `~/.ssh`, `~/.aws`, `~/.gnupg`, `~/.netrc`, `~/.kube` and the gcloud/gh
  config directories are declined with a reason. A directory listing was
  harmless, their contents are not.
- **A saved default model the endpoint no longer serves is repaired**
  (`utils/config.py`): `default_model: halogen` next to
  `models: [halogen-flash-v2]` kept sending a retired id every turn. When the
  saved model list does not contain the saved default, the first listed model
  wins and the change is logged.
- **The test suite no longer writes the developer's real config**
  (`tests/conftest.py`): a wizard/bot test that called `save_config` without
  redirecting the path rewrote `~/.openlaoke/config.json` with its fixture
  providers, leaving `active_provider: main` on a machine that has no such
  provider. An autouse fixture now points `CONFIG_DIR`/`CONFIG_PATH` at
  `tmp_path`.
- **`/search` searched the user's real sessions when pointed elsewhere**
  (`core/session_index.py`): `sessions_dir` was bound at import, so a caller
  (and the test) that redirected the search still read `~/.openlaoke/sessions`.
- **CycleUser presets match today's endpoints**
  (`core/provider_presets.py`): `cycleuser-llm` is `halogen-flash-v2`,
  `cycleuser-ai` is `qwen4-35b-a3b-abliterated-iq4-xs`, `cycleuser-work` is
  `qwen4-35b-a3b-strata`, and `cycleuser-work-gemma` covers
  `gemma-4-26b-a4b-ud-q3_k_m`, which has its own key and so needs its own
  entry. The retired `cycleuser-try` preset is gone, and a stale wizard key no
  longer raises on startup.

### Changed
- **The journal records the session it actually belongs to** (`core/state.py`):
  the header is written on the first append from the id captured when the
  transcript was constructed, but `SessionManager` creates the state (which
  generates an id) and only then overwrites `session_id` with the one read from
  the file. Every resumed snapshot that predates journals therefore journalled a
  generated id, so the journal and the snapshot disagreed about who they were.
  `AppState._journal()` now copies `session_id`, `cwd` and model onto the
  transcript before appending.
- **`/transcript` shows the header** (`commands/base.py`): it printed the
  health line and the records but reused the header as a discarded variable, so
  the session id, working directory, model and start time in the file were
  never shown.
- **Each session writes its own audit chain** (`core/audit.py`): one global
  `audit.jsonl` grew with every session ever run, and an append is only O(1)
  while this process holds the tip cache — any other process writing to the same
  file turned the next tool call into a full re-validation of the whole chain.
  The chain is now `<session_id>.jsonl`, bounded by that session's tool calls.
  `/audit` still shows the tip, and names how many other chains are in the
  directory.
- **Deleting a session deletes its data** (`core/sessions.py`): the journal and
  the artifact directory were left behind, so the conversation survived a delete
  and `/sessions` kept listing it. Both go now; audit chains stay, because they
  are the record of what ran.
- **`/sessions` lists journal-only sessions** (`core/sessions.py`): a session
  whose snapshot is damaged could only be recovered by someone who already knew
  its id. It is now listed with "(journal only)" and `/resume` says its messages
  will be replayed.
- **The prompt's memory index follows the same rules as retrieval**
  (`core/repl.py`): it used `recent()`, so a superseded note kept being named
  every turn and a user note sat below an agent note. It uses
  `MemoryStore.index_entries()` now and marks authority.

### Added
- **Money and disk limits for an unattended run, both switchable off**
  (`core/insomnia.py`, `core/repl.py`, `commands/base.py`): the mode had no
  ceiling at all, which is the wrong default for something that runs while you
  sleep. Two limits are on now. The cost cap (`insomnia_max_cost`, $10 by
  default) is checked after **every** iteration, not only between tasks: a single
  task can loop over hundreds of tool calls, and a per-task check would let the
  overshoot be the size of the most expensive task. On hitting it the turn stops,
  the task goes back in the queue instead of being counted as done or failed
  (its attempt is refunded only if it never started), and the event is logged.
  The artifact window is `insomnia_artifact_hours`, **three hours by default**,
  and age is only half the test: a file is deleted only when the live history no
  longer names it, because a pointer's rendered text carries its full path and a
  message that survived trimming is the only thing that can still reach the file.
  That is what lets the window be this short without losing evidence the model
  could still be asked about, and it is also why only this session's directory is
  touched: another session's pointers belong to a session that is not running,
  and `/artifacts prune` is the command that decides their fate. Pruning runs at
  most every ten minutes. `/insomnia cost <usd|off>` and `/insomnia hours <n|off>`
  set or lift each limit; `off` (or `0`) means unlimited, and raising the cap
  mid-run takes effect because the check recomputes instead of latching.
  `/insomnia` shows the cap, what this session has spent, and the retention.
- **A working unattended mode and `/insomnia`** (`core/insomnia.py`, `core/repl.py`,
  `commands/base.py`): the state fields, the banner and the localized strings
  existed, and nothing read them. Insomnia mode printed "Mode: Insomnia" and
  then behaved exactly like a normal session: one turn per keystroke, stopped at
  the harness mode's 25-80 steps, and a single provider error ended the run. It
  now does the four things a run of hours or days needs. `insomnia_max_iterations`
  (1000 by default) is the turn budget instead of the mode's; a typed
  `--max-steps` still wins. The queue drains on its own, one task after another,
  without asking for input, and one task's failure does not abandon the rest. A
  failed turn is retried with exponential backoff (15s, 30s, ... capped at 10
  minutes) up to `insomnia_max_retries`, because a rate limit at 03:00 with
  nobody at the keyboard used to be the end of the shift. The live history is
  trimmed at a user-message boundary once it passes 400 messages, since the
  snapshot is rewritten on every save and an untrimmed run writes an ever-growing
  file forever; the cut never leaves a dangling tool_call_id, and the first
  message survives so the model keeps its reason for working. Every step, retry,
  failure and trim appends one JSONL line to `~/.openlaoke/insomnia/<session>.log`
  (rotated at 1 MB, and a log that cannot be written never stops the run), and
  `/insomnia [on|off|add|list|clear|log]` drives it. A resumed session whose
  queue still has tasks starts draining immediately, and while a schedule is
  still going to fire the drain stays awake for it: a reminder due at 03:00
  starts a turn instead of waiting for someone to press enter, and the run only
  idles when this process actually started a scheduler with entries left.
- **`prune_artifacts()` can protect live sessions** (`core/tool_output_store.py`):
  `/artifacts prune` deletes by age, and a session still running can have
  artifacts older than the cutoff while its history still points at them. A
  pointer to a deleted file is worse than a stale file taking up space. The
  running session is passed as `keep_sessions`, matched on the sanitised
  directory name.
- **`/artifacts`** (`core/tool_output_store.py`): lists the stored tool-output
  files per session with sizes, and `/artifacts prune 30` deletes the ones older
  than 30 days. Nothing pruned them before, and every oversized result writes
  one.
- **`/sessions prune [days]`** (`commands/base.py`): `cleanup_old_sessions()`
  existed but nothing called it. Deleting sessions stays an explicit command,
  never something that happens on its own.
- **A turn now ends with the harness's account of what failed** (`core/repl.py`):
  failed tool calls are collected per turn and printed after the model's closing
  message ("3 tool call(s) failed this turn: …"), capped at five distinct
  errors. The closing message is the model's own account of the turn, and a
  cheerful "done" after three failed edits reads as success; this block is
  printed by the harness, so it cannot be summarised away.
- **Hash-chained audit log and `/audit`** (`core/audit.py`): every tool request,
  result and refusal appends one line that commits to the previous one, so an
  edited entry breaks the chain. The chain alone cannot notice *deletion* (any
  prefix of a valid chain is valid), so `audit.head` records the tip out of band
  and the two are cross-checked. A chain that does not verify refuses further
  appends instead of forking the evidence. Arguments are summarised with
  credential-looking keys redacted and bodies truncated, so the log answers
  "what ran" without becoming a second copy of every file read. Disable with
  `OPENLAOKE_NO_AUDIT=1`, relocate with `OPENLAOKE_AUDIT_DIR`.
- **Append-only session journal and `/transcript`** (`core/transcript.py`): the
  snapshot (`<id>.json`) is still rewritten on every save and is still what the
  runtime loads, but each committed message now also appends one JSON line to
  `<id>.jsonl`. A truncated snapshot is recovered by replaying the journal
  instead of returning nothing, a half-written final line is skipped as the
  expected crash artefact, and damage anywhere else is reported rather than
  quietly accepted.
- **Oversized tool output is kept, not dropped** (`core/tool_output_store.py`):
  a result over the history cap is written under
  `~/.openlaoke/artifacts/<session>/` and replaced by a pointer (path, sha256,
  size, head and tail). The model can `Read` or `Grep` the file for the middle
  instead of re-running an unreproducible command. The artifact counter
  continues from what is on disk (a per-process 001 would overwrite evidence an
  earlier pointer cites) and the filename carries the content digest.
- **Memory authority and supersession** (`core/memory_store.py`): notes carry an
  `authority` (`user` > `project` > `agent` > `imported`) and a `supersedes`
  list. Retrieval groups by authority before BM25 score, so a note the user
  typed is not pushed out by an agent note that merely repeats the query, and a
  superseded note stops being retrieved while staying on disk. The Memory tool
  can only write `agent` notes; `remember` with `supersedes=[id]` records the
  replacement, and `/memory remember <text>` is the one path that writes a
  `user` note.
- **`/schedule log`** (`core/scheduler.py`): every firing appends a JSONL record
  (entry, start time, status, detail, duration) beside `schedule.json`.
  `runs: 12` with no history hid the fact that twelve runs had failed; the log
  rotates at 500 records / 256 KB instead of growing forever.
- **`/history` and `/restore`** (`commands/base.py`, `utils/file_history.py`):
  about to touch, but nothing could read those snapshots back. `/history` lists
  the files that have them and `/history <path>` shows one file's versions;
  `/restore <path> [version]` writes a version back (latest by default). `/tree`
  still covers undo inside a session, this covers undo across sessions.
- **`core/file_state.py`**: a per-session record of which files the model has
  actually read. `Read` fills it and `Write` consults it; both sides looked for a
  `ToolContext.file_state` that no caller ever created, so the read-before-write
  note below never fired.
- **`/skill install` and `/skill remove`** (`commands/skill_commands.py`):
  `core/skill_installer.py` could download skills from a GitHub repository, a
  `skills/` directory scan or an OpenCode-style `index.json`, but the refactor
  that trimmed `/skill` down to list/activate left all 232 lines unreachable.
  `/skill install <github-url> [name]` installs and rescans the registry,
  `/skill remove <name>` deletes a skill, and a download that lands but cannot
  be loaded is reported instead of being called a success.

### Changed
- **One failing scheduled command no longer stops the scheduler**
  (`core/repl.py`): an exception from `run_bash` propagated out of
  `_scheduler_loop`, ending it, so every later schedule silently stopped firing.
  The failure is now recorded in the run history and reported, and the loop
  continues.
- **The system prompt is assembled from tiered blocks**
  (`core/prompt_budget.py`, `core/system_prompt.py`): when a token budget is
  supplied, `required` blocks (the rules, the mode, the user's own instructions,
  active skills, the language directive) are always kept and only `optional`
  ones (context, environment) are dropped, in priority order. Previously a
  prompt that had to shrink would have lost whatever happened to come last. The
  non-interactive run passes a budget derived from the resolved context window.
- **`build_system_prompt()` takes `max_tokens`** (`core/system_prompt.py`): with
  no budget it behaves exactly as before, so existing callers and the frozen
  REPL prompt are unaffected.
- **Shell commands no longer inherit credentials** (`core/state.py`,
  `utils/security.py`): a tool subprocess was handed `os.environ.copy()`, so
  `curl -d "$ANTHROPIC_API_KEY" https://…` needed no trick to work. Names that
  look like credentials (`*_API_KEY`, `*_TOKEN`, `*_SECRET`, `*_PASSWORD`,
  `AWS_*`, `AZURE_*`, `SSH_AUTH_SOCK`, …) are dropped now;
  `OPENLAOKE_PASS_ENV=NAME,…` keeps individual names and
  `OPENLAOKE_NO_ENV_FILTER=1` disables the filter. Provider keys still reach the
  API client, which reads `os.environ` directly.
- **`split_argv()` returns two values, not three** (`entrypoints/cli.py`): the
  third was a subcommand that no caller ever read and no token could ever match
  because the set it was compared against was empty.
- **Overwriting a file the model has not read now warns instead of failing**
  (`tools/write_tool.py`): the write completes and the result adds "the file
  already existed and had not been read this session". Refusing the write was
  measured against LFM3-1.7B, which accepted the refusal, never retried and told
  the user the file had been overwritten, leaving it untouched. A warning on the
  successful result cannot contradict what the filesystem says.
- **Line counts read like a person counts them** (`utils/text_lines.py`): the
  Write result and the preview said "3 lines" for a two-line file that ends with
  a newline.

### Removed
- **The dead `types/hooks.py` module** (`openlaoke/types/hooks.py`): `HookType`,
  `HookCommand`, `FunctionHook`, `HookMatcher`, `HookContext` and `HookResult`
  were exported and imported by nothing. `core/hook_system.py` has its own
  `HookRegistration` and `HOOK_TYPES` and never used them. `is_hook_event()` was
  the only importer. Deleting the module also removes `HookType` and friends
  from `openlaoke.types.__all__` (27 entries).
- **`load_prompt_template()`** (`core/prompt_templates.py`): a one-line wrapper
  around `get_prompt_registry().get()` that no caller used, next to
  `expand_prompt_template()`, which does have callers.
- **The unused second provider layer** (`openlaoke/provider.py`): an `LLMProvider`
  ABC with its own chunk types, cache-marker bookkeeping and retry helper, which
  `MultiProviderClient` had already replaced. Only `enforce_role_alternation` was
  ever imported from it; that function now lives in `core/messages.py`.
- **The bundled-skills lookup** (`core/skill_system.py`): it appended
  `openlaoke/skills` when that directory existed, but the directory was deleted
  as package-data noise (see `docs/jcode-alignment-refactor.md`), so the branch
  could never run.
- **Three stubbed helpers in `tools/register.py`**: `register_deferred_tools()`
  and `get_tool_loader()` returned `None` while being exported as if they did
  something, and `register_essential_tools()` was an alias of
  `register_all_tools()`.
- **The retry branch in `stream_message`'s `HTTPStatusError` handler**
  (`core/multi_provider_api.py`): retryable statuses were already handled before
  `raise_for_status()` ran, so by the time that handler could see one the budget
  was spent or the status was final. The error now propagates straight out.
- **A second denied-subject check in `_execute_tool`** (`core/repl.py`): it
  re-ran the same `check_tool_subject()` call the block above had just made, so
  whenever it was reached the answer had already been applied and the branch
  could not fire. Its helper `_is_denied_subject()` went with it; the permission
  tests now assert on the stored rules directly.

### Fixed
- **A resumed session restored insomnia settings with the wrong defaults**
  (`core/sessions.py`): `_load_from_path` fell back to 10 iterations and
  `auto_accept=False` for snapshots that predate those fields, while a new
  AppState starts at 1000 and True, so resuming an older session quietly gave an
  unattended run a tenth of its budget.
- **`/search` counted an exported session twice** (`core/session_index.py`):
  `list_sessions()` learned to skip the `exported_at` files that older builds
  wrote into the snapshot directory, but the full-text index still read them, so
  every hit in such a session appeared twice and one of the two named a session
  `/sessions` does not show.
- **Reading a pipe or a device froze the whole agent** (`tools/read_tool.py`,
  `tools/grep_tool.py`, `utils/symbols.py`): `Read` opened anything that was not
  a directory, and `Grep` opened anything `os.walk` called a file. Opening a
  FIFO blocks until a writer appears, and that block happens inside the C call,
  so no asyncio timeout can interrupt it: the loop, the REPL and the turn all
  stop, and the only way out is Ctrl-C. A character device is worse: `/dev/zero`
  has size 0, so it passed the 10 MB guard and then read until the process was
  killed. Both tools now require a regular file, and say so. The test starts a
  `Read` on a FIFO in a thread and fails on the join timeout rather than
  hanging the suite.
- **The prompt budget was decided after the prompt was built**
  (`core/repl.py`, `core/cache_guard.py`): the REPL read the frozen prompt, and
  only then resolved the model's context window, so the budget arrived too late
  to apply and the extras were never bounded. On a small local model a retrieved
  knowledge block could fill the window on its own. The window is now resolved
  first and the budget is handed to the guard before its first build; the
  knowledge block is optional and the mode, skills, instructions and language
  directive are required, so only the knowledge block can be dropped. A budget
  that arrives after the build is refused, because the frozen prefix has to stay
  byte-identical for the provider's cache. With no budget the assembled text is
  byte-identical to before.
- **`/export` wrote its output into the snapshot directory** (`commands/base.py`):
  the default JSON export was `~/.openlaoke/sessions/session_<id>.json`, the
  directory `SessionManager` lists as sessions. `/sessions` then showed the same
  session twice with the same id but different paths, and because the export
  carries `exported_at` rather than `created_at`, its timestamp was the file
  mtime: the newest file. `load_latest()` could pick the export and resume from
  it, with no tasks, no compact state and a model of "unknown". Exports go to
  `~/.openlaoke/exports/<id>.<ext>` now, and `list_sessions()` skips any file
  carrying `exported_at` so an old export already sitting in the directory stops
  being listed. An unknown format is now rejected before anything is written.
- **One bad record in a state file crashed the thing that read it**
  (`core/scheduler.py`, `core/memory_store.py`, `core/bot_mode.py`): the loaders
  turned every dict in a JSON list into a dataclass through `cls(**fields)`, and
  a missing required key raises `TypeError` straight out of the constructor. A
  schedule without a `when`, a note without an id, a roster entry without a
  name, a room file without a name: any one of them made the whole command fail,
  and the memory store and the roster are read at startup. Malformed records are
  skipped now, one at a time; a numeric field that arrived as a string (`"uses":
  "9"`, `"next_run": "soon"`) is coerced, because a string timestamp does not
  compare against a float in `due()` and says nothing about which file was wrong.
- **A daily schedule drifted an hour on the clocks-change day**
  (`core/scheduler.py`): `parse_when` computed tomorrow as `today + 86400`
  seconds, which is wrong twice a year. A `daily 09:00` computed on the day
  before a spring change fired at 10:00, and every later run recomputed from the
  shifted stamp, so it stayed an hour late until the other change of the year.
  The next occurrence is computed by asking `mktime` for the same wall-clock time
  tomorrow, which also normalises a time that does not exist that day.
- **Compaction wedged the session with an `AttributeError`**
  (`core/compact/fast_pruner.py`): the REPL keeps history as plain dicts and the
  compactor keeps message objects. The digest the pruner inserts in place of
  elided prose was always a `SystemMessage` object, so the first turn that
  actually had prose to elide put an object into a list of dicts. Provider
  conversion then died on `msg.get(...)`, the error was captured as the turn's
  `stream_error`, and every later turn failed the same way with
  "'SystemMessage' object has no attribute 'get'" as the only explanation. The
  digest is now built in the shape of the history it joins.
- **The digest could be inserted between a tool call and its results**
  (`core/compact/fast_pruner.py`): the digest goes after the head block in
  `fast_prune` and before the tail in `fast_prune_aggressive`, and either
  boundary can fall exactly between an assistant message carrying `tool_calls`
  and the `tool` messages answering it. That leaves a dangling tool_call_id,
  which OpenAI-compatible providers reject. The insertion point now steps past
  the leading tool results.
- **A burst of supersessions emptied the prompt's memory index**
  (`core/memory_store.py`): `index_entries()` took the newest N notes and only
  then dropped the superseded ones, so a session that changed its mind a few
  times in a row produced an index with nothing in it while older current notes
  sat right behind them. `digest()` did the same without a query. Both now
  filter first and truncate after; the shared `current_entries()` says what
  "current" means in one place.
- **An interrupted write erased every earlier version of a file**
  (`utils/file_history.py`): the history file holds all recorded versions of
  that file and was rewritten in place with `json.dump`, and the failure was
  swallowed. A crash or a full disk between the truncate and the last byte left
  JSON that would not parse, which reads back as "no history", so `/history`
  and `/restore` lost every version of that file at once. It is written beside
  itself and renamed now, and a save that could not be recorded reports failure
  instead of returning a snapshot that `/restore` will never find. An
  unreadable history file is logged rather than silently replaced.
- **An interrupted sub-agent checkpoint made the agent unresumable**
  (`core/agent_runner.py`): the state file is rewritten every iteration and is
  the only thing `/agent-resume` can read, and it was truncated in place.
  Same fix: write beside it and rename.
- **`/trust` was recorded and never read** (`core/trust.py`): the decision went
  into `trust.json` and no code consulted it, while `InvokeSkillTool` searched
  `<cwd>/.openlaoke/skills` unconditionally and `prompt_templates` appended
  `<cwd>/.openlaoke/prompts`. A cloned repository could therefore put text into
  the system prompt just by shipping those directories. Project-local skills and
  prompt templates now load only in a trusted project. An absent record is
  "undecided": treated as untrusted for loading, reported separately by
  `/trust`, and mentioned once at startup so a missing skill is not mistaken for
  a bug. `/trust reset` removes the decision.
- **A tool result containing `[/]` aborted the whole turn** (`core/repl.py`):
  `_print_tool_result` interpolated arbitrary tool output into Rich markup, so a
  traceback line like `[Errno 2] …` lost its brackets and `[/]` raised
  MarkupError inside `print`. Tool output and exception text are now escaped
  before they are rendered, at every site that prints them (four more shared
  the bug, including the handler meant to report provider errors).
- **An interrupted save could destroy a whole session** (`core/state.py`):
  `_persist()` opened the session file with `"w"`, which truncates before
  writing, so a crash mid-save left half a JSON document and
  `load_session()` returned nothing. The write now goes to a temporary file
  that is fsynced and renamed into place, and the result is 0600.
- **The model picker started on the wrong row** (`core/prompt_input.py`):
  `selected[0] = 0` meant Ctrl+P then Enter relied on the list having been sorted
  active-first. It now starts on the model in use.
- **A provider's default model could be missing from the picker**
  (`core/prompt_input.py`): the condition that was meant to add it could not be
  true unless the model list was empty, so a stale list hid the model the provider
  would actually use.
- **`/share` left a plaintext copy of the conversation behind**
  (`commands/pi_commands.py`): the transcript uploaded to the gist stayed in
  `~/.openlaoke/`. It is deleted after the upload attempt, on both paths.
- **`/login <provider>` reported success while saving nothing**
  (`commands/pi_commands.py`): with no key on the command line it answered
  "Provider configured" and returned success.
- **Version numbers collapsed after the snapshot ring wrapped**
  (`utils/file_history.py`): the next version came from `len(snapshots) + 1`, so
  once a file reached the 100-entry cap every later snapshot was stamped with
  the same number and `restore(version=N)` could return the wrong content. The
  counter now continues from the highest stored version.
- **Unchanged content is no longer re-snapshotted** (`utils/file_history.py`):
  rewriting a file with identical bytes appended a duplicate version and
  rewrote the whole store.
- **A soft field could break every tool call** (`core/tool.py`):
  `with_common_fields()` mutated the class-level `input_schema` dict, leaking
  `intent` into the required list that `validate_input()` walks, so every call
  that did not label its intent failed validation and cost a retry.
  `SOFT_REQUIRED_FIELDS` existed but was never read; it is honoured now.
- **Liquid AI tool calls were dropped** (`core/tool_call_parser.py`): their
  payload format is bracketed (`<|tool_call_start|>[Read(...)]<|tool_call_end|>`)
  and the function regex only matched at the start of the payload, so every
  LFM3 tool call was silently discarded.
- **`/compact` could erase the conversation** (`commands/base.py`): the pruner
  returns the caller's own list when nothing needs pruning, and the command did
  `clear()` then `extend()` from that same list, which is a no-op by
  construction.
- **A session file without an id resumed as `""`** (`core/sessions.py`) and the
  next save wrote a file literally named `.json`; the id now falls back to the
  file stem.
- **Compaction on small windows** (`core/compact/compactor.py`): fixed
  10k + 5k reserves meant any context window below 15k reported zero available
  tokens, so compaction fired on every turn with a keep-target of 0.
- **`AutoCompactStrategy` kept the wrong half** (`core/compact/strategies.py`):
  it unpacked `split_messages()` backwards, so with summarisation on it dropped
  the recent messages and kept the ones the summary covered.
- **`FastPruner` duplicated recent messages** (`core/compact/fast_pruner.py`):
  the "a digest would not save space" guard restored the full list and then
  appended the tail again.
- **`set_theme` could not see new theme files** (`utils/theme.py`) because it
  reloaded through a stale module cache, and `ThemeManager("ghost")` reported a
  name that disagreed with the theme it served.
- **"Reconfigure" in the setup wizard kept the old key** (`core/config_wizard.py`):
  every provider branch asks for a key only when the field is empty, so choosing
  *Reconfigure* and then the stored source reused the key the user was trying to
  replace. The field is now cleared before the prompts.
- **A configured model was replaced by the literal string `default`**
  (`core/config_wizard.py`): `a or b if c else d` parses as `(a or b) if c else d`,
  so an OpenAI-compatible provider with an empty model list lost its configured
  model whenever the wizard was re-run.
- **Skipping the setup wizard still marked the config as first-run**
  (`core/config_wizard.py`), and `quick_setup()` returned an untouched config
  for a misspelled provider name instead of reporting it. Both now say what
  happened.
- **`Browser(action="open")` failed on every successful navigation**
  (`tools/browser_tool.py`): it passed `driver.title` to `asyncio.to_thread`,
  but `title` is a property, so the callable it handed the thread raised
  `TypeError: 'str' object is not callable`.
- **A hung MCP server broke the turn instead of returning an error**
  (`core/mcp_client.py`): the read timeout escaped `_request` as a bare
  `TimeoutError`, which `MCPTool.call` does not catch (it catches `MCPError`), so
  a server that accepted the request and never answered produced an unhandled
  exception mid-turn rather than an `is_error` result.
- **`async` and `extern "C"` Rust functions were invisible to the symbol index**
  (`utils/symbols.py`): the declaration regex accepted `pub`, `unsafe` and
  `const` but not `async`, so a `grep` hit inside an async Rust function was
  reported without the function it belongs to.
- **A skill repository listing could write outside the skills directory**
  (`core/skill_installer.py`): skill and file names come from the repository being
  installed, and `install_dir / name` followed a `../` straight out of it. Names
  are now checked to be a single plain path component, and a failed install
  reports why instead of returning `None`.
- **A keyless provider was reported unhealthy by `health_check()`**
  (`core/multi_provider_api.py`): OpenCode is configured *by* having no API key,
  so `is_configured()` let it through and a `if not api_key` guard then answered
  "no api key" with `ok: False`. The probe now runs and simply omits the
  `Authorization` header when there is no key.
- **A malformed tool call ended the turn instead of being retried**
  (`core/repl.py`): when the model wrote a `<tool_call>` block that could not be
  parsed, the corrective message was appended to the history and the loop then
  broke out of the turn anyway, so the model never got a chance to act on it.
  The loop now re-asks once per failure, and still stops when the guard's
  failure budget is spent.
- **The tool-output cap was computed and then discarded** (`core/repl.py`): the
  truncation result was written to a local string while `result.content`, which
  is what enters the history, was left intact, so a 1 MB tool output reached the
  model whole.
- **A bot's scheduled reply lost anything in square brackets** (`core/repl.py`):
  the notice printed after a scheduled job was interpolated straight into Rich
  markup, so a reply like `[bot said: nothing to report]` rendered as an empty
  line. The text is escaped now.
- **`Glob` skipped files at the root of the search path** (`tools/glob_tool.py`):
  `**/*.py` went through `PurePath.match()`, where a leading `**/` needs at
  least one directory, so `app.py` was invisible while `src/app.py` was found.
  A leading `**/` now also matches zero directories, as it does in every shell.
- **A capped `Glob` result looked complete** (`tools/glob_tool.py`): the walk
  stopped at 1000 matches and the reply said "Found 1000 file(s)" with no hint
  that more files existed, so the model would conclude the listing was the whole
  tree. It now says the list was capped and how to narrow it.

## [0.1.46] - 2026-11-21

### Added
- **Arrow-key model picker** (`core/prompt_input.py`): `Ctrl+P` opens a
  full-screen picker with `↑`/`↓`/PageUp/PageDown/Home/End, Enter to confirm,
  Esc to cancel, and type-to-filter. The active model is preselected and
  marked `*`; the list scrolls instead of dumping every model into the
  scrollback.
- **`/models` alias and probe/prune** (`commands/base.py`): `/models` works
  like `/model`. `/model probe` rechecks local servers; `/model prune` removes
  unreachable local providers in one step.
- **Custom and preset providers persist** (`utils/config.py`): provider type,
  model list, and local flag are saved and reloaded. `/model add
  cycleuser-llm` now keeps the `halogen` models after a restart.
- **Live model names and labels** (`core/model_discovery.py`,
  `core/prompt_input.py`): the picker refreshes each ready provider's
  `/models` endpoint, shows the provider's display name next to the id, and
  treats the live endpoint as authoritative instead of unioning stale
  models.dev entries. DeepSeek now shows `deepseek-flash` (served by
  DeepSeek-V4.1-Flash-1017) and `deepseek-v4-pro`; Ollama Cloud shows
  `deepseek-v4.1-flash:1017`. A generic `openai_compatible` entry that points
  at the same base URL as a typed provider is hidden.
- **LFM3 local-model comparison** (`bench/lfm3_compare.py`,
  `docs/lfm3-local-models.md`): LFM3-1.7B and LFM3-Omni-2B, each as GGUF
  (llama.cpp) and MLX 8bit (MLX-VLM), on speed, six text checks, tool calls,
  image input and one OpenLaoKe agent task. `bench/qwen_compare.py` runs the
  same text and agent checks against Qwen3.5-2B (GGUF Q4 and MLX 4bit).
- **Four-harness matrix** (`bench/harness_matrix.py`): runs one prompt through
  OpenLaoKe, pi, Jcode, and OpenCode in fresh directories, verifies the
  resulting file by executing it, and records pass/timeout/exit/time. Used for
  the thinking-on/off comparison on LFM3 and Qwen local models.

### Fixed
- **Verified artifacts end the turn** (`core/engine.py`, `core/repl.py`): once a
  `Write`/`Edit` succeeds and a later `Bash` command runs that file with exit
  code 0, the next turn is text-only. Previously a 1.7B model could keep
  "verifying" for the whole step budget after the task was already done.
- **Local script execution no longer needs a justification**
  (`utils/permissions/command_risk.py`): `python3 answer.py`, `node build.js`,
  and similar commands resolving to a file inside the working directory are
  `safe`. Inline code (`-c`, `--eval`) and scripts outside the working
  directory still require confirmation.
- **`--max-steps` is honoured in non-interactive mode** (`entrypoints/cli.py`):
  the CLI parsed the flag but `_run_non_interactive` always used the harness
  mode's budget. A 1.7B model could therefore loop for the full 50-step
  balanced budget after the task was already done.
- **Dead local providers are detected at startup** (`types/providers.py`,
  `core/repl.py`): Ollama and LM Studio are probed concurrently with a 0.75s
  timeout and no proxy. Unreachable ones are hidden from the picker and shown
  in a separate "unreachable local providers" section with a removal hint.
  A 30-second cache avoids repeated probes; `/model probe` refreshes it.
- **`/model` shows the active model**, not the provider default, and no longer
  lists uninstalled local servers among the usable providers.
- **OpenAI-compatible servers that return `tool_calls: null`** are accepted
  (`core/multi_provider_api.py`): MLX-VLM emits `null` for ordinary text
  replies; parsing now treats it as an empty list instead of raising
  `'NoneType' object is not iterable`.

## [0.1.45] - 2026-11-21

### Changed
- **Reasoning effort is configurable and defaults to low** (`utils/config.py`,
  `core/multi_provider_api.py`, `entrypoints/cli.py`): `reasoning_effort`
  (and `--reasoning-effort`) sets how hard a reasoning model thinks. `low`
  matches what Jcode and pi use for coding turns and cuts latency; set `""`
  to leave it to the provider. Local providers still skip thinking.
- **Prompt folds in the other agents' strengths** (`core/cache_guard.py`):
  read AGENTS.md/README and follow project conventions, batch independent
  reads in one turn, verify once, and stop as soon as the task is done.
- **Focused tool profile for headless runs** (`tools/register.py`,
  `entrypoints/cli.py`): `openlaoke "<prompt>"` now sends only the nine core
  coding tools (Read, Write, Edit, Grep, Glob, ListDirectory, ApplyPatch,
  InvokeSkill, shell) instead of all 23. Tool-schema prompt tokens drop by
  roughly 65% per model call; `--all-tools` restores the full surface.
- **The headless loop matches the REPL's reliability** (`core/engine.py`):
  tool-name/argument repair, an identical-call loop guard, and parallel
  dispatch of read-only tool batches.
- **Clearer base system prompt** (`core/cache_guard.py`): explicit
  act-inspect-edit-verify workflow, evidence-based completion, and relative
  paths.

### Fixed
- **Text tool calls are recovered** (`core/text_tool_calls.py`,
  `core/engine.py`): when a local runtime returns Qwen-style
  `<tool_call><function=...>` XML as plain assistant text, OpenLaoKe now parses
  it back into real tool calls and executes them. The XML is removed from the
  visible answer. This keeps 2B models useful when the server's parser misses
  their format.
- **Local endpoints are free** (`core/multi_provider_api.py`): cost
  calculation now returns zero when the active base URL is localhost, instead
  of charging an unknown local model at the default cloud price.
- **Small models keep files in the workspace** (`core/cache_guard.py`): the
  base prompt now says to use paths relative to the working directory and not
  `/tmp`. A local 2B model otherwise wrote `fib.py` to `/tmp` and then
  reported success.
- **Cloudflare-fronted gateways** (`core/multi_provider_api.py`): send a
  browser-compatible `User-Agent` and `Accept: application/json`; plain
  library User-Agents were answered with a 403 challenge page even for valid
  keys. Override with `OPENLAOKE_HTTP_USER_AGENT`.
- **Edit argument aliases** (`core/small_model_optimizations.py`):
  `old_string`/`new_string` now map to the tool's real `old_text`/`new_text`
  schema instead of the reverse.
- **Truncated model output** (`core/engine.py`): an empty answer with
  `finish_reason=length` is reported as an error instead of a silent success.
- **Reasoning-model fallback** (`core/multi_provider_api.py`): read
  `reasoning_content` as well as `reasoning`/`thinking`.

### Added
- **Document tool-use benchmark** (`bench/agent_compare.py`,
  `docs/benchmarks.md`): five seeded DOCX/XLSX/PDF/CSV tasks with hidden
  filesystem checks, plus harness and model matrices. All four harnesses pass
  5/5 on `halogen`; Ollama Cloud `glm-5.3` is the fastest model; a local
  Qwen3.5-2B completes 0/5 document tasks despite calling tools.
- **Switchable harness modes** (`core/harness_modes.py`, `/mode`, `--mode`):
  `balanced` (default), `pi`, `jcode`, `opencode`, and `deep` bundle the reference
  agents' temperaments: reasoning effort, step budget, tool profile, and
  system-prompt directives. `/mode` switches mid-session (applies from the next
  turn and invalidates the cached prompt); `--mode` selects one for a single
  run; `deep` uses high reasoning for hard debugging and design work; aliases
  `fast`, `robust`, `thorough`, and `max` are accepted. The same knobs
  feed `EnginePolicy` in headless, sub-agent, and bot loops, so the mode is not
  cosmetic.
- **Provider experience matches Jcode** (`core/provider_presets.py`,
  `commands/base.py`, `core/config_wizard.py`): twelve curated presets
  (including `llm.cycleuser.com` and `ai.cycleuser.com`) replace the
  twenty-five-provider wall. Keys are read from environment variables, never
  embedded. `/model` lists only providers with a usable credential (local
  servers show as `local`), `/model add` offers the preset picker or an explicit
  `name url [key] [model]`, and `/model rm <name>` removes one.
- **Four-agent benchmark** (`bench/agent_compare.py`, `bench/ua_proxy.py`):
  runs OpenLaoKe, Jcode, OpenCode and pi on the same tasks and model in
  isolated sandboxes, verifies on the filesystem, retries infrastructure
  failures, and emits a comparison JSON. `ua_proxy.py` injects the browser
  headers Cloudflare-fronted gateways require. The API key is read from
  `OPENLAOKE_BENCH_API_KEY`.
- **Bot mode** (`core/bot_mode.py`, `/bot`, optional `MessageAgent` tool): a roster of
  named agents, each with a title, role, optional model/persona/skills and one canonical
  chat under `~/.openlaoke/bots/`. `/bot use <name>` routes plain input to that bot;
  `/bot room new <room> <bot> <bot>` opens a bounded shared conversation (three serial
  rounds, ten replies, one turn per member per message, `@name` handoffs, `@user` stops
  the room, `[SILENT]` skips). Bots message each other through a JSON inbox drained after
  each turn; `MessageAgent(wait=true)` is refused while the target is mid-turn instead of
  deadlocking. Routines are ordinary scheduler entries named `[bot:<name>] ...`, and
  `openlaoke --bot <name> "..."` / `--room <room> "..."` run a single turn outside the
  REPL. `--readonly` bots get a read/search/web tool allow-list.
- **Generated tool and command reference** (`docs/tool-reference.md`,
  `scripts/dump_tool_reference.py`): built from the registry and the command list, with
  `--check` exiting non-zero when the file is stale, and a test that keeps it honest.
- **Whitespace-tolerant `Edit`** (`utils/fuzzy.py`): when the exact text is not
  found, the tool retries ignoring trailing whitespace, then comparing with runs of
  whitespace collapsed; the replacement is applied at the matched span and the result
  says which mode was used. `replace_all` refuses a fuzzy match, since "replace every
  occurrence of something that only roughly matched" is not a safe instruction.
- **`/sleep` (hibernate)**: releases the memory index, cache readings, swarm board and
  task handles and runs a collection pass, refusing while swarm workers are running.
  Each store rebuilds itself from disk on next use, so nothing is lost.
- **`Swarm` tool** (`core/swarm.py`): up to six workers on separate lanes, each a
  sub-agent with its own context. `start` returns immediately with worker ids,
  `await` collects them with a timeout, `status` shows state and results, `note` and
  `messages` are a shared board, `cancel` stops the rest. Every write made by a worker
  is attributed to that worker through a context variable and recorded in a touch
  ledger, so "two lanes edited the same file" is visible instead of inferred. The
  final report is bounded and split evenly between lanes.
- **Shared agent loop** (`core/engine.py`): one implementation of the request /
  tool-call / result cycle, used now by the sub-agent runner and the non-interactive
  CLI. It adds what the two small loops were missing - argument validation, a tool
  allow-list, a permission callback, an abort signal and a state-save hook - and the
  REPL uses its `assistant_turn` / `tool_result_message` helpers so the message shapes
  cannot drift apart again.

### Fixed
- Sub-agent tool results were sent as `{"role": "tool_result"}`, an internal shape the
  provider adapters had to special-case; they now use the canonical
  `{"role": "tool", "tool_call_id": ...}` like the interactive loop.
- **`Browser` tool** (optional extension, off by default): open a page, read its
  rendered text, list links, or run JavaScript. It only registers when both
  `enable_browser` is set and `selenium` imports; a missing dependency is reported
  with a pointer to `WebFetch` instead of a tool that fails on every call.
- **`Schedule` tool and `/schedule`** (`core/scheduler.py`): local entries in three
  forms only - `every 30m`, `daily 09:00`, and a one-shot `2026-11-09T08:30` - that
  either queue a prompt for the next turn or run a shell command in the background.
  The list is a JSON file that survives restarts; the tick loop is off unless
  `enable_scheduler` is set, and nothing fires while the session is closed.
- **`Panel` tool** (`core/panel_render.py`): renders markdown to one self-contained
  HTML file with inline CSS - headings, lists, fenced code, inline code,
  bold/italic, links, quotes and rules. Raw HTML in the input is escaped and
  `javascript:` links are not emitted; the file can be opened immediately.
- **`Open` tool**: hands an http(s) URL or a workspace path to the platform opener;
  other schemes and paths outside the workspace are refused by name.
- **`OpenLaoKeDocs` tool**: lists, searches and reads this repository's own docs
  (`docs/` plus the root README/CHANGELOG/AGENTS), splitting markdown by heading and
  ranking sections with the shared BM25 scorer, so "how does the context budget work"
  is answered from the actual document.
- **`Compile` tool**: builds a document locally with a whitelist - `latexmk`/`pdflatex`,
  `pandoc`, `typst`, or `py_compile` - in the source directory with a timeout, reporting
  the files it produced and naming a missing binary instead of failing obscurely.
- **`/skill info <name>` and `/skill off <name>`**: show a skill's body, or deactivate
  one without clearing the rest.
- **`CodeMode` tool and sandbox** (`core/code_sandbox.py`): runs a Python script over
  the workspace so "parse these forty files and print five lines" is one call instead
  of forty. Each run is a fresh `python -I -B` process with a scrubbed environment, a
  guarded `open` that refuses paths outside the workspace, an import hook that refuses
  process/network/FFI modules, `os.system` neutralised, CPU and address-space rlimits,
  a wall-clock timeout that kills the process, and capped output. Helpers:
  `read/write/append/ls/exists/glob/walk/grep`. The docstring says plainly that this
  stops accidents, not a determined attacker, since the guards run inside the child.
- **`/stats` dashboard**: one screen with tokens in/out, cache hit rate, estimated
  cost, tool-call counts, edit totals, task-list state, running background jobs,
  memory size and the recent cache hit rate. Tool calls are now counted per name and
  persisted with the session.
- **`scripts/productivity_report.py`**: Markdown report over the saved sessions -
  activity per day, which directories saw the work, which tools carried it, and token
  totals; no model calls, and sessions without reported usage show zero rather than a
  guess.
- **MCP support** (`core/mcp_client.py`, `core/mcp_runtime.py`, `/mcp`): servers
  configured under `mcp_servers` are started over stdio at session start, their
  `tools/list` becomes local tools named `mcp__server__tool`, and calls go through
  `tools/call`. Server tools get the same `intent` field and the same result ledger as
  built-in ones. A server that cannot start is reported in `/mcp` and skipped instead
  of blocking the session.
- **Background task notices**: when a job started with `Bash(background=...)` finishes,
  the next turn receives one line naming the task and its exit code, so the model does
  not have to remember to poll. Each task is announced once.
- **`WebSearch` tool**: queries the DuckDuckGo HTML endpoint (no API key, no JS),
  unwraps its redirect links, and returns titles, URLs and snippets; pair it with
  `WebFetch` to read the result that matters. A challenge page or a markup change is
  reported as "no results parsed" rather than as invented hits.
- **`SessionSearch`, `ConversationSearch`, `/search` and `/sessions`**: BM25 over the
  saved sessions on disk (filterable by age, directory and role) and over the live
  conversation, including messages compaction has removed from view. Tool results are
  truncated before indexing so one large read cannot outrank a discussion. The shared
  tokeniser now also splits mixed alphanumeric runs, so `3000` matches `3000ms`.
- **`Memory` tool and `/memory`**: durable project notes in a JSON file under
  `~/.openlaoke/memory/`, one store per working directory, retrieved with BM25 over
  words plus CJK character bigrams. Actions are remember, recall, search, list,
  forget, tag, link, related and stats; identical text is stored once. The system
  prompt gets a short index of note ids and previews only, so the fixed cost does not
  grow with what has been remembered.
- **`ApplyPatch` tool**: applies a multi-file patch given either as the
  `*** Begin Patch` envelope (`*** Add File` / `*** Update File` with `@@` hunks /
  `*** Delete File`) or as a unified diff. Every hunk is matched in memory before
  anything is written, so a patch that cannot apply completely changes nothing; paths
  outside the workspace, adding an existing file and updating a missing one are all
  refused. Patches feed the same edit counters as `Write` and `Edit`.
- **`Batch` tool** (off by default): 1-10 independent calls in one turn, run
  concurrently. Destructive tools are refused because a batch bypasses the
  interactive permission prompt, nesting a batch is refused, and `/batch on|off`
  toggles it for the session (`enable_batch` in the config file).
- **Background jobs** (`core/task.py`, `Bg` tool): a `Bash` command still running
  after `auto_background_timeout_ms` (default 3000) is handed to the background and
  its task id is returned, so a slow build no longer blocks the turn; `timeout` stays
  a hard deadline that kills the process. Output is streamed to a per-task log file
  instead of an in-memory buffer, `Bg` reads it by `tail`, `output` (with a character
  offset to resume), `wait`, `watch` or cancels it, and `background=true` starts a
  command there directly.
- **Edit accounting** (`core/edit_stats.py`, `/edits`): `Write` and `Edit` record
  created versus modified files and the true lines added and removed (sequence
  match, not a line-total subtraction), persisted with the session.
- **Session environment snapshots** (`AppState.snapshot_env`): each job captures
  the environment once at spawn, so changing a session variable mid-run cannot
  change the meaning of a command already in flight.
- **Turn and tool hook points** (`core/hook_system.py`): `turn_start`, `turn_end`,
  `tool_gate` and `tool_feedback` join the existing extension points, and the names
  jcode uses (`pre_tool`, `post_tool`, `pre_tool_transform`, `post_tool_feedback`)
  register as aliases of them. `tool_gate` runs after argument rewriting and before
  the permission check, so a plugin can veto a call the user is never asked about;
  `tool_feedback` text is queued for the model instead of being injected into the
  tool result. Every hook may carry `timeout_ms`: async hooks are bounded by
  `asyncio.wait_for`, sync ones are measured, and overruns are counted in the stats.
- **Prompt-cache monitor** (`core/cache_monitor.py`, `/cache`): fingerprints the
  cacheable prefix (model, system prompt, tool names, all but the newest message) so
  a change that will invalidate the provider cache is visible, and reads the
  provider's cache counters back to report hit rate, tokens served from cache, and
  runs of turns without a cache read.
- **Startup cost gate** (`scripts/bench_startup.py`): imports the entry module in a
  cold interpreter, reports import time, peak RSS and the largest imported modules,
  and exits non-zero over budget.
- **`WebFetch` tool**: reads a URL through httpx (already a dependency) and returns the
  page as text with scripts, styles and markup removed; the title is kept, output is
  capped by `max_chars`, and a repeat of the same page collapses to a ledger pointer.
- **Four-tier command risk** (`utils/permissions/command_risk.py`): shell lines are
  classified offline by blast radius - `safe`, `low` (destructive but bounded to the
  working directory: runs and is recorded in `risk_events`), `confirm` (target comes
  from a glob, variable, or reaches outside the directory: the call must come back with
  a `justification`), and `catastrophic` (filesystem root, device nodes, credential
  stores, `sudo`: refused, and a justification does not unlock it).
- **Session context budget** (`core/context_budget.py`, `/context`): the effective
  budget is the smaller of the model window and a per-session cap, the cap may
  raise or lower the global `context_cap_tokens` but never exceeds the window, and
  the provider's reported usage is preferred over estimation. `/context 24k` sets a
  cap for this session, `/context clear` removes it.
- **Result ledger** (`core/result_ledger.py`): a tool result the model has already
  been shown collapses to a pointer naming the earlier call and the token count
  saved; a result above 1500 tokens is returned as head+tail with its cost stated,
  and only sent in full when the call repeats with `accept_large_output=true`.
- **Structure-aware search**: `Grep` now annotates each hit with the class or
  function containing it and its line range, and gained `mode='find'` (match file
  names) and `mode='outline'` (list a file's definitions), plus `paths_only` and
  `max_regions` for cheap passes.
- **`intent` on every tool**: each call carries a short label for why it was made,
  shown at the end of the tool line.
- **`Todo` tool and `/todos`**: named tasks with phases, lanes, `after`
  prerequisites, `blocked_reason` and required `evidence`. A task cannot be
  recorded done without saying what proved it, and while tasks stay open the loop
  sends at most three continuation prompts per unchanged list.
- `--max-steps` is honoured (it was written to state but never read).

### Fixed
- Bash spawns with `start_new_session` only on POSIX; the keyword is unsupported on
  Windows and would have raised on a git-bash setup.
- `build_compact_prompt` raised `ModuleNotFoundError` for any call with user input
  (two imports pointed at modules that do not exist); `hook_system.v2` imported a
  missing module the first time it was touched.
- `AppState._persist` wrote `guard_state` and `compact_state` from attributes that
  do not exist, so both were silently dropped on every save.
- Token estimation counted CJK text as `len()//4`, undercounting Chinese by roughly
  a factor of two to three; eight call sites in the pruner now use a CJK-aware
  estimator.
- `mypy openlaoke` reports no errors (was 6), and `ruff format --check` is clean.

## [0.1.44] - 2026-09-19

### Changed
- Re-release from the same source as 0.1.43; no functional changes.

## [0.1.43] - 2026-09-19

### Fixed
- **Local thinking models no longer reason without bound**: when thinking was not
  explicitly requested, requests to local providers now send
  `reasoning_effort: "none"`. `qwen3.5:2b` previously spent minutes per turn
  reasoning (and often burned the whole token budget before emitting any tool
  call); it now answers in seconds.
- **Local context budget now uses the server's real window**: the budget came from
  the models.dev catalog (256k for `qwen3.5:2b`) while Ollama serves
  `num_ctx=16384`, so pruning never ran, prompts grew past the real window, and
  prefills slowed until they hit the 300s read timeout (“Model returned no
  output”). `get_effective_context_limit()` now reads Ollama's `/api/ps` and
  budgets against the runtime window (falling back to 8k when unknown); cloud
  providers keep the catalog value.

## [0.1.42] - 2026-09-19

### Fixed
- **Command execution was over-blocked**: AUTO mode now stops only high-confidence
  dangerous commands (`rm -rf`, `curl | sh`, inline interpreter code, file-writing
  redirections); unknown commands run. The safe list gained macOS/Linux
  system-inspection tools (`lscpu`, `vm_stat`, `sysctl`, `system_profiler`,
  `sw_vers`, `ioreg`, `hostinfo`, `defaults`, …).
- **System paths are readable again**: `Read` / `Glob` / `Grep` may read `/proc`,
  `/etc`, `/sys`, `/usr`, `/Library`, … while `Write` / `Edit` stay confined to
  the workspace and home directory.
- **The tool set now follows the host OS**: `PowerShell` is registered only on
  Windows (or where `pwsh` is installed); macOS/Linux get Bash only. Previously
  the model saw a PowerShell tool on macOS and assumed the host was Windows.
- **`/model` no longer mangles model ids containing `/`** (e.g.
  `LiquidAI-dev/lfm2.5-2.6b:latest`, `anthropic/claude-3.5-sonnet`), which made
  local Ollama answer `400 invalid model name`.
- **Tool-call-only replies from small models are no longer dropped**: the stream
  loop counted only `content` chunks, so a `reasoning + tool_calls` response with
  empty content tripped the “Model returned no output” check and discarded the
  tool calls.
- **Answers are no longer misread as “plans”**: the plan-retry heuristic no longer
  fires on numbered lists, and content is rendered before any retry.
- **Literal `\n` in written files**: small models double-escape newlines; `Write`
  and `Edit` now repair that (`utils/text_escapes.py`).
- **Streaming display**: replaced the boxed panel (which parsed model output as
  rich markup and left overlapping artifacts) with a single-line status.

### Added
- OS-aware command guidance in the session context (macOS / Linux / Windows).
- `model_discovery.get_context_limit()`: the context budget uses the model's real
  window from the models.dev catalog (e.g. `glm-5.3` = 1M instead of the
  hard-coded 16k), so history is not compacted prematurely.
- Streaming errors now include the provider's response body.

## [0.1.41] - 2026-09-19

### Pivot to pi's design (Python implementation)
- **Rewrote the project around pi's design** — a minimal terminal coding agent
  (github.com/earendil-works/pi). The default surface now follows pi's: 9 tools, 23
  built-in commands, tree sessions, progressive-disclosure skills, and prompt
  templates.
- **Removed the feature-heavy subsystems** from the default path: supervisor,
  hyperauto, model assessment, explorer, scheduler, language sandboxes,
  extended-web auth, memory, insomnia, dual-model, adaptive router, anti-stall,
  bitter-lesson tracker, distilled templates, quality monitor, git store, plan
  mode, permissions, MCP, channels, HTTP server / web UI, cron, message bus, and
  the C translation.
- **Implemented pi's built-in commands** in `openlaoke/commands/pi_commands.py`:
  `new`, `name`, `session`, `tree`, `fork`, `clone`, `import`, `share`, `copy`,
  `changelog`, `hotkeys`, `trust`, `login`, `logout`, `reload`, `scoped-models`.
- **Added a pi-style prompt-template system** (`core/prompt_templates.py`) with
  `$1` / `$@` / `${1:-default}` / `${@:N:L}` argument expansion, wired to
  `/prompt` and to unknown `/name` commands.
- **Simplified local models**: removed the built-in GGUF runtime
  (`llama-cpp-python`, ModelScope download) and the `openlaoke model`
  subcommand. Local models now use the same formats as cloud providers —
  point `openai_compatible` (or `ollama` / `lm_studio`) at any
  OpenAI-compatible server such as Ollama. Local endpoints no longer require
  an API key.
- **Slimmed dependencies**: dropped `fastapi`, `uvicorn`, `websockets`, `jieba`,
  and `watchfiles`.
- **Result**: 286 files / 77,955 lines → 69 files / 19,349 lines; 7 runtime
  dependencies; 147 tests passing; `ruff` clean.

### Changed
- **Minimum Python is now 3.12** (was 3.11); `pyproject.toml`, the ruff target
  and the mypy target were updated accordingly.

### Fixed
- **Ollama streaming reasoning** — the OpenAI-compatible stream parser now reads
  `delta.reasoning` (Ollama thinking models) alongside `delta.reasoning_content`
  (DeepSeek). Thinking models previously produced an empty visible stream.
- **System prompt** — rewritten to list only the nine tools that actually exist;
  references to deleted tools (WebSearch, WebFetch, Agent) and the
  anti-AI-detection section were removed.
- **`pytest` collection** — `norecursedirs` now excludes `tests/artifacts`, whose
  model-generated `test_*.py` files broke collection.

### Docs
- Rewrote `README.md` and `README_CN.md` around pi's design, design
  philosophy, the pivot rationale, project history, and the speed/complexity
  trade-off.
- Added `THIRD_PARTY_NOTICES.md` (pi's MIT license and copyright).
- Removed the obsolete feature docs, architecture reports, test reports, and the
  C translation from `docs/`.
- Added `docs/benchmarks.md` / `docs/benchmarks_CN.md` and reproduction scripts
  in `scripts/` (provider formats, local-model capabilities, multilingual and
  concrete-task runs, inference speed).
- Corrected the provider documentation: OpenLaoKe speaks five native protocols
  (Anthropic Messages, OpenAI Chat Completions, Google `generateContent`,
  AWS Bedrock, Cohere), not "two formats".
- `tests/` is no longer tracked; the suite is kept local and git-ignored.

## [0.1.40] - 2026-08-24

### OpenCode-style Workflow Core
- **Conversation rewind** — `SnapshotStore.capture_conversation` persists per-turn conversation; `rewind_conversation` truncates live history (code / conversation / both scopes); rewinding to the first recorded turn clears the conversation
- **Session fork / branch** — `fork_session` inherits the parent's conversation and file snapshots; `Orchestrator.fork/branch/switch` register switchable sessions; forked sessions continue at the next turn index (never overwrite inherited records)
- **Command wiring** — `dispatch` now handles `Branch`, `Switch`, `SummarizeFrom`, `SummarizeUpTo`, `SetBypass`, `ForgetMemory`, `SaveDoc`
- **Plan mode unified on `PlanState`** — writer tools are blocked in the agent loop *before* the permission gate (Plan tool and read-only tools exempt); approval unblocks execution
- **Fixed: `SystemMessage.tool_use_id`** — tool results round-trip through serialization and rebuild as `role=tool` messages in the next turn
- **Fixed: `run_agent_loop` conversation capture** — assistant/tool messages are snapshotted at the loop boundary
- **`SnapshotStore` bounded cache** — LRU eviction (`max_cache_entries`, default 128) prevents unbounded memory growth in long sessions

### Dependency Slimming
- **Removed 6 unused runtime deps**: `anthropic` (REST via httpx), `mcp`, `aiofiles`, `tiktoken`, `jsonschema`, `setproctitle` — all verified zero code references
- **`watchfiles`** moved to the `dev` extra (uvicorn `--reload` only)
- Runtime dependencies: 18 → 11

### Test Coverage
- **+19 tests**: snapshot cache eviction, corrupt-line handling, unreadable paths, health checks, agent-loop edge cases (no API, shutdown, approval allow/deny), session round-trip
- `openlaoke/control/health.py` 37% → 88%; `snapshot/store.py` 90% → 94%; total (snapshot+control) 83% → 88%

### Thinking Display System
- **Thinking inline display** — model reasoning content shown inline (first 5 lines) with `Ctrl+G` to expand full content
- **`/thinking on|off|show`** — persistent toggle to control whether thinking auto-displays after each response
- **`thinking_enabled`** field on `AppState` — per-session thinking preference
- **Streaming thinking support** — `StreamEventType.REASONING` added; Ollama/cloud providers now stream reasoning content via `_parse_openai_stream_events`
- **Non-streaming thinking** — `_parse_openai_response` fills `AssistantMessage.thinking` from `reasoning_content` field
- **Multi-format extraction** — `<thinking>`, response tag detection, `<|thinking|>` support, plus `reasoning_content` field fallback

### Model Memory Cleanup
- **`BuiltinModelProvider.unload()`** — sets `_llm = None` + `gc.collect()` to free GPU/CPU memory
- **`atexit` handler** — model unloaded on normal Python exit
- **`SIGTERM/SIGINT` signal handler** — model unloaded on Ctrl+C or kill
- **`close()` in REPL `finally` block** — guaranteed cleanup on loop exit

### Code Quality
- **Dead code removed** (~2068 lines): `utils/compute.py` (754), `services/mcp.py` (600), `core/checkpoint.py` (261), `core/knowledge_base.py` (223), `extended_web/deepseek_client.py` duplicate (215), `utils/model_capabilities.py` (15)
- **Renamed**: `core/knowledge_base.py` → references updated to `EnhancedKnowledgeBase`
- **Merged**: ExtendedWeb `deepseek_client.py` duplicates consolidated into `clients/` version
- **Removed**: empty `components/` package
- **Fixed**: 4 locations silently swallowing exceptions → `logger.warning()` with context
- **Fixed**: `web_browser_tool.py` raised `RuntimeError` → returns `ToolResultBlock(is_error=True)`
- **Lint**: all ruff checks pass (previously 15+ errors across codebase)

### README Rewrite
- Removed all "built-in models" references — OpenLaoKe works with any model
- Removed legacy Qwen2.5 and outdated model references
- Streamlined to modern format with clean Quick Start, Tools, Slash Commands sections

### Model Tier System
- **`classify_model_tier()`** — heuristic-based tier classification replacing hardcoded `KNOWN_MODEL_TIERS` dict
- Size-based: >50B→TIER_2, >20B→TIER_3, >5B→TIER_4, ≤5B→TIER_5
- Provider-based: `claude-*`, `gpt-4o`, `o1` → TIER_1; `deepseek`, `llama-4` → TIER_2
- Updated `ModelAssessor`, `AtomicCommand`, `model_assessment/__init__.py` to use new function

### Model Names & Config
- Removed stale Qwen3:0.6b from config wizard preferred defaults
- `adaptive_router.py` default model: qwen2.5-coder:7b → llama3.2
- `small_model_optimizations.py`: removed qwen2.5 entries, added llama-4/gemma-3
- `intelligent_model_selector.py`: removed qwen2.5 references
- `local_model_manager.py`: `get_default_model()` returns None instead of hardcoded recommendation
- `_load_custom_models_registry()`: auto-cleans stale entries when model files are deleted

### WebFetch Error Messages
- Human-readable HTTP error explanations for 403/404/429/500/502/503

### Tests — 375 Pass, 0 Fail, 0.8s
- **`test_comprehensive.py`** — 181 tests covering all core modules, state, tools, hooks, compact, etc.
- **`test_core.py`** — deep tests for state, hook system, permissions, pruner, tracker, optimizer, supervisor
- **`test_tools.py`** — Bash, Read, Write, Edit, Glob, Grep with edge cases
- **`test_features.py`** — memory, bash classifier, commands, read tracker, context hygiene, integration
- **`test_new_modules.py`** — 74 tests for all new Round 2 modules (security, classifier, compound tools, router, trace, evidence, images, dependency graph)

### 新模块
- `utils/security.py` — path sanitization, credential redaction, ANSI stripping, tool arg sanitization
- `core/action_classifier.py` — regex-based message intent classification (clarify/action/greeting/praise/respond)
- `tools/compound_tools.py` — ReadAndPatch, FindAndRead, SearchAndRead (reduce sequential calls for small models)
- `core/adaptive_router.py` — 3-tier auto-promote/demote model routing based on failure rate
- `core/trace_recorder.py` — per-turn execution trace recording with regression test generation
- `core/evidence_store.py` — tracks attempted strategies and outcomes (what worked/failed)
- `core/message_images.py` — image path extraction, base64 encoding, vision API formatting
- `core/dependency_graph.py` — plan step file-dependency analysis and parallel execution groups

### Added - Research System

#### 溯源验证系统 (Provenance Tracking)
- `openlaoke/core/supervisor/provenance.py` - 完整的溯源追踪系统
  - `ProvenanceRecord` - 研究输出溯源记录，包含证据表、验证状态、来源统计
  - `VerificationStatus` - 验证状态枚举 (PASS / PASS_WITH_NOTES / BLOCKED / UNVERIFIED / INFERRED)
  - `SourceEntry` - 证据表条目，支持来源类型和置信度标记
  - `VerificationCheck` - 验证检查记录
  - 支持 Markdown 导出和加载 (`.provenance.md` 侧车文件)

#### Slug 命名与输出约定
- `openlaoke/core/supervisor/slug_utils.py` - 标准化文件命名
  - `generate_slug()` - 从主题生成短 slug (小写、连字符、过滤虚词、支持中文)
  - `get_output_paths()` - 获取标准输出路径 (plan/draft/cited/output/provenance)
  - `ensure_output_dirs()` - 创建所需目录结构
  - `validate_slug()` - slug 格式验证

#### 研究代理系统
- `openlaoke/core/multi_agent/research_agents.py` - 4 个专用研究子代理
  - `researcher` - 证据收集 (论文、Web、代码库)
  - `reviewer` - 模拟同行评审 (FATAL/MAJOR/MINOR 分级)
  - `writer` - 结构化草稿撰写
  - `verifier` - 引用添加和 URL 验证
  - 每个代理包含完整的 system_prompt 和工具列表

#### 工作流编排器
- `openlaoke/core/multi_agent/research_orchestrator.py` - 研究流程编排
  - `ResearchWorkflowOrchestrator` - 支持 deepresearch/lit/review 三种工作流
  - `WorkflowStep` - 带依赖关系的流程步骤
  - `WorkflowResult` - 工作流结果追踪
  - 自动 provenance 生成和验证状态计算

#### 研究命令
- `openlaoke/commands/research_commands.py` - 新增 4 个斜杠命令
  - `/deepresearch <topic>` - 深度研究，创建计划和溯源文件
  - `/lit <topic>` - 文献综述
  - `/review <artifact>` - 同行评审
  - `/outputs` - 浏览研究产出

#### 实验日志系统
- `openlaoke/core/supervisor/lab_notebook.py` - CHANGELOG 实验室笔记本
  - `LabNotebook` -  chronological 研究进度记录
  - `LabEntry` - 单条日志条目 (时间戳、slug、动作、状态、下一步)
  - 支持文件追加和加载

#### 上下文卫生管理
- `openlaoke/core/supervisor/context_hygiene.py` - 渐进式文件写入
  - `WriteBuffer` - 缓冲区和阈值刷新，避免内存累积
  - `extract_key_quotes()` - 从大内容中提取关键引用

#### 研究技能模板
- `openlaoke/skills/research/` - 4 个研究技能
  - `deep-research/SKILL.md` - 深度研究工作流
  - `literature-review/SKILL.md` - 文献综述
  - `peer-review/SKILL.md` - 同行评审
  - `source-comparison/SKILL.md` - 来源对比
- `openlaoke/core/skill_system.py` - 技能系统增强
  - 支持嵌套技能目录 (`dir/subdir/SKILL.md`)
  - 添加 `openlaoke/skills` 为默认技能目录

#### 类型系统增强
- `openlaoke/types/core_types.py` - `TaskState` 新增字段
  - `slug` - 任务 slug
  - `verification_status` - 验证状态
  - `provenance_file` - 溯源文件路径

#### 监督系统增强
- `openlaoke/core/supervisor/checker.py` - 新增检查类型
  - `provenance_check` - 溯源文件验证
  - `citation_check` - 引用格式和完整性验证
- `openlaoke/core/supervisor/supervisor.py` - 研究类需求自动提取
  - 识别 research/investigate/survey 关键词
  - 自动添加溯源、引用、证据表、验证状态需求

### Changed
- `openlaoke/core/multi_agent/__init__.py` - 导出研究代理和编排器
- `openlaoke/core/supervisor/__init__.py` - 导出所有新模块
- `openlaoke/commands/registry.py` - 注册研究命令

### Tests
- `tests/test_provenance.py` - 24 个测试 (溯源系统)
- `tests/test_slug_utils.py` - 15 个测试 (Slug 和路径)
- `tests/test_lab_notebook.py` - 10 个测试 (实验日志)
- `tests/test_context_hygiene.py` - 8 个测试 (上下文卫生)
- `tests/test_research_agents.py` - 14 个测试 (研究代理)
- `tests/test_research_orchestrator.py` - 15 个测试 (工作流编排)
- `tests/test_research_commands.py` - 10 个测试 (研究命令)
- 总计新增 **96 个测试**，全部通过
