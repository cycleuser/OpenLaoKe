from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RUNNER = ROOT / "experiments" / "freehand-local-2026-12-19" / "run.py"
OUT = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = OUT / "matrix"
MODES = ("pi", "jcode", "balanced", "opencode", "deep")
CONFIGS: dict[str, dict[str, Any]] = {
    "lfm3-q4-reasoning-recommended": {
        "model": "lfm3",
        "label": "LFM3 1.7B Q4_K_M reasoning + recommended sampling",
        "profile": "lfm3-q4-reasoning-recommended",
        "args": [
            "--reasoning",
            "on",
            "--temperature",
            "0.1",
            "--top-k",
            "50",
            "--repeat-penalty",
            "1.1",
        ],
    },
    "lfm3-q8-reasoning-recommended": {
        "model": "lfm3",
        "label": "LFM3 1.7B Q8_0 reasoning + recommended sampling",
        "profile": "lfm3-q8-reasoning-recommended",
        "args": [
            "--model-file",
            "/Users/fred/models/LFM3-1.7B-GGUF/LFM3-1.7B-Q8_0.gguf",
            "--reasoning",
            "on",
            "--temperature",
            "0.1",
            "--top-k",
            "50",
            "--repeat-penalty",
            "1.1",
        ],
    },
    "lfm3-qad-reasoning-recommended": {
        "model": "lfm3",
        "label": "LFM3 1.7B QAD Q4_0 reasoning + recommended sampling",
        "profile": "lfm3-qad-reasoning-recommended",
        "args": [
            "--model-file",
            "/Users/fred/models/LFM3-1.7B-GGUF/LFM3-1.7B-QAD-Q4_0.gguf",
            "--reasoning",
            "on",
            "--temperature",
            "0.1",
            "--top-k",
            "50",
            "--repeat-penalty",
            "1.1",
        ],
    },
    "spark-q4-reasoning-low": {
        "model": "spark",
        "label": "Spark X2.6 1.7B Q4_K_M reasoning low",
        "profile": "spark-q4-reasoning-low",
        "args": [
            "--reasoning",
            "on",
            "--reasoning-effort",
            "low",
            "--temperature",
            "1.0",
            "--top-k",
            "0",
        ],
    },
    "spark-headrow-reasoning-low": {
        "model": "spark",
        "label": "Spark X2.6 1.7B Q4_K_M head-row edit reasoning low",
        "profile": "spark-1.7b-head-row-reasoning-low",
        "args": [
            "--model-file",
            "/Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-noloop-headrow-Q4_K_M.gguf",
            "--reasoning",
            "on",
            "--reasoning-effort",
            "low",
            "--temperature",
            "1.0",
            "--top-k",
            "0",
        ],
    },
}


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--configs", nargs="+", choices=sorted(CONFIGS), default=sorted(CONFIGS))
    parser.add_argument("--modes", nargs="+", choices=MODES, default=list(MODES))
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--port-start", type=int, default=19000)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    output_dir = args.output_dir.expanduser().resolve()
    if not args.dry_run:
        output_dir.mkdir(parents=True, exist_ok=True)
    matrix_path = output_dir / "matrix_run.jsonl"
    if matrix_path.exists() and not args.dry_run:
        raise FileExistsError(f"Refusing to append to existing matrix log: {matrix_path}")

    commands = []
    for config_key in args.configs:
        config = CONFIGS[config_key]
        for mode_index, mode in enumerate(args.modes):
            command = [
                sys.executable,
                str(RUNNER),
                "--model",
                config["model"],
                "--model-label",
                config["label"],
                "--optimization-profile",
                config["profile"],
                *config["args"],
                "--mode",
                mode,
                "--autonomy",
                "freehand",
                "--budget",
                "standard",
                "--tasks",
                "fix_tests",
                "--port",
                str(args.port_start + mode_index),
                "--output-dir",
                str(output_dir),
            ]
            commands.append((config_key, mode, command))

    required_models = {
        Path(value)
        for config_key in args.configs
        for value in CONFIGS[config_key]["args"]
        if value.endswith(".gguf")
    }
    if not args.dry_run:
        missing_models = [path for path in required_models if not path.is_file()]
        if missing_models:
            parser.error("model file(s) missing: " + ", ".join(map(str, sorted(missing_models))))

    for index, (config_key, mode, command) in enumerate(commands):
        started = datetime.now().astimezone().isoformat()
        entry = {
            "index": index,
            "phase": "start",
            "started": started,
            "config": config_key,
            "mode": mode,
            "command": command,
            "runner_sha256": sha256(RUNNER),
            "matrix_script_sha256": sha256(Path(__file__)),
        }
        if args.dry_run:
            print(json.dumps(entry, ensure_ascii=False))
            continue
        with matrix_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
        result = subprocess.run(command, cwd=ROOT, check=False)
        entry["finished"] = datetime.now().astimezone().isoformat()
        entry["phase"] = "finish"
        entry["return_code"] = result.returncode
        with matrix_path.open("a", encoding="utf-8") as log:
            log.write(json.dumps(entry, ensure_ascii=False) + "\n")
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
