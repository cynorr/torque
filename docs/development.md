# 开发维护手册

更新于 2026-12-23。开发先遵循 [development-principles.md](development-principles.md)。此文件供 Codex/Claude Code 和维护者使用；产品行为以 [behavior.md](behavior.md) 为准；Longbridge 行情要求只在 [longbridge-data.md](longbridge-data.md) 维护，多账号与访问台账只在 [longbridge-accounts.md](longbridge-accounts.md) 维护，Alert 独立需求见 [alert.md](alert.md)。UI 总入口为 [ui.md](ui.md)，通用图表详细要求只在 [chart-ui.md](chart-ui.md)、持仓 UI 只在 [schwab.md](schwab.md) 维护。历史证据见 [validation.md](validation.md)。

## 文件与依赖

Python 3.12+ 从仓库根目录运行。运行及测试依赖共用 `requirements.txt`，`pyproject.toml` 管理 pytest 的收集范围和异步模式。安装和执行命令见 [README](../README.md#启动)。

数据源直接按实际规模组织：`longbridge/`集中SDK访问、实时订阅与历史处理，`massive/`包含获取、构建及准备流程。`additional_info/`同时收纳公司/财报服务和独立证券目录。Monitor与Workbench留在顶层做业务编排，共用Bar、持久化、图表缓存与网络基础也各保留一个明确模块。包入口不启动网络，不增加中间目录或旧路径转发层。

| 文件 | 唯一职责 |
| --- | --- |
| data_service/__main__.py | CLI、单实例锁、生命周期、有限运行报告 |
| workbench.py | 三个模式、共用 Massive 调度、持续行情与账户后台、名单 API |
| snapshots.py | [运行快照](#运行快照)的字段提取、定时与发布 |
| paths.py / network.py | 唯一runtime布局、共用HTTP session创建与显式代理配置；各数据源自行管理连接和额度 |
| massive/daily.py / splits.py / build.py | 原始Daily补文件、两年split覆盖、新日增量追加；输入修订或失败后从raw全量重建派生SQLite |
| massive/history.py | 读取 Massive Daily 完成日和图表，Scan 与 Review 共用版本缓存 |
| additional_info/symbol_directory.py / scripts/pull_symbol_directory.py | 独立免费Nasdaq目录获取/校验/原子发布；仅保存.US官方ETF标记，用于扫描资格 |
| massive/settings.py / config/scan.json | Massive凭证、目录定位与候选配置读取，不做自动版本跟踪 |
| massive/pipeline.py | Scan 阶段准备及 Ready 状态，Massive 共用会话、限速和请求重试 |
| massive/intraday.py / pages.py | Regular 5m 单页获取与校验，Massive 共用分页 |
| review.py | 复盘 SQLite、可续传下载与覆盖、Focus 快照投影、Schwab 成交归档和盘中版本 |
| scan.py | 完成日特征、扫描截面与名单发布 |
| features/atomic.py / screening.py / snapshot.py / events.py | 行情原子纯算子、初筛/排名、每只一次截面组装；events为不依赖数据源或存储的日期特征 |
| preferences.py / list_rules.py | Tag 用途和保存契约（含独立外观 metadata）；共享字段目录；纯匹配与自动三名单分类，外观不参与分类 |
| config.py | 当前Focus解析、统一后端凭证JSON直接取值与错误脱敏；不另做凭证类型/非空校验 |
| workspace.py | 最新日期选择、三名单归属/顺序与当日置顶、内存 JSON、同步直接写入、单个原生文件事件 watcher |
| longbridge/client.py | LongbridgeClient：账号独立context、统一K线入口、static_info、原生订阅与各账号预算 |
| longbridge/usage.py | 单份symbol/账号/最后访问时间台账；内存选号、月度归纳、后台直接保存与退出补存 |
| calendar.py | UTC/ET、XNYS、交易日与时段、官方周期闭合边界与整点 1h 网格 |
| longbridge/history.py | BarDownloader获取/转换历史并提交；HistoryValidator只读检查近期窗口；实时candle复用同一转换函数 |
| storage.py | 共用Bar及结构校验、表结构/读取、行序列化、OHLC诊断、JSON原子保存；BarStore维护官方closed、成功批次和revision |
| market.py | 每个 ticker/官方周期一份 SyncState，排序、执行、重试、恢复；API 组合 |
| longbridge/realtime.py | Quote 标准化与批量订阅、原生 candle 起点/推送、callback 代次、snapshot/watchdog与恢复 |
| chart_cache.py / indicators.py | SDK当天序列与官方closed统一读取、revision/指标缓存；唯一指标公式 |
| http_api.py | aiohttp 静态页面、诊断 HTTP、List mutation、WebSocket/Origin 校验 |
| ui/src/main.ts / types.ts | WS 选择与重连、按 symbol 保存在页面内存的 Intraday 周期、显示状态、契约 |
| data_service/chart_window.py | 从完整指标序列按根数、页或时间戳选出图表窗口 |
| ui/src/chart-history.ts / chart-viewport.ts | 按模式预读与版本合并，维护当前图表的历史页、视口及分段提交 |
| ui/src/list.ts | 统一内联搜索/新增、输入查询生命周期、置顶与拖动/快捷键移动、折叠、共用列定义和按字段更新行 |
| ui/src/scan.ts / filters.ts / tags.ts / board.ts | 日期/三列表、统一可见结果与持仓屏蔽、Tag 条件/外观草稿、分组/列定义和Scan格式化 |
| ui/src/list-controls.ts / symbol-row.ts | 共用列表导航、Section、搜索候选、Symbol 行和展开树 |
| ui/src/review.ts / review-charts.ts | Review 周分组、tab 状态、事件标记与视口 |
| ui/src/tag-appearance.ts | 内置轮廓图案、旧 Tag 外观默认值与共用 SVG 渲染 |
| scripts/build_scan_mock.py | 明确指定目录的合成日 K/截面/测试名单 |
| ui/src/chart.ts / chart-settings.ts / chart-candles.ts / daily-chart-view.ts / layout.ts | 共用图表与蜡烛渲染、Daily 固定比例与 F 预览及越界绘制、交易日联动、等宽图表组与 List 宽度 |
| simulator/market.py / server.py | 隔离历史/Quote/时钟，复用正式流程，单一网站入口 |
| scripts/live_check.py | 明确执行的有界 live 验收；临时bars库、正式访问台账及所属账号context |
| data_service/additional_info/ / scripts/pull_additional_info.py | 独立Nasdaq公司资料/财报获取、Python清理、业务SQLite/内存缓存和后台调度；先读模块AGENTS.md |
| ui/src/additional-info.ts | 附加信息选择身份校验、分类显示精简、可空字段格式化和纽约自然日倒计时；不操作图表bars |
| data_service/intraday_state/ | 独立盘中状态、规则穿越、分钟量区间/插值与离散排序等级；先读本目录AGENTS.md |
| data_service/alerts/ | 独立 Alert Engine、业务 SQLite、后台声音；先读本目录 AGENTS.md |

依赖方向为 UI → Data API → Workbench → Scan、Review 或 MarketService。MarketService调用longbridge包并组合ChartCache与盘中状态；Scan/Massive只使用共用storage、指标和特征，不从Longbridge包获取共用工具。正式data不import simulator，Scan算子不依赖SDK。pandas/numpy用于共用指标与特征；candle preview仍使用缓存标量，不逐次重建DataFrame。不增加 services 层、指标数据库或事件日志协议。

Schwab 账户字段、FIFO 历史与持仓 UI 只在 [schwab.md](schwab.md) 维护。`schwab-holdings.ts` 使用原生账户行，提供列配置、展开明细和 Total。表头、主行、明细和 Total 通过 CSS subgrid 共享列轨道。测宽时读取真实 Grid 的内在宽度，并在同一次测量中以另一时段的字段最小宽度补足预留。布局在本次 Monitor 使用期间保留已测得的最大宽度。账户成功时间独立于行情时间，前端格式化后端结果。

图表显示与交互的唯一规范见 [chart-ui.md](chart-ui.md)。三个模式共用同一个 Daily `Panel`。`chart-settings.ts` 集中维护蜡烛几何、横轴默认值和 Daily 比例。`chart-candles.ts` 用公开自定义序列绘制双图蜡烛，维护影线边缘透明度，并为盘中交易日标记提供同一份设备像素几何。`daily-chart-view.ts` 负责固定价格范围和 F。越界部分复用蜡烛渲染器和主价格区坐标，上层绘制到表头 Canvas，下层通过成交额窗格的 bottom primitive 绘制。见 [Daily setup scale](chart-ui.md#daily-setup-scale)。

chart.ts保留用户缩放与历史视口，用十字线对应bar更新OHLC和Vol，刷新不覆盖悬停值；双图联动的价格/成交量值来自鼠标所在 pane 的公开 coordinateToPrice，不取 candle close/volume。有对应时间时用 setCrosshairPosition；没有对应时间时，在相应 candles/volume series 上复用一条公开 createPriceLine 来显示水平线，恢复对应时间、离开、清空或 reset 时移除。量能计算仍只在后端。

成交额五日比较的唯一需求见 [Turnover comparison](chart-ui.md#turnover-comparison)。`calendar.previous_days` 按 candle 日期返回前五个交易日；`indicators.turnover_context / turnover_comparison` 为同周期建立金额时间槽索引及均值缓存。Monitor 在历史 revision 变化时重建，open 更新仅读取均值并计算比例；Scan Daily 复用同一函数及已有图表缓存。显示行附带 `turnover` 与 `turnover_comparison: {average: number | null, samples: number, percent: number | null}`，不改SQLite结构。chart.ts按同一时间戳选择OHLC/金额/比较结果，使用原生custom formatter显示美元刻度，tooltip保留volume。Intraday State仍直接读取原始volume，既有报警和量能排序契约不变。

`layout.ts` 从 `style.css` 读取图表最小宽度、面板间距和工作区内距，汇总工具栏与名单的最小内容宽度作为 List 默认宽度。分隔条拖动时记录手动比例，图表组按可见数量等宽分配。`main.ts` 的无修饰 R 和按钮共用 `Panel.resetLatest` 清除 F 预览并重置对应视口。Monitor 的 Intraday Reset 共用 `trade.ts` 的报价读取入口请求 REST 刷新。十字指针由实际鼠标 crosshair 事件设置 host class，原生及 primitive 的局部指针优先。

chart.ts 的 syncSeries 用公开 data/update API 比较已显示数据：相同时间序列的尾部替换/追加只更新变化项，较早官方修订用 update(row, true)。只有新窗口、时间序列变化或删除点时使用 setData；正常 closed 更新不调用滚动重定位，未知 active volume 只更新 histogram 的 whitespace，不重建 candles/MA。保持 vendor 原样。

List 显示要求见 [List UI](ui.md#list-ui)，操作规则见 [List 交互](list-interactions.md)，局部 AI 约束见 ui/src/AGENTS.md。`board.listColumns` 定义 Scan 和 Monitor Focus 列，`schwab-holdings.ts` 定义 Holdings 列。`symbol-row.ts` 共用表头、按字段名定位的单元格和 Symbol 主行。ScanControls 持有唯一 sortControl，Scan 的 Growth 列头挂载该控件，三段 RFL 用等宽 Grid 子列。ScanControls.available 屏蔽 holding_symbols，供筛选、计数、搜索、导航和单只操作使用。导航与日期使用单行 flex 布局，筛选器用两列 CSS columns。

共享语义配色的唯一代码来源为 `ui/src/palette.ts`，Chart/Alert/Tag默认值直接引用，main启动安装对应CSS变量；名称和用途只在[Color palette](ui.md#color-palette)维护。Symbol共用模板见[UI](ui.md#symbol-row-template)，不复制行绘制、波浪或默认色值。

Tag 外观 metadata 为独立的 `{icon,color,background:'transparent'|'frosted',backgroundColor}`，不从显示名称反推已保存外观，也不影响 role、filters、分类与订阅。前端只为旧偏好中缺失的外观初始化默认值，下次偏好保存持久化；后端校验内置 icon、背景枚举与六位 HEX 颜色，不接收任意 SVG/URL/CSS。列表和编辑 preview 复用 `tag-appearance.ts`，无外部图标依赖。固定展示数量不引入测宽监听。Save/Cancel 检查完整 Tag 草稿，筛选预览只检查条件变化，外观编辑使用已计算的 Tag 匹配结果。图形要求统一见 [Logo / Icon](ui.md#logo--icon)，名单排布见 [List UI](ui.md#list-ui)。

后续客户端明确包含 Android 原生 App，iOS 可能接入。迁移时以 behavior/list-design 的产品语义、本文件的接口与保存契约、ui 的设计要求为入口；保留 Tag Icon ID、外观和名单操作含义，按平台重做绘制、密度与触摸交互。Web 的 DOM/CSS/SVG 和 px 仅是当前实现参考；不提前建设移动端原生工程或通用适配层。Alert 后台声音按下节实现。

## 运行快照

正式 Workbench 随后台启动行情和 Holdings 两个独立任务，关闭时取消。切换模式复用原任务。模拟器、Scan Mock 和 `--symbols` 限定运行不发布。输出与时间口径见[本地数据索引](runtime-data.md#运行快照)。

`snapshots.py` 在事件循环中读取 `RealtimeFeed.output`、`ChartCache.forming` 和 `IntradayState.state`。持仓直接从 `SchwabService.rows(now)` 提取展示字段。两者均只用现有内存，不调用整份 `list_state`、加载历史行情或刷新上游。

[指标索引](runtime-data.md#指标索引)中的量比直接来自盘中状态。`ChartCache.cached_trade_reference` 只读与当前行情版本匹配的日线缓存。ATR 限已有的同版本、同美东日期结果。EMA 复用闭合值，有开放日 K 时仅调用一次 `preview`。导出不调用 `closed` 或 `trade_reference`，不准备历史、不填充指标缓存。

每个任务独立计算下一个整十秒，把本轮字段副本交给 `asyncio.to_thread`，复用 [atomic_json](../data_service/storage.py) 同目录写入再替换。只有该任务等待自己的写入。单次失败仅记录文件名和异常类型，保留上一份文件，下一时点继续。

## Alert 实现

需求只在 [alert.md](alert.md)，模块入口见 [alerts/AGENTS.md](../data_service/alerts/AGENTS.md)。Workbench持有AlertEngine与AlertSound，MarketService只把校验后的Regular Quote交给手动检测，把Intraday State转换交给同一notify入口；不为提醒单独创建行情context。

- [Alert 库](runtime-data.md#按任务查文件)的表由提醒模块维护。手动线共用 alerts 表与 expires_at。focus_only 表示只按 Focus 检测，其他线按 Focus/Holdings 并集检测。unread 以 symbol 为主键，保存最新 direction、level、fired_at 与 source。paused_auto 按现有服务时钟和美东日期清理。
- AlertEngine共用_clean_unread，用已有_regular_day同时校验当前时刻和fired_at是否属于同一Regular，并合并原scope清理。构造、maintain和state输出都经过此入口；跨收盘清理不等待scope_known，不改价格线，不增加期限字段、任务或Massive/Refresh依赖。
- Workbench 校验 Scan 所选 symbol 并向 AlertEngine 提交创建。AlertEngine 由既有报价入口和当前归属判断资格，退出 Focus 时清理对应 focus_only 线的比较起点。create/rearm/delete 管理同一份价格线。read(symbol) 只清未读。前端 `alerts.ts` 的显示与编辑使用发起手势的图表所显示的 symbol。
- AlertEngine.notify 是唯一报警入口。自动来源分为 Candidate ADR（Focus、Entry）、持仓 ADR 和 EMA，暂停 gate 在同一入口。手动触发将 Triggered 和未读在同一事务提交。提交成功后交给 sound.play。Intraday State 在 Candidate 首次有效状态及上行降级时调用 withdraw_focus_adr，按来源和触发档位删除失效记录。
- sound.py每次play建立独立任务，一次afplay播放完整两段WAV。beat_offsets是资源生成与播放节拍的共同来源；播放器启动后按实际本机时钟发布pulse_at，沿用现有Alert WS。playing每symbol仅输出最新任务的symbol/fired_at/pulse_at；旧任务仍可自然播放完，前端只响应当前未读fired_at的节拍。没有队列、抢占、历史或逐帧消息。退出取消任务并终止播放器；scripts/build_alert_sounds.py只用于离线准备资源。
- GET /v1/alerts 和 WS alerts 提供 revision、alerts、unread、eligible_symbols、paused_auto_symbols、scope_known、sound、error。unread 项包含 symbol、direction、level、fired_at。POST 接受 create、rearm、delete、read 和 pause_auto，pause_auto 携带 symbol 与布尔 paused。M 与共用圆形按钮调用同一操作。
- 每个WS连接把自己的asyncio.Event登记到AlertEngine.watchers；持久化或播放状态变化唤醒既有发送循环，退出移除登记。沿用同源校验与唯一stream，不建立消息总线或新服务。
- `symbol-row.ts` 为所有主行创建共用的价格表面和波浪，由命名列界定价格区。底色和文字取 data-intraday，data-alert 控制波浪。`attention.ts` 应用最新未读与本次 pulse_at，并按 paused_auto_symbols 更新共用图标。main.ts 的 select 及当前图表更新直接标记已读。
- End/Home与Command+G/U在main.ts归一后路由到原名单jumpUnread，单键Home/End取消原生页面滚动，文本编辑不拦截。Watchlist.sections同时供render与完整Focus导航使用；ScanControls.visible可指定Focus并忽略显示筛选，showList可保留Tag草稿。Watchlist.update仅在成员退出当前List或转入Holdings时自动候补，Tag遮住的已选chart不因后台推送跳走；用户主动修改筛选仍沿用原反馈。Holdings复用ordered与choose，不增加已访问集合。

## 模式与上游数据

正式 Workbench 提供 Scan、Monitor 和 Review，浏览器共享当前模式。Longbridge 与 Schwab 后台任务及缓存持续运行，Review 与实时 workspace 归属独立。Scan Mock 仅开放 Scan，独立模拟器和有界 `--symbols` 会话提供只读行情。

Massive唯一要求见 [massive-data.md](massive-data.md)，共用bars契约见 [upstream-daily-data.md](upstream-daily-data.md)。RuntimePaths统一所有正式路径：symbol-directory.json、massive/daily原始文件、massive/splits.json、massive/daily.sqlite3、longbridge/bars.sqlite3、review/review.sqlite3、additional-info/info.sqlite3 与 days；继续接受--runtime。正式Workbench和reconcile/verify注入Longbridge新路径；MarketService独立/模拟器默认临时bars路径保持。三个行情库共用 BAR_SCHEMA、Bar、read_bars 和指标。Daily ts 为纽约零点的 Unix 秒，读取时使用各模式的独立库。显式--daily-db是只读外部入口，不运行内置Massive，筛选仍消费指定runtime的本地目录。

build_day仅对D当日有bar的symbol生成截面，重读配置和本地目录，按 [Massive 数据要求](massive-data.md) 完成候选筛选与全市场排名。随后对候选、Focus、有效Hidden及当日人工Discover读取最多1000根建立完整特征，包含Growth使用的三种RFL数值；完整特征补算不改变资格、candidate或已有市场名次，不为继承名单另行排名。其他非候选仅保留轻量指标和资格标记。截面不再嵌入公司名称；旧截面遗留字段不用于UI。daily_metrics复用共用纯算子，不重复维护公式。workspace_scope读取同日或最近前日的Focus和有效Hidden，并纳入同日manual_discover_date成员；enrich_snapshot为本地成员补齐旧截面缺少的完整特征及RFL数值，记录feature_scope，不重跑全市场排名或下载。详细计算范围见 [名单完整特征范围](massive-data.md#名单完整特征范围)。

每步只保留单只历史与全市场标量，避免全市场历史fetchall；读到的bar均验证闭合/结构。checked_history复用Bar.validate，OHLC范围矛盾保留原值；后续阶段仅为上一窗口起点之前的矛盾追加日志，避免一次生成内重叠窗口重复记录。阶段耗时和证券/候选数量写普通日志，不新增指标持久化或性能框架。真实样本线程对照：单线程1000只约0.46秒、四线程约1.12秒；不添加更慢的线程池。全日生成继续在现有asyncio.to_thread中执行，不阻塞HTTP/WS事件循环。

latest_completed_date只读取上游metadata.completed_date，禁止用MAX(ts)回退推断；缺少完成日则失败并保留原状态。CLI scan未传--date、页面Refresh未传date时用该完成日，build_day继续拒绝未收盘日或无当日bar。成功后同步publish_day、reload workspace并明确选中新生成日期，首次才创建workspace。相同日期重算不重新继承；生成失败释放busy并保留原日期/名单。离线scan和serve共用runtime单实例锁，运行中的生成通过POST /v1/scan。

只保存days/D/scan.json一份截面，不保存逐根指标序列或Parquet。Scan板只传三列表实际成员，snapshot按mtime缓存，前一候选与图表按日期缓存；重算/修订清缓存。run_id在模式/日期/生成变化时更新，WS据此重发完整历史；UI保留mode/request_id/socket身份检查。Scan没有实时active、Intraday或Ready实时状态；Daily复用同一个Panel。Workbench.scan_quote只读同一RealtimeFeed.output，最新Scan日与Monitor共用quote.latest；历史日期返回latest=null，行情K线revision不变也随WS更新报价。Panel复用一个价格轴标签，有最新报价时隐藏原closed价标签；报价选择与外观分别见Longbridge数据要求和Chart UI。

indicators.py是唯一EMA/SMA/TR/Wilder ATR/ADR/MDV/RFL入口。ADR/MDV窗口统一最近最多20根实际已完成记录；MDV取turnover中位数，窗口内任何金额缺失则为空，不跳过或回退估算。指标直接消费已选来源的数据；不同供应商结果允许不同。口径修改后用既有CLI重算最新Scan特征；派生截面可直接清理重建；不把旧均值字段改名成中位数，历史人工workspace保留，不把GET变成重算触发器。

来源契约分别只在 [longbridge-data.md](longbridge-data.md) 与 [massive-data.md](massive-data.md) 维护。longbridge/client.py落实Longbridge请求口径；读取、指标和图表直接使用所属来源的数据。pandas ewm(adjust=False)仅是加权算法参数。

36项条件目录（35项形态和1项财报倒计时）仅ui/src/filter-catalog.json一份，前端依此生成条件，后端原样保存filters，不重复检查字段、规则结构、数值边界或选项枚举。后端list_rules.matches_filters执行名单分类，前端filters.ts执行草稿显示筛选，二者共享相同边界/缺失语义。保存值不取整；旧maxExclusive语义保留到主动编辑。Tag草稿不写盘，Save写完整preferences后才更新内存，失败保留草稿；Tag数量、命名、用途、外观和当前选择仍按既有业务约束处理。

## Massive准备与统一状态

Workbench 启动就调用 `start_massive`，并在现有服务循环中按分钟检查 `target_date`。新成熟日或手动 Refresh 走同一入口。已开始的 Review 页处理完后先跑 Scan。准备共享拆股后，Review 在共用限速允许时安排下一页。Scan、Review 共用 `MassivePipeline._fetch_json`。详见 [Massive 调度](massive-data.md#成熟日与调度)。

network.proxy_url统一读取MARKET_PROXY，默认http://127.0.0.1:7899，显式空值直连；create_session禁用trust_env。Massive和Additional Info显式传proxy，但各自保留限流、签名、解析和session。config.py的credential_section/credential_values共用读取config/credentials.json，各源按分组获取自身字段；Massive保留MASSIVE_API_KEY覆盖。正式CLI只提供一个--credentials路径；模拟器与Mock不读取。日志不得包含值、带key的URL或任意上游响应体。

Daily/split下载、重试及复权要求集中在massive-data.md。symbol_directory独立脚本仅取两个免费文本，不由pull_massive/服务/GET触发；缺目录或坏配置在任何Massive请求之前检查。Mock构建器先写明确合成目录。开发验证遵循独立准则，优先真实数据，只做本次必要检查。

build.py保留input_revision/metadata/build入口。metadata.raw_files保存已消费文件大小/mtime，split_revision保存实际split结果摘要。旧文件清单匹配且只有较新日期、split结果未变时直接追加；已有raw修订/移除、补入较早日或split结果变化时，删除SQLite后merge全部raw。旧库没有清单也直接重建。使用普通批量写入和commit，不增加事务协调、读快照、逐ticker修复、版本迁移或输入竞态校验。写入失败删除派生库并报错，下次运行重建；原始JSON始终保留。普通日志只记录模式、处理文件数、证券数和耗时。

pipeline-status.json维护daily/splits/bars/features，目标均为daily.target_date给出的成熟交易日；split覆盖包含目标日及两年窗口则Ready，不按自然日重复更新。Ready只核对已完成日及既有行情input_revision，不维护目录/配置feature_revision。启动、普通CLI和页面Refresh使用非force流程，逐步跳过已完成产物；配置/目录修改后从CLI显式重算，每次生成直接读取，不自动监听或重算。操作命令只在 [README Massive 操作](../README.md#massive-操作) 维护。内置库的scan命令保留SQLite行情input_revision与生成时间，使最新日重算后仍为Ready。Scan与人工名单维持既有保存/继承流程；自动发布更新页面缓存，手动刷新即使run返回None也从features.date打开最新可用日，并在日期变化时更新run_id。指定日生成不经POST入口。图表、名单 GET 和切模式仅读取当前状态。

附加信息定位与数据规则只在 [additional-info.md](additional-info.md) 维护；代码入口为 [additional_info/AGENTS.md](../data_service/additional_info/AGENTS.md)。Workbench独立持有AdditionalInfo，核心任务安排完成后create_task(run)，不await可选缓存/请求。正式serve启用自动刷新，Mock和--symbols关闭联网。解析/SQLite工作通过to_thread执行；内存读取不访问文件、SDK或行情库。

`GET /v1/additional-info` 返回独立状态，带symbol返回可空company_name/sector/industry/market_cap、earnings.last/next、来源更新时间和server_time。`POST /v1/additional-info` 的action=refresh只安排后台任务并立即返回，复用Origin/JSON规则。WS的additional_info消息带symbol、request_id、mode、source，独立revision控制推送，完全不改变bars revision。前端检查socket和选择身份，用textContent显示；倒计时按服务器时钟及纽约自然日计算。

additional_info/service.py负责独立SQLite及内存缓存、每日/每周调度；同目录nasdaq.py负责固定公开接口、全响应校验与Python名称处理，symbol_directory.py保持独立的证券目录CLI流程，不并入附加信息刷新。每份公司表或每个财报日期成功后普通提交，失败保留原数据。缓存加载成功和财报单日提交/内存更新成功后，通过on_earnings_change通知Workbench；公司资料更新不触发名单分类。Workbench.list_snapshot仅在当前有效日，将候选和已有名单成员的days_to_earnings补入临时分类/显示行，Focus无当日bar也可使用财报日期。features/events.py只接收下一次日期与as_of，返回自然日差或None，不访问AdditionalInfo。原始snapshot缓存和scan.json保持行情数据，历史日不补入当前财报结论。财报变化走既有workspace_changed/reclassify，ET日期变化由Workbench原有循环检测一次并重分类，不新增任务、下载或持久状态。独立CLI与正式服务共用runtime锁，避免同时写缓存；命令维护在README。

Daily、SQLite、状态、账户缓存、凭证与临时文件Git忽略，唯一放行runtime/massive/splits.json。正式服务的Longbridge缓存按唯一数据要求初始化。

## Review 实现

Workbench 让 Scan 与 Review 共用 `MassiveDaily`。`bars` 阶段结束即重读已发布完成日并更新读取版本，Scan 特征继续准备。日线读失败使用该图状态，保留连接并随下一次发布恢复。

`review.py` 同时提交每页未复权 5m 和 `downloads` 中的区间、续页及时间戳。空续页代表区间可生成，重启可直接从存好的原始数据生成。完整区间用 `aggregate_bar` 生成派生盘中 Bar，在同一事务更新覆盖并移除该条下载进度。拆股变化只重建受影响股票的已发布行情。SQLite 写入在 Workbench 事件循环内提交，计算和图表读取走现有线程入口。见 [Review](review.md#准备与存储)。

Trades 经 Schwab 成功读取回调独立写入，Monitor 的 FIFO 和复盘标记分别投影。Focus 按快照 mtime 缓存。`POST /v1/list` 共用 lookup/add，Review lookup 只查本地 Massive Daily，add 保存 Unclassified 后交后台补缺。`POST /v1/review` 的 action=refresh 更新该组目标并重新排队失败区间。

Review 的 list 消息独立于图表。Daily 和所选盘中周期各自读取，分别发送准备好的 `view`。Daily 消息携带日线摘要。切换选择后丢弃旧任务结果。事件与行情各自更新。详见 [Review](review.md)。

## Workspace 与动态名单

watchdog 6 使用平台 Observer（macOS 为 FSEvents），只建一个递归 watcher；线程仅把事件派发回 asyncio loop。默认跟随 days 最新文件；显式 --workspace 监听该文件父目录并固定文件。创建、修改、移动、删除事件触发重读，无定时扫描。自身写入产生的事件在 JSON 相同情况下不重复更新。

List完整需求见 [list-design.md](list-design.md)。Workspace V3继续直接维护JSON。内存statuses包含完整当日分类；persistent_workspace供Workspace.save和publish_day共用，落盘时移除机器 Excluded 的成员身份、section 和计算 Tag，Pin 独立保存。Discover/Focus/Hidden的状态和人工顺序沿用现有字段，excluded_at仅属于Hidden。inherit_workspace只继承Focus和有效Hidden；apply_rules统一匹配Tag并生成当天候选归属，保留Focus自动淘汰，非候选淘汰后删除。无需保存历史机器section或未知特征恢复状态。derive_day_view只投影已分类结果及NEW。新section成员置前，同section人工顺序保留。Workspace.reload比较同一持久投影，忽略自身保存引发的文件事件；外部变化由Workbench.workspace_changed同步重建分类并更新行情范围。旧wait/hidden的V2读取迁移仍只在内存。


preferences 保存名单、排序和最多十个 Tag 定义。活动 Tag 与草稿由 ScanControls 在当前 Scan 会话持有。role 为 setup/earnings/extended/broken/under50/label，负面优先级为 earnings → broken → extended → under50，Setup 顺序决定主 section。逐股 Tag 由 `apply_rules` 计算。`manual_section_date` 和 `manual_focus_date` 仅当前名单交易日有效。删除或改用途后的人工 section 回归有效 setup 或 unclassified。数据缺失不淘汰 Focus。

Workbench.start_background先异步补本地成员feature并分类，再启动正式Focus行情；本地准备失败保留名单、显示错误并继续原行情与Massive准备。新截面成功发布、Tag保存及显式编辑后重评；list_state/GET不写盘、不下载，不增加定时分类。Monitor board只输出Focus，图表统一来自实时MarketService；Scan图表使用本地Massive Daily。HTTP/WS保留watchlist/holdings选择来源隔离；_list_context使用日期与Focus成员变化更新run_id并清WS revision。

Workbench持有唯一workspace回调，Monitor通过update_tickers接收变更；独立模拟器使用MarketService.attach_workspace。update_tickers 同步更新当前白名单、调度任务及选择。删除任务取消并在退出时收尾；保留成员复用 SyncState。RealtimeFeed 用内存事件唤醒现有行情循环，按成员增删 Quote / Trade 与原生 candle 订阅；移除时先清 candle，再退订底层行情；失败沿用重连/30 秒重试。LongbridgeClient 在等待额度后再次检查请求范围；unsubscribe 允许清理已移出白名单的 symbol。static_info 验证使用主账号限流及主context，验证本身不扩大行情白名单。

Workbench.refresh_list_quotes将最新workspace完整三名单交给MarketService.update_quote_symbols，正式Scan/Monitor共用，Mock与symbol子集保持隔离。MarketService.symbols、store.allowed、LongbridgeClient.candle_allowed和SyncState仍只包含Focus/Holdings；quote_symbols记录三名单，LongbridgeClient.allowed是两者并集。RealtimeFeed.extra_symbols排除完整行情重复成员；subscribed与quote_subscribed分别管理完整订阅及Quote-only。切模式不改变集合、不重置context或generation，名单变化才唤醒既有循环按差集批量订阅/快照；入选Focus才增加Trade/candle。单只不可用按既有方式隔离，Quote-only超时独立重试，不中断核心行情。

Workspace.add_ticker的discover分支原子保存当日manual_discover_date及Pin，重复已有归属不迁移。derive_day_view/apply_rules把同日人工Discover纳入成员范围并保留人工归属、如实计算Tag；inherit_workspace删除Discover与全部Pin，只有明确加入Focus才按原生命周期跨日。Scan新增补特征复用enrich_snapshot，保持candidate和rank；不增加预览缓存或独立保存文件。


MarketService.tickers只包含workspace成员，board只输出Focus；holdings_symbols接收Schwab当前账户/订单展示范围，唯一_update_symbols按两者并集更新store/broker.allowed、Quote和SyncState，同ticker复用任务。账户当前持仓盈亏来自Positions，历史归属仅由schwab_history.py派生；前端选择按symbol与watchlist/holdings来源隔离。


## Longbridge 同步与缓存实现

多账号与访问台账的完整要求见 [longbridge-accounts.md](longbridge-accounts.md)。`client.kline_request`是查询与SDK初始化共用的唯一选号/记录入口，`SymbolUsage`是唯一台账数据；`aclose`负责结束保存任务与补存，`close`仅释放context以支持重连。Workbench、有限CLI与真实live脚本退出均await清理。统计命令仅归纳文件，不加载SDK或获取行情。

完整数据规则只在 [longbridge-data.md](longbridge-data.md) 维护。`service.sync[(symbol, timeframe)]` 是唯一历史任务记录；启动及成员加入从同日成功batch与`store.latest`恢复complete和权威closed目标，scheduler只补实际缺少的闭合边界。水位仅查SQLite，不读含SDK暂定行的ChartCache。新交易日由现有scheduler零点后整窗准备，Regular开盘不重建订阅；没有9:25额外刷新或解锁监听。恢复复用同一检查，同日成功在途结果不重复排队，跨日新要求不能被旧结果抹掉。reconcile复用调度器，任务完成或本轮耗尽即退出；GET不改变任务。

`downloader.fetch`请求前后只核对交易日，允许跨盘前/Regular；校验最新closed目标及每根结构后提交。`store.upsert(replace=True)`在一次SQLite事务内替换单symbol/周期旧窗口，增量按主键覆盖。bars只含官方closed；batches记录成功请求日期、时间、数量与拒绝行。数据库采用WAL/NORMAL，不裁剪行数或管理旧历史。

`ChartCache.live`保存当天SDK全序列。原生周期的`closed`先取SDK已结束根，再由`store.window`覆盖同timestamp。依赖为store revision、SDK已结束序列revision及当前closed目标。`1h` 由同一缓存合并 `30m`，其 closed 依赖 30m revision 和当前整点闭合边界，active 使用当前小时的 30m 已结束值与开放值。只有最终closed序列变化才递增对外revision，并重建指标和成交额参考。`chart`统一返回revision/bars/active/indicator_preview。

官方历史修正让依赖该序列的图表、量比、EMA和ADR缓存失效。价格Quote独立直接可用。`/v1/bars`读取统一closed序列，`1h` 的 `current` 取自 30m；`/v1/readiness`只检查官方历史任务。

图表 `status` 提供 `stage`、`refreshing`、诊断用 `errors` 与按原始周期的简短 `warnings`。名单行只投影成员、展示所需报价和名单字段。列表消息携带 `quote_health` 和按 symbol 的 `quote_warnings`，最新 Scan 与 Monitor 使用同一份报价状态。K 线检查由所选图表和显式诊断接口读取。前端在 `warnings.ts` 共用胶囊与详情交互。附加资料在现有消息中提供缓存过期状态，当前 Scan 财报覆盖在列表消息中提供。Schwab 快照投影读取既有刷新失败状态，订单接口契约由 [Schwab](schwab.md#风控与写入契约) 维护。显示规则见 [Warning](ui.md#warning)。

## 实时 candle 与时段

`RealtimeFeed`在主context注册Quote callback；LongbridgeClient把各所属context的candle统一派发至同一asyncio loop，检查所属context、回调代次和当前范围。Quote/Trade和快照按批建立；`candle_subscribed`、`candle_errors`分别管理周期注册与错误。MarketService提供初始化优先级，规则只在Longbridge数据要求维护。

`subscribe_candlesticks`返回的序列及callback统一以list送入`MarketService.apply_candles`，由`longbridge.history.parse_candle`复用Bar校验；只接收当天有效行。初始化期间用短暂字典接住新推送，返回时按timestamp覆盖起点。全量起点成功后替换该SDK窗口，普通push覆盖单根；volume始终覆盖。NoAdjust隔日行不进入应用缓存，SDK confirmed不写SQLite。

`MarketService.recover`重置报警比较起点、核对历史closed边界并唤醒既有RealtimeFeed循环。循环逐周期本地退订再注册，期间不关闭Quote/Trade或callback，保留已有应用数据直至新起点到达。真正连接失败才进入disconnect/connect；connect的on_reset重置比较起点，on_reconnect只检查历史任务，避免递归恢复。实际网络请求经过所属账号的LongbridgeClient限流，本地candle删除不消耗请求额度；副账号最后一个周期移除后，经过该账号预算退订底层Quote/Trade。

LongbridgeClient显式enable_overnight=True。Quote的regular/pre/post/overnight统一标准化；snapshot与push走同一入口，快照不增加push_count。RealtimeFeed.output按timestamp返回quote.latest，同时保留regular/extended；Scan与Monitor不再分别过滤时段。MarketService.quote修正Regular前收盘基准时同步更新指向该Regular的latest。Panel.setQuotePrice、Intraday顶部价格和Ext直接消费latest，不在前端排序或读取时钟；模拟器遵循同一latest契约。Quote推送计数表示应用收到的有效Quote消息数，不代表Trade或candle总数。各时段报价与candle分别存内存；preview只使用本周期缓存标量。validator的complete是官方历史诊断，不是SDK显示开关。

## 传输

同源 HTTP 提供静态资源和只读图表。`GET /v1/scan?mode=...` 读取指定模式的名单快照。`GET /v1/chart` 接受 `mode`、`symbol`、`timeframe`、`limit`、`page` 或 `at`，`only=1` 只返回指定周期。页编号从最新端的 0 开始，响应窗口带原序列偏移和总根数。未指定 `limit` 时返回完整图表，用于诊断。读接口保持原调度优先级。

当前选择及后续更新走 `/v1/stream`。`select` 携带 symbol、timeframe、request_id、mode、source 和短窗 limit，可附 `run_id` 与已缓存周期的 revisions。服务端核对 `run_id` 后立即唤醒发送。Scan 和 Monitor 约 5 Hz 推送图表预览、约 1 Hz 推送名单。Review 按版本推送，独立读取周期完成时唤醒发送，无更新时每五秒发心跳。名单推送独立于选中 Symbol，图表更新校验模式、来源、请求和连接身份。

名单与图表使用 `history_id` 标识可复用的行情上下文，切模式后的 `run_id` 可独立变化。Monitor 使用 ChartCache 的进程内递增版本，移出 symbol 时释放序列。浏览器预热当前模式名单及其他入口。`chart-viewport.ts` 以可见时间定位换版所需的页，齐备后一次提交同版本窗口。常规视图与 F 预览共用图表的原生横向手势和历史窗口读取。Review 在已有完整指标缓存上保留当前股票正在使用的历史序列，并合并同版本的并发读取。显示规则见 [图表预读与历史窗口](chart-ui.md#chart-preloading-and-historical-windows)。

list_state使用schwab字段传递原生账户快照，trading_enabled表达是否启用券商交易接入，Monitor看图不依赖该开关。GET /v1/schwab读取相同成功快照；schwab_quote推送Bid/Ask，保留symbol/request_id/mode/source身份校验。真实金融请求继续使用/v1/trade/orders/...，由原网关单次执行，未知结果不自动重发。

workspace.json 的根字段 `pinned:[ticker,...]` 为当日有序软状态；按 ticker 当前归属投影到各 List，保留原 statuses/section/orders。reset_daily_workspace 统一清理当日人工层，inherit_workspace 新日调用并设置 carried，Workspace.reclassify(reset=True) 在显式 Refresh 调用但保留当日 carried；apply_rules 去掉消失或跨 List 的成员。pin_ticker/move_pin 使用原同步保存与错误回滚，置顶动作不重跑分类或获取数据。Workbench board 返回 pinned:boolean、pin_index:number|null；独立 MarketService 仅在自身附带 Workspace 时提供置顶字段，不覆盖 Workbench 持有的名单状态；list_state 增加 holding_symbols（两模式均提供、含当日清仓）与 current_regular_session（calendar.is_open，不依赖个股Quote）。两字段只提供显示信息，不改变后端名单。

List 动作接口：`POST /v1/list`，Content-Type 为 application/json，接受只读候选查询 `{action:"lookup",ticker}`（返回 `{ticker,name}`，不修改 workspace/白名单/订阅/调度）及 `{action:"add",ticker,list_name,section}`、`{action:"hide",ticker}`、`{action:"move",ticker,list_name,section,index}`（section为潜力Tag ID或unclassified），以及`{action:"move",ticker,target}`（target 为 discover/focus，来源取当前 workspace；机器 Excluded 不能手动释放，Hidden 可释放，任一 Excluded 可入 Focus）、`{action:"keep",ticker}`、`{action:"pin",ticker,pinned:boolean}`、`{action:"pin_move",ticker,index}`。pin_move的index为移除主动ticker后、同List完整置顶区的零基位置（含当前筛选不可见成员）。index 为移除主动ticker后目标section的零基位置。修改动作返回 `{board,editable,mode,workspace_error,notice?}`，成功响应前已同步落盘；WS `{type:"list",...}` 复用同一结构。校验同源 Origin；诊断 GET 继续只读。`--symbols` 仅跟踪指定子集，禁用 mutation 以保持验收范围。

单只跨 List 使用 Workspace.move_member；删除批量 tickers/source 协议与 move_members。列表状态增加 app_mode、date、dates、preferences 和 mock；历史 Scan 或 --symbols 不可写。POST /v1/mode 切换模式，POST /v1/scan 选择/准备日期，POST /v1/preferences 同步保存完整偏好；写入共用同源检查和 64KiB body 限制。

新日 inherit_workspace 与显式 Refresh 共用 reset_daily_workspace，去掉当日人工层及排序，然后 apply_rules；机器 Excluded 不落盘。新日额外更新 carried，同日不改其含义。Workbench 在准备成功（包括 Ready 跳过）后重读当前 workspace，并 reclassify(reset=True)；不新增获取或准备状态。普通 publish_day 同日发布仍保留人工层，GET、报价更新、启动准备和保存 Tag 不触发用户 Refresh 的清理。正式默认 days 为 runtime/days。

Watchlist.handleKey 维护观察名单键盘入口，ScanControls 管理 Tag/Filter、日期与显示偏好。选股导航使用 Symbol 行的键盘焦点，选中行共用已有整行轮廓。行按钮和快捷键通过 actOnTicker/togglePin 共用单只动作。Focus Release 按名单归属路由，Scan/Monitor 复用 move。Delete/Backspace 通过名单焦点与已选图表提醒线分流。mutate 的 advance 参数按 [List 交互](list-interactions.md#自动下一只限定白名单) 调用。提交前保存可见顺序，等待期间阻止本次删除引起的首行候补，成功后 advanceSelection 选后项或末行。用户换股、切 List 或切模式后保留其选择。Page 导航使用已渲染非空 section 的首个 symbol，展开目标。

Watchlist 和 Review 在 `list-controls.ts` 共用方向键、Page 导航及预读目标。Holdings 共用相邻 Symbol 查找、行聚焦和滚动定位。各名单提供自己的有序主行与图表选择来源。共同的键盘切股入口隐藏名单指针和悬停层，`main.ts` 在鼠标位置变化或鼠标按下后恢复。

Scan、Monitor、Review 和 Holdings 共用标题及明细折角的轨道和 Symbol 文字起点。Grid 命名列界定价格胶囊，末格对齐铃铛。`symbol-row.ts` 共用最小内容测宽以及 Ext 和盘中状态列的最小宽度。Monitor Focus 测量两套列定义，测宽的缓存键取决于盘中功能是否启用。Scan 用当前表头测宽，Review 用当前名单测宽。共用顶栏参与名单测宽，Search 两侧复用同一个间距轨道。Chart 和 List 的表头高度及线宽由 `--panel-header-height` 和 `--panel-header-rule-size` 定义，Holdings 列名沿用持仓 Grid，`main.ts` 更新同一个 List 分界线的运行状态。

前端只有一套 Search 状态（目标 Section、候选、提示与在途 lookup）。/ 和 + 共用入口；Scan全局Search目标为Discover置顶，显式Focus section的+保留目标。Scan查询本地只读SQLite并截断到所选日，Monitor使用static_info。输入后 1 秒延迟只用于 lookup，写文件仍同步立即执行。输入变化/退出会取消等待及 fetch，并以 Search 对象身份忽略迟到结果；Enter 复用正在执行的 lookup。最终 add 仍由后端验证，不能信任前端传来的证券名称。Shift 换序复用 move，目标 index 为移除主动 ticker 后的位置，不新增 swap 接口。

## 必要验证

遵循 [development-principles.md](development-principles.md)，仅验证本轮修改。优先直接使用真实本地数据和正常运行的服务；确需停/重启时可直接执行。真实接口检查写清当前范围及结束条件，不使用历史记录代替本轮证据。

只选有关的用例，例：`.venv/bin/python -m pytest -q tests/test_massive_incremental_build.py`。TypeScript改变后运行`npm run build --prefix ui`。不默认执行整个项目回归或全流程检查，不为罕见边界建立故障注入/并发/回放框架。已有模拟器保持隔离，不自动读凭证或回退真实API。

## Intraday State 实现

唯一需求见 [intraday-state.md](intraday-state.md)，模块维护见 [AGENTS.md](../data_service/intraday_state/AGENTS.md)。MarketService在正式Workbench完整会话创建IntradayState；Quote、SDK candle及官方历史提交统一调用update，立即计算当前价格状态、量比与等级；现有scheduler秒级tick处理经过时间与边界rank。不创建新任务服务，不依赖HTTP或图表选择。Mock默认没有声音，--symbols子集不创建状态模块。

Workbench.refresh_alert_scope 使用 Schwab 账户投影合并 Focus 与活动 Entry 候选，将真实余仓传为 Holding。账户 ticker 去重后复用同一行情和手动 Alert 范围。状态/穿越/截至昨日ADR与排序等级由engine.py维护，ADR缓存键包含日线revision。盘中ADR直接使用Quote的Regular开高低和最新价，不等待SDK Daily；EMA仍复用Daily preview。价格状态和分钟量比独立就绪，统一接口中缺价格字段为null，volume仍可用；前端按字段显示缺失。恢复只清比较起点，保留有效显示，首份新价格状态静默；派生状态不另存业务库，不逐份Quote落盘。

volume.py只读ChartCache的原生分钟序列，按合并revision缓存volume索引。区间覆盖返回标量，每个历史日期独立覆盖后再平均。配置直接读取config/intraday-state.json，启动校验阈值顺序。

GET /v1/intraday-state只读返回enabled和symbols；现有list快照增加同名intraday字段，Scan历史关闭该字段。symbol状态含role/state、ADR20、上下行倍数/等级、above_open、price/timestamp、cum_vol/local_vol和rank。量比含ratio/actual/average/samples/level，LocalVol另含window；缺值为null。rank是价格/CumVol/LocalVol三个离散整数，前端不重新计算业务阈值。

ui/src/intraday-state.ts 集中处理 ADR 方向、格式、Badge、缺失与低倍数显示，以及 rank 比较。Focus 和 Holdings 调用同一组显示函数。list.ts直接使用In Play section，复用标题/折叠/空组隐藏，删除Grouped/Dynamic状态与偏好。schwab-holdings.ts保持独立风险排序和清仓尾部；重排复用节点、恢复焦点和滚动位置。全部报警及未读通过AlertEngine.notify/read共用上述Alert契约，Intraday State不自行播放声音或存另一份通知。

## Schwab 账户与交易接入

网页重新授权由 `schwab-holdings.ts` 调用 `http_api.py` 的同源授权入口。`TokenManager` 管理短时会话并复用 CLI 的校验、兑换与 Keychain，成功后唤醒现有账户恢复任务。认证规则见 [后端网关设计](schwab-backend.md#44-手动重新授权)。

原生账户、历史、交易交互和接口唯一入口为 [schwab.md](schwab.md)，网关设计见 [schwab-backend.md](schwab-backend.md)。schwab.py / SchwabService负责Positions/Orders投影、历史生命周期、订阅及显式卖出流程；schwab_history.py负责股票/ETF成交归一、轮次和FIFO。MarketService提供共用行情，Workbench组合两模式；chart_cache.py按revision提供ATR20与EMA，HTTP/UI不直接调用券商。Schwab网关的认证、风控、单次写入及未知结果契约保持独立。`trade.ts` 用网关错误的 `message` 和持仓快照的 `limits` 生成具体风控提示。

Intraday 左侧信息和 Daily 共享 CSS 表头位置，Monitor 的 Trade ticket 在表头底部独立排布预估、数量、预设和动作。`trade.ts` 用当前股票的双边报价控制 Price 槽位显隐，开仓在同一次渲染中用同一预估价计算股数上限、步长、初始股数及总额。`quantityScale` 由股数上限和步长建立档位映射。原生 range 使用零基档位，`trade.ts` 按档位占比更新滑轨填充，原生 `:active` 在拖动中冻结档位映射。数量预览和 Send 共用实际股数。交易草稿按开仓、减仓、持仓止损及活动单身份生成请求。`schwab.py` 复核有符号仓位、订单占用及缩量回读，`schwab_backend.py` 按方向构造固定订单。写入已知离线与未知结果的区别沿原专用请求契约处理。具体显示和反馈语义见 [Schwab 账户与交易](schwab.md#交易区与图上操作) 与 [Chart UI](chart-ui.md#trade-ticket)。

[Trade Feedback](schwab.md#trade-feedback) 沿用 Runtime 的账户活动和 Orders 刷新。Runtime 统一发布 `order_filled` 并异步发声，SchwabService 跟踪已受理动作的订单 ID，`http_api.py` 沿现有 WebSocket 发送瞬态 `trade_notice`。`trade.ts` 保留本次请求上下文，`trade-feedback.ts` 按订单合并回执与确认，从快照计算当天 Fills 和连接状态。无新存储或轮询。

`Workbench` 从当前分类和当天清仓记录判断[清仓回归 Focus](list-design.md#清仓回归-focus)。账户更新时由 `Workspace.restore_focus` 批量保存新增成员。`holding_symbols` 只负责名单屏蔽，盘中角色复用该判断，行情和手动 Alert 继续覆盖完整账户范围。

`trade.ts` 用母单 ID 保持同组选择，用各腿订单 ID 记录草稿，统一处理双图选中、键盘和吸附。`trade-lines.ts` 处理拖动位移与结束，`chart.ts` 在交易日联动前判断 K 线命中。见[交易线编辑](schwab.md#交易线编辑)。双图从现有活动订单快照和本地草稿确定价格及线型，渲染器直接使用草稿标记。`http_api.py` 使用同一交易门禁。Send 时由 `SchwabService` 校验当前原单，保护 Stop 改用原生 PUT，母单改价共用撤单确认和完整触发单提交。见 [交易区与图上操作](schwab.md#交易区与图上操作)。

schwab-data.ts 从同一账户行生成单一标记与明细。保护 Stop 按原生子单归属与订单身份去重，和独立 Stop 共用预估函数。schwab-holdings.ts 让表头、主行、明细、Total 共用字段对齐，CSS 按时段隐藏字段。撤单控件随时段放入对应单元格，日期固定用 P/L Day。CSS 按明细类型和相邻行绘制树线，普通报价复用节点。铃铛沿用共用 attention 操作。字段口径只在 [Schwab 账户与交易](schwab.md) 维护，成交归属由 schwab_history.py 计算。前后端支持 PENDING_ACTIVATION 及 AWAITING_RELEASE_TIME 止损的改价和改数量，新 ID 以该状态返回可结束旧改单预览。List 时钟由 main.ts 的既有 view.server_time 更新。
