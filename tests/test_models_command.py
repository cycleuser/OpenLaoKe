"""Tests for /models: one numbered list, switch by number.

/model <provider>/<model> stays for scripting, but the everyday move is
"/models, then type a number", so the command has to build that list from what
is actually reachable, number it, and switch on the number.
"""

from __future__ import annotations

import pytest

from openlaoke.commands.base import CommandContext, ModelsCommand
from openlaoke.core.state import create_app_state
from openlaoke.types.providers import MultiProviderConfig, ProviderConfig, ProviderType


class FakeConfig:
    def __init__(self, providers, active="", model=""):
        self.providers = MultiProviderConfig(
            providers=providers, active_provider=active, active_model=model
        )
        self.mode = "balanced"


@pytest.fixture()
def wiring(monkeypatch):
    saved = []
    holder = {"config": None, "saved": saved}

    def load_config():
        return holder["config"]

    def save_config(config):
        saved.append(config)

    monkeypatch.setattr("openlaoke.utils.config.load_config", load_config)
    monkeypatch.setattr("openlaoke.utils.config.save_config", save_config)
    return holder


def _provider(models, default="", key="sk-key-123456"):
    return ProviderConfig(
        provider_type=ProviderType.OPENAI_COMPATIBLE,
        api_key=key,
        base_url="https://example.test/v1",
        default_model=default or (models[0] if models else ""),
        models=list(models),
    )


def _state(tmp_path, model="m"):
    return create_app_state(cwd=str(tmp_path), model=model)


def _ctx(state, args=""):
    return CommandContext(app_state=state, args=args)


def test_listing_numbers_every_reachable_model(wiring, tmp_path) -> None:
    providers = {
        "work": _provider(["qwen4-35b-a3b-strata"]),
        "llm": _provider(["halogen-flash-v2"]),
    }
    wiring["config"] = FakeConfig(providers, active="llm", model="halogen-flash-v2")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(_state(tmp_path))))

    assert result.success
    assert "1." in result.message and "2." in result.message
    assert "llm" in result.message and "halogen-flash-v2" in result.message
    # the active pair is starred
    starred = [line for line in result.message.splitlines() if "*" in line]
    assert starred and "halogen-flash-v2" in starred[0]


def test_a_number_switches_provider_and_model(wiring, tmp_path) -> None:
    providers = {
        "work": _provider(["qwen4-35b-a3b-strata", "gemma-4-26b-a4b-ud-q3_k_m"]),
        "llm": _provider(["halogen-flash-v2"]),
    }
    config = FakeConfig(providers, active="llm", model="halogen-flash-v2")
    wiring["config"] = config
    state = _state(tmp_path, model="halogen-flash-v2")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(state, "1")))

    assert result.success
    assert "work / qwen4-35b-a3b-strata" in result.message
    assert config.providers.active_provider == "work"
    assert config.providers.active_model == "qwen4-35b-a3b-strata"
    assert state.session_config.model == "qwen4-35b-a3b-strata"
    assert wiring["saved"], "the choice has to be written to disk"


def test_a_provider_name_filters_the_list(wiring, tmp_path) -> None:
    providers = {
        "work": _provider(["qwen4-35b-a3b-strata", "gemma-4-26b-a4b-ud-q3_k_m"]),
        "llm": _provider(["halogen-flash-v2"]),
    }
    wiring["config"] = FakeConfig(providers, active="llm", model="halogen-flash-v2")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(_state(tmp_path), "work")))

    assert "qwen4-35b-a3b-strata" in result.message
    assert "gemma-4-26b-a4b-ud-q3_k_m" in result.message
    assert "halogen-flash-v2" not in result.message


def test_providers_without_a_key_are_left_out(wiring, tmp_path) -> None:
    providers = {
        "ready": _provider(["m1"]),
        "nokey": _provider(["m2"], key=""),
    }
    wiring["config"] = FakeConfig(providers, active="ready", model="m1")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(_state(tmp_path))))

    assert "m1" in result.message
    assert "m2" not in result.message


def test_an_out_of_range_number_is_rejected(wiring, tmp_path) -> None:
    wiring["config"] = FakeConfig({"a": _provider(["m1"])}, active="a", model="m1")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(_state(tmp_path), "7")))

    assert not result.success
    assert "out of range" in result.message


def test_labels_are_shown_next_to_the_model(wiring, tmp_path) -> None:
    provider = _provider(["qwen4-35b-a3b-strata"])
    provider.model_labels = {"qwen4-35b-a3b-strata": "35B MoE"}
    wiring["config"] = FakeConfig({"work": provider}, active="work", model="qwen4-35b-a3b-strata")

    result = __import__("asyncio").run(ModelsCommand().execute(_ctx(_state(tmp_path))))

    assert "35B MoE" in result.message
