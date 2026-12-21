from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
BUDGETS = {
    "quick": {
        "timeout_seconds": 90,
        "request_timeout_seconds": 60,
        "max_steps": 12,
        "max_tokens": 1024,
        "context_window": 8192,
        "server_start_timeout": 120,
    },
    "standard": {
        "timeout_seconds": 180,
        "request_timeout_seconds": 300,
        "max_steps": 25,
        "max_tokens": 2048,
        "context_window": 16384,
        "server_start_timeout": 120,
    },
    "patient": {
        "timeout_seconds": 360,
        "request_timeout_seconds": 300,
        "max_steps": 50,
        "max_tokens": 4096,
        "context_window": 16384,
        "server_start_timeout": 180,
    },
    "long": {
        "timeout_seconds": 600,
        "request_timeout_seconds": 540,
        "max_steps": 80,
        "max_tokens": 8192,
        "context_window": 32768,
        "server_start_timeout": 240,
    },
}
HARNESS_MODES = ("pi", "jcode", "balanced", "opencode", "deep")
AUTONOMY_PROFILES = ("strict", "tunable", "adaptive", "freehand", "free")
MODELS = {
    "lfm3": {
        "label": "LFM3 1.7B Q4_K_M",
        "alias": "lfm3-1.7b-q4",
        "path": Path("/Users/fred/models/LFM3-1.7B-GGUF/LFM3-1.7B-Q4_K_M.gguf"),
    },
    "spark": {
        "label": "Spark X2.6 1.7B Q4_K_M",
        "alias": "spark-2.6-1.7b-q4",
        "path": Path("/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-Q4_K_M.gguf"),
    },
}

sys.path.insert(0, str(ROOT))
harness_matrix = importlib.import_module("bench.harness_matrix")
coding_suite = importlib.import_module("bench.sota_matrix")
daily_suite = importlib.import_module("bench.daily_matrix")

coding_suite.DEV_PYTHON = sys.executable
harness_matrix.DEV_PYTHON = sys.executable


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sanitized_env(home: Path, work: Path, request_timeout: int) -> dict[str, str]:
    path = os.environ.get("PATH", "")
    conda_bin = str(Path(sys.executable).parent)
    return {
        "HOME": str(home),
        "PATH": f"{conda_bin}:/opt/homebrew/bin:/usr/bin:/bin:/usr/sbin:/sbin:{path}",
        "PWD": str(work),
        "PYTHONPATH": str(ROOT),
        "PYTHONUNBUFFERED": "1",
        "LANG": "en_US.UTF-8",
        "NO_PROXY": "*",
        "no_proxy": "*",
        "LOCAL_LLM_KEY": "local",
        "OPENLAOKE_REQUEST_TIMEOUT": str(request_timeout),
        "TMPDIR": str(work / "tmp"),
    }


def wait_for_server(port: int, timeout: float = 120) -> None:
    deadline = time.monotonic() + timeout
    url = f"http://127.0.0.1:{port}/health"
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=2) as response:
                if response.status == 200:
                    return
        except (OSError, urllib.error.URLError):
            time.sleep(1)
    raise TimeoutError(f"llama-server did not become ready at {url}")


def tasks() -> list[tuple[str, str, Any, Any]]:
    rows = [
        ("coding", key, task, coding_suite.VERIFIERS[task.verifier])
        for key, task in coding_suite.TASKS.items()
    ]
    rows.extend(
        ("daily", key, task, daily_suite.VERIFIERS[task.verifier])
        for key, task in daily_suite.TASKS.items()
    )
    return rows


def self_evaluate(
    port: int,
    model: str,
    task_prompt: str,
    work: Path,
    timeout: int,
) -> dict[str, Any]:
    started = time.monotonic()
    materials = []
    total_chars = 0
    supported = {
        ".csv",
        ".html",
        ".js",
        ".json",
        ".md",
        ".py",
        ".sh",
        ".sql",
        ".txt",
        ".ts",
        ".xml",
        ".yaml",
        ".yml",
    }
    for path in sorted(work.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in supported:
            continue
        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        remaining = 24000 - total_chars
        if remaining <= 0:
            break
        clipped = content[: min(5000, remaining)]
        materials.append(f"FILE {path.relative_to(work)}\n{clipped}")
        total_chars += len(clipped)
    review_input = (
        f"Original task:\n{task_prompt}\n\n"
        f"Files produced:\n{chr(10).join(materials) if materials else '(no readable files)'}"
    )
    request_data = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Review the work as a self-evaluation. Do not modify files and do not assume "
                    "the task was completed. Judge only the supplied task and file evidence. "
                    "Do not provide chain-of-thought or claim that you executed the files. "
                    "Return JSON only with confidence (integer 0-100), complete (boolean), "
                    "missing_requirements (array of strings), and risks (array of strings)."
                ),
            },
            {"role": "user", "content": review_input},
        ],
        "temperature": 0,
        "max_tokens": 512,
    }
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/v1/chat/completions",
        data=json.dumps(request_data).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    result: dict[str, Any] = {
        "enabled": True,
        "model": model,
        "timed_out": False,
        "parsed": False,
    }
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = json.loads(response.read().decode("utf-8"))
        content = payload["choices"][0]["message"]["content"]
        if isinstance(content, list):
            content = "\n".join(
                str(part.get("text", "")) for part in content if isinstance(part, dict)
            )
        raw = str(content)
        candidate = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", raw, flags=re.IGNORECASE)
        decoder = json.JSONDecoder()
        parsed = None
        for match in re.finditer(r"\{", candidate):
            try:
                value, _end = decoder.raw_decode(candidate[match.start() :])
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict):
                parsed = value
        result.update(
            {
                "raw": raw[-4000:],
                "evaluation": parsed if isinstance(parsed, dict) else None,
                "parsed": isinstance(parsed, dict),
            }
        )
    except TimeoutError:
        result["timed_out"] = True
        result["error"] = f"self-evaluation exceeded {timeout}s"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {str(exc)[:300]}"
    result["seconds"] = round(time.monotonic() - started, 1)
    return result


def write_config(home: Path, model: dict[str, Any], port: int, settings: dict[str, Any]) -> None:
    config_dir = home / ".openlaoke"
    config_dir.mkdir(parents=True, exist_ok=True)
    config = {
        "first_run": False,
        "mode": settings["mode"],
        "autonomy_profile": settings["autonomy"],
        "autonomy_level": settings["autonomy_level"],
        "providers": {
            "active_provider": "bench_local",
            "active_model": model["alias"],
            "providers": {
                "bench_local": {
                    "provider_type": "openai_compatible",
                    "api_key": "",
                    "base_url": f"http://127.0.0.1:{port}/v1",
                    "default_model": model["alias"],
                    "models": [model["alias"]],
                    "enabled": True,
                    "is_local": True,
                    "local_reasoning_effort": settings["reasoning_effort"] or "",
                }
            },
        },
    }
    (config_dir / "config.json").write_text(
        json.dumps(config, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def run_task(
    run_root: Path,
    model: dict[str, Any],
    model_hash: str,
    model_key: str,
    category: str,
    key: str,
    task: Any,
    verifier: Any,
    port: int,
    settings: dict[str, Any],
) -> dict[str, Any]:
    task_root = run_root / category / key
    work = task_root / "work"
    home = task_root / "home"
    work.mkdir(parents=True)
    home.mkdir()
    (work / "tmp").mkdir()
    if task.seed is not None:
        task.seed(work)
    write_config(home, model, port, settings)
    env = sanitized_env(home, work, settings["request_timeout_seconds"])
    command = [
        sys.executable,
        "-m",
        "openlaoke",
        "--provider",
        "bench_local",
        "--model",
        model["alias"],
        "--local",
        "--mode",
        settings["mode"],
        "--permission",
        "auto",
        "--autonomy",
        settings["autonomy"],
        "--request-timeout",
        str(settings["request_timeout_seconds"]),
        "--max-tokens",
        str(settings["max_tokens"]),
        "--temperature",
        str(settings["temperature"]),
        "--max-steps",
        str(settings["max_steps"]),
        "--no-proxy",
        "-c",
        str(work),
        task.prompt,
    ]
    if settings["autonomy"] == "tunable":
        command.extend(["--autonomy-level", str(settings["autonomy_level"])])
    if settings["reasoning_effort"] is not None:
        command.extend(["--reasoning-effort", settings["reasoning_effort"]])
    started = time.monotonic()
    stdout = ""
    stderr = ""
    exit_code: int | None = None
    timed_out = False
    try:
        process = subprocess.run(
            command,
            cwd=work,
            env=env,
            text=True,
            capture_output=True,
            timeout=settings["timeout_seconds"],
        )
        exit_code = process.returncode
        stdout = process.stdout
        stderr = process.stderr
    except subprocess.TimeoutExpired as exc:
        timed_out = True
        stdout = (
            exc.stdout.decode(errors="replace")
            if isinstance(exc.stdout, bytes)
            else (exc.stdout or "")
        )
        stderr = (
            exc.stderr.decode(errors="replace")
            if isinstance(exc.stderr, bytes)
            else (exc.stderr or "")
        )
    seconds = round(time.monotonic() - started, 1)
    self_evaluation = (
        self_evaluate(
            port,
            model["alias"],
            task.prompt,
            work,
            settings["self_eval_timeout_seconds"],
        )
        if settings["self_eval"]
        else {"enabled": False}
    )
    try:
        passed, _created, detail = verifier(work, task)
    except Exception as exc:
        passed, detail = False, f"verifier raised {type(exc).__name__}: {exc}"
    artifacts = []
    for path in sorted(work.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            artifacts.append(
                {
                    "path": str(path.relative_to(work)),
                    "sha256": sha256(path),
                    "size_bytes": path.stat().st_size,
                }
            )
    record = {
        "timestamp": datetime.now().astimezone().isoformat(),
        "model": model["label"],
        "model_key": model_key,
        "model_sha256": model_hash,
        "harness": "OpenLaoKe",
        "harness_mode": settings["mode"],
        "autonomy_profile": settings["autonomy"],
        "autonomy_level": settings["autonomy_level"],
        "budget_profile": settings["budget_profile"],
        "timeout_seconds": settings["timeout_seconds"],
        "request_timeout_seconds": settings["request_timeout_seconds"],
        "max_steps": settings["max_steps"],
        "max_tokens": settings["max_tokens"],
        "temperature": settings["temperature"],
        "top_k": settings["top_k"],
        "repeat_penalty": settings["repeat_penalty"],
        "flash_attn": settings["flash_attn"],
        "cache_type_k": settings["cache_type_k"],
        "cache_type_v": settings["cache_type_v"],
        "reasoning_budget": settings["reasoning_budget"],
        "reasoning_effort": settings["reasoning_effort"],
        "optimization_profile": settings["optimization_profile"],
        "request_settings_applied": True,
        "model_path": str(model["path"]),
        "context_window": settings["context_window"],
        "reasoning": settings["reasoning"],
        "self_evaluation": self_evaluation,
        "permission_mode": "auto",
        "seed": settings["seed"],
        "category": category,
        "task": key,
        "exit_code": exit_code,
        "timed_out": timed_out,
        "seconds": seconds,
        "passed": bool(passed and not timed_out),
        "verified": bool(passed),
        "verifier_detail": detail,
        "artifacts": artifacts,
        "stdout_tail": stdout[-2000:],
        "stderr_tail": stderr[-1000:],
        "work_dir": str(work),
    }
    with (run_root / "run_log.jsonl").open("a", encoding="utf-8") as log:
        log.write(json.dumps(record, ensure_ascii=False) + "\n")
    (task_root / "run.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    marker = "PASS" if record["passed"] else ("TIME" if timed_out else "FAIL")
    print(f"{marker:4} {category}/{key:14} {seconds:6.1f}s {detail[:120]}", flush=True)
    return record


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", choices=sorted(MODELS), required=True)
    parser.add_argument("--model-file", type=Path)
    parser.add_argument("--model-label")
    parser.add_argument("--optimization-profile", default="baseline")
    parser.add_argument("--budget", choices=sorted(BUDGETS), default="standard")
    parser.add_argument("--timeout", type=int)
    parser.add_argument("--request-timeout", type=int)
    parser.add_argument("--server-start-timeout", type=int)
    parser.add_argument("--max-steps", type=int)
    parser.add_argument("--max-tokens", type=int)
    parser.add_argument("--context-window", type=int)
    parser.add_argument("--temperature", type=float, default=1.0)
    parser.add_argument("--reasoning-budget", type=int)
    parser.add_argument("--reasoning-effort", choices=("none", "minimal", "low", "medium", "high"))
    parser.add_argument("--top-k", type=int)
    parser.add_argument("--repeat-penalty", type=float)
    parser.add_argument("--flash-attn", choices=("auto", "on", "off"))
    parser.add_argument("--cache-type-k", choices=("f16", "q8_0", "q4_0"))
    parser.add_argument("--cache-type-v", choices=("f16", "q8_0", "q4_0"))
    parser.add_argument("--mode", choices=HARNESS_MODES, default="balanced")
    parser.add_argument("--autonomy", choices=AUTONOMY_PROFILES, default="freehand")
    parser.add_argument("--autonomy-level", type=int, default=90)
    parser.add_argument("--reasoning", choices=("off", "on"), default="off")
    parser.add_argument("--self-eval", action="store_true")
    parser.add_argument("--self-eval-timeout", type=int, default=60)
    parser.add_argument("--port", type=int, default=18788)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--output-dir", type=Path, default=OUT)
    parser.add_argument("--tasks", nargs="*")
    args = parser.parse_args()
    budget = BUDGETS[args.budget]
    settings = {
        "budget_profile": args.budget,
        "timeout_seconds": (
            args.timeout if args.timeout is not None else budget["timeout_seconds"]
        ),
        "request_timeout_seconds": (
            args.request_timeout
            if args.request_timeout is not None
            else budget["request_timeout_seconds"]
        ),
        "server_start_timeout": (
            args.server_start_timeout
            if args.server_start_timeout is not None
            else budget["server_start_timeout"]
        ),
        "max_steps": args.max_steps if args.max_steps is not None else budget["max_steps"],
        "max_tokens": args.max_tokens if args.max_tokens is not None else budget["max_tokens"],
        "context_window": (
            args.context_window if args.context_window is not None else budget["context_window"]
        ),
        "temperature": args.temperature,
        "reasoning_budget": args.reasoning_budget,
        "reasoning_effort": args.reasoning_effort,
        "top_k": args.top_k,
        "repeat_penalty": args.repeat_penalty,
        "flash_attn": args.flash_attn,
        "cache_type_k": args.cache_type_k,
        "cache_type_v": args.cache_type_v,
        "optimization_profile": args.optimization_profile,
        "mode": args.mode,
        "autonomy": args.autonomy,
        "autonomy_level": args.autonomy_level,
        "reasoning": args.reasoning,
        "self_eval": args.self_eval,
        "self_eval_timeout_seconds": args.self_eval_timeout,
        "seed": args.seed,
    }
    if any(
        settings[key] <= 0
        for key in (
            "timeout_seconds",
            "request_timeout_seconds",
            "server_start_timeout",
            "max_steps",
            "max_tokens",
            "context_window",
            "self_eval_timeout_seconds",
        )
    ):
        parser.error("timeouts, token/step limits, and context window must be positive")
    if settings["request_timeout_seconds"] > 3600:
        parser.error("--request-timeout must not exceed 3600 seconds")
    if not 0 <= settings["autonomy_level"] <= 100:
        parser.error("--autonomy-level must be between 0 and 100")
    if not math.isfinite(settings["temperature"]) or not 0.0 <= settings["temperature"] <= 2.0:
        parser.error("--temperature must be between 0 and 2")
    if settings["top_k"] is not None and settings["top_k"] < 0:
        parser.error("--top-k must be non-negative (0 disables top-k)")
    if settings["reasoning_budget"] is not None and settings["reasoning_budget"] < 0:
        parser.error("--reasoning-budget must be non-negative")
    if settings["repeat_penalty"] is not None and (
        not math.isfinite(settings["repeat_penalty"]) or settings["repeat_penalty"] <= 0
    ):
        parser.error("--repeat-penalty must be positive and finite")
    output_dir = args.output_dir.expanduser().resolve()
    model = dict(MODELS[args.model])
    if args.model_file is not None:
        model["path"] = args.model_file.expanduser().resolve()
    if args.model_label:
        model["label"] = args.model_label
    if not model["path"].is_file():
        raise FileNotFoundError(model["path"])
    model_hash = sha256(model["path"])
    all_tasks = tasks()
    selected_ids = set(args.tasks or ())
    unknown_ids = selected_ids - {key for _category, key, _task, _verifier in all_tasks}
    if unknown_ids:
        parser.error(f"unknown task IDs: {', '.join(sorted(unknown_ids))}")
    selected_tasks = [row for row in all_tasks if not selected_ids or row[1] in selected_ids]
    run_id = datetime.now().strftime("%Y%m%d-%H%M%S")
    run_root = output_dir / "runs" / args.model / run_id
    run_root.mkdir(parents=True)
    log_path = run_root / "llama-server.log"
    server_env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(run_root / "server-home"),
        "NO_PROXY": "*",
        "no_proxy": "*",
    }
    Path(server_env["HOME"]).mkdir()
    command = [
        "llama-server",
        "-m",
        str(model["path"]),
        "--host",
        "127.0.0.1",
        "--port",
        str(args.port),
        "--ctx-size",
        str(settings["context_window"]),
        "-ngl",
        "99",
        "--alias",
        model["alias"],
        "--no-webui",
        "--reasoning",
        settings["reasoning"],
        "--seed",
        str(args.seed),
    ]
    for option, value in (
        ("--flash-attn", settings["flash_attn"]),
        ("--top-k", settings["top_k"]),
        ("--repeat-penalty", settings["repeat_penalty"]),
        ("--cache-type-k", settings["cache_type_k"]),
        ("--cache-type-v", settings["cache_type_v"]),
        ("--reasoning-budget", settings["reasoning_budget"]),
    ):
        if value is not None:
            command.extend([option, str(value)])
    log_handle = log_path.open("w", encoding="utf-8")
    server = subprocess.Popen(
        command,
        cwd=run_root,
        env=server_env,
        stdout=log_handle,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        text=True,
    )
    records: list[dict[str, Any]] = []
    try:
        wait_for_server(args.port, settings["server_start_timeout"])
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            timeout=10,
        ).stdout.strip()
        metadata = {
            "started": datetime.now().astimezone().isoformat(),
            "experiment_kind": "model-optimization-verifier-matrix",
            "run_id": run_id,
            "model": model["label"],
            "model_path": str(model["path"]),
            "model_sha256": model_hash,
            "runner_sha256": sha256(Path(__file__)),
            "benchmark_source_sha256": {
                str(path.relative_to(ROOT)): sha256(path)
                for path in (
                    ROOT / "bench" / "sota_matrix.py",
                    ROOT / "bench" / "daily_matrix.py",
                    ROOT / "bench" / "suite.py",
                )
            },
            "model_server": "llama.cpp 1.1.1",
            "openlaoke_version": "0.1.52",
            "python_version": sys.version,
            "git_commit": commit,
            "seed": args.seed,
            "harness_mode": settings["mode"],
            "autonomy_profile": settings["autonomy"],
            "autonomy_level": settings["autonomy_level"],
            "budget_profile": settings["budget_profile"],
            "permission_mode": "auto",
            "context_window": settings["context_window"],
            "timeout_seconds": settings["timeout_seconds"],
            "request_timeout_seconds": settings["request_timeout_seconds"],
            "server_start_timeout": settings["server_start_timeout"],
            "max_steps": settings["max_steps"],
            "max_tokens": settings["max_tokens"],
            "temperature": settings["temperature"],
            "top_k": settings["top_k"],
            "repeat_penalty": settings["repeat_penalty"],
            "flash_attn": settings["flash_attn"],
            "cache_type_k": settings["cache_type_k"],
            "cache_type_v": settings["cache_type_v"],
            "reasoning_budget": settings["reasoning_budget"],
            "reasoning_effort": settings["reasoning_effort"],
            "optimization_profile": settings["optimization_profile"],
            "request_settings_applied": True,
            "reasoning": settings["reasoning"],
            "self_evaluation_enabled": settings["self_eval"],
            "task_total": len(selected_tasks),
            "task_filter": sorted(selected_ids) if selected_ids else "all",
        }
        (run_root / "metadata.json").write_text(
            json.dumps(metadata, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        for category, key, task, verifier in selected_tasks:
            records.append(
                run_task(
                    run_root,
                    model,
                    model_hash,
                    args.model,
                    category,
                    key,
                    task,
                    verifier,
                    args.port,
                    settings,
                )
            )
    finally:
        server.terminate()
        try:
            server.wait(timeout=15)
        except subprocess.TimeoutExpired:
            print(
                "Warning: llama-server did not stop after SIGTERM; inspect its PID and log.",
                file=sys.stderr,
            )
        log_handle.close()
    categories = {}
    for category in ("coding", "daily"):
        group = [record for record in records if record["category"] == category]
        categories[category] = {
            "passed": sum(record["passed"] for record in group),
            "total": len(group),
            "pass_rate": round(sum(record["passed"] for record in group) / len(group), 4)
            if group
            else 0,
        }
    summary = {
        "metadata": metadata,
        "passed": sum(record["passed"] for record in records),
        "total": len(records),
        "pass_rate": round(sum(record["passed"] for record in records) / len(records), 4)
        if records
        else 0,
        "by_category": categories,
        "timed_out": sum(record["timed_out"] for record in records),
        "results": [
            {
                "category": record["category"],
                "task": record["task"],
                "passed": record["passed"],
                "verified": record["verified"],
                "timed_out": record["timed_out"],
                "seconds": record["seconds"],
                "verifier_detail": record["verifier_detail"],
                "self_evaluation": record["self_evaluation"],
            }
            for record in records
        ],
    }
    (run_root / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                key: summary[key]
                for key in ("passed", "total", "pass_rate", "by_category", "timed_out")
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"Evidence: {run_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
