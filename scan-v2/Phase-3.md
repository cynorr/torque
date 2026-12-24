# Phase 3 · 一次本机自主研究

v0.5 · [任务入口](README.md) · [行情命令](Phase-1.md) · [导师库](Phase-2.md) · [验证记录](evidence/research.md)

**运行方式**　用户主动发起一次研究，当前 Codex 会话或另一个明确标识的研究员读取冻结提示、提出问题、查行情并逐股给出结论。Python 负责计算、限定证据范围、记账、校验、生成两份结果。没有后台调度、外部模型 API 调用或自动交易。单独运行 start 只创建批次。研究结束后人工决定是否加入已有 Focus。

## 每日工作流程

1. 在项目根目录用 .venv 取得最新已发布的 Massive 截面。核对 T、目标日 D、来源版本、目录日期、缺失参照与盘前窗口。读取 start 返回的独立评审提示和两位导师的原则，沿用该批次保存的 guide.json。每个来源单独运行。历史模拟注明重建限制。
2. 先看全截面和基础池的广度、收益与波动分布，再看固定背景及动态 ETF。选择本次值得检验的问题。强势收紧、突破后回测、下穿收复、低波动池外、短历史和量价变化都可以独立提出。记录取舍理由。禁止按数量结束、强制推荐或从截图读特征。
3. 探索命中不自动变成待评。通过带 --assess 的条件、直接指定或主动复核将需要独立评审的代码纳入。分页只影响本次显示，待评覆盖整次命中集。查 status 看剩余代码。未深入的原因写入发布摘要。不要把未选中、失败和跳过混为一类。
4. 固定相同市场背景，独立检查每个标的的日线、完整窗口与反证。需要时再看周线和同源历史分时。先写当前判断，再按需核对旧计划。逐股输入不带旧名次、其他模型意见、人工名单或先前决定。单会话并非隔离的多次盲测。资料缺失应明确说明。不得读账户、持仓、新闻或未来价格。
5. 对每个假设提交一条结论。依据需指向日期、字段或可复核测量。检查价格已经越过、开盘跳过、反证、证据不足和同根次序未知等情况。等待写明再次检查的条件和期限。中断后继续原批，按 status 补齐，发布前复核。
6. 生成日报与结构化研究结果。报告标明覆盖范围、分时限制、时点、未验证事项和用量口径。仅在冻结之后才可以独立比较旧名单。后续价格检验留给 Phase 4，不能用结果改写原案。原工作台的行情、提醒与下单入口保持不变。

## 命令

以下为命令顺序示例，变量 sid、rid 取自前一步返回的 snapshot_id、run_id。model_name 由实际执行者填写。提示词和查询式可读，凭证不传给模型。

```bash
research_cli() { .venv/bin/python -m data_service.research "$@"; }
research_cli snapshot
research_cli start "$sid" --source GPT --model "$model_name"
research_cli query "$sid" --run "$rid" --reason '观察市场广度' --stats --fields ret1,ret5,ret21
research_cli query "$sid" --run "$rid" --reason '比较行业背景' --pool context --fields symbol,context,ret5
research_cli query "$sid" --run "$rid" --reason '独立核查收紧后的前高' --pool base --where 'inside=true' --where 'higher_lows3=true' --where 'ret21>0' --assess --fields symbol
research_cli status "$rid"
research_cli history "$sid" "$ticker" --run "$rid" --reason '量价与阻力位置' --ema 9 21 --limit 30 --brief 9
research_cli history "$sid" "$ticker" --run "$rid" --reason '核对周级阻力' --period 1w --limit 13
research_cli decide "$rid" < decisions.json
research_cli status "$rid"
research_cli publish "$rid" --summary "$market_and_selection_notes"
```

- 未指定 --run 的查询仍是 Phase 1 的独立查询，不计入批次。--run 与 --reason 成对提供。history 也可带 --assess 直接加入一个待评标的。--brief 9 仅显示最近九根日线 OHLCV、更早区间高低及日期、最新均线及 ATR。--limit 决定原始取证长度。去掉 --brief 即可复查同一切片，引用编号不变。
- 一次只用一种来源标识 GPT 或 Gemini。多次提问可在同一 Python 进程复用 market.load 返回值，传入 __main__.run 的 loaded 参数。每次记录查询式、完整命中、显示范围与实际输出大小。历史分时需显式选择 review 或 sip，研究没有 Longbridge 调用。
- 历史数据在工作台日线库升级后可能无法继续补取。已冻结的截面与证据仍保留。不要把旧快照 ID 与新日线拼在一起。

## 逐股接口

decide 从标准输入读取 JSON 数组。每批校验成功后追加 decisions.jsonl。下面是格式示例，示例代码、证据编号和价格来源需要换成该次实际值。

```json
[
  {
    "symbol": "TEST.US",
    "setup": "突破前高",
    "verdict": "watch",
    "opportunity_id": "TEST-20261217-base",
    "thesis": "推动后整理，三日低点连续上移。",
    "why_now": "前高与最近支撑已明确，下一交易日可以直接检验。",
    "counterargument": "量缩也可能反映需求不足。",
    "evidence_refs": ["0123456789abcdef01234567"],
    "key_levels": {
      "pivot": {"ref":"0123456789abcdef01234567","day":"2026-12-17","field":"high"},
      "floor": {"ref":"0123456789abcdef01234567","day":"2026-12-21","field":"low"}
    },
    "cancel_at_open": {"field":"open","op":">","level":"pivot","bars":1},
    "confirm_in_order": [{"field":"close","op":">","level":"pivot","bars":2}],
    "invalidation": {"field":"close","op":"<","level":"floor","bars":1}
  }
]
```

| verdict | 保存内容 | 处理 |
|---|---|---|
| watch | 完整计划和反证 | 唯一进入 recommendations 的结论 |
| wait | symbol、setup、thesis、counterargument、evidence_refs、next_step | 研究记录中保留复核与结束条件 |
| skip | 同 wait，可省略 next_step | 说明决定性反证 |
| insufficient | 同 wait | 指出待补证据，可只引用查询结果 |
| failed | symbol、setup、thesis 记录处理错误 | 未完成，可重试同一标的及假设 |

常规判断必须有本批次该股的日线。正式计划只接受 T 有数据的原始日线价格或均线，程序从指定证据的日期和字段取价，若填写 price 则必须精确匹配。缺少证券身份不能发布。ETF 需在生成截面之前有人工核实的分类记录，存于 config/research.json 的可选 verified_etfs 映射，以完整代码为键。仅接受 type 为 plain_industry 或 plain_theme、含 source 和不晚于 T 的 verified_on 日期的记录。当前未配置，背景参照不会自动成为推荐。

首个可执行协议固定目标日 Regular、Massive Review 已闭合 5m、同一来源，实际收盘到期。开盘撤销先行，之后失效优先于确认。比较字段为 OHLC 之一，比较符支持 >、>=、<、<=，bars 为连续根数。多个步骤使用相邻且独立的闭合根，按顺序匹配，失败则重新寻找连续区间。无法判定先后、关键根缺失或复权口径不明时留作未知。该协议只规定后续检验方式，不会启动实时提醒或自动核验。需要其他周期、量能阈值或无法用上述条件表达的机会保留在研究记录中。

## 留存与成本

运行目录为 runtime/scan-v2/目标日/run_id/。单写入者。run.json、guide.json 保存运行身份与独立提示原文。queries.jsonl 记录证据编号与待评来源，原始证据在同一快照的 evidence 目录。decisions.jsonl 保留每次成功提交，按代码和假设去重。推荐另以 opportunity_id 跨日标识机会，每次发布分配新 plan_id。跨日关系由研究员显式沿用机会编号，当前没有自动唤醒或衔接旧案。

发布复查已登记的证据、时间和价格，先原子替换 daily.md，最后以 research.json 作为发布完成标记。没有该标记不消费日报。默认拒绝待评未完成的发布。明确 --partial 可发布带缺口的终版，冻结后另开新批。没有推荐时允许空数组。已发布批次禁止再次写入。coverage.checked 是已计算的截面数，assessed 是实际完成评审的去重代码数，complete 只表示正式待评处理完毕。realtime 为 null 表示未查工作台覆盖。

assessment_seconds 从 start 到最后一条决定，elapsed_seconds 至发布，含期间暂停。两者均不含先前快照构建。query_output 汇总本批次登记的查询和取证文本，计量方法见 [Phase 1](Phase-1.md#可重复性与成本)。未纳入提示、答案、模型内部处理或缓存折扣。实际计费用量未知。
