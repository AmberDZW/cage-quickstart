# Cage Quickstart

Cage Quickstart 是 [Claude Cage](https://github.com/Lee-xeo/Claude-Cage) 的非官方配套工具。它在 Linux 服务器上准备持久化的 Debian 容器，帮助你导入代理、设置轻量首页和检查联网状态。项目、账号授权和日常操作沿用官方 Cage 工作台。

## 下载

首版 Quickstart v0.1.0 适配 Cage v0.2.5。请从 [GitHub Releases](https://github.com/AmberDZW/cage-quickstart/releases/tag/v0.1.0) 选择一个服务器包，按需下载 Windows 工具。GitHub 自动生成的源码压缩包不含容器和官方部署组件。

| 文件 | 用途 | 校验文件 |
| --- | --- | --- |
| [Linux 预构建包](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/cage-quickstart-0.2.5-amd64.tar) | 推荐。包含已准备好的镜像，约 1.45 GB | [SHA-256](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/cage-quickstart-0.2.5-amd64.tar.sha256) |
| [Linux 联网构建包](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/cage-quickstart-0.2.5-amd64-online.tar) | 约 74 MB，安装时从上游下载并构建 | [SHA-256](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/cage-quickstart-0.2.5-amd64-online.tar.sha256) |
| [Windows 配套程序](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/CageQuickstart.exe) | 约 8 MB，连接已安装的官方工作台。未签名 | [SHA-256](https://github.com/AmberDZW/cage-quickstart/releases/download/v0.1.0/CageQuickstart.exe.sha256) |

## 使用预构建包

官方镜像中的 Claude Code 托管设置默认使用 `bypassPermissions`。请只把明确允许读写的项目目录交给容器。配套工具本身不会挂载用户目录或自动共享项目。

在自己的 Linux x86_64 服务器上，用普通用户登录。主机需具备 Python 3.9 以上版本、systemd 用户服务、cgroup v2 的 cpu、memory、pids 委派、uidmap、iptables、iproute2、subuid/subgid 映射、FUSE 和 TUN。官方预检要求配置所在磁盘剩余空间超过 7 GiB，解包及镜像导入还需临时空间。首次使用请参考[官方云端条件](https://claude-cage.com/docs/cloud/)。

将包和同名校验文件放在同一目录。优先使用预构建包。

```bash
sha256sum -c cage-quickstart-0.2.5-amd64.tar.sha256
tar -xf cage-quickstart-0.2.5-amd64.tar
cd cage-quickstart
./start.sh
```

从空目录开始时，程序检查安装包和主机，调用官方部署脚本，在自己的用户目录里创建独立 Docker 引擎、容器和服务。初始资源沿用上游的 2 CPU 和 4 GiB。首次需要创建服务器上的 Cage 账户并私下保存一次性恢复密钥。随后输入自己的代理分享链接、HTTPS 订阅，或改用 `./start.sh install --proxy-file /path/to/nodes.yaml`。检查节点列表并选择自己的出口。订阅首次直连下载会单独确认。启动后，11 项关键联网检查和当前外网授权均通过才报告就绪。

在官方 Cage 桌面端打开「SSH 主机」，连接同一服务器和 Linux 用户，核对主机指纹。首次安装使用默认配置时，程序名保留 `cage`，配置路径留空。若使用 `--profile /absolute/path`，在工作台填写该目录下的 `config.json` 绝对路径，之后的每个命令也带上同一参数。项目在工作台内按需选择。

- 使用 Claude 订阅时，在「Claude 账号管理」添加账号并完成官方授权。
- 仅使用 Anthropic API 时，服务器交互终端执行 `./start.sh api`。程序要求已联网，从 Cage 客机终端隐藏输入密钥，仅向本次 Claude Code 会话传递。按官方客户端提示确认密钥。API 费用与订阅分开，详见[官方认证说明](https://code.claude.com/docs/en/authentication)。此入口不修改账号调度和 Desktop 授权。

## 已有官方工作台

已经完成官方云端部署时无需再安装。在 Windows 上打开 Cage 并连接目标容器，双击配套工具，选择查看、配置或持续观察。也可以直接运行下列命令。

```powershell
.\CageQuickstart.exe status --desktop
.\CageQuickstart.exe configure --desktop
.\CageQuickstart.exe watch --desktop
```

配置操作要求当前连接为 Linux 远端容器，并绑定该次连接标识。切换工作台后旧操作失效。本地虚拟机只支持查看。已有账号由官方服务解锁。已选出口、自定义首页和已暂停的现有线路均保留。未选节点时可导入文件，不能直接使用的中转节点请在官方工作台中配置。

## 维护

| 服务器命令 | 作用 |
| --- | --- |
| `./start.sh verify` | 仅校验包内文件 |
| `./start.sh check` | 检查主机条件和配置归属 |
| `./start.sh install --prepare-only` | 只安装云端服务和持久容器，不创建账户或设置代理 |
| `./start.sh configure` | 继续配置已安装的容器 |
| `./start.sh status` | 查看当前网络、关键检查及可用的资源观测 |
| `./start.sh watch` | 每 35 秒查看一次。按 Ctrl+C 结束观察 |

默认首页为 Bing 时，配置程序会改用静态页 https://example.com/ 。新标签会请求这个外部地址，用户可在官方浏览器中改回原首页。工具不删除现有标签、登录或项目，不会自动终止进程。浏览器仍由 Cage 管理和执行检查，真正的按需启动见[上游建议 #1722](https://github.com/Lee-xeo/Claude-Cage/issues/1722)。

服务由官方 systemd 用户单元管理。停止运行和更新前先保存任务。关闭 SSH 后是否继续运行取决于服务器的用户服务和 linger 设置。配置及用户数据保存在所选配置目录，请保留整个目录。不得将该目录、用户容器或登录后的快照作为分发镜像。

## 来源与维护范围

打包采用 [Cage v0.2.5 的云端工具](https://github.com/Lee-xeo/Claude-Cage/tree/v0.2.5/deploy/cloud)、原版 Linux 后端和独立 Mihomo。构建副本将清理脚本的音频、日志、浏览器模块和缓存路径与同一版本实际安装的组件对齐，并增加新路径上的身份文件检查。部署使用原版 lifecycle.sh，前端调用 [Agent v1](https://github.com/Lee-xeo/Claude-Cage/blob/v0.2.5/docs/guide/agent.md)，不另外开放管理端口。

第三方组件的许可和来源见包内 `licenses/`。联网构建包文件名含 `online`，安装时还需下载 Docker、Debian 和开发工具。预构建包可跳过这些大文件的在线构建步骤。授权和运行联网检查仍需要可用的出口。详见[构建与验证记录](https://github.com/AmberDZW/cage-quickstart/blob/v0.1.0/VALIDATION.md)。
