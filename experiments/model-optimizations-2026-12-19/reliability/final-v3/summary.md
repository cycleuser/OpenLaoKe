# 本地模型稳定性与优化复测

通过率由独立 verifier 判定；自评只用于观察模型判断是否与 verifier 一致。

| 模型 | Harness | Autonomy | 预算 | 自评 | 任务 | 通过 | 超时 | 平均耗时 | 工具请求 | 需说明重试 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|
| LFM3 1.7B QAD Q4_0 reasoning + recommended sampling (lfm3-qad-reasoning-recommended) | balanced | freehand | standard | 关 | 1 | 1/1 | 0 | 97.3 秒 | 7 | 0 |
| LFM3 1.7B QAD Q4_0 reasoning + recommended sampling (lfm3-qad-reasoning-recommended) | deep | freehand | standard | 关 | 1 | 0/1 | 1 | 180.0 秒 | 11 | 0 |
| LFM3 1.7B QAD Q4_0 reasoning + recommended sampling (lfm3-qad-reasoning-recommended) | jcode | freehand | standard | 关 | 1 | 1/1 | 0 | 90.6 秒 | 7 | 0 |
| LFM3 1.7B QAD Q4_0 reasoning + recommended sampling (lfm3-qad-reasoning-recommended) | opencode | freehand | standard | 关 | 1 | 1/1 | 0 | 161.9 秒 | 8 | 0 |
| LFM3 1.7B QAD Q4_0 reasoning + recommended sampling (lfm3-qad-reasoning-recommended) | pi | freehand | standard | 关 | 1 | 1/1 | 0 | 86.0 秒 | 7 | 0 |
| LFM3 1.7B Q4_K_M reasoning + recommended sampling (lfm3-q4-reasoning-recommended) | balanced | freehand | standard | 关 | 1 | 1/1 | 0 | 120.5 秒 | 7 | 0 |
| LFM3 1.7B Q4_K_M reasoning + recommended sampling (lfm3-q4-reasoning-recommended) | deep | freehand | standard | 关 | 1 | 1/1 | 0 | 154.9 秒 | 7 | 0 |
| LFM3 1.7B Q4_K_M reasoning + recommended sampling (lfm3-q4-reasoning-recommended) | jcode | freehand | standard | 关 | 1 | 1/1 | 0 | 93.2 秒 | 7 | 0 |
| LFM3 1.7B Q4_K_M reasoning + recommended sampling (lfm3-q4-reasoning-recommended) | opencode | freehand | standard | 关 | 1 | 1/1 | 0 | 150.5 秒 | 8 | 0 |
| LFM3 1.7B Q4_K_M reasoning + recommended sampling (lfm3-q4-reasoning-recommended) | pi | freehand | standard | 关 | 1 | 1/1 | 0 | 131.4 秒 | 10 | 0 |
| Spark X2.6 1.7B Q4_K_M reasoning low (spark-q4-reasoning-low) | balanced | freehand | standard | 关 | 1 | 1/1 | 0 | 131.8 秒 | 6 | 0 |
| Spark X2.6 1.7B Q4_K_M reasoning low (spark-q4-reasoning-low) | deep | freehand | standard | 关 | 1 | 0/1 | 1 | 180.0 秒 | 10 | 2 |
| Spark X2.6 1.7B Q4_K_M reasoning low (spark-q4-reasoning-low) | jcode | freehand | standard | 关 | 1 | 1/1 | 0 | 166.6 秒 | 8 | 0 |
| Spark X2.6 1.7B Q4_K_M reasoning low (spark-q4-reasoning-low) | opencode | freehand | standard | 关 | 1 | 0/1 | 1 | 180.0 秒 | 7 | 0 |
| Spark X2.6 1.7B Q4_K_M reasoning low (spark-q4-reasoning-low) | pi | freehand | standard | 关 | 1 | 1/1 | 0 | 158.8 秒 | 7 | 0 |
| Spark X2.6 1.7B Q4_K_M head-row edit reasoning low (spark-1.7b-head-row-reasoning-low) | balanced | freehand | standard | 关 | 1 | 1/1 | 0 | 113.5 秒 | 9 | 0 |
| Spark X2.6 1.7B Q4_K_M head-row edit reasoning low (spark-1.7b-head-row-reasoning-low) | deep | freehand | standard | 关 | 1 | 1/1 | 0 | 134.0 秒 | 10 | 0 |
| Spark X2.6 1.7B Q4_K_M head-row edit reasoning low (spark-1.7b-head-row-reasoning-low) | jcode | freehand | standard | 关 | 1 | 1/1 | 0 | 134.1 秒 | 11 | 0 |
| Spark X2.6 1.7B Q4_K_M head-row edit reasoning low (spark-1.7b-head-row-reasoning-low) | opencode | freehand | standard | 关 | 1 | 1/1 | 0 | 155.9 秒 | 10 | 0 |
| Spark X2.6 1.7B Q4_K_M head-row edit reasoning low (spark-1.7b-head-row-reasoning-low) | pi | freehand | standard | 关 | 1 | 1/1 | 0 | 96.9 秒 | 9 | 0 |

完整性：通过；20 项 verifier 重跑，40 个产物哈希及 4 个模型文件哈希复核。
未纳入早期未确认请求参数生效的运行：0 次。
每个模式每个任务目前只跑一次；结果用于试测，不代表稳定排名。
原始配置、逐项日志和产物保存在 `runs/<model>/<run-id>/`。
