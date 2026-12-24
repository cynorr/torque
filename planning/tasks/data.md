# D｜Torque 共用离线行情

**2026-12-24**　已实现独立 [Alpaca SIP 补数](../../docs/domains/data-access.md#alpaca-历史分时)，含 1m、5m、增量和按小批恢复，已支持按 Massive 公司行动只读复权。Scan 已接入 [Alpaca 日内图](../../docs/shared/chart-history.md)，Review 暂用 Massive。

## 已确定的边界

- **Torque 是唯一行情存放处。** 正式根为 `/Users/cyno/torque/runtime/`，Alpaca 固定写入其下的 `alpaca/bars.sqlite3`。所有 worktree 和 Learn Martin 读同一份正式数据，SQLite 用 `mode=ro`。禁止跨项目或跨工作树复制、同步行情库、切片和行情缓存。Learn Martin 只保存课件、分析、结论和可复算的引用。找不到库先核对正式路径。
- **一条序列一个来源。** Scan 日线、选股和排名继续用 Massive。Scan 与 Learn Martin 新增日内历史共用 Alpaca SIP。日线和日内独立计算，从预热到截止各自固定来源、时段和复权基准。禁止跨源拼接行情、补缺或切换 feed。Longbridge 与 Massive 不交叉验证。
- **目标是统一离线日内行情。** Alpaca 建库并验收通过后，Review 整体切到同一份 Alpaca 5m，退役 Massive 日内采集和存储。切换前 Review 继续使用 Massive。Massive Daily 与拆股文件保留，Monitor 仍用 Longbridge。

## 补数边界

[命令与 Gemini 权限](../../docs/domains/data-access.md#alpaca-历史分时)适用于正式 Torque。调用者决定股票、ET 日期和原生周期，采集器不感知调用者或业务模式。[SIP 请求与校验](../../data_service/alpaca_sip.py)由原有研究快照和新库共用。旧 split 快照留在原处，不导入 raw 或重复复权。

## 原始库与复权

- **同库分表。** `raw_5m` 供 Scan、迁移后的 Review 和分析共用，`raw_1m` 仅供分析按需补整日。两表分别按原代码和 UTC 起点保存 OHLC、原始量、VWAP 和笔数。只增不改，退榜不删除。共享 `coverage` 按股票、原生周期和 ET 交易日记录查询完成及 `received_at`，不逐根重复存接收时间。1m 和 5m 互不算作对方的覆盖。
- **只取已结束的 Regular。** 固定 `feed=sip`、`adjustment=raw`、`asof=-`。[PERIODS](../../data_service/calendar.py) 已支持 1m 供网格和 Bar 校验使用，保持 PHASES、INTRADAY 及生产周期不变。读取时复权，不落派生周期或指标表。
- **共用一份公司行动。** [复权读取](../../docs/domains/data-access.md#alpaca-历史分时)使用 Massive 的拆股文件及算子，Alpaca 只提供原始行情。证券身份有歧义时不作跨日判断。

## 增量与中断恢复

1. **先锁再查。** 复用现有 `fcntl.flock` 做法，单独锁定 `runtime/alpaca/write.lock`。CLI 和后台共用此锁，取得后重新查覆盖。SQLite 用 WAL，网络等待不占数据库事务或正式服务锁。
2. **只补缺日。** 复用 Massive Review [缺口计算](../../data_service/review.py#L39)的思路，用交易日历按股票和周期从目标交易日扣除已覆盖日，包含中间断档。按日存覆盖后直接做集合差，无需另存合并区间或下载队列。
3. **小批提交。** 单日按 10,000 根除以当日网格数向下取整，标准日 5m 每批 128 股、1m 每批 25 股，半日按实际时长计算。连续交易日缺失股票集合相同时合并请求，首日预算 390 分钟，跨日每增加一天预算 960 分钟（含盘前盘后）。逐日按实际开闭市过滤，仍翻至末页。单股 500 个连续交易日的 5m 分 10 批，页数以实际返回为准。
4. **覆盖即断点。** 借鉴 Review [数据与进度同事务提交](../../data_service/review.py#L312)。一批翻完并完成时间、OHLC 校验和异常记录后，短事务提交 raw 与逐股覆盖。中断或失败不记该批完成，重跑原命令只重取未完成小批，不保存分页游标。已查空也记覆盖，缺格不补零、不前填。重复命中零请求，普通补数不会自动发现上游事后更正。

复用日历、Bar 校验和[聚合算法](../../data_service/intraday_history.py)，保留 Alpaca 自身的分页和限速。无需多供应商框架、调用者鉴权、常驻服务或多版本行情库。

## 调用方如何使用

**Scan**　日线 features 发布后，由 Scan 在后台异步调用同一 `ensure`，补齐 Discover ∪ Focus 截至扫描日 T 的最近 50 个交易日 5m。日线按原 21:00 ET 门槛独立发布，不等补数，失败不影响排名或名单。历史图只显示至 T 收盘，标明实际截止和缺口。

**Scan 和 Review**　只从原生 5m 聚合 15m、30m 和整点 1h，首个小时格为 09:30–10:00 ET。标准日四周期分别为 78、26、13、7 根。近期 50 日理论有 347 个小时格，够[首屏 256 根](../../docs/shared/chart-history.md)及 SMA65 的 64 根预热，实际不足则标缺。50 日是 Scan 首次准备深度，Review 沿用自己的历史范围。

**Learn Martin**　普查读 Massive 日线。日内结构按需取 5m，通常向前 20–50 个交易日或回溯至锚点。开盘触发、止损或 5m 内顺序有争议时才取目标日整天 1m，预热不足再补前序。分析端自行选择均线和分桶，不改变数据源或生产指标。题面按闭合时间裁剪，不读当天最终日 K 或后续结果。

按[交接表](../DECISIONS.md#codex-与-gemini-如何交接)记录课程引用、代码、来源、周期、窗口、可见截止、缺格、复权基准与所用因子、Daily `input_revision`。版本不同要标记，版本号只能发现差异，不能还原已重建的日线。

| [课例](cases.md) | 本机已核实 | 首次交接与边界 |
|---|---|---|
| martin.crcl · 7275–7492 秒 · 2025-08-12 | Massive 日线 06-05 至 08-11 共 46 根。Review 全天 5m 为 78/78 | 09:55 ET 只给 09:30 起五根闭合 5m，末根高 173.9696，开盘累计 VWAP 约 178.97。09:55 起始根到 10:00 才能揭晓，根内顺序未知 |
| martin.qs · 6940–7195 秒 · 2025-08-05 | 截至 08-04 有 266 根日线。Review 当日无覆盖，Alpaca 原始 1m 已有 390/390 根 | 先看 09:30–10:30 ET，保留开盘前序，逐根揭晓。若比较 5m，从完整 1m 窗口派生。缺前序无法认定首次，1m 也不能推断根内顺序或实际成交 |

## Review 切换与 Massive 日内退役

1. 先建 Alpaca 库，验证旧日、近期、半日及拆股窗口，覆盖 1m/5m、跨页、中断重跑和重复命中。按 [Review](../../docs/domains/review.md) 的 Trades、Focus、Unclassified 实际需求补齐历史。
2. 切换前用固定样本分别核对新旧结果的时段、网格、缺格、复权单位、聚合边界及成交标记落点。记录并解释行情差异，不要求不同供应商逐根数值相等。关键差异未解决前维持原来源，禁止混用两库补洞。
3. 验收通过后一次切换 Review 全部日内读取与补数，移除 Massive 分时请求、调度、写入及相关表依赖。先处理 v0.5 和旧课例的原证据引用，不能用新源冒充原证据。保留成交标记、人工状态和搜索记录，不能整库删除 Review。清理前备份并验证可恢复，不可逆丢弃原始记录须另获明确授权。

## 选源依据

本机截至 2026-12-23，Scan 21:01:35 ET 发布，Daily 输入版本前缀 `da81c1488681`。以保存的 workspace.orders 去重，对 Review.coverage 和当日 5m 网格分别计数。

| 范围 | 股票数 | 已覆盖 | 满 78 根 | 部分有根 | 无根 |
|---|---:|---:|---:|---:|---:|
| Discover | 77 | 8 | 6 | 2 | 69 |
| Focus | 51 | 51 | 32 | 19 | 0 |
| 两者并集 | 128 | 59 | 38 | 21 | 69 |

[Massive Basic](https://massive.com/pricing?product=stocks) 的历史分钟数据能满足周期要求。[当前管线](../../docs/domains/massive.md#成熟日与调度)共用 15 秒请求间隔，按每股一页计，128 股约占 32 分钟额度，已有覆盖外的 69 股约占 17 分 15 秒，分页和重试另算。两年滚动窗口下，2025 年初的未存分钟数据最先临近边界，QS 约在 2027-08 触及边界。已保存证据不随接口窗口自动失效。

[Alpaca 历史 Bars](https://docs.alpaca.markets/us/reference/stockbars) 支持多股，单页合计最多 10,000 根，128 股标准日 5m 共 9,984 根，理论可装一页，实际必须翻到末页。[个人 Basic](https://docs.alpaca.markets/us/docs/about-market-data-api) 公布历史自 2016 年起、每分钟 200 次，[免费历史 SIP](https://docs.alpaca.markets/us/docs/market-data-faq) 的请求终点须至少落后 15 分钟。已验证指定历史 SIP 窗口，未测最早可取日和速率上限。公开条件不能替代长期留存与使用许可。

**下一步**　先接入 Scan，最后按上述条件迁移 Review。涉及 L、C、E、V、S、H、F。

## 本机底数

2026-12-24 核查，截至美东已完成日 2026-12-23。用 [TradingCalendar](../../data_service/calendar.py) 对齐真实交易日和 Regular 网格。以下为覆盖审计，未判断策略表现。

| 数据 | 核查结果 | 能回答什么 |
|---|---|---|
| Massive Daily | bars 的 1d 有 616 个日期，2024-07-12 至 2026-12-23。2025-01-01 起 496 / 496 个交易日有记录 | 先扫全市场日线，2024 用作预热。逐股缺日、退市、改名、目录版本和拆股基准仍要查 |
| 近三个月 | 2026-09-24 至 12-23 的 64 个交易日有 48 份 workspace。statuses 中 focus 共 179 个代码、1,520 个股票日。Review 的 trade_markers 有 38 个成交日、56 个代码 | 熟悉样本和个人执行复盘。名单是保存结果，成交标记不能还原连续持仓或当时意图。无快照的 16 天不能算空名单 |
| Review 5m | 全库仅 190 个代码。按上述 Focus 同日同股对网格，1,101 个股票日齐、413 个部分有记录、6 个无记录 | 适合先做盲练。不能用这些被关注过的标的代表全市场，也不能把 T 的归属推断成 T 盘前决定 |
| 两批盘前原案 | 目标日 12-22 的 ATRO/CVLT/PI/RHLD 各 60/74/74/57 根，12-23 的 ATI/GKOS/HOOD/NHP/SEPN 各 78/77/0/77/58 根，标准网格均 78。除 HOOD 外 coverage 均含目标日 | 只有 1/9 满网格，8/9 被下载范围覆盖。查询完成与每格有成交要分列。按条件评估缺格影响，不能整批判失败或成功 |

复核方法：取 daily.metadata.completed_date 为上限，按 ET 转换 ts。逐个 workspace 只取保存的 Focus。以 symbol 和目标日开闭区间查 review.bars 的 5m 时间集合，与 grid(day,'5m') 比较，再查 coverage。对研究计划用 **D**，读取 runtime/scan-v2/日期/批次/research.json 的推荐，按 symbol 去重。查无成交、停牌、未下载、分页中断、关键顺序无法判断分栏。不要补零、前值填充或拿别的来源填空。

研究范围先取 2025 年起至最新完成日，2024 年用于预热。按 [E](evaluation.md) 留出日期，普查用日线，候选和对照再取日内。保留当时可见证券，标注短历史、退市和当前目录回填的限制。
