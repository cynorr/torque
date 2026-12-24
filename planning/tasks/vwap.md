# V｜VWAP 与 AVWAP

数据可用性与来源隔离见 [行情口径](../../docs/domains/data-access.md)，导师锚点原意见 [L](cases.md)。

[锚定 VWAP](https://www.tradingview.com/support/solutions/43000669764-anchored-vwap-drawing-tool/) 从选定时点开始累计。普通日内 VWAP 每天 Regular 开盘重置。AVWAP 从已记录锚点起延续。现有字段足以先做研究，无需额外购买一个 AVWAP 字段。

- [Massive](https://massive.com/knowledge-base/article/how-is-a-stock-bars-vwap-calculated-and-why-can-it-fall-outside-the-high-and-low) 单根 vw 是该聚合窗成交量加权价格。Torque [Daily](../../data_service/massive/build.py) 用 Massive 的 vw 和原始量生成金额。[Scan 和 Review 分时](../../data_service/intraday_history.py) 使用 Alpaca 同根 VWAP 与原始量。核对供应商日线时段和历史口径，不能假设日线与 Regular 分时定义相同。[Longbridge K 线](https://open.longbridge.com/docs/quote/pull/candlestick) 给 volume、turnover，[本地处理](../../data_service/longbridge/history.py) 允许金额缺失。各自独立计算。
- [history --anchor](../../data_service/research/history.py) 已返回含锚点日到 T 的日线近似终值 ∑turnover / ∑volume。下一步是同源逐根累计曲线，非再造终值算法。锚点发生日、何时确认、开始根、时段、周期、是否跨日、复权日、最早可见时刻单独保存。盘中锚点不能用当日整根。缺金额、关键段不明、累计量为零则未知，不用典型价冒充成交额。
- 导师用日图选锚点，不代表他的绘图平台必用日线成交额。日线近似、分时累计和课件画法分别标注。先手选，不自动寻优。仅在数据完整且定义一致时研究支撑、阻力或穿越，不把碰线自动变成入场。

**验证边界**　[Daily 入库](../../data_service/massive/build.py) 的金额基于未取整量，股数经过 round_volume。不能仅由拆股前后金额一致就承诺精确复原原平台曲线。先验证指定锚点和已闭合数据下的计算，再讨论按日线选锚点向小时与盘中投影。未学习清楚前不自动加入筛选、提醒或 Bot。
