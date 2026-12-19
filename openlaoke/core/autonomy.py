"""Selectable model-guidance levels, separate from the harness presets."""

from __future__ import annotations

from dataclasses import dataclass

from openlaoke.core.small_model_optimizations import estimate_model_size_from_name

PROFILES = ("strict", "tunable", "adaptive", "freehand", "free")
ALIASES = {"custom": "tunable", "open": "free", "unrestricted": "free"}
PROFILE_LEVELS = {
    "strict": 10,
    "freehand": 90,
    "free": 100,
}


@dataclass(frozen=True)
class AutonomyPolicy:
    profile: str
    level: int
    model_size: str
    context_window: int | None


def normalize_profile(profile: str | None) -> str:
    value = (profile or "adaptive").strip().lower()
    value = ALIASES.get(value, value)
    return value if value in PROFILES else "adaptive"


def is_valid_profile(profile: str | None) -> bool:
    value = (profile or "").strip().lower()
    return ALIASES.get(value, value) in PROFILES


def includes_harness_directives(profile: str | None) -> bool:
    return normalize_profile(profile) not in ("freehand", "free")


def adaptive_level(model: str, context_window: int | None) -> tuple[int, str]:
    model_size = estimate_model_size_from_name(model)
    level = {"tiny": 20, "small": 40, "medium": 65, "large": 80}.get(model_size, 50)
    if context_window and context_window < 8192:
        level -= 10
    elif context_window and context_window < 32768:
        level -= 5
    elif context_window and context_window >= 131072:
        level += 10
    elif context_window and context_window >= 65536:
        level += 5
    return min(90, max(10, level)), model_size


def resolve_policy(
    profile: str | None,
    level: int,
    model: str,
    context_window: int | None = None,
) -> AutonomyPolicy:
    selected = normalize_profile(profile)
    model_size = estimate_model_size_from_name(model)
    if selected == "adaptive":
        effective_level, model_size = adaptive_level(model, context_window)
    elif selected == "tunable":
        effective_level = min(100, max(0, int(level)))
    else:
        effective_level = PROFILE_LEVELS[selected]
    return AutonomyPolicy(selected, effective_level, model_size, context_window)


def step_limit(base_steps: int, level: int) -> int:
    multiplier = 0.5 + min(100, max(0, level)) / 100 * 1.5
    return min(160, max(1, round(base_steps * multiplier)))


def tool_call_limit(base_limit: int, level: int) -> int:
    multiplier = 0.5 + min(100, max(0, level)) / 100 * 1.5
    return min(240, max(6, round(base_limit * multiplier)))


def guidance(policy: AutonomyPolicy) -> str:
    details = (
        f"Profile: {policy.profile}; effective autonomy: {policy.level}/100; "
        f"model category: {policy.model_size}"
    )
    if policy.context_window:
        details += f"; context window: {policy.context_window} tokens"
    details += "."

    if policy.profile == "strict":
        instruction = (
            "Use a narrow, explicit workflow: inspect relevant files, make the smallest change, "
            "verify it, and stop. Respect the user's stated boundaries."
        )
    elif policy.profile == "tunable":
        if policy.level < 30:
            instruction = "Use a narrow workflow, inspect before editing, and verify the result."
        elif policy.level < 70:
            instruction = (
                "Follow project conventions and use judgment about planning and verification."
            )
        elif policy.level < 95:
            instruction = "Choose an efficient workflow and avoid unnecessary narration or process."
        else:
            instruction = (
                "Choose the workflow and tools that best complete the task; avoid extra process."
            )
    elif policy.profile == "adaptive":
        instruction = (
            "Adjust the amount of planning and detail to the inferred model capability and "
            "available context; use more explicit steps when either is limited."
        )
    elif policy.profile == "freehand":
        instruction = (
            "Use a minimal harness style: decide the workflow yourself, act directly, and add "
            "planning or verification only when useful."
        )
    else:
        instruction = (
            "No additional autonomy workflow is imposed; choose an efficient way to complete "
            "the task."
        )
    return f"## Autonomy policy\n{details}\n{instruction}"
