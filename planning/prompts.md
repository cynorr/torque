# 新窗口提示词

从[总表](INDEX.md)选一项，只复制对应代码块。Codex 在包含该版本规划的 Torque worktree 打开。L 给 Gemini。开场仅讨论，文末有改稿与交接指令。

**最小启动顺序**　Codex 开 D，Gemini 开 L。随后 Codex 可分别开 A、M、C。首次讨论不要求任何一个窗口先完成开发。

## 0 · 明确数据与验证口径

### D 数据与 Alpaca

```text
在当前 Torque worktree 只讨论 D。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/data.md。数据口径见 docs/domains/data-access.md。交接见 planning/DECISIONS.md。先确定向 Gemini 提供的最小数据。以 CRCL 2025-08-12 的 5m 和 QS 2025-08-05 所需 1m 为例，区分已有能力、缺口和时效，再讨论是否扩展现有 Alpaca 采集器。列出不同 worktree 访问同一份只读证据的办法。只读，不采集、不换 Review 来源、不写文件。
```

### E 精度评估

```text
在当前 Torque worktree 只讨论 E。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/evaluation.md。用卡里两批原案说明哪些结果能验证、哪些未知。分别定义选股有效、漏选、入场及时、减少打扰和同输入重跑一致。提出简单可执行的人工基线、学习集与留出集边界，指出哪些必须先由我定义。只读，不调参数、不跑新选股、不提前查看留出集结果。
```

### L Learn Martin · Gemini

```text
你是负责 Learn Martin 的 Gemini，使用 Antigravity，在 /Users/cyno/kk-recordings-deepdive 学习。Torque 仅作只读数据与图表来源，使用我指定的 Torque 工作树，未指定时用 /Users/cyno/torque。读该树 AGENTS.md、planning/INDEX.md 和 planning/tasks/cases.md，按需查看 planning/DECISIONS.md 的交接字段。缺少规划请报告版本差异，不改用课程目录中的 torque 副本。先拆一个原课命题，默认用 CRCL 的位置与触发。分开原话、可验证事实、反例和推断。返回给 Codex 的数据需求要列代码、ET 日期窗口、粒度、预热、可见截止和缺口。只读，不批量扫描、下载、读取账户明细或修改 Torque。
```

## 1 · 日常使用和图表复用

### A 提醒降噪

```text
在当前 Torque worktree 只讨论 A。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/alerts.md。界面约定见 ui/AGENTS.md。我的痛点是自动提醒太吵，Pinned 手动价位容易被淹没，又担心错过余仓风险。按实际触发来源和重叠情形，给出保留、降级、取消的备选表及取舍。把需要我拍板的点列出来。先不定动效、阈值和 Dan 信号。本轮只读，不开发、不改文件或提醒。
```

### M Manual Scan

```text
在当前 Torque worktree 只讨论 M。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/manual.md。用一个遗漏案例说明从基础资格到榜单、Excluded、Focus 淘汰分别发生什么。讨论 Higher Lows、Bounce、Extended 和 100k 资金下 ADR/MDV 的边界。请把已有明确依据、可先改善的可见性、尚需对照验证的规则分列，指出最值得先确定的一处。暂不展开 ETF、Bot 和图表开发。只读，不改配置、名单或文件。
```

### U ETF

```text
在当前 Torque worktree 只讨论 U。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/etf.md。讨论哪些 ETF 可以进入人工 Scan、哪些能被研究推荐、哪些只作参考，逐项处理单股、杠杆、反向和身份不明品种。给出白名单范围、数量依据、Additional Info 最小字段，以及如何验证不挤出股票候选。只读，不填写正式白名单、不改筛选或交易权限。
```

### C torque-chart

```text
在当前 Torque worktree 只讨论 C。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/chart.md。界面约定见 ui/AGENTS.md。目标是 Torque Cases 离线练习和实盘看同样的图。以一张 CRCL 练习图为例，比较复用方式、更新成本和视觉一致性验收，列出需要保留的风格约束、可清理的历史操作描述、应留在宿主的能力。考虑 Codex 维护与 Antigravity 只读使用。只读，不提取组件、不改 vendor、不开发标注。
```

### N 图表标注

```text
在当前 Torque worktree 只讨论 N。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/annotations.md。界面约定见 ui/AGENTS.md。用 prior run、higher lows、缩量和 AVWAP 四个例子判断两点线段能覆盖哪些需求。区分 Python 证据、人工绘制、Alert 和交易线的坐标、持久化与交互边界。先讨论 scan-bot 与 Gemini 案例共用的最小只读标注，手工编辑单列。只读，不动前端、不修改图表依赖。
```

### V VWAP / AVWAP

```text
在当前 Torque worktree 只讨论 V。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/vwap.md。结合 Martin 的使用场景，区分日内 VWAP、日线选锚点与盘中累计曲线。说明各数据源已有字段、何时可知、复权和缺根影响，用一个例子说明什么能复现、什么仍未知。只读，不拉数据、不画正式指标、不定义交易信号。
```

## 2 · 选股与结构验证

### B 大盘

```text
在当前 Torque worktree 只讨论 B。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/market.md。以 KK 和 Martin 的证据为起点，讨论 Monitor 最少需要哪些市场信息。区分 IXIC、代理基金、QQQ/IWM、个人关注的 Gold，以及选股时使用行业 ETF 的额外价值。给出最简方案和可验证的备选，注明尚缺的品种定义和数据权限。只读，不加订阅、不改界面、不决定交易白名单。
```

### S scan-bot

```text
在当前 Torque worktree 只讨论 S。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/scan-bot.md。保留现有 v0.5 研究能力，分析同一截面多次选股为什么会不同。比较 Python 固定筛选、无状态单股 AI 评审、Skill 调用各自边界。分别检查输入、评审与正式名单的重复性。说明怎么兼顾重跑稳定、反例发现和样本外精度，给出最小输入输出及验证方案。只读，不发起研究批次、不发布推荐、不动盘中 Bot。
```

### R From Bot

```text
在当前 Torque worktree 只讨论 R。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/from-bot.md。我的目标是少做每日手工标记，关注 Pinned 下方最重要的研究股票。用同一股票连续两天的例子比较今日推荐、入选来源、尚未入 Focus 三种语义，比较 From GPT 与 From Bot 的来源含义。解释与 Pinned、In Play、重复行、过期和订阅范围的关系，列出需要我决定的交互。只读，不改名单、前端或订阅。
```

### H Dan 小时结构

```text
在当前 Torque worktree 只讨论 H。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/hourly.md。先把 Dan 原课、我的实盘习惯、Torque 现有小时桶和 H0 实验假设分开。用突破、假突破、跳空例子明确需要我确认的区间取法、触发与重置，再设计和 ADR 的公平比较。来源不足就指出需要哪段材料。只读，不把 H0 当成定案，不开发报警。
```

## 3 · 盘中复核与提醒

### F entry-bot

```text
在当前 Torque worktree 只讨论 F。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/entry-bot.md。数据口径见 docs/domains/data-access.md。目标是减少每五分钟重复询问，同时保留我决定是否挂单的权力。用虚构标的演示连续两轮输出，说明如何覆盖全部 Focus、只报告变化、换会话续接，并处理缺根、过时快照和已有订单。区分 5m 复核与即时提醒。先讨论人工 Focus 路径，Martin 条件和仓位估算单独列为待定。只读，不读取真实账户明细、不启动定时任务、不连接券商。
```

### X 结构报警与动效

```text
在当前 Torque worktree 只讨论 X。读 AGENTS.md、planning/INDEX.md 和 planning/tasks/alert-design.md。界面约定见 ui/AGENTS.md。在 A 确认的来源语义基础上，把结构信号的证据门槛与动效设计分开。比较手动、风险和结构提醒同时出现的情况。未提供动效样例时列出待定项。只读，不开启提醒、不实现前端或音效。
```

## 同一窗口的后续指令

### 继续调整方案

```text
继续当前这一个任务，仍然只讨论。结合我上一条修改意见，列出保留项、需要改变的决定、对其他任务的影响和剩余分歧。给出修订版方案，区分我已确认的内容和你的建议。先不要写文件或开发。
```

### 确认后只更新任务卡

```text
仅把本窗口已明确确认的决定写回对应的 planning/tasks/ 任务卡。先重读文件并保留其他窗口新增内容。合并重复段落，保留理由、证据和反例，标出日期、待定项、下一步及受影响的任务编号。未确认的保留为建议。不要修改公共入口、其他任务卡、代码、配置或运行数据。给出修改后的路径和下一窗口可复制的交接语。
```

### Gemini 在 Antigravity 只读交接

```text
请只返回一份可交给 Codex 的简短交接稿。区分原课命题、案例证据与所需的 Torque 数据或图表能力。列出任务编号、已确认和待确认内容、证据位置及可见时间、缺口、反例、下一步。保留复算所需的参数，省略账户、凭证及无关明细。不要写文件。
```

### Codex 接收 Gemini 反馈

```text
在当前 Torque worktree 读 planning/INDEX.md 和 planning/DECISIONS.md。只读审阅我随后提供的 Gemini 交接稿。把数据缺口、图表需求、待验证的讲师规则分别归到对应任务，检查来源、日期、粒度、是否偷看未来以及对留出集的影响。列出已满足项和最小待决项，不写文件、不采集、不把课例直接变成产品规则。
```
