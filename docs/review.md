# Review

## 背景与设计

Review 用于每周查看自己的成交位置和历史 Focus。复盘可使用已完成交易日的数据，已下载的行情可离线查看。首版包括 Trades、Focus 与搜索加入的 Unclassified。

Review 与 Scan、Monitor 共用本机进程、WebSocket、图表和名单组件。复盘对象独立于实时名单和订阅。行情以单股按时间范围读写，复用项目的 SQLite、Bar 结构和指标，原始数据可用于重新生成派生 K 线。

## 数据源与范围

- Daily 与 Scan 共用 Massive 日线读取和缓存。Review 按库发布的最新完成日读取单股历史，启动后即可使用已发布数据。
- Intraday 取 Massive Basic 未复权 5m，按美东交易日历保留 Regular，使用实际收盘边界。每股尽量向前补齐套餐提供的两年滚动历史。
- Trades 和 Focus 共用单股盘中行情。目标截至最后一个已记录事件后 `review.post_event_days` 个自然日，默认 30 天，并受最新成熟交易日限制。新事件延长目标。Unclassified 首次搜索补到最新成熟日，后续由 Review Refresh 更新。
- Trades 自美东 2026-09-01 起归档正股和 ETF 的实际买卖。复用 Schwab 成功返回的 Transactions，每美东日最多成功归档一次。同账户、订单、股票和方向合一条，取该单最后一次实际成交时间。新订单插入，同订单更新。归档跨过券商的滚动查询窗口后仍保留。详见 [Schwab 成交链](schwab.md#历史范围与成交链)。
- Focus 从已保存的 `runtime/days/*/workspace.json` 提取同一天同一股票的在列日期。原始快照决定可复盘的日期覆盖。

## 准备与存储

Scan 准备优先。Review 在页与页之间重新选任务，优先接新搜索，其次补 Trades 和 Focus 的最新边界，再向前回填。请求范围为完整待补区间，每页使用 API 最大额度。成熟日和限速见 [Massive 调度](massive-data.md#成熟日与调度)。

`runtime/review/review.sqlite3` 长期保存未复权 Regular 5m 和供图表读取的复权 5m，并保存其他盘中周期、完成覆盖、下载进度、成交标记和 Unclassified。每个成功页同时提交原始 5m 和续页位置。重启直接续页，游标失效时从最后已扫描的 5m 时间重叠读取，按时间去重。整段收齐后发布派生行情及覆盖。末页已保存时可直接生成。原始成交量保留小数，聚合后按共同规则复权并取整。拆股变更只重建受影响股票的已发布行情。

Review 库无法打开时，Scan 和 Monitor 仍可运行，Review 入口显示错误原因。后台准备失败在 Review 报告，已经保存的行情和进度保留。

Review 与 Monitor 共用美东时间网格、OHLCV 聚合和图表指标。Review 从原始 5m 生成 5m、15m、30m 和整点 1h。首个小时窗口为 09:30–10:00。成功覆盖区间内无合格成交的窗口留空。成交额来自同根可靠的 VWAP 与原始量。

## 名单与图表

- Trades 和 Focus 按美东周倒序，周标题只显示该周周一的日期。每个 tab 每股一行，归入最后成交或最后在列日期所在周。主行只显示 Symbol。Trades 展开后显示该股全部 Buy / Sell，日期和美东时间各自对齐，格式为 `Dec 11 13:04`。Focus 直接选股。切换保留各自的选择、折叠、滚动和视口，以及 Trades 明细的展开状态。共用样式见 [List UI](ui.md#list-ui)。
- Search 先跳转已有股票。确认新 ticker 后存入共用 Unclassified 并排队。准备状态与成交上次成功同步日期显示在名单工具栏。
- Daily 与所选盘中周期独立就绪和报错，Daily 重建完成后自动更新。首次回看或定位成交可从本地历史补齐目标窗口。默认盘中 1h，显示与预读见 [Chart UI](chart-ui.md#chart-preloading-and-historical-windows)。
- Buy 和 Sell 按真实成交时间对齐 K 线。点击成交后保留时间，盘中补齐或切周期后定位到对应的 Regular K 线。缺少对应 K 线时保留日线定位。Focus 在 Daily 用统一圆点标出每个在列日。
