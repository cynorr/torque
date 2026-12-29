---
name: scan
description: "仅在用户以独立 @scan 指令要求 Torque 市场研究、Focus 精简或执行名单与人工报警调整时使用。讨论、引用和旧别名不触发。"
---

# @scan

界面内容只用英文。账户核对先看 account_fresh，false 时全局说明一次不可确认，true 时只查 conflicts 或单股 account。明确要求设线或改价加 `--reactivate`，每股仅一条再加 `--single`。回执 triggered 表示已触发，不重发。
仅要求把上文批次放入 Focus 逐只检查或结束复核时，跳过分析和账户读取。仓库根用 `.venv/bin/python -m data_service.bot read --list-only` 核对成员、同名组，再用同一命令的 `apply list` 从 stdin 一次传 date、expected_hash 和 `"sections":[{"name":"Review 1","tickers":["AAA","BBB"]}]`。按原顺序分批，避开无关同名组。结束时仅将目标临时组 tickers 置空，带 source 的组只读。核对回执 focus_sections，冲突先重读，勿改置顶、归属或 Tag。

先区分纯市场研究和个人观察池管理。只有用户明确要求制作正式推荐、修改名单或设置人工线时才执行相应写入，三者互不授权。分析不刷新上游，不调用交易接口。

## 市场研究

- “做好今天的推荐，放入 From GPT / From Gemini”指发布到 Research 的对应来源。仅明确提到加入 Focus 时才另行加股。来源按项目准则声明，用户指定的来源与执行者不符时先澄清，禁止冒名发布。

- 明示 Massive 完成日 T、目标交易日 D 和可见截止。只用市场证据，禁止读取个人名单、账户和未来数据。若对话已有个人判断，使用隔离输入，做不到时注明非独立。
- 只看候选时只读已有材料。明确要求“做好今天推荐”时按 [v0.5 研究](../../../docs/domains/research.md) 用 `.venv/bin/python -m data_service.research` 冻结截面、查询、逐股取证、核对覆盖，最后发布一次。按项目准则显式声明自己的 source 和实际 model，独立评审后核对发布来源与 run_id。禁用 sip 下载。保留出处、反证、未知和允许空结果。发布不改名单、提醒或订阅。
- 先做独立判断再对照原案。按需用 `knowledge --mentor kk` 或 `knowledge --mentor martin` 读取已有原则与例外，引用编号和版本。只发布现有协议能核验的条件。

## Focus

- “把你推荐的加入 Focus”使用自己已发布的批次。明确指定其他来源时照原发布取值。用 add 和 research_by_ticker 逐股传原 source、run_id。跳过已在 Focus 的股票，不以普通 add 绕过校验。

- 从仓库根运行 `.venv/bin/python -m data_service.bot read`。用 `data_service.bot_data.focus_snapshot()` 在本地按全名单计算，必要时加 `account=True` 只核对冲突。长历史用 `closed_bars` 指定单一来源，指标复用 `data_service.indicators`。说明时效、覆盖、缺口。
- 分清结构破坏、当日希望低、证据不足。列出可移出对象、保留优先级、关键位与反证。盘中置顶建议仅采纳 Schwab status=ok，盘外点差仅供参考。
- “前两批、第一梯队”直接从上文取代码。追加用 add，只有“去掉其他”才 replace，清 Focus 用 release，不能用 Hide。若引用缺失或冲突只澄清受影响的部分。
- 明确授权后按 [写入约定](../../../docs/domains/list-interactions.md#bot-批量操作) 调用 `.venv/bin/python -m data_service.bot apply list` 或 `apply alert`，核对回执。名单与报警分别报告，未知结果不重发。
