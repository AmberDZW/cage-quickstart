# Cage Quickstart 构建与验证记录

Quickstart v0.1.0 基于 [Claude-Cage v0.2.5](https://github.com/Lee-xeo/Claude-Cage/tree/v0.2.5/deploy/cloud) 构建 Linux amd64 容器包。构建和重装分别使用 WSL Ubuntu 24.04 中的独立工作目录、rootless Docker 29.9.1 和 systemd 用户单元。

## 安装结果

| 观察项 | 结果 |
| --- | --- |
| 官方 Windows 安装包中的原始 cloud-linux-amd64.tar | 同安装包提供的 SHA-256 一致。[原构建日志](evidence/upstream-original-error.log)显示停止不存在的 cage-audio.socket 与 cage-audio.service 时中断 |
| 构建适配 | 只在构建副本中对齐 audio-output、services 日志命名空间、浏览器模块及缓存位置。保留身份检查并追加新路径检查，未改上游后台、代理或联网判定 |
| 镜像 | [身份与软件源检查通过](evidence/image-check.log)，[镜像 ID](evidence/image-id) 与导入后容器一致。基础镜像未登录账号 |
| 预构建包 | Ubuntu 24.04 空目录执行 install --prepare-only，72 秒完成，不含传输、外层解包、用户设置及授权。最终版沿用同一容器包，重复执行保留同一容器 ID 和测试节点 |
| 引擎 | [rootless、systemd 和 cgroup v2](evidence/engine.txt)，[默认网络为 none、非特权、4 GiB、16,384 个进程上限](evidence/container.txt)。服务端入口回环监听、协议 1、运行时 container |
| 首次配置 | 使用随机测试密码和文档示例地址。官方服务成功创建临时账户、返回恢复密钥、保存静态首页、导入节点。模拟取消时未选定出口。测试没有使用主机凭据 |
| 失败时的行为 | 选择无法联网的测试出口后，实际容器启动，SSH、音频、浏览器、编辑器服务状态均为 active。Cage 报代理握手失败，network_open 为 false，工具返回未联网并提示核对节点。未放宽规则 |
| 联网构建包 | 独立解包与预检通过，内部 build-guest.sh 与成功构建的脚本逐字节一致。未再次完整下载所有组件 |
| Windows | 打包的 EXE 从已有工作台只读取得 11 项关键检查通过、1 个账号就绪。本机虚拟机配置写入被拒绝。未切换工作台或更换节点 |
| 自动化检查 | Windows 与 Ubuntu 均通过 [16 个运行时测试](evidence/tests-windows.txt)，Ruff 静态检查和格式检查通过 |

安装阶段调用原版 lifecycle.sh。网络通过、已有账号与重复配置的成功路径包含模拟测试。未在新容器中使用真实代理、真实 Claude 账号或 API Key 进行模型调用，未实测从另一台电脑经 SSH 发起的桌面连接。静态首页仅用于减少空闲页面负担，不能证明长期运行后一定不会再次出现浏览器高内存占用。

## 交付与复核

[Releases](https://github.com/AmberDZW/cage-quickstart/releases/tag/v0.1.0) 中每个安装包均有独立 SHA-256 文件。公开打包时更新了说明文件，清除了预构建包内层 tar 中的本地用户名、组名和时间戳，重新计算了归档摘要。内层 8 个文件的内容摘要及权限与实测版本一致。Windows 配套程序采用 Python 3.11.9 和 PyInstaller 6.22.3 打包，未加代码签名。

| 文件 | 字节数 |
| --- | ---: |
| cage-quickstart-0.2.5-amd64.tar | 1,452,533,760 |
| cage-quickstart-0.2.5-amd64-online.tar | 74,383,360 |
| CageQuickstart.exe | 8,205,012 |

维护者使用同一版官方源码的 deploy/cloud/lifecycle.sh、pack-kit.sh 和 Windows resources 目录。prepare_build.py 对照固定摘要取出构建上下文，交由官方 build-guest.sh 在私有引擎上构建。官方 pack-kit.sh 接受构建结果、Linux 后端、两份经摘要校验的 Docker 归档。build_release.py 的 --assets 指向 Windows resources，--upstream 指向完成上述准备的 v0.2.5 源码，--offline 指向 pack-kit.sh 输出目录。不带 --offline 时生成联网构建包。构建本身需要访问上游源站，安装包不包含主机账户、订阅链接、API 密钥或私人项目。

```bash
python3 -m unittest -b -v
ruff check .
ruff format --check .
```
