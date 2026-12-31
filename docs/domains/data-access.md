# 本机数据读取与快照

- **Backend** `data_service/snapshots.py` · `data_service/chart_cache.py` · `data_service/workbench.py` · `data_service/schwab.py`
- **Verify** 只读检查已有快照的采样时间、字段缺省和来源时间。无文件时报告缺口。
- **Shared** [data-contracts](../shared/data-contracts.md)

只读分析从这里开始。查字段直接跳到[指标索引](#指标索引)，查开放根和闭合根见 [K 线怎么读](#k-线怎么读)。按问题选文件，只有需要核对计算规则时才打开右侧链接。以下路径相对正式服务的 `runtime/`（可由 `--runtime` 指定）。只读已有文件，SQLite 用 URI `mode=ro`，不创建缺失库、不调用交易接口、不刷新上游。报告工作区日期、快照 `as_of` 和所用行情时间，不把最后一份快照当作实时保证。如服务显式指定 `--workspace` 或 `--daily-db`，使用指定文件。

## Bot 读取

在根目录运行 `.venv/bin/python -m data_service.bot read`，只读本地。默认返回完整 Focus 顺序、置顶、`focus_sections`（来源组带 source，临时组无 source，均含 name 和 tickers）、工作区日期与摘要、行情与流健康、当日最新 Regular 闭合边界（Unix 秒）、覆盖和缺口。可指定 `--runtime`、`--workspace`。用 `--detail AAA BBB` 展开指定股票，`--account` 仅在需要订单冲突时开启。仅看重点股不改变全量计算范围。纯市场研究不使用这个入口。

只需分组或解散时用 `.venv/bin/python -m data_service.bot read --list-only`。仅加载 workspace，返回 date、expected_hash、focus、pinned 和 focus_sections，代码不带市场后缀。不能用于报价或交易冲突检查。

`--account` 只在顶层给出 `account_fresh` 和 `account_times`。采样、账户、订单三者均在 25 秒内且行集合有效时，摘要 `conflicts` 仅列当前余仓或活动订单，逐股详情还保留当天平仓记录（`account.sold`），可用 `--account --detail all` 回顾。仅有平仓记录不算冲突。没有冲突行仅表示本快照未见冲突，不证明从未成交。过期、缺失或损坏时全局报告一次账户不可确认，禁止将空结果当成无仓无单。

批量分析在同一 Python 进程调用 [focus_snapshot](../../data_service/bot_data.py)，按 `rows[symbol]` 关联 membership、pinned、market、schwab、scan、plans、alerts、bars、missing、invalid。缺口可重叠；processed 表示已检查，不表示可判定。plans 仅为当前已发布且未过期的候选依据，仍需确认用户选用了哪个计划。缺失文件看 gaps、alerts_available、bars_available、research_errors 和时间，不由空行推断无仓无单。

```python
from data_service.bot_data import focus_snapshot
d = focus_snapshot(account=True)
for symbol, row in d['rows'].items():
    print(symbol, row['schwab']['status'], row['schwab'].get('spread_pct'), len(row['missing']))
```

当日 bars 只取 Longbridge 闭合 5m，按交易日历列出缺格起点。其他窗口用 `closed_bars(path, symbols, timeframe, start, cutoff, calendar)`，传单一来源的 bars 库 Path、完整代码、周期及 Unix 秒。原始 Alpaca 表按 [Alpaca](alpaca.md) 另读。复用 [indicators](../../data_service/indicators.py) 的 daily_metrics（ADR、MDV、RFL）、add_indicators（EMA、SMA、ATR），输入为同源按时序排列的 DataFrame。量比、Scan 结构事实和实时预览取下表现有字段，不用截短窗口重算长期均线。

## 按任务查文件

| 要回答的问题 | 文件与读取位置 | 详细规则 |
| --- | --- | --- |
| 市场参考 | `index.json` → 有序 ticker，缺文件时用[默认值](watchlist.md#index)。行情见 Longbridge，IXIC 对应 `.IXIC.US` | [市场参考](longbridge.md#定位与范围) |
| Focus 有谁、什么顺序和分组 | `days/<T>/workspace.json` → `orders.focus`、`statuses[ticker].section`、`pinned`。T 取实际存在该文件的最新日期 | [名单归属](watchlist.md#三个列表) |
| 人工 Section 和标签外观 | `preferences.json` → `tags[]` 按 `id` 取 `name`，`unclassified` 为未分类 | [Tag 与分组](filters.md#tag-与-section) |
| 最新价、高低、量比、Monitor 参考值和开放 K 线 | `snapshots/market.json` → `symbols[symbol]` | [行情字段](#行情快照) |
| Entry、持仓、挂单、止损、当天卖出 | `snapshots/holdings.json` → `rows[]`，按 `symbol` 取整行 | [Holdings 字段](#holdings-快照) |
| Monitor 已闭合 K 线 | `longbridge/bars.sqlite3` → `bars`，`1d / 1m / 5m / 15m / 30m` | [Longbridge](longbridge.md#统一读取与下游计算) |
| Scan 和 Review 历史日线 | `massive/daily.sqlite3` → `bars` 的 `1d`，完成日取 `metadata` 表中 `key='completed_date'` 的 `value` | [完成日](../shared/data-contracts.md#来源与完成状态) |
| Alpaca 离线 SIP 原始分时 | `alpaca/bars.sqlite3` → `raw_5m`、`raw_1m`、`coverage` | [读取和补数](alpaca.md) |
| Review 复盘状态 | `review/review.sqlite3` → `trade_markers`、`searches`、`metadata`、`windows` | [复盘](review.md#准备与存储) |
| ADR、MDV、RFL、排名和候选 | `days/<T>/scan.json` → `rows[]`，完整特征范围见 `feature_scope`，结构事实与分层见 `facts`、`triage`，收益排名分母见 `market_counts` | [选股指标](../shared/data-contracts.md#唯一指标口径) |
| ETF 身份、公司、行业、市值、财报 | `symbol-directory.json` → `symbols`。人工 Scan ETF 资料与底层见 [etfs.json](../../config/etfs.json)。`additional-info/info.sqlite3` → `companies`、`earnings_days` | [证券目录](massive.md#nasdaq-trader-etf-筛查目录) · [公司资料](additional-info.md#定位) |
| 手动画线、未读提示、暂停状态 | `alerts/alerts.sqlite3` → `alerts`、`unread`、`paused_auto`。价格提醒不代表止损单 | [Alert](alerts.md#生命周期与持久化) |

**分析 Focus**　先从工作区取名单和顺序，再按需关联行情、闭合 K 线与持仓。`GKOS` 是名单 ticker，加一次 `.US` 得到 `GKOS.US`，用于关联报价、K 线、选股特征和 Holdings。保留代码内原有标点。没有报价的成员仍在名单，持仓与 Focus 可重合。T 是工作区日期，不能直接用本地日历的今天。

## 指标索引

下表字段相对[上表](#按任务查文件)的单股记录。行情读 `market.json` 的 `symbols[symbol]`，持仓和 Scan 分别在 `holdings.json` 和 `scan.json` 的 `rows[]` 按 `symbol` 取行。同一格内的并列字段共用第一个字段的上级路径。字段缺失或为空表示没有现成值，不能按零处理。

| 指标 | 来源与字段 | 单位与口径 |
| --- | --- | --- |
| Bid、Ask、价差 | 行情 `schwab.symbols[symbol]` 的 `bid`、`ask`，Bot 行 `schwab.spread_pct` | Schwab Streaming 十进制美元，价差为百分数。见[双边报价](#双边报价) |
| CumVol | 行情 `intraday.cum_vol.ratio` | 倍。Regular 开盘至今股数相对前五个交易日可用样本的[同进度均量](intraday.md#cumvol全天同进度累计量比) |
| LocalVol | 行情 `intraday.local_vol.ratio`、`intraday.local_vol.window` | 倍。当前[局部窗口](intraday.md#localvol局部同进度量比)同进度量比，开盘后的前 15 分钟用 5m，此后 15m |
| 盘中 ADR 与状态 | 行情 `intraday.adr20`、`up_adr`、`down_adr`、`state` | ADR20 为百分数，Up、Down 分别是从日低上涨、从日高回撤的 ADR 倍数。[状态规则](intraday.md#adr-与日线均线) |
| Monitor ATR20 | 行情 `trade_reference.atr20` | 美元/股。Longbridge 日线，排除美东当天。仅当 [Monitor](orders.md#交易区与图上操作) 已计算且缓存适用时提供 |
| Monitor EMA | 行情 `trade_reference.ema10`、`ema20` | 美元/股。用已缓存日线和当前开放日 K 预览，无开放根时取最近闭合值 |
| Scan 波动与均线 | Scan `atr20`、`ema10`、`ema20`、`sma50` | 美元/股。Massive 截至扫描日的[已完成日线](filters.md#1-共同口径)，与 Monitor 分开使用 |
| Scan 流动性和强度 | Scan `adr20`、`mdv20`、`rfl1m`、`rfl3m`、`rfl6m` 和对应的 `*_rank` | ADR、RFL 为百分数，MDV 为美元成交额中位数，名次从 1 开始。[筛选口径](../shared/data-contracts.md#唯一指标口径) |
| Scan V3 结构 | Scan `facts.high_context`、`run`、`lows`、`tight`、`levels`，判定见 `triage.tier`、`triage.reasons`、`triage.paths.B/P` | [算子定义](../../planning/manual-scan/development.md#unit-合同和逐项验收)。未进入位置判断时路径为空 |
| Scan V3 排名 | `facts.returns`、`facts.ranks` / `market_counts`、`triage.peer_ranks` / `peer_counts` 按 21、63、126 字符串取值。列表摘要用 `returns`、`triage.ranks` 与 `triage.peers` 名次、分母对 | `triage.base` 为至少两期净涨幅的均值（百分数），`periods` 为有效期数。自动顺序见 `triage.order`。缺期不填零 |
| Scan V3 审阅 | `triage.trend`、`triage.review`、`triage.momentum_windows` | 入口可为 setups、momentum、etf 或空。Momentum 仍保留原 tier，不能据此推断 candidate |
| P/L 与 P/L Day | 持仓 `position.open_profit_loss`、`position.day_profit_loss` | 美元。分别为当前浮盈亏、现有持仓当日盈亏。后者按[余仓当日基准](holdings.md#账户字段与持仓表)计算，不含已卖出部分的已实现盈亏，成交或昨收不足时可缺失 |
| P/L % | 持仓 `position` 中的浮盈亏、`average_price` 和 `quantity` | 按[持仓表](holdings.md#账户字段与持仓表)计算百分数，无单独字段 |
| 持仓天数、Sold、止损 | 持仓 `holding_days`、`sold_percent`、`orders[].stop_price` | 天、本轮累计卖出百分数、美元/股。结合[订单方向和状态](#holdings-快照)读取 |

两种量比均由后端计算，每个量比对象还带 `actual`（实际股数）、`average`（历史平均股数）、`samples`（样本天数）和 `level`（等级）。例如 `ratio=1.5` 表示同进度的 1.5 倍。报价的累计量和图表的成交额不能替代该量比。

## K 线怎么读

以 Monitor 的 GKOS 5 分钟线为例。问“上一根收盘是否突破”只看闭合根，问“这一根现在走到哪”看开放根。`close` 是价格字段，开放根也有该字段。

| 对照项 | 形成中（open candle） | 已闭合（closed candle） |
| --- | --- | --- |
| 入口 | 行情 JSON 的 `symbols["GKOS.US"].active["5m"]` | Longbridge SQLite 的 `bars`，按 `symbol`、`timeframe` 查询 |
| 起点 | `time` | `ts` |
| `close` 含义 | 取样时的暂定值，仍会变化 | 该根已收盘的价格 |
| 10:03 美东，数据齐全时 | 10:00 开始的这一根 | 最后一根从 09:55 开始，到 10:00 结束 |

两种起点均为 Unix 秒。美股日线用美东交易日零点。OHLC、成交量和成交额见 [Bar 契约](../shared/data-contracts.md#唯一共用表结构)。SQLite 按 `mode=ro` 打开，读取最近一根的查询如下。

```sql
SELECT ts, open, high, low, close, volume, turnover
FROM bars
WHERE symbol = 'GKOS.US' AND timeframe = '5m'
ORDER BY ts DESC LIMIT 1;
```

- 换桶时 Monitor 内存可能先收到闭合根，SQLite 稍后才有官方记录。按各自时间读取，不把旧的开放根当成已收盘，不逐股核对或补洞。
- Monitor 的 [整点 1h](longbridge.md#整点-1h) 由 30m 派生。Scan 和 Review 从 Alpaca 原始 5m 聚合整点 1h。不同来源的行情不拼接、不互补，已复权的 `bars` 不再复权。

## 运行快照

正式服务按每分钟第 00、10、20、30、40、50 秒独立采样行情和 Holdings，各自原子替换 UTF-8 JSON，只保留最新文件。各自的 `as_of` 为带时区偏移的美东取样时间，沿用各数据源时间戳。错过的时点不补写，读取时不等待另一份文件、不做过期判断。服务停机后保留最后一份。

仅输出已有数据，不新增上游订阅或查询，不改变名单、提醒、交易和后台刷新。新建目录权限 `0700`，文件 `0600`，不入 Git。应用不从快照恢复状态或执行指令。写入条件见[发布任务](#发布任务)。

### 行情快照

顶层 instance_id 标识发布实例。quote.connection_health 与可选 error 用于判断 Longbridge 链路健康，最新成交仍按自身 timestamp 读取。

每个 `symbols[symbol]` 只提供已有数据。关注范围由 [Longbridge](longbridge.md#定位与范围) 决定，仅有报价的股票不补 K 线。

- `quote.regular` 取常规时段的 `last_price`、`open`、`high`、`low`、`prev_close`、`cumulative_volume` 和 `timestamp`。`quote.latest` 可来自扩展时段，结合 `trade_session` 区分。分时段报价见 `quote.extended`。`timestamp` 为 Unix 秒。`prev_close` 直接取报价源，Monitor 另可按已就绪日线确定昨收。
- `active` 按 `1d / 1m / 5m / 15m / 30m` 保存当前开放根。没有形成中的根就省略相应周期。Monitor 的 [1m](longbridge.md#开盘-1m) 只在开盘首小时更新。
- `intraday` 复用后端的 Regular 盘中状态。`trade_reference` 取现成日线缓存，可仅含 EMA。没有可用值时省略整个对象。字段见[指标索引](#指标索引)。

### 双边报价

`market.json` 的 `schwab` 独立于 Longbridge 的 `symbols` 和持仓展示行。只取本连接已订阅的 Schwab Streaming 缓存，包括盘前与盘后收到的增量。记录 stream_status、stream_connected_at、last_message_at、已确认订阅数 subscribed 和 symbols。每侧仅在收到该字段时更新 bid_received_at 或 ask_received_at，时间是本机接收时刻。Longbridge 快照副本不再保留可选买卖价。无 REST 补查、无跨源回退、无新增订阅。

接受正常 10 秒采样延迟。Bot 使用 25 秒采样容差，账户冲突需同时核对 Holdings 采样、账户及订单更新时间。报价还要求连接正常、最后消息来自本连接、双边均为本连接本交易日当前时段收到，且 `0 < bid <= ask`。时段按 ET 04:00、交易日历开收盘和 20:00 划分，非交易时段不认作实时。单侧静止时间只作诊断，心跳不更新报价。缺失或过期时仍覆盖该股并标出原因。

按[交易区公式](orders.md#交易区与图上操作)以十进制原值比较。仅 Regular 严格超过 0.7% 为 wide，合格为 ok，其余均未核验。盘前盘后仅展示参考，UI 警示阈值独立。写前处理见[批量操作](list-interactions.md#bot-批量操作)。

### Holdings 快照

`rows` 沿用 [Monitor 持仓表](holdings.md#账户字段与持仓表) 的行集合、分类和默认顺序。一个 symbol 一行，有什么就写什么。没有可展示行时 `rows` 为空数组，它只说明此刻表里没有行。不输出占位行、空值字段或“未持仓”状态。顶层保留已有的 `account_updated_at`、`orders_updated_at`。价格、数量和金额沿用 Schwab 十进制字符串。

| 行内字段 | 读取方式 |
| --- | --- |
| `symbol`、`kind` | `entry` 入场单、`holding` 余仓、`order` 其他活动订单、`sold` 当天平仓行。查全部挂单看每行的 `orders`，查当天卖出看每行的 `sold_today`，两者都不能只筛 `kind` |
| `position` | 有余仓才写。`quantity` 为带方向的数量，`average_price` 为均价，另保留 `market_value`、`open_profit_loss`、`day_profit_loss`。行上可读 `holding_days`、`days_over_year`、`is_new`、`sold_percent` |
| `orders[]` | 逐笔保留活动订单的 `instruction`、`order_type`、`status`、`quantity`、`filled_quantity`、`stop_price`、`duration`、`session`、`release_time` 等适用字段。等待母单的保护单保留原状态 |
| `sold_today` | 当天已有平仓记录时写 `quantity`、`amount`、`average_price`。含回补，按[当天成交口径](holdings.md#展开明细与-sold-today)处理 |

例如部分卖出后仍有余仓和止损，`holding` 同一行保留 `position`、`orders` 和 `sold_today`。当天清仓后仍保留 Sold Today。纯 Entry 有挂单就保留，不需要 `position`。不导出账号、凭证、订单编号、原始券商响应或全量成交历史。

## 其他本地资料

- 原始日线 `massive/daily/<T>.json`、`massive/splits.json` 与复盘库的 `raw_5m` 仅在研究原始记录时使用。见 [复权规则](massive.md#原始数据与复权)。
- `pipeline-status.json` 记录 [Massive 准备进度](massive.md#成熟日与调度)，`longbridge/usage.json` 记录[访问台账](longbridge-accounts.md#单份台账)。两者都不表示实时行情。
- 已有 [离线研究](research.md) 数据时，`scan-v2/<D>/<run_id>/research.json` 的 `recommendations` 是目标交易日 D 的计划，`scan-v2/<snapshot_id>/market.json.gz` 是冻结截面，`sip/<日期>/<symbol>.json` 是该截面下可选的 Alpaca 历史分时。只读已存在的文件，不能当作当前 Focus 或实时行情。

AI 只读分析不得触发任何采集、刷新、订阅、授权或交易。禁止调用 /v1/trade/*，其中 GET 也可能主动取上游数据。报告缺口，不根据空值推断无持仓或无保护单。独立研究批次与只读分析隔离，不能把持仓快照写入研究材料。

## 发布任务

正式 Workbench 随后台启动行情和 Holdings 两个独立任务，关闭时取消。切换模式复用原任务。模拟器、Scan Mock 和 `--symbols` 限定运行不发布。输出与时间口径见[本地数据索引](#运行快照)。

`snapshots.py` 在事件循环中读取 `RealtimeFeed.output`、`ChartCache.forming` 和 `IntradayState.state`。持仓直接从 `SchwabService.rows(now)` 提取展示字段。两者均只用现有内存，不调用整份 `list_state`、加载历史行情或刷新上游。

[指标索引](#指标索引)中的量比直接来自盘中状态。`ChartCache.cached_trade_reference` 只读与当前行情版本匹配的日线缓存。ATR 限已有的同版本、同美东日期结果。EMA 复用闭合值，有开放日 K 时仅调用一次 `preview`。导出不调用 `closed` 或 `trade_reference`，不准备历史、不填充指标缓存。

每个任务独立计算下一个整十秒，把本轮字段副本交给 `asyncio.to_thread`，复用 [atomic_json](../../data_service/storage.py) 同目录写入再替换。只有该任务等待自己的写入。单次失败仅记录文件名和异常类型，保留上一份文件，下一时点继续。
