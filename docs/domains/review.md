# Review 复盘

- **Backend** `data_service/review.py` · `data_service/massive/history.py` · `data_service/massive/intraday.py`
- **Frontend** `ui/src/review.ts` · `ui/src/review-charts.ts`
- **Verify** 用已有历史核对成交标记、Focus 日期和双图独立就绪。无专属自动化用例。
- **Shared** [chart-history](../shared/chart-history.md)

## 背景与设计

Review 用于每周查看自己的成交位置和历史 Focus。复盘可使用已完成交易日的数据，已下载的行情可离线查看。首版包括 Trades、Focus 与搜索加入的 Unclassified。

Review 与 Scan、Monitor 共用本机进程、WebSocket、图表和名单组件。复盘对象独立于实时名单和订阅。行情以单股按时间范围读写，复用项目的 SQLite、Bar 结构和指标，原始数据可用于重新生成派生 K 线。

## 数据源与范围

- Daily 与 Scan 共用 Massive 日线读取和缓存。Review 按库发布的最新完成日读取单股历史，启动后即可使用已发布数据。
- Intraday 取 Massive Basic 未复权 5m，按美东交易日历保留 Regular，使用实际收盘边界。每股尽量向前补齐套餐提供的两年滚动历史。
- Trades 和 Focus 共用单股盘中行情。目标截至最后一个已记录事件后 `review.post_event_days` 个自然日，默认 30 天，并受最新成熟交易日限制。新事件延长目标。Unclassified 首次搜索补到最新成熟日，后续由 Review Refresh 更新。
- Trades 自美东 2026-09-01 起归档正股和 ETF 的实际买卖。复用 Schwab 成功返回的 Transactions，每美东日最多成功归档一次。同账户、订单、股票和方向合一条，取该单最后一次实际成交时间。新订单插入，同订单更新。归档跨过券商的滚动查询窗口后仍保留。详见 [Schwab 成交链](holdings.md#历史范围与成交链)。
- Focus 从已保存的[每日工作区](data-access.md#按任务查文件)提取同一天同一股票的在列日期。原始快照决定可复盘的日期覆盖。

## 准备与存储

Scan 准备优先。Review 在页与页之间重新选任务，优先接新搜索，其次补 Trades 和 Focus 的最新边界，再向前回填。请求范围为完整待补区间，每页使用 API 最大额度。成熟日和限速见 [Massive 调度](massive.md#成熟日与调度)。

[复盘库](data-access.md#按任务查文件)长期保存未复权 Regular 5m 和供图表读取的复权 5m，并保存其他盘中周期、完成覆盖、下载进度、成交标记和 Unclassified。每个成功页同时提交原始 5m 和续页位置。重启直接续页，游标失效时从最后已扫描的 5m 时间重叠读取，按时间去重。整段收齐后发布派生行情及覆盖。末页已保存时可直接生成。原始成交量保留小数，聚合后按共同规则复权并取整。拆股变更只重建受影响股票的已发布行情。

Review 库无法打开时，Scan 和 Monitor 仍可运行，Review 入口显示错误原因。后台准备失败在 Review 报告，已经保存的行情和进度保留。

Review 与 Monitor 共用美东时间网格、OHLCV 聚合和图表指标。Review 从原始 5m 生成 5m、15m、30m 和整点 1h。首个小时窗口为 09:30–10:00。成功覆盖区间内无合格成交的窗口留空。成交额来自同根可靠的 VWAP 与原始量。

## 名单与图表

- Trades 和 Focus 按美东周倒序，周标题只显示该周周一的日期。每个 tab 每股一行，归入最后成交或最后在列日期所在周。主行只显示 Symbol。Trades 展开后显示该股全部 Buy / Sell，日期和美东时间各自对齐，格式为 `Dec 11 13:04`。Focus 直接选股。切换保留各自的选择、折叠、滚动和视口，以及 Trades 明细的展开状态。共用样式见 [List UI](../shared/ui-primitives.md#list-ui)。
- Search 先跳转已有股票。确认新 ticker 后存入共用 Unclassified 并排队。准备状态与成交上次成功同步日期显示在名单工具栏。
- Daily 与所选盘中周期独立就绪和报错，Daily 重建完成后自动更新。首次回看或定位成交可从本地历史补齐目标窗口。默认盘中 1h，显示与预读见 [Chart UI](../shared/chart-history.md#chart-preloading-and-historical-windows)。
- Buy 和 Sell 按真实成交时间对齐 K 线。点击成交后保留时间，盘中补齐或切周期后定位到对应的 Regular K 线。缺少对应 K 线时保留日线定位。Focus 在 Daily 用统一圆点标出每个在列日。

## 分页与版本

Workbench 让 Scan 与 Review 共用 `MassiveDaily`。`bars` 阶段结束即重读已发布完成日并更新读取版本，Scan 特征继续准备。日线读失败使用该图状态，保留连接并随下一次发布恢复。

`review.py` 同时提交每页未复权 5m 和 `downloads` 中的区间、续页及时间戳。空续页代表区间可生成，重启可直接从存好的原始数据生成。完整区间用 `aggregate_bar` 生成派生盘中 Bar，在同一事务更新覆盖并移除该条下载进度。拆股变化只重建受影响股票的已发布行情。SQLite 写入在 Workbench 事件循环内提交，计算和图表读取走现有线程入口。见 [Review](#准备与存储)。

Trades 经 Schwab 成功读取回调独立写入，Monitor 的 FIFO 和复盘标记分别投影。Focus 按快照 mtime 缓存。`POST /v1/list` 共用 lookup/add，Review lookup 只查本地 Massive Daily，add 保存 Unclassified 后交后台补缺。`POST /v1/review` 的 action=refresh 更新该组目标并重新排队失败区间。

Review 的 list 消息独立于图表。Daily 和所选盘中周期各自读取，分别发送准备好的 `view`。Daily 消息携带日线摘要。切换选择后丢弃旧任务结果。事件与行情各自更新。

## 控件与明细

- Review 的 Refresh 左侧沿用 Scan 的日期文字样式，显示最近一次成功同步成交的日期。分界线下直接显示分组，省去单列的 Symbol 列头及其横线。
- Review Trades 的明细折角随该行的鼠标悬停显示，整块按钮始终可点。键盘导航隐藏悬停效果。
