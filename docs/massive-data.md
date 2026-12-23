# Massive 数据要求

更新于 2026-12-10。本文件是 Massive 下载、证券目录、候选资格、ADR/MDV、RFL、名单完整特征和构建策略的唯一要求入口。共用 Bar 表结构见 [upstream-daily-data.md](upstream-daily-data.md)，名单生命周期见 [list-design.md](list-design.md)，图表展示见 [ui.md](ui.md)。

## 独立配置与处理顺序

候选条件集中在 [config/scan.json](../config/scan.json)，每次生成直接重读。修改配置/目录后通过命令行主动重算，操作见 [Massive 操作](../README.md#massive-操作)；不跟踪配置/目录版本，不自动重算。配置错误直接报错。

| 配置 | 当前值 | 含义 |
| --- | --- | --- |
| exclude_etfs | true | 官方目录确认非ETF；ETF与未确认类别不参与排名 |
| minimum_daily_bars | 50 | 至少50根有效、已完成日K |
| minimum_mdv20_usd | 15000000 | MDV20至少$15M |
| minimum_adr20_percent | 4 | ADR20至少4% |
| close_price_above_usd | 5 | 完成日Close严格大于$5 |
| momentum_top_n | 75 | RFL 1m/3m/6m各取Top75，OR并集 |

顺序：当日有bar → 目录确认非ETF → 历史资格 → MDV20/ADR20/Close基础过滤 → 完整合格Universe内计算RFL和排名 → Top75 OR候选 → Tag分类。只排名一次，后续Broken、Extended、Under-50、Hidden和显示Filter不重新排名或补位。沿用现有非ETF目录口径，不新增权证、优先股或Test Issue分类。保留Focus/有效Hidden的完整特征范围见下文。

“50 日”采用实际日 K 根数，目的为确保 SMA50 有样本；不是上市后的 50 个自然日，也不查询或推测 IPO 日期。停牌/缺数据按实际记录计数，未来 bar 不计入；即使名义上市已很久但本地不足 50 根，也暂不成为候选。价格正数有限、volume 非负整数、时间及闭合边界有效；仅 OHLC 上下界矛盾仍保留官方原值并记录日志，继续采用项目共用校验规则。

上述门槛只决定自动扫描候选。Focus 和有效 Hidden 继续用本地数据计算完整特征，不因未入选候选或 RFL 前75 而省略。Hidden 七天内跳过名单规则判断，仍计算特征；归属与期限见 [list-design.md](list-design.md#每日规则)。Holdings 独立，不根据扫描资格删持仓，也不扩大 Longbridge 订阅。

## Nasdaq Trader ETF 筛查目录

免费官方文件：[nasdaqlisted.txt](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt)、[otherlisted.txt](https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt)。字段含义以 [Symbol Directory Definitions](https://www.nasdaqtrader.com/Trader.aspx?id=SymbolDirDefs) 为准，ETF 使用官方 Y/N 字段，不依靠名称猜测。

独立维护命令：

```bash
.venv/bin/python scripts/pull_symbol_directory.py --runtime runtime
.venv/bin/python scripts/pull_massive.py --runtime runtime
```

首个脚本只获取这两个文本文件，各请求一次；也可用成对的 `--nasdaq-file` / `--other-file` 导入本地原文。使用项目共用代理，网络失败直接报错。解析必要表头、每行字段数、ETF Y/N、重复证券和最后 File Creation Time，两文件有效才写[证券目录](runtime-data.md#按任务查文件)。不读取 Massive 凭证，不查询券商。

缓存是普通 JSON，使用 `.US` 标识；Nasdaq 使用 Symbol，其他交易所使用 ACT Symbol，不增加协议别名转换。只保存官方 ETF 布尔标记，不保存或提供 Security Name；公司资料由独立 [Additional Info](additional-info.md) 维护。下载 UTC 时间和文件创建时间仅供查看，不参与规则版本判断。少数供应商符号不匹配时，扫描不接纳未确认类别，不推测映射。

Scan 特征阶段读取本地目录。目录不存在或损坏时，该阶段报告错误并保留旧截面，提示运行独立脚本。Daily 和 split 仍可准备。目录手动更新，历史扫描重算也使用当前目录。GET 仅读取。

Grouped Daily 仍是一份全市场响应，ETF 筛选节省本地扫描计算；免费目录避免额外使用 Massive 证券资料接口和带宽。已经保存的原始 Daily 不删除或按筛选结果改写。

## 唯一指标口径

- ADR20：最近最多 20 根实际已完成记录的 `(high-low)/low × 100` 均值，单位为百分比。
- MDV20：同一窗口的`turnover`中位数（20条时为排序后第10、11项的均值），单位 USD。金额来自同根 VWAP×未取整复权 volume；窗口内有缺失金额则 MDV20 缺失，不跳过、不向前补样本、不回退 close×volume。窗口沿用最近最多20根实际完成记录；Scan的50根历史资格确保使用20条。基础条件唯一来源为config/scan.json，Tag不可另设。
- RFL1m / 3m / 6m：分别使用最近最多 21 / 63 / 126 根实际记录的最低 low，计算 `(当日 close / 最低 low - 1) × 100`。不足完整窗口时沿用实际可用记录；候选历史资格另按上述门槛判断。
- 只对通过全部资格、价格与ADR/MDV条件的证券排名。并列按 symbol 稳定顺序 `rank(method=first)`；三个周期入选任一即成为候选。

唯一公式维护于 `indicators.py`，筛选条件维护于 `features/screening.py`。日图和 Scan 使用同一公式，不重复存逐根指标。

### 名单完整特征范围

本节为行情形态特征范围。财报日期特征由Workbench读取独立缓存后在内存名单中补入，见[List设计](list-design.md#财报排除)；不进入Massive截面、构建或Ready。

完整特征计算范围为当日候选 ∪ 当日人工 Discover ∪ Focus ∪ 有效 Hidden。自动 Excluded 是候选分类结果，不额外扩展范围。新日首次生成仅从前日名单保留 Focus 和未到期 Hidden；同日重算纳入当日人工 Discover。过期 Hidden 和历史机器 Excluded 非候选不再计算。搜索新增仅本地补齐该股完整特征，不重跑排名；新日不继承人工 Discover。保留的 Focus/Hidden 即使未通过候选资格或 RFL 前75，仍使用截至扫描日的本地历史计算均线、ATR、原子特征和三种 RFL 数值；Growth 不另建公式或字段。

继承名单不另行排名。已参加候选筛选的成员保留该阶段产生的全市场名次；未参加排名的成员名次保持空缺。补全完整特征和 RFL 数值不改变 `eligible`、`candidate` 或已有名次，也不沿用昨日的特征结论。Hidden 的屏蔽期限只影响名单规则判断，不减少特征计算范围；数据不足的字段继续保留缺失，不编造历史或据此判为 Broken。

## 原始数据与复权

[每日原始文件](runtime-data.md#其他本地资料)保存 grouped Daily 的 `adjusted=false&include_otc=false` 原始响应，累积保留，有效已有文件不覆盖。首次按两年交易日获取；以后仅补最近 14 个自然日范围内缺失的文件。目标使用下文的统一成熟日。

Grouped Daily 接受 `status=OK` 或 `DELAYED`；`DELAYED` 是延迟数据标记，不作为请求失败。下载和本地读取共用相同校验，仍必须为 `adjusted=false`，结果数量、交易日期、必要字段与数值校验保持不变；原始响应保留供应商状态，不改写为 OK。

[拆股文件](runtime-data.md#其他本地资料)以 Daily 的同一成熟交易日为目标；本地覆盖包含目标日及向前两年窗口时跳过，周末/休市日不重复获取。需要获取时完整分页覆盖目标交易日向前两年窗口，替换该窗口记录并保留更早历史；核对覆盖、比例与唯一 ID 后才原子发布。不得根据候选列表缩减拆股覆盖。Scan 和 Review 共用这份拆股记录。

在执行日前，价格及 VWAP 乘累计 `split_from/split_to`，成交量除该因子后用 Decimal ROUND_HALF_UP 转为 SQLite 非负整数。turnover 仅由可靠同根 VWAP × 未取整的复权量得到，否则 NULL；MDV使用此金额，不再采用 close×整数 volume。Daily 保留 Massive 的供应商时段口径，metadata 写 `session=massive_daily`，不宣称仅 regular。与 Longbridge 不拼接历史或交叉校验，读库/计算/显示不再二次复权。

## SQLite 增量与全量重建

正式产物是 [Massive 日线库](runtime-data.md#按任务查文件)，不建立 bars.parquet。metadata只保存已消费文件的大小/mtime清单、实际split结果摘要、完成日及既有行情口径。普通新日只解析并追加新文件；已有文件和split结果未变时不重新处理历史。

任何已消费文件变化、移除、插入较早日期，或实际split结果变化，都删除派生SQLite，重新merge截至目标日的全部raw。缺少上述清单的旧库也直接重建，不维护迁移框架或逐ticker修复。每ticker最多1000根，允许短历史，不补造日期。

使用SQLite普通批量写入及commit，不增加事务协调、失败回滚机制、临时库原子替换、输入竞态检查或读端并发快照。写入失败直接报错，删除不完整SQLite；下次运行全量重建，原始JSON保留。读取期间若库不可用，显示错误，不另加查询兜底或旧库恢复逻辑。

metadata最终写completed_date、input_revision、split_adjusted、half_up、source、session及turnover口径。只有明确完成日是完成状态，不从MAX(ts)推断。

## 成熟日与调度

Scan 和 Review 共用 `config/scan.json` 的 `massive.ready_at_et`，当前为纽约时间 21:00。到达门槛后按 XNYS 交易日历采用最新完成日。周末和休市日沿用上个交易日。

正式服务启动、成熟交易日变化和手动 Refresh 共用一份准备任务，依次准备 Daily → split → bars → features。已完成的阶段跳过。日线发布后即可读取，证券目录与筛选配置在特征阶段检查。Scan 本轮结束且拆股就绪后，Review 继续补缺口。新成熟日和手动 Scan Refresh 优先于下一页 Review 请求。Review 优先级见 [Review](review.md)。普通 CLI 使用相同流程，`massive --force` 重新下载拆股并计算特征，保留原始 Daily。

Massive 请求开始至少间隔 15 秒。网络错误、429 和 5xx 按 2/5/10 秒退避，至多四次，同时遵守请求间隔。其他请求或本地错误直接报告。Review 游标失效的恢复规则见 [Review](review.md#准备与存储)。

Review 用 5m Custom Bars 查询完整待补区间，`limit=50000` 取 API 允许的最大底层 1m 聚合数量。连续日期查询中的盘前、盘后和供应商提供的夜盘也占用额度。`next_url` 决定是否继续，恰好满额的末页正常完成。续页共用同一请求间隔。见 [Massive Custom Bars](https://massive.com/docs/rest/stocks/aggregates/custom-bars) 与 [聚合计数说明](https://massive.com/blog/aggs-api-updates)。

[进度文件](runtime-data.md#其他本地资料)按 daily、splits、bars、features 记录状态。失败显示错误；同日保留人工状态，新日只继承Focus和有效Hidden，机器Excluded不作为持久成员保存。切页、选图及GET均不下载。开发遵循 [开发准则](development-principles.md)，仅验证本次功能，优先用真实数据和现有服务。
