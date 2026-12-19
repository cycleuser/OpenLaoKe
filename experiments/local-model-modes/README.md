# 本地模型模式与预算试测

这里比较 OpenLaoKe 的 harness 模式、autonomy profile 和资源预算。它是仓库内任务的本地试测，不是模型能力的正式排名。通过与否按任务 verifier 判定，模型自评不计入通过率。

## 本轮结果

汇总脚本只纳入明确记录 `request_settings_applied` 的新运行；更早的探索运行仍保留在磁盘，但不计入报告。新矩阵在每个模型和模式完成后会写入 `summary.md`。目前每个条件只有一次运行，不能据此认定稳定差异。

另一次 LFM3 自评在 verifier 判定失败时给出 `complete: true`、置信度 100；这说明自评可以记录模型信心，但不能替代运行测试或独立 verifier。

每次运行的参数、版本、seed、模型/runner 哈希、逐项日志和产物哈希保存在 `runs/<model>/<run-id>/`；`summary.json` 与 `summary.md` 是重跑 verifier 和复核产物哈希后生成的汇总。

## 重现

```bash
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks fix_tests --mode pi --autonomy freehand --budget standard --output-dir experiments/local-model-modes
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks fix_tests --mode jcode --autonomy freehand --budget standard --output-dir experiments/local-model-modes
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks fix_tests --mode balanced --autonomy freehand --budget standard --output-dir experiments/local-model-modes
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks fix_tests --mode opencode --autonomy freehand --budget standard --output-dir experiments/local-model-modes
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks fix_tests --mode deep --autonomy freehand --budget standard --output-dir experiments/local-model-modes
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model spark --tasks fix_tests --mode pi --autonomy freehand --budget standard --output-dir experiments/local-model-modes
```

完整选择项、预算默认值和自评行为见 [`../freehand-local-2026-12-19/README.md`](../freehand-local-2026-12-19/README.md)。新增运行后重新汇总：

```bash
/Users/fred/miniconda3/bin/python experiments/local-model-modes/summarize_modes.py
```

## 指标口径

- 通过率 = 独立 verifier 通过的任务数 / 已运行任务数。
- 超时数只计任务进程超过墙钟时限；自评另有独立时限并单独记录。
- 平均耗时是任务 agent 进程的墙钟耗时，不包含模型服务启动；自评耗时另记。
- 自评差异 = 模型给出 `complete: true/false` 与 verifier 结果不一致。自评不是正确性证据。

限制：模式比较目前每个模型、每种模式只运行一次，且只覆盖一项失败敏感任务。要判断稳定效果，应对多项任务重复运行，固定模型文件、seed、autonomy、预算和工具权限，再分别比较单一变量。
