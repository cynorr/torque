# Torque

个人美股工作台。Scan 用 Massive 日线筛选，Monitor 用 Longbridge 看盘并整合 Schwab 持仓与交易，Review 用 Massive 历史双图查看成交和历史 Focus。三种模式共用单进程 Python、SQLite 和同源 WebSocket，后台任务持续运行。

[Schwab 账户与交易](docs/schwab.md) · [开发准则](docs/development-principles.md) · [List 需求与设计](docs/list-design.md) · [List UI](docs/ui.md#list-ui) · [List 交互](docs/list-interactions.md) · [Alert 需求](docs/alert.md) · [Chart UI](docs/chart-ui.md) · [Schwab 账户数据](docs/schwab.md) · [Schwab 持仓 UI](docs/schwab.md) · [Logo / Icon](docs/ui.md#logo--icon) · [运行逻辑](docs/behavior.md) · [开发维护](docs/development.md) · [UI 总入口](docs/ui.md) · [验证记录](docs/validation.md) · **[Longbridge 数据要求](docs/longbridge-data.md)** · [Longbridge 多账号与访问台账](docs/longbridge-accounts.md) · **[Massive 数据要求](docs/massive-data.md)** · [共用数据契约](docs/upstream-daily-data.md)

Scan 可原位画价格线，触发资格由当前 Focus 决定。Alert 的完整需求见 [Alert](docs/alert.md)，模块维护入口为 [data_service/alerts/AGENTS.md](data_service/alerts/AGENTS.md)。

Intraday State（盘中状态）提供 Focus、活动 Entry 与真实余仓的 Regular 状态、量比、自动声音和 In Play自动聚集；独立需求见 [intraday-state.md](docs/intraday-state.md)，模块入口见 [AGENTS.md](data_service/intraday_state/AGENTS.md)。参数在 [config/intraday-state.json](config/intraday-state.json)，修改后重启后台。

`workbench.py` 组合 Scan、Monitor 和 Review。`market.py` 维护实时行情，`schwab.py` 维护原生账户、历史与交易流程。详见 [开发维护](docs/development.md#文件与依赖)。

## 启动

首次安装需 Python 3.12+。在仓库根目录创建环境并安装运行与测试依赖：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

| 启动方式 | 命令 | 数据 |
| --- | --- | --- |
| Monitor（默认） | `.venv/bin/python -m data_service serve` | Longbridge双图、Schwab持仓与交易；runtime/longbridge/bars.sqlite3 |
| Scan | `.venv/bin/python -m data_service serve --mode scan` | 后台准备全市场 runtime/massive/daily.sqlite3 和最新完成日特征 |
| Review | `.venv/bin/python -m data_service serve --mode review` | 历史成交、Focus、与 Scan 共用的日线及独立盘中历史。见 [Review](docs/review.md) |
| Scan Mock | `.venv/bin/python -m data_service serve --mode scan --runtime runtime/scan-mock --mock-scan` | 独立合成日 K 和测试名单，MOCK 标记 |
| Monitor 模拟器 | `./simulator/start.command --speed 30` | 临时库/名单，SIM 标记 |

正式服务与 Scan Mock 默认使用 [127.0.0.1:8888](http://127.0.0.1:8888/)。模拟器使用 [127.0.0.1:18765](http://127.0.0.1:18765/)。命令同时启动后端和网页，`--port` 可覆盖默认端口。前台运行用 Ctrl+C 停止，关闭网页后后台继续运行。同一 runtime 只允许一个实例。Safari 网页 App 的名称与图标见 [Logo / Icon](docs/ui.md#品牌与平台实现)。

需要临时合成 Scan 数据时，先生成 Mock：

```bash
.venv/bin/python scripts/build_scan_mock.py
```

Mock 生成器要求目标目录没有现成 daily.sqlite3；重复试验用 `--output runtime/scan-mock-2`。包含48只合成证券、两天截面和短历史样本，名单独立于正式runtime。Scan Mock始终离线且仅开放Scan。完整离线实时模拟使用独立模拟器。

正式服务启动及出现新的成熟交易日时，后台先准备 Scan，再补 Review 行情缺口。Review 按页保存进度，可在重启后续传。手动 Refresh 复用同一入口。切页、选图和 GET 仅读取数据。见 [Massive 数据要求](docs/massive-data.md)。

手动运行同一任务（不启动 Longbridge 或 Schwab）：

```bash
.venv/bin/python scripts/pull_symbol_directory.py
.venv/bin/python scripts/pull_massive.py
```

Nasdaq Trader 目录更新独立于 Massive，仅保存官方 ETF 标记用于筛查。扫描先排除 ETF、未确认类别与不足 50 根有效日 K 的证券，再做 MDV20≥15M、ADR20≥4%、完成日Close>5基础过滤和RFL排名。可编辑条件集中于 [config/scan.json](config/scan.json)，数据要求统一见 [Massive 数据要求](docs/massive-data.md)。普通新日直接追加 SQLite；旧文件或 split 变化则删除 SQLite 后全量重建。配置和目录变更由命令行重算应用，不做自动版本跟踪。

服务未运行时也可用 `.venv/bin/python -m data_service massive`，与启动、页面 Refresh 共用准备流程。任务 Ready 返回0，阶段失败返回2。手动命令与服务共用 runtime 单实例锁。显式 `--daily-db` 只读消费外部库，不启用内置 Massive 下载。日常刷新与维护重算的操作见下方 [Massive 操作](#massive-操作)。

默认代理为 `http://127.0.0.1:7899`，Massive 与 Additional Info 共用；`MARKET_PROXY` 覆盖地址，显式空值关闭代理。Massive凭证来自`MASSIVE_API_KEY`或本机`config/credentials.json`的massive.api_key，不输出到日志。Longbridge SDK 的接入不由此配置改变。

行情按模式存于 `runtime/massive/`、`runtime/longbridge/` 和 `runtime/review/`，人工名单和偏好保留原有路径。Massive 原始 Daily 累积保存，`splits.json` 是唯一允许入 Git 的运行数据。来源与存储规则见 [共用 Bar 契约](docs/upstream-daily-data.md)。

Scan 正常时仅显示日期下拉，不重复显示 Ready 日期和完成时间；处理中、失败或目标日未完成时显示阶段及目标日期。自动准备完成不切换页面、不抢走历史日期；手动 Refresh 补齐并打开最新可用日，已完成则直接打开。新日第一次生成只继承 Focus 和有效 Hidden，自动 Excluded 从当天候选重建。首份截面准备中可以先打开页面。

默认跟随 `runtime/days/YYYY-MM-DD/workspace.json` 最新日期。新环境可复制既有workspace/preferences，或先生成首份Scan。`--workspace` 固定文件，`--runtime` 修改整个运行目录；原生文件事件自动重读名单与跟随新日期。

Longbridge读取`config/credentials.json`的longbridge分组，不输出凭证。默认官方.cn，`--region global`切换接入点。完整行情只请求/订阅当前Focus及Holdings；Scan/Monitor均覆盖完整三名单Quote，其余成员只订阅Quote，切模式复用主账号报价连接；K线查询和SDK candle按账号归属复用独立context。SDK开启Overnight，价格标签统一显示最后收到的最新报价并按来源着色；无新报价保留最后值，不写行情库。历史库不决定订阅范围。

### macOS 登录自启动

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

Longbridge账号按列表顺序使用，主报价使用首项；K线选号、月度统计及保存只在 [多账号文档](docs/longbridge-accounts.md) 维护。运行中查看本地台账：

```bash
.venv/bin/python -m data_service longbridge-usage
```

实际文件不加入Git，权限600，仅后端按需读取；不复制到UI静态目录。`--credentials`覆盖文件路径。Schwab继续使用既有Keychain，不并入该文件。模拟器默认从最新dated workspace复制至临时目录，不读取凭证或改写真实名单。

## Additional Info

公司名、行业大类/小类、市值与财报日期独立后台刷新，允许缺失，不等待或影响 Ready。数据源、Python 名称处理、保存和调度的唯一规范见 [Additional Info](docs/additional-info.md)，模块维护入口为 [additional_info/AGENTS.md](data_service/additional_info/AGENTS.md)。

运行中可用 `POST /v1/additional-info`，JSON 为 `{"action":"refresh"}`；立即返回，不等待下载。`GET /v1/additional-info` 查看独立状态，加 `?symbol=AAPL.US` 只读当前信息。服务停止后可独立运行：

```bash
.venv/bin/python scripts/pull_additional_info.py --runtime runtime
```

`--companies-only` 只更新公司整表；财报验证可用成对的 `--earnings-start` / `--earnings-end` 限定日期。命令共用 runtime 锁，无需券商或 Massive 凭证。

## Massive 操作

日常开机启动服务即可准备最新日；服务已运行但最新日还没准备好时，点击 **Refresh**。四阶段均按最新成熟交易日判断，完成的步骤跳过，失败后再次点击从未完成步骤继续。已有完整产物不会重复下载或生成；正在查看历史日时，点击后打开最新可用日。

Scan 和 Review 共用成熟时间。日期下拉列出已生成的 Scan 截面，准备失败时在日期与 Refresh 附近显示原因。见 [Massive 调度](docs/massive-data.md#成熟日与调度)。

修改候选配置或证券目录后，需要主动重算。先停止 Python 后台服务（Ctrl+C），再用已有本地 SQLite 重算最新完成日：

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

它重新获取目标交易日的两年 split 窗口、核对并按需构建 SQLite、重新生成最新日候选与特征。有效 raw Daily 保留；同日重算以人工状态为分类基础，不清空名单。完成后按原启动命令启动服务。普通 Refresh 会清理当日人工调整并重新分类，数据准备继续跳过 Ready 步骤；Tag 在页面保存时已经本地重新分类，无需上述命令。

## 使用

Alert 声音由 Python 后台直接播放，使用 macOS 自带音频命令，无需安装独立应用或授权系统通知。继续使用上面的 `data_service serve` 命令启动；后台保持运行即可，Safari/Chrome 关闭或在后台不影响检测和声音。symbol未读提醒仅在所属Regular内持久化，收盘失效；选图或图表更新即已读，恢复时不重播声音。声音与运行要求见 [Alert 后台声音](docs/alert.md#后台声音与运行)。

- 图表按住 **Command + Option** 左键创建，价格取鼠标水平线；点击横线选中后 **Backspace** 删除，上下拖动改价并重新激活。
- Regular到达/穿越后价格线立即变灰，拖动重新激活；Symbol 未读波浪在任意方式选图或图表更新时清除，两者独立。Focus/Holdings未读导航保留Tag筛选。当前symbol可用 M 暂停当天的自动报警，手动线照常工作。快捷键见[List交互](docs/list-interactions.md#未读-alert-导航)。Scan Discover/Excluded 创建先按当前 Tag 规则加入 Focus。

- 列表面板内切换 Scan、Monitor 和 Review，后台行情、账户和数据准备持续运行。
- Scan：Discover/Focus/Excluded与日期、Refresh同排，36项形态/财报Filters、保存的Tags；RFL排序位于增长数据列头。按 [Massive 配置](docs/massive-data.md#独立配置与处理顺序) 初筛后，三组Top75 RFL排名取并集；Close严格大于$5。候选、当日人工Discover、Focus与有效Hidden均有完整特征及Growth使用的三种RFL数值，不为继承名单另行排名，详见 [计算范围](docs/massive-data.md#名单完整特征范围)。直接操作当前选中 symbol，快捷键与行为见 [List 交互](docs/list-interactions.md)。历史日期名单只读；Refresh 跳过已准备数据但重新分类名单。
- Focus跨日保留，入选仍需人工确认；Surf/Bounce只负责分组。机器Excluded仅显示当天候选的In 14 Days/Broken/Extended/Under-50结果，不保存机器成员身份。Focus仍接受每日自动淘汰，非候选淘汰后退出当前名单。手动Hidden保留七个自然日；到期仅当天候选重新分类。新入section放队首。当日Pin/Unpin支持多只与拖动，不改 section，显式 Refresh 或新完成日清空；操作反馈见 List 交互。
- 共用 Daily 日 K：所有图使用统一默认 bar spacing。Daily 按近期收盘锚点显示，纵向采用跨股票统一的固定百分比比例，横向独立缩放。右上角重置本图，R 重置全部可见图，按住 F 临时纵向适配当前可见价格。EMA10/20、SMA50、OHLC/Range、ADR20/MDV20、成交额随十字线切换，tooltip 保留股数。常规可见历史长度随间距与面板宽度变化。Scan 使用所选日的 closed 数据，Monitor 增加 SDK 活跃日 K。背景、显示与集中人工参数只在 [Chart UI / Daily setup scale](docs/chart-ui.md#daily-setup-scale) 维护。
- Monitor：5m/15m/30m/整点1h、SMA65、盘中首根 K 线标记与双图交易日联动。官方closed修正SDK candle，整点1h从30m生成。同日重启复用已确认历史，ADR随Quote计算，分钟量比逐股独立就绪。见 [Longbridge 数据要求](docs/longbridge-data.md) 和 [Chart UI](docs/chart-ui.md)。
- Review 按周浏览 Trades / Focus。Daily 和盘中图独立显示已下载历史。点击成交定位图表，Focus 在日图标出在列日期。见 [Review](docs/review.md)。
- Search 和 section 的 + 共用内联输入；Scan候选查询只读本地库，Monitor使用主账号Longbridge context的static_info，确认后才保存。Scan全局搜索新股加入当日Discover置顶，普通重启保留，显式 Refresh 或新交易日清理；需要跨日关注时使用现有移入Focus操作。快捷键和新增位置见 [List 交互](docs/list-interactions.md)。
- Monitor与Scan共享Focus分组、Tag/Filter、拖动、Shift+上下排序与折叠。Tag 按钮再次点击取消选择，空选择显示全部。行内图标展示规则计算的 Tag。Monitor显示Focus与独立Holdings，Scan显示三名单。
- Monitor的Holdings只使用Schwab原生账户，一个symbol一行，支持Days、Sold%、NEW、逐笔FIFO历史链、Entry/Stop和Sold Today；券商当前持仓盈亏不依赖历史推导。数据、刷新与UI唯一规范见 [Schwab账户与交易](docs/schwab.md)。
- ADR20 = 最近最多20根`(H-L)/L × 100`均值；MDV20 = 最近最多20根已完成记录的`turnover`中位数（窗口内缺金额则缺失），两模式同公式。
- 全局连接、Scan 准备、Schwab 账户及订单问题显示短胶囊。个股、周期与附加资料的局部问题用圆形感叹号。见 [Warning](docs/ui.md#warning) 与 [Chart status](docs/chart-ui.md#chart-status)。

## 命令与接口

```bash
.venv/bin/python -m data_service universe
.venv/bin/python -m data_service reconcile
.venv/bin/python -m data_service verify
.venv/bin/python -m pytest -q
npm run check --prefix ui
npm run build --prefix ui
npm run test --prefix ui
```

reconcile是有界真实近期窗口初始化，verify不联网。live验收需明确当前Focus子集与时限，见开发文档。有限Monitor命令：0检查通过、2存在缺失、1启动失败；scan成功为0。

| 接口 | 内容 |
| --- | --- |
| GET /health | 当前模式、Quote连接、待处理任务/错误 |
| GET /v1/scan | 当前名单、日期、偏好、模式及适用的实时报价状态 |
| POST /v1/mode | 按 `mode` 切换 `scan`、`monitor` 或 `review` |
| POST /v1/scan | 选择日期`{"date":"D"}`；补齐并打开最新可用日`{"generate":true}`；指定日重算只用 CLI |
| POST /v1/preferences | 同步保存完整Tag/显示偏好 |
| GET /v1/filter-catalog | 唯一36字段目录 |
| POST /v1/list | 查询、新增、删除、拖动、当日置顶/取消/置顶区调序；两模式共用三列表/主 section 移动 |
| GET /v1/chart?symbol=PAYS.US&timeframe=1h | 只读图表。`limit` 选择短窗，`timeframe=1d` 只读 Daily |
| GET /v1/universe、/v1/quotes、/v1/bars、/v1/readiness | Monitor诊断 |
| GET /v1/schwab | 原生账户、订单、持仓和历史派生；只读已成功快照 |
| WS /v1/stream | 唯一图表/名单更新通道 |

WS选择含`type=select`、symbol、timeframe、request_id、mode。模式/日期切换及重连发送完整快照；日 K未变时只发预览/状态。状态包含loading/basic/full、errors与refreshing。

UI构建产物和Lightweight Charts已随仓库提供，正常启动无需npm/CDN。模拟器详见 [simulator/README.md](simulator/README.md)。Alert 以独立需求文档为准；不增加下单、消息中间件或通用适配框架。

## Schwab 账户与交易

Monitor整合Schwab原生持仓、订单、历史与交易区。双图可拖动订单参考价和真实止损，由Send明确提交；后台账户和行情不随Scan切换停止。字段、策略、认证和交易写入边界只在 [Schwab账户与交易](docs/schwab.md) 维护。

凭证沿用原 macOS Keychain。失效时从 Monitor 的 Holdings 点击 **Re-authorize**，首次设置参见 [Schwab 重新授权](docs/schwab.md#重新授权)。[后端网关设计](docs/schwab-backend.md) 维护认证、内存、恢复、协议和风控。网关与集成定向测试分别在 `tests/test_schwab_backend.py` 和 `tests/test_schwab.py`。Mock、模拟器和 --symbols 不开放真实交易。
