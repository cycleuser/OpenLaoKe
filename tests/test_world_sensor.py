"""Tests for the world sensor: machine facts, sources, fallback, secrecy."""

from __future__ import annotations

import sys
import types

from openlaoke.core.world_sensor import WorldSensor


def _fake_pysinfo(info: dict):
    module = types.ModuleType("pysinfo")
    module.get_system_info = lambda: dict(info)
    return module


def _fake_modelsensor(data: dict):
    module = types.ModuleType("modelsensor")

    class ModelSensor:
        def collect_all_data(self, include_location: bool = False) -> dict:
            return dict(data)

    module.ModelSensor = ModelSensor
    return module


PYSINFO = {
    "os": "macOS 27.0.1",
    "hostname": "MacBook",
    "cpu_model": "Apple M4",
    "cpu_arch": "arm64",
    "cpu_cores": "10 (Physical), 10 (Logical)",
    "memory": "5.50 GB / 16.00 GB (83.8%)",
    "disk": "12.72 GB / 228.27 GB (55.4%)",
    "gpus": ["Apple M4"],
    "uptime": "8d 10h 51m",
    "python_version": "3.14.10 (CPython)",
    "shell": "/bin/zsh",
    "ip_address": "192.168.1.23",
}

MODELSENSOR = {
    "time": {
        "formatted_time": "2026-12-08 07:40:45",
        "timezone": "CST",
        "weekday": "Tuesday",
    },
    "system": {"system": "Darwin", "machine": "arm64"},
    "resources": {
        "cpu": {"usage_percent": 12.5, "count": 10},
        "memory": {"total_gb": 16.0, "available_gb": 7.25},
    },
    "environment": {
        "environment_variables": {"OPENAI_API_KEY": "sk-secret-value", "SECRET": "x"},
        "runtime_context": {"is_conda": True, "is_docker": False},
    },
}


def test_both_sources_are_rendered(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pysinfo", _fake_pysinfo(PYSINFO))
    monkeypatch.setitem(sys.modules, "modelsensor", _fake_modelsensor(MODELSENSOR))

    sensor = WorldSensor(auto_start=False)
    block = sensor.refresh()

    assert "macOS 27.0.1" in block
    assert "Apple M4" in block
    assert "16.00 GB" in block
    assert "GPU Apple M4" in block
    assert "2026-12-08 07:40:45" in block
    assert "Tuesday" in block
    assert "conda" in block
    assert sensor.sources == ["pysinfo", "modelsensor"]


def test_environment_variables_never_reach_the_block(monkeypatch) -> None:
    """modelsensor returns os.environ; a block that carried it would leak keys."""
    monkeypatch.setitem(sys.modules, "pysinfo", _fake_pysinfo(PYSINFO))
    monkeypatch.setitem(sys.modules, "modelsensor", _fake_modelsensor(MODELSENSOR))

    block = WorldSensor(auto_start=False).refresh()

    assert "OPENAI_API_KEY" not in block
    assert "sk-secret-value" not in block


def test_no_optional_library_still_says_something(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pysinfo", None)
    monkeypatch.setitem(sys.modules, "modelsensor", None)

    sensor = WorldSensor(auto_start=False)
    block = sensor.refresh()

    assert "Machine:" in block
    assert "Tooling: Python" in block
    assert sensor.sources == []


def test_a_broken_library_is_not_an_error(monkeypatch) -> None:
    module = types.ModuleType("pysinfo")

    def boom():
        raise RuntimeError("nvml exploded")

    module.get_system_info = boom
    monkeypatch.setitem(sys.modules, "pysinfo", module)
    monkeypatch.setitem(sys.modules, "modelsensor", None)

    sensor = WorldSensor(auto_start=False)
    block = sensor.refresh()

    assert block
    assert "pysinfo" not in sensor.sources


def test_the_cached_block_is_reused_until_refreshed(monkeypatch) -> None:
    calls = {"n": 0}
    module = types.ModuleType("pysinfo")

    def counted():
        calls["n"] += 1
        return dict(PYSINFO)

    module.get_system_info = counted
    monkeypatch.setitem(sys.modules, "pysinfo", module)
    monkeypatch.setitem(sys.modules, "modelsensor", None)

    sensor = WorldSensor(auto_start=False)
    first = sensor.refresh()
    second = sensor.to_context_block()
    assert first == second
    assert calls["n"] == 1

    sensor.refresh()
    assert calls["n"] == 2


def test_waiting_for_a_slow_collection_times_out(monkeypatch) -> None:
    monkeypatch.setitem(sys.modules, "pysinfo", None)
    monkeypatch.setitem(sys.modules, "modelsensor", None)

    sensor = WorldSensor(auto_start=False)
    # Nothing has been collected yet: the caller gets "" instead of blocking.
    assert sensor.to_context_block(timeout=0.01) == ""


def test_the_environment_can_turn_collection_off(monkeypatch) -> None:
    monkeypatch.setenv("OPENLAOKE_WORLD", "0")
    monkeypatch.setitem(sys.modules, "pysinfo", None)
    monkeypatch.setitem(sys.modules, "modelsensor", None)

    sensor = WorldSensor()

    assert sensor.to_context_block(timeout=0.01) == ""


# --------------------------------------------------------------------------- #
# /world
# --------------------------------------------------------------------------- #
def _state():
    from openlaoke.core.state import create_app_state

    return create_app_state(cwd="/tmp")


def _run_world(args: str = ""):
    import asyncio

    from openlaoke.commands.base import CommandContext, WorldCommand

    return asyncio.run(WorldCommand().execute(CommandContext(app_state=_state(), args=args)))


class _FakeSensor:
    def __init__(self) -> None:
        self.sources = ["pysinfo"]
        self.last_error = ""
        self.refreshed = 0

    def to_context_block(self, timeout: float = 2.0) -> str:
        return "Machine: macOS (arm64)"

    def refresh(self, timeout: float = 10.0) -> str:
        self.refreshed += 1
        return "Machine: macOS (arm64), re-sampled"


def test_world_command_shows_the_block_and_its_sources() -> None:
    state = _state()
    state._world_sensor = _FakeSensor()

    import asyncio

    from openlaoke.commands.base import CommandContext, WorldCommand

    result = asyncio.run(WorldCommand().execute(CommandContext(app_state=state, args="")))

    assert result.success
    assert "Machine: macOS (arm64)" in result.message
    assert "/world refresh" in result.message


def test_world_refresh_recollects() -> None:
    state = _state()
    sensor = _FakeSensor()
    state._world_sensor = sensor

    import asyncio

    from openlaoke.commands.base import CommandContext, WorldCommand

    result = asyncio.run(WorldCommand().execute(CommandContext(app_state=state, args="refresh")))

    assert sensor.refreshed == 1
    assert "re-sampled" in result.message


def test_world_command_explains_how_to_turn_it_on() -> None:
    result = _run_world()

    assert result.success
    assert "world_info" in result.message
