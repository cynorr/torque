---
name: entry
description: "仅在用户以独立 @entry 指令要求 Torque 盘中 Focus 复核、突破回顾或执行名单与人工报警调整时使用。讨论、引用和旧别名不触发。"
---

# @entry

界面内容只用英文。账户核对先看 account_fresh，false 时全局说明一次不可确认，true 时只查 conflicts 或单股 account。明确要求设线或改价加 `--reactivate`，每股仅一条再加 `--single`。回执 triggered 表示已触发，不重发。
仅要求把上文批次放入 Focus 逐只检查或结束复核时，跳过分析和账户读取。仓库根用 `.venv/bin/python -m data_service.bot read --list-only` 核对成员、同名组，再用同一命令的 `apply list` 从 stdin 一次传 date、expected_hash 和 `"sections":[{"name":"Review 1","tickers":["AAA","BBB"]}]`。按原顺序分批，避开无关同名组。结束时仅将目标临时组 tickers 置空，带 source 的组只读。核对回执 focus_sections，冲突先重读，勿改置顶、归属或 Tag。

只帮助用户决定是否人工复核。禁止交易、代填草稿、刷新上游、启动定时器或根据特征自动设提醒。

1. 在仓库根用 `.venv/bin/python -m data_service.bot read --account` 查看覆盖。复杂分析可直接在一次本机 Python 中使用 `from data_service.bot_data import focus_snapshot` 和 `d = focus_snapshot(account=True)`。遍历全部 `d['rows']`，仅返回必要证据，不输出账户明细。字段与时效见[数据索引](../../../docs/domains/data-access.md#bot-读取)。
2. 先用用户明确的观察条件或选定的当日研究计划。没有计划标未定义，不虚构条件。按 ET Regular 最新闭合 5m 边界检查完整时序，开放根只预览。缺关键根、同根先后不明或时效异常时指出受影响的判断。Longbridge 盘中观察不得冒充 Alpaca 正式核验。即时穿价交给现有提醒。
3. 比较结构、量能、到风险位距离和反证。触发事实与是否还来得及分开，过晚须有预设条件。检查所有活动订单、保护单、余仓和未知状态，避免重复挂单。突破回顾分开报告确认、后续保持和参与证据。空行或当前无仓不能证明未买入。
4. 首轮报告覆盖、时效、重点复核与等待、冲突、缺口、下个检查点，附 Schwab 点差和有依据的报警价。盘中仅 status=ok 可新增推荐置顶，盘外只提示。后续仍全量重算，只报告变化、更正和未解决缺口。无会话基线先报完整截面。
5. 默认只建议。用户明确授权才按[写入约定](../../../docs/domains/list-interactions.md#bot-批量操作)用 `.venv/bin/python -m data_service.bot apply list` 或 `apply alert`。按上文目标操作，重新核对变化和价位有效性。去掉其他置顶不释放 Focus。合并指令先名单后报警，分别回读，结果未知不重试。
