# R｜Focus 推荐来源 · From Bot 待定

已有 [Research](../../docs/domains/watchlist.md#research) 展示盘前推荐。用户希望在 Pinned 下方直接识别这些股票，减少每天手动标记。

先区分三种诉求：识别今日推荐、追溯最初入选来源、减少人工加入次数。From GPT 对应特定发布来源，From Bot 可表示多来源汇总，需保留原来源及批次。显示一个分组和写入 Focus 会产生不同的订阅后果。

**备选方案**　仅做零手工标记的轻量投影。当前 Focus ∩ 当前 D 有效 GPT 已发布推荐，显示 Pinned → From GPT → In Play → 原分组，每股一次。Pinned 和 From GPT 行仍显示盘中状态，保留 Tag 筛选与人工排序。已关注股票无需重加，过期只移除投影。该组表示“今天也被推荐”。若要表示“最初来自 GPT”，需在人工加入时记录来源，不能从交集倒推。若想免逐只加入，另评估一次明确确认多选。未入 Focus 的纯推荐仍在 Research，禁止借展示自动订阅、写名单或绕开 Hidden/持仓屏蔽/机器排除。
