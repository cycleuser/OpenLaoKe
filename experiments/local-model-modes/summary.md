# 本地模型调用模式试测

通过率由独立 verifier 判定；自评只用于观察模型判断是否与 verifier 一致。

| 模型 | Harness | Autonomy | 预算 | 自评 | 任务 | 通过 | 超时 | 平均耗时 | 自评解析 | 与验证不一致 |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|
| lfm3 | balanced | freehand | standard | 关 | 1 | 0/1 | 0 | 57.6 秒 | 0/0 | 0 |
| lfm3 | deep | freehand | standard | 关 | 1 | 0/1 | 0 | 56.6 秒 | 0/0 | 0 |
| lfm3 | jcode | freehand | standard | 关 | 1 | 0/1 | 0 | 56.3 秒 | 0/0 | 0 |
| lfm3 | opencode | freehand | standard | 关 | 1 | 0/1 | 0 | 84.2 秒 | 0/0 | 0 |
| lfm3 | pi | freehand | standard | 关 | 1 | 0/1 | 0 | 56.1 秒 | 0/0 | 0 |
| spark | balanced | freehand | standard | 关 | 1 | 0/1 | 0 | 57.0 秒 | 0/0 | 0 |
| spark | deep | freehand | standard | 关 | 1 | 0/1 | 0 | 96.6 秒 | 0/0 | 0 |
| spark | jcode | freehand | standard | 关 | 1 | 0/1 | 0 | 65.3 秒 | 0/0 | 0 |
| spark | opencode | freehand | standard | 关 | 1 | 1/1 | 0 | 101.6 秒 | 0/0 | 0 |
| spark | pi | freehand | standard | 关 | 1 | 0/1 | 0 | 52.3 秒 | 0/0 | 0 |

完整性：通过；10 项 verifier 重跑，20 个产物哈希复核。
未纳入早期未确认请求参数生效的运行：12 次。
每个模式每个任务目前只跑一次；结果用于试测，不代表稳定排名。
原始配置、逐项日志和产物保存在 `runs/<model>/<run-id>/`。
