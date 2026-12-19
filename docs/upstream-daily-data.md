# 共用 bars 契约

更新：2026-10-30。本文件只维护共用 Bar 表、来源边界与完成日契约。Longbridge 的定位、获取与缓存规则见 [longbridge-data.md](longbridge-data.md)；Massive 的获取、复权、ADR/MDV、ETF/历史过滤、独立配置和增量构建见 [massive-data.md](massive-data.md)。

## 路径与所有权

- `runtime/massive/daily.sqlite3` 由 Massive 写入，Scan 和 Review 共用已完成的 Daily。
- `runtime/review/review.sqlite3` 由 Review 写入，保存 Regular 5m 原始记录和派生盘中 Bar。见 [Review](review.md)。
- `runtime/longbridge/bars.sqlite3`：Longbridge 唯一写入，只跟踪当前 Focus 与已接受 Holdings 的并集。
- `--runtime` 修改整个运行根；显式 `--daily-db` 只读消费外部 SQLite 并禁用内置 Massive 获取。

行情库共用格式、读取、指标和图表。复权由各自写端完成。

## 唯一共用表结构

```sql
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    timeframe TEXT NOT NULL,
    ts INTEGER NOT NULL,
    open REAL NOT NULL,
    high REAL NOT NULL,
    low REAL NOT NULL,
    close REAL NOT NULL,
    volume INTEGER NOT NULL,
    turnover REAL,
    PRIMARY KEY (symbol, timeframe, ts)
);
```

全市场 Daily SQLite 另有按周期和时间读取的 `bars_by_time` 索引。

统一使用 `.US` 标识。保留 Massive ticker 原始标点，不猜类别股映射。Daily ts 为交易日 America/New_York 零点转换的整数 Unix 秒，DST 由时区处理。输出 volume 必须是实际 SQLite integer；OHLC 必须正数有限，volume 非负，时间及闭合边界有效。

仅上下界矛盾仍保存官方原值并追加 invalid_ohlc.jsonl，不修正、不告警、不重试。原始行与转换后行继续按各来源契约校验。turnover 允许 NULL，不影响OHLC或原股数指标；相应成交额图形缺失，MDV20窗口内缺金额则该指标缺失，不填零或回退估算。

## 来源与完成状态

每个来源的价格、成交量与时段由各自数据要求定义。读端直接消费所属来源已处理的 Bar，不自行改变复权口径。

全市场完成日必须由 Massive 写端明确提交 `metadata.completed_date`，不得从 MAX(ts) 推断全市场 Ready。构建成功后写完成元数据。只用普通SQLite提交，不增加并发读快照或跨构建回滚；本地写入失败直接报错、删除派生库，下次从原始JSON重建。下游特征核对行情版本，候选配置在手动生成时读取。

Scan、Monitor 和 Review 复用 indicators.py 与图表。Scan 和 Review 通过同一个 Massive 日线入口读取完成日。Review 按页保存盘中原始记录，完整区间发布后更新覆盖。见 [Review](review.md)。
