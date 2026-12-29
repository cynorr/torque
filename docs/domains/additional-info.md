# 公司、行业、市值及财报

- **Backend** `data_service/additional_info/service.py` · `data_service/additional_info/nasdaq.py` · `data_service/additional_info/etfs.py`
- **Frontend** `ui/src/additional-info.ts`
- **Verify** `tests/test_additional_info.py` · `tests/test_additional_info_integration.py` · `ui/tests/additional-info.test.mjs`

## 定位

Workbench 安排核心任务后独立调度 `AdditionalInfo.run`，不阻塞启动。正式 serve 自动刷新，Mock 与 `--symbols` 关闭联网。解析和 SQLite 工作通过 `to_thread` 执行，内存读取不触发 I/O。

代码集中在`data_service/additional_info/`：`nasdaq.py`负责公司资料/财报接口，`service.py`负责对应业务缓存与刷新；同目录`symbol_directory.py`管理证券目录与ETF属性，其独立数据要求见 [Massive数据要求](massive.md)。目录归并不改变两条获取流程、调用时机或运行数据路径。

公司名、行业大类/小类、市值和财报日期都是可缺失的当前参考信息。独立缓存于[公司资料库](data-access.md#按任务查文件)，不绑定 Massive 截面、Monitor 行情、Holdings 或 Workspace，不参与候选排名、估值、Alert 或 Ready；下一次财报日期另由Workbench用于当前名单的财报Tag分类，见[List设计](filters.md#财报排除)。

所有读取只用内存缓存；缺失隐藏相应信息，刷新失败保留上次成功结果。启动核心任务后单独安排附加信息后台任务，不等待其读取或下载。Scan/Monitor/Holdings 选择共用同一 symbol 查询；历史 Scan 仍显示当前参考信息，不冒充所选日历史市值或公司资料。

## 数据源

- 公司资料：[Nasdaq Screener 整表](https://api.nasdaq.com/api/screener/stocks?tableonly=true&download=true)。每次一份完整响应，使用 `symbol / name / sector / industry / marketCap`，保留整个原始行；country、ipoyear 等不参与当前功能。
- 财报：[Nasdaq Earnings Calendar](https://www.nasdaq.com/market-activity/earnings)，接口为 `https://api.nasdaq.com/api/calendar/earnings?date=YYYY-MM-DD`。每次获取某日整个市场，不逐 ticker 查询。保留 EPS、预测 EPS、surprise、财政季度、报告时段等原始字段，本期只显示日期。
- 两者都是 Nasdaq 网站使用的公开接口，允许 schema 变化或请求失败。全响应校验成功才提交；失败记录在独立状态中。资料缓存及财报覆盖提示按本节显示语义处理。
- [人工 Scan 白名单](massive.md#人工-scan-etf-白名单)复用名称和分类栏，显示主题，杠杆品种显示每日倍数、类别和底层。名称悬停显示核验日期与发行方来源。只读静态资料，不日更，不显示公司市值或财报，不继承正股财报。
- 其余证券按 Screener 和财报缓存显示，缺失留空。不能从 Screener 是否覆盖推断 ETF 身份。
- 财报未来日期可能是预估，并非公司已确认日期；界面提示和 tooltip 保留这一含义。[Nasdaq 说明](https://www.nasdaq.com/market-activity)。查询未来 120 天不保证每家公司已有下一次事件。

## Python 处理

保留原始 JSON 与 `raw_name`，每次更新都生成可空 `company_name`。仅去除明确的证券属性后缀，包括 Class、Common Stock/Shares、Ordinary Shares、ADS/ADR、Warrants/Units 等；保留公司法律名称和 Inc./Corporation/plc。不按第一个连字符粗暴截断，不建立逐 ticker 名称表。

证券只接受与工程相同的美股 ticker 字符形式，统一追加 `.US`；不猜测供应商的 slash、优先股或其他协议别名。无法匹配的 symbol 直接缺失。

sector 与 industry 分别保留 Nasdaq 原分类，缓存和传输不截断字段；显示精简由前端完成，规则见下文。市值保留十进制美元字符串，只显示有限正值；空值、零值和无效值为空，不用实时行情重新计算。

财报日期取请求的日历日期，避免误用上一年报告日或财政季度日期。报告时段保留原值。存在有效实际 EPS（包括零和负值）才标记为已发布；仅计划日期过去不能认定已发布。原始其他指标保留，不计算或显示 beat/miss。

## 刷新与保存

正式服务自动独立刷新；Mock、模拟器及 `--symbols` 会话不自动联网。使用共用 MARKET_PROXY，但不读取任何 API 凭证或调用券商。Screener 与 Earnings 共用直接请求 JSON 的请求头，带完整 User-Agent 和英文 Accept-Language，不发送页面 Origin 或 Referer。公开请求串行，开始间隔至少一秒；单次超时30秒，网络失败最多再重试三次，间隔2/5/10秒。格式/本地保存错误直接报告，不自动重试构建。

- 公司整表：每个纽约自然日成功一次，显式刷新可重新获取。
- 首次财报：过去120天至未来120天。先获取过去7天至未来45天，随后补缺历史，再补远期。
- 每日财报：过去7天至未来45天。
- 每周远期：未来第46至120天；成功后七个自然日再更新。
- 每个成功的财报日期独立保存更新时间和原始响应；已完成日期在中断后不重复获取。近期失败停止当次财报任务，次日或显式刷新继续未完成日期。
- 历史累积保留，不周期性重取过去7天以外的已保存历史。未来改期或取消由对应日期的新完整响应替换，旧计划不会因日期过去自动变成已发布报告。

公司整表和单个财报日期各用一次普通 SQLite 提交，成功后更新内存。缓存加载成功或单个财报日期提交并更新内存后，通过一个可选on_earnings_change回调通知使用者；公司资料更新不触发该回调。服务不引用名单、特征算子或排除规则。next_earnings统一选择不早于指定纽约日期且尚未发布的最近日程，图表信息与名单特征共用该读取。数据库独立，不等待行情写库；缺失/损坏读取只影响附加信息。状态记录来源更新时间、当次进度和错误。没有新版本迁移、通用适配或跨数据库事务。

自动任务以纽约自然日安排，持续运行时跨日刷新；关闭服务取消任务。GET 不联网，显式 POST 立即安排任务并返回状态，不等待结果。忙时明确返回正在刷新；附加信息成功不主动切换模式或重建历史bars；财报更新触发的名单变化沿用现有名单和选择规则。

## 显示语义

Daily 显示可空公司名和精简分类；公司名在 symbol 右侧底部对齐，分类位于 symbol 下一行，ADR/MDV 顺移一行。市值显示在 Intraday 周期按钮下方，例如 `Market Cap 1.5B`，tooltip 保留完整数值和更新时间。金额格式见 [UI](../shared/ui-primitives.md#金额格式)。Scan 没有 Intraday，因此不显示市值。财报位于 Daily 右上角 Go to latest 圆形按钮左侧。位置、字号和颜色见 [Chart UI](../shared/chart-engine.md#headers-and-information)。

分类最多显示两个不同名称，以 ` · ` 分隔。分别取 sector 和 industry 第一个冒号前的名称，删除括号内说明并合并空白；两者忽略大小写相同则只显示 sector，不把冒号后的更细分类提升为第二级。缺少一级时只显示已有名称，两者都缺失则隐藏。例如 `Health Care / Biotechnology: Biological Products (No Diagnostic Substances)` 显示 `Health Care · Biotechnology`，`Finance / Finance: Consumer Services` 只显示 `Finance`。tooltip 也使用精简文字，原分类仍在缓存和响应中保留。

这是 Nasdaq 分类的显示精简，不转换到 TradingView 的类别名称。TradingView 使用 [FactSet Industries and Economic Sectors](https://www.tradingview.com/support/solutions/43000724300-sector-industry/)，与 Nasdaq 的分类体系不同。

按纽约当前自然日计算，不使用 Scan 所选日期；最近七天内有已发布报告时优先 `Last earnings report · N days ago`，否则显示 `Next earnings report · In N days`。当天分别使用 `Last earnings report · Today` / `Earnings today`。没有下一次时仍可显示最近已发布报告；没有可用事件则隐藏。下一次日程带 `Estimated` 提示。单数使用 `1 day`。

长公司名、分类和财报文字单行省略；财报优先省略说明文字，保留天数。tooltip 提供完整文本、实际日期及数据更新时间。字段缺失保持空白，不显示缺失警告，不阻碍现有图表。

刷新失败且超过来源自己的刷新周期时，在仍显示的公司资料、市值或财报日期旁提供局部 [Warning](../shared/ui-primitives.md#warning)。公司资料用整表成功时间，财报用当前显示事件对应日期的成功时间。财报重试期间，已更新日期的提示解除。当天 Scan 的财报筛选范围内若有日期因刷新失败而未确认，Scan 导航区显示一处财报覆盖提示；按当前财报 Tag 条件判断，读取原缓存继续分类。诊断接口与后台日志区分在收到响应头之前超时（含连接阶段）和读取响应正文超时。

## 接口与独立刷新

`GET /v1/additional-info` 返回独立状态，带symbol返回可空company_name/sector/industry/market_cap、earnings.last/next、来源更新时间和server_time。`POST /v1/additional-info` 的action=refresh只安排后台任务并立即返回，复用Origin/JSON规则。WS的additional_info消息带symbol、request_id、mode、source，独立revision控制推送，完全不改变bars revision。前端检查socket和选择身份，用textContent显示；倒计时按服务器时钟及纽约自然日计算。

additional_info/service.py负责独立SQLite及内存缓存、每日/每周调度；同目录nasdaq.py负责固定公开接口、全响应校验与Python名称处理，symbol_directory.py保持独立的证券目录CLI流程，不并入附加信息刷新。每份公司表或每个财报日期成功后普通提交，失败保留原数据。缓存加载成功和财报单日提交/内存更新成功后，通过on_earnings_change通知Workbench；公司资料更新不触发名单分类。Workbench.list_snapshot仅在当前有效日，将候选和已有名单成员的days_to_earnings补入临时分类/显示行，Focus无当日bar也可使用财报日期。features/events.py只接收下一次日期与as_of，返回自然日差或None，不访问AdditionalInfo。原始snapshot缓存和scan.json保持行情数据，历史日不补入当前财报结论。财报变化走既有workspace_changed/reclassify，ET日期变化由Workbench原有循环检测一次并重分类，不新增任务、下载或持久状态。独立CLI与正式服务共用runtime锁，避免同时写缓存；命令见[手动更新](#手动更新)。

## 手动更新

运行中可用 `POST /v1/additional-info`，JSON 为 `{"action":"refresh"}`；立即返回，不等待下载。`GET /v1/additional-info` 查看独立状态，加 `?symbol=AAPL.US` 只读当前信息。服务停止后可独立运行：

```bash
.venv/bin/python scripts/pull_additional_info.py --runtime runtime
```

`--companies-only` 只更新公司整表；财报验证可用成对的 `--earnings-start` / `--earnings-end` 限定日期。命令共用 runtime 锁，无需券商或 Massive 凭证。
