# Schwab 账户与交易

本文件是 Schwab 账户与交易 产品范围、账户数据、交易交互及接入契约的唯一入口。开发遵循 [development-principles.md](development-principles.md)。[后端网关设计](schwab-backend.md) 维护认证、内存、恢复、协议及安全规则；当前集成方式以本文件为准。

## 范围与模式

三个模式对所有客户端共享。Monitor 展示 Schwab 持仓和交易区。账户、订单、历史和行情持续后台运行，持仓风险身份来自 Schwab 真实余仓。Review 的历史标记范围与归档规则见 [Review](review.md)。

正式服务启动即运行一份Schwab Runtime，与Longbridge同属现有Python进程。Scan Mock只开放Scan；模拟器和 --symbols 会话不读取Schwab凭证、不开放交易，Monitor双图仍可只读使用。正常入口：

```sh
.venv/bin/python -m data_service serve --mode monitor
```

配置和唯一网关实现维护在 `data_service/schwab_backend.py`。正式服务使用原 macOS Keychain service 和一份集成 Runtime。

## 重新授权

授权失效时，Monitor 的 Holdings 显示 **Re-authorize** 胶囊。点击后在 Google Chrome 完成 Schwab 授权，从地址栏复制完整回调 URL，回到 Torque 粘贴并点击 **Finish**。Chrome 显示本机回调页无法打开时，仍可复制地址栏。成功后账户和 Streaming 自动恢复。

首次设置 Keychain 应用密钥和命令行重新授权均使用原命令。

```sh
.venv/bin/python -m data_service.schwab_backend auth
```

## 账户字段与持仓表

[Holdings 快照](runtime-data.md#holdings-快照) 直接复用下述行集合和分类。账户状态仍以内存为准，不从快照恢复或触发刷新。

一个 symbol 一行，默认顺序为 Entries、真实 Holdings、其他活动订单、仅 Sold Today 的灰色尾行，不显示 section 标题。持仓、活动开仓单和当天平仓共用同一行。主行当前估值不使用 FIFO 成本重算，来源保持独立：

| 显示 | 来源与口径 |
| --- | --- |
| Net Liq | Schwab positions.marketValue；纯 Entry 使用母单股数 × 入场触发价，不计入持仓 Total |
| P/L | 多头用 longOpenProfitLoss，空头用 shortOpenProfitLoss |
| P/L % | 持仓浮盈 / (averagePrice × abs(quantity)) × 100；仅依赖当前 Positions |
| P/L Day | Schwab currentDayProfitLoss |
| 顶部账户总值 | Schwab currentBalances.liquidationValue |
| Days | 当前 FIFO 最老未清批次的买入日期；旧批卖完后转下一批 |
| Sold | 本轮累计平仓数量 / 本轮累计开仓数量 × 100 |
| Chg% / Ext | 共用 Longbridge Quote 与完成 Daily 修正基准 |
| ADR / CumVol / LocalVol | 共用 Intraday State，沿用 Regular 显隐 |

主行顺序为 Symbol、Sold、Net Liq、Days、P/L %、P/L、Chg%、Ext、P/L Day、ADR、CumVol、LocalVol。Sold 不显示列名，使用与历史日期一致的11px Muted灰色，保留列头区域的排序操作。金额取整数，P/L%与Chg%一位小数，成交价两位小数。Sold 为整数百分比，零留空，非零但四舍五入为零显示 <1%。主行、展开明细、账户值和 Total 的缺失数值留空。Ext 复用 [名单字段格式](ui.md#行与格式)，ADR 与量比共用 [盘中字段显示规则](ui.md#intraday-state-ui)。排序只影响余仓，Entries 固定前部，纯 Sold Today 固定灰色尾部。

Total Net Liq / P/L / P/L Day 仅汇总当前券商余仓；P/L Day Total 不合并已清仓交易，保持券商当前持仓口径。主行盈亏、账户净值和行情不等待历史整理成功；FIFO、Days、Sold 或明细成本不可用时只影响相应派生字段。账户、订单和历史分别保留自己的成功时间，不把视图生成时间当刷新时间。

持仓主行、实时价格颜色、未读波浪和暂停自动报警按钮复用 [Symbol 行模板](ui.md#symbol-row-template)。展开箭头位于 ticker 左侧，状态标记紧跟 ticker。铃铛位于末列，与 Focus 的铃铛中心对齐。

## 持仓布局、选择与自然宽度

Holdings 位于 Monitor 上卡的共用顶栏下方，Focus 位于下卡。Holdings 标题复用名单 Section 的折角、文字缩进和计数，靠近下方列名，账户净值靠右。展开时列名紧贴共用表头分界线，持仓按内容平铺，Total 下方留 8 px。整体折叠并记忆，折叠时隐藏分界线。账户总值显示为整数。最后成功账户更新时间不足一分钟时隐藏，延迟时显示原成功时间。见 [List UI](ui.md#独立-holdings-入口)。

认证或账户及订单快照刷新失败的原因胶囊位于 Holdings 计数右侧，留 20px 间距，同一行显示，折叠时仍可见。重新授权的表单和反馈位于共用分界线下。沿用最近成功快照与更新时间，恢复后移除胶囊。单股 Longbridge 报价错误使用 Symbol 旁的局部图标。具体样式见 [Warning](ui.md#warning)。

一个symbol一行，持仓选择与Watchlist保持独立。名单刷新、Filter或从Focus删除同ticker不抢走持仓选择；选中账户行消失时先选首条持仓，再回名单。主行及明细随报价复用节点，排序不修改后端数据或workspace。

表头、主行、展开明细和 Total 共享 Grid 轨道，数据列按可见内容定宽，数值右对齐。Total 使用常规字重，上沿用 0.5 px 实线，颜色复用 Chart pane 的分隔线灰。余量由末位操作列吸收，铃铛和 Focus 对齐。Ext 与盘中状态列沿用 Focus 的字段最小宽度，长数值或展开明细可提高 List 的最小宽度。开收盘宽度预留、行间隙和默认 List 宽度见 [UI 总规范](ui.md#宽度与视觉)。

## 历史范围与成交链

Monitor 持仓历史只接受股票和 ETF 的多空成交。字段为 assetType=EQUITY、有 orderId，Transactions 为 TRADE/VALID，正数 OPENING 为买入，负数 CLOSING 为卖出，负数 OPENING 为卖空，正数 CLOSING 为回补。期权腿、无 orderId 的记录直接跳过，不用 activityId 补造订单，不猜配、不引入对账或特殊操作恢复框架。有 orderId 的重复 Transactions 记录仍用其原生 activityId 去重。

Transactions 在启动和纽约跨日读取最近 365 天，复用原认证和 GET。Monitor 的归一成交与 FIFO 常驻内存，重启后从券商重建。成功响应同时供 Review 归档标记。达到 3000 条上限视为截断，保留上次成功历史。历史读取错误独立于交易 REST 健康与当前持仓。

Transaction 成交时间优先取 `time`，缺失时取 `tradeDate`，日期按纽约时区。Monitor 历史按交易日选择一个来源。

- 今天之前的成交只使用 Transactions，同一 orderId 的股票成交汇总数量、金额与实际成交时间。
- 今天的持仓历史只使用现有 Orders 中完全成交且带 executions 的 BUY、SELL、SELL_SHORT 和 BUY_TO_COVER。沿用最近 59 天创建的订单范围。持仓历史不增加部分成交或跨日分批处理，独立 Fills 浮窗按 [Trade Feedback](#trade-feedback) 读取当日分笔。
- 同一订单不叠加两份数量；当天 Transactions 不参与，纽约跨日后该日期交给 Transactions。历史尚未补齐时派生缺值，不用昨天的 Orders 猜补。Entry、未触发 Stop 和撤单不充当实际成交。

历史涉及的其他 ticker 不扩大正式行情订阅。普通行情范围只按 Longbridge 数据要求维护。

## FIFO、Days、Sold 与主行标记

Positions 数量为多头股数减空头股数。从绝对股数倒序处理本方向的成交，遇到开仓减去股数，遇到平仓加回股数；第一次回到零即找到本轮起点。更早轮次不参与当前轮次。负数不是清仓边界，无法建立可靠顺序或数量不符时派生缺值，不把负数清零猜测。

本轮再按时间正序执行 FIFO：开仓追加批次，平仓扣除最老余仓批次，扣完转下一批。只使用成交价与 Decimal 数量计算税费前价差。主行仍只有一个 symbol，多批次在展开明细中显示。

- Days 取 FIFO 队首剩余批次日期。买入当天为0；自然日差不超过7时只计周一至周五，不处理休市日；超过7直接取自然日差。纯清仓行冻结最后清仓前余仓的 Days。
- Sold 统计从零建仓到再次归零的整轮累计平仓/开仓。加仓扩大分母；完全清仓为100%，当天重新买入开启新轮并清零进度。
- 未在窗口内找到本轮起点时，窗口前余额作为未知旧批次参与 FIFO，不编造其成本或买入日期。旧批次仍剩余且已成功读取完整窗口时 Days 显示 >1y；旧批次已卖完，只剩窗口内批次时 Days 正常计算。整轮分母缺失则 Sold 留空；无法确定的成本及盈亏留空。

主行最多显示一个自然宽度的标记。空仓挂卖空入场单或有空头余仓时显示 `Short`，优先于其他标记。有活动买单时，有余仓显示 `Add`，无余仓显示 `Entry`。有余仓且无活动买单时，纽约当天有已确认买入成交则显示 `NEW`。其余留空。日期独立于 Days 起点。纯 Entry 的 ticker 常态使用中性灰，强色价格底使用共用文字规则。完全清仓的尾行使用清仓灰色。

## 展开明细与 Sold Today

空头明细使用 Short 和 Cover，回补盈亏按对应 FIFO 卖空金额减回补金额计算。下拉每条记录单行，显示当前轮次的逐笔 Buy/Sold、当天更早结束轮次的 Buy/Sold，以及真实 Entry/Stop。不把历史已结束旧轮次铺入当前持仓，不再生成一条虚构的平均成本 Buy。

- Buy：按真实买入订单分别显示日期、原买入金额、数量、成交均价；Days/P/L两项留空。
- Sold：按真实卖出订单显示日期、金额、FIFO买入成本对应的税费前价差与比例、卖出时 Days、数量及成交均价。一笔卖出跨多个批次时内部累加成本，界面仍只显示一条 Sold；缺对应成本时盈亏留空。
- Entry：入场单行显示股数、计划入场价和名义金额。保护 Stop 紧跟母单单独成行。母子单组由可撤母单提供一个圆形 ×，取消联动由券商处理。
- Stop：每张真实活动 SELL STOP 或 BUY_TO_COVER STOP 显示股数、止损价和名义金额。P/L % 与 P/L 按多头止损价减成本基准、空头成本基准减止损价估算，分别除以成本基准和乘以该 Stop 的股数。保护 Stop 用母单计划入场价，独立 Stop 用券商当前持仓均价。缺成本或价格时盈亏留空。独立 Stop 按 `cancelable` 显示圆形 ×。

Buy、Sold、Short、Cover、Entry、Stop 明细均使用透明背景，共用平级树线表达同一 symbol 的归属，横竖线统一为 1 px。已成交 Buy/Sold 或 Short/Cover 按时间排列，使用 Muted 灰实线。通往活动 Entry/Stop 的竖线从上一条分叉点开始用浅灰虚线，首条明细从主行下沿开始。活动订单的横线同样用虚线，线段 2 px，间隔 1 px。树干对齐主行 ticker 首字母中心，由 `--holding-tree-x` 控制。文字位于树干右侧 20px，分支连向圆点，树干在最后一条明细的分叉点结束。圆点含义和尺寸见 [Logo / Icon](ui.md#操作与状态图标)。

明细类型使用 12px，位于 Symbol 单元格。数量与主行 Sold 百分比右对齐，使用 11px。金额、Days、P/L%、P/L 对齐主行同名列，价格位于 Chg% 列。历史日期在 P/L Day 列右对齐，使用 11px Muted 灰色。取消按钮在价格右侧，Regular 使用 P/L Day 列，扩展时段使用 Ext 列。

Sold Today 的显示范围沿用当前订单中完全成交股票 SELL 或 BUY_TO_COVER 的最后 execution 纽约日期；有余仓时卖出位于同一 Holding 下拉，无余仓且无活动开仓单时灰色尾行。当天清仓再买回仍只显示一条当前 symbol 主行，其旧轮次明细保留在下拉，Sold 统计新轮次。纽约跨日移除昨日纯清仓行。

### 当天清仓与 Focus

纽约当天已完全平仓且没有活动委托时，Holdings 保留灰色 Sold Today 尾行。符合 [Discover 资格](list-design.md#清仓回归-focus) 的股票同时显示在 Focus，沿用正常筛选、导航和候选提醒。两行独立选中，成交和财务数据只计入 Holdings，行情与手动提醒按 symbol 共用。重新挂单或出现余仓时由 Holdings 接管显示。
## 行情与报警

Schwab 一条 Streaming 连接，继续订阅 ACCT_ACTIVITY 与 LEVELONE_EQUITIES 的 symbol / bid / ask。启动即覆盖完整 Focus，再追加当前 Schwab 持仓、活动 Entries、当天卖出记录和当前选择；差集使用原 SUBS/ADD，重连恢复，MVP 不另加自动退订。不为订阅 Focus 逐股发 REST Quote。选股时初始化该股票的报价。Monitor 的 Intraday Reset 按钮或 R 用 REST 刷新当前股票的 Bid/Ask，后续实时推送继续更新。提交前沿用原 REST 校验。

Longbridge完整范围只在 [longbridge-data.md](longbridge-data.md) 维护。Monitor复用同一份图表、Quote、指标和订阅连接。

Entry 与真实余仓共享 Longbridge 盘中数据。候选提醒、余仓风险和清仓行的边界统一见 [Intraday State](intraday-state.md#范围与原则)。

手动 Alert 仍按 symbol 共享，既有保存线可按原规则触发。Sold Today 不触发自动持仓风险声音，不代表禁用已有手动价格线。未读与声音继续通过同一 AlertEngine，不按列表复制提醒。

## 交易区与图上操作

订单回执、成交音效、当天 Fills 和连接状态见 [Trade Feedback](#trade-feedback)。

Monitor 使用 Daily/Intraday 图表。当前股票的 Schwab Ask 和 Bid 均可用时，在 Intraday 的 Price 位置显示双边报价和价差，缺任一侧时显示图表现价。交易区的布局见 [Chart UI](chart-ui.md#trade-ticket)，颜色与图形见 [UI / Trade 图形](ui.md#trade-图形)。浏览时只显示当前持仓状态对应的主动作，保留交易区空间。

- 底部为 Long、Short、Reduce、Stop。空仓隐藏后两项并保留布局。持仓时禁用反方向开仓。再次点击当前项或按 Esc 回到浏览。切股、重新进入和持仓数量变化会清空草稿。所有预设只改草稿，Send 才提交。
- Long / Short 默认开启 Stop，表示同股数的 DAY 触发母单和 GTC 保护子单。点击预设右侧的盾牌切换开关。关闭时使用市价单，在金额旁显示 Market，隐藏保护价预设和 Risk，草稿只显示只读报价线。买入及回补参考 Ask，卖空及平多参考 Bid。报价不作为市价单限价传送。
- 多头触发取当天 Regular High 与 Ask + 0.01 的较大值，空头取 Regular Low 与 Bid − 0.01 的较小值。保护线默认 Day，分别取 Regular Low / High。缺当天极值时对应自动价格留空。ATR 分别取 High − 1.1 × ATR20、Low + 1.1 × ATR20。ATR20 使用不含当天的已收盘日线。E10 和 E20 使用图表日线 EMA。
- 入场预设 Day、ATR、E10、E20 只调该草稿的保护线。两条线可以分别手调。仅在当前草稿有可恢复的价格调整时显示回转箭头。点击恢复自动价或原单价，保留手选数量和时效。选中活动母子单时，保护价标尺也只作用于该组。
- 开仓滑轨和预估总额共用入场触发价。Market 或尚无触发价时，Long 按 Ask、Short 按 Bid 预估。缺少有效参考价时隐藏开仓滑轨、股数和预估总额。报价只供预估，不能补作触发价或保护价。
- 开仓步长取最接近 `500 / 参考价` 的 1、2、5、10、20、50… 整股档，同距取较大档。左端 1 股，右端取单笔名义上限内的最大整股数，不按现金调整，也不要求是步长倍数。默认选择不超过 $20,000 的最高可选档，单股超过该金额但仍在上限内时选 1 股。未手调数量时切换 Stop 重新取默认档，手调后切换或行情变化保留所选股数。拖动中冻结档位。
- Reduce 和持仓 Stop 的步长为一股，数量旁显示实际占比。Reduce 默认 30%，提供 25%、30%、50%、All，向下取整，有整股余仓时最少 1 股。选择预设时高亮该档，手动调量后按实际比例精确匹配高亮。
- 持仓 Stop 默认选中唯一可编辑的保护单，保留数量和时效。多张保护单需先在图上选中目标，选择前隐藏数量、预估和预设。无单时用整股余仓及 ATR / GTC 起草。BE 取持仓均价。BE、ATR 自动选 GTC，E10、E20 自动选 -30m。可以手动覆写，随后拖价保留时效。-30m 为按交易日历实际收盘时间提前 30 分钟激活的 DAY，最后半小时立即生效，收盘后或无该日交易时段禁用。
- 双图共用草稿。直接拖活动独立 Stop 或已激活子单，再点 Send 对原 ID 做一次 PUT。未成交母子单数量锁定。只改保护价时原生替换子单。改触发价时先验证母单零成交和当前子单身份，撤销母单，确认整组撤销且零成交，再复核方向和报价并重建同数量、原时效的一组。失败或结果未知时停止。
- 价差按 (Ask − Bid) / Bid × 100% 计算。严格超过 `SPREAD_WARNING_PERCENT`（默认 0.5%）时红色加粗，仅影响显示。母子单 Risk 按入场价与保护价的方向性价差计算，百分比以入场价为分母。Reduce 和持仓 Stop 显示平仓方向 Sell 或 Cover，分别配 Market 或当前保护价。

### 交易线编辑

Monitor 的 Daily 和 Intraday 共用一条选中线和一份价格草稿。仅可编辑的 Entry 和保护 Stop 能选中，Market 报价线只读。重合时重复点击轮换，点空白取消选中并保留草稿，Esc 退出编辑。切股及订单失效清除对应选择。

- 按下交易线后锁定 Intraday 价格轴，拖动保留鼠标与线的初始偏移。松开或取消后恢复先前的自动或手动比例。Daily 原有固定比例不变。拖动期间双图暂时隐藏手动 Alert，后台检测照常运行。
- 按住 Shift 时按正常价格位移的 1/5 微调，途中按下、松开都从当前位置继续移动。保留不足一美分的移动量，报价精度为 $0.01。选中线后单按 ↑ / ↓ 调整一美分，优先于名单切股。
- 选中新草稿或已改价的挂单虚线，再点任一图主价格区的 K 线，只修改选中价格并保留选择。此次点击不触发交易日联动。真实挂单实线须先拖动或按方向键改价，不能直接吸附。F 预览中的 Daily 保持只读。

| 方向 | 入场触发价 | 保护价 |
| --- | --- | --- |
| Long | `max(High + 0.01, Ask + 0.01)` | `Low − 0.01` |
| Short | `min(Low − 0.01, Bid − 0.01)` | `High + 0.01` |

High / Low 取所点 K 线，Ask / Bid 取当前 Schwab 报价。入场所需报价缺失时保留原价。自动预设公式不变。吸附与键盘调整沿用手动草稿规则，保留数量与时效。价格关系不合法时禁用 Send，所有改价都须显式 Send 才提交。
## 减仓与保护单

Send 时刷新持仓与订单，核对有符号的持仓快照。平多用 SELL，平空用 BUY_TO_COVER。未触发入场单的等待子单不占现有仓位。存在其他平仓委托、部分成交或未决冲突时先核对订单。

- 未占用数量足够则直接减仓。需要释放数量且仅有一张 Stop 时，先按预计余仓缩量，保留原价、时效和激活时间。回读确认新 ID、数量、价格、时效及持仓后才继续。多张 Stop 占用导致不足时，先逐张调整。
- 全平需要撤销保护单时，先确认全部已撤且未成交，再复核持仓。每次发送市价平仓前重读持仓。组合操作之间存在保护缺口，调整保护后须核对成交及剩余保护。失败、部分成交或结果未知不自动补单。

## 风控与写入契约

双向开仓名义金额上限 $45,000、母子单估算价差风险 $2,000、止损比例 15%；前端读取实际配置。普通订单使用 NORMAL，市价及触发母单 DAY、保护子单 GTC；时段决定执行规则，不将本机当前时段设为止损改单门禁。-30m 使用上面的固定 DAY/releaseTime 契约，不暴露通用订单参数。

网关保留 Decimal、严格正整股数量、十进制字符串价格、拒绝未知字段的请求模型以及本机 Host/同源 Origin/JSON 校验。每个底层交易函数最多一次券商写请求，schwab.py 组合已明确选择的订单流程，同一时间接受一个工作流。撤单后最多等待五秒确认券商状态。缩量后用最新快照核对，无法确认就停止。交易写入由用户明确发起，每腿只尝试一次。

已知离线时不发送请求。写入超时或连接丢失后禁止自动重发，人工核对流程见 [Trade Feedback](#trade-feedback)。

## Trade Feedback

### 订单回执与状态确认

Torque 发起的新单、改单和撤单收到成功回执后立即弹出提示。回执只表示券商已受理请求。随后按回执中的订单 ID 跟踪现有 Orders 刷新，最多等待 15 秒，得到首次确认后结束。整单成交提醒独立于这个时间窗口。

| 操作 | 收到写入回执 | 券商确认 |
| --- | --- | --- |
| 新单 | Accepted | Working 或 Waiting |
| 改单 | Change accepted | 新订单进入有效状态后显示 Replaced |
| 撤单 | Canceling | 仅在券商返回 CANCELED 时显示 Canceled |

券商明确拒单或订单过期时显示 Rejected 或 Expired。订单从列表消失不能证明撤单成功。若确认先于写入回执到达，迟到的回执不会覆盖已确认的状态。

提示浮层覆盖右上角名单时钟区域，不改变布局、不抢焦点、不拦截点击。每张卡片显示股票、方向、股数、Stop 价或 Market 和状态。同一订单原位更新，最多同时显示两张。每次状态变化后 5 秒自动消失，补齐价格不延长显示时间。

### 失败与人工核对

- 请求失败显示 Failed。交易区 [Warning](ui.md#warning) 保留具体原因。已知离线时显示 Not sent · offline。金额、估算亏损、止损比例、价格和持仓数量校验提示使用后端返回的原因，金额和比例警告显示实际配置的上限。
- 写入结果未知显示 Unknown。交易区保留 Order result unknown，提供只读 Refresh orders 和人工核对后的清除操作。浮层消失不解除核对要求。
- 调整保护后减仓会提示核对剩余保护和成交。中途撤单后的失败或未知单独显示已请求撤销的订单 ID。

### 成交提醒与音效

账户整单成交时显示 Filled，后端按订单去重并播放一次双音。若成交推送先到，先展示已知字段，股票缺失时显示订单号。实际成交均价从该单成交明细补齐，触发价和预估价不充当成交价。部分成交只进入 Fills。切换视图不停止在线提醒，重连不补播弹窗和声音。

### 当天成交日志 Fills

Monitor 的 Holdings 标题旁显示 Fills，有成交时标出订单数。独立浮窗默认关闭，点空白、关闭按钮或按 Esc 收起。

从当前 Orders 读取正股和 ETF 的实际成交明细，按每笔成交的纽约自然日过滤，包含部分成交后撤单的记录。母子订单按订单 ID 去重，按最后成交时间倒序排列。每单汇总当天数量、金额和数量加权均价，多笔可展开。日志独立于持仓 FIFO、Sold Today 和通知记录，断线后随快照重建，无需保存通知历史。

### Schwab 连接状态

Schwab 连接状态只在 Holdings 账户净值旁显示一次，统一覆盖账户、订单和当天成交。Fills 浮窗不单独显示状态。Live 状态点与 EMA10 共用[主蓝](ui.md#color-palette)。悬停可查看最近消息及账户、订单的更新时间。音效播放失败时单独标明 Sound unavailable。

| 状态 | 含义 |
| --- | --- |
| Live | 本机连接正常、授权有效、账户活动已订阅、最近 40 秒有 Schwab 消息、REST 正常。账户和订单均在本次订阅后更新，且距今不超过 15 秒 |
| Syncing | 正在初始化或等待本次订阅后的账户和订单快照 |
| Delayed | 快照或消息过期、活动流中断或读取降级 |
| Offline | 本机断连、需要重新授权或首次读取失败 |

Live 只反映以上可观测状态，无法保证每个券商事件零延迟或无遗漏。其他行情源独立判断。断线时保留最后快照并标明连接状态，恢复后按新结果更新。

## 实现入口与接口

- data_service/schwab_backend.py：认证、Keychain、REST、单条 Streaming、Runtime、固定网关函数。Stop 替换共用标准订单校验与原生 PUT，交易网关见 [Schwab 后端](schwab-backend.md#12-replace-stop)。
- data_service/schwab.py / SchwabService：原生账户投影、低频历史生命周期、Sold Today、订阅及显式交易流程。schwab_history.py 负责正股/ETF 成交归一、轮次截取、FIFO 和展示派生。
- workbench.py / chart_cache.py：从现有 Longbridge Daily/Quote/交易日历提供 trade_reference；读取不下载历史。http_api.py 使用原交易专用访问、校验及 unknown 契约。
- ui/src/schwab-data.ts / schwab-holdings.ts：SchwabState、AccountRow、原生订单/成交字段、展示和节点更新；复用通用表面与测宽。
- `ui/src/trade-feedback.ts` 合并写入回执和实时确认，展示成交浮层、当天 Fills 与 Schwab 连接状态。
- ui/src/trade.ts / trade-lines.ts：所选策略、数量/比例、统一 Send 和双图线；price-lines.ts 与 Alert 共用绘制/命中。main.ts 保持既有选择身份检查。

| 本机接口 | 参数 |
| --- | --- |
| WebSocket /v1/stream | `trade_notice` 携带 order_id、status、symbol 与可用的订单快照 order。仅向当前在线客户端发送 |
| GET /v1/schwab | 只读账户与订单状态 |
| POST /v1/schwab/auth | `action: start` 打开 Chrome，`action: complete` 接收 `callback` |
| GET /v1/trade/quote?symbol=… | 初始化当前 Schwab Bid/Ask。附加 `refresh=1` 时以本次 REST 报价作为实时更新的起点 |
| GET /v1/trade/orders | 刷新活动及近期订单 |
| POST /v1/trade/orders/market-buy、market-short | symbol、qty |
| POST /v1/trade/orders/breakout-buy、breakout-short | symbol、qty、buy_stop、sell_stop。空头的 sell_stop 是触发价，buy_stop 是保护价 |
| POST /v1/trade/orders/reduce | symbol、qty、position |
| POST /v1/trade/orders/position-stop | symbol、qty、position、price、timing |
| PUT /v1/trade/orders/{id}/stop | new_stop，可选 qty 和 timing，省略则沿用原单 |
| PUT /v1/trade/orders/{id}/breakout | 母单 ID、变化的 buy_stop 和/或 sell_stop。改子单价格必须带 child_id |
| DELETE /v1/trade/orders/{id} | 只取消指定订单 |

position 为有符号持仓快照，timing 取 gtc 或 close30。保留旧多头接口 market-sell、atr-stop 和 ema-stop。旧标尺接口只接收 symbol、可选 price 和 EMA 的 ema（10 或 20），单张替换保留股数，多张拒绝合并。view 的 trade_reference 含 atr20、ema10/ema20、当天 high/low、server_time、session_close、release_at。订单 release_time 原样映射 Schwab releaseTime。

交易入口只在正式Monitor模式且启用Schwab接入时开放。网关、接入、策略及历史定向测试分别在 tests/test_schwab_backend.py、tests/test_schwab.py、tests/test_trade_strategies.py、tests/test_schwab_history.py；金融协议用假凭证/MockTransport，绝不提交真实订单。行情验证优先读取当前正式服务的真实数据。

账户快照入口为 GET /v1/schwab，List消息使用 schwab 与 trading_enabled，Bid/Ask消息为 schwab_quote。trading_enabled只表示券商交易接入是否启用；Monitor本身在只读环境仍可看图。金融操作继续使用 /v1/trade/orders/...，不以产品模式名改变实际订单协议。
