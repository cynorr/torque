# 交易意图、草稿与提交

- **Backend** `data_service/schwab.py` · `data_service/workbench.py`
- **Frontend** `ui/src/trade.ts` · `ui/src/trade-lines.ts` · `ui/src/price-lines.ts`
- **Verify** `tests/test_trade_strategies.py` · `tests/test_schwab.py` · `ui/tests/trade.test.mjs`
- **Shared** [chart-engine](../shared/chart-engine.md) · [ui-primitives](../shared/ui-primitives.md)

## 交易区与图上操作

订单回执、成交音效、当天 Fills 和连接状态见 [Trade Feedback](trade-feedback.md#trade-feedback)。

Monitor 使用 Daily/Intraday 图表。当前股票的 Schwab Ask 和 Bid 均可用时，在 Intraday 的 Price 位置显示双边报价和价差，缺任一侧时显示图表现价。交易区的布局见 [Chart UI](#trade-ticket)，颜色与图形见 [UI / Trade 图形](#trade-图形)。浏览时只显示当前持仓状态对应的主动作，保留交易区空间。

- 底部为 Long、Short、Reduce、Stop。空仓隐藏后两项并保留布局。持仓时禁用反方向开仓。再次点击当前项或按 Esc 回到浏览。切股、重新进入和持仓数量变化会清空草稿。所有预设只改草稿，Send 才提交。
- Long / Short 默认开启 Stop，表示同股数的 DAY 触发母单和 GTC 保护子单。点击预设右侧的盾牌切换开关。关闭时使用市价单，在金额旁显示 Market，隐藏保护价预设和 Risk，草稿只显示只读报价线。买入及回补参考 Ask，卖空及平多参考 Bid。报价不作为市价单限价传送。
- 多头触发取当天 Regular High 与 Ask + 0.01 的较大值，空头取 Regular Low 与 Bid − 0.01 的较小值。保护线默认 Day，分别取 Regular Low / High。缺当天极值时对应自动价格留空。ATR 分别取 High − 1.1 × ATR20、Low + 1.1 × ATR20。ATR20 使用不含当天的已收盘日线。E10 和 E20 使用图表日线 EMA。
- 入场预设 Day、ATR、E10、E20 只调该草稿的保护线。两条线可以分别手调。仅在当前草稿有可恢复的价格调整时显示回转箭头。点击恢复自动价或原单价，保留手选数量和时效。选中活动母子单时，保护价标尺也只作用于该组。
- 开仓滑轨和预估总额共用入场触发价。Market 或尚无触发价时，Long 按 Ask、Short 按 Bid 预估。缺少有效参考价时隐藏开仓滑轨、股数和预估总额。报价只供预估，不能补作触发价或保护价。
- 开仓步长取最接近 `500 / 参考价` 的 1、2、5、10、20、50… 整股档，同距取较大档。左端 1 股，右端取单笔名义上限内的最大整股数，不按现金调整，也不要求是步长倍数。默认选择不超过 $20,000 的最高可选档，单股超过该金额但仍在上限内时选 1 股。未手调数量时切换 Stop 重新取默认档，手调后切换或行情变化保留所选股数。拖动中冻结档位。
- Reduce 和持仓 Stop 的步长为一股，数量旁显示实际占比。Reduce 默认 30%，提供 25%、30%、50%、All，向下取整，有整股余仓时最少 1 股。选择预设时高亮该档，手动调量后按实际比例精确匹配高亮。
- 持仓 Stop 默认选中唯一可编辑的保护单，保留数量和时效。多张保护单需先在图上选中目标，选择前隐藏数量、预估和预设。无单时用整股余仓及 ATR / GTC 起草。BE 取持仓均价。BE、ATR 自动选 GTC，E10、E20 自动选 -30m。可以手动覆写，随后拖价保留时效。-30m 为按交易日历实际收盘时间提前 30 分钟激活的 DAY，最后半小时立即生效，收盘后或无该日交易时段禁用。
- 双图共用草稿。直接拖活动独立 Stop 或已激活子单，再点 Send 对原 ID 做一次 PUT。未成交母子单数量锁定。只改保护价时原生替换子单。改触发价时先验证母单零成交和当前子单身份，撤销母单，确认整组撤销且零成交，再复核方向和报价并重建同数量、原时效的一组。失败或结果未知时停止。
- 价差按 (Ask − Bid) / Bid × 100% 计算。严格超过 `SPREAD_WARNING_PERCENT`（默认 0.5%）时红色加粗，仅影响显示。母子单 Risk 按入场价与保护价的方向性价差计算，百分比以入场价为分母。Reduce 和持仓 Stop 显示平仓方向 Sell 或 Cover，分别配 Market 或当前保护价。持仓 Stop 在价格后实时显示预估 P/L%（两位小数）和 P/L（整数），与持仓明细共用持仓均价和所选单的草稿数量计算，未选定目标或缺少均价时隐藏。

### 交易线编辑

Monitor 的 Daily 和 Intraday 共用一条选中线和一份价格草稿。仅可编辑的 Entry 和保护 Stop 能选中，Market 报价线只读。重合时重复点击轮换，点空白取消选中并保留草稿，Esc 退出编辑。切股及订单失效清除对应选择。

- 按下交易线后锁定 Intraday 价格轴，拖动保留鼠标与线的初始偏移。松开或取消后恢复先前的自动或手动比例。Daily 原有固定比例不变。进入 Long、Short、Reduce、Stop 或编辑活动交易线时，双图隐藏[手动 Alert](alerts.md) 和历史成交线，退出编辑时恢复。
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

已知离线时不发送请求。写入超时或连接丢失后禁止自动重发，人工核对流程见 [Trade Feedback](trade-feedback.md#trade-feedback)。

## Trade ticket

During [trade line editing](#交易线编辑), a drag locks the Intraday price axis until release or cancellation. A candle click used for price selection takes precedence over linked day navigation.

The Monitor ticket fits within the shared [chart header](../shared/chart-engine.md#headers-and-information) at the [Monitor minimum panel width](../shared/ui-primitives.md#宽度与视觉). See [UI / Trade 图形](#trade-图形) for line appearance and [风控与写入契约](#风控与写入契约) for strategy and Send semantics.

The top-left Price slot shows the Schwab spread percentage, Ask/Bid and absolute spread when both prices are available for the selected symbol. Price fills the slot while either side is missing. Spread percentage uses 24px text, followed by two 14px Ask/Bid rows in 12px text and the 11px absolute spread aligned with Bid near the bottom. Gaps are 8px. Spread warnings and estimate semantics belong to [Schwab 账户与交易](#交易区与图上操作).

The **120px** header and its bottom rule stay fixed. The ticket uses a single column up to **350px** wide. The amount, slider and current quantity share the left edge. The slider and parameter group share the right edge. For optical alignment, Long and Send extend 6px beyond the left and right rail endpoints respectively. The top row leaves room for Chart Reset. Order warnings and manual checks share the OHLC row. Order receipts and fills appear over the list. See [Trade Feedback](trade-feedback.md#trade-feedback).

- **Summary** — Align the bottom edges of the 16px semibold estimate and the 13px Risk, Market or exit details with the bottom of the circular Go to Latest button. Leave 12px between the values. Risk percentage and amount use a middle dot.
- **Quantity** — A native range with a 20px hit area uses a 3px gray track, dark gray fill and a 12px round white thumb. Slots are evenly spaced and frozen during `:active`. The rail has no ticks or scale labels. Place the 12px regular quantity immediately below the left endpoint. Center the 10px actual position percentage vertically beside the quantity. Keep the pair at the top of the parameter row. Only the accessible value includes the share unit. A locked entry pair shows a lock beside its quantity. Hide the rail for locked or single-slot quantities.
- **Parameters** — Use the same 22px row as the quantity. Use 10px preset labels in right-aligned 20px controls. For Long and Short, use 3px horizontal padding per side and 2px between presets. Place the transparent 26×22px switch immediately after E20, beneath Go to Latest. Raise the 12px shield by 1px inside the switch to align its center with the 20px presets. Keep the accessible name and tooltip when the presets are hidden. For Reduce, show percentage presets. For position Stop, keep the price and duration groups distinct.
- **Actions** — Long, Short, Reduce, Stop and Send are independent 23px capsules matching the period switch height, with 11px semibold labels. Leave 4px between adjacent actions, 20px between entry and position groups, 6px between Auto and Send, and 7px above the rule. Keep the position group's space when flat. Browse shows the main actions only and preserves the rest of the ticket's space.

### Trade 图形

BUY、BUY_TO_COVER 使用 Blue，SELL_SHORT、SELL 使用 Red。保护线按实际平仓方向着色。已确认的活动挂单使用实线。待提交的新单草稿和未确认的改价使用长虚线，线段 12 CSS px，间隔 6 CSS px。改回挂单原价或退出改单时恢复实线。Send 成功的挂单以确认价显示为实线，线型取决于编辑确认状态。Buy Market 和 Sell Market 各自预览只读的蓝色 Ask 或红色 Bid，报价缺失时对应参考线留空。Daily 和 Intraday 在 K 线及指标下方用公开 primitive 的 bottom 层绘制，常态线宽一个物理像素，双图选中线宽 0.8 CSS px，颜色与虚实不变。右轴原生标签只显示价格。编辑见[交易线编辑](#交易线编辑)。命中可编辑线后可上下拖动，重合的可编辑线可点击轮换。Alert 与 Trade 共用坐标、命中范围和横线 renderer，各自处理编辑与提交。报价来源见 [Schwab 交易区](#交易区与图上操作)。

浏览时双图常驻纽约当天保护性 SELL STOP、BUY_TO_COVER STOP 的实际成交均价，按单汇总当天分笔。明细预览显示所选订单的成交均价，同一订单只画一次。成交线沿用方向色和单物理像素实线，常驻透明度 60%，预览完全不透明。右轴成交价用蓝白或红灰 45° 模糊斜纹，深灰数字保持清晰。价格块拥挤时优先挂单、预览、最近成交。成交线只读，不参与命中和自动缩放。

交易区报价突出价差百分比，右侧同列蓝色 Ask / 红色 Bid，绝对差灰色；百分比宽价差时主红粗体。Long 使用蓝色，Short 使用红色。Reduce 和持仓 Stop 未选时为中性，选中时平多为红、平空为蓝。四个独立胶囊常态浅灰，选中时用方向色浅底和细轮廓。预设采用中性选中底色。入场 Stop 开关复用持仓 Stop 的盾牌路径。开启时以 60% 保护单方向色混合 40% Muted 灰，描边和填充同色且不透明。Long 卖出保护用红色，Short 回补保护用蓝色。关闭时只留灰色描边。下方持仓 Stop 保留图标和文字。可用的 Send 采用周期选中项的深石墨色底和白字。控件位置见 [Trade ticket](#trade-ticket)。

## 实现入口与接口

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

## 交易控件

`trade.ts` 的 `quantityScale` 将股数上限和步长映射为零基档位。拖动时冻结映射，数量预览和 Send 共用实际股数。

| 场景 | 图形 | 含义 |
| --- | --- | --- |
| Trade Long / Short | 牛头 / 熊掌实心剪影 | 开多或加多 / 开空或加空 |
| Trade Reduce / Stop | Stack Push / Shield 线性轮廓 | 减仓或回补 / 保护已有仓位 |
| Trade 入场类型 | 无外框盾牌，实心开启、空心关闭 | 开启使用触发母单与保护子单，关闭使用 Market |
| Trade 数量锁定 | 股数旁的小锁 | 未成交母子单的股数只读 |
| Trade Auto | 浅灰圆形按钮内蓝色线性 `↺` | 恢复自动价或原单价 |

- Trade 四个主动作在文字左侧使用 13px 本地 SVG 遮罩，随文字着色。资源统一放在 [icons/trade](../../ui/public/icons/trade/)，对应 `bull.svg`、`paw.svg`、[Tabler Stack Push](https://tabler.io/icons/icon/stack-push) 和 [Lucide Shield](https://lucide.dev/icons/shield)。Stack Push 轮廓放大至 1.25 倍抵消图形留白。数量锁定用 12px 线性小锁。
- Trade Auto 使用与动作等高的圆形 icon-button，16px 线性回转箭头 SVG 向右、向上各补偿 0.5px。保留英文可访问名称，不设置 title。
