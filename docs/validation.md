# 验证记录

## 2026-12-23 运行快照

- macOS，Python 3.13.18。按[本地数据索引](runtime-data.md)只读核对主工作区 5 个 SQLite 库、最新工作区和分组，运行示例 SQL，核对文档链接和 Git 忽略规则。
- 在临时目录使用实际 42 只 Focus 的 Longbridge 历史数据，将美东 2026-12-22 15:55 的四周期共 168 根记录放入图表内存，核对 15:55:10 的开放根和 16:00 的移除。使用历史记录验证取样边界，未接入盘中推送。
- 行情与 Holdings 连续两次整十秒发布，间隔 10 秒，核对未取得账户数据时的空数组、目录 0700 和文件 0600。工作台用真实工作区和 Scan 副本启动，券商任务在联网前取消。检查 42 只 Focus、73 只 Discover 和 36 只 Excluded 的行情键集合。重复启动无重复任务，关闭两任务均取消，限定 symbol 时无导出。
- 由本机终端对运行中的 Monitor 做一次只读 GET，用返回的实时报价、盘中字段、持仓和订单在临时目录运行两轮导出。42 只 Focus 的报价与盘中字段、4 行持仓的归属与数量、4 笔活动订单的方向、状态、数量和止损价均匹配。持仓文件不含订单编号、成交明细或空值占位。临时文件已清理。
- [指标索引](runtime-data.md#指标索引)与导出。用本地 Longbridge 真实历史记录在临时库检验 42 只 Focus。将 2026-12-22 历史根作为开放根输入，09:39:59 和 15:59:59 各有 42 份 CumVol 与 LocalVol，局部窗口分别为 5m、15m。验证后端状态与写出后读回值一致。未验证盘中实时推送。
- ATR 缓存覆盖 0、1、42 只时，只输出对应数量的 ATR。逐股核对 Monitor 参考值、收盘切换与跨日失效。采样调用跟踪和 SQLite 语句跟踪未见历史查询、整段指标或量比重算。10 次采集耗时中位数约 1.5 ms，仅含这 42 只的内存采集，不含实时报价内容、文件写入或常驻服务负载。
- 当次账户没有纯 Entry 或 Sold Today 样本，未验证全年成交派生值。未替换常驻服务，未使用真实账户进行交易操作。

## 2026-12-22 · 交易线编辑与当天清仓回归 Focus

- macOS 上将选中线宽调至 0.8 CSS px 后构建通过，已核对 `ui/public/price-lines.js`，常态线及 Alert 线宽不变。本次微调未重跑测试或目测。
- macOS，Python 3.13，`short-mode`。前端构建及 94 项 Node 测试通过，覆盖拖动偏移、Shift 切换、自动和手动比例恢复、方向键调价、双向草稿吸附、真实挂单实线限制及 K 线点击优先级。内置浏览器在本机 Monitor 打开 Long 草稿，确认数量、风险和预设显示，Esc 退出，控制台无错误。未在浏览器中实拖或肉眼检查 Alert 隐藏及线条粗细。
- Schwab、名单、工作区、Scan 集成、盘中状态、Alert 和交易策略共 153 项定向测试通过，覆盖不合格清仓、重新持仓、活动委托、手动移出和再次平仓。在临时工作区用真实名单和账户快照核对回归、候选监控及订阅去重。
- 纽约 12 月 21 日盘中，通过 LaunchAgent 重启本机正式服务。只读核对 Scan 和 Monitor，符合条件的真实清仓记录同时在 Holdings 和 Focus，盘中状态可用，有持仓或活动委托的股票继续由 Holdings 展示。当时没有不合格的真实清仓样本。未向券商下单、改单或撤单。

## 2026-12-21 · Nasdaq 公司资料和财报请求超时修复

- macOS、Python 3.13.18、aiohttp 3.14.5。只读检查本轮日志和正式 SQLite，修复前公司表最近成功于 12 月 17 日 07:14:56 UTC。内置浏览器打开 Screener 返回 7,097 行，12 月 14 日财报接口返回 JSON。用户终端使用同一套 aiohttp 请求访问 Screener，HTTP 7899 和 SOCKS5 7898 均约 0.15 秒完成 TLS，30 秒内均未读到 HTTP 响应头。
- 用户在 Mac 终端固定 HTTP 7899，用 aiohttp 获取 2026-12-14 财报。原请求头、仅加语言、仅换 User-Agent 均超时。用完整 User-Agent 和英文 Accept-Language、移除 Origin 与 Referer 后，财报 0.65 秒解析出 17 条、Screener 0.99 秒解析出 6,716 个符号。两者均返回 HTTP 200。已核对正式请求头与该组完全一致。未单独归因到某个字段，未测试 curl 或 HTTP/2。
- 用户通过 LaunchAgent 重启，后台于北京时间 17:57:57 自动更新正式 SQLite，写入 6,716 个符号，5,744 个有正市值。正式服务 `/v1/additional-info?symbol=AAPL.US` 返回新市值和 `companies_stale=false`。17:58:49 核对 2026-12-14 至 2027-02-04 全部 53 日财报已更新，诊断接口显示任务结束，三个错误字段均为 null。未等待下次纽约跨日调度。
- 附加信息定向测试 26 项通过，含两个接口的请求头和代理、超时阶段、重试次数、错误信息不暴露请求细节、保留成功缓存。另 1 项 WebSocket 集成用例因沙箱禁止监听本机端口，在启动测试服务器时失败。未修改代理设置或 Massive。

## 2026-12-21 · Schwab 交易反馈与当天 Fills

- macOS，`short-mode`。用 LaunchAgent 平滑重启本机 8888 正式服务。只读检查 `/v1/schwab`，订阅、REST 和页面状态均正常。按纽约日期逐日核对本次返回的真实 Orders，含同单多次成交，Fills 分组后的分笔总数与原始成交条数一致，数量、金额及均价有效。
- 当天尚无成交。在内置浏览器确认 Holdings 显示 Live，Fills 默认收起，展开显示 No fills today，Esc 关闭。开合前后标题行 y=55px、高 51px、宽 687px，无溢出。未用历史订单模拟当天实盘成交。
- `npm run build --prefix ui`、交易与持仓前端 44 项、Schwab 网关、接入、交易策略与历史后端 206 项、`git diff --check` 通过。隔离用例覆盖不同步到达的回执与成交、撤单确认、推送去重、5 秒消失、跨日分笔与重连不重播。`afinfo` 确认双音 WAV 为 44.1 kHz、0.45 秒。
- 未向券商下单、改单或撤单。真实成交的推送、端到端时延及扬声器听感需在实盘发生时核对。

## 2026-12-20 · Monitor 交易区布局、Stop 开关与整股档位

- macOS，`short-mode`，使用本机 8888 正式 Monitor 和内置浏览器。选取一只无持仓标的及一只已有 Stop 的多头持仓，检查草稿后按 Esc 退出。未启动模拟服务，未向券商提交、修改或撤销订单。
- 540px 面板，120px 表头。通过页面元素尺寸核对价差、Ask/Bid、周期和 Chart Reset 的位置。16px 半粗总额、滑轨、12px 常规股数左侧对齐，Long 和 Send 分别向外补偿 6px，开仓与持仓组间隔 20px，动作按钮与周期控件外高均为 23px。四个 SVG 均由正式服务返回并与本地文件逐字节一致。
- 在 540px 面板上复核 Reduce 和持仓 Stop。金额、平仓说明与 Go to Latest 底边齐平，12px 股数和 10px 比例的垂直中心均为 y=71px。持仓 Stop 的预设和时效组保留 8px 间距。Long / Short 的盾牌与 Go to Latest 中心在同一竖线上。读取 SVG 实际边界和样式，确认开启分别为红、蓝实心，关闭为灰色空心，预设字号 10px。鼠标和空格键均可切换。
- 真实双边报价下核对 Long / Short 切换 Market 后的 Ask / Bid 预估，确认 Market 隐藏保护价预设和 Risk。持仓场景核对反向开仓禁用、Reduce 比例与金额、已有 Stop 的 E10 和 -30m 联动，确认仅选预设时 Auto 隐藏。
- 当日触发价缺失时，Ask 19.44 对应 Long 默认 1,020 股（19,829）、最右 2,314 股（44,984），Bid 18.85 对应 Short 默认 1,060 股（19,981）、最右 2,387 股（44,995）。两边均确认关闭 Stop 后保留手选股数，金额旁显示 Market。
- `npm run build --prefix ui`、`git diff --check` 通过。`node --test ui/tests/trade.test.mjs` 全部 32 项通过，离线补充缺价、整股档位、Risk、手动拖价及恢复、空头回补、单股和多张 Stop、母子单锁量等分支。
- 实测 Long / Short 的 Day、ATR、E10、E20 水平内边距各 3px，按钮间距 2px。12px 盾牌与四个预设的垂直中心均为 y=74px。选中 E20 后其右边界与开关点击区左边界相接且无重叠。切换 Market 后预设隐藏，盾牌位置不变。未做截图或目测验证。
- 当前真实标的缺当日 Regular 极值，未现场核对母子单 Risk 数值。未验证真实空头持仓、券商写操作或 Safari。

## 2026-12-19 · Monitor 多空交易

- 主仓库 `short-mode`。Python 3.13.18，Node 24.24.0，仓库 TypeScript 编译器。离线使用本机回环 HTTP、测试凭证和 MockTransport。没有启动正式服务，也没有连接真实账户或提交、修改、撤销真实订单。
- `test_schwab`、`test_schwab_backend`、`test_schwab_history`、`test_trade_strategies` 共 204 项通过。覆盖多空指令、开仓金额和风险比例、平仓方向、保护单缩量与回读、原单被改动、撤单前成交、子单独立改单、时效、拒绝和未知结果、FIFO 及 HTTP 路由。
- `trade`、`schwab-data`、`holdings-columns`、`list-interactions` 共 48 项通过。覆盖切股重置和反向禁用、双图线、Stop 开关、价位标尺与时效覆写、单张及多张 Stop、数量和防重复提交。完成 TypeScript 编译与类型检查。
- 未做 Safari 视觉验收。真实账户卖空权限、借券、券商对空头母子单及延迟止损的接受情况、部分成交和回报时序均待实盘核对。保护单变更与市价平仓是分开的券商操作，不能保证同时完成。

## 2026-12-18 · Schwab Streaming 重连与 Intraday Reset

- 本机正式 Monitor 在启用系统 SOCKS 时重试报 ImportError。安装 `python-socks[asyncio]` 并重启后 Streaming 和 REST 均为 connected。以真实 ENOV 核对显式 REST 刷新，随后收到更新的 Streaming Bid/Ask。隔离浏览器核对 Intraday Reset 在最新视图可点击并显示双边报价。
- TypeScript 构建、35 项图表和交易 UI 用例、6 项 Schwab Streaming 与报价定向用例通过。离线覆盖重连后恢复订阅及 REST 刷新后的单侧增量。实盘下单未参与验证。

## 2026-12-18 · 价差提示和交易拒绝原因

- 本机 TypeScript 构建和 26 项交易 UI 定向用例通过。覆盖价差阈值与 Send 可用状态，以及金额、风险、止损距离、报价边界和持仓拒绝提示。正式服务只读确认已提供新版前端文件及实际风控限额。实盘下单和浏览器交互未覆盖。

## 2026-12-17 · Torque 登录自启动方案

- 本机确认 8888 由终端启动的 Torque 监听，`torque` 和 `local.torque` 均未注册。从 README 提取安装命令和 plist，shell 语法、`plutil -lint`、仓库路径和 Python 启动入口均通过。登录启动和自动拉起留待安装后验证。

## 2026-12-17 · 蜡烛影线边缘透明度

- 本机 macOS、隔离 Chrome，使用正式服务的真实日线和盘中行情。读取实际画布绘制参数，确认 1× 单像素影线保持实色，2× 三像素影线两侧对称减淡且中间保持实色，主价格区实体保持实色。成交额区的 Daily 越界影线叠乘越界透明度。覆盖价格区和下方越界区，表头越界、Safari 与物理屏幕观感留待人工核对。
- TypeScript 构建和 8 项图表定向用例通过。浏览器验证拦截写入，无截图。

## 2026-12-17 · Daily F 预览横向平移

- 本机 macOS、隔离 Chrome 2×，使用正式 Review 的真实日线。按住 F 时双向横滑、鼠标拖动和单指触控平移均可移动时间窗口。越过起始窗口后显示更早的历史蜡烛，纵向范围按当前可见区间更新。点击保持原选日，时间轴拖拽与捏合保持当前柱距。松开 F 保留时间窗口和柱距，恢复 75% 锚点与 8 CSS px / 1%。再次按住 F 后用 R 回到最新并恢复默认柱距。
- TypeScript 构建和 33 项图表及交易 UI 定向用例通过。浏览器验证拦截写入，无截图。浏览器未实测 Safari 和 Monitor 活动价格线。

## 2026-12-17 · 共用蜡烛几何与日图越界

- 本机 macOS、隔离 Chromium，正式 Monitor 真实行情。按实际画布比例测量 Daily 和 Intraday 默认中心距 4.5 CSS px。1× 为实体 3、影线 1、净空 1–2 个设备像素，2× 为实体 7、影线 3、净空 2 个设备像素。核对全部盘中周期、双向横滑、时间轴拖拽、Chromium 双指触控捏合、反复 F 和 Reset。带纵向分量的横滑保持中心距。
- 验证 Daily 主价格区 75% 锚点与 8 CSS px / 1%。拖动分隔条后，用真实日线核对表头越界的 30% 透明度、成交额区延伸和 F 退出恢复。用 Scan 的 AAON.US 和 Review 的 ABCL.US 真实窗口在隔离页面核对共用图表，保留正式服务模式。Scan 的越界层先于成交额柱绘制，Review 放大后按住和松开 F 保留横向视口。
- TypeScript 构建和 8 项图表定向用例通过。浏览器测试拦截写请求，不截图。Safari 的实体边缘与系统触控板观感留待人工核对。

## 2026-12-17 · 双图挂单确认线型

- macOS、隔离 Chrome 2×，读取正式 Monitor 的 BRBR 活动母子单。双图原挂单为实线。Buy Market 的待提交预览和拖动后的保护价为长虚线，未改的母单仍为实线，Esc 恢复原价和实线。浏览器拦截所有写请求。
- 项目 TypeScript 编译及 32 项前端定向用例通过。用例覆盖部分成交后的活动挂单仍为实线、未确认改价为虚线，以及 Send 返回接受后改价转为实线。本轮确认路径使用现有前端用例，真实验证停在图上草稿。

## 2026-12-17 · BRBR 未成交买入组

- 一股 BRBR 的买入触发价从 19.60 尝试上调到 19.61。Schwab 拒绝带保护子策略的 PUT，返回 HTTP 400 与 `Replacing order cannot have child orders.`。该次买入改价未生效。
- 等待触发的保护子单用自身 ID 原生替换，16.77 降到 16.76，仍挂在原买入母单下。真实母单同时返回了 `REPLACED` 的旧子单和 `AWAITING_PARENT_ORDER` 的新子单；本机 Chrome 确认双图识别当前两腿并忽略已替换子单。
- 用户授权后一股 BRBR 通过正式 Monitor 实测。确认原 19.60 母单及 16.76 活动保护单都已撤销，再重挂完整母子单。Schwab 回读显示新母单 19.61 为 `WORKING`，其一股 16.76 保护 Stop 为 `AWAITING_PARENT_ORDER`，新旧母单均零成交。
- TypeScript 构建、25 项交易 UI 用例和 30 项后端定向用例通过。后端覆盖只改保护价、只改买入价、两价一起改，以及原母单在撤单期间已有成交时阻止重挂。实盘覆盖先改保护价和另一次只改买入价。

## 2026-12-17 · 母子单改单与交易线

- 本机 macOS、隔离 Chrome 2×，使用正式 Monitor 的真实持仓、未成交母子单和双边报价。快照中 `editable=false` 的活动保护子单可以拖动，双图同步且 Send 可用。拖动不发单笔资格请求。未成交母子两腿分别拖动后，两张图保留两处草稿，股数锁定。Esc 恢复挂单价。
- Buy Market 只有蓝色 Ask 参考线，Sell Market 只有红色 Bid 参考线，两者均保留真实挂单。浏览器仅读。正式服务已在 8888 重启并保留 Monitor，已移除的单笔预查路由返回 404。

## 2026-12-16 · 共用面板尺寸

- 1280×860 核对三种模式的 List 和图表分界在 120px、Search 间距为 2:1、Scan 计数贴近模式按钮。隔离页面临时提高同一个表头高度变量，Daily、Intraday、List 和 Holdings 分界一起移动。核对 Monitor 540px 的面板下限、Holdings 折叠、滑轨与按钮位置，以及 1000px 窗口下 Review 的 320px 下限、键盘调宽与恢复。TypeScript 构建通过。浏览器仅放行读取和模式切换，结束时恢复原模式。本轮实测限于 Chrome 2×。

## 2026-12-16 · Chart、交易区与 List 对齐

- 本机 macOS、隔离 Chrome 1280×860、2×，使用正式服务的真实行情和持仓核对 Scan、Monitor 与 Review。Scan 计数距模式按钮 8px。三种模式的 Search 左右间距均为 2:1，Review 实测底线 129px、左右分别留 32px 和 16px。三种模式均通过 `/` 聚焦并输入，输入时保留灰色底线。Scan 和 Review 保留导航上方留白。Monitor 的 Holdings 标题下移 5px，展开时分界在表头顶部下方 120px，与图表齐平，折叠时隐藏。
- Monitor 使用 APPN.US 核对 540px 面板。报价与 Daily 股票代码中心对齐，Market Cap 与 Daily 指标底部对齐，周期控件上下各留 5.75px。滑轨与 Reset 中心线重合，策略和 Send 仍距分界 6.5px。真实持仓验证了卖出和 EMA 选项的位置及卖出比例选择。
- 拖动确认 Buy Market 总额更新，Buy Stop 显示总额和 Risk。样本的 Regular High/Low 齐全，缺价分支及实际重新授权未覆盖。TypeScript 构建通过。浏览器仅放行读取和模式切换，结束时恢复原模式。

## 2026-12-15 · 名单宽度

- List 在本机隔离 Chrome 用合成持仓和会话状态核对。盘外、开盘字段为空、量比就绪和收盘时，List 均为 711 px。展开长明细后为 870 px，切换盘中列时保持该宽度。覆盖 Scan 和 Review 按内容分配、分隔条手动加宽与双击恢复、1200px 窗口横向滚动。未覆盖真实开收盘事件和真实账户数据。

## 2026-12-15 · Schwab 网页重新授权

- 本机 14 项 Python 定向测试、TypeScript 构建和 Holdings 前端用例通过。授权协议测试使用临时凭证和本机 HTTP，覆盖同源校验、回调校验、会话过期、并发提交只兑换一次、拒绝兑换重定向和 CLI 授权。
- 正式 Torque 已在 8888 重启并恢复 Monitor 与 Longbridge 连接。确认服务返回新表单和脚本，拒绝缺少 Origin 及跨站的授权请求。实际 Chrome 登录、Safari 粘贴和 Keychain 写入待下次真实授权验证。

## 2026-12-13 · 名单标题悬停

- 本机 Safari 确认 Monitor Focus 分组标题和 Holdings 标题的悬停底色贴齐面板左缘，右端使用共用 12px 内距和半圆。两个标题均可折叠并重新展开。Scan 和 Review 复用同一标题样式，本轮浏览器核对限于 Monitor。

## 2026-12-13 · Review 名单精简

- 本机 Safari 使用真实 Review 名单，确认 Trades 和 Focus 直接显示分组。Trades 折角随行悬停出现，点击原位置可展开 Buy / Sell。TypeScript 构建通过。本轮验证限于 Review 前端。

## 2026-12-12 · Monitor 收盘换窗与 Scan 价格线

- 本机隔离实例读取真实 Longbridge 5m 与 Massive Daily。用可控交易时钟验证切股恰逢 5m 收盘、同时间戳官方修正，以及移出 Monitor 后加入时浏览器接收递增版本。原生 Safari 验证按住拖动时保留历史画面，松手后同版换窗且时间锚点偏移低于 1 CSS px，回到最右端显示最新 K 线。双图分别就绪时，已就绪的日图价格线可操作。
- Safari 在真实 Scan 日图上画线并拖动改价。保存成功后选中股票、Discover Tab 和 workspace 文件保持原状。定向验证覆盖 Focus 进出后的报价起点、持仓线独立检测和统一七天期限。测试写入临时 Alert 库。
- TypeScript 构建、76 项前端与 100 项 Python 定向用例通过。正式 Torque 按原 Review 模式重启并刷新页面，Alert SQLite 已统一，Longbridge 为 CONNECTED，Scan 日图与 Monitor 5m 首窗各返回 256 根。以隔离库保存的真实图上价格验证旧表升级保留价格和期限。本轮覆盖本机行情接续与图表渲染，实盘推送时延、声音听辨及 Studio Display 5K 帧耗时未测。

## 2026-12-12 · 256 根预热与 Safari 历史拖动

- 在原生 Safari 的本机隔离实例读取真实 Massive、Longbridge、Review 和只读账户快照。Scan、Monitor、Review 分别预热 152、18、151 个可选标的，另外两个模式各留一个入口。按键和鼠标热切样本为 4–16 ms，换周期为 4–14 ms，切模式为 15–37 ms。样本记录 0 个空白帧。提前打开尚未准备好的长 5m，样本耗时 1.15 秒，旧图保持显示。
- Safari 按帧执行 9 次连续拖动，跨越多个 Review 5m 窗口。浏览器分段读齐 38,962 根，图表在该样本内提交 512–768 根，单次提交 3–7 ms。117 个拖动帧的最大间隔为 21 ms。切走后回到 256 根，再选中该股恢复记忆的 5m。点击较早的真实成交能定位到对应窗口。
- 最终换窗锚点用正式服务的真实 1h 窗口回归验证。430 根宽视口只多读一段，未启动全区间读取。按住拖动期间只前插早期行情，释放后缩回 768 根，逻辑视口位置保持一致。1280×720 是临时显示环境，常用 Studio Display 5K 的物理显示未重新测量。
- 正式 Torque 后台已恢复运行，Longbridge 状态为 `CONNECTED`。三模式的首窗、相邻历史窗和完整序列指标对照一致。启动后的 Massive 例行任务更新了本机拆股文件。TypeScript 构建、76 项前端与 59 项 Python 定向测试通过。

## 2026-12-12 · 切股耗时分解与预构建试验

- 本机应用内浏览器验证 Section 折角为黑色 5 px，Review Trades 与 Monitor Holdings 的 Symbol 折角为 4 px、向右移 3 px。Review 两笔真实成交分别显示 `Dec 8 11:47` 和 `Nov 24 10:51`，时间列起点一致。TypeScript 构建与 76 项前端测试通过。
- 隔离实例使用真实 Massive、Longbridge 和 Review 行情。下表是从按键到两图都具备数据后的首个可绘制帧中位数。Scan 只有日图。冷切每种模式 5 次，预读列只统计实际命中，Review 样本为 1h。正式后台未重启，当前 `/v1/chart?timeframe=1d` 返回 400。Safari 网页 App 和实时推送负载未单独测量。

| 模式 | 冷切 | 命中日图预读 | 命中双图预读试验 |
| --- | ---: | ---: | ---: |
| Scan | 79 ms | 10 ms（3 次） | — |
| Review | 179 ms | 30 ms（5 次） | 18 ms（5 次） |
| Monitor | 81 ms | 28 ms（5 次） | 10 ms（3 次） |

- Review 和 Monitor 双图预读命中的 8 次 1h 切换样本没有空白帧。Review 同一只约 3.9 万根 5m 的缓存命中样本有两次，分别为 152 ms 和 177 ms。仅序列 `setData` 占 75–91 ms。使用两只真实股票预先构建两张 5m 盘中图后，独立测试页 5 次交换图表到可绘制帧为 9–13 ms。
- 当前 Scan 三个名单共 154 股、84,891 根日 K。读取完整有指标数据的未压缩 JSON 共 31.2 MB，Discover 的 95 股占 19.0 MB。序列读取共 5.8 秒，Node V8 一次性解析用时 79 ms，解析后的额外堆占用约 37 MB。Review 当前范围有 7,548,189 根盘中 K 线，涵盖 151 股的四个周期。
- 单进程抽样时，SQLite 读取及 Bar 构造、指标计算、JSON 编码的中位数依次为日图 2.4 / 10.3 / 1.9 ms，Review 1h 为 16 / 58 / 11 ms，Review 长 5m 为 92 / 706 / 135 ms。双图预读和预构建仅在临时验证实例试验。

## 2026-12-12 · 三模式图表切股与名单对齐

- 本机在应用内浏览器使用真实 Massive 日线、Longbridge 历史缓存、Review 成交和 Focus 快照，以及当前账户的只读快照验证。Review、Scan 和 Monitor 命中预读后分别在按键处理中装入 607、607 和 1000 根日 K，用时 18.5、12.1 和 15.2 ms，计时截至向图表提交数据。
- 三个模式键盘选股时隐藏名单指针和悬停层。Review Page Down 展开目标周。Review Trades、Focus 和 Monitor Holdings 的折角与文字轨道对齐，Trades 明细的成交时间间隔为 12 px。Scan 手动放大到 5.5 px 后切 Review 恢复 5 px，Review 切 tab 恢复原视口位置和间距。
- 冷选同一组四个 Review 标的，终端测得既有服务的首张 Daily 消息中位数为 383 ms，修改后的隔离实例为 146 ms。`GET /v1/chart?timeframe=1d` 只返回 Daily，同一数据上下文的版本能让后续 WebSocket 选择只补所需盘中周期。
- TypeScript 构建、76 项前端与 59 项 Python 定向用例通过。本轮未重启正式服务、连接额外券商会话或做订单操作，未单独测 Safari 网页 App。

## 2026-12-09 · 迁移后 Longbridge、Schwab 与代理

- 本机 macOS 的 Torque 首页和 `/health` 均返回 200，Massive 为 Ready。Longbridge Quote 为 `DISCONNECTED`，历史任务报告 `401003 token expired`。用 SDK 5.0.0 在默认 CN 接入点对当前 Focus 的 APPN.US 做单次只读报价，两个配置账号均返回同一错误。待更新两个 Access Token 后验证行情恢复。
- 直连、Clash SOCKS5 `7898` 和 HTTP CONNECT `7899` 均收到 Longbridge CN/Global 的 HTTPS 和 Quote 网关响应，以及 Schwab API 的 HTTPS 响应。代理路径测试未携带凭证。
- 运行中的 `/v1/schwab` 显示认证 `valid`、REST 和 Streaming 均为 `connected`，账户与订单快照于北京时间 22:17:59 刷新。券商验证仅覆盖只读连接和快照，未提交、修改或撤销订单。

## 2026-12-07 · Torque 名称与图标

- macOS 本机服务从 `/Users/cyno/torque` 启动。健康接口返回 `running`，真实 Longbridge Quote 状态为 `CONNECTED`，并收到报价推送。
- macOS 本机 HTTP 验证首页、manifest 和 Dock PNG 均返回 200 且 MIME 类型正确。manifest 的 `maskable` 图标与 Apple touch icon 共用 1024×1024 纯白底 RGB PNG，主体宽 960px，左右各留 32px，图案上边缘为 y=294px。本机 HTTP 返回的图片与文件一致，Safari 网页 App 更新后的 Dock 渲染未实测。
- 本机 LaunchAgent 配置通过 `plutil -lint`，使用最小环境验证现有 Python 启动入口可解析参数。未注册登录任务或重启 macOS。
- 主环境的 Python 命令帮助、`pip check`、pytest 命令以及模拟器的 pip 命令均可在新目录运行。TypeScript 检查和 `git diff --check` 通过。本轮未提交、修改或撤销订单。

## 2026-12-07 · 名单与历史诊断

- 本机读 2026-12-04 真实名单及 Longbridge SQLite 的临时副本。Monitor 名单含 23 个 Focus 标的，读取名单时调用历史状态计算 0 次。选中 ADMA.US 的 Daily 和 1h 仍返回真实缓存及诊断，按 symbol 查询 readiness 同样保留诊断。验证未连接券商或重启正式服务。
- 41 项 Python 定向用例、76 项前端用例、TypeScript 构建与 `git diff --check` 通过。

## 2026-12-07 · Warning 复核

- 本机通过 TypeScript 构建、76 项前端测试和 25 项附加资料定向测试。覆盖账户有快照但 Schwab REST 不可用时的 Send 反馈、网络失败的未知订单状态，以及财报部分重试成功时未恢复日期的提示。附加资料使用现有真实缓存验证筛选，其余故障和订单用例离线执行。

## 2026-12-07 · Warning 表头布局

- 隔离 Chrome 核对 Scan 320/610px、Monitor 540/700px。显示一条或四条 Daily 告警时，表头分界、财报、重置按钮、指标、OHLC、绘图区与交易卡片的坐标一致；540px 下同时显示买卖价，文字完整。空间不足时只滚动表头右侧告警。
- Holdings 展开及折叠时，告警紧接计数，标题和名单面板高度不变。Scan 失败胶囊与日期、Refresh 同行，分界位置不变。TypeScript 构建、75 项前端用例与 `git diff --check` 通过。本轮只验证布局，无券商写入。
- Chrome 核对计数为 0 和 24 时，告警胶囊与计数均相隔 20px。展开和折叠下，标题、账户值与名单坐标一致。

## 2026-12-07 · Warning 与 Python 源码启动

- macOS 本机 Python 3.13.1 与隔离 Chrome。Monitor 按原参数启动后，只读检查 `/health`、`/v1/scan` 和 ADMA.US 的图表。Longbridge 为 CONNECTED，ADMA.US 为 full，Daily 1000 根、1h 538 根；列表包含行情告警字段和 Schwab 只读刷新状态。隔离目录另用当前真实 Scan 截面、Massive、Longbridge 与 Nasdaq 缓存核对图表及资料读取。
- Chrome 核对三条并发胶囊、540px Intraday 中交易区可见时的图标命中、悬浮延迟、点击直接打开、鼠标移入胶囊保持、移出关闭及状态恢复立即移除。异常界面的图标和文案在离线 DOM 验证，未刻意中断真实行情或授权。
- TypeScript 构建、75 项前端用例、129 项 Python 定向用例通过。本机环境移除可编辑安装后验证了服务和模拟器入口、依赖清单与 pip check。Schwab 下单、改单、撤单及结果未知只走离线协议测试，实盘操作未覆盖。

## 2026-12-06 · Intraday 成交额换日标记留白

本机隔离 Chrome 使用 ADMA.US 的真实 Longbridge 缓存。检查 1h 最近交易日的成交额柱与 `∧` 之间的实际像素留白，1× 与 2× 像素密度分别为 2 和 1 CSS px。TypeScript 构建、6 项图表用例和 `git diff --check` 通过。

## 2026-12-06 · Intraday 按 symbol 记忆周期

本机隔离 Chrome 通过正式页面和 WebSocket 读取 ADMA.US、NVDA.US 的真实 Longbridge 缓存。两股初始均为 1h，分别选择 30m、15m 后切股恢复各自周期。ADMA 从隔离 Focus 移除再加入后恢复 30m，刷新页面后两股均回到 1h。各步核对按钮、后端选择和图表渲染。

TypeScript 构建、75 项前端用例和 `git diff --check` 通过。浏览器验收覆盖隔离的 Monitor 缓存会话。

## 2026-12-06 · Daily F 价格预览

本机隔离 Chrome 使用 ADMA.US 的 Longbridge 日 K，以及 NVDA.US、JBDI.US、BRK.A.US 的 Massive 日 K 缓存。四只股票各测试最新视口和缩放后平移的历史视口。按住和松开 F 时，柱距、横向位置、可见区间及绘图区宽度均一致，价格恢复常规比例，原先裁切的 K 线在预览时完整显示。输入框、失焦和 Reset 行为通过。

TypeScript 构建、75 项前端用例与 `git diff --check` 通过。本轮浏览器验证使用只读缓存。

## 2026-12-06 · 最近交易日使用蓝色

本机 Chrome 用真实 ADMA.US 缓存验证。美东周五收盘后及隔离时钟推进至周日时，价格与成交额两处仍只在周五首根显示蓝色 `∧`。TypeScript 构建、6 项图表定向用例与 `git diff --check` 通过，正式 Monitor 已提供新文件。

## 2026-12-06 · 按住 D 查看盘中换日标记

本机 Chrome 使用隔离的真实 ADMA.US 缓存核对 5m、15m、30m、1h。按住 D 时价格区出现 `∧`，松开或触发窗口失焦后消失。Search 输入焦点忽略 D。成交额标记常显，两个 pane 的路径和颜色一致，全不透明，当天使用 EMA10 蓝色。TypeScript 构建、6 项图表定向用例与 `git diff --check` 通过。正式 Monitor 已提供新静态文件。

## 2026-12-06 · Intraday 价格区换日标记

本机 Chrome 用真实 ADMA.US 缓存核对 5m、15m、30m、1h。价格区 `∧` 由两条斜线绘制，当天用 EMA10 蓝色，历史用首根涨跌色，均为 75% 不透明度。隔离时钟跨美东午夜后，标记恢复当根涨跌色；成交额区保持全不透明的空心和实心三角。TypeScript 构建、6 项图表定向测试和 `git diff --check` 通过，正式服务已提供新文件。

## 2026-12-05 · Intraday 首根 K 线三角

本机 Chrome 使用隔离的真实 ADMA.US 行情缓存和可控的美东时钟。5m、15m、30m、1h 的双 pane 标记均对齐 `09:30` 首根。实测全不透明、等边、当日空心和历史实心。确认缩放时三角边长与原生 K 线实体同宽，原生 pane 可拖动，跨美东午夜后标记转为实心。在 2× 像素密度下逐段使用真实开盘数据更新开放 `1h`，三角跟随下影线并保持 12 CSS px 间隔。TypeScript 构建、6 项图表定向测试和 `git diff --check` 通过。正式服务已提供新静态文件。

## 2026-12-05 · Monitor 整点 1h

本机 macOS 使用独立行情会话和本月已经访问的 ADMA.US。美东 2026-12-04 午盘，Longbridge Quote 为 CONNECTED，四个原生 candle 周期均订阅成功。只读 WebSocket 在 12:00 开始的同一根 1h 收到 36 条开放根消息，涵盖三个成交量值。复制的真实 SQLite 缓存生成 538 根整点 1h，逐根核对 OHLC、股数、成交额；启动后缓存只保留官方窗口和对应批次。

定向 Python 77 项、UI 75 项、TypeScript 构建及 `git diff --check` 通过。纽约开盘和整点/半点切换由定向离线用例覆盖，实时验收限单只股票和一个开放桶。验证未接入 Schwab 或操作订单。

## 2026-11-25 · Holdings 树线等宽

本机 macOS 正式 Monitor 展开真实 Buy 和 Stop，浏览器实测两类分支的横竖线均为 1 px。Buy 为 Muted 灰实线，通往 Stop 的分支为浅灰虚线。本轮只核对展开样式。`git diff --check` 通过。

## 2026-11-25 · Ext 零值和 Holdings 树线

本机 macOS 正式 Monitor 在美东约 03:32 核对真实扩展报价。Focus 和 Holdings 的非零 Ext 保留两位小数，零值留空。展开真实 Buy 和 Stop，实测已成交横竖线为 2 px 灰色实线，通往活动 Stop 的分支为 1 px 浅灰虚线。Sold 和 Entry 无实盘样本，本轮以共用分支样式覆盖。

TypeScript 构建、25 项名单和 Holdings 定向用例及 `git diff --check` 通过。浏览器只展开和收起订单明细。

## 2026-11-25 · Holdings 汇总细线

本机 macOS 正式 Monitor 页面在 2× 像素密度下实测 Total 上沿为 0.5 px，颜色与 Chart pane 分界线一致。TypeScript 构建、7 项 Chart 和 Holdings 定向用例及 `git diff --check` 通过。浏览器验证覆盖展开的 Holdings。

## 2026-11-25 · Holdings 分隔线

本机 macOS 正式 Monitor 页面展开 Holdings 后核对计算样式。表头上沿为 0 px、下沿为 1 px，Total 上沿为 1 px 实线，字重为 400。Focus 表头上方为 12 px。`git diff --check` 通过。本轮验证限于展开状态的显示样式。

## 2026-11-25 · Monitor Focus 表头留白

本机 macOS 正式 Monitor 页面实测 Focus 表头距卡片顶部 12 px，表头高度 24 px，仍为吸顶布局。`git diff --check` 通过。本轮浏览器验证覆盖 Monitor。

## 2026-11-25 · Holdings 标题与名单工具栏

本机 macOS 使用正式 Monitor 和 Scan 的真实数据验证。Holdings 展开和折叠时，标题在箭头右侧 5 px，账户净值完整可见，折叠后标题栏下方 12 px。Focus 使用 Symbol 列头旁的黑色计数，列头文字和行文字保持对齐。Scan 日期、未选中 Tag、折叠的 Filters 和计数均为 11 px 中性灰，展开 Filters 后文字及计数为黑色。工具栏下方留 6 px，两个模式按钮宽度一致。验证后恢复 Monitor 和原折叠状态。

TypeScript 构建、25 项前端定向用例和 `git diff --check` 通过。验证只切换页面模式与折叠显示，未执行交易操作。

## 2026-11-25 · Monitor 双卡与 Scan 准备进度

本机 macOS 用正式服务约美东 02:28 的真实名单与 Schwab 数据核对。在默认、加宽及窄窗口下，Holdings 和 Focus 的行边界、ticker 与铃铛水平位置对齐，名单内无横向溢出。展开真实订单时 Holdings 按内容增高。Scan 的日期下拉透明，与 RFL 共用小 V。切出 Scan 后 Monitor 显示完整 Focus，切回时活动 Tag 已清除，8 个定义仍在。

按当前 Scan 模式重启后，Longbridge 恢复 CONNECTED，Schwab 认证有效，偏好接口只返回名单、排序与 Tag 定义。真实 Massive 处于 Building daily bars 时，阶段文字在名单按钮与日期之间，1 px 原色进度线与左图分界高度差 0 px，轨道透明。空闲实线也在浏览器核对。验证使用盘前数据，未观察到 Regular 紧急颜色和未读波浪同时触发。

TypeScript 构建、39 项前端定向用例与 `git diff --check` 通过。Scan 后端测试 10 项通过，旧有名单继承和分类断言共 3 项失败，用修改前的偏好实现复现相同结果。交易路径只读验证，未提交、修改或撤销订单。

## 2026-11-25 · Holdings 紧凑列宽

本机 Safari 使用正式服务的真实 Regular 持仓及 Buy、Entry、Stop 明细。在 680 px 和 900 px 面板下，表头、主行、展开明细、Total 逐列对齐，数据列坐标一致。列间距为 14 px，价格区到量能列仍为 2 px，增宽的 220 px 全部由操作列吸收。铃铛与 Focus 中心偏差至多 0.02 px。用隔离预览中的 `99,999` 和 `399,996` 核对，最小宽度约 666 px。TypeScript 构建、Holdings 列配置用例和 `git diff --check` 通过。浏览器实测覆盖 Regular 布局。

## 2026-11-25 · Holdings 明细透明背景

本机 macOS 浏览器用正式服务的真实账户快照展开 Buy、Entry、Stop，三类明细的计算背景均为透明。Sell 成交明细沿用同一条背景规则，当前快照无 Sold 样本。另在隔离预览中用 `99,999` 和 `399,996` 检查拟议的紧凑列宽，Regular 布局含展开明细约需 666 px，680 px 面板内金额完整且与 Total 对齐。本轮仅修改背景样式，`git diff --check` 通过。

## 2026-11-25 · 共用 Symbol 行与 Holdings Grid

本机 macOS 在美东 11 月 24 日 Regular 使用正式服务的真实名单、持仓和订单。Safari 测得 Monitor Holdings、Focus 及 Scan Focus、Discover、Excluded 的悬停前后字段位移均为 0 px。方向键从一只 Monitor Focus 切到下一只并聚焦目标行。核验后恢复原有 Monitor 模式和 Scan Focus 入口。

浏览器核对 Holdings 的表头、主行、真实 Entry 和保护 Stop 明细及 Total 对齐。母单撤单按钮显示在 P/L Day，保护 Stop 隐藏自己的按钮。拉宽面板后各列仍对齐，Holdings 与 Focus 的铃铛中心横向偏差为 0 px。Scan 的 680 px 滚动区内表头与主行均为 912 px，共用横向滚动。

TypeScript 构建、38 项前端定向用例和 `git diff --check` 通过。扩展时段的列配置由定向用例覆盖，尚未在扩展时段实测订单明细。全程未向券商提交、修改或撤销订单。

## 2026-11-25 · 紧急未读波浪全白峰值

本机 macOS 浏览器使用正式服务的 CSS，在独立样式预览中核对上行和回撤两档。白色波浪的遮罩峰值与持续流动时的图层不透明度均为 100%，普通档仍为 48% 和 85%，四种波浪均保留 6px 渐隐和 2.8s 周期。`git diff --check` 通过。本轮覆盖浏览器计算样式，未实测行情触发或声音脉冲。

## 2026-11-25 · 紧急未读白色波浪

本机 macOS 只读查看正式 Monitor 的 Regular 状态，确认有同档上行紧急未读，当时无同档持仓回撤紧急未读。浏览器使用正式服务的样式和共用行模板，在独立预览中对照 Focus 和 Holdings 两种白色波浪，确认边缘遮罩峰值从 0.48 提升到 0.85，渐隐仍为 6px，周期仍为 2.8s。本轮验证限于样式，`git diff --check` 通过。

## 2026-11-25 · Holdings 单一标记与保护 Stop

本机 macOS 正式 Monitor 在美东 11 月 24 日约 12:21 读取到已认证的 Schwab 账户和真实 Regular 行情。默认宽度下，Holdings 与 Focus 两个铃铛中心的横坐标差为 0px。真实 Entry 与保护 Stop 各占一行，Stop 预估盈亏与母单计划价和子单股数一致。真实 Buy 到独立 Stop 的树线从 Buy 分叉点转为虚线，两个活动 Stop 都使用实心圆。浏览器确认可撤母单和独立 Stop 的 `×` 位于 Regular 的 P/L Day 列，子 Stop 隐藏自己的 `×`。

TypeScript 构建、38 项前端定向用例和 `git diff --check` 通过。正式账户观察到单个 `Entry` 或 `NEW` 标记，`Add`、子单去重以及缺买入价时留空由离线用例覆盖。扩展时段位置和自动提醒声音未做实盘验收。全程仅展开和收起本地明细，未向券商提交、修改或撤销订单。

## 2026-11-25 · Holdings Entry 行情和展开明细

本机 macOS 正式 Monitor 在美东 11 月 24 日 Regular 约 11:14 读取到 3 条真实 Entry，改动前均无盘中状态。按原参数重启后，Longbridge 恢复连接并提供 27 条盘中状态。Schwab 返回 `auth_required`，真实 Entry、订单树及自动提醒待账户重新授权后核对。

TypeScript 构建、23 项前端定向用例、17 项后端定向用例和 `git diff --check` 通过。用例覆盖三类行共用指标规则、Entry 未读导航、买入挂单转为持仓、ADR 触发与降级清除未读。后端用临时库验证通知，不播放声音。整个验证未向券商提交、修改或撤销订单。

## 2026-11-24 · 交易标尺整股档位

本机 macOS 使用美东 10:33 的正式 Monitor ADMA 行情和 Schwab 报价。Buy Market 与 Buy Stop 用原生滑块键盘操作核对左端 1 股、金额预览、精确右端及相同滑轨宽度。验证后退出策略。实际账户当时无持仓，卖出比例和真实 Stop 数量使用离线用例验证。

TypeScript 构建、23 项交易前端定向用例和 `git diff --check` 通过。离线覆盖等距档位、单股和无可选股数、拖动期间报价更新及买卖和 Stop 的请求数量。本轮未向券商提交、修改或撤销订单。

## 2026-11-24 · 成交额图例透明背景

本机 macOS 在美东 10:16 使用正式 Monitor 行情检查 Daily 与 Intraday，两个图例的计算样式均为完全透明。验证覆盖 Monitor 双图，`git diff --check` 通过。

## 2026-11-24 · 成交额图例右侧留白与超均值强调

本机 macOS 使用美东 10:13 的正式 Monitor 行情。Daily 与 Intraday 实测两列间距 8px，图例离右轴 2px，右内距 2px。IBTA 的盘中 293% 显示为 EMA10 蓝色粗体，低于 100% 的显示值用黑色常规字。TypeScript 构建和 6 项图表用例通过，用例覆盖显示为 100% 的边界及离开十字线后的样式复位。正式页面验证范围为 Monitor 双图。

## 2026-11-24 · MDV20 单位颜色与成交额列对齐

本机 macOS 正式 Monitor 页面使用美东 10:06 的真实行情。浏览器确认 Daily 的 MDV20 单位与标题同为 `#727a85`，Daily 与 Intraday 的成交额图例均为名称右对齐、数值左对齐，两列间距 4px。范围为 Monitor 双图的样式核对，`git diff --check` 通过。

## 2026-11-24 · Daily MDV20 与成交额图例

本机 macOS 正式 Monitor 页面使用美东 09:59 的真实 Longbridge 行情。浏览器核对 Daily MDV20 的数字 15px、单位 13px 和 2px 间距。Daily 与 Intraday 图例在各自成交额 pane 右上角按两行显示，名称靠左，数值靠右。TypeScript 构建、21 项图表与 Scan 定向用例和 `git diff --check` 通过。浏览器验证覆盖 Monitor 双图。

## 2026-11-24 · 名单 Tag、财报与金额格式

本机 macOS 使用正式服务、2026-11-23 Massive 截面、Longbridge 实时行情与本地 Nasdaq 财报缓存。按原参数重启后，Longbridge 恢复 CONNECTED，正式名单 API 不再返回人工 Tag 字段。检查 41 份当前及历史 workspace，未发现旧字段。使用真实截面的临时副本验证旧注记清理、重新计算与落盘。

- 美东 09:23 至 09:31 在 Scan 与 Monitor 检查了盘前和 Regular。盘前 Ext 到首个 Tag 图标为 16px。开盘后两模式都显示盘中状态列，首个图标仍逐行对齐。Monitor 的 680px 面板可见 Tag。Scan Focus 同宽需要横向滚动，拉宽后可见完整列。实际样本每行最多三个图标。
- 真实财报样本验证整句灰色常规字和亮红粗体。检查 Scan 与 Daily 的整数 MDV20，以及 Daily、Intraday 的一位小数 Dollar Vol，并在浏览器确认成交额坐标轴和 tooltip 省略美元符号。30 天边界、当天文案和轴格式另有定向用例覆盖。
- TypeScript 构建、42 项前端定向用例、17 项后端定向用例和 `git diff --check` 通过。真实持仓行及订单写入未做本轮实测。

## 2026-11-24：方向键选股与鼠标悬停

本机 macOS 正式页面验证 Monitor 和 Scan。鼠标停在原行时按方向键，原行仍匹配浏览器 hover，但灰底与仅悬停时显示的操作消失。用鼠标点回原行的 Tags 控件后灰底恢复，选中仍在键盘切到的行。验证后恢复 Monitor。Holdings 当时为空，本轮未实测持仓行。TypeScript 构建、8 项名单交互用例和 git diff --check 通过。

## 2026-11-24：暂停自动报警图标

本机 macOS 完成 TypeScript 构建、最新未读定向用例及 git diff --check。Focus 和 Holdings 继续使用同一个铃铛 SVG，只有暂停状态显示斜杠。本次未在正式页面切换暂停状态。

斜杠留缝以正式 Monitor 中已暂停的 REPL.US 做浏览器只读验证。暂停铃铛应用遮罩，普通铃铛保持完整，原暂停设定保留。TypeScript 构建和 git diff --check 通过。

## 2026-11-24：名单焦点与盘前暂停图标

- 美东约 04:52 的正式服务仍在运行旧后端，Alert 接口不含暂停字段，库中没有暂停表。按原工作目录与参数平稳重启后，确认 Monitor 运行、Longbridge CONNECTED，Alert 接口返回暂停字段。
- 盘前在正式页面用上下键切换真实名单，Scan 与 Monitor 均确认焦点在整行，ticker 文字无额外 outline。按 M 暂停 PRG.US，切到另一行时红色禁止符号仍可见，点图标恢复。浏览器计算样式确认未暂停的普通行默认隐藏铃铛，激活行显示铃铛，暂停行只显示禁止图案。验证后恢复 Monitor 与 PRG 的原暂停状态。
- TypeScript 构建、15 项前端相关用例和 git diff --check 通过。本轮实测覆盖盘前状态切换，未覆盖 Regular 自动触发或声音播放。

## 2026-11-24：Focus Release 与自动报警

环境为本机 macOS、Python 3.13、TypeScript 和 Node。美东凌晨现有 8765 服务未响应。复用现有 Longbridge 与 Alert SQLite 的只读输入验证，写入只落临时库。

- 使用 11 月 23 日 ALGT.US 的真实 Regular 5m K 线前 57 根和此前 20 根完成日 K，在临时 Alert Engine 核对实际价格及当日可见高低。0.677× 进入关注，1.017× 升至紧急，回落到 0.965× 清除紧急未读并保留关注状态，之后重新进入紧急档可触发。当天暂停时真实样本价格跨过手动线，手动线正常触发且未读保留。暂停经重启保留，美东午夜重置。这项检查使用真实缓存，采样粒度为 5m。
- 57 项后端定向用例通过，覆盖来源准确性、未读撤回、暂停与手动提醒隔离、HTTP/WS 及真实名单分类。原 Alert SQLite 的只读副本确认可增补来源及暂停表，验证时原库没有手动线记录。
- 在 11 月 23 日真实名单和截面副本上调用共用 Release，Scan、Monitor 均将 ALGT.US 重新归入 Discover。Monitor 无截面时可先移出 Focus。三次都没有进入 Hidden，离开联合监控范围后的价格线正常清理。
- 15 项前端定向用例、TypeScript 构建及 git diff --check 通过。键盘用例覆盖 Scan/Monitor Focus 的 Delete/Backspace、名单焦点、Discover Hide 和同一 Release 路由。未实测浏览器按键、颜色对比、实时行情触发或实际播放声音。
- 交易后端、交易票据及订单接口路径不在改动范围。测试期间未向券商提交、修改或取消订单。

## 2026-11-18：单一 Schwab 账户与新版 Monitor

环境：本机macOS、Python3.13.1、TypeScript5.9.3、正式127.0.0.1:8765。先归档并移除旧账户和独占持仓UI，再统一为Scan/Monitor、MarketService/SchwabService；账户快照使用/v1/schwab、schwab/trading_enabled，报价消息使用schwab_quote。金融操作路径和订单协议保留。

- 第一阶段43项后端与35项前端定向用例通过；最终333项后端相关用例及68项前端用例通过，新增的旧模式拒绝、旧接口移除及Mock/有界环境禁用真实账户断言通过。替身修正仅更新已有Longbridge账号/关闭/candle回调契约，未修改SDK实现。TypeScript build、当前项目文档链接和git diff --check通过。
- 原Schwab网关文件逐字节未变，SchwabService类与归档原类的AST除类名外一致，FIFO历史文件逐字节一致。测试中的金融协议全部使用假凭证、MockTransport和临时库，没有真实金融写入。
- 旧进程停止后移走本机旧账户缓存和凭证分组；以默认命令重启，进入Monitor。真实账户0持仓、165条原生订单，Schwab REST/Streaming均connected，Longbridge报价CONNECTED，Massive Ready。Monitor选AMPL.US，WebSocket的view和schwab_quote保持正确请求身份；Scan切换及2026-11-16日图590根bar成功，最终恢复Monitor。
- 静态页面仅有Scan/Monitor两个入口；只读GET确认旧账户接口和旧持仓JS返回404。当前空仓，非空持仓/止损交互由离线用例覆盖；未下单、改单、撤单，未截图或做长时间验收。归档不参与正式导入、构建或默认测试，源码、生成文件、文档、包元数据及缓存检查不保留旧账户路径。

## 2026-11-18：Massive 日线接受 DELAYED 状态

环境：本机macOS、Python3.13.1、正式127.0.0.1:8765服务。生产代码仅调整Grouped Daily状态判断，接受OK/DELAYED；未复权、数量、交易日期及数值校验保持不变。25项Massive定向用例通过，覆盖两种状态的构建、重读就绪及原始文件不改写。

- 重启加载修改后，正常准备流程保存2026-11-16真实日线12646条，原始status仍为DELAYED、adjusted=false，本地读取全量校验通过。Daily/splits/bars/features均Ready，无阶段错误。
- 恢复原Scan显示，并通过正常Refresh打开2026-11-16。GET确认workspace_error为空、报价CONNECTED；ACHC.US真实日图返回590根bar。构建期间曾出现SQLite读取锁定，完成后图表接口恢复成功；没有改动读写架构。
- git diff --check通过；未修改TypeScript或交易模块，未执行交易写入、截图或全量测试。实际验证范围为本次目标日的一次正常准备及一只当前名单股票图表，成功后结束。

## 2026-11-18：Schwab 真实持仓路径清理

环境：本机macOS、Python3.13.1、TypeScript5.9.3、正式127.0.0.1:8765 Trade服务。删除临时持仓展示路径及其启动参数、接口字段、前端标识和专属交易禁用判断；清理专属用例、剩余成本辅助字段、重复名单入口、过期文档及测试缓存。Transactions、FIFO、Days、Sold%、NEW、历史链与原交易网关保留。

- TypeScript build、28项前端定向用例及40项后端账户/历史/策略用例通过；其中一个本机HTTP用例初次因沙箱禁止监听临时端口失败，允许本机端口后单独重跑通过。所有交易协议用例使用假凭证和MockTransport，不连接真实券商。
- 正式服务按正常Trade命令重启为PID65838；只读GET确认真实持仓0行、原生订单165条、历史读取成功，认证有效，REST/Streaming均connected，账户与订单均已初始化。接口不再返回已删除字段。未向真实券商下单、改单或撤单；当前空仓，没有对非空持仓做现场验收。
- 源码、构建JS/HTML、测试、维护文档、AGENTS及本机测试缓存的相关标识搜索无残余；git diff --check通过，data_service/schwab_backend.py无修改。图表与订单草稿的正常预估功能保留。

## 2026-11-18：历史日期对齐 P/L Day

环境：本机macOS、现有TypeScript项目，仅调整历史日期的单元格位置，移除原左侧padding，使用P/L Day列的右对齐；Regular隐藏Ext后仍保持同列。TypeScript build和git diff --check通过。未改数据或后端，未做截图、浏览器视觉验证或交易操作。

## 2026-11-18：Schwab 历史链字段对齐

环境：本机macOS、现有TypeScript项目，仅修改Schwab持仓的DOM列序、CSS和对应文档。树干移至symbol首字母中心；Sold百分比与历史数量共用Symbol后的列，历史日期移至价格右侧。核对表头、主行、明细与Total的列序，以及Regular/扩展时段的可见列对应。TypeScript build、8项原生数据/共用持仓布局用例、git diff --check通过。未改后端或历史计算；未进行截图、浏览器视觉验证、真实交易写入或全量测试，实际视觉由本人确认。

## 2026-11-18：Schwab 历史成交树形展示

环境：本机macOS、现有TypeScript项目，仅调整Schwab明细DOM和CSS。Buy/Sold保留平级与原缩进，移除背景、加入树线和空心/实心圆点；类型与较小灰色日期独立排列，数字列保持原位置。TypeScript build、Schwab原生数据及共用持仓布局定向用例、git diff --check通过。未改后端或FIFO；未进行截图、真实交易写入或全量测试，实际视觉由本人确认。

## 2026-11-17：Trade 策略按钮

环境：本机 macOS，仅修改 CSS 及对应 UI 规范。未选策略使用浅蓝/浅红背景和白字，Send 与策略按钮共用 11px/600 字体及 30px 高度/行高，首尾标签通过内边距向内部直线侧校正。git diff --check 通过，实际观感由本人查看。

## 2026-11-17：Schwab 卖出策略与 Stop 数量/延迟

环境：本机 macOS、Python 3.13.1、TypeScript 5.9.3，正式服务 127.0.0.1:8765（Trade，现有 workspace）。行情只读检查在当日美东盘前完成，使用当前 Longbridge 真数据及真实交易日历，不生成 Mock candle；未向真实券商提交、修改或撤销订单。

- TRAX/DFIN/AMPL 分别读取 157/1000/1000 根真实 Daily；trade_reference 的 EMA10/20 与图表最新序列逐值相同，ATR20 与现有 Wilder 算法对同一前日完成窗口的计算一致。ATR20 分别约 3.231490 / 2.339628 / 0.818930。盘前 high/low 为空，没有借用前一日高低价；普通日激活为 15:30 ET，2026-11-27 半日市为 12:30 ET。
- UI 实际浏览核对独立买入/卖出胶囊、固定数量/报价/Send 布局及仅 10/20 的 EMA 选项，默认选 TRAX 较高的 EMA10。当前真实账户无持仓，持仓 Stop 拖动和数量更新由离线交互用例覆盖；未按 Send 或撤单按钮。
- TypeScript build 通过；交易与原生字段 UI 定向用例 26 项通过。网关/接入/策略定向用例共 173 项通过；金融协议测试使用假凭证和 MockTransport，覆盖市价卖出按占用条件撤单、确认 CANCELED 后卖出、零/一/多 Stop、全仓 ATR、EMA DAY/releaseTime、明确拒绝才撤旧新建、未知不继续、延迟单数量编辑保留有效期、手动目标和严格数量参数。网关原认证/REST/Streaming/Runtime、Buy Market/Buy Stop 和原子 Sell/Cancel/Submit 的 AST 与本轮修改前一致。
- 未覆盖：当日 Regular High 实时变化、真实券商 Stop 数量替换、延迟单的接受/激活/触发/到期及真实撤单后卖出。本人需小仓验证 EMA 旧 Stop 替换（含不能替换时的撤旧新建）、激活时已低于 Stop 的行为、DAY 当天到期、普通 Stop 数量修改、全仓 ATR 与受 Stop 占用的 Market Sell。实盘结果反馈前不把这些协议假设记作已经验证。

## 2026-10-30：In 14 Days 财报排除

环境：本机macOS、Python3.13.1、TypeScript5.9.3；使用正式2026-10-29 Massive截面、当前Tag/人工名单及Nasdaq真实财报SQLite/原始响应。定向测试只写临时名单/财报库，不构造Mock行情或财报，不调用供应商接口；没有全量或全链路测试。

- 新增纯日期算子days_to_earnings及36字段目录中的Earnings条件；空日期返回None/JSON null，按当前ET自然日计算。日期原值继续使用独立财报库，无新增表/列、999替代值或历史截面写入。图表和名单共用next_earnings读取，未发布且不早于当前日期的最近日程才为下一次事件。
- AdditionalInfo在缓存成功加载、单日财报提交/内存更新成功后通知Workbench；Workbench原有循环检测ET日期变化，统一通过list_snapshot补入候选与当前名单成员特征并重分类。保留成员没有当日bar时只补symbol、非候选身份及日期特征，不编造行情。继承Hidden/人工保留与Focus淘汰仍用原规则，不重排候选、不重建bar特征，也不执行Refresh的人工清理。
- 5项定向用例通过，最终1.07秒：真实财报日的0/14/15天边界与空值、实际缓存加载后的优先级/多Tag重叠及缺失不排除、真实原始单日响应提交后自动分类/重新加载、原循环跨ET日从15天进入14天且不获取数据、当前保存Tag条件保真。原始snapshot内容、排名和源scan.json保持不变；机器Excluded仍不保存成员身份。日期边界使用受控时钟，不将其记录为真实跨日运行证据。
- npm run build --prefix ui、修改Python语法检查与git diff --check通过。同步维护现有前端用例中的字段数量与section顺序，但没有扩大前端测试；未做浏览器、全部行情周期、真实跨日长跑、交易或Alert验证。
- 正式服务按原Trade参数重启为PID48683，并经现有preferences保存接口新增In 14 Days（role=earnings，min=0、max=14）；原有七个Tag、选择偏好和模式保留。最高机器优先级为earnings → broken → extended → under50，使用现有label图形默认外观，不新增图标系统。实际GET核对8个Tag、36项条件、名单中的可空特征字段，workspace_error为空、Quote CONNECTED、Massive Ready；正式原始Scan截面逐字核对未变。没有发送交易请求或重置人工名单。
- 当前产品/数据/开发/UI文档及根、数据、Additional Info、UI的AGENTS同步；CLI继续只处理行情截面，财报分类由正式Workbench加载成功缓存后应用。

## 2026-10-30：Tag 条件保存与凭证读取简化

环境：本机macOS、现有Python虚拟环境、正式2026-10-29 Scan截面、保存的Tag/人工名单与本机凭证。只验证本轮清理涉及的读取、保存条件保真及名单分类/发布，不构造Mock、不运行全量或全链路测试。

- 核对上次提交没有新增Market专用拒绝函数，原通用Tag校验会因目录删字段而拒绝。现删除整段重复的条件字段、规则结构、数值类型/有限值/上下界及选项枚举校验和FIELDS映射；条件由前端唯一目录生成，后端原样保存。既有Tag数量、命名、用途、外观和当前选择约束保留。
- 删除统一凭证读取中新增的分组类型、字段字符串类型及非空检查，直接读取约定JSON字段。三家真实凭证均可按原值读取；未输出凭证值。Scan配置正常加载，未改候选规则、行情数据校验或交易约束。
- 删除注入未知/已移除字段并断言拒绝的测试。使用现有真实偏好、截面与人工名单的三项定向用例通过（0.70秒），覆盖条件值保留、规则重分类与实际名单发布/特征范围；Python语法与git diff --check通过。没有修改TypeScript，不重复前端构建。
- 正式后台重启为PID46685，恢复原Trade模式及2026-10-29日期；服务running、Quote CONNECTED、Massive Ready、持仓后台运行，workspace_error为空，偏好文件内容未变。未提交Tag修改、Alert或交易操作。

## 2026-10-30：Reset 按钮隔离与 Trade 点击遮挡修复

环境：正式Trade页、已有真实行情、隔离Chrome与Lightweight Charts 5.2.0；仅前端修改和构建，未重启后端、创建Alert或发送交易写请求。

- 复现Daily Reset调用onSelect，进而通过交易日联动移动Intraday视口；同时命中测试发现Intraday按钮中心实际落在trade-ticket空白层。移除Reset的candle选中调用，并只提高Trade Intraday按钮点击层级，不改控件位置或票据布局。
- 真实浏览器把双图移到历史并设置不同间距：点击Daily后Intraday的逻辑范围、间距和滚动位置完全不变；点击Intraday后Daily完全不变。两图各自回到5px及最新位置。R仍同时重置两图，Trade按钮中心命中intraday-latest，浏览器无脚本错误。
- 前端构建、既有Chart定向6项及git diff --check通过。Chart唯一规范与开发职责补清Reset不触发选日联动；未扩展其他功能或全量测试。

## 2026-10-30：成交额显示、等宽图表组与统一 Reset

环境：本机 macOS、Python 3.13、TypeScript 5.9.3、Lightweight Charts 5.2.0、隔离 Chrome，正式 127.0.0.1:8765。Massive 使用现有已完成日2026-10-28，Longbridge 使用已有正式缓存；没有新增模拟行情。为更新计算短暂停止服务，本地CLI重算最新Scan，随后恢复原先的Trade模式及正常后台；没有提交交易、改动止损或创建Alert。

- 正式页面真实样本的Daily/Intraday柱值分别等于其turnover；读数为Dollar Vol $2.52M与$367.67K，tooltip保留股数，5D Avg按金额计算。公开图表API核对金额柱，没有引用close估算。
- Trade双图宽度均为733.03px，拖动图表组/List分隔条后均为693.03px；Monitor仍等宽，Scan只显示单图，旧双图中间把手和键盘焦点已删除。未改变卡片、头部或交易票据样式。
- R 同时重置两图，F 预览期间重置后，松开 F 保持已重置的视图。搜索输入 R 不触发重置。普通探查使用十字指针，按钮使用点击指针。未发起真实拖价。
- 本轮不改变Intraday常规价格比例、独立纵轴缩放或平移。量能报警、等级和排序继续使用原volume；没有迁移实时金额报警。未覆盖Regular实时换桶、全部周期、实际交易操作或所有股票，历史/缓存验证不作为实时金额报警鲁棒性证据。

## 2026-10-29：Daily setup 统一线性比例尺

环境：本机 macOS、TypeScript 5.9.3、Lightweight Charts 5.2.0、隔离 Chrome；真实 `runtime/massive/daily.sqlite3`，截至 2026-10-28。临时 127.0.0.1:18766 服务使用正式 Workbench/HTTP/Scan 读取和正式 UI 模块，workspace/Alert 库为现有文件的临时副本；未启动券商、账户或行情下载后台，未读取凭证、修改正式名单或发送交易请求。没有生成模拟行情。

- `npm run build --prefix ui`、定向 `node --test ui/tests/chart.test.mjs`（6 项）及 `git diff --check` 通过。现有 Chart 事件用例同步固定范围契约和公开 API 替身；本轮新图形验证使用真实数据及真实图表库，没有新增 Mock 行情。
- JBDI、YMAT、BNC、BKYI 和 DXC 的最近五根已完成收盘中位数分别为 2.36、2.12、5.34、2.85 和 16.09。分区调整后成交量文字位置与窗格同步。
- 历史 2026-10-27 的 F 和 Reset 保持所选日期及数据截止日。输入框 F 保持文本输入，图表拖动结束后可进入预览。
- 完整需求独立维护于 Chart UI 的 Daily setup scale，相关 UI、行为、职责、快捷键入口同步；旧 Daily 独立纵轴缩放、报价撑大范围及 Go to latest 保留 zoom 的要求已替换。vendor、后端行情/指标/订阅未改。
- 验收后已移除临时验证页、关闭 18766 临时服务，并按常规命令启动正式 Scan（127.0.0.1:8765）供用户试用。只读确认 mode=scan、日期=2026-10-28、真实数据、Massive 准备未运行；正式后台恢复其正常行情/账户刷新。这次启动不作为 SDK 闭合边界或交易验收证据。
- 未覆盖真实 SDK 开收盘边界、券商交易、全部 Intraday 周期、移动端或所有股票。用户后续通过真实 Scan 连刷约 20 只股票评估视觉力度；本轮没有扩大为全量测试。

## 2026-10-29：Buy 类型文字的底部留白

本机 CSS 静态检查：仅将 Buy 内 stop/market 的文字 span 相对上移 2px，保留同一基线、按钮尺寸、标题/分界线和点击区域；不修改 padding、字号或行高。git diff --check 通过。纯样式微调，按用户要求不截图或扩大测试，最终视觉由用户查看。

## 2026-10-29：Buy/Sell 与 Send 等高

本机 CSS 静态检查：Buy/Sell 高度从 35px 改为现有 Send 的 30px；Buy 上下区域为 18/12px，Sell 行高同步 30px。保留横向 padding、字体、宽度与平移，35px 按钮所在行和其他模块位置不变。git diff --check 通过。纯 CSS 调整，按用户要求不截图、不扩大测试，未改 TypeScript 或交易逻辑。

## 2026-10-29：数量轴恢复原生拖动与交易细节

环境：本机 macOS、TypeScript 5.9.3，现有正式 8765 服务及真实 GTLB 数据，美东 10 月 28 日约 23:08–23:14。只改前端，未重启后端、修改交易网关或发送真实订单/改单/撤单。

- 删除上一轮数量轴的显式指针捕获、全局隐藏光标 CSS 和自定义拖动生命周期，恢复浏览器原生 range；普通指针始终显示，仅借原生 :active 冻结拖动中的数量步长与范围。本机浏览器在改动前能拖动，未复现用户实体触控板的失败，因此不将指针捕获认定为已证实的硬件故障原因；删除这层干预以恢复最直接的原生路径。
- `npm run build --prefix ui` 通过；Trade 与 Schwab 数据定向 UI 用例 24 项通过。原光标状态用例删除，改为验证原生 input 更新数量与预估金额、报价变化期间不改变拖动范围、释放后刷新步长仍保留数量。
- 实际浏览器连续拖动 Market 数量 364→670→150，右端选择 821、键盘左移为 820；Buy Stop 从 344 拖至 520，预估总额同步；Sell 从全部 400 拖到 200，再从右端选回 400。均未点击 Send。本轮没有实体鼠标/触控板硬件验收，不用自动化拖动冒充该覆盖。
- 实际 GTLB 取消按钮为 16×16px，SVG 为 14×14px，四边间距均为 1px，保留原交叉线粗细。截图：`/Users/cyno/.codex/visualizations/2026/10/26/01a17832-a589-7120-8e1f-ffe5c161d0de/trade-native-qty.png`。相关唯一 UI/Chart/Trade 与开发文档已同步，未运行全项目测试。

## 2026-10-26：Home / End 未读导航快捷键

- Home / End 在现有 main.ts 键盘入口归一为 Command+U/G，继续调用原 jumpUnread，没有改查找、排序、选图和已读逻辑。非编辑区域拦截单键原生滚动；Scan 的 Home 不跳 Holdings。
- `npm run build --prefix ui` 与 `git diff --check` 通过。Node VM 加载实际生成的 main.js，定向验证单键及原组合键路由、Monitor/Scan范围、阻止滚动、编辑内容／输入法和修饰键保留；脚本 `/tmp/alert-home-end-check-2026-10-26.mjs`。未运行全项目测试、重启后端或创建真实报警；未覆盖浏览器实按键盘，本轮只增加按键别名。

## 2026-10-26：Symbol 模板、未读波浪与统一声音节奏

环境：本机 macOS、Python 3.13.1、TypeScript 5.9.3；现有正式 Monitor、Longbridge 与 Holdings 数据。只验证本次模板、显示阈值和提醒契约，没有运行全项目测试。

- `npm run build --prefix ui` 通过；Alert、Intraday State 与声音模块共 51 项相关后端用例通过，21 项相关 UI 用例通过。HTTP/WS 用例首次受沙箱端口绑定限制，允许本机绑定后单独通过。覆盖最新方向／等级覆盖和恢复、旧无方向 urgent 清理而不改变价格线、播放并行及退出清理、旧播放不能恢复已读提醒、节拍去重，以及 Focus 原始量比阈值与 Holdings 原显示不变。
- 临时页面直接使用正式构建的 Watchlist、HoldingsList、Symbol 模板与 attention 模块，数据使用 Mock。浏览器检查两表 Symbol 对齐、完整 Holdings 价格区域、独立量能胶囊、整行选中、低值留白、强底色文字、同时未读、最新颜色覆盖及点击已读。修正价格区域末端留白，避免半圆裁切 ADR。截图 `/tmp/symbol-row-2026-10-26.png`；临时页面已删除，没有新增正式预览入口。
- 三种完整 WAV 经实际后台 `afplay` 播放成功；上行 4、下行 6、紧急 8 次节拍反馈，无播放错误。最终下行及紧急音色替换后仅重验这两种。播放命令与节拍成功不代表用户已完成主观听辨；音画使用同一节奏，未承诺采样级同步。
- 正式服务按原 Monitor 命令重启，Quote 为 CONNECTED、Massive 为 Ready；浏览器只读确认真实图表、Holdings、Focus 和新选中外观，检查后恢复原 CAI 选择。未创建正式 Alert、改变名单、手动 Refresh 或增加券商连接。既有 TJGC 六周期最新 closed 缺失与重启前一致；启动任务按原规则更新 Massive 缓存及 `splits.json`，未修改数据准备逻辑。
- UI 唯一入口维护 Symbol 模板和颜色名称；Alert、Holdings、Intraday State、behavior/development、README 与各 AGENTS 同步。删除旧虚线／闪烁样式与重复价格区域实现，声音不再循环播放旧短文件，未读不叠加或保存历史。`git diff --check` 通过。

未覆盖：真实 Regular 市场事件触发、多 symbol 实时音画同步及最终音色主观确认。正式页面检查发生在 Regular 之外，动态外观以实际组件的 Mock 状态验证，不作为真实市场触发证据。

## 2026-10-23：Alert Regular 未读生命周期与键盘导航

环境：本机macOS、Python3.13.1、TypeScript/Node。当前09:06 ET检查时8765服务未运行，本轮不启动正式后台或触发任何行情/账户下载；只覆盖本次清理、已读和未读导航。

- 后端定向`tests/test_alerts.py -k 'unread or read_only or scope_removal or reaches_or_crosses or old_card'`15项通过；HTTP/WS定向`-k 'alert_http_origin'`1项通过。覆盖正常/提前收盘准确失效、同Regular重启保留、跨夜/周末/下一Regular清理、scope尚未就绪也清理、state首次输出前清理、灰线/Active线逐字段与期限不变、不补播。HTTP用例首次因沙箱禁止临时端口失败，允许本机临时绑定后通过，未修改用例绕过权限。
- 前端`ui/tests/list-interactions.test.mjs ui/tests/scan.test.mjs`22项通过；新增覆盖完整Focus共用分组顺序、Pinned/In Play/原分组、折叠目标、Tag隐藏但不改筛选、后台更新保留隐藏选图、持仓按当前主行排序与同symbol多批次只跳一次、全部读完无操作。`npm run build --prefix ui`与`git diff --check`通过。
- 实际生成的main.js以Node VM加载，图表/DOM/网络使用轻量替身，直接验证连续选图尚无响应也立即read、持仓及切周期同入口、零bar图表更新仍read、G/U不依赖当前选择来源、输入/修饰键保留及Scan不处理U。证据`/tmp/alert-main-check-2026-10-23.mjs`；这是主界面接线检查，不是浏览器视觉或实际按键验收。
- 09:06 ET只读备份当前真实`runtime/alerts/alerts.sqlite3`到临时目录后运行实际AlertEngine：原16条价格线逐字段不变，3条已过所属Regular的未读变为0；无scope准备依赖、无新表、无播放。正式库未写入，副本已删除，结果`/tmp/alert-session-audit-2026-10-23.json`。
- README、Alert、List交互、Holdings/UI、behavior/development及模块AGENTS同步；没有新增viewed/已读等待状态、遍历游标、期限字段或服务依赖。未跑全项目测试，未覆盖本轮浏览器实按G/U、真实市场收盘瞬间推送或物理睡眠唤醒，也未重测未修改的声音/图表拖动。

## 2026-10-23：List 单只操作与 Refresh 统一清理

环境：macOS、Python 3.13.1、TypeScript 5.9.3；本机已有真实 Massive 截面/名单与 SQLite、现有 8765 服务。仅本次相关验证，不运行全项目测试。

- TypeScript build 及 git diff --check 通过。6 个定向 UI 用例通过：Scan 删除/左右入选、两模式组内移动与 Command 置顶的按键分流、机器释放禁止、重复置顶不跳、保存成功/失败选择、末尾不循环、跨 section 展开与搜索仍选中目标。
- 17 个相关后端用例通过。真实截面测试仅编辑临时 workspace 副本：同日 Refresh 与新日首次分类的 statuses/orders 一致，清除 Pin/人工 Tag/section/Discover/排序，Focus 恢复自动淘汰，Hidden 不延期；同日 carried 不伪装成新日。重复 Refresh 幂等，Ready 数据不重新 build，准备失败保留人工名单。覆盖单只入选重新匹配、Hidden 释放与机器排除禁止释放。
- 正式服务页面仅做显示/导航检查：Monitor Page Down 到下一组首只，在末组不循环；Scan 不再显示勾选框/Move to，显示单只 Add to Focus，Page Up 展开折叠 Bounce-20 并选中 PDSB。检查后恢复 Monitor，未提交正式名单移动、置顶、删除或 Refresh，也未更改真实 Alert。
- 原 Monitor 服务按原配置重启加载后端改动，确认 Quote CONNECTED、27 个完整行情 symbol、Massive Ready；不新增测试券商连接或扩大订阅范围。重启前已存在的 TJGC 历史缺失不属于本次改动，不以启动时 errors 为空宣称解决该问题。
- 未覆盖：真实账户上的名单修改/Alert 删除、所有键盘硬件、全天运行及其他模块全流程。真实数据副本验证不冒充正式名单实操；样式仅做当前页面检查。


本文件只记录各次验证事实，不定义 UI 要求；当前规范统一见 [ui.md](ui.md)。

## 2026-10-23：三名单最新报价与 Overnight

环境：本机macOS、Python3.13.1、Longbridge SDK5.0.0、TypeScript5.9.3；真实美东10月23日00点后夜盘。重启原正式Monitor服务加载Overnight配置，复用一条行情context；未创建另一条券商连接、测试报警或模拟行情。验证结束恢复Monitor模式。

- 正式服务收到Overnight推送，推送计数由初始98增长至121；随后30秒Monitor/Scan有界WS观察又增长5。当前有效范围按真实名单与持仓去重为27只完整行情、73只Quote-only；服务CONNECTED，切模式前后started_at一致，日志无连接重建。
- Monitor的MRNA.US共74份view，夜盘价200.70→200.21→200.20；Scan额外成员ASST.US共71份view，夜盘价29.44→29.43。所有latest均等于同份响应中各时段报价的最大timestamp项；两轮观察中candle active和indicator_preview保持不变，Scan没有active candle。
- 真实PAYS.US没有Overnight报价，latest保留Post15.00；原始快照的JBDI.US latest为Overnight2.30。将这两份真实响应送入实际Panel.setQuotePrice，分别得到蓝色#2962ff与黑色#000000，价格正确，candle/volume序列不变。此检查复用既有UI测试的绘图库替身，只验证应用公开API调用，不冒充浏览器像素验收。
- 97项相关后端回归通过，覆盖最新值/缺值/历史Scan、常驻批量订阅、完整与Quote-only范围、前收盘基准、图表、持仓、模拟器、Alert及Intraday State。TypeScript构建与20项相关UI用例通过，覆盖来源颜色、价格轴替换/清理、自动缩放和原生candle标签。未新增Mock数据源、恢复机制或历史下载入口。
- 当前需求统一维护在Longbridge及Chart UI，README、behavior/development、UI总入口、List说明及AGENTS同步契约；移除被替代的时钟/日期报价过滤、前端二次选价、旧SDK字段别名、时段文字及相关旧规则验证段落。报价只在内存；Quote、Trade、candle共用原连接与恢复流程。
- 正式服务重启按既有流程完成下一日Massive准备，更新运行缓存及splits.json；未修改Massive逻辑。

未覆盖：真实Regular/Pre/Post逐跳推送、断网/休眠、周末连续运行及浏览器实际视觉验收。本轮夜盘真实推送与静态快照样本不替代这些场景。

## 2026-10-23：后端目录与模块命名整理

环境：本机macOS、Python3.13.1、Longbridge SDK5.0.0；北京时间10月23日，对应美东10月22日Regular。仅调整代码归属、导入和类名，正式运行目录、SQLite路径、请求额度与调度规则保持原状。

- Longbridge收拢为client/realtime/history三个模块；历史读取检查合入history。Massive准备流程归入massive包，证券目录归入additional_info并保持独立CLI。共用Bar、持久化、序列化和OHLC诊断集中于storage，图表缓存与Monitor编排分别使用chart_cache、monitor。未保留旧模块转发，后端Python文件总数42→42。
- 对照改名前HEAD的174个原有函数/类，归一化四个类名和导入后，语法树函数体全部相同。42个内部模块的82条顶层导入依赖无环，41个后端子模块在新解释器中全部导入成功；Scan单独导入不加载Longbridge SDK。保留既有函数内延迟导入，未为目录调整改写业务依赖。
- 正式CLI、live_check、证券目录获取、附加信息获取、Massive获取、Scan Mock生成器及模拟器共7个help入口通过。新路径成功读取现有真实证券目录13,289只；没有触发目录或历史重新下载。
- 现有311项后端用例中308项通过、3项失败，另11个subtest通过。3项均为Scan旧断言：要求继承机器Excluded身份或将机器Excluded保存到workspace。将改名前HEAD的代码与原用例提取到临时目录，三项出现完全相同失败；本轮保留现有产品规则，仅更新导入与符号，不修改这些断言来制造通过。未新增Mock数据源或测试框架。
- 原服务停止后以原Monitor模式恢复，真实范围仍为28个symbol。短时HTTP核对Quote为CONNECTED，推送计数3秒内1,127→1,151；AMC Daily/15m均含实时active及历史，持仓任务运行，Massive为Ready，附加信息缓存无错误并正常返回。既有TJGC六周期官方最新closed缺失继续独立重试，未因迁移增加其他错误。
- README、开发职责、数据入口及AGENTS同步新结构；脚本、模拟器、测试中的直接导入和字符串patch/sys.modules路径已更新。未改TypeScript，不重复前端构建。

未覆盖：浏览器视觉与声音听辨、真实断网/休眠、拆股日及首次无缓存的全量下载。本轮是目录与依赖迁移，没有再次进行行情算法或启动性能对照。

## 2026-10-23：Longbridge 同日缓存复用与启动分级

环境：本机macOS、Python3.13.1、Longbridge SDK5.0.0、TypeScript5.9.3；北京时间10月23日零点后，对应美东10月22日Regular。停止原服务后，直接使用正式SQLite、当前Focus/Holdings与真实接口做两次35秒/55秒有界启动，分别始于12:42:03、12:43:13 ET；随后恢复普通Monitor服务。测量钩子仅在临时脚本内记录耗时和请求，不进入正式代码，没有额外并行行情context、Mock数据源或测试报警。

- 两轮完整行情均为28个symbol。初始25个Focus共150个周期中，144个同日成功批次直接恢复；Holdings补入的有效缓存也逐周期复用。第一轮仅JBDI缺一根5m，执行一次count2；第二轮同一5m窗口内，有效symbol没有历史查询。两轮均只有TJGC六周期因官方最新closed缺失各尝试4次，返回码2明确表示该缺失，没有以SDK值冒充历史成功。
- 从进入启动脚本计时，两轮全部Quote在4.8–5.4秒可用；25个具备有效状态输入的symbol同时得到ADR，无需等待SDK Daily。第一轮CumVol首次6.1秒、24个可用样本最晚28.0秒，LocalVol为6.4–20.3秒；第二轮25个可用状态的CumVol为5.8–20.5秒、LocalVol为7.0–20.1秒。暂缺某根或历史区间的symbol独立等待，未填零或阻塞其他股票。两轮28只的5m/15m SDK均在约20秒内完成初始化。
- 正式服务恢复后跨过12:45闭合点：只读SQLite确认JBDI/AMC/TEAM的5m、15m批次在12:45:02至12:45:13提交，30m/1h仍为12:30批次，Daily/2h沿用此前有效批次；未重复全量。随后health为CONNECTED、Quote推送计数继续增长、Holdings任务运行；当前盘中状态范围25只，其中24只ADR/CumVol/LocalVol均可用，TJGC三项缺失与官方历史错误一致。
- 161项后端定向回归通过；最后补强零点/周末与EMA首值用例后相关61项再次通过。覆盖同日逐周期恢复、缺一/多闭合边界、1h开盘对齐、SDK不能推进权威水位、连续运行跨零点及周末、9:25不重复刷新、恢复期间在途成功复用、Quote OHL同日保留/跨日清除、ADR不等Daily、价格与量比分开就绪、首个价格/EMA静默及既有Chart/Alert/Scan/Holdings消费契约。TypeScript构建与6项状态UI用例通过。
- 清除盘前刷新标记及其调度，恢复不再无条件重拉六份历史窗口；未增加数据库表、额外水位或操作系统解锁监听。文档以Longbridge与Intraday State唯一规范为准，并同步职责、行为、UI及AGENTS入口。

未覆盖：真实美东零点、系统断网/休眠/解锁、真实拆股日、首次无缓存的全名单启动，以及浏览器视觉与声音听辨。零点、周末、恢复和EMA首值由既有真实SQLite/交易日历定向用例覆盖，不作为上述真实事件的实测证据。量比仍需官方SDK逐symbol/周期初始化，不能承诺整个列表秒级齐备。

## 2026-10-22：Longbridge 当天 SDK 序列与官方历史统一读取

环境：本机macOS、Python3.13.1、Longbridge SDK5.0.0；真实接口范围为当前Focus内AMC/MRNA及正式服务现有Focus/Holdings。先停止旧服务，使用两只股票的临时SQLite做有界初始化/恢复验证，再恢复正式Monitor；全程没有第二条并行券商连接，不创建测试报警，不注入断网或进行录屏。

- 两symbol六周期初始化5.142秒，12个官方历史窗口各1000根，12个SDK周期注册。随后主动执行一次既有recover：原context与Quote callback代次不变，Quote推送计数3→5，无Quote/Trade退订或重订；六周期各重新取得SDK起点及官方历史，全部成功。含3秒后续观察的总用时12.988秒。
- 正式服务09:25盘前全量刷新：MRNA Daily09:25:06、15m09:25:12、30m09:25:18、1h09:25:24、2h09:25:31完成；09:30开盘没有重启这些任务。09:30:07只读chart已同时包含Regular Quote、SDK Daily及5m，Daily volume465,301、5m volume18,470，各自保留官方口径。
- 09:35:02官方5m增量以count2成功提交，缓存从1000自然增加到1001根，其他周期仍为09:25成功窗口，未在每5m重拉未闭合的大周期。
- 153项定向回归通过：统一读取及权威覆盖、迟到SDK不能改回权威值、换桶无需等待REST、超过1000根、新日/开盘/恢复、限流与优先级、同秒历史修正后的量比/ADR失效、既有Manual Alert、SDK/Scan订阅范围、模拟器及持仓/Scan消费契约。只更新既有SDK测试替身的契约与旧周期数量，没有新建Mock数据源。未改TypeScript。
- 最终版09:36:31启动，仍有120个历史任务pending时，Quote已CONNECTED且push_count为68；约09:37:48变为815，仅TJGC的六周期缺目标继续独立报错。MRNA的SDK Daily/分钟数据与列表状态在各自可用后持续显示。
- 只读WS观察MRNA至09:40:15：09:35–09:40桶结束后0.142秒，closed序列已包含SDK根，volume338,866；2.822秒后同根被官方volume339,131覆盖，差265（约0.078%），OHLC均为233.95/237.29/233.035/236.66。557次开放volume数值变化；首次数据出现后Daily active消失、末根时间倒退、盘中状态消失均为0。旧一次观察因页面切Scan而中断，没有将其计作完整边界证据。
- 重写Longbridge唯一说明，清除旧等待/清空/重建逻辑说明，同步README、behavior/development、Chart/UI、Intraday State及三处AGENTS。204个相关本地链接与git diff --check通过。正式Monitor服务已恢复；重启时既有Massive任务正常更新了运行缓存和splits.json，未改Massive处理逻辑。
- 最后health核对：Monitor、Quote CONNECTED、push_count2,911、Holdings后台运行。TJGC六周期与PSIG当根5m的官方最新目标缺失，按既有有界回补独立报错/重试，保留可用SDK及旧历史，不填造权威根。

未覆盖：真实断网/系统休眠、真实拆股日、1h/2h/Daily收盘、全部symbol逐根SDK/历史对照、浏览器视觉与声音听辨。边界连续性证据来自后端WS及只读SQLite，没有录屏或故障注入；SDK暂定误差与官方历史修正的产品前置条件保持不变。

## 2026-10-21：自动排除改为当天派生结果

环境：本机macOS、Python3.13.1、TypeScript5.9.3；使用现有真实Daily SQLite、28份dated workspace、真实Scan截面及preferences。未建立Mock或另建行情连接，测试中的名单编辑只发生在真实数据的临时副本。

- 跨日只继承Focus及有效Hidden，保留Focus每日负面淘汰；淘汰的非候选退出名单。自动Excluded成员身份、section和机器Tag不再写入workspace，读取时从当天截面/规则重建。原Pin与人工Tag仍按当天保存，文件watcher比较同一持久投影；NEW保留，旧恢复标记及其字段/显示链路清除。
- 8项真实数据定向用例通过，覆盖候选范围、跨日继承、真实Focus淘汰、AVAH七个自然日Hidden到期、规则修改、机器成员Pin/人工Tag、Hidden/Release/Focus操作、保存/重读、发布与feature scope，以及搜索Discover仅当日保留。`npm run build --prefix ui`通过；未运行Mock、全项目或全链路测试。
- 停止旧进程后直接清理28份workspace，共799个旧机器身份、87个废弃字段，无备份或兼容恢复分支。仅从本地SQLite重算2026-10-19：12,638只证券、88个candidate，筛选4.731秒、完整特征2.060秒、总计6.791秒，完整feature scope为94只。当前Focus和Hidden的保存状态与清理前一致；落盘所有Excluded成员均为Hidden。
- 正式服务恢复为原先正在使用的Scan模式，PID23703。只读`/v1/scan`和health确认：2026-10-19的页面Excluded由96降至42，其中Under-50为23、Extended为10、Broken为7、Hidden为2；Discover24、Focus23（已屏蔽持仓）保持不变。所有机器成员均为当天candidate，接口无废弃字段，workspace_error为空、Quote为CONNECTED、Holdings后台任务运行。启动时Massive仍按既有规则准备下一个成熟日，本轮不等待或验收其完整网络流程。
- 同步List/Massive/UI唯一规范、behavior/development、README与三处AGENTS入口；194个本地文档链接和`git diff --check`通过。既有splits.json修改未处理。

未覆盖：浏览器实际点击/绘制、全周期行情Ready、实时报警播放与账户交易链路。真实接口核对仅用于确认本次名单契约与服务恢复，未扩展为全链路验收。

## 2026-10-20：报警边框仅作用于 symbol row

环境：本机macOS、TypeScript/Node；仅调整前端边框作用范围，未修改后台或重启服务。

- 删除名单section与Holdings标题的报警聚合调用及section成员缓存；源码和生成JS的边框调用均只剩名单row、持仓row两处，辅助函数简化为单symbol入参。
- `npm run build --prefix ui`通过；`node --test --test-name-pattern='symbol unread' ui/tests/intraday-state.test.mjs`定向1项通过，覆盖多symbol同时闪烁、点击已读清除、播放结束后静态驻留。`git diff --check`通过。
- 同步Alert、UI、Holdings及维护入口。未运行全量测试、浏览器视觉验收或真实报警播放；页面刷新后加载新前端。

## 2026-10-20：In Play 与统一未读边框

环境：本机macOS、Python3.13、TypeScript；北京时间00:46起为美东10月19日Regular。本轮仅覆盖自动聚集、价格列外观、统一报警/已读与独立声音，不跑全项目回归。

- 后端定向 `tests/test_alerts.py tests/test_alert_sound.py tests/test_intraday_state.py` 41项通过。包括原手动穿越/精度/恢复、read不改灰线及重新设置、同symbol最新未读覆盖、恢复不播放、旧events迁移移除、HTTP同源与WS未读推送、自动规则接入同一notify、并行四遍/失败/退出清理。首次HTTP用例因沙箱禁止临时端口失败；允许本机绑定后全组通过，未改测试行为绕过限制。
- 前端定向 `ui/tests/intraday-state.test.mjs ui/tests/holdings.test.mjs ui/tests/scan.test.mjs` 26项通过；`npm run build --prefix ui`通过。覆盖离散稳定排序/Pin、持仓批次尾部及统一边框：多symbol同时ringing、read后剩余播放不恢复该次边框、结束后保持静态未读。没有新增全项目或样式数值测试。
- 当前真实Alert SQLite只读备份到临时目录迁移，5条价格线逐字段一致，旧卡片表移除，未处理记录按symbol合并。本轮正式服务从原Monitor命令平稳重启，PID15882；`/health`为running/CONNECTED。正式库仅alerts/unread两表，5条价格线与重启前完全一致；现场有27个盘中状态、4个未读symbol，仍有原行情初始化待处理项，不据此声称全名单Ready。证据`/tmp/alert-refactor-live-report.json`，日志`runtime/alert-refactor-live.log`。
- Chrome正式页面只读确认：Grouped/Dynamic及卡片DOM不存在，In Play在Pinned下自动生成，真实成员NOWL/OABI/IOVA等跨原分组聚集；NAUT已由用户置顶，保持Pinned且只出现一次，HTFL位于独立Holdings。Monitor价格底色实际覆盖grid第1至4列，Tags仍为正常深色。Safari Charts已刷新加载核心界面并恢复原CMCT选择。没有为验证修改正式Pin/Tags/名单或创建正式价格线。
- 临时UI服务localhost:8767使用本轮正式服务的真实名单/行情/图表快照，提醒库隔离、播放状态替身静音，不读凭证/新建券商连接。临时NAUT手动线与HTFL自动提醒同时显示ringing；当前已经选中NAUT不会自动read。刷新后两者静态虚线恢复；点击NAUT成功选图后仅其边框消失，HTFL保留，灰线实际超过10秒仍存在。重新设置后Active且其他symbol未读不变。把临时排序等级置空后In Play整个消失，22个symbol均只显示一次，原分组恢复；浏览器无JavaScript error。截图`/tmp/alert-in-play-unread.png`为该真实行情快照/隔离提醒验收页；临时页、服务及数据库已清理。
- 实际声音另用独立AlertSound同时播放TEST_UP/TEST_DOWN，各原声四遍，无插入间隔；两者playing状态重叠，afplay均成功退出，最终无遗留播放任务或错误。证据`/tmp/alert-parallel-sound.json`。本轮没有新增人工听辨确认，不把命令成功表述为用户已听到。
- 需求、职责、UI图形及各AGENTS入口同步；Markdown相对链接/锚点和`git diff --check`通过。未覆盖整个Regular日持续运行、真实市场同时触发多symbol的音画同步、macOS27或物理休眠；未对未修改的图表拖动手势重做全量验收。

## 2026-10-17：Holdings 中性状态 ADR 方向

环境：本机 macOS、当前正式 Monitor 服务 localhost:8765；北京时间02:31–02:34（美东10月16日Regular）。本轮只修复前端ADR格式化，未重启后台、修改阈值、名单或账户，不使用mock，不跑全量测试。

- 直接读取现有接口中的LIFE.US、MU.US、PBF.US及其Daily缓存。三者role均为holding、state为neutral；首次读取Up/Down分别为0.05994/0.54667、0.06982/0.42837、0.30510/0.59742。用真实last/high/low/ADR20独立复算，两项结果均匹配。原因是Down尚低于预警阈值时，旧格式化只检查state前缀，所有neutral都显示Up。
- 新格式化在holding neutral时显示较大的ADR方向，有预警等级时仍显示主状态方向；只影响数值和箭头。`npm run build --prefix ui`通过。构建后函数直接消费当前真实状态，三只均输出Down，另核对当前五个余仓symbol的格式化一致性；证据`/tmp/adr-direction-live-check.json`。
- Chrome正式页面实际显示LIFE、MU、PBF均为↓，tooltip保留Up/Down两项，中性底色保持；TEAM/CDNA已有回撤等级仍显示↓。截图时三者分别约0.48×、0.41×、0.64×，与之前读取的差别来自实时行情更新。截图`/tmp/adr-direction-live-ui.png`；浏览器无JavaScript error，验证页已关闭。原有用户页面需刷新加载新JS。
- 独立需求、behavior与development同步；`git diff --check`通过。本轮未重新验证声音、排序、账户获取或全交易日规则穿越；这些逻辑没有修改。

## 2026-10-17：Intraday State 盘中状态

环境：本机 macOS、Python 3.13、项目虚拟环境、TypeScript；浏览器验证使用 Chrome 的临时模拟页。唯一需求见 [intraday-state.md](intraday-state.md)。本轮只覆盖新增状态、量比、Dynamic 展示及共用声音的改动，未跑全项目回归。

- 后端定向 `tests/test_intraday_state.py tests/test_alert_sound.py tests/test_alerts.py`：41 项通过。覆盖候选 open 门槛、上下行阈值与再次穿越、持仓回撤优先且降级静默、EMA 重穿、冻结 ADR、首次/恢复静默、范围清理、5m 延后降级与量能边界更新、连续大窗口覆盖、历史尾部插值、缺失/半日/DST、配置校验、真实回调接入及手动 Alert 兼容。HTTP 用例仅使用临时库。
- 前端定向 `ui/tests/intraday-state.test.mjs ui/tests/holdings.test.mjs ui/tests/scan.test.mjs`：25 项通过；`npm run build --prefix ui` 通过。验证离散等级与人工 Pin 稳定顺序、不修改输入名单、持仓批次与清仓尾部、格式化及新增列。Markdown 相对目标检查及 `git diff --check` 通过。
- 隔离 UI：既有 FakeLongbridgeClient、临时 workspace/SQLite、真实状态引擎与模拟有效 Quote/SDK candle，localhost:8767，不读凭证。确认候选蓝色、持仓黄/红色、ADR 与两个圆角量比格，Dynamic 跨组排列、Pin 优先、无重复成员及空 section 隐藏；Grouped 恢复原 Surf/Bounce。NVDA 保持选中，状态从浅蓝升级亮蓝后图表与操作焦点保留；同档相对顺序稳定。截图 `/tmp/intraday-state-ui.png` 为模拟数据，量比缺失用 `—`；最终临时页、服务与数据库已清理。浏览器无 JavaScript error。
- 声音直接使用新后台播放器依次播放上行、下行、紧急，每组原声四遍；afplay 均成功，用户确认“都听到，紧急声音能区分”。优先级用定向用例验证，不额外合成或施加时长上限。
- 本轮只读真实 Longbridge 缓存 ABCL.US、EFOR.US：冻结 ADR20 分别 6.3545%、4.9475%，26 分钟历史累计基准各有五个样本，分别 331721.76、12663.56。没有额外供应商查询或写正式数据；证据 `/tmp/intraday-real-cache-check.json`。
- 正式后台按原 Monitor 展示模式重启，PID 20306；`/health` 为 running / CONNECTED，`/v1/intraday-state` 已启用。现场读取 CAI.US 的真实 Regular 状态、CumVol 与 15m LocalVol，两者都有五个历史样本。重启前后原有七条手动 Alert 内容相同，未处理事件均为零；没有向正式进程注入模拟行情。结束前状态已覆盖30个symbol，待处理窗口从118降至6；服务启动仍按原流程初始化行情窗口，本轮不将这些样本表述为全名单Ready。证据 `/tmp/intraday-live-check.json`，日志 `runtime/intraday-state-live.log`。
- 未覆盖：整个 Regular 交易日运行、真实盘中所有规则穿越、物理断网/休眠、全部名单行情初始化、macOS 27、触屏。离线用例和本轮短时现场读取不替代这些证据。

## 2026-10-09：Scan 导航压缩、列头排序与 Under-50 图案

环境：本机 macOS、Python 3.13、TypeScript、正式 localhost:8765 与 Codex 浏览器，1280×720 视口、680px List。使用 2026-10-08 真实 Massive 截面与现有名单。按原参数重启正式服务，PID 63357；实时行情和持仓后台继续运行。本轮只验证布局、排序、选择、日期控件及 Tag 外观。

- TypeScript build、12 项既有 Scan UI 用例与13项偏好定向 Python 用例通过；没有新增模拟行情。`git diff --check`通过，删除的全选、结果数及旧控件行不再有代码或规范引用。
- 导航、日期与 Refresh 的中心均为 y=150.5px；左侧导航、右侧日期/刷新保持同一行。Chart 与 List 顶部水平线均为 y=130px。Scan 的63行增长数据共用同一组子列位置 x=924 / 973.328 / 1022.664px，包含百分比、倍数和缺失值，无行横向溢出。
- RFL1M、RFL3M、RFL6M、Default order 各自四个 section、63行的显示顺序均与真实排名或原始顺序一致。排序控件在 Monitor 中移出列头，回 Scan 复用同一个控件；模式切换及页面刷新后排序有效，列头没有背景或边框，折号为黑色。
- Discover / Focus / Excluded 导航显示30 / 42 / 63个可见成员。逐行勾选 TWST 后 Focus/Hidden 移动按钮启用，取消后禁用，没有执行名单移动。历史2026-10-06的行勾选禁用；Refresh返回已准备完成的2026-10-08。
- 当前 Under-50 外观保存为 `under50`、`#e53935`，波浪位于两个泳镜镜片上方；行内与编辑预览共用同一 SVG，刷新后保留。偏好与本轮预期完全一致，仅这两个外观字段改变，规则与其他偏好保持原值。21份 dated workspace 哈希全部不变。
- 最终为 Scan / Excluded / RFL1M、无 Tag 筛选；截图折叠 Broken/Extended 以展示 Under-50 行。浏览器无 warn/error，Quote CONNECTED、49个去重行情标识、持仓任务运行、Massive Ready，服务 errors 为空。完成限定核验后保留正式服务运行。

未覆盖其他视口、原生移动端、准备未完成时的下载流程及全部图表/Alert功能；未运行全项目回归。

证据：[布局与图案](/tmp/monitor-scan-ui-2026-10-09/layout-checks.json)、[真实排序核对](/tmp/monitor-scan-ui-2026-10-09/sort-checks.json)、[最终状态](/tmp/monitor-scan-ui-2026-10-09/final-report.json)、[真实页面](/tmp/monitor-scan-ui-2026-10-09/final-scan.png)。

## 2026-10-09：完成日机器排除重评与人工 Hidden

环境：本机 macOS、Python 3.13、TypeScript、正式 localhost:8765 与 Codex 浏览器。主验证使用 2026-10-08 的 12,592 行真实 Massive 截面、152 个现有名单成员与当前保存规则；正式服务按原参数重启，PID 61244。验证限定名单分类、相关接口和页面，不创建真实 Alert 或交易，不新增定时任务。

- 92 项定向 Python 用例、12 项 Scan UI 用例及 TypeScript build 通过。覆盖当日立即恢复、非候选退出、Setup 只分组、负面优先级、未知特征保留原机器排除、已知不成立的 AND 条件、Hidden 七自然日边界与到期成员继承、人工负面 Tag 拒绝、Focus 入选，以及现有 HTTP/WS 和文件监听。接口与原生监听用例在授权的本机环境运行，不把沙箱内的权限失败当作业务结果。
- 对真实输入做13项定向核对及临时名单副本操作：分类幂等、Focus/未到期 Hidden 不变、仅 Hidden 有屏蔽日期、Discover 全部属于当天候选、负面优先级、未知特征保留，以及机器排除转 Hidden、Hidden 跳过规则、候选提前释放与 Discover 屏蔽/释放。未构造市场特征或运行 Scan Mock/模拟器。
- 正式启动保存结果与本轮真实输入预期完全一致。23只机器排除确认恢复：13只回 Discover，10只不在当天候选池而退出名单。移除的复核分类6只：5只回 Discover（4只有 Setup），1只退出；没有自动入选 Focus。PSKY 的负面特征不足，保留原 Extended，未用缺失值冒充恢复。最终后端 Focus45、Discover32、Excluded64，其中 Broken8、Extended10、Under-5033、Hidden13。
- 真实接口拒绝机器排除手动移回 Discover和人工负面 Tag，均返回400且不写名单。保存原规则再次重评，名单逐字节不变。页面 Monitor 仅有 Focus 与独立 Holdings；人工 Tag 编辑仅显示现有四个 Setup。Scan 只有四个 Excluded section，机器 section 无 Release，Hidden 保留 Release。
- 页面实际将 P 从机器排除转 Hidden，验证 Hidden 不续做负面判断；提前 Release 后立即按当前条件回 Extended。实际点击 Discover 的 CDNA 垃圾桶进入 Hidden，再 Release 回 Discover。测试结束恢复这两只的完整状态与原始排序，所有其他成员不变，最终 workspace 与正式启动结果逐字节一致；原 Tag/排序/名单偏好完全恢复。
- 一次清理4份已有历史派生名单中的旧复核分类与机器屏蔽日期，共涉及9个旧复核成员；各自使用对应交易日真实截面决定机器排除、候选恢复或退出。没有保留长期兼容分支。页面查看2026-10-06时仅显示当前四类 Excluded、名单编辑禁用；查看历史前后全部 workspace 哈希不变。同步删除过期的名单验证记录，当前需求只在唯一入口维护。
- 最终页面为2026-10-08 Scan / Excluded / RFL1M。当前 Holdings 前端屏蔽后可见 Focus42、Discover30、Excluded63，与后端成员独立。截图显示四个 section，浏览器无 error/warn。服务 Quote CONNECTED，49个去重行情标识，Massive Ready，health errors为空，持仓后台运行；保持正式服务运行，接口核验到此结束。

未覆盖等待下一个真实完成日、长时间跨日运行、全部图表周期/Alert声音及移动端；日期边界由本轮定向用例补足。未运行全项目回归。

证据：[真实输入核对](/tmp/monitor-classification-2026-10-09/real-checks.json)、[分类变化](/tmp/monitor-classification-2026-10-09/classification-preview.json)、[接口检查](/tmp/monitor-classification-2026-10-09/http-checks.json)、[最终状态](/tmp/monitor-classification-2026-10-09/final-report.json)、[真实页面](/tmp/monitor-classification-2026-10-09/final-scan.png)。

## 2026-10-08：Vol 与五交易日均量比较

环境：macOS、Python 3.13、Longbridge SDK 5.0.0、TypeScript、真实本机服务与 Codex 浏览器；美东 2026-10-07 Regular。行情 API 验收限定 BMNR / MU，历史规则使用现有 Longbridge 和 Massive 缓存，各来源独立核对；未新增或运行 Mock。

- 历史数据 726 项核对通过：BMNR / MU 的 Daily 与五个 Intraday 周期、Scan Daily、PSIG 的零成交量与零均值、窗口起点无参考历史。真实 MU 2025-12-01 的 13:30 2h 样本自动跳过前五交易日中的 Thanksgiving 提前收盘日，使用4个样本；2025-11-03 的 09:30 时段跨 DST 仍匹配5个样本。
- 13:24:43 ET 完成实时验收：56 个 symbol 的336个 closed 窗口 complete，pending=0；BMNR / MU 的六周期 open 和对应历史参考均正确。MU Daily / 1h 连续观察30秒，144次 WS view、408项独立核对通过，分别出现95 / 96组不同成交量及百分比。比例使用完整历史 candle；无额外券商请求。
- 浏览器确认 Monitor MU 的 Daily、1h、15m 与历史悬停分别显示同一 candle 的 Vol / `5D Avg`；Scan 的 PSIG / JAGX 使用本源历史。最终前端的 JAGX 历史悬停在多次 WS 刷新中保持 `Vol 6.87K · 5D Avg 110%`，离开后恢复最后一根。JAGX 最新 Daily 的原始比例549.300034%，实际显示 `Vol 27.07M · 5D Avg 549%`，验证整数截取。未录屏。
- 后端均值索引复用历史 revision，实时仅计算比例；缓存和数据库的官方 OHLCV 未改变。既有 SECZ Daily 重复时间戳诊断继续保留。
- TypeScript build、Python编译、git diff --check通过；既有 UI 用例的显示预期同步新标签。正式服务已重启，保留当前 Scan 展示，Quote / Holdings 后台持续运行。

证据：[历史规则核对](</var/folders/92/4bfk_p7n05ld409p32hn7k_m0000gn/T/monitor-volume-history-_3n791tg/report.json>)、[实时验收](</var/folders/92/4bfk_p7n05ld409p32hn7k_m0000gn/T/monitor-volume-live-ji10o50l/report.json>)、[真实页面截图](/tmp/monitor-volume-comparison-2026-10-08.png)。

未覆盖：整日持续运行、移动端、真实开盘/收盘切换；半天与 DST 用真实历史验证，不表示本轮经历了对应 live 时段。未运行全量离线回归。需求唯一入口见 [Turnover comparison](chart-ui.md#turnover-comparison)。

## 2026-10-08：Longbridge 六周期 SDK 实时 candle

环境：macOS、Python 3.13、Longbridge SDK 5.0.0；美东 2026-10-07 Regular。正式服务按当前 Focus 与 Holdings 白名单验证，未新增或运行 Mock，未录屏。

- 当前周期为 Daily、5m、15m、30m、1h、2h；SDK 映射、日历、调度、Ready 与 UI 入口一致。全部 56 个 symbol 的 336 个 closed 窗口完成初始化，pending=0、无耗尽任务错误，Quote CONNECTED，已收到 3,424 次 Quote 推送；Holdings 后台任务运行。
- closed 与 SDK 订阅初始化完成后，连续观察 MU 20 秒：六周期 open 均有整数 volume，六周期均持续更新；2h WebSocket 收到 94 次图表更新，active 未清空。
- 已撤下周期的图表与 bars 请求均返回 400，页面只提供五个 Intraday 周期；正式缓存已清理对应 48,254 根 bar 和 56 个 batch，复查没有残留或重新写入。代码、脚本、测试和文档无已撤下周期的引用。
- SECZ Daily 的官方重复时间戳仍明确拒绝并显示诊断；Ready 不表示原始历史无异常。没有新增数据补偿或跨周期组合。
- TypeScript build、Python 编译与 git diff --check 通过，正式服务保持运行。

证据：[正式服务验收](</var/folders/92/4bfk_p7n05ld409p32hn7k_m0000gn/T/monitor-period-removal-omog7as1/report.json>)。

未覆盖：整日运行、实际断网/休眠、收盘、DST/提前收盘；本轮未重复浏览器帧率测量或全量离线回归。数据口径与处理规则统一见 [Longbridge 数据说明](longbridge-data.md)。

## 2026-10-07：Alert 连续播放原声

环境：本机 macOS 26.7、Python 3.13.1。只验证声音资源与播放任务，没有运行其他业务测试或前端构建。

- `tests/test_alert_sound.py`：4 项通过，覆盖上穿/下穿各调用播放器4次、事件串行、播放失败与后续新事件恢复，以及退出清理。
- 两份 WAV 恢复为原始单次声音，每份46,788字节；每次 afplay 完成立即调用下一次，没有合成音频或主动等待。
- 实际仅试听上穿、下穿各一组，每组调用原始音频4次，均播放完成，error=null；没有测试其他业务功能。
- 后台沿用原 runtime 重启加载修改；需求与实现契约同步 alert.md、development.md。本轮没有创建正式 Alert、修改名单或测试行情触发、卡片、图表与持久化。

## 2026-10-07：Alert 改用后台声音与持久卡片

环境：本机 macOS 26.7 arm64、Python 3.13.1、TypeScript、Chrome 与正式 Safari Charts。按本轮要求使用临时 SQLite 和 mock Regular 最新价验证触发，没有等待开盘或修改正式名单、Alert、账户。

- `.venv/bin/python -m pytest -q tests/test_alert_sound.py tests/test_alerts.py`：28 项通过。覆盖新事件提交后才播放、同条不重复播放、失败写入不播放、恢复/处理卡片不重播、Mock默认静音、任务启动/退出，以及串行音频、播放错误和后续新事件恢复。localhost 用例在沙箱外运行，所有数据写临时目录。
- `npm run build --prefix ui`、改动 Python 编译、文档链接和 `git diff --check` 通过。离线构建 wheel 确认包含两个 WAV 及 sound.py，不含旧 macos.py 或原生通知依赖；刷新本地 editable 安装后 `pip check` 通过。
- 明确启用实际声音，用 CHECK.US 的临时 Regular 最新价经 AlertEngine 依次触发上穿和下穿，间隔约两秒，两个事件均持久化、声音状态 error=null。用户确认“两次都听到，声音不同”。没有读取行情凭证或在正式 Alert 中制造触发，临时库已清理。
- Chrome 使用 Scan Mock 副本、临时库和既有 FakeLongbridgeClient，localhost:8767 限时120秒。两张未处理卡片在刷新前后均存在，原通知按钮为0个，页面无 console error。完整截图保存在 `/tmp/alert-cards-refresh-2026-10-07.png`；临时服务、目录与页面已关闭。
- 正常退出旧原生进程，实际删除 `dist/Market Monitor.app`、macos 构建目录、launcher/setup/build脚本及 PyObjC/py2app 和其专用依赖；原 WAV 移入 Alert 模块。正式 runtime 改用现有 Python CLI 启动，/health 为 running、Quote 为 CONNECTED；Alert sound 为 enabled=true、error=null。切换前后正式库均为3条 Alert、2条历史事件、0条未处理事件。Safari Charts 已刷新，恢复 Monitor 与 PLSE 选择。
- Alert 需求、职责/契约、产品行为、UI 总入口、README 与模块 AGENTS 已同步为后台声音和持久卡片。

未覆盖：真实 Regular 行情穿越、Mac 重启/睡眠与 macOS 27 实机运行。当前听辨只证明本机当前音量和输出设备下的两种声音，不把子进程成功退出当作其他设备的听辨证据。

## 2026-10-07：Additional Info 显示精简与位置微调

环境：本机 macOS、TypeScript、现有正式服务与 Chrome，使用本轮已有 Nasdaq 缓存及真实图表。只修改前端显示和维护文档，不重启服务或安排额外供应商请求。

- `npm run build --prefix ui` 和前端28项用例通过。新增分类精简用例覆盖括号说明、冒号后细节、重复首级/大小写/空白和可空分类；可空显示用例同步 Intraday 市值及无美元符号。未重复运行未改动的 Python 数据/调度用例。
- 实际 Monitor 的 AGEN 显示 `Health Care · Biotechnology`，分类与EMA/SMA均为11px；`Market Cap 394.26M`位于 Intraday 周期按钮下方，11px、黑色且不带美元符号。财报与ET时间均为12px、#293341；两个头部实测均120px，指标行及下边界对齐。浏览器已刷新为本轮生成文件，结束保留Monitor、AGEN与1h。
- 完整原分类及美元金额仍保留在独立数据契约中；显示规则、职责入口和唯一图表规范已同步。`git diff --check`通过。

未覆盖：Regular时段真实bid/ask同时出现的布局、全部行业逐个浏览和移动端；没有把本轮前端显示验证作为刷新调度或上游可用性验证。

## 2026-10-07：独立 Additional Info

环境：本机 macOS、Python 3.13.1、正式 Longbridge SDK 5.0.0、TypeScript 5.9.3、Chrome；真实 Nasdaq 请求使用工程既有代理，不读任何券商或 Massive 凭证。新增模块规则只在 [additional-info.md](additional-info.md) 维护。

- 本轮有界公开接口验收：一份 Screener 整表和四个财报日期（2026-10-01、10-04、10-07、2027-02-04）。新模块真实解析出6,628个可匹配`.US`证券，分别取得5、0、4、0条财报事件，全部成功写入临时独立SQLite。验证AAPL/AAOI分类与市值、ACN已发布报告、未来预估事件及空日期；QCML未覆盖字段为null。当前整表的Common Stock/Ordinary Shares/Class A/B/Preferred Stock/Depositary/Voting后缀均通过Python清理，原行保留。
- Python定向102项通过，覆盖名称清理、零/负EPS、日历请求日期、成功替换某日及取消事件、失败保留旧数据、缓存重读、首次/每日/每周窗口与续做、冻结旧历史、缺失/损坏缓存、Mock不联网、启动不等待附加任务、选择身份、独立WS更新不重发bars及原ETF/Scan流程。旧名称用例迁到新模块；同步一个旧Scan测试的失效断言：指定日重建原本只允许CLI，HTTP仍拒绝。补验独立GET/POST、Origin限制及立即安排刷新后，3项集成用例再次通过；临时CLI同日`--companies-only`成功跳过已有公司表，无新请求。
- `npm run build --prefix ui`通过，前端27项通过；包括最近报告优先、七日后转下次、缺事件、纽约跨日/DST、单数/Today、选择身份及缺失显示。Python编译与`git diff --check`通过。没有升级SDK或新增依赖。
- 正常退出旧原生实例后，把本轮成功Nasdaq缓存作为首次缓存并重启正式Market Monitor。独立首次任务完成2026-06-09至2027-02-04共241个日期，成功跳过已缓存4日，errors全部为空；公司表未重复获取。Monitor Quote为CONNECTED、Holdings持续刷新，附加信息下载中实际图表已显示。没有改名单、账户或Alert；页面结束恢复Monitor、AGEN与1h。
- 重启同时触发既有Massive新交易日2026-10-06准备，滚动split文件按原流程更新，bars全量重建期间切Scan遇到既有行情SQLite写锁，WS图表暂时关闭。已恢复Monitor；该问题来自Massive写库/Scan读库路径，未修改其行为，不能把本次短暂切换计为成功的真实Scan图表验收。附加信息GET、缓存和独立刷新不读取该库。

未覆盖：持续运行时真实纽约跨日/七日定时刷新（用定向用例覆盖计划）、公开接口实际失败/schema变更、历史Scan/Review的浏览器完整验收、Regular时段bid/ask布局和移动端。失败/缺失路径只用临时缓存的相关用例验证，没有故障注入、通知或交易操作。

## 2026-10-06：Alert 需求文档

环境：本机项目工作树；本轮仅修改 Markdown 与 AGENTS.md，不修改 Python/TypeScript、运行数据或凭证，不启动/重启服务，不调用真实行情或账户接口。

- 对照本轮用户修订、longbridge/realtime.py、workspace.py、list_rules.py、workbench.py、现有 List/Chart/UI/开发文档，建立独立 alert.md 和 data_service/alerts/AGENTS.md，并同步总入口及局部维护约束。新需求和新入选规则均明确标为已确认待实现。
- 核对 Regular-only、鼠标水平线价格、到达算触发、无停机补报与 symbol 共用身份。
- 进行文档差异、相对链接/锚点与入口一致性检查。未修改 TypeScript，未运行 npm build 或产品测试；这些文档检查不是运行功能验收。

未覆盖：Alert Engine、SQLite、名单入选代码改动、图表交互、真实行情触发、macOS 通知权限/投递/声音、任何平台运行兼容性。后续开发须分别取得必要证据，既有记录不能冒充本轮 live 结果。

## 2026-10-06：Chart 公共 API 与 vendor 核对

本轮只读核对当前前端及已安装 Lightweight Charts 5.2.0 类型声明，并对照 TradingView 官方 API 文档；只修改需求与维护文档，不构建前端或操作服务。

- barSpacing、panes/setStretchFactor、pane 尺寸、subscribeCrosshairMove/seriesData、程序 crosshair 与 viewport/scroll 方法均为公开参数/API。未发现私有接口调用、原型修改或对库内部 DOM 结构的选择器依赖；OHLC/Volume 文字及交易日联动属于使用公开 API 的应用层代码。
- 本地 vendor JS 与 Git HEAD、已安装包的官方 standalone production JS 逐字节一致，SHA-256 为 `c0992580867c4912cc9385b3c2728315bcc1a76c7f1087dca908430fccdf31d7`；vendor/依赖文件无改动。Chart 需求文档第一条已明确优先内置参数/公开 API，保持库源码原样以便后续更新。
- 当前源码与生成文件均已由人工设为 BAR_SPACING=5，本轮保持原值；文档同步当前人工值，并明确 2px/约12个月是前轮窗口条件下的参考，不是修改间距后仍固定的时间范围。未用前轮截图或交互记录冒充本轮 live 验证。

## 2026-10-06：Massive 继承名单完整特征

环境：macOS、现有 Python3.13 虚拟环境、正式 runtime 的 2026-10-02 Massive Daily 和人工名单。本轮按开发准则使用真实数据与现有服务，未获取新的 Massive/Nasdaq 数据，未改写原始 Daily 或重建 SQLite。

- 定向 Scan 生成、筛选和 Pipeline 用例 34 项通过；增强前日继承用例后单独验证通过，另验证 Hidden 七天内仍跳过分类的相关用例通过。覆盖候选外与不满足初筛的成员完整 RFL、ETF/短历史成员不占名次、全部 Excluded/Hidden 的计算范围、旧截面已有 EMA 但 RFL 为空时补算一次、排名保持、当日无 bar 不冒用前日特征及相关生成错误。未跑全项目或全流程测试；无 TypeScript 改动，未重复前端构建。
- 真实名单共 87 个 Focus/Excluded，其中 24 个缺少完整特征或三种 RFL。旧截面补算耗时 1.263 秒，新生成耗时 6.886 秒；两条路径均补齐所有 87 个成员，全部三种 RFL 与本地最近 21/63/126 根日 K 直接计算一致。85 个候选及全市场 eligible/candidate/三组名次与原截面一致；再次补算结果不变。
- 00:30（Asia/Shanghai）停止原正式进程，并以原命令恢复 Monitor 服务。启动的本地名单准备已保存修复后的截面；本轮 HTTP 确认 Monitor 模式、Massive Ready=true、52 个 Focus 行均有完整特征及三种 RFL。本地 Scan 展示读取确认 87 个保留成员全部补齐，其中 Hidden 的 AMUU/APPS/XRPN 也完整计算，名单规则仍保留屏蔽。

本轮只验收本地特征和名单展示数据；未执行完整券商/账户验收、浏览器交互、长期运行或性能框架。正式服务按原 Focus/当前 Holdings 范围恢复后台工作，未额外授权 Excluded 的实时行情请求。

## 2026-10-05：按单人本机准则简化 Massive

环境：macOS、现有Python3.13虚拟环境及本机正式Scan服务。本轮用户明确授权使用真实数据和现有服务、必要时停止并重启。开发准则独立保存为development-principles.md；以下简化取代同日上一轮的事务恢复/版本自动失效方案，其历史通过记录不代表当前代码。

- 移除逐ticker拆股/删除日修复、状态表、临时库替换、显式事务协调、只读快照、输入竞态检查和失败保留旧SQLite的保证。build.py从278行降至162行；仅保存文件清单和实际split摘要，普通新日追加，旧输入变化删除后全量重建，写入失败删除派生库并报错。
- 配置/目录不再维护feature_revision或自动重算；手动Refresh读取当前配置。去掉额外Test Issue条件、协议别名映射、目录schema/hash及自动重试。免费目录只使用两文件主符号，实际原文重新导入为13,289个.US标识，原97个候选均有主符号匹配。ETF和50根有效日K仍先于RFL排名；核心行情校验/拆股/HALF_UP保持。
- 仅运行本次相关的26项定向用例，覆盖增量、新旧输入变化、失败删库、直接本地报错、ETF/50根与排名顺序；最终简化预检查后再跑3个相关错误用例，均通过。目录/名称/网络相关20项通过。不执行全项目、并发压力或全流程验收。本轮没有TypeScript改动，未重复前端构建。
- 暂停现有正式服务后，用实际558份raw重建至2026-10-01（83.365秒），再增量追加10-02一份raw（0.702秒）。当前SQLite共6,397,228根，与重建前总行数一致；NVDA/AAPL/PAYS/TQQQ两个日期的8条OHLCV/turnover逐值一致。未重复逐行遍历全库或构建第二份全量对照。原始JSON未改写。
- 实际生成并发布2026-10-02截面，85个候选均非ETF且满足历史门槛；筛选与特征共4.382秒。恢复同一正式服务的Scan模式，现有Focus/已接受Holdings范围继续后台接收；仅对Scan Ready和PAYS.US图表做约一分钟内的HTTP读取检查，Ready=true，名单132条，PAYS有559根日K及名称“Paysign, Inc. - Common Stock”。未调用额外live验收脚本、修改持仓或增加订阅范围。

当前速度数字是本机缓存条件下的普通新增日；旧raw或split修订的全量重建预期较慢。未覆盖物理断电、长期并发、完整券商/账户验证和浏览器手势，不为这些场景新增恢复或测试框架。

## 2026-10-05：Logo / Icon 规范整理

环境：macOS、现有项目源码。仅整理文档与 AI 维护入口：核对 Tag 图形、名单操作、折叠/排序、图表图标及品牌现状，区分通用设计和 Web 实现，记录 Android 原生与可能的 iOS 迁移约束。42 个文档链接/锚点检查及 `git diff --check` 通过；未改应用代码，未运行构建、回归、浏览器或真实 API 验收，未验证原生端。

## 2026-10-05：Extended 图案微调

环境：macOS、现有 Node/TypeScript。仅将 Extended SVG 改为起点更低、平缓段延长、右侧末段接近竖直上冲的单条三次曲线，同步唯一 UI 规范；`npm run build --prefix ui` 与 `git diff --check` 通过。保留原尺寸、颜色与背景，无名单/数据改动；未重复运行回归或真实 API 检查。

## 2026-10-05：Tag 轮廓图形与外观编辑

环境：macOS、现有 Python 虚拟环境、Node/TypeScript、Codex 浏览器。交互验收仅使用临时本机合成名单，导入正式 UI 组件和样式，POST 调用正式 preferences 校验函数；没有新建券商连接、修改正式 runtime、重启现有服务或运行全流程测试。结束后只读打开现有项目页面展示新图形，不作为 live 验收。

- `npm run build --prefix ui` 与 `git diff --check` 通过；`node --test ui/tests/scan.test.mjs` 12 项通过，覆盖外观草稿保存、独立克隆、改名保持绑定，以及仅改外观时人工匹配成员继续可见、改条件后转入条件预览。
- Python 仅选择 preferences appearance 与既有未知条件检查，10 项通过、16 项未运行；覆盖旧定义兼容、透明/毛玻璃外观往返、非法字段/图案/颜色拒绝。
- 浏览器实测七列行高约 32px，glyph 约 16.2×10.8px，前景 MA10 蓝/MA20 黄，背景浅灰 20% alpha、无边框；680px List 内容无横向溢出。三个图案后以 `+N` 显示剩余标签，人工来源保留 tooltip，Orderly-pullback 为 steps。
- 验证外观 preview、Cancel 恢复、Save 后折叠、刷新恢复自选图案/颜色/透明背景和改名；自选毛玻璃背景颜色呈现低 alpha，透明模式禁用背景色输入。仅改外观时，三个人工匹配成员保持可见。Scan/Monitor 使用相同图形与行高。
- 未覆盖真实行情/账户、全局拖拽/图表手势、移动触控或长期运行。临时检查脚本和服务已清理。

## 2026-10-04：List UI 单行与独立列

环境：macOS、Node 25.3.0 / TypeScript；现有本机8765服务的 Scan 页面。只改前端显示与文档，未启动、重启服务，未修改名单、Tag 规则、账户数据或行情范围。

- `npm run build --prefix ui`与`node --test ui/tests/scan.test.mjs`通过，11项定向检查；新增增长显示边界、缺失/非有限值检查。RFL排序和底层百分比保持原值，130%显示2.3x、65%显示65%、100%显示2.0x。
- 浏览器检查七个行单元、独立Growth/Tags列、淡色分隔线、Tag竖排、计数10px/黑色/正常字重，以及Filter两列完整分组竖向交错。1280px视口Scan列表为680px，前八行无横向溢出；无Tag/单Tag行最低32px、实测双Tag行38px。隐藏的Tags按钮不占额外一行，Hidden不提供人工Tag编辑。
- List默认占扣除工作区内边距与分隔条后宽度的40%；680px下限与Holdings所需内容宽度优先。Scan实测因下限占54.5%，日图568px；分隔条ArrowLeft把列表调至692px，双击恢复680px。只读代码复核Monitor双图均分、模式切换重置临时比例及拖动最小宽度约束。
- 页面无error/warn。未执行全部Python/Node回归、名单拖动/批量写入全流程、Monitor账户交互、真实API或长期运行；此前live记录不作本轮证据。

## 2026-09-24：默认周期与搜索显示微调

- 环境：macOS、现有真实服务 `127.0.0.1:8765`。TypeScript build 通过；Node 直接检查构建后的默认周期函数，10 个开盘前、5/15/30 分钟边界、1h 上限及冬夏令时样例通过。
- 页面只读检查：当前美东 15:07 默认选中 1h；搜索 PAYS 只显示 Focus，Wait 隐藏，无回车提示；regular 报价的 Ext 留白。未修改正式名单或创建券商连接。
- 未跑全量/Python 测试；未重新查询真实 Longbridge 候选或验证无效 ticker 返回。候选配色等纯样式留待肉眼验收。

## 2026-09-24：统一内联搜索与新增

- TypeScript check/build、git diff --check 通过；仅运行候选查询/HTTP 与列表修改规则两个相关离线测试，2 项通过（2.60 秒），未跑全量测试。
- 查询成功返回 ticker/name，不写文件、不扩展白名单、不创建下载任务；无效查询返回错误且文件不变。原移动测试覆盖主动项日期、被动项不变、跨组和同步落盘。
- 用户现有真实服务页面：/ 后输入、搜索中再次 / 清空、回车选中 PAYS 并恢复完整列表、Wait + 使用同一输入框、Esc 退出均通过。未修改正式名单，未新建券商连接。
- 现有隔离模拟器临时名单：Shift+下使 PAYS 与 NVDA 换序，选中仍为 PAYS；AMD 停输后候选出现在列表，回车后位于 Focus 首位、选中 AMD 并清空搜索；Wait + 输入 TSLA 后直接回车，添加到 Wait 并选中。临时服务已停止。
- 本轮未对真实 Longbridge 重新验收新的 lookup 动作；其复用既有 static_info 验证。当前已运行 Python 服务需重启一次加载新动作。样式数值未测试，按用户要求留待肉眼验收。

## 2026-09-24：前端样式与搜索快捷键微调

- 仅前端改动：合并重复 CSS，统一字号、圆形图标按钮、三栏标题分割线；调整选中行、指标文字、时段胶囊位置和新增框。
- TypeScript check/build、git diff --check 通过。未运行 Python/全量测试，纯样式数值按用户要求不做自动化测试，交由用户肉眼验收。
- 在用户现有 `127.0.0.1:8765` 服务检查：按 / 后直接输入 PAYS 可过滤列表；新增框为空；新增框内 / 不抢焦点。未提交名单修改、未另建券商连接、未重启现有服务。
- 当前为 regular 时段，扩展时段胶囊未做现场验证；本轮只调整其 DOM 位置和高度，不改变时段判定。

## 2026-09-24：List Module V0

环境：macOS、Python 3.13、Longbridge SDK 5.0.0、watchdog 6.0.0。此段仅为当次验证事实，当前规格见 [list-design.md](list-design.md)。

- 最终离线回归：83 项通过（4.57 秒）；TypeScript check/build 与 git diff --check 通过。HTTP/WS 仅绑定本机，文件事件使用临时目录。
- 新增覆盖：同步落盘、主动/被动 status_at、重复添加不变、hidden/carried/其他字段保留、验证失败不写入、写入失败可重试、排队请求重新检查白名单、动态成员增删、空名单、原生文件修改/rename/新日期切换、Origin 校验及列表独立 WS 消息。
- 浏览器（隔离模拟器）：新增原 hidden 中的 ticker 到首位、同组指针拖动排序、跨组拖动、拖入折叠 Section、展开顺序、删除选中 ticker 后双图自动切换均通过；最终构建再次验证排序成功，未观察到 JavaScript 错误。模拟操作只修改临时 workspace 副本。
- 本轮真实 Longbridge：北京时间 2026-09-24 01:28:55 开始，65.04 秒，范围严格限定最新正式 Focus/Wait 中 WGS.US、NOWL.US、PAYS.US。单一 context、临时 workspace 和 SQLite；未修改正式 Scan 名单（前后 SHA-256 一致），测试连接已关闭。
- 实际 static_info 返回 PAYS/Paysign，空名单后添加 WGS 也验证成功。初始两股五周期就绪；PAYS 新增后五周期和 Quote 就绪。跨组、排序保持既有 SyncState/订阅，被动 ticker 日期不变，重复添加文件不变。删除 NOWL 后实际 unsubscribe，并撤下下载任务。
- 原生外部写入将名单改为 PAYS/NOWL，自动订阅/退订；更大日期的空 workspace 自动切换并退订全部，WS 继续发送空名单。重新添加 WGS 后恢复五周期 full，重连收到完整图表快照。
- 该轮记录 23 次 recent-1000 历史调用、2 次 static_info、4 次 subscribe、4 次 unsubscribe（含退出清理），收到 14 次 Quote 推送；结束时无耗尽错误，WGS stage=full，4 项正常收盘任务处于等待节点。未将等待正常更新表述为数据缺失。
- 首次尝试已验证增删/移动/外部更新，但验收脚本比较 /var 与 /private/var 别名导致超时；修正测试路径后以上完整重跑通过。首次记录不作为完整验收依据。
- 完整通过证据：`/private/var/folders/92/4bfk_p7n05ld409p32hn7k_m0000gn/T/list-v0-live-8_z3b6a3/report.json`。
- 未覆盖：全名单长时间运行、物理断网/休眠、移动触屏。错误路径使用离线测试；未额外查询真实无效 ticker，未操作生产名单。

## 2026-10-06 Alert 外观与自由十字线

环境：同日本机 macOS，Chrome 与正式 Safari Charts 窗口；Lightweight Charts 5.2.0、TypeScript 5.9.3。仅修改前端交互/显示，Alert Engine、行情、名单与通知契约保持原有实现。

- `npm run build --prefix ui` 通过，22 项 UI 用例通过。既有双图/成交量用例补充验证鼠标价格双向传递、成交量 pane 使用对应 series、programmatic 更新不回传覆盖鼠标价格；Vol 的悬停保持、刷新与清空继续通过。
- 使用 Scan Mock 副本、临时 SQLite 与既有 FakeLongbridgeClient，localhost:8767 最长300秒。PAYS 验证细线段虚线、箭头紧贴价格轴边缘、无 Alert 价格轴标签；悬停价格胶囊包含两位小数与线性垃圾桶，拖动11.40→11.74重新激活，垃圾桶立即删除。Monitor 验证 Command+Option 创建66.45、双图共用横线、悬停胶囊与 Backspace 删除。未修改正式 Alert/名单，也未投递系统通知；临时服务、目录与浏览器页已清理。
- Monitor 实际绘制确认 Daily→Intraday 两侧十字线显示67.33，独立于对应 candle close；超出 peer 价格范围时不吸附到可见 candle。所有图使用内置1px LargeDashed及匹配的Alert primitive线段；两张图的Vol显示正确。
- 正式 Safari Charts 窗口已刷新加载构建，恢复刷新前 BAND 选择，确认 Daily/Intraday 均显示 Vol。没有重启或扩大真实行情订阅。
- 需求分别同步 alert.md（悬停/删除）、chart-ui.md（共用虚线/十字线/Vol）、ui.md（图形），职责与入口同步 development.md、behavior.md。相对链接/锚点及git diff --check通过；vendor未修改。
- 本轮未重新覆盖真实 Regular 触发、macOS 通知、全部六周期/价格轴缩放/pane resize，以及 macOS 27；这些不作为本轮浏览器验收结论。

## 2026-10-06 Alert 定位与横纵独立联动

环境：本机 macOS、Chrome 离线验证页和正式 Safari Charts；Lightweight Charts 5.2.0、TypeScript 5.9.3。本轮只修改 UI 与相应文档。

- `npm run build --prefix ui` 通过，23 项 UI 用例通过。新增定向用例覆盖无对应日期时水平线保留与复用、重新匹配日期时切回原生十字线、价格超出范围时仍传递时间、成交量 pane、离开与清空后的移除；程序更新不回传覆盖鼠标值的既有用例继续通过。
- 浏览器使用 Scan Mock 副本、临时 SQLite 与现有 FakeLongbridgeClient，localhost:8767 限时300秒，不读取凭证或投递系统通知。Scan 验证胶囊位于绘图区约2/3处、无重复上下箭头、右箭头左侧竖边对齐原生价格标签左缘并进入价格轴。
- Monitor 实际验证：Daily 悬停旧日期（Intraday 无该日数据），两图仍显示67.33水平线，Intraday不显示虚构时间线；同一Alert在两图可见。Intraday拖动66.46→66.68，Daily同步；Daily继续拖动66.68→67.12，Intraday同步，悬停胶囊显示相同已保存价格。另用同样临时环境限时60秒保存完整截图 `/tmp/alert-ui-final.png`，显示旧日期的Daily胶囊与Intraday独立水平线。
- 正式 Charts 窗口已刷新加载构建并恢复刷新前BTGO选择；未重启真实服务或修改正式Alert。临时页已关闭，验证服务按时结束并清除临时库。
- 需求和职责同步 alert.md、chart-ui.md、ui.md、development.md、behavior.md；相对链接/锚点及 `git diff --check` 通过。未修改 vendor。未重新覆盖真实Regular触发、macOS通知、全部周期/价格轴缩放/pane resize或macOS27；离线UI证据不替代这些验收。

## 2026-10-29 — Trade 点击区域与短暂反馈

环境：本机 macOS、项目 Node/TypeScript 与 Python 3.13，现有正式 localhost:8765 服务及真实 Regular 报价。只核对本轮卡片、草稿交互和反馈，不扩大为后端全量回归。

- `npm run build --prefix ui`、Trade 定向 16 项前端用例与 `git diff --check` 通过。新增覆盖数量两端/不重叠刻度、Sell 末端真实数量、风险金额整数、已知离线不发送、连接中断结果未知、Accepted 两秒后消失且不被账户快照刷新延长、后续错误不被旧计时器清除。写请求全部使用内存 fetch 替身，没有真实下单、改单或撤单。
- 浏览器拖价核对误命中了相邻 SKYA Alert；随后依据本机 SQLite WAL 中的原记录，完整恢复为 2.97、triggered、generation=2 及原 updated_at/expires_at。服务按原命令重启，GET /health 与 GET /v1/alerts 已核对恢复后的真实状态。未改 Alert 实现；未继续在真实提醒相邻处拖价，双图/Auto 的规则由上述定向用例验证。
- Accepted 与故障反馈通过替身和可控时钟验证，未用真实交易验证。


## 2026-12-10 Review

本机 macOS、Python 3.13 和内置浏览器。使用真实 Massive、Schwab 只读响应、既有 Focus 快照及独立临时运行目录。

- Massive 的 AAPL 样本覆盖 2026-11-27 至 2026-12-08。核对 Daily、5m、15m、30m、整点 1h 分别为 8、588、196、98、53 根，半日市最后一根 5m 从 12:55 ET 开始。另验证 2024-12-10 的套餐边界和 CRCL 上市前空区间。成熟日核对 21:00 切换及周末沿用上个交易日。
- Schwab 真实响应归档 158 条标记，对应 55 只股票。以 Orders 执行时间核对后使用 Transactions 的 `time`，156 条归档落在 Regular。Focus 从真实工作区得到 147 只股票。验证未提交券商交易操作。
- 用真实数据验证 HTTP 和 WebSocket 的完整范围与版本命中。浏览器验证成交和 Focus 明细定位、tab 恢复选中和展开、盘中周期切换、搜索确认加入 Unclassified 及 Scan 共用名单导航。临时服务和数据库已清理。
- `npm run build --prefix ui`、76 项前端用例、102 项后端定向用例和 `git diff --check` 通过。行情验证使用抽样区间，未覆盖全名单首次回填及正式服务的跨日持续运行。


## 2026-12-10 Review 共用日线

本机 macOS，以运行中的真实行情库和临时 Review SQLite 副本验证。Scan 发布完成日为 2026-12-09。

- AAPL 尚无盘中覆盖时，首个 Review 图表响应已包含 606 根 Daily，范围为 2024-07-12 至 2026-12-09。AMC 的 Daily 从旧库的 24 根恢复为与 Scan 一致的 606 根。两股日线及指标逐项一致。
- 在临时 Review 副本中，启动清除了已停用的派生日线，原始 5m、派生盘中数据和成交标记的条数一致。切换盘中周期时 WebSocket 复用已缓存的 Daily。
- 浏览器确认 AAPL 日图在盘中未覆盖时可见。按住 F 绘图改变，释放后恢复至按键前的绘图。TypeScript 构建、76 项 UI 用例和 18 项后端定向用例通过。正式进程继续运行，临时验证服务已停止。


## 2026-12-10 Review 盘中分页范围

本机 macOS，实测 Massive Basic 的 AAPL 未复权 5m，范围为 2026-06-09 至 2026-12-09。请求按分钟错开正式进程，结果写入临时 Review SQLite。

- 旧运行库已有 63 个 symbol 的覆盖区间，每段均为 34 个自然日。
- 官方接口首个响应扫描 50,000 根底层分钟数据，包含 59 个 Regular 交易日并返回续页。三页完成后，应用写入 128 个 Regular 交易日、9,948 根原始 5m 和 893 根整点 1h。日图仍使用与 Scan 一致的 606 根已发布 Daily。
- 本轮覆盖单股长区间分页、收盘过滤和复用旧覆盖。验证库已清理。正式多股回填由正常运行的后台任务执行。


## 2026-12-10 Review 完整缺口取数

本机 macOS，使用真实 Massive Basic 和临时 Review SQLite。AAPL 首次查询直接提交 2024-12-10 至 2026-12-09 的完整缺口。8 次请求覆盖 501 个 Regular 交易日，保存 38,898 根原始 5m。前七页均达到 50,000 根底层聚合上限，末页取回剩余 39,209 根底层聚合。

用正式库副本核对已有覆盖。选定股票已保存尾部 23 个交易日，调度一次提交连续缺失的 478 个交易日。Python 编译与 diff 检查通过。

## 2026-12-11 Review 分页续传与独立图表

本机 macOS、Python 3.13、内置浏览器和独立临时运行目录。只读使用正式 Daily、拆股和成交归档。正式服务继续运行。

- Massive Basic 实测 AAPL 2026-08-26 至 2026-12-10 的 75 个交易日。首个进程拉满 50,000 个底层分钟聚合，提交 4,602 根原始 5m 和游标。另一个进程只发续页请求，取回剩余 13,995 个底层聚合，完成 5,814 根原始 5m 和同量复权 5m，另生成 1,938 根 15m、969 根 30m、522 根 1h。
- 另用同一真实样本检查 Massive 拒绝游标的路径。收到 HTTP 400 后按最后已保存的 5m 时间以 `limit=50000` 重叠请求，最终 5,814 根原始记录与直接续页结果完全一致。
- 本机 WebSocket 分别收到 607 根 Daily 和 5,814 根 5m。日线与共用读入口逐项一致，版本命中后只发新周期。临时日线文件路径不可读时，已接入的 Scan 和 Review 都在原连接上取得错误状态与恢复数据，Review 盘中图可独立到达。临时 Review 库关闭时，后台错误被隔离，Scan 日图可读。
- 内置浏览器用真实成交确认盘中等待时可先显示 Daily 并选成交日。切换周期且盘中补齐后，同一成交日仍处于联动状态。Page Down、方向键和周期切换正常，浏览器无控制台错误。
- TypeScript 构建、76 项前端用例和 94 项后端定向用例通过。另有 4 项旧名单断言在仓库基线同样失败。本轮验证集中在单股跨进程续传、图表和名单，未覆盖正式服务跨日运行。
