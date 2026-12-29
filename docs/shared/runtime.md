# 运行与维护

- **Backend** `data_service/__main__.py` · `data_service/workbench.py` · `data_service/paths.py` · `data_service/network.py`
- **Frontend** `ui/src/main.ts`
- **Verify** `tests/test_data_service.py` · `tests/test_simulator.py`
- **Shared** [transport](transport.md)

## 生命周期

正式 Workbench 提供 Scan、Monitor 和 Review，浏览器共享当前模式。Longbridge 与 Schwab 后台任务及缓存持续运行，Review 与实时 workspace 归属独立。Scan Mock 仅开放 Scan，独立模拟器和有界 `--symbols` 会话提供只读行情。

正式服务默认 Monitor。每次启动读取实际存在 workspace.json 的最新交易日目录，显式 `--workspace` 则固定文件。`--runtime` 覆盖整个运行目录，同一目录只允许一个实例。首次可复制原有 workspace 和偏好或生成首份 Scan。关闭网页不停止后台。

- 后台持续运行行情、独立账户、提醒和每日数据准备。切模式不重建订阅。首份截面可用前允许打开页面。读取、选图和切页不触发上游下载。
- 工作区变更见[名单](../domains/watchlist.md#持久化与重读)，外部分析读取[本地快照](../domains/data-access.md#运行快照)。模式、来源和历史窗口的版本检查见[传输](transport.md)。
- 运行依赖由根目录 requirements.txt 管理，pyproject.toml 只放 pytest 设置。正式服务和模拟器从源码使用同一 .venv。UI 随库提供，无需 CDN。

- [盘后研究](../domains/research.md) 由本机会话主动执行，独立写入 RuntimePaths.research_dir。启动、切模式、选图和 Refresh 不发起研究。已发布结果随 Scan 名单刷新可见。

## 隔离运行

| 启动方式 | 命令 | 数据 |
| --- | --- | --- |
| Monitor（默认） | `.venv/bin/python -m data_service serve` | Longbridge 双图、Schwab 持仓与交易 |
| Scan | `.venv/bin/python -m data_service serve --mode scan` | 后台准备全市场日线和最新完成日特征 |
| Review | `.venv/bin/python -m data_service serve --mode review` | 历史成交、Focus、与 Scan 共用的 Massive 日线及 Alpaca 日内历史。见 [Review](../domains/review.md) |
| Scan Mock | `.venv/bin/python -m data_service serve --mode scan --runtime runtime/scan-mock --mock-scan` | 独立合成日 K 和测试名单，MOCK 标记 |
| Monitor 模拟器 | `./simulator/start.command --speed 30` | 临时库/名单，SIM 标记 |

需要临时合成 Scan 数据时，先生成 Mock：

```bash
.venv/bin/python scripts/build_scan_mock.py
```

模拟器见[启动与限制](../../simulator/README.md)。

## macOS 登录自启动

用一份用户级 LaunchAgent 托管 `torque`。登录 macOS 后启动，使用当前用户的钥匙串、仓库内的 Python 环境和默认端口 8888。进程退出后，`KeepAlive` 让 macOS 自动拉起。 [Apple launchd 指南](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)

首次安装前，在原来运行 Torque 的终端按 Ctrl+C，等 8888 释放，再粘贴下方命令。安装以仓库路径 `/Users/cyno/torque` 为准。

```sh
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
cat > "$HOME/Library/LaunchAgents/torque.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>torque</string>
    <key>ProgramArguments</key>
    <array>
        <string>/Users/cyno/torque/.venv/bin/python</string>
        <string>-m</string>
        <string>data_service</string>
        <string>serve</string>
    </array>
    <key>WorkingDirectory</key>
    <string>/Users/cyno/torque</string>
    <key>KeepAlive</key>
    <true/>
    <key>StandardOutPath</key>
    <string>/Users/cyno/Library/Logs/torque.log</string>
    <key>StandardErrorPath</key>
    <string>/Users/cyno/Library/Logs/torque.log</string>
</dict>
</plist>
PLIST
plutil -lint "$HOME/Library/LaunchAgents/torque.plist" &&
    launchctl enable "gui/$(id -u)/torque" &&
    launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/torque.plist"
```

| 操作 | 命令 |
| --- | --- |
| 状态 | `launchctl print "gui/$(id -u)/torque"` |
| 改完代码重启 | `launchctl kill SIGINT "gui/$(id -u)/torque"` |
| 临时停止 | `launchctl bootout "gui/$(id -u)/torque"` |
| 启动 | `launchctl bootstrap "gui/$(id -u)" "$HOME/Library/LaunchAgents/torque.plist"` |
| 禁用自启并停止 | `launchctl disable "gui/$(id -u)/torque"`，已加载时再执行临时停止 |
| 恢复自启 | `launchctl enable "gui/$(id -u)/torque"`，再执行启动 |

日常重启用 `SIGINT`，让 Torque 先清理连接和后台任务，再由 macOS 拉起。进程卡死时可用 `launchctl kill SIGKILL "gui/$(id -u)/torque"` 强制退出，macOS 也会拉起。需要前台调试时先临时停止，前台进程退出后再启动 LaunchAgent。 [launchctl 手册](https://man.freebsd.org/cgi/man.cgi?manpath=macOS+27.0&query=launchctl&sektion=1)

用 `curl -fsS http://127.0.0.1:8888/health` 确认网页服务已就绪。启动失败时查看 `tail -n 50 "$HOME/Library/Logs/torque.log"`。

## 配置与凭证

`config/scan.json` 管理基础筛选、排名、Massive 成熟时间和 Review 事件后覆盖天数。`config/intraday-state.json` 管理盘中规则。Tag 保存形态、原子条件和财报倒计时，Price、ADR20 与成交额门槛使用 Scan 配置。名单与偏好保存在 `runtime/`。

Longbridge与Massive共用本机`config/credentials.json`，按以下字段分组：

```json
{
  "longbridge": {"accounts": [
    {"id": "account_1", "app_key": "", "app_secret": "", "access_token": ""},
    {"id": "account_2", "app_key": "", "app_secret": "", "access_token": ""}
  ]},
  "massive": {"api_key": ""}
}
```

Longbridge账号按列表顺序使用，主报价使用首项；K线选号、月度统计及保存只在 [多账号文档](../domains/longbridge-accounts.md) 维护。运行中可[查看本地台账](../domains/longbridge-accounts.md#查看)。

实际文件不加入Git，权限600，仅后端按需读取；不复制到UI静态目录。`--credentials`覆盖文件路径。Schwab继续使用既有Keychain，不并入该文件。模拟器默认从最新dated workspace复制至临时目录，不读取凭证或改写真实名单。

## 网络与维护命令

公司与财报命令见[手动更新](../domains/additional-info.md#手动更新)。前端类型检查用 `npm run check --prefix ui`，需要全部前端测试时才用 `npm run test --prefix ui`。

Massive 和 Additional Info 共用 `MARKET_PROXY`，默认 `http://127.0.0.1:7899`，显式空值关闭。Massive 可使用 `MASSIVE_API_KEY`。Longbridge 默认官方 .cn，`--region global` 切换接入点。Schwab 代理与授权见[网关](../domains/schwab-gateway.md)。

停止持有同一 runtime 锁的服务后，按需运行 `.venv/bin/python -m data_service` 的子命令。只放行 `runtime/massive/splits.json` 进入 Git。

| 命令 | 使用范围 |
| --- | --- |
| `universe` | 名单范围 |
| `verify` | 离线校验 |
| `reconcile` | 限定 Focus 子集和时限的真实近期窗口初始化 |
| `massive` | 与正式启动和手动 Refresh 复用同一准备流程，不启动 Longbridge 或 Schwab |

有限 Monitor 命令返回 0 表示成功、2 表示缺失、1 表示启动失败。Scan 成功返回 0。显式 `--daily-db` 只读外部库并禁用内置 Massive 下载。

## Massive 操作

手动运行同一任务（不启动 Longbridge 或 Schwab）：

```bash
.venv/bin/python scripts/pull_symbol_directory.py
.venv/bin/python scripts/pull_massive.py
```

日常开机启动服务即可准备最新日；服务已运行但最新日还没准备好时，点击 **Refresh**。四阶段均按最新成熟交易日判断，完成的步骤跳过，失败后再次点击从未完成步骤继续。已有完整产物不会重复下载或生成；正在查看历史日时，点击后打开最新可用日。

Scan 和 Review 共用成熟时间。日期下拉列出已生成的 Scan 截面，准备失败时在日期与 Refresh 附近显示原因。见 [Massive 调度](../domains/massive.md#成熟日与调度)。

修改候选配置、[ETF 白名单](../domains/massive.md#人工-scan-etf-白名单)或证券目录后，需要主动重算。先停止 Python 后台服务（Ctrl+C），再用已有本地 SQLite 重算最新完成日：

```bash
.venv/bin/python -m data_service scan
```

此命令只重新生成候选与行情特征并分类，不下载Daily/split；财报Tag由正式服务加载财报缓存后应用。仅修改候选配置时，无需重新获取证券目录；需要更新目录时先运行 `scripts/pull_symbol_directory.py`。指定日重算可加日期：

```bash
.venv/bin/python -m data_service scan --date 2026-10-05
```

需要强制更新 split 并重算派生产物时，仍在服务停止后使用维护入口：

```bash
.venv/bin/python -m data_service massive --force
```

它重新获取目标交易日的两年 split 窗口、核对并按需构建 SQLite、重新生成最新日候选与特征。有效 raw Daily 保留；同日重算以人工状态为分类基础，不清空名单。完成后按原启动命令启动服务。普通 Refresh 会清理当日人工调整并重新分类，数据准备继续跳过 Ready 步骤。[Tag 定义](../domains/filters.md#维护规则)由后端启动加载。
