"""Cage Quickstart: a companion to the official desktop and rootless cloud runtime."""

import argparse
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from agent import Agent, Problem, configure, report, validate
from cloud import deploy, location, verify


def desktop_binary():
    candidates = []
    if os.name == "nt":
        candidates = [
            Path("D:/Cage/resources/cage.exe"),
            Path(os.environ["LOCALAPPDATA"]) / "Programs/Cage/resources/cage.exe",
        ]
    for path in candidates:
        if path.is_file():
            return str(path)
    path = shutil.which("cage")
    if not path:
        raise Problem("未找到官方 CLI。用 --desktop 指定 Cage 安装目录下的 CLI 路径。")
    return path


def server(directory):
    config, root = location(directory)
    binary = root / "bin/cage"
    if not all(
        p.is_file()
        for p in (config, root / "ready", config.parent / "container.json", binary)
    ):
        raise Problem("没有完成部署的官方容器。请先运行 install。")
    return Agent(str(binary), config)


# The key is typed in a guest tty. Neither the host command line nor the
# Quickstart config contains it. Do not fall back to a local Claude binary.
API_SESSION = r"""
set -eu
test -t 0 || { echo "需要交互式终端" >&2; exit 2; }
export PATH="$HOME/.local/bin:$PATH"
command -v claude >/dev/null || { echo "客机内未找到 Claude Code" >&2; exit 1; }
unset ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL
IFS= read -rs -p "Anthropic API Key > " ANTHROPIC_API_KEY
printf '\n'
test -n "$ANTHROPIC_API_KEY" || exit 2
export ANTHROPIC_API_KEY
exec claude
"""


def main(args=None):
    parser = argparse.ArgumentParser(description="官方 Cage 云端容器部署与首次配置")
    parser.add_argument(
        "action",
        choices=("verify", "check", "install", "configure", "status", "watch", "api"),
    )
    target = parser.add_mutually_exclusive_group()
    target.add_argument(
        "--profile", type=Path, help="服务器配置目录，默认 ~/.claude-cage"
    )
    target.add_argument(
        "--desktop",
        nargs="?",
        const="auto",
        metavar="CLI",
        help="使用官方工作台当前连接，或指定官方 CLI",
    )
    parser.add_argument("--proxy-file", type=Path, help="首次导入的个人代理文件")
    parser.add_argument(
        "--prepare-only", action="store_true", help="只安装，不创建账户"
    )
    opt = parser.parse_args(args)
    action = opt.action
    if opt.prepare_only and action != "install":
        parser.error("--prepare-only 仅适用于 install")
    if opt.proxy_file and (action not in ("install", "configure") or opt.prepare_only):
        parser.error("--proxy-file 仅适用于首次配置")
    if action == "verify":
        verify()
        print("官方云端部署包和部署脚本的 SHA-256 均匹配。")
        return 0
    if opt.desktop:
        if action not in ("status", "watch", "configure"):
            parser.error("服务器安装和 API 会话只在 Linux 云端主机执行。")
        agent = Agent(desktop_binary() if opt.desktop == "auto" else opt.desktop)
        agent.select_desktop(write=action == "configure")
    else:
        directory = (
            (opt.profile or Path.home() / ".claude-cage").expanduser().absolute()
        )
        if action in ("check", "install"):
            deploy(directory, check=action == "check")
            if action == "check" or opt.prepare_only:
                return 0
        agent = server(directory)
    if action in ("install", "configure"):
        configure(agent, opt.proxy_file)
    elif action == "api":
        if not sys.stdin.isatty() or not validate(agent.call("status"))[0]:
            raise Problem("需要交互终端、已解锁的账户和通过联网检查的容器。")
        env = os.environ.copy()
        for key in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_BASE_URL"):
            env.pop(key, None)
        env["CLAUDE_CAGE_CONFIG"] = str(agent.config)
        return subprocess.call(
            [
                agent.binary,
                "run",
                "--tty",
                "bash",
                "-c",
                API_SESSION,
            ],
            env=env,
        )
    elif action == "status":
        return 0 if report(agent) else 3
    else:
        while True:
            print(time.strftime("%Y-%m-%d %H:%M:%S"), flush=True)
            report(agent)
            time.sleep(35)
    return 0


def desktop_menu():
    print("Cage Quickstart  ·  使用官方 Cage 桌面工作台当前连接")
    print(
        "1  查看运行状态（默认，只读）\n2  配置已连接的 Linux 云端容器\n3  持续观察当前环境"
    )
    option = input("请选择 1 / 2 / 3，按回车查看状态 > ").strip()
    action = {"": "status", "1": "status", "2": "configure", "3": "watch"}.get(option)
    if not action:
        raise Problem("已取消。")
    return main([action, "--desktop"])


if __name__ == "__main__":
    if os.name == "nt":
        for stream in (sys.stdin, sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8")
    interactive = os.name == "nt" and len(sys.argv) == 1 and sys.stdin.isatty()
    try:
        result = desktop_menu() if interactive else main()
    except (KeyboardInterrupt, EOFError):
        sys.exit("操作中断。若已发起部署，请先检查服务器状态。")
    except (Problem, OSError, UnicodeError) as exc:
        print(str(exc), file=sys.stderr)
        result = 1
    if interactive:
        input("按回车退出 > ")
    sys.exit(result)
