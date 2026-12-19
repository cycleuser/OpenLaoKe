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

VERIFIERS = {
    ("coding", key): coding_suite.VERIFIERS[task.verifier]
    for key, task in coding_suite.TASKS.items()
}
VERIFIERS.update(
    {
        ("daily", key): daily_suite.VERIFIERS[task.verifier]
        for key, task in daily_suite.TASKS.items()
    }
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def all_records() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    runs: list[dict[str, Any]] = []
    for model_dir in sorted((OUT / "runs").glob("*")):
        if not model_dir.is_dir():
            continue
        for run_dir in sorted(model_dir.iterdir()):
            log_path = run_dir / "run_log.jsonl"
            if not log_path.is_file():
                continue
            metadata_path = run_dir / "metadata.json"
            metadata = (
                json.loads(metadata_path.read_text(encoding="utf-8"))
                if metadata_path.is_file()
                else {}
            )
            run_rows = [
                json.loads(line)
                for line in log_path.read_text(encoding="utf-8").splitlines()
                if line.strip()
            ]
            runs.append(
                {
                    "model_key": model_dir.name,
                    "run_id": run_dir.name,
                    "records": len(run_rows),
                    "metadata": metadata,
                }
            )
            records.extend(run_rows)
    return records, runs


def verify_record(record: dict[str, Any]) -> tuple[bool, list[str]]:
    problems = []
    work = Path(record["work_dir"])
    for artifact in record["artifacts"]:
        path = work / artifact["path"]
        if not path.is_file():
            problems.append(f"missing artifact: {path}")
        elif sha256(path) != artifact["sha256"]:
            problems.append(f"hash mismatch: {path}")
    verifier = VERIFIERS[(record["category"], record["task"])]
    if record["category"] == "coding":
        task = coding_suite.TASKS[record["task"]]
    else:
        task = daily_suite.TASKS[record["task"]]
    passed, _created, detail = verifier(work, task)
    if bool(passed) != bool(record["verified"]):
        problems.append(
            f"verifier changed: {record['category']}/{record['task']} "
            f"stored={record['verified']} now={passed} detail={detail[:160]}"
        )
    return passed, problems


def summarize(records: list[dict[str, Any]], runs: list[dict[str, Any]]) -> dict[str, Any]:
    expected = {(category, task) for category, task in VERIFIERS}
    by_model = {}
    integrity_problems = []
    for model_key in ("lfm3", "spark"):
        model_rows = [row for row in records if row["model_key"] == model_key]
        ids = [(row["category"], row["task"]) for row in model_rows]
        duplicates = sorted({key for key in ids if ids.count(key) > 1})
        missing = sorted(expected - set(ids))
        unexpected = sorted(set(ids) - expected)
        if duplicates:
            integrity_problems.append(f"{model_key}: duplicate tasks {duplicates}")
        if missing:
            integrity_problems.append(f"{model_key}: missing tasks {missing}")
        if unexpected:
            integrity_problems.append(f"{model_key}: unexpected tasks {unexpected}")
        outcomes = []
        for row in model_rows:
            _passed, problems = verify_record(row)
            integrity_problems.extend(problems)
            outcomes.append(row)
        model_summary = {
            "model": model_rows[0]["model"] if model_rows else model_key,
            "tasks": len(model_rows),
            "passed": sum(bool(row["passed"]) for row in model_rows),
            "verified": sum(bool(row["verified"]) for row in model_rows),
            "timed_out": sum(bool(row["timed_out"]) for row in model_rows),
            "mean_seconds": round(statistics.mean(row["seconds"] for row in model_rows), 1)
            if model_rows
            else None,
            "by_category": {},
        }
        for category in ("coding", "daily"):
            group = [row for row in model_rows if row["category"] == category]
            model_summary["by_category"][category] = {
                "passed": sum(bool(row["passed"]) for row in group),
                "total": len(group),
                "mean_seconds": round(statistics.mean(row["seconds"] for row in group), 1)
                if group
                else None,
                "tasks": [
                    {
                        "task": row["task"],
                        "passed": bool(row["passed"]),
                        "seconds": row["seconds"],
                        "verifier_detail": row["verifier_detail"],
                    }
                    for row in group
                ],
            }
        by_model[model_key] = model_summary
    return {
        "generated": datetime.now().astimezone().isoformat(),
        "scope": "20 repository-local tasks; not the five official FreeHand benchmarks",
        "task_definition": {
            "coding": len(coding_suite.TASKS),
            "daily": len(daily_suite.TASKS),
            "total_per_model": len(expected),
        },
        "models": by_model,
        "runs": runs,
        "integrity": {
            "passed": not integrity_problems,
            "problems": integrity_problems,
            "artifact_hashes_checked": sum(len(row["artifacts"]) for row in records),
            "verifiers_reexecuted": len(records),
        },
    }


def write_report(summary: dict[str, Any]) -> None:
    lines = [
        "# 本机可运行任务集结果",
        "",
        "本结果是 OpenLaoKe 仓库内任务的本地复测，不是 FreeHand 论文五类官方基准。",
        "",
        "| 模型 | 编码任务 | 日常任务 | 总通过 | 平均耗时 |",
        "|---|---:|---:|---:|---:|",
    ]
    for model_key in ("lfm3", "spark"):
        row = summary["models"][model_key]
        coding = row["by_category"]["coding"]
        daily = row["by_category"]["daily"]
        lines.append(
            f"| {row['model']} | {coding['passed']}/{coding['total']} "
            f"| {daily['passed']}/{daily['total']} | {row['passed']}/{row['tasks']} "
            f"| {row['mean_seconds']} 秒 |"
        )
    for model_key in ("lfm3", "spark"):
        row = summary["models"][model_key]
        lines.extend(["", f"### {row['model']}"])
        for category, label in (("coding", "编码任务"), ("daily", "日常任务")):
            failed = [
                task["task"]
                for task in row["by_category"][category]["tasks"]
                if not task["passed"]
            ]
            lines.append(f"- 未通过的{label}：{', '.join(failed) if failed else '无'}。")
    lines.extend(
        [
            "",
            "每模型 20 项：12 项编码任务与 8 项日常任务；通过以文件系统 verifier 为准。",
            "模型使用 OpenLaoKe `freehand` profile。单次试跑，结果不能视为统计排名。",
            f"独立复验：{summary['integrity']['verifiers_reexecuted']} 个 verifier，"
            f"{summary['integrity']['artifact_hashes_checked']} 个文件哈希；"
            f"完整性={'通过' if summary['integrity']['passed'] else '未通过'}。",
            "",
            "逐项详情和原始运行日志见 `runs/<model>/<run-id>/`；机器可读汇总见 `summary.json`。",
        ]
    )
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    records, runs = all_records()
    summary = summarize(records, runs)
    (OUT / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    write_report(summary)
    print(json.dumps(summary["integrity"], ensure_ascii=False, indent=2))
    for model_key, row in summary["models"].items():
        print(
            f"{model_key}: {row['passed']}/{row['tasks']} "
            f"(coding {row['by_category']['coding']['passed']}/"
            f"{row['by_category']['coding']['total']}; daily "
            f"{row['by_category']['daily']['passed']}/"
            f"{row['by_category']['daily']['total']})"
        )
    return 0 if summary["integrity"]["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
