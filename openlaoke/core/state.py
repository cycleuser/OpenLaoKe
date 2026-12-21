"""Centralized application state management."""

from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable
from contextlib import suppress
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from openlaoke.types.core_types import (
    CostInfo,
    Message,
    TaskState,
    TaskStatus,
    TokenUsage,
)
from openlaoke.types.permissions import PermissionConfig

if TYPE_CHECKING:
    from openlaoke.snapshot.store import SnapshotStore
    from openlaoke.types.providers import MultiProviderConfig

logger = logging.getLogger(__name__)


@dataclass
class SessionConfig:
    """Configuration for a session."""

    model: str = "gemma3:1b"
    max_tokens: int = 8192
    temperature: float = 1.0
    top_p: float = 1.0
    thinking_budget: int = 0
    reasoning_effort: str = ""
    allowed_tools: list[str] = field(default_factory=list)
    system_prompt_suffix: str = ""


@dataclass
class AppState:
    """Centralized immutable state for the application.

    All state updates go through set_app_state(), reads through get_app_state().
    State is persisted to disk for session recovery.
    """

    session_id: str = ""
    cwd: str = ""
    messages: list[Message] = field(default_factory=list)
    tasks: dict[str, TaskState] = field(default_factory=dict)
    permission_config: PermissionConfig = field(default_factory=PermissionConfig.defaults)
    session_config: SessionConfig = field(default_factory=SessionConfig)
    env_vars: dict[str, str] = field(default_factory=dict)
    is_running: bool = False
    is_thinking: bool = False
    current_tool_use_id: str | None = None
    token_usage: TokenUsage = field(default_factory=TokenUsage)
    cost_info: CostInfo = field(default_factory=CostInfo)
    error_message: str | None = None
    pending_user_input: str | None = None
    clipboard_content: str = ""
    working_directory: str = ""
    project_root: str | None = None
    git_branch: str | None = None
    theme: str = "dark"
    vim_mode: bool = False
    verbose: bool = False
    auto_accept: bool = False
    resume_session: bool = True
    local_mode: bool = False
    multi_provider_config: MultiProviderConfig | None = None
    app_config: Any = None
    # Collect machine facts (OS, CPU, GPU, time) once per session and give them
    # to the model, so it stops running uname/sysctl to learn its own machine.
    world_info: bool = True
    active_skills: list[str] = field(default_factory=list)
    insomnia_mode: bool = False
    insomnia_task_queue: list[dict[str, Any]] = field(default_factory=list)
    insomnia_max_iterations: int = 1000
    insomnia_max_retries: int = 8
    # 0 means "no limit": the cost cap and the artifact retention are on by
    # default because an unattended run is the one place where an unbounded
    # night is a real bill and a real disk, but the operator can turn both off.
    insomnia_max_cost: float = 10.0
    # Hours, not days: an unattended run's own tool output stops mattering
    # quickly, and a file is only deleted once the live history no longer names
    # it (see core/insomnia.py), so a short window costs no evidence.
    insomnia_artifact_hours: float = 3.0
    insomnia_auto_accept: bool = True
    insomnia_log_path: str | None = None
    last_thinking: str = ""
    thinking_enabled: bool = False
    guard_state: dict[str, Any] = field(default_factory=dict)
    compact_state: dict[str, Any] = field(default_factory=dict)
    todo_state: dict[str, Any] = field(default_factory=dict)
    risk_events: list[dict[str, Any]] = field(default_factory=list)
    edit_stats: dict[str, Any] = field(default_factory=dict)
    tool_call_counts: dict[str, int] = field(default_factory=dict)
    language: str = "en"
    caveman_mode: bool = False
    caveman_explicit: bool = False
    max_tool_history: int = 4096
    max_steps: int = 100
    # True only when --max-steps was typed. The CLI fills max_steps from the
    # harness mode otherwise, so a mode-derived budget cannot be told apart from
    # a deliberate one without this flag (insomnia mode outranks the former).
    max_steps_explicit: bool = False
    harness_mode: str = "balanced"
    autonomy_profile: str = "adaptive"
    autonomy_level: int = 50
    autonomy_effective_level: int = 50
    use_all_tools: bool = False

    _snapshot_store: SnapshotStore | None = field(default=None, repr=False)

    _listeners: list[Callable[[AppState], None]] = field(default_factory=list, repr=False)
    _persist_path: str | None = None
    _insomnia_engine: Any = None
    _world_sensor: Any = None
    _cache_guard: Any = None
    _cache_monitor: Any = None
    _task_manager: Any = None
    _tool_registry: Any = None
    _memory_store: Any = None
    _transcript: Any = None
    _file_state: Any = None
    _mcp_runtime: Any = None
    _scheduler: Any = None
    _swarm: Any = None
    _swarm_board: Any = None
    _bot_mode: Any = None
    _plan_state: dict[str, Any] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        if not self.cwd:
            self.cwd = os.getcwd()
        if not self.working_directory:
            self.working_directory = self.cwd

    def get_cwd(self) -> str:
        """Get current working directory."""
        return self.cwd

    def get_file_state(self) -> Any:
        """Per-session record of which files the model has read.

        Created on first use so the Write tool's read-before-write guard has
        something to consult. Without it the guard is skipped and a model can
        overwrite a file it never opened.
        """
        if self._file_state is None:
            from openlaoke.core.file_state import FileState

            self._file_state = FileState()
        return self._file_state

    def set_cwd(self, path: str) -> None:
        """Set current working directory and sync working_directory."""
        self.cwd = os.path.abspath(path)
        self.working_directory = self.cwd

    def get_env_vars(self) -> dict[str, str]:
        """Get the environment a tool subprocess should see.

        Credential-shaped variables are dropped from the inherited environment:
        a shell command the model writes must not be able to read
        ``$ANTHROPIC_API_KEY`` and post it somewhere. Variables the user set for
        this session are kept as given, and ``OPENLAOKE_PASS_ENV`` (comma
        separated) re-allows individual inherited names.

        Set ``OPENLAOKE_NO_ENV_FILTER=1`` to turn the whole thing off.
        """
        from openlaoke.utils.security import scrub_environment

        env = os.environ.copy()
        if os.environ.get("OPENLAOKE_NO_ENV_FILTER") != "1":
            allowed = {
                name.strip()
                for name in os.environ.get("OPENLAOKE_PASS_ENV", "").split(",")
                if name.strip()
            }
            env = scrub_environment(env, allow=allowed)
        env.update(self.env_vars)
        return env

    def snapshot_env(self) -> dict[str, str]:
        """Take a snapshot of the environment for one job.

        A job keeps the environment it was started with: changing a session
        variable later must not silently change the meaning of a command that
        is already running.
        """
        return self.get_env_vars()

    def set_env_var(self, name: str, value: str) -> None:
        self.env_vars[name] = value

    def unset_env_var(self, name: str) -> bool:
        return self.env_vars.pop(name, None) is not None

    def add_message(self, message: Message, persist: bool = True) -> None:
        """Add message to history with timestamp, notify listeners, and persist.

        ``persist=False`` defers the synchronous disk write to an explicit
        ``_persist()`` call — use it in hot agent loops that batch-persist at
        turn boundaries to avoid blocking I/O on every message.
        """
        message.timestamp = time.time()
        self.messages.append(message)
        self._notify()
        self._journal(message)
        if persist:
            self._persist()

    def _journal(self, message: Message) -> None:
        """Append to the session transcript, when this session has one.

        The snapshot is rewritten on every save; the journal costs one line per
        message and is what recovers the conversation if the snapshot is ever
        unreadable. A journal failure is logged, never raised: the turn already
        happened.
        """
        transcript = self._transcript
        if transcript is None:
            return
        # The journal header is written on the first append, and the id can change
        # between set_persist_path() and here: SessionManager creates the state
        # (which assigns a generated id) and only then overwrites session_id with
        # the one from the file. Journaling the captured value would record the
        # wrong session for every resumed snapshot that predates journals.
        transcript.session_id = self.session_id or transcript.session_id
        transcript.cwd = self.cwd or transcript.cwd
        transcript.model = self.session_config.model or transcript.model
        try:
            transcript.append_message(message)
        except OSError:
            logger.warning("Could not append to the session transcript", exc_info=True)

    def get_messages(self) -> list[Message]:
        """Get a copy of all messages."""
        return list(self.messages)

    def get_last_message(self) -> Message | None:
        """Get most recent message or None if history is empty."""
        return self.messages[-1] if self.messages else None

    def get_message_count(self) -> int:
        """Get total number of messages in history."""
        return len(self.messages)

    def add_task(self, task: TaskState) -> None:
        """Register a new task and notify listeners."""
        self.tasks[task.id] = task
        self._notify()

    def update_task(self, task: TaskState) -> None:
        """Update task state and persist changes."""
        self.tasks[task.id] = task
        self._notify()
        self._persist()

    def get_task(self, task_id: str) -> TaskState | None:
        return self.tasks.get(task_id)

    def get_all_tasks(self) -> list[TaskState]:
        return list(self.tasks.values())

    def get_active_tasks(self) -> list[TaskState]:
        return [
            t
            for t in self.tasks.values()
            if t.status not in (TaskStatus.COMPLETED, TaskStatus.FAILED, TaskStatus.KILLED)
        ]

    def accumulate_tokens(self, usage: TokenUsage) -> None:
        self.token_usage.accumulate(usage)

    def accumulate_cost(self, cost: CostInfo) -> None:
        self.cost_info.input_cost += cost.input_cost
        self.cost_info.output_cost += cost.output_cost
        self.cost_info.cache_read_cost += cost.cache_read_cost
        self.cost_info.cache_creation_cost += cost.cache_creation_cost

    def set_error(self, message: str | None) -> None:
        self.error_message = message
        self._notify()

    def set_pending_input(self, value: str | None) -> None:
        self.pending_user_input = value
        self._notify()

    def subscribe(self, listener: Callable[[AppState], None]) -> None:
        self._listeners.append(listener)

    def unsubscribe(self, listener: Callable[[AppState], None]) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def _notify(self) -> None:
        for listener in self._listeners:
            with suppress(Exception):
                listener(self)

    def set_persist_path(self, path: str) -> None:
        self._persist_path = path
        from openlaoke.core.transcript import Transcript, transcript_path_for

        self._transcript = Transcript(
            transcript_path_for(path),
            session_id=self.session_id,
            cwd=self.cwd,
            model=self.session_config.model,
        )

    @property
    def context_cap(self) -> int | None:
        cap = self.compact_state.get("context_cap")
        return cap if isinstance(cap, int) and cap > 0 else None

    def set_context_cap(self, tokens: int | None) -> None:
        if tokens and tokens > 0:
            self.compact_state["context_cap"] = int(tokens)
        else:
            self.compact_state.pop("context_cap", None)
        self._persist()

    def _persist(self) -> None:
        if not self._persist_path:
            return
        temporary = f"{self._persist_path}.{os.getpid()}.tmp"
        try:
            os.makedirs(os.path.dirname(self._persist_path), exist_ok=True)
            data = {
                "version": 2,
                "created_at": self.messages[0].timestamp if self.messages else time.time(),
                "session_id": self.session_id,
                "cwd": self.cwd,
                "model": self.session_config.model,
                "session_config": {
                    "model": self.session_config.model,
                    "max_tokens": self.session_config.max_tokens,
                    "temperature": self.session_config.temperature,
                    "top_p": self.session_config.top_p,
                    "thinking_budget": self.session_config.thinking_budget,
                    "reasoning_effort": self.session_config.reasoning_effort,
                },
                "messages": [m.to_dict() for m in self.messages],
                "tasks": {k: v.to_dict() for k, v in self.tasks.items()},
                "token_usage": {
                    "input_tokens": self.token_usage.input_tokens,
                    "output_tokens": self.token_usage.output_tokens,
                    "cache_read_tokens": self.token_usage.cache_read_tokens,
                    "cache_creation_tokens": self.token_usage.cache_creation_tokens,
                },
                "cost_info": {
                    "input_cost": self.cost_info.input_cost,
                    "output_cost": self.cost_info.output_cost,
                    "cache_read_cost": self.cost_info.cache_read_cost,
                    "cache_creation_cost": self.cost_info.cache_creation_cost,
                },
                "insomnia_mode": self.insomnia_mode,
                "insomnia_task_queue": self.insomnia_task_queue,
                "insomnia_max_iterations": self.insomnia_max_iterations,
                "insomnia_max_retries": self.insomnia_max_retries,
                "insomnia_max_cost": self.insomnia_max_cost,
                "insomnia_artifact_hours": self.insomnia_artifact_hours,
                "insomnia_auto_accept": self.insomnia_auto_accept,
                "insomnia_log_path": self.insomnia_log_path,
                "guard_state": self.guard_state,
                "compact_state": self.compact_state,
                "todo": self.todo_state,
                "risk_events": self.risk_events[-200:],
                "edit_stats": self.edit_stats,
                "tool_call_counts": self.tool_call_counts,
            }
            # Write beside the target and rename, so a crash mid-write leaves the
            # previous session intact instead of a truncated JSON file. The old
            # `open(..., "w")` truncated first, which lost whole conversations
            # when the process was interrupted during a save.
            with open(temporary, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2, default=str)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temporary, self._persist_path)
            with suppress(OSError):
                os.chmod(self._persist_path, 0o600)
        except Exception:
            with suppress(OSError):
                os.unlink(temporary)
            logger.warning("Failed to persist state to %s", self._persist_path, exc_info=True)

    @property
    def snapshot_store(self) -> SnapshotStore:
        if self._snapshot_store is None:
            from openlaoke.snapshot.store import SnapshotStore

            self._snapshot_store = SnapshotStore()
        return self._snapshot_store

    def to_dict(self) -> dict[str, Any]:
        return {
            "session_id": self.session_id,
            "cwd": self.cwd,
            "message_count": len(self.messages),
            "task_count": len(self.tasks),
            "is_running": self.is_running,
            "token_usage": {
                "input_tokens": self.token_usage.input_tokens,
                "output_tokens": self.token_usage.output_tokens,
            },
            "cost_info": {
                "total_cost": self.cost_info.total_cost,
            },
        }


def create_app_state(
    cwd: str | None = None,
    model: str = "claude-sonnet-4-20250514",
    persist_path: str | None = None,
    **kwargs: Any,
) -> AppState:
    """Factory for creating AppState with sensible defaults."""
    session_id = f"session_{int(time.time())}"
    state = AppState(
        session_id=session_id,
        cwd=cwd or os.getcwd(),
        session_config=SessionConfig(model=model),
        **kwargs,
    )
    if persist_path:
        state.set_persist_path(persist_path)
    return state
