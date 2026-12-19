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

一个 symbol 一行，默认顺序为 Entries、真实 Holdings、其他活动订单、仅 Sold Today 的灰色尾行，不显示 section 标题。持仓、活动买单和当天卖出共用同一行。主行当前估值不使用 FIFO 成本重算，来源保持独立：

| 显示 | 来源与口径 |
| --- | --- |
| Net Liq | Schwab positions.marketValue；纯 Entry 使用母单股数 × 买入触发价，不计入持仓 Total |
| P/L | Schwab longOpenProfitLoss |
| P/L % | longOpenProfitLoss / (averagePrice × quantity) × 100；仅依赖当前 Positions |
| P/L Day | Schwab currentDayProfitLoss |
| 顶部账户总值 | Schwab currentBalances.liquidationValue |
| Days | 当前 FIFO 最老未清批次的买入日期；旧批卖完后转下一批 |
| Sold | 本轮累计卖出数量 / 本轮累计买入数量 × 100 |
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

Monitor 持仓历史只接受正常多头股票和 ETF 买卖。字段为 assetType=EQUITY、有 orderId，Transactions 为 TRADE/VALID，正数 OPENING 为买入、负数 CLOSING 为卖出。期权腿、卖空/回补、无 orderId 的记录直接跳过，不用 activityId 补造订单，不猜配、不引入对账或特殊操作恢复框架。有 orderId 的重复 Transactions 记录仍用其原生 activityId 去重。

Transactions 在启动和纽约跨日读取最近 365 天，复用原认证和 GET。Monitor 的归一成交与 FIFO 常驻内存，重启后从券商重建。成功响应同时供 Review 归档标记。达到 3000 条上限视为截断，保留上次成功历史。历史读取错误独立于交易 REST 健康与当前持仓。

Transaction 成交时间优先取 `time`，缺失时取 `tradeDate`，日期按纽约时区。Monitor 历史按交易日选择一个来源。

- 今天之前的成交只使用 Transactions，同一 orderId 的股票成交汇总数量、金额与实际成交时间。
- 今天的成交只使用现有 Orders 中完全成交且带 executions 的 BUY/SELL；当前只支持原59天创建订单的查询范围，不增加部分成交或跨日分批成交处理。
- 同一订单不叠加两份数量；当天 Transactions 不参与，纽约跨日后该日期交给 Transactions。历史尚未补齐时派生缺值，不用昨天的 Orders 猜补。Entry、未触发 Stop 和撤单不充当实际成交。

历史涉及的其他 ticker 不扩大正式行情订阅。普通行情范围只按 Longbridge 数据要求维护。

## FIFO、Days、Sold 与主行标记

从当前真实 Positions 股数倒序处理成交：遇到买入减去股数，遇到卖出加回股数；第一次回到零即找到本轮起点。更早轮次不参与当前轮次。负数不是清仓边界，无法建立可靠顺序或数量不符时派生缺值，不把负数清零猜测。

本轮再按时间正序执行 FIFO：买入追加批次，卖出扣除最老余仓批次，扣完转下一批。只使用成交价与 Decimal 数量计算税费前价差。主行仍只有一个 symbol，多批次在展开明细中显示。

- Days 取 FIFO 队首剩余批次日期。买入当天为0；自然日差不超过7时只计周一至周五，不处理休市日；超过7直接取自然日差。纯清仓行冻结最后清仓前余仓的 Days。
- Sold 统计从零建仓到再次归零的整轮累计卖出/买入。加仓扩大分母；完全清仓为100%，当天重新买入开启新轮并清零进度。
- 未在窗口内找到本轮起点时，窗口前余额作为未知旧批次参与 FIFO，不编造其成本或买入日期。旧批次仍剩余且已成功读取完整窗口时 Days 显示 >1y；旧批次已卖完，只剩窗口内批次时 Days 正常计算。整轮分母缺失则 Sold 留空；无法确定的成本及盈亏留空。

主行最多显示一个自然宽度的标记。有活动买单时，有余仓显示 `Add`，无余仓显示 `Entry`。有余仓且无活动买单时，纽约当天有已确认买入成交则显示 `NEW`。其余留空。日期独立于 Days 起点。纯 Entry 的 ticker 常态使用中性灰，强色价格底使用共用文字规则。完全清仓的尾行使用清仓灰色。

## 展开明细与 Sold Today

下拉每条记录单行，显示当前轮次的逐笔 Buy/Sold、当天更早结束轮次的 Buy/Sold，以及真实 Entry/Stop。不把历史已结束旧轮次铺入当前持仓，不再生成一条虚构的平均成本 Buy。

- Buy：按真实买入订单分别显示日期、原买入金额、数量、成交均价；Days/P/L两项留空。
- Sold：按真实卖出订单显示日期、金额、FIFO买入成本对应的税费前价差与比例、卖出时 Days、数量及成交均价。一笔卖出跨多个批次时内部累加成本，界面仍只显示一条 Sold；缺对应成本时盈亏留空。
- Entry：买单行显示股数、计划买入价和名义金额。保护 Stop 紧跟母单单独成行。母子单组由可撤母单提供一个圆形 ×，取消联动由券商处理。
- Stop：每张真实活动 SELL STOP 显示股数、止损价和名义金额。P/L % 与 P/L 按止损价减成本基准估算，分别除以成本基准和乘以该 Stop 的股数。保护 Stop 用母单计划买入价，独立 Stop 用券商当前持仓均价。缺成本或价格时盈亏留空。独立 Stop 按 `cancelable` 显示圆形 ×。

Buy、Sold、Entry、Stop 明细均使用透明背景，共用平级树线表达同一 symbol 的归属，横竖线统一为 1 px。已成交 Buy/Sold 按时间排列，使用 Muted 灰实线。通往活动 Entry/Stop 的竖线从上一条分叉点开始用浅灰虚线，首条明细从主行下沿开始。活动订单的横线同样用虚线，线段 2 px，间隔 1 px。树干对齐主行 ticker 首字母中心，由 `--holding-tree-x` 控制。文字位于树干右侧 20px，分支连向圆点，树干在最后一条明细的分叉点结束。圆点含义和尺寸见 [Logo / Icon](ui.md#操作与状态图标)。

明细类型使用 12px，位于 Symbol 单元格。数量与主行 Sold 百分比右对齐，使用 11px。金额、Days、P/L%、P/L 对齐主行同名列，价格位于 Chg% 列。历史日期在 P/L Day 列右对齐，使用 11px Muted 灰色。取消按钮在价格右侧，Regular 使用 P/L Day 列，扩展时段使用 Ext 列。

Sold Today 的显示范围沿用当前订单中完全成交股票 SELL 的最后 execution 纽约日期；有余仓时卖出位于同一 Holding 下拉，无余仓且无活动买单时灰色尾行。当天清仓再买回仍只显示一条当前 symbol 主行，其旧轮次明细保留在下拉，Sold 统计新轮次。纽约跨日移除昨日纯清仓行。

## 行情与报警

Schwab 一条 Streaming 连接，继续订阅 ACCT_ACTIVITY 与 LEVELONE_EQUITIES 的 symbol / bid / ask。启动即覆盖完整 Focus，再追加当前 Schwab 持仓、活动 Entries、当天卖出记录和当前选择；差集使用原 SUBS/ADD，重连恢复，MVP 不另加自动退订。不为订阅 Focus 逐股发 REST Quote。选股时初始化该股票的报价。Monitor 的 Intraday Reset 按钮或 R 用 REST 刷新当前股票的 Bid/Ask，后续实时推送继续更新。提交前沿用原 REST 校验。

Longbridge完整范围只在 [longbridge-data.md](longbridge-data.md) 维护。Monitor复用同一份图表、Quote、指标和订阅连接。

Entry 与真实余仓共享 Longbridge 盘中数据。候选提醒、余仓风险和清仓行的边界统一见 [Intraday State](intraday-state.md#范围与原则)。

手动 Alert 仍按 symbol 共享，既有保存线可按原规则触发。Sold Today 不触发自动持仓风险声音，不代表禁用已有手动价格线。未读与声音继续通过同一 AlertEngine，不按列表复制提醒。

## 交易区与图上操作

Monitor 使用 Daily/Intraday 图表。当前股票的 Schwab Ask 和 Bid 均可用时，在 Intraday 的 Price 位置显示双边报价和价差，缺任一侧时显示图表现价。交易区的布局见 [Chart UI](chart-ui.md#trade-ticket)，颜色与图形见 [UI / Trade 图形](ui.md#trade-图形)。浏览时隐藏数量和预估并保留空间。

- 底部两个独立单行胶囊：蓝色买入 `Market / Stop`，红色卖出 `Market / ATR / EMA`。每项直接选择，再点 Send；无大号 Buy/Sell 标题、二层标签、隐藏类型或 Review。再次点击当前项回到浏览。卡片无悬停说明，保留可访问名称。
- 可编辑的买卖数量标尺共用整股档位，左端为 1 股，右端为精确上限。买入上限由名义金额限制和参考价决定，市价卖出及真实 Stop 数量编辑的上限取当前整股余仓。仅能选 1 股时显示固定单档。没有可选股数时禁用数量标尺与新单 Send。
- 买入初始约 $20,000，股数受标尺上限约束，数量步长约 $500 名义金额。市价卖出默认 30%，提供 25/30/40/50% 快捷选择。按比例向下取整，有整股余仓时最少选 1 股，显示实际股数及占余仓百分比。卖出与真实 Stop 编辑步长为一股。ATR/EMA 固定全仓，数量标尺只读。
- 数量轴保持浏览器原生 range 与普通鼠标指针，不接管拖动；拖动期间冻结刻度。Auto 已开启时灰色禁用；拖动草稿线后解除自动跟随，Auto 可恢复所选策略公式，不改变手选数量。
- Buy Market 的参考价是 Schwab Ask，Sell Market 的参考价是 Schwab Bid。参考线和预估总额共用该报价。市价单的下单参数只包含股票和数量。
- Buy Stop 的买入触发价取当天 Longbridge Regular High 与 Schwab Ask + 0.01 的较大值，保护止损价取当天 Regular Low。缺当天 Regular 数据时对应草稿价留空。两条草稿线可分别拖动，提交时组成买入母单和保护止损子单。
- ATR/EMA 只画一条红色目标 Stop；Daily/Intraday 显示和拖动同一份草稿。自动模式在 Send 时取最新参考并冻结为两位小数，手动模式提交可见目标价，不偷偷恢复公式。
- 活动挂单线常驻，多单分开显示。未成交的标准 Buy Stop 母单及其 `AWAITING_PARENT_ORDER` 保护 Stop 可分别拖动，股数固定，两张图同步同组草稿。只改保护价时，Send 对当前子单 ID 做一次原生替换。改买入价时，Schwab 的 PUT 拒绝带保护子单的订单。Send 先撤销原组，确认母单零成交且保护子单已取消，再挂一组完整的原生 Buy Stop。该组同时使用所有已改的价格，并保留原股数、保护关系和原有效期。无法确认撤销时停止。重挂失败时显示已请求撤销及后续结果。挂单和手动拖动的价格草稿线型见 [Trade 图形](ui.md#trade-图形)。
- 母单成交后，已激活的标准 Sell Stop 子单可单独改价、改数量或两者一起改。选中或拖动时使用当前快照，保护子单允许直接编辑，无需查询 `editable`。Send 对子单 ID 提交一次原生 PUT，检查当前订单、可用余仓及新 Schwab Bid，目标价须为正且低于 Bid。普通手动替换沿用有效期和 releaseTime。切换编辑组或策略、按 Esc 清除未提交的草稿。等待替换订单更新期间锁定旧单的重复提交。

价差按 (Ask − Bid) / Bid × 100% 计算。严格超过 `ui/src/trade.ts` 的 `SPREAD_WARNING_PERCENT`（默认 0.5%）时，报价百分比红色加粗，悬停显示实际价差比例和提示阈值。该阈值只影响报价显示。预估金额随数量更新，由对应价格乘以股数。Buy Stop 优先用 Buy 价预估总额，Buy 价缺失时仅在总额预览中使用当前 Schwab Ask。Risk 使用实际 Buy 与 Stop 草稿的价差，显示两位百分比和整数金额。各项缺少计算所需的价格时留空。

## 卖出策略

### Market

Send 时刷新 Schwab 持仓及活动订单。若未被 Stop 占用的仓位足够覆盖本次数量，直接市价卖出；不足则取消该 symbol 的全部当前持仓 Stop，确认 CANCELED 后立即发送本次数量的市价单。不缩减 Stop、不重建剩余保护、不回滚。未成交买单的保护子单不占用当前余仓。取消尚未确认、失败或结果未知时停止，明确显示实际进度，禁止自动重发。

### ATR

目标价 = 提交时当天 Regular High − 1.1 × 上一完整交易日的 Wilder ATR20。ATR20 复用现有 true_range/wilder_atr 算法及 Longbridge 合并后的 closed Daily，排除当天；按图表 revision 缓存，不使用 ADR 百分比换算、不触发额外行情请求。

提交普通 NORMAL/GTC 全仓 Sell Stop：无旧 Stop 时新建，一张时修改价格和数量，多张时全部撤销并确认后新建一张。已有延迟 Stop 改为 ATR 时清除 releaseTime 并改用 GTC。

### EMA

只有 10/20 两项。进入 EMA 时默认选当前 Daily EMA 较高的一项；相等时选 10。用户可直接切换，之后不会自动更换周期。参考价来自与图表相同的 closed Daily 序列及当前 indicator_preview，不使用鼠标悬停的历史值。

Send 将选定 EMA 冻结为静态两位小数价格，覆盖全部当前持仓，NORMAL/DAY，releaseTime 为当天实际收盘前 30 分钟（交易日历处理半日市和夏令时，以 UTC ISO 发送）。已到激活时刻且未收盘则发送即时 DAY Stop、不带过去的 releaseTime；收盘后或休市日不可发送当天 EMA 单。

EMA 直接替换旧 Stop，旧保护不持续到延迟激活。单张优先 PUT 改为 DAY/releaseTime；明确不支持替换或券商明确拒绝时撤旧并确认后新建。超时或结果未知禁止转为撤旧重建。多张旧 Stop 全撤确认后新建一张；无旧单直接新建。当天未触发则随 DAY 到期，不恢复旧 GTC。无本地定时器、夜间策略服务或动态 EMA 追踪。

releaseTime 的券商实际支持、激活时已低于 Stop 的触发方式、DAY 失效及数量替换由本人使用小仓实测；已发送到 Schwab 的有效订单由券商管理，不要求本机整晚在线。

## 风控与写入契约

买入名义金额上限 $45,000、Buy Stop 估算价差风险 $2,000、止损比例 15%；前端读取实际配置。普通订单使用 NORMAL，市价及 Buy Stop 母单 DAY、保护子单 GTC；时段决定执行规则，不将本机当前时段设为止损改单门禁。EMA 使用上面的固定 DAY/releaseTime 契约，不暴露通用订单参数。

网关保留 Decimal、严格正整股数量、十进制字符串价格、拒绝未知字段的请求模型以及本机 Host/同源 Origin/JSON 校验。每个底层交易函数最多一次券商写请求，schwab.py 组合已明确选择的订单流程，同一时间接受一个工作流。需要后续写入时，最多等待五秒确认上一步的券商订单状态。交易写入由用户明确发起，每腿只尝试一次。

Accepted 独立显示约两秒后消失，不等待 Holdings/订单刷新，也不代表成交。已知离线不发请求，显示 Not sent · offline；写入超时或连接丢失显示 Order result unknown，禁止自动重发。交易区 [Warning](ui.md#warning) 胶囊按后端返回的具体原因显示金额、估算亏损、止损比例、价格或持仓数量校验失败。金额和比例警告显示后端配置的上限。订单状态未知时，胶囊旁提供只读 Refresh orders 及人工核对后的清除操作。中途撤单后的失败或未知单独显示已请求撤销的订单 ID。

## 实现入口与接口

- data_service/schwab_backend.py：认证、Keychain、REST、单条 Streaming、Runtime、固定网关函数。Stop 替换共用标准订单校验与原生 PUT，交易网关见 [Schwab 后端](schwab-backend.md#12-replace-stop)。
- data_service/schwab.py / SchwabService：原生账户投影、低频历史生命周期、Sold Today、订阅及显式交易流程。schwab_history.py 负责正股/ETF 成交归一、轮次截取、FIFO 和展示派生。
- workbench.py / chart_cache.py：从现有 Longbridge Daily/Quote/交易日历提供 trade_reference；读取不下载历史。http_api.py 使用原交易专用访问、校验及 unknown 契约。
- ui/src/schwab-data.ts / schwab-holdings.ts：SchwabState、AccountRow、原生订单/成交字段、展示和节点更新；复用通用表面与测宽。
- ui/src/trade.ts / trade-lines.ts：所选策略、数量/比例、统一 Send 和双图线；price-lines.ts 与 Alert 共用绘制/命中。main.ts 保持既有选择身份检查。

| 本机接口 | 参数 |
| --- | --- |
| GET /v1/schwab | 只读账户与订单状态 |
| POST /v1/schwab/auth | `action: start` 打开 Chrome，`action: complete` 接收 `callback` |
| GET /v1/trade/quote?symbol=… | 初始化当前 Schwab Bid/Ask。附加 `refresh=1` 时以本次 REST 报价作为实时更新的起点 |
| GET /v1/trade/orders | 刷新活动及近期订单 |
| POST /v1/trade/orders/market-buy、market-sell | symbol、qty |
| POST /v1/trade/orders/breakout-buy | symbol、qty、buy_stop、sell_stop |
| POST /v1/trade/orders/atr-stop | symbol；手动目标可传 price |
| POST /v1/trade/orders/ema-stop | symbol、ema（10/20）；手动目标可传 price |
| PUT /v1/trade/orders/{id}/stop | new_stop；可选 qty，省略则保留原数量 |
| PUT /v1/trade/orders/{id}/breakout | id 为未成交母单 ID。buy_stop、sell_stop 至少提供一个。传 sell_stop 时同时传 child_id |
| DELETE /v1/trade/orders/{id} | 只取消指定订单 |

ATR/EMA 不接受客户端数量，后端刷新后取全仓，当前全仓 Stop 要求持仓为整股。price 为正十进制字符串，省略表示在 Send 时计算固定公式；EMA 周期不接受 Max。view 的 trade_reference 含 atr20、ema10/ema20、当天 high/low、server_time、session_close、release_at。订单 release_time 原样映射 Schwab releaseTime。

交易入口只在正式Monitor模式且启用Schwab接入时开放。网关、接入、策略及历史定向测试分别在 tests/test_schwab_backend.py、tests/test_schwab.py、tests/test_trade_strategies.py、tests/test_schwab_history.py；金融协议用假凭证/MockTransport，绝不提交真实订单。行情验证优先读取当前正式服务的真实数据。

账户快照入口为 GET /v1/schwab，List消息使用 schwab 与 trading_enabled，Bid/Ask消息为 schwab_quote。trading_enabled只表示券商交易接入是否启用；Monitor本身在只读环境仍可看图。金融操作继续使用 /v1/trade/orders/...，不以产品模式名改变实际订单协议。
