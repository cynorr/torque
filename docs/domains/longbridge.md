# Longbridge 行情与调度

- **Backend** `data_service/longbridge/client.py` · `data_service/longbridge/realtime.py` · `data_service/longbridge/history.py` · `data_service/market.py` · `data_service/chart_cache.py`
- **Verify** `tests/test_opening_minute.py` · `tests/test_sync.py` · `tests/test_charts.py` · `tests/test_scan_quotes.py`
- **Shared** [data-contracts](../shared/data-contracts.md)

## 目标与前置条件

- Quote、SDK candle 到达即可使用，图表、名单、持仓与提醒不等待全部历史任务完成。
- 当天采用官方 SDK 实时 candle 追求时效；已闭合数据由官方历史查询持续修正。前置条件是官方历史响应中的有效 closed candle 为最终权威值。
- 所有消费者通过同一份最新数据计算，不识别 SDK/历史来源，不缓存不可失效的计算结果。历史修正按普通数值变化处理。
- 接受 SDK 在漏成交、短断线后出现暂定误差，包括尚未闭合的大周期。已知休眠/恢复重新初始化各周期起点；未识别的短断线影响在相应周期闭合后由历史查询修正。
- SQLite 是可重建的近期行情缓存，不是历史归档。每次全量查询只请求最近1000根，不分页；1000是单次请求数量，不是保存或显示上限。
- Regular 开始后的官方复权基准假定当日稳定；每个美东交易日零点后重新取得整份窗口，处理 split/adjust 变化。零点是本项目的准备时间，不是供应商承诺的最终规整时刻；新窗口验证成功前仍可查看旧缓存。

## 定位与范围

[运行快照](data-access.md#行情快照) 仅导出已有内存字段，不作为图表缓存，不新增请求或订阅，不改变选号、历史回补或盘中计算。

Monitor 完整行情覆盖 Focus、[Index](watchlist.md#index)、Schwab 当前持仓、活动订单和 Sold Today，按真实 symbol 去重，订阅 Quote、Trade 与官方 K 线。账户范围见 [Schwab](holdings.md)。提醒和 [Intraday State](intraday.md#范围与原则) 仍按原名单及账户资格计算。

Index 的 IXIC 映射到 Longbridge [.IXIC.US](https://longbridge.com/quote/.IXIC.US)，其他成员沿用美股代码。Monitor 使用双图。Scan 中，Index 选图显示日线。按住 Q 同时预览日线与当前分时周期，仅读 Longbridge 本地已收盘 K 线和指标至所选完成日，去掉开放根和当前报价。缺当日数据时提示缺口，不用代理或其他来源补齐。

正式服务订阅当前 Focus、当日候选、人工新增或置顶及无队列的保留成员 Quote。仅进入 Momentum、Other trends 或其他观察组不扩张订阅。折叠、选股及切模式都沿用同一范围。Review 名单独立于实时订阅。Focus / Index / Holdings 保留完整行情，其余成员仅 Quote。按 symbol 去重，名单变化按差集增删，切模式复用订阅和缓存。沿用官方批量订阅及快照。价格线的触发资格见 [Alert](alerts.md#创建与有效范围)。

[Research](watchlist.md#research) 浏览和离线取证不创建 SDK 上下文、不增加行情请求，不改变正式服务的订阅、选号与回补。

唯一 SDK 入口为 `data_service/longbridge/client.py`。主账号提供应用使用的报价；官方 K 线与 SDK candle 通过统一入口选择所属账号，各账号独立复用 `AsyncQuoteContext`。context 持有连接、订阅和 candle 内存，关闭网页不停止后台。账号生命周期与访问台账只维护在 [多账号文档](longbridge-accounts.md)。

Scan 常规名单日 K 与指标使用 Massive，Monitor 使用 Longbridge；两源分别存库，共用 Bar、指标与显示，不拼接、交叉验证或补缺。

### 最新报价与 Overnight

SDK配置显式启用`enable_overnight=True`，Pre、Intraday（Regular）、Post和Overnight共用现有Quote订阅、快照和连接恢复；不为扩展时段创建独立连接或回补任务。三名单 Quote 在 Regular 及非 Regular 均常驻，成员变化时按差集调整。

各时段在内存保留最后一份有效报价。`RealtimeFeed.output`统一以报价的`timestamp`选取最新值，通过`quote.latest`提供给显示层；无报价为null。不按当前时钟屏蔽旧时段，不按消息到达顺序或固定时段优先级选价；缺少新报价时继续显示最后值。来源直接保留官方`trade_session`，不推断新成交、不增加Last Post等提示。`quote.regular`和`quote.extended`保留原始分时段报价，供既有Regular指标与持仓等消费。

最新Scan日的Daily显示`quote.latest`；历史Scan不显示实时报价。Monitor双图在最新值来自Pre/Post/Overnight时显示独立价格标签，最新值为Intraday时使用图表的candle价格；Intraday顶部价格同样读取latest，不另行选价。标签颜色按报价来源，而非当前时钟，具体外观只维护在Chart UI。服务以内存报价为准，不从导出文件恢复；扩展报价不生成或更新candle、volume、指标或数据库，不参与Regular Alert/Intraday State。无新报价时不设置价格过期计时或额外恢复机制。

## 官方接口及特点

固定依赖 Longbridge Python SDK 5.0.0。官方历史查询使用 `ctx.candlesticks`，通过所属账号的行情 context 请求通道获取；实时 candle 使用同一所属 context。

| 接口 | 含义与本项目使用 |
| --- | --- |
| `ctx.subscribe(symbols, [Quote, Trade])` | 批量订阅完整范围的报价与逐笔成交；其余实时名单成员只订阅 Quote。单次最多500个symbol，没有20只分批限制。 |
| `ctx.set_on_quote(callback)` | 最新报价推送。主要字段为last_done、open/high/low、timestamp、日累计volume/turnover、trade_status、trade_session；用于最新价、ADR盘中状态、持仓估值与手动价格线。 |
| `ctx.quote(symbols)` | 批量报价快照，含Regular、prev_close和可用pre_market_quote/post_market_quote/overnight_quote。初始化补齐当前状态，此后每30秒刷新；快照不冒充推送计数。 |
| `ctx.subscribe_candlesticks(symbol, period, Intraday)` | 每次一个symbol/周期；首次返回最近最多1000根NoAdjust起点，并注册该周期持续计算。重复注册已存在的周期只返回SDK缓存。 |
| `ctx.set_on_candlestick(callback)` | `PushCandlestickMode.Realtime`下接收该周期完整OHLCV快照；既接收开放根更新，也接收闭合/换桶更新。应用用整根新值覆盖同timestamp，不累加volume。 |
| `ctx.candlesticks(symbol, period, count, ForwardAdjust, Intraday)` | 官方历史查询，count最多1000；响应可能含未闭合尾根，本项目只提交实际closed行。 |
| `ctx.unsubscribe_candlesticks(symbol, period)` | 删除SDK周期状态。显式Quote/Trade仍订阅时为本地删除，不套网络请求限速。随后重新注册才会重新取得官方起点。 |
| `ctx.unsubscribe(symbols, types)` | 移出范围时批量退订对应Quote/Trade；实际网络请求仍受公共额度约束。 |
| `ctx.static_info(symbols)` | 搜索/新增时验证ticker，不因此扩大行情订阅范围。 |

Quote / Trade是同一连接中的不同消息类型。Trade是逐笔成交，不是Bid/Ask盘口；字段包括price、volume、timestamp、trade_type、direction、trade_session，其中volume为该笔成交量。官方SDK用Trade更新原生分钟candle，用Quote更新Daily。应用直接消费SDK的candle快照。

candle包含timestamp、open/high/low/close、volume、turnover、trade_session；volume/turnover为该根截至当前收到行情的累计值。SDK datetime通过统一解析转换为Unix秒。同一账号增加分钟周期主要增加初始化请求、SDK本地计算与应用callback，不为每个周期新增连接或持续Trade网络流；各周期仍各有初始化及官方closed查询成本。

官方查询、SDK订阅与SQLite历史使用 `1d / 1m / 5m / 15m / 30m`。SDK初始化只使用属于当前美东日期的全部有效candle，保留当天已结束根与开放根；此前的NoAdjust行不进入显示或数据库。历史库采用ForwardAdjust，当前日SDK原始值与其直接连接显示，不二次复权。SDK `is_confirmed`不决定SQLite提交。

官方参考：[Overnight配置](https://open.longbridge.com/docs/qa/broker#q7-enable-overnight-quote-in-openapi-sdk)、[批量订阅](https://open.longbridge.com/docs/quote/subscribe/subscribe)、[报价快照](https://open.longbridge.com/docs/quote/pull/quote)、[逐笔成交推送](https://open.longbridge.com/docs/quote/push/trade)、[最近K线](https://open.longbridge.com/docs/quote/pull/candlestick)、[Python SDK](https://longbridge.github.io/openapi/python/reference_all/)、[SDK 5.0.0 初始化/合并/恢复源码](https://github.com/longbridge/openapi/blob/v5.0.0/rust/src/quote/core.rs)。

## 统一读取与下游计算

原生周期的 closed 缓存依赖 store 版本、SDK 已结束序列版本及当前闭合目标。整点 1h 依赖 30m 版本与整点边界。`/v1/bars` 读取合并结果，`/v1/readiness` 只检查官方历史任务。

内存 `ChartCache.live[(symbol, period)][timestamp]` 保存当天SDK序列；SQLite保存官方closed。统一读取按以下顺序合并：

1. 放入当天已经结束的SDK根。
2. 用 `store.window` 返回的 SQLite 同周期历史覆盖相同 timestamp。
3. 按timestamp排序，当前开放根独立作为active，来自该周期SDK。

不维护逐根source/final标记。后到SDK包只改内存，读取时仍由数据库自然覆盖，不能把权威值改回去。SDK仅更新open时复用closed指标；SDK换桶、历史修正或替换导致最终closed序列变化时递增图表revision，重建该周期指标及volume参考。最终序列未变不重发历史。

到达原生周期闭合边界时，刚结束的 SDK 根进入 closed；下一根开放值到达后即追加，官方历史随后修正。全量请求先准备新数据，再一次替换，等待期间保持已有图表、报价和有效盘中数值。

图表五日成交额比较、CumVol / LocalVol、EMA与ADR历史基准各自使用相应周期的合并结果。ADR当天开高低及最新价直接取Regular Quote；Daily图和EMA preview使用SDK Daily。Quote中非零有限的open/high/low保留为日内字段，允许沿用同一美东日期已有值，不跨日继承；同时间戳快照不覆盖已有推送字段。

SDK推送、Quote或官方历史提交后立即调用既有盘中计算；秒级tick负责时间进度变化。ADR价格状态与两种量比独立就绪，缺ADR不阻塞分钟量，缺分钟量也不阻塞价格。volume区间仅计算标量，不生成K线。ADR样本截止昨天，相关历史revision变化时重算；不得永久缓存旧基准。临时缺少新根时保留上一份有效状态，首份数据缺失仍为空，不填零。

下游不区分数据来源，修正按现有规则重新计算数值、Badge与判断；In Play位置仍遵循既有5m稳定排序要求。手动价格线继续仅由Regular Quote判断，不用历史close替代最新价；已Triggered状态不撤销。新增、已知恢复后仍按既有规则静默建立首状态，不回放断线期间穿越；历史修正自身不另建通知或补报机制。

### 开盘 1m

Monitor 完整行情范围按 XNYS 开盘后 60 分钟采集原生 1m。盘前沿用 SDK 注册和官方前复权 1000 根初始化，保留前几日常规时段数据供均线计算。1m 独立于下文四个常驻周期的就绪和重试逻辑，不参与量比、排名或报警判断。

- 每分钟边界先显示 SDK 已结束根，+2 秒起分账号修正，含第 5、10、15 分钟。每次取最近 5 根，容纳开放根及最多 4 根已结束数据。缺目标仍提交同批有效闭合根，保留真实缺口。盘前初始化失败每 5 分钟重试，初始化警告只显示在 1m 图。增量失败不密集重试或自动升级全量，下一分钟替换未发任务。同日重启或已知恢复时，超过增量覆盖范围才重新初始化。
- 每轮按 Monitor 双边报价和 In Play 排名排序。当前选中优先，其后为价差合格的 Pinned、In Play、其他 Focus 和 Index，再到价差未知、超过 0.5% 的 Focus，最后是余仓和未回归 Focus 的账户行。活动 Entry 与已回归 Focus 的清仓股按候选排序。所有候选都缺有效价差时沿用原分组优先级。选中可即时改变，价差只影响顺序。至首个 15m 闭合（含），前三组逐股先 5m 后 1m，其他 1m 排在常驻周期增量之后。此后全部 1m 都让位于常驻周期增量。
- 截至开盘后第 60 分钟退订 1m，已送达的迟到 SDK 包和最后一次官方修正均按根的起点过滤，保留 10:29，排除 10:30。此后仅回看缓存，重启、唤醒、新增或选图均不补订。不保证稀疏成交、断线或失败时凑齐 60 根。

### 整点 1h

- Monitor 的 `1h` 由 `ChartCache` 从合并后的 `30m` 在内存生成。按 XNYS 的纽约时间切分 Regular。首根 `09:30–10:00`，之后 `10:00–11:00`、`11:00–12:00`，以此类推，到实际收盘为止。各根使用实际时段的成交量和成交额。
- 取第一根的 open、最后一根的 close、区间最高 high 与最低 low，股数和成交额分别求和。任一组成根缺成交额时，该 `1h` 成交额为空。闭合的 `1h` 需要覆盖其整个区间，缺失的组成根沿用 `30m` 回补。
- 开放根随 SDK `30m` 快照更新。整点第一条有效快照即可显示；半点换根时保留已结束的前半小时，后半小时的快照到达即合并到同一根。当前小时若缺已结束的前半小时，等该根可用后再生成完整口径的数据。官方 `30m` 修正会更新受影响的 `1h` 和图表指标。
- `1h` 与 `30m` 共用历史窗口和就绪状态，图表均线及五日成交额比较使用整点 `1h`。CumVol / LocalVol 的取数规则见 [Intraday State](intraday.md#cumvol全天同进度累计量比)。

## 缓存、校验与替换

[Monitor 行情库](data-access.md#按任务查文件) 使用[共用 Bar 表](../shared/data-contracts.md#唯一共用表结构)。`batches`保存最新成功请求日期、时间、数量和rejected诊断。每个symbol/周期独立恢复：`session[0]`判断本交易日整窗是否准备过，数据库该周期的`MAX(ts)`表示已权威确认的最新closed起点；`as_of`仅记录请求时间。不引入另一份水位、逐根来源标记或全局“今天已拉取”开关。SDK暂定行不参与判断历史是否已修复。

常驻周期全量count1000响应先校验、确认最新应closed目标有效且存在，再用一次SQLite提交删除并替换该symbol/周期整份旧窗口；失败保留旧值。正常增量count2覆盖/追加closed行，仅应用于同一交易日已成功初始化的窗口。盘中自然增长超过1000根无需处理；下一次全量成功后直接用新响应替换，不裁剪、分页或管理旧历史。

Regular时间网格由XNYS决定，包含DST、提前收盘与尾根。OHLC须正数且有限，volume须非负整数，turnover可为空；仅OHLC上下界矛盾保留官方值，追加`invalid_ohlc.jsonl`，不修正、不告警、不重试。非法时间戳、非Regular、非法价格/volume及同响应重复timestamp均拒绝；重复timestamp不任选一条。保留有效行并在当前batch记录rejected；常驻周期最新closed目标缺失则整次请求失败。窗口内部允许短历史和缺口，不造零根、不用其他周期补K线。字段统一见 [Bar契约](../shared/data-contracts.md)。

## 初始化、分级与恢复

| 时机 | 官方历史窗口 | SDK实时路径 |
| --- | --- | --- |
| 启动/重启 | 恢复每个symbol/周期的同日成功批次；仅补缺少的closed边界，无同日批次才count1000 | 先批量订阅Quote/Trade并取快照；依优先级初始化SDK周期，Quote回调持续工作 |
| 成员新加入/重新加入 | 同一恢复规则；可复用同日留存缓存 | 差集增加Quote/Trade和原生周期订阅 |
| 新美东交易日零点后 | 四个原生周期整窗刷新，逐周期成功后替换隔日窗口 | 清理应用内隔日SDK序列，保留底层连接和注册 |
| Regular开盘瞬间 | 已准备的窗口继续使用，不触发额外全量刷新 | 不退订、不清空、不重建连接；直接处理首批实时消息 |
| 已知休眠/调度跳跃超过30秒 | 按交易日及各周期实际closed边界补缺；同日成功在途请求可继续使用 | 保留Quote/Trade、callback和context；各周期先本地退订再注册，取得新起点后替换旧SDK序列 |
| 应用级重连 | 同一边界检查，按实际缺口补齐 | 在既有连接生命周期重新订阅；失败清理不了时释放context再建 |
| 单请求失败、缺目标、错过多个边界 | 对应周期count1000回补 | 维持其他已有行情 |
| 移出完整范围 | 取消该symbol任务，不主动追删磁盘数据 | 删除SDK序列/注册；仍在三名单时保留Quote-only，否则批量退订 |

现有调度器持续比较美东交易日；服务已运行且未休眠时到零点自动准备，开机或服务重启立即检查，真实休眠后由调度跳跃恢复检查。锁屏本身无需监听：进程仍运行就照常处理，实际休眠则唤醒后处理。不新增解锁事件、定时服务或9:25额外刷新。周末/休市沿用最近交易日，不因自然日期变化重复全量。

历史与SDK初始化都优先当前选中股票的5m、Daily及所选周期，选中1h时优先其30m来源。其余SDK先按名单顺序为每只准备5m和15m，供CumVol/LocalVol尽早使用，再初始化Daily和30m；历史先准备各股Daily与5m，再补其他周期。Quote批量建立后即可显示。SDK周期初始化在途的新推送暂存，起点返回时按timestamp覆盖合并，避免较旧起点压过已到达的新值。

SDK自动短重连会恢复底层Quote/Trade订阅，不保证补回断线逐笔成交或重取全部周期起点。应用保留开市90秒无Quote推送watchdog、30秒报价快照与调度跳跃检测。已知恢复的重新初始化可修复开放大周期；其余时段允许暂定误差，最终依靠各周期历史修正。恢复期间先保留应用显示，再逐周期交替替换，不全局清空。

首次连接等待显示 `CONNECTING`。确认断线后，重试过程保持 `DISCONNECTED`，直到已有的 Quote 连接与快照检查通过。

无缓存时每个symbol的常驻周期全量初始化为四次官方历史查询加四次SDK起点请求，另有批量订阅/快照及SDK证券信息、连接请求。同日重启重新取得SDK起点，跳过closed目标未变化的历史请求；已知恢复也只补实际缺少的历史。本地candle删除不计入网络10次/秒额度。

## 闭合刷新、失败与状态

调度器检查常驻周期的实际closed目标，每个周期在自身闭合后2秒请求。正常补一根使用count2；同日重启或恢复时，目标相同则跳过，缺多根则count1000。请求可跨盘前→Regular完成，同一交易日照常提交；跨交易日响应丢弃并重新排队。

各账号的实际网络请求预算独立，统一由 [多账号文档](longbridge-accounts.md) 定义，保留选中股票与SDK请求额度。同一历史任务不重复在途；优先处理closed修正，其次初始化。限制见 [官方文档](https://open.longbridge.cn/zh-CN/docs)。

常驻周期历史失败首次最多重试三次，间隔2/5/10秒；耗尽显示错误，下一实际5m收盘后2秒启动最多三次的新轮次。当前其他有效数据继续使用。SDK周期订阅失败独立记录，并由既有30秒循环重试；Quote成功不清除candle错误。个别无法订阅symbol从失败批量中单独隔离，不挡住有效成员。

Daily+5m官方窗口成功后为basic，四个官方窗口都成功后为full。Ready仅描述权威历史初始化进度。正常增量及同日刷新不撤销已成功状态；全量等待显示Refreshing，已有图表/数值持续可用。新交易日重新确认官方窗口。历史拒绝行、SDK错误和耗尽失败另行显示。图表选择、GET及诊断只读，不触发下载。

## 已确认的供应商数据特性

Daily / Quote日累计量与分钟量口径不同，两者各自与相同口径的历史比较。供应商内部成交分类差额未确认。

SDK在桶中途初始化时，盘中股数可能和最终官方 closed 有差异。用官方闭合值修正统一序列。

## 同步与提交

`service.sync[(symbol, timeframe)]` 是唯一历史任务记录；启动及成员加入从同日成功batch与`store.latest`恢复complete和权威closed目标，scheduler只补实际缺少的闭合边界。水位仅查SQLite，不读含SDK暂定行的ChartCache。新交易日由现有scheduler零点后整窗准备，Regular开盘不重建订阅；没有9:25额外刷新或解锁监听。恢复复用同一检查，同日成功在途结果不重复排队，跨日新要求不能被旧结果抹掉。reconcile复用调度器，任务完成或本轮耗尽即退出；GET不改变任务。

`downloader.fetch`请求前后只核对交易日，允许跨盘前/Regular；按周期校验闭合范围及每根结构后提交。`store.upsert(replace=True)`在一次SQLite事务内替换单symbol/周期旧窗口，增量按主键覆盖。bars只含官方closed；batches记录成功请求日期、时间、数量与拒绝行。数据库采用WAL/NORMAL，不裁剪行数或管理旧历史。

图表 `status` 提供 `stage`、`refreshing`、诊断用 `errors` 与按原始周期的简短 `warnings`。名单行只投影成员、展示所需报价和名单字段。列表消息携带 `quote_health` 和按 symbol 的 `quote_warnings`，最新 Scan 与 Monitor 使用同一份报价状态。K 线检查由所选图表和显式诊断接口读取。前端在 `warnings.ts` 共用胶囊与详情交互。附加资料在现有消息中提供缓存过期状态，当前 Scan 财报覆盖在列表消息中提供。Schwab 快照投影读取既有刷新失败状态，订单接口契约由 [Schwab](orders.md#风控与写入契约) 维护。显示规则见 [Warning](../shared/ui-primitives.md#warning)。

## 实时序列与恢复

`RealtimeFeed`在主context注册Quote callback；LongbridgeClient把各所属context的candle统一派发至同一asyncio loop，检查所属context、回调代次和当前范围。Quote/Trade和快照按批建立；`candle_subscribed`、`candle_errors`分别管理周期注册与错误。MarketService提供初始化优先级，规则只在Longbridge数据要求维护。

`subscribe_candlesticks`返回的序列及callback统一以list送入`MarketService.apply_candles`，由`longbridge.history.parse_candle`复用Bar校验；只接收当天有效行。初始化期间用短暂字典接住新推送，返回时按timestamp覆盖起点。全量起点成功后替换该SDK窗口，普通push覆盖单根；volume始终覆盖。NoAdjust隔日行不进入应用缓存，SDK confirmed不写SQLite。

`MarketService.recover`重置报警比较起点、核对历史closed边界并唤醒既有RealtimeFeed循环。循环逐周期本地退订再注册，期间不关闭Quote/Trade或callback，保留已有应用数据直至新起点到达。真正连接失败才进入disconnect/connect；connect的on_reset重置比较起点，on_reconnect只检查历史任务，避免递归恢复。实际网络请求经过所属账号的LongbridgeClient限流，本地candle删除不消耗请求额度；副账号最后一个周期移除后，经过该账号预算退订底层Quote/Trade。
