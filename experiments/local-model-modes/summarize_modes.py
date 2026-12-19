from __future__ import annotations

import hashlib
import importlib
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

harness_matrix = importlib.import_module("bench.harness_matrix")
coding_suite = importlib.import_module("bench.sota_matrix")
daily_suite = importlib.import_module("bench.daily_matrix")
harness_matrix.DEV_PYTHON = sys.executable
coding_suite.DEV_PYTHON = sys.executable

TASKS = {
    ("coding", key): (task, coding_suite.VERIFIERS[task.verifier])
    for key, task in coding_suite.TASKS.items()
}
TASKS.update(
    {
        ("daily", key): (task, daily_suite.VERIFIERS[task.verifier])
        for key, task in daily_suite.TASKS.items()
    }
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def collect_records() -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    records = []
    runs = []
    excluded_runs = []
    for model_dir in sorted((OUT / "runs").glob("*")):
        if not model_dir.is_dir():
            continue
        for run_dir in sorted(model_dir.iterdir()):
            log_path = run_dir / "run_log.jsonl"
            metadata_path = run_dir / "metadata.json"
            if not log_path.is_file() or not metadata_path.is_file():
                continue
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            run_records = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            if not metadata.get("request_settings_applied", False):
                excluded_runs.append(run_dir.name)
                continue
            records.extend(run_records)
            runs.append(
                {
                    "model_key": model_dir.name,
                    "run_id": run_dir.name,
                    "records": len(run_records),
                    "metadata": metadata,
                }
            )
    return records, runs, excluded_runs


def verify_record(record: dict[str, Any]) -> tuple[bool, list[str], int]:
    problems = []
    work = Path(record["work_dir"])
    hashes_checked = 0
    for artifact in record.get("artifacts", []):
        path = work / artifact["path"]
        if not path.is_file():
            problems.append(f"missing artifact: {record['task']}/{artifact['path']}")
        else:
            hashes_checked += 1
            if sha256(path) != artifact["sha256"]:
                problems.append(f"artifact hash mismatch: {record['task']}/{artifact['path']}")
    task_entry = TASKS.get((record["category"], record["task"]))
    if task_entry is None:
        return False, [f"unknown task: {record['category']}/{record['task']}"], hashes_checked
    task, verifier = task_entry
    try:
        passed, _created, detail = verifier(work, task)
    except Exception as exc:
        return False, [f"verifier error: {type(exc).__name__}: {exc}"], hashes_checked
    if bool(passed) != bool(record.get("verified")):
        problems.append(
            f"verifier result changed: {record['task']} "
            f"stored={record.get('verified')} now={passed} detail={detail[:160]}"
        )
    return bool(passed), problems, hashes_checked


def summarize(records: list[dict[str, Any]], runs: list[dict[str, Any]]) -> dict[str, Any]:
    grouped: dict[tuple[str, str, str, str, bool], list[dict[str, Any]]] = {}
    integrity_problems = []
    hashes_checked = 0
    for record in records:
        passed, problems, checked = verify_record(record)
        hashes_checked += checked
        integrity_problems.extend(problems)
        key = (
            record["model_key"],
            record.get("harness_mode", "unknown"),
            record.get("autonomy_profile", "unknown"),
            record.get("budget_profile", "unknown"),
            bool(record.get("self_evaluation", {}).get("enabled")),
        )
        grouped.setdefault(key, []).append({**record, "verified_again": passed})

    comparisons = []
    for (model, mode, autonomy, budget, self_eval_enabled), rows in sorted(grouped.items()):
        parsed_evaluations = [
            row["self_evaluation"].get("evaluation") or {}
            for row in rows
            if row.get("self_evaluation", {}).get("parsed")
        ]
        comparisons.append(
            {
                "model": model,
                "harness_mode": mode,
                "autonomy_profile": autonomy,
                "budget_profile": budget,
                "self_eval_enabled": self_eval_enabled,
                "tasks": len(rows),
                "passed": sum(bool(row["passed"]) for row in rows),
                "pass_rate": round(sum(bool(row["passed"]) for row in rows) / len(rows), 4),
                "timed_out": sum(bool(row["timed_out"]) for row in rows),
                "mean_seconds": round(statistics.mean(row["seconds"] for row in rows), 1),
                "self_evaluations": sum(
                    bool(row.get("self_evaluation", {}).get("enabled")) for row in rows
                ),
                "self_evaluations_parsed": len(parsed_evaluations),
                "self_eval_verifier_disagreements": sum(
                    bool(evaluation.get("complete")) != bool(row["verified_again"])
                    for row in rows
                    if (evaluation := row.get("self_evaluation", {}).get("evaluation"))
                ),
                "results": [
                    {
                        "task": row["task"],
                        "passed": bool(row["passed"]),
                        "verified_again": row["verified_again"],
                        "seconds": row["seconds"],
                        "timed_out": row["timed_out"],
                        "self_evaluation": row.get("self_evaluation", {"enabled": False}),
                    }
                    for row in rows
                ],
            }
        )
    return {
        "generated": datetime.now().astimezone().isoformat(),
        "scope": (
            "Local model harness-mode and budget pilot; only runs that recorded request settings "
            "as applied are included. Independent task verifiers decide pass/fail."
        ),
        "runs": runs,
        "comparisons": comparisons,
        "integrity": {
            "passed": not integrity_problems,
            "problems": integrity_problems,
            "records": len(records),
            "artifact_hashes_checked": hashes_checked,
            "verifiers_reexecuted": len(records),
        },
    }


def write_report(summary: dict[str, Any]) -> None:
    lines = [
        "# 本地模型调用模式试测",
        "",
        "通过率由独立 verifier 判定；自评只用于观察模型判断是否与 verifier 一致。",
        "",
        "| 模型 | Harness | Autonomy | 预算 | 自评 | 任务 | 通过 | 超时 | 平均耗时 | 自评解析 | 与验证不一致 |",
        "|---|---|---|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for row in summary["comparisons"]:
        lines.append(
            f"| {row['model']} | {row['harness_mode']} | {row['autonomy_profile']} "
            f"| {row['budget_profile']} | {'开' if row['self_eval_enabled'] else '关'} "
            f"| {row['tasks']} | {row['passed']}/{row['tasks']} "
            f"| {row['timed_out']} | {row['mean_seconds']} 秒 "
            f"| {row['self_evaluations_parsed']}/{row['self_evaluations']} "
            f"| {row['self_eval_verifier_disagreements']} |"
        )
    lines.extend(
        [
            "",
            f"完整性：{'通过' if summary['integrity']['passed'] else '未通过'}；"
            f"{summary['integrity']['verifiers_reexecuted']} 项 verifier 重跑，"
            f"{summary['integrity']['artifact_hashes_checked']} 个产物哈希复核。",
            f"未纳入早期未确认请求参数生效的运行："
            f"{len(summary.get('excluded_legacy_run_ids', []))} 次。",
            "每个模式每个任务目前只跑一次；结果用于试测，不代表稳定排名。",
            "原始配置、逐项日志和产物保存在 `runs/<model>/<run-id>/`。",
        ]
    )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    records, runs, excluded_runs = collect_records()
    summary = summarize(records, runs)
    summary["excluded_legacy_run_ids"] = excluded_runs
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_report(summary)
    print(json.dumps(summary["integrity"], ensure_ascii=False, indent=2))
    for row in summary["comparisons"]:
        print(
            f"{row['model']} {row['harness_mode']}/{row['autonomy_profile']}/"
            f"{row['budget_profile']}: {row['passed']}/{row['tasks']}, "
            f"{row['mean_seconds']}s, timeout={row['timed_out']}"
        )
    return 0 if summary["integrity"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
