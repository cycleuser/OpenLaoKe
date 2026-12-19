# 本机可运行任务集结果

本结果是 OpenLaoKe 仓库内任务的本地复测，不是 FreeHand 论文五类官方基准。

| 模型 | 编码任务 | 日常任务 | 总通过 | 平均耗时 |
|---|---:|---:|---:|---:|
| LFM3 1.7B Q4_K_M | 6/12 | 3/8 | 9/20 | 49.4 秒 |
| Spark X2.6 1.7B Q4_K_M | 5/12 | 5/8 | 10/20 | 36.1 秒 |

### LFM3 1.7B Q4_K_M
- 未通过的编码任务：fix_tests, refactor, cli, git, docx_table, async。
- 未通过的日常任务：tidy_notes, clean_csv, index, email, budget。

### Spark X2.6 1.7B Q4_K_M
- 未通过的编码任务：merge, fix_tests, refactor, cli, regex, git, async。
- 未通过的日常任务：clean_csv, weekly, budget。

每模型 20 项：12 项编码任务与 8 项日常任务；通过以文件系统 verifier 为准。
模型使用 OpenLaoKe `freehand` profile。单次试跑，结果不能视为统计排名。
独立复验：40 个 verifier，149 个文件哈希；完整性=通过。

逐项详情和原始运行日志见 `runs/<model>/<run-id>/`；机器可读汇总见 `summary.json`。
