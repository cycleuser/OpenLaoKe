# 本机可运行任务集复测

本实验不是 FreeHand 论文五类官方基准的复现。官方基准需要 Harbor 隔离容器或桌面环境；本机没有运行中的 Docker/Colima，且 OSWorld 需要 Ubuntu GUI 环境。本实验改跑仓库内无需容器的 20 项任务：`bench/sota_matrix.py` 的 12 项编码任务与 `bench/daily_matrix.py` 的 8 项日常任务。

本轮只测本地 LFM3 与 Spark X2.6，均通过 OpenLaoKe 的 `freehand` 自主程度配置运行。OpenCode 免费模型之前只做过两项烟测，本实验不把它们并入这组本地任务结果。

FreeHand 官方评估范围与运行要求以[项目说明](https://github.com/microsoft/FreeHand)、[基准运行说明](https://github.com/microsoft/FreeHand/blob/main/docs/benchmarks.md)和[论文](https://arxiv.org/abs/2612.02442)为准。官方列出五类基准，任务环境需要 Harbor/Docker 或专用桌面环境。本实验是本机可运行的补充测试，不替代这五类基准。

## 复现

在仓库根目录分批执行（每批独立启动本地推理服务）：

```bash
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks merge download fix_tests spec_impl refactor cli
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks datatrans sqlite regex git docx_table async
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks tidy_notes clean_csv receipt meeting
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks index email weekly budget
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model spark --tasks merge download fix_tests spec_impl refactor cli
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model spark --tasks datatrans sqlite regex git docx_table async
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model spark --tasks tidy_notes clean_csv receipt meeting
/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/run.py --model spark --tasks index email weekly budget
```

如需拆批，可用 `--tasks <任务 ID...>` 选择任务；所有批次结果可从各自的 `run_log.jsonl` 合并核算。
已跑完后，执行 `/Users/fred/miniconda3/bin/python experiments/freehand-local-2026-12-19/summarize.py` 重新运行全部 verifier、核对产物哈希，并更新 `summary.json` 与 `summary.md`。

脚本从本地 GGUF 文件启动 llama.cpp 服务，默认使用 16,384 token 上下文、reasoning 关闭、服务端 seed 42。每项任务使用独立工作目录和无密钥的临时 OpenLaoKe 配置；工具权限为 `auto`。默认 `standard` 预算保持每项最多 25 步、输出上限 2048 token、单项墙钟超时 180 秒。

## 调用策略对比

调用策略与资源预算分别配置，避免把“更宽松的时间”误当成“更好的 harness 模式”：

```bash
# 三种 harness 模式用同一预算测试 LFM3 的 merge 任务
python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks merge --mode pi --budget standard --output-dir experiments/local-model-modes
python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks merge --mode balanced --budget standard --output-dir experiments/local-model-modes
python experiments/freehand-local-2026-12-19/run.py --model lfm3 --tasks merge --mode opencode --budget standard --output-dir experiments/local-model-modes

# 选用更宽松的预算，并让模型额外检查自己生成的文件
python experiments/freehand-local-2026-12-19/run.py --model spark --tasks fix_tests --mode balanced --autonomy adaptive --budget patient --self-eval --output-dir experiments/local-model-modes
```

`--mode` 支持 `pi`、`jcode`、`balanced`、`opencode`、`deep`；`--autonomy` 支持 `strict`、`tunable`、`adaptive`、`freehand`、`free`。预算档位为 `quick`、`standard`、`patient`、`long`，分别调整单项总超时、单次 HTTP 请求超时、步数、输出 token 上限、上下文和服务启动等待时间。可用 `--timeout`、`--request-timeout`、`--max-steps`、`--max-tokens`、`--context-window` 单独覆盖，也可改 `--temperature`、`--reasoning`、`--seed`。每次运行写入独立目录；`--output-dir` 用来避免把新实验混入原始 20 项结果。

`--self-eval` 会在任务结束后让同一模型检查任务要求和生成文件，记录信心、遗漏项与风险。自评单独计时并记入运行日志，不会改变任务通过率；通过与否仍只由外部 verifier 判定。它用于观察模型自我判断与客观结果是否一致，不能代替独立验证。

任务通过率按“独立 verifier 判定通过且 agent 未超时”计算。耗时是任务进程的墙钟时间，包含启动开销。每个模型每项只运行一次，结果是功能烟测，不用于稳定性或模型排名结论。

每次运行在本目录下新建 `runs/<model>/<run-id>/`，保留逐项工作目录、服务日志、JSONL 运行日志、元数据和完成时的 JSON 汇总。运行记录包含时间、版本、seed、模型文件 SHA-256、生成文件 SHA-256、验证结果和耗时。意外中断时，逐项记录仍会保留；汇总脚本会汇集各批记录。

## 局限

- 这 20 项是 OpenLaoKe 仓库内的本地任务，不是 Terminal-Bench 4、Terminal-Bench Science、Agents' Last Exam、OSWorld 2.1 或 AutomationBench 的官方任务。
- 本轮只覆盖本地 LFM3 与 Spark 的 `freehand` 配置，没有覆盖 OpenCode 远程模型，也没有比较全部五种自主程度。
- 单次运行无法估计波动；网络下载项的通过情况还受当前网络影响。
- 不同 harness 模式和预算需在相同任务、模型、seed 下对照；小样本结果只能作为趋势线索。
- 工作目录、HOME 与环境变量按任务隔离，但没有 OS 级沙箱；工具仍受 OpenLaoKe 自身权限与命令风险检查约束，因此不能把这套本机 runner 当作对抗恶意任务的安全边界。
- LFM3 的首批运行曾在外层 10 分钟限制处中止，已完成的 11 项记录保留并与后续批次合并；该首批记录有模型哈希、版本和任务记录，但没有 runner 与基准源文件哈希。后续批次及 Spark 批次均记录 runner 和基准源文件哈希。
