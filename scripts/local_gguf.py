#!/usr/bin/env python3
"""Local GGUF helper for OpenLaoKe (optional, not part of the package).

Downloads a GGUF model from ModelScope, serves it with llama.cpp's
``llama-server``, and registers the endpoint as an OpenLaoKe provider.

Everything here is standard library: the downloader speaks HTTPS with
``urllib`` and the server is the external ``llama-server`` binary. OpenLaoKe
itself never imports this file, never checks for the binary at startup, and
never downloads anything on its own. If llama.cpp is unavailable (common on
Windows), ``download`` and ``register`` still work and you can point the
provider at any other OpenAI-compatible local server.

Typical use::

    python scripts/local_gguf.py up qwen3.5-2b      # download + serve + register
    python scripts/local_gguf.py status
    python scripts/local_gguf.py stop

The provider is written as ``openai_compatible`` with ``is_local: true`` and a
``http://127.0.0.1:<port>/v1`` base URL, which is exactly how the existing
GGUF entries in ``~/.openlaoke/config.json`` are shaped.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

MODELSCOPE_RESOLVE = "https://modelscope.cn/models/{repo}/resolve/master/{file}"
MODELSCOPE_FILES = "https://modelscope.cn/api/v1/models/{repo}/repo/files?Revision=master&Root="
HOME = Path.home()
CONFIG_PATH = HOME / ".openlaoke" / "config.json"
MODEL_ROOT = Path(os.environ.get("OPENLAOKE_MODEL_DIR", "~/models")).expanduser()
STATE_DIR = HOME / ".openlaoke" / "local_gguf"
UA = "openlaoke-localgguf/1.0 (+https://github.com/OpenLaoKe/OpenLaoKe)"


@dataclass(frozen=True)
class Preset:
    key: str
    repo: str
    filename: str
    alias: str
    label: str
    size_gb: float
    note: str


PRESETS: dict[str, Preset] = {
    "qwen3.5-0.8b": Preset(
        key="qwen3.5-0.8b",
        repo="unsloth/Qwen3.5-0.8B-GGUF",
        filename="Qwen3.5-0.8B-Q4_K_M.gguf",
        alias="qwen3.5-0.8b-q4",
        label="Qwen3.5 0.8B Q4_K_M",
        size_gb=0.53,
        note="最小档，中文对话够用，复杂工具调用容易走偏",
    ),
    "qwen3.5-2b": Preset(
        key="qwen3.5-2b",
        repo="unsloth/Qwen3.5-2B-GGUF",
        filename="Qwen3.5-2B-Q4_K_M.gguf",
        alias="qwen3.5-2b-q4",
        label="Qwen3.5 2B Q4_K_M",
        size_gb=1.28,
        note="默认推荐，中文与简单工具调用都能用，16GB 机器余量充足",
    ),
    "qwen3.5-4b": Preset(
        key="qwen3.5-4b",
        repo="unsloth/Qwen3.5-4B-GGUF",
        filename="Qwen3.5-4B-Q4_K_M.gguf",
        alias="qwen3.5-4b-q4",
        label="Qwen3.5 4B Q4_K_M",
        size_gb=2.74,
        note="编程与工具调用明显更好，代价是 2.7GB 磁盘和更多内存",
    ),
    "lfm3-1.7b": Preset(
        key="lfm3-1.7b",
        repo="ggml-org/LFM3-1.7B-GGUF",
        filename="LFM3-1.7B-Q4_K_M.gguf",
        alias="lfm3-1.7b-q4",
        label="LFM3 1.7B Q4_K_M",
        size_gb=1.10,
        note="同尺寸里实测质量更稳，启动需关掉 reasoning",
    ),
    "spark-x2.6-1.7b": Preset(
        key="spark-x2.6-1.7b",
        repo="XHToken/Spark-X2.6-1.7B-GGUF",
        filename="Spark-X2.6-1.7B-Q4_K_M.gguf",
        alias="spark-2.6-1.7b-q4",
        label="Spark X2.6 1.7B Q4_K_M",
        size_gb=1.77,
        note="Spark X2.6 1.7B 的 Q4_K_M GGUF",
    ),
}

DEFAULT_PRESET = "qwen3.5-2b"


def preset_provider_name(preset: Preset) -> str:
    """Provider key used inside ``~/.openlaoke/config.json``."""
    return "local_" + slugify(preset.key)


def slugify(text: str) -> str:
    return "".join(ch if ch.isalnum() else "_" for ch in text.lower()).strip("_")


def model_path(preset: Preset) -> Path:
    """``~/models/<repo-name>/<quant>.gguf``, matching the existing layout."""
    return MODEL_ROOT / preset.repo.split("/")[-1] / preset.filename


@dataclass(frozen=True)
class Target:
    name: str
    gguf: Path
    alias: str
    label: str


def target_from_preset(preset: Preset) -> Target:
    return Target(
        name=preset_provider_name(preset),
        gguf=model_path(preset),
        alias=preset.alias,
        label=preset.label,
    )


def target_from_file(path: Path, alias: str | None = None, name: str | None = None) -> Target:
    resolved = path.expanduser()
    if not resolved.is_absolute():
        resolved = resolved.resolve()
    stem = resolved.stem
    return Target(
        name=name or "local_" + slugify(stem),
        gguf=resolved,
        alias=alias or slugify(stem).replace("_", "-"),
        label=alias or stem,
    )


def pid_path(name: str) -> Path:
    return STATE_DIR / f"{name}.pid"


def port_path(name: str) -> Path:
    return STATE_DIR / f"{name}.port"


def log_path(name: str) -> Path:
    return STATE_DIR / f"{name}.log"


def human(size: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.2f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024
    return f"{size:.2f} GB"


def log(msg: str) -> None:
    print(msg, flush=True)


def remote_size(repo: str, filename: str) -> int | None:
    """Ask the ModelScope file API for the exact byte size of one file."""
    url = MODELSCOPE_FILES.format(repo=urllib.parse.quote(repo, safe="/"))
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20
        ) as resp:
            data = json.load(resp)
    except Exception:
        return None
    for entry in data.get("Data", {}).get("Files", []):
        if entry.get("Name") == filename:
            size = entry.get("Size")
            return int(size) if size is not None else None
    return None


def download(preset: Preset, force: bool = False) -> Path:
    """Download one GGUF file, resuming a previous partial transfer."""
    dest = model_path(preset)
    expected = remote_size(preset.repo, preset.filename)
    if dest.exists() and not force:
        actual = dest.stat().st_size
        if expected is None or actual == expected:
            log(f"已存在：{dest}（{human(actual)}），跳过下载")
            return dest
        log(f"本地文件大小不符（{actual} != {expected}），重新下载")
        dest.unlink()

    dest.parent.mkdir(parents=True, exist_ok=True)
    part = dest.with_name(dest.name + ".part")
    have = part.stat().st_size if part.exists() else 0
    if expected is not None and have > expected:
        part.unlink()
        have = 0

    url = MODELSCOPE_RESOLVE.format(
        repo=urllib.parse.quote(preset.repo, safe="/"),
        file=urllib.parse.quote(preset.filename),
    )
    headers = {"User-Agent": UA}
    if have:
        headers["Range"] = f"bytes={have}-"
        log(f"断点续传，已有 {human(have)}")

    log(f"下载 {preset.repo}/{preset.filename}")
    req = urllib.request.Request(url, headers=headers)
    try:
        resp = urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as exc:
        if exc.code == 416:
            part.rename(dest)
            log(f"完成：{dest}（{human(dest.stat().st_size)}）")
            return dest
        raise

    with resp:
        if have and resp.status != 206:
            log("服务器未接受断点续传，从头下载")
            have = 0
            part.unlink(missing_ok=True)
        total = expected or (have + int(resp.headers.get("Content-Length") or 0) or None)
        mode = "ab" if have else "wb"
        done = have
        started = time.monotonic()
        last_report = 0.0
        with open(part, mode) as fh:
            while True:
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                fh.write(chunk)
                done += len(chunk)
                now = time.monotonic()
                if now - last_report >= 1.0:
                    last_report = now
                    speed = (done - have) / max(now - started, 1e-6)
                    if total:
                        pct = done * 100 / total
                        log(f"  {pct:5.1f}%  {human(done)} / {human(total)}  {human(speed)}/s")
                    else:
                        log(f"  {human(done)}  {human(speed)}/s")

    if total is not None and part.stat().st_size != total:
        raise SystemExit(f"下载不完整：{part.stat().st_size} != {total}，重跑一次会继续续传")
    part.rename(dest)
    log(f"完成：{dest}（{human(dest.stat().st_size)}）")
    return dest


def find_llama_server() -> str:
    """Locate ``llama-server`` without ever installing it."""
    override = os.environ.get("LLAMA_SERVER", "").strip()
    if override:
        path = Path(override).expanduser()
        if path.exists():
            return str(path)
        raise SystemExit(f"LLAMA_SERVER 指向的文件不存在：{path}")
    for name in ("llama-server", "llama-server.exe"):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        "/opt/homebrew/bin/llama-server",
        "/usr/local/bin/llama-server",
        HOME / "llama.cpp" / "llama-server",
        HOME / "llama.cpp" / "build" / "bin" / "llama-server",
        HOME / "llama.cpp" / "build" / "bin" / "Release" / "llama-server.exe",
    ):
        if Path(candidate).exists():
            return str(candidate)
    raise SystemExit(missing_server_hint())


def missing_server_hint() -> str:
    if sys.platform == "darwin":
        how = "brew install llama.cpp"
    elif sys.platform.startswith("win"):
        how = (
            "从 https://github.com/ggml-org/llama.cpp/releases 下载 win-x64 压缩包，"
            "解压后把含 llama-server.exe 的目录加入 PATH，或设置 LLAMA_SERVER 指向该文件"
        )
    else:
        how = "用发行版包管理器安装 llama.cpp，或从 https://github.com/ggml-org/llama.cpp 自行编译"
    return (
        "找不到 llama-server。这是可选功能，OpenLaoKe 本身不依赖它；"
        "只用 download / register 也完全可用。\n"
        f"需要本地推理时：{how}"
    )


def health_url(port: int) -> str:
    return f"http://127.0.0.1:{port}/health"


def wait_healthy(port: int, timeout: float = 180.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url(port), timeout=2) as resp:
                if resp.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.5)
    return False


def running(port: int) -> bool:
    try:
        with urllib.request.urlopen(health_url(port), timeout=2) as resp:
            return resp.status == 200
    except Exception:
        return False


def server_args(target: Target, port: int, ctx: int, ngl: int) -> list[str]:
    return [
        find_llama_server(),
        "-m",
        str(target.gguf),
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--ctx-size",
        str(ctx),
        "-ngl",
        str(ngl),
        "--alias",
        target.alias,
        "--no-webui",
    ]


def serve(target: Target, port: int, ctx: int, ngl: int, daemon: bool) -> None:
    if not target.gguf.exists():
        raise SystemExit(
            f"模型文件不存在：{target.gguf}\n"
            f"先下载：{sys.argv[0]} download <preset>\n"
            f"或用 --file 指向已有的 gguf"
        )
    if running(port):
        log(f"端口 {port} 上已经有 llama-server 在服务，直接复用")
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        port_path(target.name).write_text(str(port))
        return

    args = server_args(target, port, ctx, ngl)
    if not daemon:
        log("前台启动，Ctrl-C 退出")
        subprocess.run(args, check=False)
        return

    STATE_DIR.mkdir(parents=True, exist_ok=True)
    popen_kwargs: dict[str, object] = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if sys.platform.startswith("win")
        else {"start_new_session": True}
    )
    with open(log_path(target.name), "ab") as log_file:
        proc = subprocess.Popen(
            args,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            **popen_kwargs,
        )
    pid_path(target.name).write_text(str(proc.pid))
    port_path(target.name).write_text(str(port))
    log(f"启动 llama-server pid={proc.pid} port={port} ctx={ctx}，日志 {log_path(target.name)}")
    if not wait_healthy(port):
        tail = log_path(target.name).read_text(errors="ignore")[-1500:]
        raise SystemExit(
            f"llama-server 180 秒内没有就绪，查看 {log_path(target.name)}\n--- 末尾日志 ---\n{tail}"
        )
    log(f"就绪：http://127.0.0.1:{port}/v1  模型名 {target.alias}")


def process_alive(pid: int) -> bool:
    if sys.platform.startswith("win"):
        return True
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def stop(target: Target) -> None:
    pf = pid_path(target.name)
    if not pf.exists():
        log("没有 pid 记录，进程可能没在跑")
        return
    try:
        pid = int(pf.read_text().strip())
    except ValueError:
        pf.unlink(missing_ok=True)
        raise SystemExit("pid 文件损坏，已删除") from None
    if sys.platform.startswith("win"):
        os.kill(pid, signal.SIGTERM)
        time.sleep(1.0)
        pf.unlink(missing_ok=True)
        log(f"已发送终止信号 pid={pid}")
        return
    if not process_alive(pid):
        log(f"进程 {pid} 已经不在了，清理 pid 文件")
        pf.unlink(missing_ok=True)
        return
    os.kill(pid, signal.SIGTERM)
    for _ in range(60):
        if not process_alive(pid):
            pf.unlink(missing_ok=True)
            log(f"已停止 pid={pid}")
            return
        time.sleep(0.5)
    raise SystemExit(f"pid={pid} 在 30 秒内没有退出，请手动确认：ps -p {pid}")


def status(target: Target) -> None:
    gguf = target.gguf
    pf = pid_path(target.name)
    port = int(port_path(target.name).read_text()) if port_path(target.name).exists() else 0
    pid = pf.read_text().strip() if pf.exists() else "-"
    if gguf.exists():
        log(f"模型   {target.label}  {gguf}（{human(gguf.stat().st_size)}）")
    else:
        log(f"模型   {target.label}  未下载")
    log(f"进程   pid={pid}  port={port or '-'}")
    log(f"健康   {'可达' if port and running(port) else '不可达'}")


def register(target: Target, port: int, activate: bool) -> None:
    """Insert (or refresh) the provider entry and optionally make it active."""
    cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    root = cfg.setdefault("providers", {})
    providers = root.setdefault("providers", {})
    name = target.name
    providers[name] = {
        "provider_type": "openai_compatible",
        "api_key": "",
        "base_url": f"http://127.0.0.1:{port}/v1",
        "default_model": target.alias,
        "models": [target.alias],
        "model_labels": {target.alias: target.label},
        "is_local": True,
        "enabled": True,
    }
    root["first_run"] = False
    if activate:
        root["active_provider"] = name
        root["active_model"] = target.alias

    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = CONFIG_PATH.with_name(f"config.json.bak-localgguf-{stamp}")
    shutil.copy2(CONFIG_PATH, backup)
    tmp = CONFIG_PATH.with_name("config.json.tmp")
    tmp.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CONFIG_PATH)
    log(f"已写入 provider {name}（端口 {port}），配置备份 {backup.name}")
    if activate:
        log(f"已切换默认提供方：{name} / {target.alias}")


def preset_or_die(key: str) -> Preset:
    preset = PRESETS.get(key)
    if preset is None:
        known = ", ".join(PRESETS)
        raise SystemExit(f"未知模型 {key!r}，可选：{known}")
    return preset


def cmd_list(_: argparse.Namespace) -> None:
    log(f"{'key':14s} {'大小':>7s}  {'仓库':42s} 说明")
    for preset in PRESETS.values():
        mark = "*" if preset.key == DEFAULT_PRESET else " "
        log(f"{mark}{preset.key:13s} {preset.size_gb:6.2f}G  {preset.repo:42s} {preset.note}")


def add_model_arg(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "model",
        nargs="?",
        default=None,
        help=f"预设 key，默认 {DEFAULT_PRESET}；用 --file 时忽略",
    )
    p.add_argument("--file", help="直接指定本地 gguf 路径，跳过预设与下载")
    p.add_argument("--alias", help="模型名，--file 时默认取文件名")


def target_from_args(args: argparse.Namespace) -> Target:
    file_arg = getattr(args, "file", None)
    if file_arg:
        path = Path(file_arg).expanduser()
        if not path.exists():
            raise SystemExit(f"找不到文件：{path}")
        return target_from_file(path, alias=getattr(args, "alias", None))
    return target_from_preset(preset_or_die(args.model or DEFAULT_PRESET))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="local_gguf",
        description="从 ModelScope 下载 GGUF，用 llama-server 本地推理，并注册给 OpenLaoKe。可选功能。",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="列出内置模型档位")

    p_down = sub.add_parser("download", help="下载（支持断点续传）")
    add_model_arg(p_down)
    p_down.add_argument("--force", action="store_true", help="已存在也重下")

    p_serve = sub.add_parser("serve", help="启动 llama-server，可用 --file 指定任意 gguf")
    add_model_arg(p_serve)
    p_serve.add_argument("--port", type=int, default=8088)
    p_serve.add_argument("--ctx", type=int, default=65536, help="上下文长度，默认 65536")
    p_serve.add_argument("--ngl", type=int, default=99, help="Metal/GPU 层数，-1 表示全部")
    p_serve.add_argument("--daemon", action="store_true", help="后台运行")
    p_serve.add_argument("--register", action="store_true", help="启动后写入 openlaoke 配置")
    p_serve.add_argument("--activate", action="store_true", help="同时设为默认 provider")

    p_stop = sub.add_parser("stop", help="停止后台 llama-server")
    add_model_arg(p_stop)
    p_status = sub.add_parser("status", help="查看模型与进程状态")
    add_model_arg(p_status)

    p_reg = sub.add_parser("register", help="只写配置，不启动服务")
    add_model_arg(p_reg)
    p_reg.add_argument("--port", type=int, default=8088)
    p_reg.add_argument("--activate", action="store_true")

    p_up = sub.add_parser("up", help="下载 + 后台启动 + 注册（一条龙）")
    add_model_arg(p_up)
    p_up.add_argument("--port", type=int, default=8088)
    p_up.add_argument("--ctx", type=int, default=65536)
    p_up.add_argument("--ngl", type=int, default=99)
    p_up.add_argument("--activate", action="store_true", help="同时设为默认 provider")

    args = parser.parse_args(argv)

    if args.command == "list":
        return cmd_list(args) or 0
    if args.command == "download":
        preset = preset_or_die(args.model or DEFAULT_PRESET)
        download(preset, force=getattr(args, "force", False))
        return 0

    target = target_from_args(args)
    if args.command == "serve":
        serve(target, args.port, args.ctx, args.ngl, args.daemon)
        if getattr(args, "register", False):
            register(target, args.port, getattr(args, "activate", False))
        return 0
    if args.command == "stop":
        stop(target)
        return 0
    if args.command == "status":
        status(target)
        return 0
    if args.command == "register":
        register(target, args.port, args.activate)
        return 0
    if args.command == "up":
        preset = preset_or_die(args.model or DEFAULT_PRESET)
        download(preset)
        target = target_from_preset(preset)
        serve(target, args.port, args.ctx, args.ngl, daemon=True)
        register(target, args.port, args.activate)
        return 0
    parser.error(f"unknown command {args.command}")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
