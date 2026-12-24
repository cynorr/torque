# G｜已整合 main

2026-12-24，scan-v2-advanced 从 996baff 快进至 origin/main 的 7a6279a，包含 #19 本地快照、#20 文档重构。现有研究路径与主线快照任务共存。无需重复 G。研究代码与首版规划收录在 `aa57383`，已跟踪的拆股快照另存于 `574ec46`。新 worktree 从包含本轮 planning 的后续提交创建。

- 正式规范按 [AGENTS](../../AGENTS.md) 定位。[数据访问](../../docs/domains/data-access.md) 以已有本机文件为准。正式服务分别发布 market.json 与 holdings.json，先核对各自时间、字段和会话。只读分析不启动服务、不刷新、不把账户材料另存到研究库。
- [Research 归属](../../docs/domains/watchlist.md#research)、[交互](../../docs/domains/list-interactions.md#research) 和[请求校验](../../docs/shared/transport.md#状态与写入) 已迁入主线结构。研究证据仍在 runtime/scan-v2，快照另在 runtime/snapshots。导师库和提示是运行输入。
- [合并前研究证据](../../scan-v2/evidence/research.md) 和 [Alpaca 原始库提案](../../scan-v2/evidence/alpaca.md) 仅供追溯。后者未实施。后续任务见 [入口](../INDEX.md)。
