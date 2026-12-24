# Bar、时段与指标

- **Backend** `data_service/storage.py` · `data_service/calendar.py` · `data_service/indicators.py`
- **Verify** `tests/test_data_service.py` · `tests/test_indicators.py`

## 路径与所有权

数据库路径、可用周期和开放根的 JSON 入口统一见 [本地数据索引](../domains/data-access.md#按任务查文件)。Longbridge、Massive 和 Alpaca 各有独立行情库。Scan 和 Review 共用 Massive Daily 和 Alpaca SIP 分时。显式 `--daily-db` 只读消费外部 SQLite 并禁用内置 Massive 获取。

Longbridge 与 Massive Daily 使用下方 `bars` 表。Alpaca 按原始周期分表，读取时复权，输出相同的 Bar 格式。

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

Scan、Monitor 和 Review 复用 indicators.py 与图表。Scan 和 Review 通过同一个 Massive 日线入口读取完成日。Review 只记录图表范围，分时覆盖由 Alpaca 库维护。见 [Review](../domains/review.md)。

## 指标所有权

`indicators.py` 统一实现 EMA、SMA、TR、Wilder ATR、ADR、MDV 与 RFL。Daily 显示 EMA10/20 与 SMA50，Intraday 显示 SMA65，样本不足时不画线。只消费选定来源，禁止跨源补缺或交叉验证。修改口径后按[维护命令](runtime.md#massive-操作)重算派生截面，保留人工 workspace。

## 唯一指标口径

- ADR20：最近最多 20 根实际已完成记录的 `(high-low)/low × 100` 均值，单位为百分比。
- MDV20：同一窗口的`turnover`中位数（20条时为排序后第10、11项的均值），单位 USD。Massive 金额来自同根 VWAP×未取整复权 volume；窗口内有缺失金额则 MDV20 缺失，不跳过、不向前补样本、不回退 close×volume。
- RFL1m / 3m / 6m：分别使用最近最多 21 / 63 / 126 根实际记录的最低 low，计算 `(当日 close / 最低 low - 1) × 100`。不足完整窗口时沿用实际可用记录；历史门槛见[候选资格](../domains/massive.md#独立配置与处理顺序)。
