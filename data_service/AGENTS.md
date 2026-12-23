# 数据模块维护入口

先读项目根入口与 [开发准则](../docs/development-principles.md)；Longbridge行情需求只在 [docs/longbridge-data.md](../docs/longbridge-data.md) 维护，多账号与访问台账只在 [docs/longbridge-accounts.md](../docs/longbridge-accounts.md) 维护；List需求以 [docs/list-design.md](../docs/list-design.md) 为准，交互见 [docs/list-interactions.md](../docs/list-interactions.md)，Massive特征范围以 [docs/massive-data.md](../docs/massive-data.md#名单完整特征范围) 为准，Holdings数据需求只在 [docs/schwab.md](../docs/schwab.md) 维护。Alert 需求见 [docs/alert.md](../docs/alert.md)，模块维护另读 [alerts/AGENTS.md](alerts/AGENTS.md)。

[运行快照](../docs/development.md#运行快照)由 Workbench 管理。`snapshots.py` 只从已有内存视图取数并单向写出。指标缺失不加载历史、不构建缓存或重算整段序列。字段与读取方式只在[本地数据索引](../docs/runtime-data.md)维护。

Additional Info 的唯一需求见 [docs/additional-info.md](../docs/additional-info.md)，维护模块前另读 [additional_info/AGENTS.md](additional_info/AGENTS.md)。

复盘需求见 [Review](../docs/review.md)。`massive/history.py` 持有 Scan 和 Review 共用的已发布日线版本和图表缓存。`review.py` 管盘中分页续传与覆盖、成交标记、Focus 日期投影及盘中版本。Workbench 在页间安排 Massive 请求，Review 日线和盘中图独立推送，故障归属各自的模式与图表。

- 本地图表预读复用 `GET /v1/chart`。`chart_window.py` 在完整指标序列上选窗，`history_id` 标识行情上下文，`http_api.py` 用 `run_id` 校验当前选择的缓存版本并唤醒发送。传输契约见 [开发维护](../docs/development.md#传输)。

- `longbridge/`仅含官方SDK入口、多账号访问台账、实时订阅与历史获取/检查；`market.py`组合行情、名单及盘中状态；`massive/pipeline.py`管理Massive准备任务。共享Bar、持久化和OHLC诊断集中在`storage.py`，图表序列与指标缓存集中在`chart_cache.py`，来源包不作为共用工具入口。
- 列表快照发布全局 Quote 健康和逐股报价故障。历史状态只由图表和诊断入口计算，名单刷新不逐股读取历史诊断。Schwab 账户告警读取状态投影，交易网关不参与界面告警。

- 显式 Refresh 与跨日首次分类共用人工状态清理，不重复准备 Ready 数据；清理后 Focus 接受自动淘汰。普通重分类与用户 Refresh 分开，详细边界见 List 设计。
- Workbench 根据[清仓回归 Focus](../docs/list-design.md#清仓回归-focus)更新成员和显示屏蔽，基于 Schwab 账户投影分配盘中监控角色，规则见 [Intraday State](../docs/intraday-state.md)。
- 网页重新授权由 `http_api.py` 接入，`TokenManager` 管理会话和凭证，沿用后台恢复任务。见 [Schwab 后端认证](../docs/schwab-backend.md#44-手动重新授权)。
- Schwab Runtime 按订单去重完全成交及提示音。SchwabService 跟踪本机交易回执，http_api.py 仅向在线连接发送交易状态。见 [Trade Feedback](../docs/schwab.md#trade-feedback)。
- Schwab Streaming 沿用系统代理和单连接重连。Monitor 显式刷新用 REST 建立该股票的报价起点，沿用后续 Streaming 增量。见 [Schwab 后端报价](../docs/schwab-backend.md#77-手动刷新)。
- Monitor 改单沿用交易的本机同源门禁。`SchwabService` 校验当前订单。保护 Stop 共用 `replace_equity_stop`，买入母单改价共用撤单确认与完整触发单提交。规则见 [Schwab 交易接口](../docs/schwab.md#实现入口与接口)。
- `workspace.py` 管三名单归属、顺序、迁移与同步保存；`list_rules.py` 依据保存的条件计算逐股 Tag 和分类，不请求行情；财报日期由Workbench在当前名单的list_snapshot统一补入，纯日期算子位于features/events.py，不写回行情截面。
- Scan/Monitor 的 Focus Release 共用现有名单移动及重新分类。自动报警暂停与撤回由 AlertEngine 负责，交易网关保持独立。
- 显式加入 Focus 复用 [统一入选规则](../docs/list-design.md#统一移入-focus)。Alert 创建独立保存，触发资格以 [Alert](../docs/alert.md#创建与有效范围) 为准。
- `preferences.py` 向前端提供 `filter-catalog.json`；条件由前端目录生成，后端原样保存，不重复增加条件字段/规则格式校验。Tag 的 `role` 决定用途，名称可以改。
- 完整实时行情覆盖 Focus 与独立 Holdings，Discover/Excluded 为 Quote-only。切模式保留同一后台订阅，Review 名单独立。Quote 开启 Overnight，统一 latest 按 timestamp 选价并保留 trade_session。范围只在 Longbridge 数据要求维护。
- Longbridge SDK 保留当天原生周期序列，ChartCache统一叠加官方closed，并从 30m 派生常规图表接口的整点 1h。1h 复用 30m 的调度与历史状态，仅存内存。图表版本在 ChartCache 实例内递增。盘中量比消费原生分钟序列。同日恢复用SQLite成功批次和最新官方closed判断缺口，刷新/恢复期间保留有效显示。接口与生命周期见Longbridge数据要求。
- 候选、当日人工 Discover、Focus 和有效 Hidden 计算完整特征。只继承 Focus 和有效 Hidden；机器 Excluded 为当天候选的派生结果，不保存成员身份。Focus 仍每日自动淘汰；已非候选的淘汰成员直接退出。Hidden 七个自然日内跳过分类；到期非候选退出。新进入 section 的成员在队首。
- 日分类改动使用 `tests/test_list_rules.py` 的现有真实截面/名单及真实 SQLite 做定向验证；不为此连接真实券商或建立 Mock。

- Schwab 账户与交易 的唯一规范为 [docs/schwab.md](../docs/schwab.md)。schwab_backend.py 维护原交易内核；schwab.py 提供原生账户/订单、低频历史并组合明确的固定交易流程；schwab_history.py 只做带订单号的正股/ETF成交、轮次和FIFO展示派生，失败不阻塞核心持仓；chart_cache.py/Workbench 只从现有图表、Quote 与交易日历提供参考，网关保留固定 Stop 数量/延迟参数和单次写入，不增加写重试。Workbench 组合三个模式、行情与 Schwab 生命周期；认证、内存、恢复及网关协议维护于 [docs/schwab-backend.md](../docs/schwab-backend.md)，定向测试位于 tests/test_schwab_backend.py、tests/test_schwab.py、tests/test_trade_strategies.py、tests/test_schwab_history.py；金融写入只做离线协议验证，实际券商新能力由本人测试。

- 全局Scan基础门槛只维护于`config/scan.json`，MDV20共用turnover中位数算子；Tag不含Market基础条件。后端凭证统一使用本机`config/credentials.json`，不进入Git或UI。小型展示阈值就近维护为前端常量；规则和职责见对应唯一文档。
