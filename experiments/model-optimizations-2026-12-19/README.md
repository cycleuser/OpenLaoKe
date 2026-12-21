# LFM3 与 Spark 1.7B 在 OpenLaoKe 上的稳定性与优化复测

## 结论

这轮工作同时动了三处，模型权重、推理配置和 OpenLaoKe 本身。最终推荐使用的组合如下。

- LFM3 使用官方 `LFM3-1.7B-QAD-Q4_0.gguf`，开启 reasoning，采样参数取模型卡推荐的 `temperature=0.1`、`top_k=50`、`repeat_penalty=1.1`。在修复后的 OpenLaoKe 上，五种 harness 模式全部通过，耗时 98.4–173.1 秒，尚未出现超时。
- Spark 使用 1.7B 专用行编辑模型 `Spark-X2.6-1.7B-noloop-headrow-Q4_K_M.gguf`，开启 reasoning 并取 `reasoning_effort=low`，`temperature=1.0`、`top_k=0`。同一轮五种 harness 模式全部通过，耗时 118.1–159.4 秒。
- 原始 GGUF 均未覆盖。`Spark优化.txt` 中的 4B delta 没有直接用于现有 1.7B 模型，原因是 4B 补丁长度为 2560，而 Spark 1.7B 的 `output.weight` 输入维度为 2048，维度不匹配。实际采用的是面向 Spark 1.7B 的 `delta4_17.f32`，只修改 `output.weight` 的第 4 行。
- LFM3 的 `Q4_K_M` 在同一轮对照中为 4/5 通过，`opencode` 模式在 180 秒处超时；`QAD-Q4_0` 为 5/5 通过，且文件略小，因此作为首选权重。`Q8_0` 在早期对照中并未优于 `Q4_K_M`，且加载与推理更慢，未列为推荐。

## OpenLaoKe 侧修复的稳定性问题

这轮复测中发现，先前失败里有相当一部分不是模型算错，而是 OpenLaoKe 把正常输出误判或过早中断。以下修复已进入核心代码并带有回归测试。

1. **LFM3 工具调用缺少闭合标签时被当成普通文本。** LFM3 常输出 `<tool_call><function=Edit><parameter=file_path>...` 这类省略 `</parameter>` 或 `</function>` 的调用，旧解析器只认完整闭合标签，导致编辑操作看起来是代码文本而没有被执行。`openlaoke/core/text_tool_calls.py` 现在支持缺少闭合标签、部分参数完整部分缺失、缺少 `</tool_call>` 以及完整与不完整调用混合出现的情况，并保留原有 JSON 与 `<arg_key>/<arg_value>` 方言。
2. **只有工具调用、没有正文的正常回合被误判为空回复和重复回复。** 旧 `SmallModelGuard.check_after_api_call` 对 `content=""` 且带工具调用的回合返回「Your response was empty. Provide text or use tools.」，连续几次后还累积「You have repeated the same response」。`openlaoke/core/small_model_optimizations.py` 现在只在没有工具调用时报告空回复，也不会把连续工具回合算成重复文本。
3. **`python3 -m pytest` 被误判为需要说明的高风险命令。** 原分类器把 `python -m pytest` 列为安全测试命令，却漏了 `python3 -m pytest`。实测 LFM3 和 Spark 常因此浪费一到三轮，甚至把 `--justification` 误写进要执行的命令，触发 `Needs justification` 重试或直接耗尽 180 秒预算。`openlaoke/utils/permissions/command_risk.py` 现在把 `python3`、`python3.12` 等解释器执行 `pytest`、`unittest`、`mypy`、`ruff`、`black`、`isort` 视为安全测试命令，其他解释器命令的判定规则保持不变。
4. **本地小模型的工具轮次上限过低。** 旧上限为 `tiny=6`、`small=8`，而一次完整的读文件、改三处、跑测试往往需要七到九轮；模型常在三处编辑尚未做完时被强制进入收尾阶段。`openlaoke/core/repl.py` 与 `openlaoke/core/engine.py` 已调整为 `tiny=10`、`small=12`、`medium=14`、`large=16`。
5. **工具参数别名没有覆盖 `description` 等常见写法。** 模型在 Bash 里常把 `justification` 写成 `description`、`reason` 或 `why`，旧校验器不会映射，仍会触发 `Needs justification`。`ToolCallValidator` 已增加这些别名，并且别名只在目标工具的 schema 真正包含 `justification` 时生效，避免把无关参数硬塞给其他工具。
6. **测试已经通过后仍继续追加验证，最终在 180 秒处超时。** 原 `verifies_artifact` 只认命令里出现刚写入文件名的情形，不认识 `python3 -m pytest -q` 这类测试运行器。`openlaoke/core/engine.py` 现在把 `pytest`、`py.test` 与 `python* -m unittest` 的成功执行视作验证完成，`--version`、`--help`、`--collect-only` 除外；测试通过后直接进入最终回答，不再允许模型继续追加无意义的检查。

实验 runner `experiments/freehand-local-2026-12-19/run.py` 另外补齐了优化模型文件、采样、KV cache、Flash Attention、推理预算与 `--reasoning-effort` 的透传，并把 `local_reasoning_effort` 写入受测 provider 配置。这样本地模型可以真正收到 Spark 需要的 `low` 推理强度，而不会被 `none` 覆盖。

## 最终复测结果

最终一轮使用 `reliability/final-v4/`，每项都由独立 verifier 重新执行，并复核产物与模型文件哈希。完整性检查通过，15 项 verifier 重跑，30 个产物哈希核对，3 个模型文件哈希核对。

| 配置 | pi | jcode | balanced | opencode | deep | 通过 | 耗时范围 |
|---|---:|---:|---:|---:|---:|---:|---|
| LFM3 1.7B QAD-Q4_0，reasoning 开，推荐采样 | 111.6 秒 | 98.4 秒 | 106.4 秒 | 173.1 秒 | 172.8 秒 | 5/5 | 98.4–173.1 秒 |
| Spark 1.7B 行编辑 Q4_K_M，reasoning low，top_k=0 | 118.1 秒 | 159.4 秒 | 132.1 秒 | 135.8 秒 | 127.1 秒 | 5/5 | 118.1–159.4 秒 |
| LFM3 1.7B Q4_K_M 对照，reasoning 开，推荐采样 | 78.8 秒 | 96.7 秒 | 88.0 秒 | 180.0 秒超时 | 160.2 秒 | 4/5 | 78.8–180.0 秒 |

作为参照，最早一轮原版模型、reasoning 关闭且使用默认采样时，LFM3 在五种模式下 0/5 通过，Spark 只有 `opencode` 通过，为 1/5。仅开启 reasoning 和推荐采样但尚未修复 OpenLaoKe 时，LFM3 `Q4_K_M` 提升到 2/5，Spark 原版 5/5，Spark 行编辑版因第六轮被强制收尾只过 4/5。完成解析、轮次、命令风险与验证早停修复后，LFM3 `QAD-Q4_0` 和 Spark 行编辑版都达到 5/5。

其他消融结果如下。

- LFM3 `Q4_K_M` 在关闭 reasoning、只使用推荐采样并带解析修复时，`balanced` 仍为 0/1，49.3 秒后以逻辑错误结束；开启 reasoning 是 LFM3 修复任务可用性的必要条件。
- LFM3 `Q8_0` 在修复前的 10 组对照中为 2/5，和 `Q4_K_M` 的 2/5 相同，但平均更慢且文件约 1.85 GB，因此没有进入最终推荐。
- Spark 行编辑版在早停修复前，原版 `deep` 与 `opencode` 会在测试已经通过后继续追加检查，分别在 180 秒超时；加入测试成功早停后，这两项分别以 89.5 秒和 130.8 秒通过。行编辑版最终一轮五种模式全部通过，耗时均低于 180 秒。

## 模型文件与核验

| 用途 | 文件 | SHA-256 | 大小 |
|---|---|---|---:|
| Spark 原版基线 | `Spark-X2.6-1.7B-Q4_K_M.gguf` | `7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7` | 1,768,720,512 字节 |
| Spark 推荐行编辑版 | `Spark-X2.6-1.7B-noloop-headrow-Q4_K_M.gguf` | `961212b2bc80407f922af9b8241065af2e8be5105f633cb9c3c48f10f20d4284` | 1,768,720,512 字节 |
| LFM3 推荐 QAD-Q4_0 | `LFM3-1.7B-QAD-Q4_0.gguf` | `43a7d09a0e9cba91b63eb7052488b9564569bddfd65754d2e426465e572a7452` | 1,049,615,680 字节 |
| LFM3 原版 Q4_K_M 基线 | `LFM3-1.7B-Q4_K_M.gguf` | `5ba1edf4bc3571bf0a093335eb5adef0685a7a4196404a3f5e425af3545857bf` | 1,092,492,672 字节 |
| LFM3 Q8_0 对照 | `LFM3-1.7B-Q8_0.gguf` | `8f6b24182258205e9e01e21f1f24a1f208c1e8115578825d202ce39976af20b6` | 1,846,238,496 字节 |

Spark 行编辑文件使用 `verify_spark_patch.py` 逐字节验证，结果保存在 `spark_patch_verification.json`。与源文件相比，差异全部落在 `output.weight` 第 4 行的 1973 个字节内，行外差异为 0。`delta4_17.f32` 的 SHA-256 为 `a800a1d44d55b5bb973a1aa44c543d32bb437c06b2e5211f1922b081fa9016fd`。LFM3 三个下载文件的 SHA-256 已分别与 Hugging Face 公布值核对一致。

## 复现命令

Spark 行编辑版在五种模式下的运行方式如下，`--reasoning-effort low` 会同时写入 OpenLaoKe 会话配置和 provider 的 `local_reasoning_effort`。

```bash
PY=/Users/fred/miniconda3/bin/python
for MODE in pi jcode balanced opencode deep; do
  $PY experiments/freehand-local-2026-12-19/run.py \
    --model spark \
    --model-file /Users/fred/models/Spark-X2.6-1.7B-GGUF/Spark-X2.6-1.7B-noloop-headrow-Q4_K_M.gguf \
    --model-label 'Spark X2.6 1.7B Q4_K_M head-row edit reasoning low' \
    --optimization-profile spark-1.7b-head-row-reasoning-low \
    --mode "$MODE" --autonomy freehand --budget standard \
    --reasoning on --reasoning-effort low --temperature 1.0 --top-k 0 \
    --tasks fix_tests --output-dir experiments/model-optimizations-2026-12-19/reliability/final-v4
done
```

LFM3 推荐版使用官方 QAD 权重，开启 reasoning 并采用模型卡推荐采样。

```bash
PY=/Users/fred/miniconda3/bin/python
for MODE in pi jcode balanced opencode deep; do
  $PY experiments/freehand-local-2026-12-19/run.py \
    --model lfm3 \
    --model-file /Users/fred/models/LFM3-1.7B-GGUF/LFM3-1.7B-QAD-Q4_0.gguf \
    --model-label 'LFM3 1.7B QAD Q4_0 reasoning + recommended sampling' \
    --optimization-profile lfm3-qad-reasoning-recommended \
    --mode "$MODE" --autonomy freehand --budget standard \
    --reasoning on --temperature 0.1 --top-k 50 --repeat-penalty 1.1 \
    --tasks fix_tests --output-dir experiments/model-optimizations-2026-12-19/reliability/final-v4
done
```

汇总时重新运行独立 verifier 并核对产物与模型哈希。

```bash
$PY experiments/local-model-modes/summarize_modes.py \
  --output-dir experiments/model-optimizations-2026-12-19/reliability/final-v4
```

手工配置 OpenLaoKe 连接 Spark 时，需要让 `llama-server` 以 `--reasoning on` 启动，并在 provider 配置中写上 `local_reasoning_effort` 为 `low`。对应片段如下。

```json
{
  "provider_type": "openai_compatible",
  "api_key": "",
  "base_url": "http://127.0.0.1:18788/v1",
  "default_model": "spark-2.6-1.7b-q4",
  "models": ["spark-2.6-1.7b-q4"],
  "enabled": true,
  "is_local": true,
  "local_reasoning_effort": "low"
}
```

手工配置 LFM3 时，`llama-server` 的启动参数包含 `--reasoning on --top-k 50 --repeat-penalty 1.1`，OpenLaoKe 请求使用 `temperature=0.1`。模板本身忽略 `reasoning_effort`，思考开关由服务端 `--reasoning on` 控制。

## 测试与验证

- 定向 pytest 共 515 项通过，覆盖文本工具调用恢复、工具参数校验、命令风险分级、小模型守护、引擎循环、REPL 循环、CLI 入口与本地模型 runner。
- `ruff format --check` 与 `ruff check` 对全部改动文件通过，`git diff --check` 无空白错误。
- 最终矩阵 15 项 verifier 重跑全部与记录一致，产物哈希与模型文件哈希全部一致。
- 原始模型文件保持原样，两份 Spark 模型哈希分别与上游公布值一致，LFM3 三个量化文件哈希均与官方发布值一致。

## 局限

- 稳定性数据来自 `fix_tests` 单项任务，每个配置每个模式一次运行，种子为 42。它能说明这条具体任务链路上的工具调用与收尾可靠性，不等于所有编码任务的通过率。
- LFM3 `QAD-Q4_0` 与 `Q4_K_M` 在最终一轮的通过数分别为 5/5 与 4/5，而两者在更早的修复后对照中各为 9/10，差距仍在单次运行的波动范围内。选用 QAD 的理由是官方量化感知蒸馏权重、文件略小以及最终一轮全部通过，并非断定它普遍强于 `Q4_K_M`。
- Spark 行编辑版只改了 2048 个输出头权重中的一行。上游报告的 loop-rate 降幅来自其特定受控提示集，不保证消除所有工具循环；这轮结果只能说明它在本机 OpenLaoKe 的五种模式和固定预算下全部通过。
- Spark 原版在早期修复后为 5/5，其中 `deep` 与 `opencode` 两项在加入早停后单独复测通过；因此本轮数据不足以证明行编辑补丁一定比原版通过率更高，但它确实保持了 5/5，且经过逐字节核验没有破坏其他权重。
- 本机为 Apple M4、16 GB 统一内存，llama.cpp 版本为 1.1.1，上下文 16384，过程超时 180 秒。换到更慢硬件或更长任务时，应先确认耗时余量。
- LFM3 使用 LFM Open License v1.0，Spark 1.7B 使用 Apache-2.0，分发或商用前需按各自许可条款确认。

## 来源

- [Spark-X2.6-1.7B-noloop-headrow-GGUF https://huggingface.co/graydini/Spark-X2.6-1.7B-noloop-headrow-GGUF](https://huggingface.co/graydini/Spark-X2.6-1.7B-noloop-headrow-GGUF)（1.7B 专用行编辑、delta4_17.f32、编辑报告与局限说明）
- [XHToken Spark-X2.6-1.7B-GGUF https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF)（原生 GGUF、思考预算与已知问题说明）
- [LiquidAI LFM3-1.7B-GGUF https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF](https://huggingface.co/LiquidAI/LFM3-1.7B-GGUF)（官方 QAD-Q4_0、Q8_0、量化文件哈希与推荐采样参数）
- [LiquidAI LFM3-1.7B https://huggingface.co/LiquidAI/LFM3-1.7B](https://huggingface.co/LiquidAI/LFM3-1.7B)（模型卡、工具调用格式与适用边界）
- [AtomicChat LFM3-1.7B-GGUF https://huggingface.co/AtomicChat/LFM3-1.7B-GGUF](https://huggingface.co/AtomicChat/LFM3-1.7B-GGUF)（量化与 imatrix 对照方案，本轮未作为推荐）
