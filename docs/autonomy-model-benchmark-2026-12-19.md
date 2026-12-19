# OpenLaoKe 自主程度改动实测

测试时间：2026-12-19。当前工作树中的 OpenLaoKe 版本为 0.1.52。

本次用两项可以独立判定的代码任务测试模型能否完成“编写—运行验证—结束”流程：

1. 编写迭代版 Fibonacci 程序，运行后要求 `fib(10)` 输出 `55`。
2. 编写归并排序程序，运行后要求输入 `[5, 3, 1, 4, 2]` 得到 `[1, 2, 3, 4, 5]`。

每项任务都在新目录执行。通过条件是生成的文件存在、能由 Python 单独运行，且输出符合预期；不以模型自己的完成说明作为判据。每个模型每项只运行一次，因此结果用于短任务烟测，不代表统计性能或复杂项目能力。

| 调用端 | 模型 | Fibonacci | 归并排序 | 通过数 | 平均用时 |
|---|---|---:|---:|---:|---:|
| OpenLaoKe（adaptive） | LFM3 1.7B Q4_K_M | 通过 · 49.6 秒 | 通过 · 58.8 秒 | 2/2 | 54.2 秒 |
| OpenLaoKe（adaptive） | Spark X2.6 1.7B Q4_K_M | 通过 · 38.5 秒 | 通过 · 28.9 秒 | 2/2 | 33.7 秒 |
| OpenCode CLI | Mimo V2.6 Flash Free | 通过 · 46.8 秒 | 通过 · 36.3 秒 | 2/2 | 41.6 秒 |
| OpenCode CLI | Nemotron 3.5 Super VL Free | 通过 · 25.2 秒 | 通过 · 28.3 秒 | 2/2 | 26.8 秒 |
| OpenCode CLI | SubQ Savant 1.4 Free | 通过 · 23.7 秒 | 通过 · 26.2 秒 | 2/2 | 25.0 秒 |

两款本地模型均在 OpenLaoKe 中完成两项任务，并通过独立运行验证。Spark 本轮总用时较短；但 LFM3 与 Spark 各只有一次试跑，不能据此认定稳定的速度差异。三个 OpenCode 模型同样通过两项任务。

## 测试条件与比较边界

- 本地模型通过 OpenLaoKe CLI 调用，使用 `adaptive` 自主程度、16,384 token 上下文、llama.cpp 1.1.1 Metal，reasoning 关闭，随机种子 42。模型服务预先启动；计时不包括模型载入时间。
- OpenCode 模型通过 `opencode run --standalone --auto` 调用，使用 OpenCode v2.6.4 当前可用的三个免费模型。计时包括独立服务启动与网络响应。
- OpenLaoKe 没有配置 `OPENCODE_API_KEY`，因此没有把 OpenCode CLI 的私有认证转交给 OpenLaoKe。表中两种调用端的耗时不宜直接比较。
- 这些任务主要验证小模型能否按要求生成并运行简单代码，不能说明其长任务规划、复杂工具调用或持续自主工作的表现。

模型文件 SHA-256：

- LFM3：`5ba1edf4bc3571bf0a093335eb5adef0685a7a4196404a3f5e425af3545857bf`
- Spark X2.6：`7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7`

逐项运行时间、验证输出及生成文件 SHA-256 见 [`bench/results/autonomy-model-smoke-2026-12-19.json`](../bench/results/autonomy-model-smoke-2026-12-19.json)。
