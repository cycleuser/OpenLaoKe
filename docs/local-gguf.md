# 本地 GGUF（可选功能）

OpenLaoKe 核心不依赖 llama.cpp，也没有内置下载器。本地 GGUF 是外挂能力：
`scripts/local_gguf.py` 负责下模型、起服务、写 provider；核心只是像对待 Ollama
一样，把这个端点当作 OpenAI 兼容的本地 provider。

因此：

- 不装 llama.cpp 也能正常用 OpenLaoKe，启动时不会探测、不会下载、不会报错。
- Windows 上装不了 llama.cpp 也没关系：`download` 与 `register` 仍然可用，把
  provider 指向自己的本地服务（Ollama、LM Studio、LM Studio 的 server）即可。
- 脚本只用标准库，不进 `pyproject.toml` 的依赖，也不进 `openlaoke` 包。

## 命令

```bash
python scripts/local_gguf.py list                 # 内置档位与体积
python scripts/local_gguf.py download qwen3.5-2b  # 下载，支持断点续传
python scripts/local_gguf.py download spark-x2.6-1.7b
python scripts/local_gguf.py up qwen3.5-2b        # 下载 + 后台启动 + 注册 provider
python scripts/local_gguf.py serve --file <path>  # 直接服务已有的 gguf，不下载
python scripts/local_gguf.py up qwen3.5-2b --activate   # 同时设为默认
python scripts/local_gguf.py status qwen3.5-2b
python scripts/local_gguf.py stop qwen3.5-2b
```

本地已经有 gguf 文件时，跳过预设与下载，直接给路径：

```bash
python scripts/local_gguf.py serve \
  --file ~/models/LFM3-1.7B-patch/LFM3-1.7B-imend-Q4_K_M.gguf \
  --alias lfm3-1.7b-q4 --port 8088 --daemon
python scripts/local_gguf.py status --file ~/models/LFM3-1.7B-patch/LFM3-1.7B-imend-Q4_K_M.gguf
python scripts/local_gguf.py stop --file ~/models/LFM3-1.7B-patch/LFM3-1.7B-imend-Q4_K_M.gguf
```

`--file` 模式不查仓库、不下载，`--alias` 决定 `/v1/models` 里显示的模型名。要写进
OpenLaoKe 配置就再加 `--register`（provider 名由文件名生成，如
`local_lfm3_1_7b_imend_q4_k_m`），已有同名 provider 时直接指向它即可，不必重复注册。

模型按 `~/models/<仓库名>/<量化文件>.gguf` 存放，和你现有的 GGUF 目录一致。
用 `OPENLAOKE_MODEL_DIR` 可以换根目录。pid、端口、日志放在
`~/.openlaoke/local_gguf/`，模型目录里只留权重。

`--ctx` 默认 32768。OpenLaoKe 的系统提示词加工具表在 2B 以下的模型上通常要 8000
以上 token，8192 的上下文会直接报 `exceed_context_size_error`。

`register` 写入的条目形如：

```json
"local_qwen3_5_2b": {
  "provider_type": "openai_compatible",
  "api_key": "",
  "base_url": "http://127.0.0.1:8088/v1",
  "default_model": "qwen3.5-2b-q4",
  "models": ["qwen3.5-2b-q4"],
  "model_labels": {"qwen3.5-2b-q4": "Qwen3.5 2B Q4_K_M"},
  "is_local": true,
  "enabled": true
}
```

`is_local: true` 有两个作用：核心不要求 API key，模型列表会先探测端口，服务没起
时该 provider 自动隐藏，不会每次都冒出来。

## 各平台

| 平台 | 需要什么 | 说明 |
|---|---|---|
| macOS | `brew install llama.cpp` | 提供 `llama-server`，Metal 默认可用，`--ngl 99` 全量上 GPU |
| Linux | 发行版包或自行编译 | 同上，NVIDIA 需编译时带 CUDA |
| Windows | `llama-server.exe` 加入 PATH | 从 [llama.cpp releases](https://github.com/ggml-org/llama.cpp/releases) 下 win-x64 包解压即可，不需要 Python 绑定 |

二进制不在 PATH 时，可以用 `LLAMA_SERVER=/path/to/llama-server` 指定。找不到时脚本
只打印对应平台的安装提示，不会自动安装，也不会影响 `download`。

## 档位选择

| key | 权重 | 用途 |
|---|---:|---|
| `qwen3.5-0.8b` | 0.53 GB | 最低配，中文能对话，复杂工具调用容易跑偏 |
| `qwen3.5-2b` | 1.28 GB | 默认，中文与简单工具调用都能用 |
| `qwen3.5-4b` | 2.74 GB | 编程与工具调用明显更好 |
| `lfm3-1.7b` | 1.10 GB | 同尺寸里质量更稳，启动要关 reasoning |
| `spark-x2.6-1.7b` | 1.77 GB | Spark X2.6 1.7B 的 Q4_K_M GGUF |

## 预期

按仓库里 `docs/lfm3-local-models.md` 的实测，这一量级的模型适合解释、改写、单文件
生成，不适合长时间无人值守的 agent 循环：文件往往写对，但不会自己收尾。把
provider 设为默认之前，先用一句话任务确认它能正常返回，再考虑让它接工具。

下载源是 ModelScope，走 `https://modelscope.cn/models/<repo>/resolve/master/<file>`
直链，支持 Range 续传，下载中断后重跑同一条命令即可接着下。
