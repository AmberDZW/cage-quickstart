"""Install the original, checksum-pinned Cage cloud kit as the current user."""

import os
import platform
import re
import subprocess
import sys
import time
from hashlib import sha256
from pathlib import Path

BASE = Path(__file__).resolve().parent
VERSION = "0.2.5"
PAYLOAD = "cloud-linux-amd64.tar"
CHECKSUMS = {
    PAYLOAD: "1d1b5d42975f4e5a2508f6e763a089d00a98a1c609619d71b8f4bf1227905d67",
    "lifecycle.sh": "9f3db36d79d8c0ec158823affbff55fcdb04868da171ab27d63681d437a90895",
}
ERRORS = {
    61: "需要 Linux 普通用户。本包适用于 x86_64。",
    62: "检查 uidmap、subuid/subgid、iptables、ip、FUSE、TUN 和 cgroup v2。",
    63: "当前 SSH 用户的 systemd 用户服务不可用。",
    64: "配置文件需要无空格的绝对路径。",
    65: "目标目录或服务已有其他配置，未覆盖。请选空目录或使用原安装包。",
    66: "找不到服务器程序。",
    67: "已有部署正在进行，请等待，不要并发安装。",
    68: "配置目录所在磁盘需至少 7 GiB 可用空间。",
    69: "官方部署包或下载文件校验失败。",
    70: "私有 Docker 引擎未就绪，请检查用户服务日志及 cgroup。",
    71: "无法加载或校验官方镜像。",
    72: "持久容器准备失败，请检查 cloud-host/setup.log。",
    73: "控制服务启动失败，请检查用户服务日志。",
    74: "官方 Docker 组件下载失败。检查网络后在原目录重试。",
    75: "固定摘要的 Debian 镜像拉取失败。检查 cloud-host/build.log。",
    76: "客机组件构建失败。检查 cloud-host/build.log 和 cloud-host/build/。",
    77: "systemd 用户服务未委派 cpu、memory、pids。",
    78: "部署包与服务器架构不匹配。",
}


class Problem(Exception):
    pass


def verify(directory=BASE):
    checks = CHECKSUMS.copy()
    manifest = directory / (PAYLOAD + ".sha256")
    if manifest.is_file():
        value = manifest.read_text(encoding="ascii").strip()
        if not re.fullmatch("[a-f0-9]{64}", value):
            raise Problem("部署包摘要格式无效。")
        checks[PAYLOAD] = value
    for name, expected in checks.items():
        path = directory / name
        if not path.is_file() or path.is_symlink():
            raise Problem(f"缺少原版文件 {name}，请使用完整发布包。")
        digest = sha256()
        with path.open("rb") as fp:
            for block in iter(lambda: fp.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() != expected:
            raise Problem(f"{name} 的 SHA-256 校验失败，已停止。")
    return checks[PAYLOAD]


def location(directory):
    if sys.platform != "linux" or os.getuid() == 0 or platform.machine() != "x86_64":
        raise Problem(ERRORS[61])
    directory = directory.expanduser().absolute()
    if directory.is_symlink() or directory == Path("/") or ".." in directory.parts:
        raise Problem("请选择独立的普通目录。")
    config = directory / "config.json"
    root = directory / "cloud-host"
    owner = root / "owner"
    if config.is_symlink() or (directory / "container.json").is_symlink():
        raise Problem(ERRORS[65])
    if (
        directory.exists()
        and any(directory.iterdir())
        and (
            root.is_symlink()
            or not owner.is_file()
            or owner.is_symlink()
            or owner.read_text() != str(config)
        )
    ):
        raise Problem(ERRORS[65])
    return config, root


def deploy(directory, check=False):
    config, root = location(directory)
    checksum = verify()
    # Never let the caller's desktop profile, test overrides or Docker context leak in.
    env = {
        k: os.environ[k]
        for k in (
            "HOME",
            "USER",
            "LANG",
            "XDG_RUNTIME_DIR",
            "DBUS_SESSION_BUS_ADDRESS",
            "XDG_CONFIG_HOME",
        )
        if k in os.environ
    }
    env["PATH"] = "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"

    def run(action, payload=None):
        cmd = ["bash", str(BASE / "lifecycle.sh"), action, "cage", str(config)]
        if payload:
            cmd.append(checksum)
        result = subprocess.run(
            cmd,
            check=False,
            stdin=payload or subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            env=env,
        )
        if result.returncode:
            detail = ERRORS.get(result.returncode, "请检查 systemd 用户服务日志。")
            raise Problem(f"官方 {action} 返回 {result.returncode}。{detail}")
        return result.stdout.strip()

    state = run("probe")
    if state not in (b"missing", b"missing:amd64", b"managed"):
        raise Problem("非受管容器或架构不匹配，未安装。")
    existing = state == b"managed"
    print(
        f"Cage {VERSION} · Linux amd64 · 已校验官方部署包。"
        + ("检测到已有服务。" if existing else "服务器预检通过。"),
        flush=True,
    )
    if check:
        return
    if existing:
        run("start")
    else:
        print(f"正在配置独立的 rootless Docker 和持久容器。日志目录 {root}", flush=True)
        with (BASE / PAYLOAD).open("rb") as fp:
            run("install", fp)
    for _ in range(45):
        if (root / "ready").exists() and (directory / "control.json").exists():
            break
        time.sleep(1)
    else:
        raise Problem("等待控制服务超时。请检查用户服务后执行 status。")
    print(f"在官方 Cage 的 SSH 主机中使用此配置路径 {config}")
