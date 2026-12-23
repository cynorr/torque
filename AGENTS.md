# 项目入口：Torque

只读行情、名单或持仓分析先读 [本地数据索引](docs/runtime-data.md)，查盘中量比、均线和盈亏见[指标索引](docs/runtime-data.md#指标索引)。使用已有本地数据，分析不触发上游刷新、交易、名单或提醒变更。

开发先读 [README.md](README.md)。Schwab 账户与交易 的唯一入口是 [docs/schwab.md](docs/schwab.md)，后端网关参考为 [docs/schwab-backend.md](docs/schwab-backend.md)；开发遵循 [docs/development-principles.md](docs/development-principles.md)，实现维护读 [docs/development.md](docs/development.md)，产品逻辑读 [docs/behavior.md](docs/behavior.md)，Longbridge 行情规则只在 [docs/longbridge-data.md](docs/longbridge-data.md) 维护，多账号与访问台账只在 [docs/longbridge-accounts.md](docs/longbridge-accounts.md) 维护，Massive 规则读 [docs/massive-data.md](docs/massive-data.md)，List/Tag/Filter 另读 [docs/list-design.md](docs/list-design.md)，名单导航、快捷键与操作反馈只在 [docs/list-interactions.md](docs/list-interactions.md) 维护，持仓数据需求只在 [docs/schwab.md](docs/schwab.md) 维护。Manual Alert 需求只在 [docs/alert.md](docs/alert.md) 维护，模块另读 [data_service/alerts/AGENTS.md](data_service/alerts/AGENTS.md)。Intraday State 的实时状态、量比、自动提醒和 In Play 需求只在 [docs/intraday-state.md](docs/intraday-state.md) 维护，模块另读 [data_service/intraday_state/AGENTS.md](data_service/intraday_state/AGENTS.md)。财报排除见[List设计](docs/list-design.md#财报排除)；Additional Info 需求、数据源与处理只在 [docs/additional-info.md](docs/additional-info.md) 维护，模块另读 [data_service/additional_info/AGENTS.md](data_service/additional_info/AGENTS.md)。UI 总入口为 [docs/ui.md](docs/ui.md)，通用图表需求只在 [docs/chart-ui.md](docs/chart-ui.md)、持仓 UI 只在 [docs/schwab.md](docs/schwab.md)、图案与图标只在 [Logo / Icon](docs/ui.md#logo--icon) 维护。这些是唯一维护入口，用户当前要求优先于文档。

- 本地读取入口与快照格式只在 [本地数据索引](docs/runtime-data.md) 维护。行情、账户与交易语义仍遵循各自的唯一规范。
- 单进程 Python + SQLite + 本机 WebSocket + TypeScript；不新增服务、消息中间件或通用适配框架。
- 每次启动重读 workspace；完整 Longbridge 行情覆盖 Focus 与Schwab账户/交易的当前展示范围（含当天清仓记录）；Schwab具体范围见 Longbridge 数据要求；Scan/Monitor均订阅完整Discover/Excluded的Quote，日K仍用Massive。订阅范围只在 Longbridge 数据要求维护。Holdings 归属独立，同 ticker 底层行情去重；不以其他历史成交或报告中的 ticker 作为白名单。
- Massive 完整特征覆盖候选、当日人工 Discover、Focus 和有效 Hidden；跨日只继承 Focus/Hidden，机器 Excluded 由当天候选生成、不保存成员身份。保留 Focus 每日自动淘汰，非候选淘汰后退出名单；继承成员不另行排名。详细范围只在 [Massive 数据要求](docs/massive-data.md#名单完整特征范围) 维护。
- 唯一正式 SDK 入口是 [data_service/longbridge/client.py](data_service/longbridge/client.py)。各账号独立复用 context；Quote 使用主账号，官方 K 线与 SDK candle 走统一选号入口；UI 不调用券商。
- Longbridge 当天 SDK 序列与官方 closed 缓存统一读取，同时间戳由官方历史覆盖。图表整点 1h 从统一 30m 序列派生，源数据修正使相关计算失效；量比独立读取原生分钟序列。开盘保持连接与显示，已知恢复重新取得 candle 起点；周期与生命周期见 Longbridge 数据要求。
- Longbridge 服务 Monitor 核心行情、Alert 与 Scan 最新报价（含Overnight），按 [Longbridge 数据要求](docs/longbridge-data.md) 维护可重建缓存；按 symbol/周期复用同日成功历史批次，只按实际闭合边界补缺。Massive 单独存库；两源共用 Bar、指标和显示，不拼接、交叉验证或互相补缺。
- OHLC 正数有限值与基本结构必须验证；仅上下界矛盾保留官方原值，追加 invalid_ohlc.jsonl，不修正、不告警、不重试。
- Longbridge 获取、刷新、失败与状态遵循唯一数据要求文档，不新增历史研究功能。Massive 独立按交易日获取原始文件；split API 保留完整分页及两年窗口覆盖。
- Longbridge 缺失和请求失败用同一回补任务重试，见 Longbridge 数据要求。Massive 按同一成熟日触发 Scan 与 Review，正式启动、新成熟日和手动刷新共用任务，见 [Massive 数据要求](docs/massive-data.md#成熟日与调度)。切模式复用三名单 Quote 订阅和后台服务，GET 与选图仅读取。
- 独立复盘需求维护在 [docs/review.md](docs/review.md)。Scan 与 Review 共用 Massive Daily 读取和缓存。Review 双图独立就绪，后台下载按页持久化并让位。Review SQLite 保留原始和复权 5m。Trades 复用 Holdings 展开。Review 故障在本模式报告，实时订阅范围独立。
- 三个模式共用蜡烛几何与横轴默认值、Daily 比例、[F 预览](docs/chart-ui.md#hold-f-to-fit-visible-prices)和越界绘制。按模式维护短窗预读、入口缓存与历史视口，实时尾窗继续更新。图表规则见 [Chart UI](docs/chart-ui.md)，名单见 [List UI](docs/ui.md#list-ui) 和 [List 交互](docs/list-interactions.md)。
- 验证优先使用真实数据，可直接使用现有服务，必要时可停止并重启，无需重复确认。真实接口验证明确范围与结束条件；只做本次必要验证。模拟器仍只写临时库、不读凭证、不自动回退真实 API。
- 不输出凭证。Scan 画线与名单变更独立，按 [Alert](docs/alert.md#创建与有效范围) 处理触发资格与共用期限。不新增 Atomic feature 自动设置、下单、故障注入或回放框架。
- Schwab 网页重新授权仅接受本机同源请求，复用 CLI 的 OAuth 和 Keychain。入口见 [重新授权](docs/schwab.md#重新授权)，认证规则只在 [后端网关设计](docs/schwab-backend.md#44-手动重新授权) 维护。
- 变更行为同步 behavior；变更职责/契约同步 development；UI 同步 ui 总入口及对应的唯一详细规范，不复制完整规则。验证记录写日期、环境、覆盖和未覆盖范围。
- Android 原生 App 是后续确定目标，iOS 可能接入。维护跨平台的产品语义、图形含义与数据契约，平台绘制和交互细节另行适配；Logo/Icon 只维护一份当前规范，不在 AGENTS.md 复制数值，不提前引入移动端原生框架。Alert 后台声音按其独立需求实现，不依赖原生通知应用。
- Schwab 的原生账户、只读历史生命周期与显式交易流程由 `schwab.py` 维护，`schwab_history.py` 独立归一成交并计算 FIFO 展示字段。行情参考复用 Longbridge 图表缓存。固定网关函数单次写入，母子单按当前券商订单关系处理。唯一语义见 [Schwab 账户与交易](docs/schwab.md)。交易验证不向真实券商提交、修改或撤销订单，用户本轮明确授权的范围除外。
- [交易线编辑](docs/schwab.md#交易线编辑)只改草稿。按[清仓回归 Focus](docs/list-design.md#清仓回归-focus)处理名单归属、显示及候选监控，行情和提醒按 symbol 去重。
- 订单回执、成交提醒与音效、当天 Fills 和 Schwab 连接状态的产品规则只在 [Trade Feedback](docs/schwab.md#trade-feedback) 维护。
- 买卖数量共用前端整股档位，开仓档位和金额预估共用参考价，交易语义见 [Schwab 交易区](docs/schwab.md#交易区与图上操作)。Trade 控件在独立区域内布局，见 [Chart UI](docs/chart-ui.md#trade-ticket)。调整交易区时保留 Intraday 双边报价和价差展示，图标见 [Logo / Icon](docs/ui.md#logo--icon)。三种模式共用 List 顶栏与 Chart、List 分界高度，见 [List UI](docs/ui.md#宽度与视觉)。
- TypeScript 改动后 npm run build --prefix ui；数据/调度改动只做相关的必要真实数据验证与定向用例。历史记录不能当成本轮 live 证据。
- Python 3.12+ 从仓库源码运行，正式服务和模拟器使用根目录 requirements.txt 与 .venv；pyproject.toml 只维护 pytest 设置。
- 全站 Warning 的优先级、胶囊与就地原因见 [Warning](docs/ui.md#warning)。系统连接故障全局去重，诊断和价格 Alert 含义独立。

- Scan、Monitor Focus 和 Holdings 共用 `symbol-row.ts` 的 Grid 行、列和基础选股导航。Symbol 行的悬停、选中、价格／量能分区与未读波浪只按 [Symbol row template](docs/ui.md#symbol-row-template)。配色见 [Color palette](docs/ui.md#color-palette)，复用 `ui/src/palette.ts`。提醒复用 `attention.ts` 与 `AlertEngine.notify`，未读只保留最新一条，按来源处理暂停与 Focus ADR 失效，禁止叠加或保存通知历史。实时价格底色独立于边缘波浪。

- Focus 与 Holdings 共用盘中字段、行边界和最小宽度规则，各自平铺列轨道。布局见 [UI](docs/ui.md#list-ui)，持仓明细与 Total 见 [Schwab 持仓 UI](docs/schwab.md)。纯 Entry 的候选监控语义只在 [Intraday State](docs/intraday-state.md) 维护。

- List 的逐股 Tag 由规则计算。Scan 与 Monitor 共用行内图标，Tag 筛选与草稿只在当前 Scan 会话内使用，切出即清空。美元金额格式见 [UI](docs/ui.md#金额格式)。

- 全局Scan基础门槛只维护于`config/scan.json`，MDV20共用turnover中位数算子；Tag不含Market基础条件。后端凭证统一使用本机`config/credentials.json`，不进入Git或UI。小型展示阈值就近维护为前端常量；规则和职责见对应唯一文档。
