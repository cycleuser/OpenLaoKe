"""Machine facts for the agent: what this computer is and what time it is.

The agent otherwise learns its machine by running ``uname``, ``sysctl`` and
``df`` on the first turn of every session, and it guesses the local time from
the model's training data. Both are avoidable: the facts do not change during
a session, so they are collected once, cached, and injected into the runtime
context block.

Two optional libraries are used as sources, in priority order:

* ``pysinfo`` (EasyCam/Pysinfo) — OS, CPU, GPU, RAM, disk, uptime.
* ``modelsensor`` (EasyCam/ModelSensor) — local time, timezone, runtime
  context (conda/docker), Python environment.

Neither is required. When both are missing the sensor falls back to
``platform`` and, if present, ``psutil``, so the block is never empty and the
feature is never a hard dependency. Collection runs in a background thread:
``pysinfo`` probes the GPU and ``modelsensor`` samples CPU usage, which
together cost about two seconds, and no session should wait for that.
"""

from __future__ import annotations

import datetime
import os
import platform
import re
import socket
import threading
import time
from typing import Any

DEFAULT_TTL_SECONDS = 900.0
DEFAULT_WAIT_SECONDS = 2.0


class WorldSensor:
    """Collect machine facts once, then answer from cache."""

    def __init__(
        self,
        *,
        ttl_seconds: float = DEFAULT_TTL_SECONDS,
        include_location: bool = False,
        auto_start: bool = True,
    ) -> None:
        self._ttl = ttl_seconds
        self._include_location = include_location
        if os.environ.get("OPENLAOKE_WORLD", "").strip().lower() in {"0", "off", "false", "no"}:
            auto_start = False
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None
        self._block = ""
        self._sources: list[str] = []
        self._collected_at = 0.0
        self._last_error = ""
        if auto_start:
            self.prewarm()

    def prewarm(self) -> None:
        """Start collecting in the background; harmless if already running."""
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._thread = threading.Thread(
                target=self._collect_into_cache, name="world-sensor", daemon=True
            )
            self._thread.start()

    def to_context_block(self, timeout: float = DEFAULT_WAIT_SECONDS) -> str:
        """The cached block, waiting at most ``timeout`` for a first collection.

        An empty string means "nothing to say yet", which the caller treats as
        "no world block this turn".
        """
        if not self._ready.is_set():
            self._ready.wait(timeout)
        with self._lock:
            block = self._block
            stale = self._collected_at and (time.monotonic() - self._collected_at) > self._ttl
        if stale:
            self.prewarm()
        return block

    def refresh(self, timeout: float = 10.0) -> str:
        """Collect again, synchronously, and return the new block."""
        self._ready.clear()
        self._collect_into_cache()
        self._ready.wait(timeout)
        with self._lock:
            return self._block

    @property
    def sources(self) -> list[str]:
        with self._lock:
            return list(self._sources)

    @property
    def last_error(self) -> str:
        with self._lock:
            return self._last_error

    def _collect_into_cache(self) -> None:
        block = ""
        sources: list[str] = []
        error = ""
        try:
            pysinfo_facts = _from_pysinfo()
            if pysinfo_facts:
                sources.append("pysinfo")
            modelsensor_facts = _from_modelsensor(self._include_location)
            if modelsensor_facts:
                sources.append("modelsensor")
            block = _render(pysinfo_facts, modelsensor_facts, _from_builtin(), sources)
        except Exception as exc:
            error = f"{type(exc).__name__}: {exc}"
        with self._lock:
            self._block = block
            self._sources = sources
            self._collected_at = time.monotonic()
            self._last_error = error
        self._ready.set()


def _from_pysinfo() -> dict[str, Any]:
    try:
        import pysinfo
    except Exception:
        return {}
    try:
        info = pysinfo.get_system_info()
    except Exception:
        return {}
    if not isinstance(info, dict):
        return {}
    return info


def _from_modelsensor(include_location: bool) -> dict[str, Any]:
    try:
        from modelsensor import ModelSensor
    except Exception:
        return {}
    try:
        data = ModelSensor().collect_all_data(include_location=include_location)
    except Exception:
        return {}
    if not isinstance(data, dict):
        return {}
    # The library hands back the whole environment, secrets included. Only the
    # handful of stable facts below are kept; os.environ never travels.
    return data


def _from_builtin() -> dict[str, Any]:
    facts: dict[str, Any] = {
        "system": platform.system(),
        "release": platform.release(),
        "machine": platform.machine(),
        "hostname": socket.gethostname(),
        "python": platform.python_version(),
    }
    try:
        import psutil

        facts["memory_total_gb"] = round(psutil.virtual_memory().total / (1024**3), 1)
        facts["cpu_count"] = psutil.cpu_count()
    except Exception:
        pass
    return facts


_USAGE = re.compile(r"/\s*([\d.]+\s*[KMGT]?B)\s*\(([\d.]+)%\)")
_TOTAL = re.compile(r"([\d.]+\s*[KMGT]?B)\s*/\s*([\d.]+\s*[KMGT]?B)")


def _usage(text: str) -> str:
    """'5.50 GB / 16.00 GB (83.8%)' -> '16.00 GB (83.8% used)'."""
    match = _TOTAL.search(str(text))
    if not match:
        return str(text)
    total = match.group(2)
    percent = _USAGE.search(str(text))
    if percent:
        return f"{total} ({percent.group(2)}% used)"
    return total


def _join(parts: list[str], sep: str = ", ") -> str:
    return sep.join(part for part in parts if part)


def _render(
    pysinfo_facts: dict[str, Any],
    modelsensor_facts: dict[str, Any],
    builtin: dict[str, Any],
    sources: list[str],
) -> str:
    lines: list[str] = []

    if pysinfo_facts:
        os_name = pysinfo_facts.get("os") or builtin["system"]
        arch = pysinfo_facts.get("cpu_arch") or builtin["machine"]
        host = pysinfo_facts.get("hostname") or builtin["hostname"]
        header = f"Machine: {os_name} ({arch}, {host})"
        cpu = pysinfo_facts.get("cpu_model") or ""
        cores = pysinfo_facts.get("cpu_cores") or ""
        physical = cores.split("(")[0].strip() if cores else ""
        cores_text = f"{physical} cores" if physical else ""
        lines.append(_join([header, cpu, cores_text]))
        memory = pysinfo_facts.get("memory")
        disk = pysinfo_facts.get("disk")
        gpus = pysinfo_facts.get("gpus") or []
        hardware = []
        if memory:
            hardware.append(f"RAM {_usage(memory)}")
        if disk:
            hardware.append(f"disk {_usage(disk)}")
        for gpu in gpus:
            hardware.append(f"GPU {gpu}")
        if pysinfo_facts.get("uptime"):
            hardware.append(f"up {pysinfo_facts['uptime']}")
        if hardware:
            lines.append("Hardware: " + _join(hardware))
        tooling = [
            f"Python {pysinfo_facts.get('python_version') or builtin['python']}",
        ]
        if pysinfo_facts.get("shell"):
            tooling.append(f"shell {pysinfo_facts['shell']}")
        if pysinfo_facts.get("ip_address"):
            tooling.append(f"address {pysinfo_facts['ip_address']}")
        lines.append("Tooling: " + _join(tooling))
    else:
        os_name = builtin["system"]
        header = (
            f"Machine: {os_name} {builtin['release']} ({builtin['machine']}, {builtin['hostname']})"
        )
        parts = [header]
        lines.append(_join(parts))
        hardware = []
        if builtin.get("memory_total_gb"):
            hardware.append(f"RAM {builtin['memory_total_gb']} GB")
        if builtin.get("cpu_count"):
            hardware.append(f"{builtin['cpu_count']} logical cores")
        if hardware:
            lines.append("Hardware: " + _join(hardware))
        lines.append(f"Tooling: Python {builtin['python']}")

    time_info = (modelsensor_facts or {}).get("time") or {}
    stamp = time_info.get("formatted_time")
    zone = time_info.get("timezone")
    weekday = time_info.get("weekday")
    if stamp:
        clock = _join([stamp, zone or ""], sep=" ")
        detail = _join([weekday or "", f"UTC{_utc_offset()}"], sep="; ")
        lines.append(f"Local time: {clock} ({detail})")
    else:
        now = datetime.datetime.now().astimezone()
        lines.append(
            f"Local time: {now:%Y-%m-%d %H:%M} {now.tzname() or ''} "
            f"({now:%A}; UTC{now.strftime('%z')[:3]}:{now.strftime('%z')[3:]})"
        )

    context = _runtime_context(modelsensor_facts, builtin)
    if context:
        lines.append("Runtime: " + _join(context))

    if sources:
        lines.append(f"Sources: {', '.join(sources)}; sampled once per session")
    return "\n".join(lines)


def _utc_offset() -> str:
    offset = datetime.datetime.now().astimezone().strftime("%z")
    if len(offset) == 5:
        return f"{offset[:3]}:{offset[3:]}"
    return offset or "+00:00"


def _runtime_context(modelsensor_facts: dict[str, Any], builtin: dict[str, Any]) -> list[str]:
    facts: list[str] = []
    environment = (modelsensor_facts or {}).get("environment") or {}
    runtime = environment.get("runtime_context") or {}
    if runtime.get("is_docker"):
        facts.append("docker")
    if runtime.get("is_conda"):
        facts.append("conda")
    if runtime.get("is_virtual_env"):
        facts.append("virtualenv")
    resources = (modelsensor_facts or {}).get("resources") or {}
    memory = resources.get("memory") or {}
    if memory.get("available_gb") is not None:
        facts.append(f"{memory['available_gb']} GB RAM free")
    cpu = resources.get("cpu") or {}
    if cpu.get("usage_percent") is not None:
        facts.append(f"CPU {cpu['usage_percent']}%")
    return facts
