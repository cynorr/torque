# Phase 1 · 本机行情研究工具

v0.5 · [任务入口](README.md) · [实现](../data_service/research/) · [验证记录](evidence/research.md)

先用 Python 在本机算全市场，再按问题返回统计、代码或逐股数据。全部结果都是行情证据。[Phase 3](Phase-3.md) 管理判断和日报，正式发布后供 [Research](../docs/domains/watchlist.md#research) 读取。行情工具不改名单、提醒或订单。除了显式的 `sip` 命令，其余操作均离线。

## 从一份截面开始

在 Torque 根目录使用项目虚拟环境。需要已发布的 Massive Daily 和本机 Nasdaq Trader 证券目录，准备方式见 [Massive 操作](../docs/shared/runtime.md#massive-操作)。无需启动工作台。直接运行 `snapshot` 默认选最新已发布的完成日，输出含 `snapshot_id`、T、下一交易日 D、目录时间、来源版本及覆盖。下例在 shell 中提取 ID。

```bash
research_cli() { .venv/bin/python -m data_service.research "$@"; }
sid=$(research_cli snapshot --date 2026-12-18 | .venv/bin/python -c 'import json,sys; print(json.load(sys.stdin)["snapshot_id"])')
research_cli query "$sid" --pool base --stats --fields ret1,ret21
research_cli query "$sid" --pool context --fields symbol,context,ret1,ret21
research_cli query "$sid" --pool base --where 'higher_lows3=true' --where 'inside=true' --where 'ret21>0' --fields symbol
research_cli query "$sid" --symbols NUVB TRUP QQQ --fields symbol,kind,eligible,momentum,ret21,inside
research_cli history "$sid" TRUP --period 1d --anchor 2026-12-15 --limit 10
research_cli history "$sid" NUVB --period 1w --limit 8
research_cli history "$sid" RBLX --period 1h --source review --sessions 1
```

在本机验证时，上述三项条件在全截面命中 330 个，在基础池中命中 45 个，包含 NUVB。TRUP 与 QQQ 可直接补查。条件只用于演示，研究者可以更换。可直接用本轮已生成的 ID 查询历史截面，Daily 升版后补取新序列须重新建快照。

| T 与快照 ID | 全截面 | 基础池 | RFL 三榜去重 | 收盘涨幅三榜去重 | 六榜去重 | 涨幅榜新增 |
|---|---:|---:|---:|---:|---:|---:|
| 2026-12-18-a29c349c5eb75400 | 12,654 | 801 | 138 | 159 | 187 | 49 |
| 2026-12-21-15bb5cc1f3269ff3 | 12,885 | 762 | 143 | 156 | 186 | 43 |

## 怎样缩小和扩大范围

- `--pool all` 默认取 T 有日线的所有代码。`base` 复用 [原准入与 RFL 排名](../docs/domains/massive.md#独立配置与处理顺序)，MDV20 以美元成交额中位数计算。`rfl_top`、`growth_top`、`momentum` 分别看原三榜、涨幅三榜和并集。各榜按基础池独立排序并共用 [scan.json](../config/scan.json) 的榜长。榜长只影响榜内标记。任意池都能单独查询。
- `context` 由 [research.json](../config/research.json) 指定，与已发布的同名推荐文件分属配置目录和运行目录。24 个市场和行业 ETF 加一个 IXIC 代理 ONEQ。背景查询单列 index_proxies，index_series 为 not_loaded 表示未加载真实指数。缺失代码列在 `missing_context`。`etf`、`non_etf`、`unknown` 按证券目录分开，不靠 Additional Info 猜身份。目录日期 2026-10-05，12 月 21 日分别有 5,603、6,471、811 个。ETF 中用 `mdv20>=15000000` 与 `adr20>=4` 试查命中 137 个。该标记不能识别杠杆、反向或单股产品，推荐资格仍须另行核实。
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

## 分时按来源显式取证

`--period 5m` 或 `1h` 必须选来源。默认 1 个交易日，`--sessions` 向前延伸且包含 T。仅 Regular，按当日开收盘生成网格。每小时必须具备所有组成根，09:30 至 10:00 为首桶。返回缺失时刻和未成桶小时，不推断缺根原因。

- `--source review` 只读本机 Massive Review 已发布的复权 5m 表。首次查询保存该日该股的切片和实际提取时间，同快照复用，空切片也保留。RBLX 在 12 月 18 日有 78 根 5m，聚合出 7 根 1h。
- `--source sip` 只读明确请求过的独立缓存。日常只读分析不执行采集。独立研究显式采集历史行情仅支持 Alpaca，命令为 `research_cli sip "$sid" RBLX QQQ`，按需加 `--date` 选择不晚于 T 的单个已闭合交易日。只读后端 alpaca 分组，指定历史 SIP、split 复权和 5Min，逐页校验并保存接收时间。已有切片不会覆盖。两种来源互不补缺。2026-12-22 未连通 Alpaca，在线权限与数据覆盖待核实。

## 可重复性与成本

每个截面位于 `runtime/scan-v2/<snapshot_id>/`。单写入者。交易日、输入修订、目录时点、配置及截面内容确定 ID。冻结的 `market.json.gz` 可独立查询。日线补取在同一只读事务校验 Massive 版本。变化后保留已存证据，拒绝把新数据混入旧快照。历史来源缺当时首次接收时间，统一标记 retrospective，as_of 是行情截止而非模型当时已知时间。历史重建仍受后来复权与目录更新影响。

CLI 查询、取证和成功的 SIP 采集返回 evidence 编号，`evidence/<编号>.json` 保存请求、完整命中代码和本次结果。`snapshot.jsonl` 追加执行时间、编号、输出字节和粗略 token 数。直接调用 Python 的 `market.load`、`query.query`、`history.history` 可复用对象，CLI 负责留存查询记录。此处数值只反映输出文本规模，未含提示、图表和推理。估算按每 1–3 位数字、每段英文字母、其余逐字符计，不等同于具体 tokenizer。

| 12 月 21 日返回内容 | UTF-8 字节 | 粗估 token |
|---|---:|---:|
| 基础池 ret1、ret21 分布 | 563 | 320 |
| 六榜 186 个代码七列明细 | 15,763 | 8,484 |
| 基础池 762 个代码七列明细 | 63,495 | 34,804 |

七列固定为 symbol、close、ret21、ret63、ret126、adr20、mdv20。全量计算在 Python 完成。模型先读摘要和必要字段，能按需查遍命中集。实际模型用量另计。
