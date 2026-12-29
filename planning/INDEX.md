# Torque｜选股、入场与监控

[新窗口提示词](prompts.md) · [跨任务边界](DECISIONS.md) · [现有研究工具](../docs/domains/research.md)

**范围**　这里只列待办。完成后将有效契约移入领域文档，删除任务卡、提示词和入口引用。批次表示建议的先后，只有卡内明确依赖才需要等。目标是在相同看图时间发现更多有效机会，更早识别入场结构，减少无效打扰。

**分工**　Codex 负责 Torque 的产品开发、数据、评估与 Bot。Gemini 独立维护 `dyno`（`/Users/cyno/dyno`），负责 Martin、Dan 和 Brian Shannon 的课程拆解、案例库、离线 Replay 与练习图。Torque 只接收相关需求和可复核结论。

## 从哪里开始

- **数据与补数**见 [本机读取](../docs/domains/data-access.md) 和 [Alpaca](../docs/domains/alpaca.md)。
- **Torque 日常使用**优先 A、M，两项互不依赖。

## 按窗口选一张卡

| 阶段 | 卡片 | 需要定下的结果 | 依赖或交给谁 |
|---|---|---|---|
| 0 | [E 精度评估](tasks/evaluation.md) | 有效、漏选、及时、打扰和留出集口径 | 先于调参、批量选例和效果宣称 |
| 1 | [A 提醒降噪](tasks/alerts.md) | 手动线、余仓风险与普通状态如何共存 | 与 H、X 分开 |
| 1 | [M Manual Scan](tasks/manual.md) | 榜外发现、结构事实、分组与淘汰边界 | 先理清语义，调阈值前用 E |
| 1 | [U ETF](tasks/etf.md) | 研究推荐的 ETF 授权范围 | 独立于[人工 Scan](../docs/domains/massive.md#人工-scan-etf-白名单)和 Index |
| 1 → 2 | [N 实盘手工标图](tasks/annotations.md) | 水平线、区间框与 AVWAP 的编辑、持久化和跨周期投影 | 图表坐标与同源行情 |
| 2 | [B 市场背景研究](tasks/market.md) | 单指数、宽基组合与行业代表的选股增量 | E 的对照口径 |
| 2 | [S scan-bot](tasks/scan-bot.md) | 正式选股重算稳定，AI 独立复核 | 用 E 和 M 的事实 |
| 2 | [H 小时结构验证](tasks/hourly.md) | 用 Torque 小时桶对照 H0 与 ADR | 用 E 评估，供 F/X |
| 3 | [F entry-bot](tasks/entry-bot.md) | 每 5 分钟只读复核全 Focus | 先用人工计划或已确认的 H，新增课程条件看 dyno 证据与 E |
| 3 | [X 结构报警与动效](tasks/alert-design.md) | 哪些结构值得提醒，如何区分来源 | 复用 A，按 E 逐项验证 H 和 dyno 候选，动效等用户样例 |

## 新会话和 worktree

1. 从包含这份 INDEX 的 `scan-v2-advanced` 提交创建新分支。先读当前 Torque 工作树的 [AGENTS](../AGENTS.md)、本页和目标卡。需要跨任务取舍再查 DECISIONS。不要默认回主工作树编辑，也不要把`dyno/viewer/`当作本分支。
2. 新 worktree 继承代码和文档，不继承本机行情库、账户快照、课程、依赖或密钥。涉及数据先看 [本机读取](../docs/domains/data-access.md)，界面看 [UI 约定](../ui/AGENTS.md)。只读分析不触发上游或交易。
3. 只讨论时在回复交接。明确要求落盘后只更新本卡，记录日期、已确认、未决、证据、下一步和受影响编号。多窗口不同时改总表。跨 worktree 交接时附上任务卡的提交号，接收方核对版本，未合并的改动不会自动同步。汇总时再统一调整阶段和共用决定。定型后迁回领域规范，清理 planning 不触碰程序输入。
