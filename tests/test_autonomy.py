from __future__ import annotations

from types import SimpleNamespace
from unittest.mock import patch

import pytest

from openlaoke.core.autonomy import (
    PROFILES,
    adaptive_level,
    guidance,
    resolve_policy,
    step_limit,
    tool_call_limit,
)


def test_profiles_cover_the_five_control_levels() -> None:
    assert PROFILES == ("strict", "tunable", "adaptive", "freehand", "free")
    assert resolve_policy("strict", 50, "model-70b").level == 10
    assert resolve_policy("freehand", 50, "model-1b").level == 90
    assert resolve_policy("free", 50, "model-1b").level == 100


def test_tunable_profile_clamps_and_uses_the_requested_level() -> None:
    assert resolve_policy("tunable", -2, "model-7b").level == 0
    assert resolve_policy("custom", 65, "model-7b").level == 65
    assert resolve_policy("tunable", 120, "model-7b").level == 100


def test_adaptive_profile_uses_model_scale_and_context_window() -> None:
    tiny_small_context, category = adaptive_level("spark-x2.6-1.7b", 4096)
    tiny_large_context, _ = adaptive_level("lfm3-1.7b", 131072)
    large_context, large_category = adaptive_level("model-70b", 131072)

    assert (tiny_small_context, category) == (10, "tiny")
    assert tiny_large_context == 30
    assert (large_context, large_category) == (90, "large")
    assert resolve_policy("adaptive", 99, "model-70b", 8192).level == 75


def test_higher_autonomy_expands_but_bounds_runtime_budgets() -> None:
    assert step_limit(50, 10) < step_limit(50, 90) <= 160
    assert tool_call_limit(20, 10) < tool_call_limit(20, 100) <= 240


def test_guidance_keeps_runtime_boundaries_visible() -> None:
    text = guidance(resolve_policy("free", 50, "model-7b", 32768))

    assert "No additional autonomy workflow" in text
    assert "effective autonomy: 100/100" in text


def test_freehand_and_free_profiles_omit_harness_workflow_prompts() -> None:
    from openlaoke.core.system_prompt import build_system_prompt

    freehand = SimpleNamespace(
        autonomy_profile="freehand",
        autonomy_level=90,
        autonomy_effective_level=90,
        harness_mode="opencode",
        session_config=SimpleNamespace(model="test-model-7b", system_prompt_suffix=""),
        active_skills=[],
        compact_state={},
        get_cwd=lambda: ".",
    )
    prompt = build_system_prompt(freehand, [])

    assert "Harness mode: opencode" not in prompt
    assert "Thorough: read conventions" not in prompt
    assert "Read a file before you Edit it" not in prompt
    assert "Configured tool permissions and runtime safeguards remain in force." in prompt
    assert "minimal harness style" in prompt


@pytest.mark.asyncio
async def test_autonomy_command_persists_numeric_profile() -> None:
    from openlaoke.commands.base import AutonomyCommand, CommandContext

    state = SimpleNamespace(
        autonomy_profile="adaptive",
        autonomy_level=50,
        autonomy_effective_level=50,
        session_config=SimpleNamespace(model="test-model-7b"),
        compact_state={},
        caveman_mode=False,
        caveman_explicit=True,
        _cache_guard=None,
    )
    config = SimpleNamespace(autonomy_profile="adaptive", autonomy_level=50)
    with (
        patch("openlaoke.utils.config.load_config", return_value=config),
        patch("openlaoke.utils.config.save_config") as save,
    ):
        result = await AutonomyCommand().execute(CommandContext(app_state=state, args="65"))

    assert result.success
    assert "tunable (65/100" in result.message
    assert state.autonomy_profile == config.autonomy_profile == "tunable"
    assert state.autonomy_level == config.autonomy_level == 65
    assert state.caveman_mode is False
    save.assert_called_once_with(config)


@pytest.mark.asyncio
async def test_autonomy_command_rejects_out_of_range_values() -> None:
    from openlaoke.commands.base import AutonomyCommand, CommandContext

    state = SimpleNamespace(
        autonomy_profile="adaptive",
        autonomy_level=50,
        session_config=SimpleNamespace(model="test-model"),
    )
    config = SimpleNamespace(autonomy_profile="adaptive", autonomy_level=50)
    with (
        patch("openlaoke.utils.config.load_config", return_value=config),
        patch("openlaoke.utils.config.save_config") as save,
    ):
        result = await AutonomyCommand().execute(CommandContext(app_state=state, args="101"))

    assert not result.success
    assert "0 to 100" in result.message
    save.assert_not_called()


@pytest.mark.asyncio
async def test_autonomy_command_rejects_unknown_profile() -> None:
    from openlaoke.commands.base import AutonomyCommand, CommandContext

    state = SimpleNamespace(
        autonomy_profile="adaptive",
        autonomy_level=50,
        session_config=SimpleNamespace(model="test-model"),
    )
    config = SimpleNamespace(autonomy_profile="adaptive", autonomy_level=50)
    with (
        patch("openlaoke.utils.config.load_config", return_value=config),
        patch("openlaoke.utils.config.save_config") as save,
    ):
        result = await AutonomyCommand().execute(CommandContext(app_state=state, args="turbo"))

    assert not result.success
    assert "Unknown autonomy profile" in result.message
    save.assert_not_called()
