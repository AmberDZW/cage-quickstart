"""Use the upstream Cage Agent v1 protocol without copying any client credentials."""

import json
import re
import subprocess
import sys
import warnings
from dataclasses import dataclass
from getpass import GetPassWarning, getpass
from pathlib import Path

from cloud import Problem

LIGHT_HOME = "https://example.com/"
CHECKS = frozenset(
    [
        "egress_policy",
        "proxy_transport",
        "dns_transport",
        "guest_settings",
        "browser_settings",
        "filesystem_boundary",
        "management_boundary",
        "fail_closed",
        "udp_policy",
        "ipv6_policy",
        "exit_consistency",
    ]
)


@dataclass
class Agent:
    binary: str
    config: Path = None
    connection: str = ""

    def call(self, name, payload=None, wait=0, desktop=False):
        args = [self.binary, "agent", "call", name]
        if self.config:
            args += ["--config", str(self.config)]
        if desktop:
            args += ["--scope", "desktop"]
        elif self.connection:
            args += ["--scope", "selected", "--connection", self.connection]
        if wait:
            args += ["--wait", f"{wait}s"]
        if payload is not None:
            args += ["--input", "-"]
        # Don't pass SSH session secrets, a local provider key or a proxy URL on argv.
        data = json.dumps(payload).encode() if payload is not None else b""
        try:
            result = subprocess.run(
                args, check=False, input=data, capture_output=True, timeout=wait + 60
            )
            reply = json.loads(result.stdout)
        except (subprocess.TimeoutExpired, ValueError) as exc:
            raise Problem(f"{name} 响应不完整。请先检查 status，勿重复提交。") from exc
        if reply.get("protocol") != 1:
            raise Problem("当前 Cage Agent 协议不兼容。")
        if result.returncode or reply.get("status") != "completed":
            error = reply.get("error") or {}
            code = error.get("code") or reply.get("status", "unknown")
            if not re.fullmatch("[a-z0-9_]+", str(code)):
                code = "unknown"
            raise Problem(
                f"{name} 未完成（{code}）。请在官方工作台查看详情，再运行 status。"
            )
        return reply.get("data") or {}

    def select_desktop(self, write):
        ctx = self.call("client.context", desktop=True)
        conn = ctx.get("connection", {})
        manifest = conn.get("manifest") or {}
        if conn.get("state") != "connected" or not ctx.get("connection_id"):
            raise Problem("请在 Cage 工作台连接目标 SSH 主机。")
        if write and (
            ctx.get("mode") != "remote"
            or manifest.get("runtime") != "container"
            or manifest.get("platform") != "linux"
            or ctx.get("candidate")
        ):
            raise Problem("只配置已连接的 Linux 云端容器。当前选择不符合条件，未写入。")
        self.connection = ctx["connection_id"]
        print(
            f"官方工作台 · {ctx.get('mode')} · {manifest.get('runtime')} · {manifest.get('version')}"
        )


def secret(prompt):
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise Problem("请在交互式终端输入，不能通过管道提供凭据。")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        try:
            return getpass(prompt)
        except GetPassWarning as exc:
            raise Problem("终端不能隐藏输入，已停止。") from exc


def unlock(agent):
    account = agent.call("account.status")
    if account.get("exists") is False:
        if not sys.stdout.isatty():
            raise Problem("请用交互式终端创建账户，恢复密钥只在终端显示一次。")
        name = input("创建此服务器的 Cage 工作台用户名 > ").strip()
        pw = secret("新密码 > ")
        if not name or not pw or pw != secret("重复密码 > "):
            raise Problem("用户名或密码为空，或两次密码不一致。")
        result = agent.call(
            "account.create", {"username": name, "password": pw, "confirm_password": pw}
        )
        if not result.get("recovery_key"):
            raise Problem("未收到恢复密钥，请在官方账户设置中核对。")
        print("请私下保管恢复密钥，仅此一次显示。", result["recovery_key"])
        input("已保存后按回车继续 > ")
    elif account.get("unlocked") is False:
        agent.call("account.unlock", {"password": secret("服务器 Cage 密码 > ")})
    if not agent.call("account.status").get("unlocked"):
        raise Problem("尚未解锁服务器上的 Cage 账户。")


def configure_proxy(agent, proxy_file=None):
    proxy = agent.call("proxy.status")
    if proxy.get("selected"):
        print("保留已选出口和代理链。")
        return
    if not proxy.get("sources"):
        config = {"name": "Quickstart"}
        if proxy_file:
            if not proxy_file.is_file() or proxy_file.stat().st_size > 10 * 1024 * 1024:
                raise Problem("请提供不超过 10 MiB 的节点配置文件。")
            config["content"] = proxy_file.read_text(encoding="utf-8-sig")
        else:
            entry = secret("个人节点分享链接或 HTTPS 订阅（隐藏输入） > ").strip()
            if not entry:
                raise Problem("未提供代理。也可用 --proxy-file 指定 YAML 配置。")
            if entry.startswith("https://"):
                answer = input("首次订阅需要服务器直接下载该链接。允许本次下载？[y/N] ")
                if answer.lower() != "y":
                    raise Problem("未下载。可改用 --proxy-file 手动提供节点文件。")
                config.update(url=entry, host_download=True)
            else:
                config["content"] = entry
        agent.call("proxy.import", config, wait=120)
        proxy = agent.call("proxy.status")
    if proxy.get("selected"):
        raise Problem("出口在准备期间变更，请先在工作台核对。")
    nodes = [
        n
        for src in proxy.get("sources", [])
        for n in src.get("nodes", [])
        if n.get("id") and not n.get("blocked_reason") and not n.get("relay_required")
    ]
    if not nodes:
        raise Problem("没有可直接使用的节点。请在官方工作台配置代理链后继续。")
    for index, node in enumerate(nodes, 1):
        print(index, "".join(ch for ch in node["name"] if ch.isprintable())[:100])
    choice = input("选择出口编号，回车取消 > ").strip()
    if not choice.isdecimal() or len(choice) > 8 or not 1 <= int(choice) <= len(nodes):
        raise Problem("未选择出口，已保留导入结果。")
    node_id = nodes[int(choice) - 1]["id"]
    agent.call("proxy.select", {"node_id": node_id}, wait=120)
    if agent.call("proxy.status").get("selected") != node_id:
        raise Problem("所选出口未生效。")


def light_home(agent):
    home = agent.call("browser.preferences.get").get("browser_home_url")
    if home == LIGHT_HOME:
        return
    if home not in ("https://www.bing.com/", "https://www.bing.com"):
        print("保留自定义首页。")
        return
    agent.call("browser.preferences.set", {"browser_home_url": LIGHT_HOME})
    if agent.call("browser.preferences.get").get("browser_home_url") != LIGHT_HOME:
        raise Problem("轻量首页未保存。")
    print("已设置静态首页 https://example.com/ ，仅影响新标签页。")


def validate(status):
    safety = status.get("safety") or {}
    checks = (safety.get("report") or {}).get("checks") or []
    passed = {
        c["id"] for c in checks if c.get("critical") and c.get("state") == "passed"
    }
    failed = {
        c["id"] for c in checks if c.get("critical") and c.get("state") != "passed"
    }
    missing = (CHECKS - passed) | failed
    ready = (
        status.get("ready")
        and status.get("vm_running")
        and status.get("network_open")
        and not status.get("network_paused")
        and not status.get("account_locked")
        and not missing
    )
    return bool(ready), sorted(missing)


def report(agent):
    account = agent.call("account.status")
    if account.get("exists") is False:
        print("已连接官方服务。尚未创建 Cage 账户，请运行 configure 完成首次设置。")
        return False
    if account.get("unlocked") is False:
        print("Cage 账户已锁定，请在官方工作台解锁。")
        return False
    status = agent.call("status")
    ok, missing = validate(status)
    print(
        "环境",
        "就绪" if status.get("ready") else "未就绪",
        "｜外网",
        "暂停"
        if status.get("network_paused")
        else ("已开放" if status.get("network_open") else "未开放"),
    )
    if status.get("account_locked"):
        print("请先解锁 Cage。")
        return False
    if not ok and status.get("network_error"):
        reason = status["network_error"]
        if "代理" in reason or "出口" in reason:
            print("代理或出口检查未通过。请在「网络与代理」核对节点后重新检测。")
        elif "浏览器" in reason:
            print("浏览器检查失败。请核对空闲页面和客机内存。")
    print(
        "未通过或未取得的关键项：" + ", ".join(missing)
        if missing
        else "联网关键检查全部通过。"
    )
    if status.get("vm_running"):
        resources = agent.call("resources.get")
        obs = resources.get("observation") or {}
        if resources.get("runtime") == "container":
            limit = resources.get("configured_memory_bytes") or resources.get(
                "recommended_memory_bytes"
            )
            if limit:
                print(
                    f"容器内存上限 {limit / 2**30:g} GiB。官方容器接口不返回可用内存。"
                )
        guest = obs.get("guest") or {}
        if guest.get("available_bytes") is not None:
            print(f"客机可用内存 {guest['available_bytes'] / 2**20:.0f} MiB")
        if obs.get("pressure"):
            print("客机内存紧张。请保存网页工作，关闭空闲标签，再观察浏览器检查。")
        if obs.get("host_pressure"):
            print("宿主机出现内存压力。")
    if ok:
        accounts = agent.call("claude-accounts.get").get("accounts") or []
        count = sum(a.get("status") == "ready" for a in accounts)
        print(f"已就绪的 Claude Code 账号 {count} 个。此结果不验证 API Key。")
    return ok


def configure(agent, proxy_file=None):
    unlock(agent)
    status = agent.call("status")
    init = agent.call("initialization.status")
    if (status.get("job") or {}).get("running"):
        raise Problem("已有任务正在执行，未重复提交。")
    # An unconfigured cloud container is paused before the first proxy selection.
    if status.get("network_paused") and (
        status.get("vm_running") or agent.call("proxy.status").get("selected")
    ):
        raise Problem("保留已有的暂停状态。需要恢复时请先在官方工作台操作。")
    if status.get("vm_running") and not status.get("ready"):
        raise Problem("已有运行中的环境尚未就绪，请先核对官方工作台。")
    if init.get("desktop_active"):
        raise Problem("桌面端正在引导安装，请先在该窗口结束引导，避免并发操作。")
    light_home(agent)
    if not status.get("vm_running"):
        configure_proxy(agent, proxy_file)
        print("正在通过 Cage 启动环境并执行官方联网检查。", flush=True)
        try:
            agent.call("environment.start", wait=1800)
        except Problem:
            report(agent)
            raise
        status = agent.call("status")
    if not validate(status)[0]:
        report(agent)
        raise Problem(
            "未获完整联网授权。请在工作台查看检查清单，未自动重试或放宽规则。"
        )
    if init.get("required"):
        agent.call("initialization.set", {"action": "complete"})
    if not report(agent):
        raise Problem("状态已改变，请重新核实。")
    print(
        "在官方工作台「Claude 账号管理」中完成授权；仅用 API 时可在服务器执行 api 命令。"
    )
