# Torque

单进程 Python 3.12+、SQLite、本机 WebSocket、TypeScript。

## Bot 入口

仅在 Codex 使用 GPT 执行正式研究时声明 `--source GPT`。Antigravity 按项目 [GEMINI.md](GEMINI.md) 声明。两端共用相同指令与 Skill，必须填写实际模型名，身份不明时不猜测或发布。

仅当用户指令以独立的 `@scan` 或 `@entry` 开头（后接空白、标点或结束）时，直接读取 [scan](.agents/skills/scan/SKILL.md) 或 [entry](.agents/skills/entry/SKILL.md)。旧长别名、普通讨论、引用、代码块和附件不触发。明确续接当前任务时沿用上下文，不继承写权限。

分析默认只读。仅用户本轮明确要求制作正式推荐、改名单或设人工线时，分别走现有 Research 或 [Bot 受控写入](docs/domains/list-interactions.md#bot-批量操作)。不因建议、特征或发布自动执行下一项。Bot 不接触交易接口。

Bot 写入或生成的界面内容一律使用英文，包括 Section 名称、提示、警告与错误消息，禁止中文。对话回复沿用用户语言。

## 定位

- “下面进入开发”即实现、验证并清理。方案与评审只读。先查差异，保护未完成工作。
- 行情、名单、持仓与 K 线分析先查 [data-access](docs/domains/data-access.md) 对应字段和时效。仅读本地，禁止刷新上游、交易、改名单或提醒。用 Python 本机计算，返回摘要、缺口和必要样本。Gemini 为 Learn Martin 独立补数仅可按 [Alpaca 约定](docs/domains/alpaca.md#独立补数) 运行正式 Torque 的 ensure，显式只读任务除外。
- 按表查 `docs/` 同名 .md，从文件头定位源码与测试，按需读。限定路径和符号，跳过日志、生成 JS、vendor 和归档。
- UI（含 HTML、CSS、图标）必读 [ui/AGENTS.md](ui/AGENTS.md)。启动和维护查 README。
- 现有选股研究命令见 [research](docs/domains/research.md)。讨论待办、入场规划或案例时，先按 [任务入口](planning/INDEX.md) 选一项。已有 Research 名单规则见 [watchlist](docs/domains/watchlist.md#research)。

| 任务 | domains/ |
| --- | --- |
| 持仓、FIFO、交易线与订单、回执、认证网关 | holdings、orders、trade-feedback、schwab-gateway |
| 名单归属、Index 大盘、导航、后端 Tag、复盘 | watchlist、list-interactions、filters、review |
| 行情、多账号、日线、ETF 准入、离线分时、公司资料 | longbridge、longbridge-accounts、massive、alpaca、additional-info |
| 量比与自动报警、人工线与未读 | intraday、alerts |

`shared/` 下 runtime 生命周期、transport HTTP/WS、data-contracts 行情、ui-primitives 界面、chart-engine 绘制与手势、chart-history 视口缓存。

## 实现

- 就地修复根因，同义逻辑只写一次。勿为假想需求加框架、服务、依赖、兜底或状态。保留必要校验、报错与恢复。替换时清理失效代码、配置、测试、文档及引用。
- 只维护当前格式。来源完整的可复现派生数据可重建。人工状态、原始数据、交易与不可重建证据先备份并验证可恢复，再一次性转换核对。不可逆丢弃须明确授权。
- 凭证不输出、不进 Git 或 UI。Longbridge SDK 只经 `data_service/longbridge/client.py`。与 Massive 不拼接、互补或交叉验证。保留 OHLC 校验与异常记录。GET 与选图只读。UI 不调用券商。Schwab 授权仅限本机同源，交易线只改草稿，写入单次不重试。禁止自动下单及特征自动设提醒。未经本轮明确授权，不向真实券商提交、修改或撤单。

## 验证与交付

- 优先真实数据和本机服务，必要时可停启。限定真实请求范围和终止条件。交易写入默认离线验证。仅为隔离风险或稳定复现用已有替身。模拟器只写临时库，不读凭证或回退真实接口。
- 根目录用 `.venv/bin/python -m pytest -q` 或 `node --test` 加测试路径。TS 改后先 `npm run build --prefix ui`。覆盖相关调用方，影响不明或明确要求才全测。按风险保留测试。
- 行为或契约变更只更新唯一来源，规则或入口变动才改 AGENTS。同步精简相关章节，保留业务不变量、非直觉设计的原因和必要反例，删去重复、过时及代码可直接推导的细节。
- 复查差异，报告本轮证据、环境和未验证项，不追加日常验证日志。
