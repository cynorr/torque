# Alpaca SIP 离线分时

- **Backend** [补数和复权读取](../../data_service/alpaca.py) · [SIP 请求与校验](../../data_service/alpaca_sip.py) · [图表聚合](../../data_service/intraday_history.py)
- **Consumers** [Scan](../../data_service/scan_intraday.py) · [Review](../../data_service/review.py) · [调度](../../data_service/workbench.py) · [研究](../../data_service/research/history.py)
- **Verify** `tests/test_alpaca.py` · `tests/test_scan_integration.py` · `tests/test_research.py`
- **Shared** [本机数据索引](data-access.md) · [复权](massive.md#原始数据与复权) · [图表历史](../shared/chart-history.md)

## 先选窗口

| 任务 | 读取与截止 | 补数触发 |
|---|---|---|
| Scan | 截至所选交易日 T 的 50 个交易日，按 T 复权 | 正式服务当日 features 就绪后先补活跃 Discover（候选、人工新增或置顶）与 Focus，再分批补其余 Discover（含 Momentum 和折叠观察行）与可选 Research，排除 Excluded 和 Index。日线发布不等分时 |
| [Review](review.md#数据源与范围) | 只显示每股已发布的 `windows` 范围，复权用最新已发布的拆股记录 | Trades、Focus 按事件更新。新搜索排队，Refresh 延长 Unclassified |
| Learn Martin、离线分析 | 日内结构用 5m，需要开盘顺序时单独取目标日 1m。预热和观察窗口由分析者指定 | 先读覆盖，再按需 [补数](#独立补数) |
| [研究命令](research.md#分时取证) | `history --source alpaca` 读共享库，按截面日期复权。显式 `--source sip` 只读对应的冻结切片 | 查询不下载 |

Scan 单个任务依次准备核心和扩展名单，分页由 Alpaca ensure 统一处理。日期与名单不变时复用进行中或已成功的任务。Review 在 Scan 完成后补数，内部优先新搜索。每次提交后，Scan 按所选窗口内各股已覆盖的 5m 交易日数更新版本。共享库内其他股票、窗口外日期或 1m 的写入不作废已预热分时图。日期、拆股文件变化时重新核对整个窗口。

Scan 和 Review 日线、Scan 筛选和排名使用 Massive。Monitor 仍用 Longbridge。每条序列从预热到截止固定一种来源，不拼接、不跨源补洞。选股、切日期、切周期、图表预读和 GET 只查本地。日内未就绪或失败时日线可独立使用。

## 正式库与时效

所有 worktree 和 Learn Martin 共用 `/Users/cyno/torque/runtime/alpaca/bars.sqlite3`。直接查询使用 SQLite `mode=ro`。禁止跨项目或跨工作树复制、同步行情库、切片和缓存。案例只记录代码、来源、周期、ET 窗口、可见截止、缺口、复权基准与因子。缺库先检查正式路径。

- `raw_5m` 和 `raw_1m` 以 `symbol`（如 `QS.US`）与 `ts`（UTC 起始秒）为键，存 `open, high, low, close, volume, vwap, trades`。仅含已结束交易日的 Regular，SIP 原代码、不复权。
- `coverage(symbol, timeframe, day, received_at)` 中 day 是 ET 交易日，received_at 是带偏移的接收时间。覆盖只说明查询完成，可能为空或缺根。按交易日历核对网格，只读截止时刻已闭合的根。缺格不填充，不换源。
- 查询固定 `feed=sip`、`adjustment=raw`、`asof=-`，保留原代码。仅取已收盘的 XNYS Regular，标准日为美东 09:30 至 16:00，半日按实际收盘。`received_at` 是本机查询时间，补取历史不能证明当时已经拿到行情。
- 1m 和 5m 分表独立覆盖。图表从 5m 聚合 15m、30m 和整点 1h，首个小时格为 09:30–10:00。只聚合实际存在的根，整格无数据则留空。大周期有根不能证明内部完整。图表不落派生表。
- 无盘前盘后或转板前 OTC 覆盖。仅零股成交等情形可能没有价格更新，详见 [Alpaca 成交条件](https://docs.alpaca.markets/us/docs/market-data-faq)。核验逐笔顺序不能仅依靠一根 K 线。

## 缺数排查

先对照 `coverage` 和 [交易日网格](../../data_service/calendar.py)，再看实际最后一根的闭合时间。以 09:55 ET 为截止时，5m 最晚可用 09:50 起始根。09:55 起始根要到 10:00 才可用。

| 现象 | 判断与下一步 |
|---|---|
| `missing` 非空 | 未查的交易日。先核对代码、周期与日期，获准时用 `ensure` 补齐 |
| `empty` 非空或少于理论根数 | 查空或部分缺格。重复运行不会重取。检查交易时段、原代码、上市日期及成交条件 |
| 有原始根但复权失败 | 检查 `runtime/massive/splits.json` 声明的日期范围。不要将未复权价格混入同一窗口 |
| 图表比原始库短 | 核对 Scan 选中日期或 Review 的 `windows`。用最后一根 5m 的闭合时间判断实际截止 |

## 只读复权

在正式 Torque 根目录运行，也可从 Python 调用 [read_adjusted](../../data_service/alpaca.py)，日期参数用 `date`。只读本地库，不下载、不改原始根。

```bash
.venv/bin/python -m data_service.alpaca read --symbol NFLX --start 2025-11-14 --end 2025-11-17 --timeframe 5m
```

- 默认以 `--end` 为股本基准，`--basis` 可指定不早于结束日的日期。按美东交易日 d 到基准 B 之间 `d < 执行日 ≤ B` 的事件复权。只用 Massive 的 `splits.json` 和[既有算法](massive.md#原始数据与复权)，行情全来自 Alpaca。标记为 `torque_massive_events`，含股票股利，不含现金股息。
- 返回 `basis`、各已查交易日的价格因子 `factors` 和按时间排序的 `bars`。每根 `time` 为 UTC 起始秒，OHLC 和 VWAP 乘因子，量反向调整后按 HALF_UP 取整，成交笔数不变。成交额使用未取整量，无有效 VWAP 时留空。图表聚合须从原始量计算，不能累加取整结果。
- `missing` 为未查询日，`empty` 为已查空日。日内缺格仍须查网格。事件文件缺失或声明范围未覆盖起始日至基准日时拒绝复权，原始表仍可只读。按原代码精确匹配，不推断改名或代码复用。事件文件无法证明单股事件完整性，历史基准也不能还原当时收到的文件版本。

## 独立补数

Gemini 可为 Learn Martin 缺失的指定历史窗口自主运行下列命令，不需逐股申请。仅允许通过正式 Torque 的 [ensure](../../data_service/alpaca.py) 补库，不直接写库、不接触凭证。显式只读任务仍不采集。普通查询和选图不触发下载。

```bash
cd /Users/cyno/torque
.venv/bin/python -m data_service.alpaca ensure --symbols QS --start 2025-08-05 --end 2025-08-05 --timeframe 1m
```

`--symbols` 可列多股，日期含两端，周期为 `5m` 或 `1m`。使用已配置的 Alpaca 凭证与项目代理。只补缺失的股票日，包含中间断档。已查空的股票日也会跳过。常规补数不会刷新旧记录或检测供应商事后修订。

- **并发与断点**　CLI 和后台共用 `runtime/alpaca/write.lock`，取锁后重查覆盖。SQLite 使用 WAL。网络等待在事务外，翻完小批全部页并通过时间和 OHLC 校验后，同一事务提交原始根与覆盖。价格上下界矛盾按[统一规则](../shared/data-contracts.md#唯一共用表结构)记录到 `runtime/alpaca/invalid_ohlc.jsonl`。
- **请求预算**　[单页上限](https://docs.alpaca.markets/us/reference/stockbars)为所有股票合计 10,000 根。单日按实际网格分批，标准日 5m 最多 128 股，1m 最多 25 股。连续缺失集合相同时合并多日，给跨日扩展时段留出容量，再按日过滤。始终跟随 `next_page_token` 到末页。单个请求客户端的请求开始间隔至少 0.31 秒。
- **失败恢复**　处理报错后重跑原命令。已提交小批保留，未完成小批从头请求。成功结果中 `cached` 和 `remaining` 按股票日计，`bars`、`pages`、`empty` 只统计本次新增。复查数据时再运行 `read`，分别看未查询、查空和缺格。

## 归档边界

仅在复核明确标为 `massive_review` 的原案或旧课例时，按原引用只读 `/Users/cyno/torque-archive/massive-intraday-20261224/` 的 `review.sqlite3` 或 `scan-v2/<snapshot_id>/review/` 切片，校验清单为 `SHA256SUMS`。归档含私人复盘状态，不外发。正式服务不读取归档，不能用新源重写旧证据。
