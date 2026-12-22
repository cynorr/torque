# UI layout and interactions

Updated 2026-12-16. This file is the UI entry point and the only current specification for shared layout, List UI and Logo / Icon. General Chart and Holdings details are maintained only in [chart-ui.md](chart-ui.md) and [schwab.md](schwab.md). Alert interactions and lifecycle are maintained only in [alert.md](alert.md). The product UI is English only. List lifecycle and classification rules are maintained in [list-design.md](list-design.md); backend behavior is maintained in [behavior.md](behavior.md), with Holdings data requirements in [schwab.md](schwab.md).

## Layout

- Monitor and Review have Daily, Intraday and List panels. Scan has Daily and List. Panel width rules are defined once in **List UI / 宽度与视觉** below.
- The horizontal rule below the Chart and List headers aligns across modes. Chart headers follow [Chart UI](chart-ui.md#headers-and-information). Browser and Dock branding follow [Logo / Icon](#品牌与平台实现).
- White floating cards with generous corners on a neutral background. Black header/column rules and divider handles; internal chart panes follow [Chart UI](chart-ui.md#colors-margins-and-reference-lines).
- The period selector, price-session labels and resize handles use pills.

## 金额格式

- 前端美元金额统一省略 `$`，包括名单、交易和持仓界面、图表坐标轴、十字线标签及 tooltip。
- MDV20 在 Scan 列表和 Daily 图表使用 `K/M/B` 等紧凑单位，四舍五入至整数。Dollar Vol 使用相同单位，固定一位小数。精度只作用于显示。

## Chart UI

Chart preloading, short-window caching and continuous historical navigation are specified in [Chart preloading and historical windows](chart-ui.md#chart-preloading-and-historical-windows).

Chart layout, colors, margins, [shared candles and wick styling](chart-ui.md#layout-and-shared-defaults), [headers and metrics](chart-ui.md#headers-and-information), [turnover comparison](chart-ui.md#turnover-comparison), [Daily price scale, F and candle overflow](chart-ui.md#daily-setup-scale), [zoom, Reset and periods](chart-ui.md#mouse-zoom-and-periods) and [linked trading days](chart-ui.md#linked-trading-day) are maintained in [Chart UI](chart-ui.md). Longbridge cache freshness is defined in [Longbridge data](longbridge-data.md). Refresh uses a weak status hint while existing charts and valid values remain visible. Optional company names, category labels, market cap and earnings are governed by [Additional Info](additional-info.md).

## Alert UI

Scan/Monitor 价格线及图表就绪、统一未读提醒与后台声音的唯一详细要求见 [Alert](alert.md)。图形及颜色见 [Alert 图形](#alert-图形)。未读跳转与 Tag 筛选规则见 [List 交互](list-interactions.md#未读-alert-导航)。

## Warning

- 直接影响看盘或交易的故障显示英文原因胶囊，例如 `Longbridge disconnected`、`Daily download failed`、`Order result unknown`。胶囊用白底、统一圆角和红色外阴影。Holdings 授权失效使用 [Re-authorize](schwab.md#重新授权) 操作胶囊。全局连接与独立的 Alert 故障在 [Daily 表头](chart-ui.md#chart-status) 显示，同一断线不逐股重复。Scan、Holdings 和 Trade 在各自控件旁显示，使用对应区域的现有布局。普通操作失败继续使用操作附近的文字反馈。
- 可局部容忍的问题使用暖黄色轮廓圆形 `!`，如单股报价不可用、选中周期的历史回补或实时 K 线故障、已过刷新周期的附加资料。名单与 Holdings 的报价图标在 Symbol 旁独立点击。正常准备、休市、无新成交、孤立历史拒收行和 OHLC 对比日志无需图标。
- Web 悬浮满 400ms、单击、轻触或键盘聚焦可在图标旁展开原因，后三种方式立即显示。鼠标离开图标和胶囊 100ms 后收起，键盘失焦、Esc 或触屏点外侧收起。状态恢复时立即移除当前提示，点击图标不切换选股。

## Intraday State UI

独立需求、ADR字段、CumVol/LocalVol Badge和In Play自动聚集只在 [intraday-state.md](intraday-state.md#展示与-in-play) 维护。复用现有section，无展示模式选择；空section整个隐藏，全表空时只显示一份空状态。Holdings列与批次见 [schwab.md](schwab.md)。

Focus、活动 Entry 和真实余仓共用 ADR、CumVol 与 LocalVol 显示规则。各字段独立显示，缺失或原始倍数 ≤0.5 时留空，量比徽标同时隐藏。该阈值仅用于盘中字段显示。

## Color palette

共享颜色速查，2026-10-29 对照当前 CSS、Chart 与 Tag 默认值整理。英文名用于需求沟通；代码的唯一默认色值来源为 `ui/src/palette.ts`，Chart、Tag 默认值与 Symbol 模板直接复用，`installPalette()` 将同一份值安装为 `--color-*` CSS 变量。颜色对应的业务条件仍由各模块唯一需求文档维护。

| 名称 | 色值 | 当前用途 |
| --- | --- | --- |
| Blue / 主蓝 | `#2962ff` | EMA10、Schwab Live 状态点、5D Avg 超均值强调、MA10 Tag、NEW、上行增强底色 |
| Blue Soft / 浅蓝 | `#e8f1ff` | 上行关注底色 |
| Yellow / 主黄 | `#e4b400` | EMA20、MA20 Tag、Pre 价格标签 |
| Yellow Text / 黄文字 | `#b89100` | Chart EMA20 图例文字；比主黄深 |
| Yellow Soft / 浅黄 | `#fff3c4` | 回撤预警底色 |
| Red / 主红 | `#e53935` | SMA50 / SMA65、MA50 Tag、近期待发布财报 |
| Red Strong / 深红 | `#b42318` | 回撤紧急底色、Alert 错误文字 |
| Positive / 上涨文字 | `#008f83` | Holdings 正向涨跌及盈亏数字 |
| Negative / 下跌文字 | `#df4543` | Holdings 负向涨跌及盈亏数字 |
| Candle Up / 上涨柱 | `#26a69a` | 上涨 K 线与成交量柱；现有 CSS 变量 `--up` |
| Candle Down / 下跌柱 | `#ef5350` | 下跌 K 线与成交量柱；现有 CSS 变量 `--down` |
| Tag Neutral / 中性线条 | `#64748b` | 无 MA 关联的默认 Tag 线条、近期已发布财报、纯 Entry 的常态 ticker |
| Volume Base / 量能普通 | `#f4f5f7` | 普通量能 Badge 底色 |
| Volume Low / 量能一级 | `#e5e7eb` | 一级量能底色，也用于默认 Tag 毛玻璃底色 |
| Volume Medium / 量能二级 | `#cbd2db` | 二级量能底色 |
| Volume High / 量能三级 | `#374151` | 三级量能底色、普通至二级量能文字 |
| Ink / 黑 | `#000000` | 选中轮廓、Active Alert 线、Overnight 价格标签 |
| White / 白 | `#ffffff` | 卡片底色、强状态底色上的文字 |
| Muted / 已触发灰 | `#9ca3af` | Triggered Alert 线与操作控件 |
| Pane Divider / 分隔线灰 | `#c6cbd1` | Chart pane 分界线和 Holdings Total 上沿 |

“亮蓝”目前就是 Blue，没有独立的第二个高饱和蓝。主红、回撤深红、下跌文字红和下跌柱红是不同用途；讨论改色时使用上表的完整名字。涨跌文字在强蓝/深红状态底色上沿用白字，不能强行保留红绿而降低可读性。用户保存的 Tag 自定义颜色优先于默认值。

## Symbol row template

背景与设计哲学：在有限行高中突出 Symbol、价格和有效提醒，减少无效数字与装饰。Chart 采用大圆角容器，名单采用胶囊；共用颜色与轻阴影语言，按信息密度调整阴影强度。行的选择、实时价格状态、最新未读报警分别表达，不增加新的选中模式或点击区域。

- Focus、Holdings、Discover、Excluded 共用左右留白、Symbol 文字起点和整行边界。灰色悬停底与黑色选中轮廓使用同一行壳，文字起点独立于胶囊边界。方向键选股由整行接收键盘焦点，选中轮廓同时表示行焦点。Tab 聚焦操作按钮时使用按钮焦点提示。键盘选股时暂停鼠标悬停外观，鼠标移动或按下后恢复。
- Web 行高 28 px。价格胶囊左端、上、下内缩 3 px，右端由列定义划定。末位铃铛为 24 px 点击区和 22 px 可见圆面。价格胶囊的左端和铃铛圆面分别与外框对应端同心。1 px 选中描边内侧各留约 2 px。行位置和尺寸由 Grid 布局确定，状态和波浪随价格胶囊一起裁切。
- 价格区域为连续胶囊。Monitor Focus 覆盖 Symbol、Last、Chg%、ADR；非 Regular 的 Ext 也属于价格区域。Tags、量能与操作独立。Scan 保持自身数据列，使用相同模板，不为两种量能重排列。Holdings 的区域边界只在 [Schwab 持仓 UI](schwab.md#列与格式) 维护。
- 底色及文字始终表达当前实时状态。Blue Soft / Blue 对应上行关注／增强，Yellow Soft / Red Strong 对应回撤预警／紧急。强蓝、深红价格区域使用白字。Candidate Chg% 使用 Positive / Negative，强底色时继承白字。其他字段保持本色。
- 最新未读用价格胶囊两侧横向流动的渐变波浪表达。浅底上的上行关注用 Blue 与 White 的 68% 混色，上行增强用 Blue，回撤预警用 Yellow，回撤紧急用 Red Strong。深底使用对应方向的浅色波浪以保留对比。同方向的紧急未读与强底色同时存在时，波浪用 White。
- 整条使用一份长边渐变遮罩。当前 Web 波浪每 2.8s 平移一个周期。持续流动时，白色波浪的遮罩峰值与波浪层自身的不透明度均为 100%。其余波浪的遮罩峰值为 48%，波浪层自身的不透明度为 85%。遮罩均向内 6px 淡至透明，中央保留实时底色。外层胶囊自然裁切。音频每声通过同一入口触发一次短亮度脉冲，播放结束后保留流动波浪。
- 仅 symbol 主行承载提醒，section、Holdings 标题、Buy/Sold 明细及 Total 不聚合提醒。已读、期限与声音行为只在 [Alert](alert.md#统一未读提醒) 维护。
- Web 共用 `symbol-row.ts` 的 Grid 表头与主行，列配置指定字段、宽度和价格区边界。悬停、选中与提醒是独立绘制层，行及各字段坐标保持稳定。`attention.ts` 应用最新提醒及节拍。Chart 与行阴影分别由 `--panel-shadow` 和 `--row-shadow` 定义。原生端按平台适配绘制，保留上述语义。

## Logo / Icon

本章统一维护 Tag 图案、操作/状态图标和未来主站/应用 Logo 的当前要求。Android 原生 App 是后续确定目标，iOS 也可能接入；图形含义、配色和操作语义应可复用，平台绘制与交互方式分别实现。这里不维护废弃方案，也不定义 Tag 的判定条件；规则见 [list-design.md](list-design.md)。

### 通用原则

- 区分度优先，图案应让人迅速联想到形态或操作；使用有代表性的轮廓，避免装饰细节。Tag 是辅助信息，不能用大面积亮色背景干扰 Symbol、价格和 Growth。
- Tag、操作图标、品牌 Logo 属于不同用途，不强制共用尺寸或背景。小图形的可视尺寸与按钮的可操作区域分开管理。
- 每种图案保留明确含义；完整名称、操作说明和状态不能只靠图形或颜色表达。Web 为图标提供可访问名称，原生端按平台提供可触摸的查看方式。

### Tag 图案与配色

Tag 使用自定义纯线条轮廓，不含字母，不使用具象插画或外部图标库。同一形态可以绑定多个 Tag，通过线条颜色区分所关联的 MA。

| 稳定 Icon ID | 图形要求 |
| --- | --- |
| `surf` | 上方价格折线沿下方 MA 曲线运行；不是多条水波纹，MA 不必水平 |
| `bounce` | V 形价格反弹，与 MA 线形成清晰关系 |
| `prior-run` | 上升阶梯 steps |
| `orderly-pullback` | 下降阶梯 steps，不使用下降箭头 |
| `extended` | 单条加速增长曲线：起点低，前段平缓并向右延长，末段接近竖直上冲 |
| `broken` | 价格向下跌破 MA 线 |
| `under50` | 上方波浪水面、下方泳镜，表示价格仍在 SMA50 下方；默认使用 SMA50 红色 |
| `label` | 中性标签轮廓，作为未绑定专用图案的默认值 |

- 主景线条颜色和背景颜色可调。MA10 默认蓝 **#2962ff**，MA20 默认黄 **#e4b400**，MA50 默认红 **#e53935**，无 MA 关联默认中性 **#64748b**。例如 Surf-10 / Bounce-10 同为蓝线，Surf-20 为黄线；用户保存的颜色优先。颜色只用于展示。
- 背景可选全透明或极浅毛玻璃；默认极浅灰 **#e5e7eb** 毛玻璃胶囊，无 border。保持低 opacity，主景线条承担识别作用；平台不支持模糊时可呈现极浅灰。
- List 中图形容器高度为行字体的 **0.9 倍**，宽高比 **1.5**。当前 Web 字体 12px，对应高 **10.8px**、宽 **16.2px**。行内数量与列宽见 [List UI / 行与格式](#行与格式)。
- 每个新 Tag 都绑定图案与外观；可先用 `label`，以后更换。外观独立于名称、用途和条件，改名不重新推断已保存图案。新增专用图案时更新本表与实现，保持已有 Icon ID 的含义。
- Tag 编辑草稿提供 **Icon / Line color / Background style / Background color** 和实时 preview。与名称、用途、条件一起 Save / Cancel，不增加单独的保存流程。旧 Tag 仅在前端初始化缺失外观，下次偏好保存持久化，不因打开页面重写偏好。

### 操作与状态图标

以下为当前图形及对应含义；更换绘制方式不能改变行为。名单生命周期见 [list-design.md](list-design.md)，图表错误含义见 [Chart status](chart-ui.md#chart-status)。

| 场景 | 当前图形 | 含义 |
| --- | --- | --- |
| 各 List 置顶 | 向上箭头推至顶线，置顶后蓝色、改为向下取消箭头 | Pin / Unpin：仅改变当日显示位置，保留 section |
| Discover 行操作 | 轮廓垃圾桶 | Hide：人工屏蔽七个自然日 |
| Focus / Hidden 行操作 | 列表轮廓和向外箭头 | Release：移出 Focus 或结束人工屏蔽 |
| Focus / Holdings 自动报警 | 圆形按钮，启用时为铃铛，暂停时为红色斜杠铃铛，铃身轮廓在斜杠两侧留出细缝 | 仅在行选中、悬停或获得焦点时显示启用图案。暂停图案持续显示。两种状态共用一个位置 |
| Section 新增股票 / 新建 Tag | `+` | 按所在控件明确新增目标 |
| Section / Holdings / 交易明细 | 细线折角 `>`，展开时朝下。标题折角用 Ink，Symbol 明细折角小一档并向右移 3 px | 点击切换折叠状态 |
| Holdings 列排序 | 列名下的小三角 | 当前降序列，排序只改变显示 |
| Schwab 展开明细 | 灰色空心圆 / 实心圆 | 空心表示买入侧 Buy / Entry，实心表示卖出侧 Sold / Stop |
| Schwab 活动订单 | 红底圆形按钮内白色 `×` | 取消指定订单；Entry/Stop 的目标规则见 Schwab 账户与交易 |
| Trade Long / Short | 牛头 / 熊掌实心剪影 | 开多或加多 / 开空或加空 |
| Trade Reduce / Stop | Stack Push / Shield 线性轮廓 | 减仓或回补 / 保护已有仓位 |
| Trade 入场类型 | 无外框盾牌，实心开启、空心关闭 | 开启使用触发母单与保护子单，关闭使用 Market |
| Trade 数量锁定 | 股数旁的小锁 | 未成交母子单的股数只读 |
| Trade Auto | 浅灰圆形按钮内蓝色线性 `↺` | 恢复自动价或原单价 |
| Daily / Intraday | `↦` | Reset view & go to latest，重置本图；R 重置全部可见图，见 [Chart 交互](chart-ui.md#mouse-zoom-and-periods) |
| 局部 Warning | 轮廓圆圈内的 `!`，暖黄色 | 就地查看原因，交互见 [Warning](#warning) |

- 垃圾桶保持简单线性轮廓；当前 Web 行按钮为 **24×24px**，图形 **16×16px**，默认灰色，hover 时使用浅红背景与红色线条。键盘 focus 也可显示行操作。原生端需单独适配触摸操作区域与可见性。
- Schwab 展开明细圆点为 5px，使用 Muted 灰色。空心圆为 1px 轮廓和白色中心，实心圆使用 Muted 填充。圆点从可访问树隐藏。树线与缩进只维护在Schwab 账户与交易，不加入图标库或节点坐标计算。
- Schwab 订单取消复用 icon-button 圆形按钮，Red 背景、White 符号，hover 加深为 Red Strong；Web 圆底14px，内部为14px SVG中的对称交叉线，使用3px SVG描边，两条对角线的中心与圆心重合；使用flex居中和单元格垂直居中，不依赖文字字形基线。不增加文字按钮或图标库。
- Trade 四个主动作在文字左侧使用 13px 本地 SVG 遮罩，随文字着色。资源统一放在 [icons/trade](../ui/public/icons/trade/)，对应 `bull.svg`、`paw.svg`、[Tabler Stack Push](https://tabler.io/icons/icon/stack-push) 和 [Lucide Shield](https://lucide.dev/icons/shield)。Stack Push 轮廓放大至 1.25 倍抵消图形留白。数量锁定用 12px 线性小锁。
- Trade Auto 使用与动作等高的圆形 icon-button，16px 线性回转箭头 SVG 向右、向上各补偿 0.5px。保留英文可访问名称，不设置 title。
- Warning 感叹号复用同一极简轮廓：Web 图形 16×16px、1px 边框，边框 #b58722、文字 #a47614，圆角 50%。
- 置顶箭头位于原有行操作左侧，按钮之间留 **10px** 空隙；Web 置顶/垃圾桶按钮为 **24×24px**，图形 **16×16px**。未置顶时 hover/键盘 focus 可见，置顶后持续显示蓝色，并提供 Unpin 名称和 pressed 状态。
- 操作使用完整的英文说明和可访问名称，不能仅靠垃圾桶或 `+` 猜测结果。Tag 定义的 Delete 当前是文字按钮，与名单行的垃圾桶操作不同。

### Alert 图形

| 场景 / 稳定 Icon ID | 图形与颜色 | 含义 |
| --- | --- | --- |
| Chart Alert | 黑色 **#000000** 细水平线段虚线，右端小箭头进入价格轴：三角形左侧竖边与价格刻度标签左边缘对齐，向右延伸 **6px**；Triggered 时线条/右箭头灰色 **#9ca3af**；虚线统一见 [Chart UI](chart-ui.md#colors-margins-and-reference-lines) | Active / 已触发，生命周期以 alert.md 为准 |
| Alert 悬停控件 | 白底价格胶囊中心位于绘图区宽度约 **2/3** 处，**1px** 细边框、**11px / 400** 两位小数文字，圆角端部；Active 黑色、Triggered 灰色。鼠标为上下调整光标，不另画上下箭头；胶囊右端为黑色线性垃圾桶，不在价格轴绘制 Alert 数字标签 | 预览价格、拖动改价、删除该条 Alert |

Chart标记使用简单的应用层绘制，悬停胶囊使用少量应用层 DOM，视觉对照 TradingView macOS 客户端，不引入图标库、不修改 chart vendor。Alert 垃圾桶复用既有线性轮廓，但其含义是删除 Alert；名单垃圾桶表示移入 Hidden，Release 向外箭头表示释放归属，方向箭头表示加入 Focus；动作在 [List 交互](list-interactions.md) 维护。网页准确使用上述图形；声音由后台播放，状态和错误遵循 Alert 需求。各操作提供英文可访问名称，具体处理语义只在 [alert.md](alert.md) 维护。

Symbol 未读图形统一使用 [Symbol row template](#symbol-row-template)，与 Chart Alert 水平虚线是不同用途。

### 品牌与平台实现

- 品牌为 Torque（扭矩）。网页标签和 Safari 网页 App 使用 `Torque` 作为名称，图标用于浏览器标签和 Dock。工作区使用图表自身的表头。
- `ui/public/brand/torque.svg` 是透明矢量原稿，也是浏览器标签图标。`torque-transparent.png` 保留透明位图原稿。`torque-dock.png` 是 1024×1024 的纯白底 Dock 图标。蓝金主体保留原比例并水平居中，左右各留 32px，整体较垂直居中位置下移 48px。manifest 将此文件声明为 `maskable`，Safari 的触控图标声明共用此文件。
- 从本机 HTTP 服务在 Safari 里使用「添加到程序坞」。在现有 App 的「设置 → 通用」点击图标，选择 `torque-dock.png` 可手动更新 Dock 图标。通过「显示导航控制」控制窗口工具栏。独立窗口的名称也显示在该 App 激活时的 macOS 菜单栏中。
- 关闭图表供应商的画布 Logo；第三方 LICENSE/NOTICE 和 attribution 保留在独立静态 `/licenses.html` 页面。
- 当前 Web 的 Tag 图案与默认外观集中在 `ui/src/tag-appearance.ts`，列表和编辑 preview 共用；样式在 `ui/public/style.css`，行操作在 `ui/src/list.ts`，持仓图标在 `ui/src/schwab-holdings.ts`，图表按钮在 `ui/public/index.html`。保存字段契约见 [development.md](development.md)。
- SVG path、viewBox、CSS、blur 和 `title` 属于当前 Web 实现。迁移到原生端时复用图案含义、轮廓和已保存外观，按平台适配密度与触摸交互；不把 Web px、DOM 或 hover 当成原生端实现契约。

## List UI

本章是唯一当前 List UI 规范，覆盖 Scan、Monitor 和 Review 的名单；独立持仓表只在 [Schwab 持仓 UI](schwab.md) 维护。名单分类与生命周期见 [list-design.md](list-design.md)，导航、移动、搜索和操作反馈只在 [List 交互](list-interactions.md) 维护；显示、筛选和格式化不改变名单归属或行情订阅。

### 宽度与视觉

- List 默认宽度和可拖动下限取工具栏、当前名单及可见 Holdings 所需宽度的最大值，再留 **16px** 余量。列间距为 **12px**。余下空间由可见图表等分，每图至少 **320px**。Monitor 双图均至少 **540px**，以容纳 Intraday 交易票据。窗口窄于所需宽度时，工作区横向滚动。
- Monitor 的 Focus 和 Holdings 均按 Regular 与非 Regular 两套列所需宽度的较大值预留空间。开收盘由服务端交易日历切换列显隐。启用盘中状态时，从进入 Monitor 起就为状态列预留宽度。Holdings 长数值或展开明细可增宽，所需宽度保留至离开 Monitor。
- 图表之间保留 12px 间距，图表组与 List 之间共用一个 12px 分隔条。拖动时各图等宽。打开页面、切模式或双击分隔条回到按内容计算的默认宽度。
- 三种模式复用同一个 List 顶栏与分界线，分界高度与图表共用。Search 在模式区与右侧时钟区之间，左侧间距是右侧的两倍，右侧至少留 16 px。输入区宽 112–144 px，使用灰色放大镜和单条灰色底线，聚焦时保留同一外观及文字光标。Scan 和 Review 在顶栏与原有导航之间留白，Monitor 在顶栏下排列 Holdings 标题和列名。Scan 和 Monitor 的观察名单列头固定在各自滚动区顶部。见 [Chart UI](chart-ui.md#headers-and-information)。
- ET 时钟位于 List 右上角，与模式按钮同排居中。使用 12px、26px 行高和右侧 12px 内距。Scan 和 Monitor 使用 view.server_time，Review 使用本机时间。
- 名单按钮、组标题与 Holdings 的计数使用独立的 10 px 黑色常规字。Scan 结果数紧跟等宽模式按钮，Monitor Focus 结果数紧跟 Symbol 列头。Filter 条件数继承 Filter 按钮的字号和颜色。

### 展示范围与控件

| 模式 | 名单 | 数据与控件 |
| --- | --- | --- |
| Scan | Discover / Focus / Excluded 三个入口 | 本地 Massive Daily、日期、Refresh、RFL 排序、名单操作、Tag/Filter |
| Monitor | 上卡为模式工具栏和 Holdings，下卡为 Focus | 实时 Daily/Intraday、Search、名单行操作 |
| Review | Trades / Focus | 独立就绪的历史双图、Search、Refresh。见 [Review](review.md) |

- Scan 顶部分界线上方的末行左侧为 Discover / Focus / Excluded，右侧为透明背景的日期下拉与 Refresh。日期文本用与 Tag 一致的小号中性灰，日期和 RFL 下拉共用小 V 指示。准备阶段在中部显示。分界线下方依次为 Filter/Tag 工具栏、可展开的编辑区及列头。
- Review 的 Refresh 左侧沿用 Scan 的日期文字样式，显示最近一次成功同步成交的日期。分界线下直接显示分组，省去单列的 Symbol 列头及其横线。
- Discover 与全部 Excluded 仅 Scan 展示本地 Massive Daily；明确加入 Focus 后开始实时监控。
- Scan 与 Monitor 按账户屏蔽名单统一处理可见计数、筛选、搜索、导航和单只操作。符合[清仓回归 Focus](list-design.md#清仓回归-focus)规则的股票可与 Holdings 灰行同时显示。
- 同 ticker 的 Holdings 仍为独立实时选择。WS 选择携带 `source=holdings` 或 `source=watchlist`；名单刷新、折叠和筛选不得抢走已选持仓的图表。
- 切换模式同步已打开客户端的展示，后台 Focus 行情和账户刷新持续运行。合成 Scan 标记 MOCK，独立模拟器标记 SIM。
- 历史 Scan 与有界 `--symbols` 会话禁用名单编辑；模拟器只修改临时 workspace。

### 行与格式

| 模式 | 列 |
| --- | --- |
| Scan | Symbol / Price / ADR20 / MDV20 / RFL 排序 / Tags / 行操作 |
| Monitor | Symbol / Last / Chg% / Ext（仅非 regular）/ Tags / 行操作 |
| Review | Symbol |

- 同 ticker 只有一行，固定行高 **28px**，主体数据列保持同一水平行；Scan Growth、Tags 与行操作不换行、不增加副标题。
- **仅 Scan** 的 Growth 数据列以排序下拉作为列头，显示当前 **RFL 1M / RFL 3M / RFL 6M / Default order**。控件沿用列名的字体与颜色，无背景或边框，右侧使用黑色向下折号。没有独立排序工具行。
- 该列始终依次显示 **1m / 3m / 6m** 三个值，不随所选排序改变顺序，不显示周期 key。三个等宽子列右对齐，以浅色竖线分隔，所有数据行的竖线位置一致。原始 `rfl=(close/low-1)×100`：小于 100 显示最多一位小数的百分比、去掉 `.0`；大于等于 100 显示 `(1+rfl/100)`，保留一位小数和小写 `x`。例如 `65%`、`12.3%`、100% 显示 `2.0x`、130% 显示 `2.3x`。空值和非有限值显示 `—`；只改变显示，不改变原始数据、排序和筛选。
- Scan 与 Monitor 共用 Tags 弹性列宽，最小 **80px**，伸展权重 **0.45fr**。列头留空。按规则结果顺序靠左平铺前四个只读图标，图标间隔 **3px**，距列左缘 **4px**。每行首个图标对齐，Ext 与首个图标之间留 **16px**。无 Tag 时留空。图标提供可访问名称，行内仅显示图标。图案、尺寸与配色见 [Logo / Icon](#logo--icon)。
- NEW 使用 Symbol 旁的小标记，颜色与 EMA10 一致为蓝色 **#2962ff**。ticker 不显示 `.US`。不显示成员勾选框。
- Scan Price 是完成日收盘价，ADR20/MDV20 用共用日线定义。Monitor Last 是 Regular 价格，Chg% 使用前一完成交易日 Regular 收盘价。Focus 和 Holdings 的 Ext 使用更新的扩展时段报价相对 Regular 收盘价，保留两位小数。缺数据或显示精度下为 0.00% 时留空。Regular 时段隐藏整列，时段由服务端交易日历决定。
- 选中、hover 与价格区域外观共用 [Symbol row template](#symbol-row-template)。行操作在选中、悬停或获得焦点时可见，已置顶和已暂停自动报警的按钮持续显示。报价更新保留行结构，仅刷新值。

### Section、顺序与选择

- Discover/Focus 按保存的 **Setup** Tag 顺序分组，最后是 Unclassified；Excluded 固定 **In 14 Days / Broken / Extended / Under-50 / Hidden**；前四类为当天候选的计算结果，仅 Hidden 保存人工屏蔽。一只股票可有多个 Tag、一个主 section。
- 置顶是独立显示状态，不是 Tag 定义或 section：每个 List 的 Pinned 区域位于该 List 所有 section 之前，支持多个 ticker；原 section 内不重复显示。取消置顶回到仍属的 section 与其原有顺序。置顶遵循 Filter 和持仓屏蔽。Scan/Monitor 共用保存顺序，置顶区可拖动及 Shift+上下重排，不受 RFL 排序影响。Monitor 只展示 Focus 的置顶区。
- 三个模式共用 Section 和 Holdings 的标题样式。悬停底色左端以直角贴齐名单面板左缘，右端以半圆收尾。标题和明细折角共用左侧列，明细折角略靠右。标题文字、Symbol 文字及没有明细的行保持同一起点。Section 以标题行和间距区分。
- Review Trades 的明细折角随该行的鼠标悬停显示，整块按钮始终可点。键盘导航隐藏悬停效果。
- Scan 与 Monitor 的折叠状态独立。非搜索状态 setup 空组也显示；搜索只显示有结果的组。
- 新进入 section 的成员放**队首**，留在同组的成员保留人工顺序。人工主 section 仅当天有效，名单归属和保存顺序按 List 设计执行。
- Default order 下，允许在 Discover/Focus setup 组内及组间拖动。落点显示行前/行后线；落在组头或空组插入队首。筛选/搜索可见行作为完整组顺序的锚点，松手立即保存。
- RFL1M/3M/6M 排序仅改变显示，禁用 Scan 普通 section 人工重排；Excluded 普通分组由规则决定，不提供人工排序。置顶区顺序独立。
- 点击、键盘导航、置顶/移动后的选择处理见 [List 交互](list-interactions.md)，不在本文件重复维护。

### Tag 与 Filter 编辑

- Scan 工具栏依次为 Filters 及条件数、保存的 Tags 和新增按钮。Filters 和 Tags 使用小号字，默认 Tag Neutral，Filters 展开或 Tag 选中时使用 Ink。Tag 单行排列，加号固定在右侧。Setup Tags 在前，Label 居中，Earnings/Extended/Broken/Under-50 在后。工具栏下方留 6 px，Filter 按钮展开编辑区。
- Tag 筛选和草稿只属于当前 Scan 会话，切出 Scan 即清空。保存的 Tag 定义继续用于名单分类。36 字段目录包含 MA arrangement、atomic feature 和 Earnings。Price、ADR20、MDV20 基础门槛只在 config/scan.json 配置。编辑器用 CSS 两列 columns，保持每组完整。
- 数值条件支持 Any / ≥ / ≤ / range；不同条件 AND，分类多选 OR。缺失值匹配 Any 或显式 Missing。Filter 不移动名单、不改变订阅，被筛掉的成员保留底层归属。
- Tag 用途固定为 Setup / Earnings（显示In 14 Days）/ Extended / Broken / Under-50 / Label，与名称独立；Setup 提供潜力 section，其余按 List 设计处理。Tag 名称唯一，可保存零到十个；选择按钮点击一次选中，再点击取消。没有选择时不应用保存 Tag 筛选。
- 新建克隆当前草稿条件，用途默认 Setup；未选 Tag 时从空条件编辑，可保存为新命名 Tag。条件编辑即时预览；Save 保存并折叠，Cancel 恢复。未保存时切 Tag 需明确丢弃，保存失败保留草稿；名单/排序偏好写入不得覆盖未保存的 Filter 草稿。
- Tag 外观编辑遵循 [Logo / Icon](#logo--icon)，与本章同一份 Tag 草稿一起保存或恢复；外观编辑继续使用已保存条件下的匹配结果。
- 已保存 Tag 的筛选使用规则结果和保存的条件。条件有改动时，预览按草稿条件判断。保存规则由后端重评已有本地数据，UI 筛选不触发下载。

### 名单行操作

- 行操作直接针对该行。Focus 在 Scan 和 Monitor 都预留 Pin/Unpin、Release 及暂停自动报警三个圆形按钮。Discover 与 Excluded 按归属提供 Add to Focus、Hide 或 Release。图形见 [Logo / Icon](#logo--icon)，语义见 [List 交互](list-interactions.md)。
- 保存失败显示简短行内错误；未列入自动下一只白名单的外部更新、Filter、拖动等保持既有选择规则。

### Search 与 Add

见 [List 交互 / Search 与 Add](list-interactions.md#search-与-add)。加号沿用本文件 Logo / Icon 的共用样式。

### 独立 Holdings 入口

Monitor 上卡包含共用顶栏和可折叠 Holdings，下卡在 Focus 表头上方留 12 px。Holdings 字段、订单明细、Total 和折叠见 [Schwab 持仓 UI](schwab.md#持仓布局选择与自然宽度)。

### Scan 日期与准备状态

- Scan 使用截至所选日的完成 Daily，Focus 也用同一来源，无活跃 candle 或 Intraday，最新日仅叠加Longbridge最新报价的一个价格轴标签（含Overnight），历史日隐藏。图表显示所选日期；正常时隐藏独立准备状态，不重复显示 Ready 日期或完成时间。

- Monitor双图在最新报价来自扩展时段时显示价格轴标签，Regular使用图表candle价格；缺少新报价保留最后值。外观及刷新规则见Chart UI，数据范围见Longbridge说明。
- 日期下拉仅列已生成日。Refresh 补齐并打开最新可用日。自动完成保留历史选择和展示模式，手动 Refresh 按 [List 每日规则](list-design.md#每日规则) 清理人工状态并重新分类。配置变更和指定日重算由 CLI 处理。
- 未就绪或处理中，在名单切换与日期之间显示目标日期和阶段，例如 Downloading daily / Updating splits / Building daily bars / Building features。进行中使用无底色的不定进度线，结束后恢复实线。失败原因胶囊位于日期与 Refresh 左侧的同一行。准备中可看旧日期和切换模式，Refresh 禁用重复操作。
- 实时报价故障按 [Warning](#warning) 展示；本地日 K 和 Scan 准备状态独立。有效价格轴标签的外观见 [Chart UI](chart-ui.md#colors-margins-and-reference-lines)。

## Data and simulator boundaries

- One same-origin WebSocket carries initial/selection/reconnect snapshots and subsequent updates. HTTP serves assets, universe and read-only diagnostics; POST /v1/list performs edits. POST /v1/mode, /v1/scan and /v1/preferences handle mode, generation/date and saved Tags. Independent list messages refresh membership even without chart selection. A chart GET must not change selection priority.
- Chart context checks, local/derived history and status boundaries follow [Chart UI](chart-ui.md#data-boundaries).
- Monitor closed-bar refresh continuity and Vol readout semantics follow [Chart UI](chart-ui.md#headers-and-information) and [Mouse, zoom and periods](chart-ui.md#mouse-zoom-and-periods).
- Simulator uses the same UI, scheduler and validation against temporary data with an instance exchange clock. It never reads credentials or falls back to a broker. SIM and MOCK are offline fixtures, not live evidence.

## Checks

Run `npm run build --prefix ui` after TypeScript edits and only the related offline checks. Validate affected layout, List interactions or chart gestures; do not broaden to a live/full workflow without authorization. Record coverage and limitations in [validation.md](validation.md).

### Intraday State 图形与颜色

价格、量能与未读的共同外观只在 [Symbol row template](#symbol-row-template) 与 [Color palette](#color-palette) 维护；业务阈值见 [Intraday State](intraday-state.md)。ADR以↑/↓加倍数表达方向，tooltip保留两项数值。量能以 Volume Base / Low / Medium / High 表示等级，普通至二级文字用 Volume High，三级用 White，不与价格方向混色。

## Monitor UI

Monitor 整合 Longbridge 双图与 Schwab 持仓、提醒和交易。Holdings 复用 Symbol row template、palette 和右侧自动提醒控件。Holdings 标题提供 Fills 浮窗入口，净值旁显示账户连接状态。回执和成交在右上角覆盖显示，见 [Trade Feedback](schwab.md#trade-feedback)。账户字段、主行标记、展开树及交易交互只在 [Schwab 账户与交易](schwab.md) 维护。

### Trade 图形

BUY、BUY_TO_COVER 使用 Blue，SELL_SHORT、SELL 使用 Red。保护线按实际平仓方向着色。已确认的活动挂单使用实线。待提交的新单草稿和未确认的改价使用长虚线，线段 12 CSS px，间隔 6 CSS px。改回挂单原价或退出改单时恢复实线。Send 成功的挂单以确认价显示为实线，线型取决于编辑确认状态。Buy Market 和 Sell Market 各自预览只读的蓝色 Ask 或红色 Bid，报价缺失时对应参考线留空。Daily 和 Intraday 在 K 线及指标下方用公开 primitive 的 bottom 层绘制，常态线宽一个物理像素，双图选中线宽 0.8 CSS px，颜色与虚实不变。右轴原生标签只显示价格。编辑见[交易线编辑](schwab.md#交易线编辑)。命中可编辑线后可上下拖动，重合的可编辑线可点击轮换。Alert 与 Trade 共用坐标、命中范围和横线 renderer，各自处理编辑与提交。报价来源见 [Schwab 交易区](schwab.md#交易区与图上操作)。

交易区报价突出价差百分比，右侧同列蓝色 Ask / 红色 Bid，绝对差灰色；百分比宽价差时主红粗体。Long 使用蓝色，Short 使用红色。Reduce 和持仓 Stop 未选时为中性，选中时平多为红、平空为蓝。四个独立胶囊常态浅灰，选中时用方向色浅底和细轮廓。预设采用中性选中底色。入场 Stop 开关复用持仓 Stop 的盾牌路径。开启时以 60% 保护单方向色混合 40% Muted 灰，描边和填充同色且不透明。Long 卖出保护用红色，Short 回补保护用蓝色。关闭时只留灰色描边。下方持仓 Stop 保留图标和文字。可用的 Send 采用周期选中项的深石墨色底和白字。控件位置见 [Trade ticket](chart-ui.md#trade-ticket)。

Schwab 增加 Days/Sold 主列，Sold百分比在Symbol与Net Liq之间使用小号灰字、不显示列名；逐笔明细使用平级树线，树干对齐symbol首字母中心，数量与Sold百分比对齐，灰色日期与P/L Day列右对齐，沿用 Holdings 单行行高和财务列对齐；NEW取当天实际买入，Entry/NEW 使用小号 symbol-flag；取消按钮沿用红底白色 ×。具体几何只在 [Chart UI](chart-ui.md#trade-ticket) 维护，策略、字段和 Send 语义只在 [Schwab 账户与交易](schwab.md) 维护。
