# 持仓、成交历史与展示

- **Backend** `data_service/schwab.py` · `data_service/schwab_history.py`
- **Frontend** `ui/src/schwab-data.ts` · `ui/src/schwab-holdings.ts`
- **Verify** `tests/test_schwab_history.py` · `tests/test_schwab.py` · `ui/tests/schwab-data.test.mjs` · `ui/tests/holdings-columns.test.mjs`
- **Shared** [ui-primitives](../shared/ui-primitives.md)

## 范围与模式

三个模式对所有客户端共享。Monitor 展示 Schwab 持仓和交易区。账户、订单、历史和行情持续后台运行，持仓风险身份来自 Schwab 真实余仓。Review 的历史标记范围与归档规则见 [Review](review.md)。

正式服务启动即运行一份Schwab Runtime，与Longbridge同属现有Python进程。Scan Mock只开放Scan；模拟器和 --symbols 会话不读取Schwab凭证、不开放交易，Monitor双图仍可只读使用。

配置和唯一网关实现维护在 `data_service/schwab_backend.py`。正式服务使用原 macOS Keychain service 和一份集成 Runtime。

## 重新授权

`http_api.py` 仅接受本机同源授权回调，`TokenManager` 管理短时会话。提交后立即清空 URL 输入，复用 CLI 兑换与 Keychain，详见[认证](schwab-gateway.md#44-手动重新授权)。

授权失效时，Monitor 的 Holdings 显示 **Re-authorize** 胶囊。点击后在 Google Chrome 完成 Schwab 授权，从地址栏复制完整回调 URL，回到 Torque 粘贴并点击 **Finish**。Chrome 显示本机回调页无法打开时，仍可复制地址栏。成功后账户和 Streaming 自动恢复。

首次设置 Keychain 应用密钥和命令行重新授权均使用原命令。

```sh
.venv/bin/python -m data_service.schwab_backend auth
```

## 账户字段与持仓表

[Holdings 快照](data-access.md#holdings-快照) 直接复用下述行集合和分类。账户状态仍以内存为准，不从快照恢复或触发刷新。

一个 symbol 一行，默认顺序为 Entries、真实 Holdings、其他活动订单、仅 Sold Today 的灰色尾行，不显示 section 标题。持仓、活动开仓单和当天平仓共用同一行。主行估值使用当前持仓快照，各列口径如下：

| 显示 | 来源与口径 |
| --- | --- |
| Net Liq | Schwab positions.marketValue；纯 Entry 显示母单股数 × 入场触发价，纯 Sold Today 显示当天累计平仓金额，二者均不计入持仓 Total |
| P/L | 多头用 longOpenProfitLoss，空头用 shortOpenProfitLoss |
| P/L % | 持仓浮盈 / (averagePrice × abs(quantity)) × 100；仅依赖当前 Positions |
| P/L Day | Schwab 带方向市值减余仓当日基准金额，不使用券商 currentDayProfitLoss。曾观察到隔夜减仓后该值跨日残留偏差 |
| 顶部账户总值 | Schwab currentBalances.liquidationValue |
| Days | 当前 FIFO 最老未清批次的买入日期；旧批卖完后转下一批 |
| Sold | 余仓显示本轮累计平仓数量 / 本轮累计开仓数量 × 100，纯 Sold Today 显示最后平仓时间 |
| Chg% / Ext % | 共用 Longbridge Quote 与完成 Daily 修正基准 |
| Ext | 仅余仓，Longbridge 最新盘外价减最近 Regular 价，乘带方向股数。包含开仓前的价格变动，不能与 P/L Day 相加 |
| ADR / CumVol / LocalVol | 共用 Intraday State，沿用 Regular 显隐 |

主行顺序为 Symbol、Sold、Net Liq、Days、P/L %、P/L、Chg%、P/L Day、Ext %、Ext、ADR、CumVol、LocalVol。Sold 不显示列名，使用与历史日期一致的 11px 字号，保留列头区域的排序操作。金额取整数，P/L%与Chg%一位小数，成交价两位小数。余仓 Sold 为整数百分比，零留空，非零但四舍五入为零显示 <1%。本轮今天有平仓的百分比为蓝色，其余为 Muted 灰色。主行、展开明细、账户值和 Total 的缺失数值留空。金额取整为零时显示中性 0。Ext % 复用 [名单字段格式](../shared/ui-primitives.md#行与格式)，ADR 与量比共用 [盘中字段显示规则](intraday.md#intraday-state-ui)。排序只影响余仓，Entries 固定前部，纯 Sold Today 固定灰色尾部。

P/L Day 只计余仓。FIFO 下留存的是最新开仓股，按纽约当天 Orders 分笔倒序取到余仓股数，今日股按实际开仓价，其余股按昨收。卖出与回补只用于校验数量和方向。历史整理失败不影响计算。余仓与 Sold Today 共用昨收，Regular 时间属今天交易日用 prev_close，属上个交易日用 last_price（含开盘首笔前），其他日期缺失。纯今日仓无需昨收。

账户与订单须当天刷新成功。分笔按整单核对累计数量，仅今天的成交参与成本。部分成交未完成、分笔不全、账户落后于成交、方向矛盾或同刻顺序影响成本时该股留空。沿用现有订单窗口，无法识别窗口外老单今天成交或账户先更新而成交尚未到达的情况。

Total 只汇总真实余仓，P/L Day 和 Ext 按未取整金额求和。任一余仓缺日盈亏则日盈亏合计留空。Ext % 和 Ext 仅非 Regular 显示，可独立排序，开盘同时清除这两列的排序。无更新盘外成交的余仓 Ext 留空、对合计贡献 0。全部无成交、任一余仓行情故障或缺有效常规价时 Ext 合计留空。百分比因精度隐藏且金额取整为零时两格均留空。

主行盈亏、账户净值和行情不等待历史整理成功；FIFO、Days、Sold 或明细成本不可用时只影响相应派生字段。账户、订单和历史分别保留自己的成功时间，不把视图生成时间当刷新时间。

持仓主行、实时价格颜色、未读波浪和暂停自动报警按钮复用 [Symbol 行模板](../shared/ui-primitives.md#symbol-row-template)。展开箭头位于 ticker 左侧，状态标记紧跟 ticker。铃铛位于末列，与 Focus 的铃铛中心对齐。

## 持仓布局、选择与自然宽度

Holdings 位于 Monitor 上卡的共用顶栏下方，Focus 位于下卡。Holdings 标题复用名单 Section 的折角、文字缩进和计数，靠近下方列名，账户净值靠右。展开时列名紧贴共用表头分界线，持仓按内容平铺，Total 下方留 8 px。整体折叠并记忆，折叠时隐藏分界线。账户总值显示为整数。最后成功账户更新时间不足一分钟时隐藏，延迟时显示原成功时间。下卡 Focus 表头上方留 12 px。

认证或账户及订单快照刷新失败的原因胶囊位于 Holdings 计数右侧，留 20px 间距，同一行显示，折叠时仍可见。重新授权的表单和反馈位于共用分界线下。沿用最近成功快照与更新时间，恢复后移除胶囊。单股 Longbridge 报价错误使用 Symbol 旁的局部图标。具体样式见 [Warning](../shared/ui-primitives.md#warning)。

一个 symbol 一行，WS 用 `source=holdings` 或 `source=watchlist` 区分选择。名单刷新、折叠或从Focus删除同ticker不抢走持仓选择；选中账户行消失时先选首条持仓，再回名单。主行及明细随报价复用节点，排序不修改后端数据或workspace。

表头、主行、展开明细和 Total 共享 Grid 轨道，数据列按可见内容定宽，数值右对齐。Total 使用常规字重，上沿用 0.5 px 实线，颜色复用 Chart pane 的分隔线灰。余量由末位操作列吸收，铃铛和 Focus 对齐。Ext 与盘中状态列沿用 Focus 的字段最小宽度，长数值或展开明细可提高 List 的最小宽度。开收盘宽度预留、行间隙和默认 List 宽度见 [UI 总规范](../shared/ui-primitives.md#宽度与视觉)。

## 历史范围与成交链

Monitor 持仓、订单与成交接受 EQUITY、ETF 和 COLLECTIVE_INVESTMENT。Schwab 会将 BUG、CIBR 等 ETF 的订单标为 COLLECTIVE_INVESTMENT，展示时保留原始类型，交易校验见[网关](schwab-gateway.md)。成交必须有 orderId，Transactions 为 TRADE/VALID，正数 OPENING 为买入，负数 CLOSING 为卖出，负数 OPENING 为卖空，正数 CLOSING 为回补。期权腿、无 orderId 的记录直接跳过，不用 activityId 补造订单，不猜配、不引入对账或特殊操作恢复框架。有 orderId 的重复 Transactions 记录仍用其原生 activityId 去重。

Transactions 在启动和纽约跨日读取最近 365 天，复用原认证和 GET。Monitor 的归一成交与 FIFO 常驻内存，重启后从券商重建。成功响应同时供 Review 归档标记。达到 3000 条上限视为截断，保留上次成功历史。历史读取错误独立于交易 REST 健康与当前持仓。

Transaction 成交时间优先取 `time`，缺失时取 `tradeDate`，日期按纽约时区。Monitor 历史按交易日选择一个来源。

- 今天之前的成交只使用 Transactions，同一 orderId 的股票成交汇总数量、金额与实际成交时间。
- 今天的持仓历史只使用现有 Orders 中完全成交且带 executions 的 BUY、SELL、SELL_SHORT 和 BUY_TO_COVER。沿用最近 59 天创建的订单范围。持仓历史不增加部分成交或跨日分批处理，独立 Fills 浮窗按 [Trade Feedback](trade-feedback.md#trade-feedback) 读取当日分笔。
- 同一订单不叠加两份数量；当天 Transactions 不参与，纽约跨日后该日期交给 Transactions。历史尚未补齐时派生缺值，不用昨天的 Orders 猜补。Entry、未触发 Stop 和撤单不充当实际成交。

历史涉及的其他 ticker 不扩大正式行情订阅。普通行情范围只按 Longbridge 数据要求维护。

## FIFO、Days、Sold 与主行标记

Positions 数量为多头股数减空头股数。从绝对股数倒序处理本方向的成交，遇到开仓减去股数，遇到平仓加回股数；第一次回到零即找到本轮起点。更早轮次不参与当前轮次。负数不是清仓边界，无法建立可靠顺序或数量不符时派生缺值，不把负数清零猜测。

本轮再按时间正序执行 FIFO：开仓追加批次，平仓扣除最老余仓批次，扣完转下一批。只使用成交价与 Decimal 数量计算税费前价差。主行仍只有一个 symbol，多批次在展开明细中显示。

- Days 取 FIFO 队首剩余批次日期。买入当天为0；自然日差不超过7时只计周一至周五，不处理休市日；超过7直接取自然日差。纯清仓行冻结最后清仓前余仓的 Days。
- Sold 统计从零建仓到再次归零的整轮累计平仓/开仓。加仓扩大分母；完全清仓为100%，当天重新买入开启新轮并清零进度。
- 未在窗口内找到本轮起点时，窗口前余额作为未知旧批次参与 FIFO，不编造其成本或买入日期。旧批次仍剩余且已成功读取完整窗口时 Days 显示 >1y；旧批次已卖完，只剩窗口内批次时 Days 正常计算。整轮分母缺失则 Sold 留空；无法确定的成本及盈亏留空。

主行最多显示一个自然宽度的标记，Entry/NEW 使用小号 `symbol-flag`。有活动卖空入场单或空头余仓时显示 `Short`，优先于其他标记。有活动买单时，有余仓显示 `Add`，无余仓显示 `Entry`。有余仓且无活动买单时，纽约当天有已确认买入成交则显示 `NEW`。其余留空。日期独立于 Days 起点。纯 Entry 的 ticker 常态使用中性灰，强色价格底使用共用文字规则。完全清仓的尾行使用清仓灰色。

成交短时强调仅由前端维护。复用 [Fills](trade-feedback.md#当天成交日志-fills) 的纽约当天实际分笔，首次加载和重连只建立基准，超过 30 秒的旧成交不补播。按股票分别强调开仓标记（当前的 NEW、Add 或 Short）和平仓字段（百分比或时间）。新增成交量或整单完成时重新计时，缺字段时等待有效值，不补造百分比。默认蓝底白字、蓝框蓝字各 4 秒，由 `schwab-holdings.ts` 的 `FILL_EMPHASIS` 统一配置。

## 展开明细与 Sold Today

空头明细使用 Short 和 Cover，回补盈亏按对应 FIFO 卖空金额减回补金额计算。下拉每条记录单行，显示当前轮次的逐笔 Buy/Sold、当天更早结束轮次的 Buy/Sold，以及真实 Entry/Stop。不把历史已结束旧轮次铺入当前持仓，不再生成一条虚构的平均成本 Buy。

- Buy：按真实买入订单分别显示日期、原买入金额、数量、成交均价；Days/P/L两项留空。
- Sold：按真实卖出订单显示日期、金额、FIFO买入成本对应的税费前价差与比例、卖出时 Days、数量及成交均价。一笔卖出跨多个批次时内部累加成本，界面仍只显示一条 Sold；缺对应成本时盈亏留空。
- Entry：入场单行显示股数、计划入场价和名义金额。保护 Stop 紧跟母单单独成行。母子单组由可撤母单提供一个圆形 ×，取消联动由券商处理。
- Stop：每张真实活动 SELL STOP 或 BUY_TO_COVER STOP 显示股数、止损价和名义金额。P/L % 与 P/L 按多头止损价减成本基准、空头成本基准减止损价估算，分别除以成本基准和乘以该 Stop 的股数。保护 Stop 用母单计划入场价，独立 Stop 用券商当前持仓均价。缺成本或价格时盈亏留空。独立 Stop 按 `cancelable` 显示圆形 ×。

明细常态使用透明背景，共用平级树线表达同一 symbol 的归属，横竖线统一为 1 px。已成交 Buy/Sold 或 Short/Cover 按时间排列，使用 Muted 灰实线。通往活动 Entry/Stop 的竖线从上一条分叉点开始用浅灰虚线，首条明细从主行下沿开始。活动订单的横线同样用虚线，线段 2 px，间隔 1 px。树干对齐主行 ticker 首字母中心，由 `--holding-tree-x` 控制。文字位于树干右侧 20px，分支连向圆点，树干在最后一条明细的分叉点结束。圆点含义和尺寸见 [持仓图标](#持仓图标)。

点击 Buy、Sold、Short、Cover 明细选中股票，突出该行并在 Monitor 双图预览[成交线](orders.md#trade-图形)。单选，再点、收起明细、切股或 Esc 清除预览。

明细类型使用 12px，位于 Symbol 单元格。数量与主行 Sold 百分比右对齐，使用 11px。金额、Days、P/L%、P/L 对齐主行同名列，价格位于 Chg% 列。历史日期在 P/L Day 列右对齐，使用 11px Muted 灰色。取消按钮固定在价格右侧的 P/L Day 列。

Sold Today 的显示范围沿用当前订单中完全成交股票 SELL 或 BUY_TO_COVER 的最后 execution 纽约日期；有余仓时卖出位于同一 Holding 下拉，无余仓且无活动开仓单时灰色尾行。当天清仓再买回仍只显示一条当前 symbol 主行，其旧轮次明细保留在下拉，Sold 统计新轮次。纽约跨日移除昨日纯清仓行。

灰色尾行按最后平仓分笔时间倒序，同一时间按 ticker 排序。Sold 显示纽约 24 小时制 HH:mm，Net Liq 累计当天各轮卖出与回补的正数成交金额。P/L 汇总纽约当天各轮平仓的 FIFO 税费前已实现盈亏，P/L % 用合计盈亏除以对应开仓总金额。P/L Day 按当天净卖出金额减去隔夜净股数乘昨收计算，空头隔夜股数为负，当日往返无需昨收。成交数量对不上时三项留空，成本未知仅影响前两项，隔夜仓缺当日有效昨收时 P/L Day 留空。盘中指标沿用同一显示阈值。

### 当天清仓与 Focus

纽约当天已完全平仓且没有活动委托时，Holdings 保留灰色 Sold Today 尾行。符合 [Discover 资格](watchlist.md#清仓回归-focus) 的股票同时显示在 Focus，沿用正常筛选、导航和候选提醒。两行独立选中，成交和财务数据只计入 Holdings，行情与手动提醒按 symbol 共用。重新挂单或出现余仓时由 Holdings 接管显示。

## 实现入口

`schwab-data.ts` 生成标记与明细，保护 Stop 按子单归属与订单身份去重，与独立 Stop 共用预估函数。`schwab-holdings.ts` 统一列对齐，CSS 控制时段显隐和树线。`main.ts` 使用 `view.server_time` 更新时钟。PENDING_ACTIVATION 及 AWAITING_RELEASE_TIME 止损允许改价和改量，新 ID 以该状态返回可结束旧改单预览。

## 行情与报警

Schwab 一条 Streaming 连接，继续订阅 ACCT_ACTIVITY 与 LEVELONE_EQUITIES 的 symbol / bid / ask。启动即覆盖完整 Focus，再追加当前 Schwab 持仓、活动 Entries、当天卖出记录和当前选择；差集使用原 SUBS/ADD，重连恢复，不另加自动退订。不为订阅 Focus 逐股发 REST Quote。选股时初始化该股票的报价。Monitor 的 Intraday Reset 按钮或 R 用 REST 刷新当前股票的 Bid/Ask，后续实时推送继续更新。提交前沿用原 REST 校验。

Longbridge完整范围只在 [longbridge.md](longbridge.md) 维护。Monitor复用同一份图表、Quote、指标和订阅连接。

Entry 与真实余仓共享 Longbridge 盘中数据。候选提醒、余仓风险和清仓行的边界统一见 [Intraday State](intraday.md#范围与原则)。

手动 Alert 仍按 symbol 共享，既有保存线可按原规则触发。Sold Today 不触发自动持仓风险声音，不代表禁用已有手动价格线。未读与声音继续通过同一 AlertEngine，不按列表复制提醒。

## 持仓图标

| 场景 | 图形 | 含义 |
| --- | --- | --- |
| Holdings 列排序 | 列名下的小三角 | 当前降序列，排序只改变显示 |
| Schwab 展开明细 | 灰色空心圆 / 实心圆 | 空心表示买入侧 Buy / Entry，实心表示卖出侧 Sold / Stop |
| Schwab 活动订单 | 红底圆形按钮内白色 `×` | 取消指定订单；Entry/Stop 的目标规则见[交易](orders.md) |

- Schwab 展开明细圆点为 5px，使用 Muted 灰色。空心圆为 1px 轮廓和白色中心，实心圆使用 Muted 填充。圆点从可访问树隐藏。树线与缩进见[展开明细](#展开明细与-sold-today)，不加入图标库或节点坐标计算。
- Schwab 订单取消复用 icon-button 圆形按钮，Red 背景、White 符号，hover 加深为 Red Strong；Web 圆底14px，内部为14px SVG中的对称交叉线，使用3px SVG描边，两条对角线的中心与圆心重合；使用flex居中和单元格垂直居中，不依赖文字字形基线。不增加文字按钮或图标库。
