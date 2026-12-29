# 离线研究与 Scan 发布

- **Backend** [命令](../../data_service/research/__main__.py) · [截面](../../data_service/research/market.py) · [查询](../../data_service/research/query.py) · [历史](../../data_service/research/history.py) · [批次](../../data_service/research/session.py)
- **Inputs** [导师库](../../data_service/research/knowledge.py) · [逐股提示](../../config/research/Single-stock-review.md) · [参照与 ETF 配置](../../config/research.json)
- **Verify** `tests/test_research.py` · `tests/test_scan_integration.py`
- **Shared** [Research 名单](watchlist.md#research) · [Massive 日线](massive.md) · [Alpaca 分时](alpaca.md)

研究由用户主动发起。T 是日线完成日，D 是下一交易日。只用截至当时可见的市场证据，先固定截面和待评范围，逐股查反证，最后一次性发布。不得使用账户、人工名单或未来价格。不会自动改 Focus、设置提醒或下单。

## 查询与发布

在仓库根目录执行。无需启动服务。先按[运行说明](../shared/runtime.md#massive-操作)确认已发布的日线和证券目录。下列 CLI 会写本地研究记录，纯只读任务按[本机数据索引](data-access.md)查看现有材料。

逐步运行下列命令。`snapshot` 默认取最新完成日，也可指定 `--date YYYY-MM-DD`。把输出的 `snapshot_id` 赋给 `sid`，把 `start` 输出的 `run_id` 赋给 `rid`。按项目准则把执行者的来源赋给 `research_source`，实际模型名赋给 `model_name`。来源仅允许 GPT 或 Gemini，由执行者声明，CLI 不探测宿主。对比时用同一 snapshot_id 独立评审，按 source 和 run_id 比较发布结果，重合股票分别计入各自样本。凭证不传给模型。

```bash
research_cli() { .venv/bin/python -m data_service.research "$@"; }
research_cli snapshot
research_cli start "$sid" --source "$research_source" --model "$model_name"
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

- 独立查询不计入批次。`--run` 与 `--reason` 成对提供。history 也可带 --assess 直接加入一个待评标的。--brief 9 仅显示最近九根日线 OHLCV、更早区间高低及日期、最新均线及 ATR。--limit 决定原始取证长度。去掉 --brief 即可复查同一切片，引用编号不变。
- 一次只用一种来源标识 GPT 或 Gemini。多次提问可在同一 Python 进程复用 market.load 返回值，传入 `__main__.run` 的 `loaded` 参数。每次记录查询式、完整命中、显示范围与实际输出大小。历史分时需显式选择 alpaca 或 sip，研究没有 Longbridge 调用。
- 历史数据在工作台日线库升级后可能无法继续补取。已冻结的截面与证据仍保留。不要把旧快照 ID 与新日线拼在一起。

## 怎样缩小和扩大范围

- `--pool all` 默认取 T 有日线的所有代码。`base` 只对非 ETF 复用[股票准入与 RFL 排名](massive.md#独立配置与处理顺序)，MDV20 以美元成交额中位数计算。`rfl_top`、`growth_top`、`momentum` 分别看原三榜、涨幅三榜和并集。各榜按基础池独立排序并共用 [scan.json](../../config/scan.json) 的榜长。榜长只影响榜内标记。任意池都能单独查询。
- `context` 由 [research.json](../../config/research.json) 指定，与已发布的同名推荐文件分属配置目录和运行目录。ONEQ 是 IXIC 的代理。背景查询单列 index_proxies，index_series 为 not_loaded 表示未加载真实指数。缺失代码列在 `missing_context`。`etf`、`non_etf`、`unknown` 按证券目录分开，不靠 Additional Info 猜身份。该标记不能识别杠杆、反向或单股产品，推荐资格仍须另行核实。
- `--symbols` 可补查多个代码，返回 `absent` 和 `outside_pool`。T 不在场的代码可用 history 查看最后可见日。优先使用截面原始代码，保留优先股等混合大小写。
- 重复 `--where` 取交集，支持 =、!=、>、>=、<、<=，布尔值 true/false，缺值用 =null 或 !=null。同一母集列出每个条件的真、假、未知，以及累积交集。不同问题可以分别查再按代码取并集。只解析列、比较符和值，不执行表达式。
- `--stats` 对完整命中集计算数值列的样本、缺失、正值数和分位数。`--fields '*'` 可查看所有列，建议加 `--limit 1`。用 `--sort ret21 --descending` 排序，缺失排最后。默认全量，`--offset`、`--limit` 显式分页。下一页用 `next_offset`，终页为 null。命中数和证据文件中的代码集始终覆盖整次查询。

## 如何解释事实

| 字段 | 含义 |
|---|---|
| count、start、open/high/low/close、volume、turnover | 至 T 最近至多 1,000 根实际日线的样本数、起算日、T 日美元价格、股数、美元成交额 |
| retN、relative_spy、relative_qqq | 默认 1、5、21、63、126 根间隔的收盘涨幅百分数，需要 N+1 根。建快照时可用 `--windows 3 10` 增补窗口。相对变化为 21 根涨幅之差，单位为百分点 |
| adr20、mdv20、rfl1m/3m/6m | 沿用原算子。历史不足时按实际样本计算，结合 count 查看。收盘涨幅窗口不足时为 null |
| gap、inside、higher_lows3、low5_change | 开盘相对昨收百分数，当日高低被昨日包含（含相等），三低严格抬高，最近五根最低点相对再前五根变化百分数 |
| high5/20、low5/20、to_high5/20 | 含当日的区间高低及从收盘回到区间高点所需的百分比 |
| range3_adr、vol3_ratio、turnover_ratio | 近三日平均振幅除以 ADR20，近三根总量除以再前三根总量，当日成交额除以 MDV20。零分母为 null |
| break5、prior_pivot、retest5 | 收盘严格超过前五高。prior_pivot 取昨日之前五根的最高价。retest5 要求昨收越过该位且今日范围覆盖它，未判断收盘守住或首次回测 |
| ema10/20、sma50、emaN_pct、emaN_down_age、emaN_recover_age、emaN_wick_reclaim | 均线、收盘相对均线百分数、最近收盘下穿及其后收复距今根数（当天为 0）、当日最低低于且收盘不低于均线。再次下穿清空前次收复 |

日线先按完整历史计算均线和 ATR20，再截取展示窗口。日线 history 可用 `--ema 9 21` 在默认 10/20 之外单独复算导师周期，未满周期返回 null。摆动点严格高于或低于两侧各两根，右侧第二根完成才可见，单列发生日与确认日。`--anchor` 从指定日算至 T，含首日，以复权日线成交额之和除以成交股数之和近似 AVWAP。无锚点数据则报错，区间缺日、缺金额或总股数为零则结果未知。周线按美东交易周聚合，标出 through、partial 和缺少的已到交易日数。日周线默认返回最近 60 根，可用 `--limit` 修改。

## 分时取证

`research_cli history "$sid" "$ticker" --period 1h --source alpaca --sessions 1`。周期可选 5m 或 1h。交易日含 T，返回缺格时刻。研究的小时桶要求组成的 5m 齐全，缺根时列入 `incomplete_hours`，与图表显示部分桶的口径不同。

- `alpaca` 读取 [Alpaca 共享库](alpaca.md)，按 T 复权，返回各日覆盖与因子。
- `sip` 仅查明确冻结的 SIP 切片。独立授权的 `research_cli sip "$sid" "$ticker" --date "$day"` 从 Alpaca 下载不晚于 T 的单日 split 口径 5m，保存在截面下，不覆盖已有切片。常规补库用 [ensure](alpaca.md#独立补数)，两种口径互不补缺。

## 导师材料

固定提示和原则由 `research_cli knowledge` 读取，按批次保存在 `guide.json`。只取一位导师时用 `--mentor kk` 或 `--mentor martin`。输入为 [KK](../../config/research/knowledge/kk.json) 和 [Martin](../../config/research/knowledge/martin.json)。独立判断只读指南，不读取答案。

`--mode practice` 只给题目和稳定编号，作答后用 `--mode review` 对照。按 `exercise` 对齐题目，按 `prompt_version`、`knowledge_version` 和 `mentor_versions` 区分修订。仅 `--mode verify --source-root <课程目录>` 读取外部字幕，核对文件摘要与时间定位，不判断教学内容。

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

核验协议固定目标日 Regular、Alpaca SIP 已闭合 5m、同一来源，实际收盘到期。开盘撤销先行，之后失效优先于确认。比较字段为 OHLC 之一，比较符支持 >、>=、<、<=，bars 为连续根数。多个步骤使用相邻且独立的闭合根，按顺序匹配，失败则重新寻找连续区间。无法判定先后、关键根缺失或复权口径不明时留作未知。该协议只规定后续检验方式，不会启动实时提醒或自动核验。需要其他周期、量能阈值或无法用上述条件表达的机会保留在研究记录中。

## 留存与成本

运行目录为 runtime/scan-v2/目标日/run_id/。单写入者。run.json、guide.json 保存运行身份与独立提示原文。queries.jsonl 记录证据编号与待评来源，原始证据在同一快照的 evidence 目录。decisions.jsonl 保留每次成功提交，按代码和假设去重。推荐另以 opportunity_id 跨日标识机会，每次发布分配新 plan_id。跨日关系由研究员显式沿用机会编号，当前没有自动唤醒或衔接旧案。

发布复查已登记的证据、时间和价格，先原子替换 daily.md，最后以 research.json 作为发布完成标记。没有该标记不消费日报。默认拒绝待评未完成的发布。明确 --partial 可发布带缺口的终版，冻结后另开新批。没有推荐时允许空数组。已发布批次禁止再次写入。coverage.checked 是已计算的截面数，assessed 是实际完成评审的去重代码数，complete 只表示正式待评处理完毕。realtime 为 null 表示未查工作台覆盖。

每个截面位于 `runtime/scan-v2/<snapshot_id>/`。单写入者。交易日、输入修订、目录时点、配置及截面内容确定 ID。冻结的 `market.json.gz` 可独立查询。日线补取在同一只读事务校验 Massive 版本。变化后保留已存证据，拒绝把新数据混入旧快照。历史来源缺当时首次接收时间，统一标记 retrospective，as_of 是行情截止而非模型当时已知时间。历史重建仍受后来复权与目录更新影响。

批次使用 `--run` 和 `--reason` 记录证据。`assessment_seconds` 从创建到末条决定，`elapsed_seconds` 计至发布，均含暂停。`query_output` 仅估计已登记的输出文本量，不代表实际计费。
