# Review 复盘

- **Backend** `data_service/review.py` · `data_service/massive/history.py` · `data_service/alpaca.py` · `data_service/intraday_history.py`
- **Frontend** `ui/src/review.ts` · `ui/src/review-charts.ts`
- **Verify** `tests/test_alpaca.py` · `tests/test_schwab_history.py` · `tests/test_charts.py`
- **Shared** [chart-history](../shared/chart-history.md)

## 背景与设计

Review 用于每周查看自己的成交位置和历史 Focus。复盘可使用已完成交易日的数据，已下载的行情可离线查看。首版包括 Trades、Focus 与搜索加入的 Unclassified。

Review 与 Scan、Monitor 共用本机进程、WebSocket、图表和名单组件。复盘对象独立于实时名单和订阅。行情以单股按时间范围读写，复用项目的 SQLite、Bar 结构和指标，原始数据可用于重新生成派生 K 线。

## 数据源与范围

- Daily 与 Scan 共用 Massive 日线读取和缓存。Review 按库发布的最新完成日读取单股历史，启动后即可使用已发布数据。
- Intraday 与 Scan 共用 [Alpaca SIP 原始 5m](data-access.md#alpaca-历史分时)。首次从成熟日向前取两年，受拆股记录起始日限制。后续保留已发布的历史。
- Trades 和 Focus 共用单股盘中行情。目标截至最后一个已记录事件后 `review.post_event_days` 个自然日，默认 30 天，并受最新成熟交易日限制。新事件延长目标。Unclassified 首次搜索补到最新成熟日，后续由 Review Refresh 更新。
- Trades 自美东 2026-09-01 起归档正股和 ETF 的实际买卖。复用 Schwab 成功返回的 Transactions，每美东日最多成功归档一次。同账户、订单、股票和方向合一条，取该单最后一次实际成交时间。新订单插入，同订单更新。归档跨过券商的滚动查询窗口后仍保留。详见 [Schwab 成交链](holdings.md#历史范围与成交链)。
- Focus 从已保存的[每日工作区](data-access.md#按任务查文件)提取同一天同一股票的在列日期。原始快照决定可复盘的日期覆盖。

## 准备与存储

Scan 日内补数优先。Review 按目标区间合批，优先处理新搜索，再扩展已有窗口。共用 Alpaca `ensure`、写锁、分页限速和逐股票日断点。已由 Scan 或手动补齐的日期直接复用。点击图表只读本地。

[复盘库](data-access.md#按任务查文件)只保存成交、搜索、同步状态和每股已发布的图表范围 `windows`。范围可含非交易日。完成一次补数后才推进范围并更新图表版本。失败仍可看先前窗口，重试从共享库的 `coverage` 接续。其他用途补入的早期样本和事件截止后的数据不扩大复盘窗口。

Review 库无法打开时，Scan 和 Monitor 仍可运行，Review 入口显示错误原因。后台准备失败在 Review 报告，已经保存的行情和进度保留。

Review 与 Monitor 共用美东时间网格、OHLCV 聚合和图表指标。Review 从原始 5m 生成 5m、15m、30m 和整点 1h。首个小时窗口为 09:30–10:00。成功覆盖区间内无合格成交的窗口留空。成交额来自同根可靠的 VWAP 与原始量。

## 名单与图表

- Trades 和 Focus 按美东周倒序，周标题只显示该周周一的日期。每个 tab 每股一行，归入最后成交或最后在列日期所在周。主行只显示 Symbol。Trades 展开后显示该股全部 Buy / Sell，日期和美东时间各自对齐，格式为 `Dec 11 13:04`。Focus 直接选股。切换保留各自的选择、折叠、滚动和视口，以及 Trades 明细的展开状态。共用样式见 [List UI](../shared/ui-primitives.md#list-ui)。
- Search 先跳转已有股票。确认新 ticker 后存入共用 Unclassified 并排队。准备状态与成交上次成功同步日期显示在名单工具栏。
- Daily 与所选盘中周期独立就绪和报错，Daily 重建完成后自动更新。首次回看或定位成交可从本地历史补齐目标窗口。默认盘中 1h，显示与预读见 [Chart UI](../shared/chart-history.md#chart-preloading-and-historical-windows)。
- Buy 和 Sell 按真实成交时间对齐 K 线。点击成交后保留时间，盘中补齐或切周期后定位到对应的 Regular K 线。缺少对应 K 线时保留日线定位。Focus 在 Daily 用统一圆点标出每个在列日。

## 分页与版本

Workbench 让 Scan 与 Review 共用 `MassiveDaily`。`bars` 阶段结束即重读已发布完成日并更新读取版本，Scan 特征继续准备。日线读失败使用该图状态，保留连接并随下一次发布恢复。

Review 使用最新已发布的 Massive 拆股记录，跨周期先聚合再复权取整。拆股因子变化会更新受影响股票的图表版本。日内图按需计算并缓存，原始量与 VWAP 保留在 Alpaca 库。日内历史不覆盖转板前的 OTC 时段。

Trades 经 Schwab 成功读取回调独立写入，Monitor 的 FIFO 和复盘标记分别投影。Focus 按快照 mtime 缓存。`POST /v1/list` 共用 lookup/add，Review lookup 只查本地 Massive Daily，add 保存 Unclassified 后交后台补缺。`POST /v1/review` 的 action=refresh 更新该组目标并重新排队失败区间。

Review 的 list 消息独立于图表。Daily 和所选盘中周期各自读取，分别发送准备好的 `view`。Daily 消息携带日线摘要。切换选择后丢弃旧任务结果。事件与行情各自更新。

## 控件与明细

- Review 的 Refresh 左侧沿用 Scan 的日期文字样式，显示最近一次成功同步成交的日期。分界线下直接显示分组，省去单列的 Symbol 列头及其横线。
- Review Trades 的明细折角随该行的鼠标悬停显示，整块按钮始终可点。键盘导航隐藏悬停效果。
