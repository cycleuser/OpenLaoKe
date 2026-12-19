"""CLI entry point for OpenLaoKe."""

from __future__ import annotations

import argparse
import asyncio
import math
import os
import sys
from typing import Any

from rich.console import Console

from openlaoke import __version__
from openlaoke.core.config_wizard import (
    get_proxy_url,
    run_config_wizard,
    show_current_config,
)
from openlaoke.core.multi_provider_api import MultiProviderClient
from openlaoke.core.repl import REPL
from openlaoke.core.state import create_app_state
from openlaoke.utils.config import AppConfig, load_config, save_config

_VALUE_FLAGS = frozenset(
    {
        "-m",
        "--model",
        "-p",
        "--permission",
        "-c",
        "--cwd",
        "--provider",
        "--api-key",
        "--base-url",
        "--proxy",
        "--max-tokens",
        "--temperature",
        "--request-timeout",
        "--thinking-budget",
        "--reasoning-effort",
        "--mode",
        "--autonomy",
        "--autonomy-level",
        "--max-steps",
        "--max-tool-history",
        "--cors",
        "--bot",
        "--room",
    }
)


def split_argv(argv: list[str]) -> tuple[list[str], list[str]]:
    """Split argv into flags and prompt text.

    Flags that take a value must be listed in ``_VALUE_FLAGS``; otherwise the
    value is mistaken for prompt text and argparse reports "expected one
    argument". Keep this list in sync when adding a value-taking flag.
    """
    prompt_parts: list[str] = []
    filtered_argv: list[str] = []
    args_iter = iter(argv)

    for tok in args_iter:
        if tok.startswith("-"):
            filtered_argv.append(tok)
            if tok in _VALUE_FLAGS:
                val = next(args_iter, "")
                if val:
                    filtered_argv.append(val)
        else:
            prompt_parts.append(tok)
    return filtered_argv, prompt_parts


def _interactive_terminal() -> bool:
    """True when a person could answer a prompt right now."""
    try:
        return bool(sys.stdin.isatty() and sys.stdout.isatty())
    except (AttributeError, ValueError):  # closed or replaced streams
        return False


def _provider_usable(provider: Any) -> bool:
    """True when this provider could answer a request right now.

    Local providers need a responding server; remote providers need credentials.
    """
    from openlaoke.types.providers import ProviderType

    if not getattr(provider, "enabled", True):
        return False
    if provider.provider_type == ProviderType.OPENCODE:
        key = (provider.api_key or os.environ.get("OPENCODE_API_KEY", "")).strip()
        return bool(key) and key != "none"
    if not provider.is_local:
        key = (provider.api_key or "").strip()
        return bool(key) and key != "none"
    try:
        return bool(provider.is_configured())
    except OSError:
        return False


def _pick_usable_provider(config: AppConfig) -> str:
    """Settle on a provider the session can talk to; returns its name or "".

    Three cases, in order: a key exported in the environment for a provider that
    has none yet; the active provider already works; some other configured
    provider works, so make it active. Without this a container whose config
    still points at an Ollama that is not running dies with "All connection
    attempts failed" while a perfectly good key sits in its environment.
    """
    from openlaoke.core.provider_presets import wizard_presets

    providers = config.providers
    for preset in wizard_presets():
        key = os.environ.get(preset.env_var, "") if preset.env_var else ""
        if not key:
            continue
        existing = providers.providers.get(preset.key)
        if existing is not None and (existing.api_key or "").strip():
            continue
        provider = preset.build(api_key=key)
        providers.providers[preset.key] = provider
        providers.active_provider = preset.key
        providers.active_model = provider.get_default_model() or providers.active_model
        return preset.key

    active = providers.get_active_provider()
    if active is not None and _provider_usable(active):
        return providers.active_provider

    for name, provider in providers.providers.items():
        if _provider_usable(provider):
            providers.active_provider = name
            providers.active_model = provider.get_default_model() or providers.active_model
            return name
    return ""


def main() -> None:
    filtered_argv, prompt_parts = split_argv(sys.argv[1:])

    parser = argparse.ArgumentParser(
        prog="openlaoke",
        description="OpenLaoKe - Open-source AI coding assistant",
    )
    parser.add_argument(
        "-v",
        "--version",
        action="version",
        version=f"OpenLaoKe {__version__}",
    )

    parser.add_argument(
        "-m",
        "--model",
        default=None,
        help="Model to use (e.g., gpt-4o, llama3.2, gemma3:1b)",
    )
    parser.add_argument(
        "-p",
        "--permission",
        choices=["default", "auto", "bypass"],
        default=None,
        help="Permission mode (auto/bypass = no confirmations)",
    )
    parser.add_argument(
        "-y",
        "--yes",
        action="store_true",
        help="Auto-approve all tool calls (same as --permission auto)",
    )
    parser.add_argument(
        "-c",
        "--cwd",
        default=None,
        help="Working directory",
    )
    parser.add_argument(
        "--provider",
        default=None,
        help="AI provider to use (any configured key, e.g. deepseek, ollama_cloud, openai)",
    )
    parser.add_argument(
        "--api-key",
        default=None,
        help="API key for the provider",
    )
    parser.add_argument(
        "--base-url",
        default=None,
        help="API base URL (for local/custom providers)",
    )
    parser.add_argument(
        "--proxy",
        default=None,
        help="Proxy URL (e.g., http://127.0.0.1:7890)",
    )
    parser.add_argument(
        "--no-proxy",
        action="store_true",
        help="Disable proxy",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        default=None,
        help="Maximum tokens in response",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        default=None,
        help="Sampling temperature",
    )
    parser.add_argument(
        "--request-timeout",
        type=float,
        default=None,
        help="Provider HTTP request timeout in seconds",
    )
    parser.add_argument(
        "--thinking-budget",
        type=int,
        default=None,
        help="Thinking budget tokens",
    )
    parser.add_argument(
        "--reasoning-effort",
        choices=["", "none", "minimal", "low", "medium", "high"],
        default=None,
        help=("Reasoning effort for reasoning-capable models (default from config, usually low)"),
    )
    parser.add_argument(
        "--mode",
        default=None,
        help=(
            "Harness temperament: balanced (default), pi, jcode, opencode, or deep. "
            "Sets reasoning effort, step budget, tool profile, and prompt directives."
        ),
    )
    parser.add_argument(
        "--autonomy",
        default=None,
        help="Autonomy profile: strict, tunable, adaptive, freehand, or free",
    )
    parser.add_argument(
        "--autonomy-level",
        type=int,
        default=None,
        help="Autonomy level from 0 to 100; selects the tunable profile when used alone",
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--config",
        action="store_true",
        help="Run configuration wizard",
    )
    parser.add_argument(
        "--show-config",
        action="store_true",
        help="Show current configuration",
    )
    parser.add_argument(
        "--local",
        action="store_true",
        help="Enable local mode (for small local models with atomic decomposition, multi-model coordination)",
    )
    parser.add_argument(
        "--caveman",
        action="store_true",
        default=None,
        help="Enable caveman mode (concise output, no pleasantries)",
    )
    parser.add_argument(
        "--no-caveman",
        action="store_true",
        dest="no_caveman",
        help="Disable caveman mode",
    )
    parser.add_argument(
        "--max-tool-history",
        type=int,
        default=4096,
        help="Max bytes per tool result in LLM history (default: 4096)",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help="Max agent steps per turn (default: the active mode's budget)",
    )
    parser.add_argument(
        "--all-tools",
        action="store_true",
        help=(
            "Headless runs: expose the full tool set (web, panel, swarm, memory, ...) "
            "instead of the focused core coding tools."
        ),
    )
    parser.add_argument(
        "--bot",
        default=None,
        help="Send the prompt to a named bot (bot mode)",
    )
    parser.add_argument(
        "--room",
        default=None,
        help="Send the prompt to a bot group room (implies --bot mode)",
    )

    args = parser.parse_args(filtered_argv)
    args.prompt = " ".join(prompt_parts) if prompt_parts else None
    if args.request_timeout is not None:
        if not math.isfinite(args.request_timeout) or not 1 <= args.request_timeout <= 3600:
            parser.error("--request-timeout must be between 1 and 3600 seconds")
        os.environ["OPENLAOKE_REQUEST_TIMEOUT"] = str(args.request_timeout)
    if args.temperature is not None and (
        not math.isfinite(args.temperature) or not 0 <= args.temperature <= 2
    ):
        parser.error("--temperature must be between 0 and 2")

    console = Console(force_terminal=True)

    config = load_config()

    if args.show_config:
        show_current_config(config)
        return

    if args.config or config.first_run or not config.providers.has_provider_selected():
        before = config.providers.active_provider
        settled = "" if args.config or args.provider else _pick_usable_provider(config)
        if settled:
            config.first_run = False
            save_config(config)
            if settled != before:
                console.print(f"[green]Using {settled}.[/green]")
        elif args.config or _interactive_terminal():
            try:
                config = run_config_wizard(config)
            except (EOFError, KeyboardInterrupt):
                # Ctrl-D and Ctrl-C at a prompt are a decision, not a crash.
                console.print("\n[yellow]Configuration cancelled.[/yellow]")
                raise SystemExit(1) from None
            config.first_run = False
            save_config(config)
            if args.config:
                return
        elif args.provider:
            # No terminal, but the session already has something to talk to, so
            # the questions are optional. Asking them here is what raised
            # EOFError out of main() in a pipeline or a container.
            config.first_run = False
            save_config(config)
        else:
            # The wizard is a series of prompts. With no terminal to answer in
            # (a pipe, a cron job, a closed stdin) the first one raised EOFError
            # out of main() and the tool died with a traceback instead of saying
            # what to do. Docker images and CI hit exactly this.
            console.print(
                "[red]No provider is configured, and there is no terminal to ask in.[/red]"
            )
            console.print(
                "Run 'openlaoke --config' once in a terminal, or set the provider's API key "
                "environment variable (for example ANTHROPIC_API_KEY) and run again."
            )
            raise SystemExit(1)

    # Apply command-line overrides
    if args.provider:
        if args.provider in config.providers.providers:
            config.providers.active_provider = args.provider
        else:
            console.print(f"[red]Unknown provider: {args.provider}[/red]")
            return

    if args.api_key:
        provider = config.providers.get_active_provider()
        if provider:
            provider.api_key = args.api_key

    if args.base_url:
        provider = config.providers.get_active_provider()
        if provider:
            provider.base_url = args.base_url

    if args.model:
        config.providers.active_model = args.model

    from openlaoke.core.autonomy import is_valid_profile, normalize_profile

    if args.autonomy is not None:
        if not is_valid_profile(args.autonomy):
            console.print(
                f"[red]Unknown autonomy profile: {args.autonomy}[/red] "
                "(choose strict, tunable, adaptive, freehand, or free)"
            )
            return
        config.autonomy_profile = normalize_profile(args.autonomy)
    if args.autonomy_level is not None:
        if not 0 <= args.autonomy_level <= 100:
            console.print("[red]Autonomy level must be from 0 to 100.[/red]")
            return
        if args.autonomy and config.autonomy_profile != "tunable":
            console.print("[red]--autonomy-level can only be used with the tunable profile.[/red]")
            return
        if not args.autonomy:
            config.autonomy_profile = "tunable"
        config.autonomy_level = args.autonomy_level

    if args.thinking_budget:
        config.thinking_budget = args.thinking_budget

    if args.no_proxy:
        config.proxy_mode = "none"
        config.proxy_url = ""
    elif args.proxy:
        config.proxy_mode = "custom"
        config.proxy_url = args.proxy

    cwd = args.cwd or os.getcwd()

    persist_dir = os.path.expanduser("~/.openlaoke/sessions")
    os.makedirs(persist_dir, exist_ok=True)
    persist_path = os.path.join(persist_dir, f"session_{int(__import__('time').time())}.json")

    app_state = create_app_state(
        cwd=cwd,
        model=config.providers.get_active_model(),
        persist_path=persist_path,
    )
    app_state.session_config.model = config.providers.get_active_model()
    app_state.session_config.thinking_budget = config.thinking_budget
    app_state.session_config.max_tokens = config.max_tokens
    app_state.session_config.temperature = config.temperature

    from openlaoke.core.harness_modes import get_mode, is_valid_mode

    if args.mode is not None and not is_valid_mode(args.mode):
        console.print(
            f"[red]Unknown mode: {args.mode}[/red] (choose balanced, pi, jcode, opencode, or deep)"
        )
        return

    if args.mode is not None:
        mode = get_mode(args.mode)
        config.mode = mode.key
        effort = mode.reasoning_effort
    else:
        mode = get_mode(config.mode)
        effort = config.reasoning_effort
        if not effort or effort == mode.reasoning_effort:
            effort = mode.reasoning_effort

    if args.reasoning_effort is not None:
        effort = args.reasoning_effort
    config.reasoning_effort = effort
    app_state.session_config.reasoning_effort = effort
    app_state.harness_mode = mode.key
    app_state.autonomy_profile = config.autonomy_profile
    app_state.autonomy_level = config.autonomy_level

    if config.auto_approve_all:
        from openlaoke.types.core_types import PermissionMode

        app_state.permission_config.mode = PermissionMode.AUTO
        app_state.auto_accept = True

    if args.max_tokens:
        config.max_tokens = args.max_tokens
        app_state.session_config.max_tokens = args.max_tokens
    if args.temperature is not None:
        config.temperature = args.temperature
        app_state.session_config.temperature = args.temperature
    if args.thinking_budget:
        config.thinking_budget = args.thinking_budget
    if args.permission:
        from openlaoke.types.core_types import PermissionMode

        app_state.permission_config.mode = PermissionMode(args.permission)
    if args.yes:
        from openlaoke.types.core_types import PermissionMode

        app_state.permission_config.mode = PermissionMode.AUTO
        app_state.auto_accept = True
    if args.verbose:
        app_state.verbose = True
    if args.local:
        app_state.local_mode = True

    # Handle --caveman / --no-caveman
    if args.caveman is True:
        app_state.caveman_mode = True
        app_state.caveman_explicit = True
    elif args.no_caveman:
        app_state.caveman_mode = False
        app_state.caveman_explicit = True
    if args.max_tool_history:
        app_state.max_tool_history = args.max_tool_history
    app_state.max_steps = args.max_steps if args.max_steps is not None else mode.max_steps
    app_state.max_steps_explicit = args.max_steps is not None
    app_state.use_all_tools = args.all_tools or mode.all_tools

    app_state.multi_provider_config = config.providers
    app_state.app_config = config
    app_state.world_info = bool(getattr(config, "world_info", True))

    if args.bot or args.room:
        if not args.prompt:
            console.print("[bold red]--bot/--room needs a prompt to send.[/bold red]")
            sys.exit(2)
        asyncio.run(_run_bot_prompt(args.prompt, app_state, config, args.bot, args.room))
    elif args.prompt:
        asyncio.run(_run_non_interactive(args.prompt, app_state, config))
    else:
        asyncio.run(_run_interactive(app_state, config))


async def _run_interactive(app_state, config) -> None:
    repl = REPL(app_state)
    repl.app_config = config
    await repl.run()


async def _run_bot_prompt(
    prompt: str,
    app_state,
    config,
    bot: str | None,
    room: str | None,
) -> None:
    from openlaoke.core.bot_mode import get_bot_mode, slug

    console = Console()
    mode = get_bot_mode(app_state)
    try:
        if room:
            turns = await mode.room_send(room, prompt)
            if not turns:
                console.print("(nobody in the room had anything to add)")
            for turn in turns:
                print(f"@{slug(turn.member)}: {turn.text}")
        else:
            assert bot is not None
            reply = await mode.ask(bot, prompt)
            print(reply or "(the bot stayed silent)")
        for item in await mode.drain():
            print(
                f"🔔 @{slug(item['bot'])} <- @{slug(item['from'])}: "
                f"{item.get('reply') or '(stayed silent)'}"
            )
    except ValueError as exc:
        console.print(f"[bold red]Error:[/bold red] {exc}")
        sys.exit(1)

    print(f"\n--- Session cost: ${app_state.cost_info.total_cost:.4f} ---")


async def _run_non_interactive(prompt: str, app_state, config) -> None:
    from openlaoke.core.engine import STOP_ERROR, EnginePolicy, run_loop
    from openlaoke.core.system_prompt import build_system_prompt
    from openlaoke.core.tool import ToolRegistry
    from openlaoke.tools.register import register_all_tools, register_core_tools
    from openlaoke.types.core_types import MessageRole, UserMessage

    console = Console()

    registry = ToolRegistry()
    if getattr(app_state, "use_all_tools", False):
        register_all_tools(registry)
    else:
        register_core_tools(registry)

    proxy_url = get_proxy_url(config)
    api = MultiProviderClient(config.providers, proxy=proxy_url)

    app_state.add_message(UserMessage(role=MessageRole.USER, content=prompt))

    # Give the prompt a share of the real window when one can be resolved, so a
    # small local model's rules are not silently truncated. Required blocks
    # (the rules) always survive; only optional context can be dropped.
    from openlaoke.core.model_discovery import get_effective_context_limit
    from openlaoke.core.prompt_budget import budget_for_window

    provider = config.providers.get_active_provider() if config.providers else None
    window = (
        await get_effective_context_limit(provider, app_state.session_config.model)
        if provider
        else None
    )
    app_state.compact_state["model_window"] = window
    from openlaoke.core.autonomy import resolve_policy

    autonomy_policy = resolve_policy(
        app_state.autonomy_profile,
        app_state.autonomy_level,
        app_state.session_config.model,
        window,
    )
    app_state.autonomy_effective_level = autonomy_policy.level
    system_prompt = build_system_prompt(
        app_state, registry.get_all_for_prompt(), max_tokens=budget_for_window(window)
    )
    messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]

    from openlaoke.core.harness_modes import get_mode

    mode = get_mode(getattr(app_state, "harness_mode", None))
    kwargs = engine_kwargs_for(app_state, mode)
    from openlaoke.utils.markdown_render import render_markdown

    policy = EnginePolicy(
        **kwargs,
        tools=registry.get_all_for_prompt(),
        on_text=lambda text: render_markdown(console, text),
    )

    try:
        result = await run_loop(
            app_state=app_state,
            api=api,
            registry=registry,
            system_prompt=system_prompt,
            messages=messages,
            policy=policy,
            send_kwargs={
                "max_tokens": config.max_tokens,
                "temperature": config.temperature,
                "reasoning_effort": getattr(config, "reasoning_effort", ""),
            },
        )
    finally:
        await api.close()

    if result.stop_reason == STOP_ERROR:
        console.print(f"\n[bold red]Error:[/bold red] {result.error}")
        sys.exit(1)

    if os.environ.get("OPENLAOKE_STATS"):
        usage = app_state.token_usage
        print(
            f"[stats] steps={result.iterations} "
            f"input_tokens={usage.input_tokens} output_tokens={usage.output_tokens}"
        )

    print(f"\n--- Session cost: ${app_state.cost_info.total_cost:.4f} ---")


def engine_kwargs_for(app_state: Any, mode: Any) -> dict[str, Any]:
    """Engine knobs for a non-interactive run, honouring ``--max-steps``."""
    from openlaoke.core.harness_modes import engine_kwargs

    kwargs = engine_kwargs(mode)
    explicit_steps = getattr(app_state, "max_steps_explicit", False)
    if explicit_steps:
        kwargs["max_iterations"] = getattr(app_state, "max_steps", None) or mode.max_steps
    elif hasattr(app_state, "autonomy_profile"):
        configured_steps = getattr(app_state, "max_steps", None) or mode.max_steps
        if configured_steps != mode.max_steps:
            kwargs["max_iterations"] = configured_steps
            return kwargs
        from openlaoke.core.autonomy import resolve_policy, step_limit

        model = getattr(getattr(app_state, "session_config", None), "model", "")
        context_window = getattr(app_state, "compact_state", {}).get("model_window")
        level = resolve_policy(
            app_state.autonomy_profile,
            getattr(app_state, "autonomy_level", 50),
            model,
            context_window,
        ).level
        kwargs["max_iterations"] = step_limit(configured_steps, level)
    else:
        kwargs["max_iterations"] = getattr(app_state, "max_steps", None) or mode.max_steps
    return kwargs


if __name__ == "__main__":
    main()
