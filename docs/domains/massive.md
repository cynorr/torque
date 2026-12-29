# Massive 日线、复权与筛选

- **Backend** `data_service/massive/pipeline.py` · `data_service/massive/build.py` · `data_service/massive/splits.py` · `data_service/scan.py` · `data_service/additional_info/etfs.py` · `data_service/features/screening.py` · `data_service/features/snapshot.py`
- **Verify** `tests/test_massive_pipeline.py` · `tests/test_massive_incremental_build.py` · `tests/test_massive_screening.py` · `tests/test_symbol_directory.py`
- **Shared** [data-contracts](../shared/data-contracts.md)

[离线研究](research.md) 读取已发布的日线，日内图使用 Alpaca SIP。复用基础门槛和排名算子，独立榜单不参与 Scan 分类、特征范围或下载调度。

## 独立配置与处理顺序

[ADR、MDV 和 RFL 口径](../shared/data-contracts.md#唯一指标口径)共用。候选条件集中在 [config/scan.json](../../config/scan.json)，每次生成直接重读。修改配置/目录后通过命令行主动重算，操作见 [Massive 操作](../shared/runtime.md#massive-操作)；不跟踪配置/目录版本，不自动重算。配置错误直接报错。

要求目标日有记录，历史根数和收盘价门槛共用。历史资格按实际已完成日 K 计数，停牌、缺数或未来记录不增加样本。校验见[共用 Bar](../shared/data-contracts.md)。ADR20 与 MDV20 均按证券自身计算，等于门槛即通过。

| 人工 Scan 范围 | scan.json 门槛 | candidate |
| --- | --- | --- |
| 目录确认的非 ETF | 顶层 | 全池计算后取 [Setups](filters.md#维护规则)，其他合格股票保留在可检索分组 |
| 普通行业及主题 ETF | `etf` | 独立基础门槛后再验[趋势及两期正涨幅](../../planning/manual-scan/development.md#组合表) |
| 正向每日杠杆行业及单股 ETF | `leveraged_etf` | 独立基础门槛后再验[趋势及两期正涨幅](../../planning/manual-scan/development.md#组合表) |

股票净涨幅按各期连续历史分别排全市场和合格池两榜，RFL 排名只看合格股票。每日截面需同时匹配行情修订和规则版本。ETF 计算 RFL 数值，股票榜名次留空。两路合并后共用完整特征、Tag 和[名单去重](watchlist.md#每日规则)。淘汰或去重均不重新排名、补位。[Research](research.md) 的基础池和推荐权限独立。

### 人工 Scan ETF 白名单

[config/etfs.json](../../config/etfs.json) 是静态身份和[展示资料](additional-info.md#定位)的唯一来源，进程启动时加载。核对发行方的产品、基准、每日目标和美股常规时段可交易性，保留来源及核验日期。普通产品按行业或主题覆盖，同赛道可保留基准和敞口有实质差异的产品。成交暂低交给每日门槛。排除反向、ETN、直接商品或期货、加密资产、复杂收益结构、主要市场时段严重错位和身份不明的产品。

杠杆产品每个底层只留一个正向包装。`underlying` 指正股或跟踪同一基准的普通 ETF。行业相近不能代替同基准，例如 SOXL 对应 SOXX，SMH 单独判断。每日还须由下方证券目录确认产品及底层类型，缺失或冲突不自动准入。

## Nasdaq Trader ETF 筛查目录

免费官方文件：[nasdaqlisted.txt](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt)、[otherlisted.txt](https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt)。字段含义以 [Symbol Directory Definitions](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) 为准，ETF 使用官方 Y/N 字段，不依靠名称猜测。

[独立维护命令](../shared/runtime.md#massive-操作)中的 `pull_symbol_directory.py`只获取这两个文本文件，各请求一次；也可用成对的 `--nasdaq-file` / `--other-file` 导入本地原文。使用项目共用代理，网络失败直接报错。解析必要表头、每行字段数、ETF Y/N、重复证券和最后 File Creation Time，两文件有效才写[证券目录](data-access.md#按任务查文件)。不读取 Massive 凭证，不查询券商。

缓存是普通 JSON，使用 `.US` 标识；Nasdaq 使用 Symbol，其他交易所使用 ACT Symbol，不增加协议别名转换。只保存官方 ETF 布尔标记，不保存或提供 Security Name；公司资料由独立 [Additional Info](additional-info.md) 维护。下载 UTC 时间和文件创建时间仅供查看，不参与规则版本判断。少数供应商符号不匹配时，扫描不接纳未确认类别，不推测映射。

Scan 特征阶段读取本地目录。目录不存在或损坏时，该阶段报告错误并保留旧截面，提示运行独立脚本。Daily 和 split 仍可准备。目录手动更新，历史扫描重算也使用当前目录。GET 仅读取。

Grouped Daily 仍是一份全市场响应，ETF 筛选节省本地扫描计算；免费目录避免额外使用 Massive 证券资料接口和带宽。已经保存的原始 Daily 不删除或按筛选结果改写。

## 排名与特征

股票榜并列时按 symbol 稳定顺序 `rank(method=first)`。非 ETF 沿用原目录范围，不另加权证、优先股或 Test Issue 分类。门槛只决定自动候选，不改变持仓和实时订阅规则。

### 名单完整特征范围

本节为行情形态特征范围。财报日期特征由Workbench读取独立缓存后在内存名单中补入，见[List设计](filters.md#财报排除)；不进入Massive截面、构建或Ready。

完整特征计算范围为当日合格池 ∪ 当日人工 Discover ∪ Focus ∪ 有效 Hidden。自动 Excluded 是候选分类结果，不额外扩展范围。新日首次生成仅从前日名单保留 Focus 和未到期 Hidden；同日重算纳入当日人工 Discover。过期 Hidden 和历史机器 Excluded 非候选不再计算。搜索新增仅本地补齐该股完整特征，不重跑排名；新日不继承人工 Discover。保留的 Focus/Hidden 即使未通过基础资格，仍使用截至扫描日的本地历史计算均线、ATR、结构事实、三期净涨幅和 RFL。

继承名单不另行排名。已参加候选筛选的成员保留该阶段产生的全市场名次；未参加排名的成员名次保持空缺。补全完整特征和 RFL 数值不改变 `eligible`、`candidate` 或已有名次，也不沿用昨日的特征结论。Hidden 的屏蔽期限只影响名单规则判断，不减少特征计算范围；数据不足的字段继续保留缺失，不编造历史或据此判为 Broken。

## 原始数据与复权

[每日原始文件](data-access.md#其他本地资料)保存 grouped Daily 的 `adjusted=false&include_otc=false` 原始响应，累积保留，有效已有文件不覆盖。首次按两年交易日获取；以后仅补最近 14 个自然日范围内缺失的文件。目标使用下文的统一成熟日。

Grouped Daily 接受 `status=OK` 或 `DELAYED`；`DELAYED` 是延迟数据标记，不作为请求失败。下载和本地读取共用相同校验，仍必须为 `adjusted=false`，结果数量、交易日期、必要字段与数值校验保持不变；原始响应保留供应商状态，不改写为 OK。

[拆股文件](data-access.md#其他本地资料)以 Daily 的同一成熟交易日为目标；本地覆盖包含目标日及向前两年窗口时跳过，周末/休市日不重复获取。需要获取时完整分页覆盖目标交易日向前两年窗口，替换该窗口记录并保留更早历史；核对覆盖、比例与唯一 ID 后才原子发布。不得根据候选列表缩减拆股覆盖。Scan 和 Review 共用这份拆股记录。

在执行日前，价格及 VWAP 乘累计 `split_from/split_to`，成交量除该因子后用 Decimal ROUND_HALF_UP 转为 SQLite 非负整数。turnover 仅由可靠同根 VWAP × 未取整的复权量得到，否则 NULL；MDV使用此金额，不再采用 close×整数 volume。Daily 保留 Massive 的供应商时段口径，metadata 写 `session=massive_daily`，不宣称仅 regular。与 Longbridge 不拼接历史或交叉校验，读库/计算/显示不再二次复权。

## SQLite 增量与全量重建

正式产物是 [Massive 日线库](data-access.md#按任务查文件)，不建立 bars.parquet。metadata只保存已消费文件的大小/mtime清单、实际split结果摘要、完成日及既有行情口径。普通新日只解析并追加新文件；已有文件和split结果未变时不重新处理历史。

任何已消费文件变化、移除、插入较早日期，或实际split结果变化，都删除派生SQLite，重新merge截至目标日的全部raw。缺少上述清单的旧库也直接重建，不维护迁移框架或逐ticker修复。每ticker最多1000根，允许短历史，不补造日期。

使用SQLite普通批量写入及commit，不增加事务协调、失败回滚机制、临时库原子替换、输入竞态检查或读端并发快照。写入失败直接报错，删除不完整SQLite；下次运行全量重建，原始JSON保留。读取期间若库不可用，显示错误，不另加查询兜底或旧库恢复逻辑。

metadata最终写completed_date、input_revision、split_adjusted、half_up、source、session及turnover口径。只有明确完成日是完成状态，不从MAX(ts)推断。

## 成熟日与调度

Scan 和 Review 共用 `config/scan.json` 的 `massive.ready_at_et`。到达门槛后按 XNYS 交易日历采用最新完成日。周末和休市日沿用上个交易日。

正式服务启动、成熟交易日变化和手动 Refresh 共用 `Workbench.start_massive`，目标日由 `daily.target_date` 决定，依次准备 Daily → split → bars → features。已完成的阶段跳过。日线发布后即可读取，证券目录与筛选配置在特征阶段检查。拆股就绪后，[Review](review.md) 独立准备 Alpaca 分时。普通 CLI 使用相同流程，`massive --force` 重新下载拆股并计算特征，保留原始 Daily。

Massive 请求开始至少间隔 15 秒。网络错误、429 和 5xx 按 2/5/10 秒退避，至多四次，同时遵守请求间隔。其他请求或本地错误直接报告。Alpaca 限速独立。

[进度文件](data-access.md#其他本地资料)按 daily、splits、bars、features 记录状态。失败显示错误；同日保留人工状态，新日只继承Focus和有效Hidden，机器Excluded不作为持久成员保存。切页、选图及GET均不下载。

## 发布与重算

每步只保留单只历史与全市场标量，避免全市场历史fetchall；读到的bar均验证闭合/结构。checked_history复用Bar.validate，OHLC范围矛盾保留原值；后续阶段仅为上一窗口起点之前的矛盾追加日志，避免一次生成内重叠窗口重复记录。阶段耗时和证券/候选数量写普通日志，不新增指标持久化或性能框架。全日生成继续在现有asyncio.to_thread中执行，不阻塞HTTP/WS事件循环。

latest_completed_date只读取上游metadata.completed_date，禁止用MAX(ts)回退推断；缺少完成日则失败并保留原状态。CLI scan未传--date、页面Refresh未传date时用该完成日，build_day继续拒绝未收盘日或无当日bar。成功后同步publish_day、reload workspace并明确选中新生成日期，首次才创建workspace。相同日期重算不重新继承；生成失败释放busy并保留原日期/名单。离线scan和serve共用runtime单实例锁，运行中的生成通过POST /v1/scan。

只保存days/D/scan.json一份截面，不保存逐根指标序列或Parquet。Scan板只传三列表实际成员，snapshot按mtime缓存，前一候选与图表按日期缓存；重算/修订清缓存。run_id在模式/日期/生成变化时更新，WS据此重发完整历史；UI保留mode/request_id/socket身份检查。Scan 没有实时 active 或 Ready 实时状态。日内图独立读取 [Alpaca](alpaca.md)。Workbench.scan_quote只读同一RealtimeFeed.output，最新Scan日与Monitor共用quote.latest；历史日期返回latest=null，行情K线revision不变也随WS更新报价。Panel复用一个价格轴标签，有最新报价时隐藏原closed价标签；报价选择与外观分别见Longbridge数据要求和Chart UI。

build.py保留input_revision/metadata/build入口。metadata.raw_files保存已消费文件大小/mtime，split_revision保存实际split结果摘要。旧文件清单匹配且只有较新日期、split结果未变时直接追加；已有raw修订/移除、补入较早日或split结果变化时，删除SQLite后merge全部raw。旧库没有清单也直接重建。使用普通批量写入和commit，不增加事务协调、读快照、逐ticker修复、版本迁移或输入竞态校验。写入失败删除派生库并报错，下次运行重建；原始JSON始终保留。普通日志只记录模式、处理文件数、证券数和耗时。
