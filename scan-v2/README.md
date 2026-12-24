# Torque｜选股与入场

**[复制新窗口提示词](prompts.md)** · [G 已整合 main 7a6279a](plan/integration.md) · 其余任务均待讨论，未授权开发。

目标是用相同的看图时间找到更多有效机会，更早识别可行动的入场结构，并减少打扰。三条主线是稳定选股、人工 Scan、Martin 实例训练。

## 一次只开一项

新窗口遵守根目录 [AGENTS](../AGENTS.md)，读本页和一张任务卡即可。卡内现状、历史样本与建议分开看。**阈值、算法、数量、UI 和验收草案都可调整。** 后续列是做决定或验证时需要的输入，不限制先讨论。各窗口不自动启动下游任务。

| 批次 | 任务卡 | 本窗口只解决 | 后续依赖 |
|---|---|---|---|
| 第一批 | [A 提醒降噪](plan/alerts.md) | 什么值得打断、手动与风险如何共存 | 不等 Martin 或动效 |
| 第一批 | [M 人工 Scan](plan/manual.md) | 漏选层级、Higher Lows、Bounce、Extended、基础门槛 | 改规则前用 E 检验 |
| 第一批 | [D 研究数据](plan/data.md) | 年限、粒度、覆盖缺口与采集范围 | 先标出临近过期的窗口 |
| 第一批 | [E 精度评估](plan/evaluation.md) | 有效机会、漏选、时机和盲测口径 | 与 D 先划留出集 |
| 第一批 | [L Martin 案例](plan/cases.md) | 原课命题、证据等级、正反例和练习 | 原课先行，扩样用 D/E |
| 第二批 | [C 图表复用](plan/chart.md) | 实盘和离线案例共用绘制与遮右 | 用 L 的首例验收 |
| 第二批 | [V VWAP / AVWAP](plan/vwap.md) | 锚点、计算和可见时刻 | D 字段、L 原课 |
| 第二批 | [B 大盘](plan/market.md) | 最少看哪些指数，如何检验 ETF 参考价值 | D 真指数覆盖、E 对照 |
| 第二批 | [U ETF 准入](plan/etf.md) | 独立候选和产品释义 | M 的名单边界 |
| 第二批 | [H Dan 小时结构](plan/hourly.md) | 区间、确认、失效与反例 | 原课或认可样例、E |
| 第二批 | [R From GPT](plan/from-gpt.md) | 每日推荐和历史来源的区别 | 现有 Research 即可讨论 |
| 第三批 | [S 盘后选股](plan/bots.md) | 重算稳定、可解释和泛化能力 | E、D。可先只用日线 |
| 第三批 | [F 盘中复核](plan/focus.md) | 每五分钟只读复核 Focus，减少重复判断 | H、A。可独立于 S |
| 第三批 | [N 图表标注](plan/annotations.md) | Python 证据与人工标记的表达边界 | C 坐标、L 样例 |

**精力有限时**，产品先谈 A、M，研究先谈 D、E，学习从 L 的一个命题开始。等用户提供动效参考再讨论提醒外观。行业 ETF 的实际增益、Martin 信号上线、Brian Shannon 等导师的扩展分别等 B/E、L/E、L 的结果，不提前并入首轮。

## 续接和归档

- 每项以自己的任务卡为准。默认讨论只读。获得文档修改指令后仅更新本卡，记录已确认、待定、依据、下一步及日期。跨任务变更列给相关窗口，不直接改别人的卡。Antigravity 只读时返回同样格式的摘要。
- 数据任务先读 [本机权限与时效](../docs/domains/data-access.md)，界面任务先读 [UI 约定](../ui/AGENTS.md)。不刷新上游、不改名单、提醒或交易。不同工作树先核实任务卡和研究代码的版本，未提交改动仅存在原工作树。
- v0.5 按需查 [行情](Phase-1.md)、[导师](Phase-2.md)、[发布](Phase-3.md)、[历史核查](Scan-v2-findings.md)。正式行为只维护在领域文档。删临时目录前迁移[逐股提示](Single-stock-review.md)和 [knowledge](knowledge/)，核对[加载器](../data_service/research/knowledge.py)与版本。保留 runtime/scan-v2 原始证据。
