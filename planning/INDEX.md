# Torque｜选股、入场与监控

[新窗口提示词](prompts.md) · [跨任务边界](DECISIONS.md) · [现有研究工具](../scan-v2/README.md)

**状态**　[G 主线整合](tasks/integration.md) 已完成。其余均是讨论稿。批次表示建议的先后，只有卡内明确依赖才需要等。目标是在相同看图时间发现更多有效机会，更早识别入场结构，减少无效打扰。

**分工**　Codex 负责 Torque、数据能力、图表、评估和两个 Bot。Gemini 在 Antigravity 主导 Learn Martin，使用 Torque 的数据与图表，返回案例证据和缺口。课例不会自动改变产品规则。

## 从哪里开始

- **Codex 第一项建议讨论 D**。先和 Gemini 对齐一个课例需要什么数据、哪些已有、哪些即将超出历史窗口。有现成数据的例子可以先练，缺数据的单独排期。
- **Gemini 同时讨论 L 的原课命题**。能用现有资料的先学，缺分时就列需求。大批量找相似案例前先按 E 留出评估样本。
- **Torque 日常使用**优先 A、M，两项互不依赖。C 用一张课例检验视觉一致性。三者都不等完整 Alpaca 库或整套课程。

## 按窗口选一张卡

| 阶段 | 卡片 | 需要定下的结果 | 依赖或交给谁 |
|---|---|---|---|
| 0 | [D 数据与 Alpaca](tasks/data.md) | 学习用数据清单、缺口、获取权限和历史库边界 | 与 L 核对一组课例，支持 E/C/S |
| 0 | [E 精度评估](tasks/evaluation.md) | 有效、漏选、及时、打扰和留出集口径 | 先于调参、批量选例和效果宣称 |
| 0 → 2 | [L Learn Martin · Gemini](tasks/cases.md) | 先给命题和数据需求，再交付规则卡、正反例、盲练 | 扩样用 D/E，批量看图用 C |
| 1 | [A 提醒降噪](tasks/alerts.md) | 手动线、余仓风险与普通状态如何共存 | 与 H、X 分开 |
| 1 | [M Manual Scan](tasks/manual.md) | Bounce、低点结构、Extended 和基础门槛 | 先理清语义，调阈值前用 E |
| 1 | [U ETF](tasks/etf.md) | 身份、白名单、独立候选及释义 | 与 M 对齐资格，和 B 分开 |
| 1 | [C torque-chart](tasks/chart.md) | 最小离线图、相同视觉与可见截止 | 用 L 样例验收，供 N/V 使用 |
| 1 → 2 | [N 图表标注](tasks/annotations.md) | 优先定机器证据格式，后议人工编辑 | C 的坐标、L/S 的实际例子 |
| 1 → 2 | [V VWAP / AVWAP](tasks/vwap.md) | 锚点与同源计算，后议跨周期投影 | D 的字段、L 的锚点证据 |
| 2 | [B 大盘](tasks/market.md) | 最少市场参照与代理标识 | D 的覆盖，行业 ETF 增益后验 |
| 2 | [S scan-bot](tasks/scan-bot.md) | 正式选股重算稳定，AI 独立复核 | 用 D/E 和 M 的事实。出图再接 N |
| 2 | [R From Bot](tasks/from-bot.md) | 来源语义、展示和人工入选 | 可先用现有 Research 讨论 |
| 2 | [H Dan 小时结构](tasks/hourly.md) | 先定义区间与反例，再静默对照 | 需要来源样例和 E，供 F/X |
| 3 | [F entry-bot](tasks/entry-bot.md) | 每 5 分钟只读复核全 Focus | 可先用人工计划或 H，Martin 部分单独等 L/E |
| 3 | [X 结构报警与动效](tasks/alert-design.md) | 哪些结构值得提醒，如何区分来源 | 复用 A，信号逐项验证，动效等用户样例 |

**延后课题**　行业 ETF 的额外价值归 B。Dan 深入和 Brian Shannon 教学复用 L 的规则卡，负责人另定。Review 更换来源需单独决策。均不阻塞第一阶段。

## 新会话和 worktree

1. 从包含这份 INDEX 的 `scan-v2-advanced` 提交创建新分支。先读当前 Torque 工作树的 [AGENTS](../AGENTS.md)、本页和目标卡。需要跨任务取舍再查 DECISIONS。不要默认回主工作树编辑，也不要把课程项目里的 torque 副本当作本分支。
2. 新 worktree 继承代码和文档，不继承本机行情库、账户快照、课程、依赖或密钥。涉及数据先看 [本机读取](../docs/domains/data-access.md)，界面看 [UI 约定](../ui/AGENTS.md)。只读分析不触发上游或交易。
3. 只讨论时在回复交接。明确要求落盘后只更新本卡，记录日期、已确认、未决、证据、下一步和受影响编号。多窗口不同时改总表。跨 worktree 交接时附上任务卡的提交号，接收方核对版本，未合并的改动不会自动同步。汇总时再统一调整阶段和共用决定。定型后迁回领域规范，清理 planning 不触碰程序输入。
