# 共享界面与视觉语义

- **Frontend** `ui/src/layout.ts` · `ui/src/symbol-row.ts` · `ui/src/palette.ts` · `ui/src/attention.ts` · `ui/src/warnings.ts` · `ui/src/types.ts` · `ui/public/style.css` · `ui/public/index.html`
- **Verify** `ui/tests/list-interactions.test.mjs` · `ui/tests/chart.test.mjs`

## Layout

产品 UI 文案用英文。

- Scan, Monitor and Review have Daily, Intraday and List panels. Mock and symbol-limited Scan hide Intraday. Panel width rules are defined once in **List UI / 宽度与视觉** below.
- The horizontal rule below the Chart and List headers aligns across modes. Chart headers follow [Chart UI](chart-engine.md#headers-and-information). Browser and Dock branding follow [Logo / Icon](#品牌与平台实现).
- White floating cards with generous corners on a neutral background. Black header/column rules and divider handles; internal chart panes follow [Chart UI](chart-engine.md#colors-margins-and-reference-lines).
- The period selector, price-session labels and resize handles use pills.

## 金额格式

- 前端美元金额统一省略 `$`，包括名单、交易和持仓界面、图表坐标轴、十字线标签及 tooltip。
- MDV20 在 Scan 列表和 Daily 图表使用 `K/M/B` 等紧凑单位，四舍五入至整数。Dollar Vol 使用相同单位，固定一位小数。精度只作用于显示。

## Warning

- 直接影响看盘或交易的故障显示英文原因胶囊，例如 `Longbridge disconnected`、`Daily download failed`、`Order result unknown`。胶囊用白底、统一圆角和红色外阴影。Holdings 授权失效使用 [Re-authorize](../domains/holdings.md#重新授权) 操作胶囊。全局连接与独立的 Alert 故障在 [Daily 表头](chart-engine.md#chart-status) 显示，同一断线不逐股重复。Scan、Holdings 和 Trade 在各自控件旁显示，使用对应区域的现有布局。普通操作失败继续使用操作附近的文字反馈。
- 可局部容忍的问题使用暖黄色轮廓圆形 `!`，如单股报价不可用、选中周期的历史回补或实时 K 线故障、已过刷新周期的附加资料。名单与 Holdings 的报价图标在 Symbol 旁独立点击。正常准备、休市、无新成交、孤立历史拒收行和 OHLC 对比日志无需图标。
- Web 悬浮满 400ms、单击、轻触或键盘聚焦可在图标旁展开原因，后三种方式立即显示。鼠标离开图标和胶囊 100ms 后收起，键盘失焦、Esc 或触屏点外侧收起。状态恢复时立即移除当前提示，点击图标不切换选股。

## Symbol row template

背景与设计哲学：在有限行高中突出 Symbol、价格和有效提醒，减少无效数字与装饰。Chart 采用大圆角容器，名单采用胶囊；共用颜色与轻阴影语言，按信息密度调整阴影强度。行的选择、实时价格状态、最新未读报警分别表达，不增加新的选中模式或点击区域。

- Focus、Holdings、Discover、Excluded 共用左右留白、Symbol 文字起点和整行边界。灰色悬停底与黑色选中轮廓使用同一行壳，文字起点独立于胶囊边界。方向键选股由整行接收键盘焦点，选中轮廓同时表示行焦点。Tab 聚焦操作按钮时使用按钮焦点提示。键盘选股时暂停鼠标悬停外观，鼠标移动或按下后恢复。
- Web 行高 28 px。价格胶囊左端、上、下内缩 3 px，右端由列定义划定。末位铃铛为 24 px 点击区和 22 px 可见圆面。价格胶囊的左端和铃铛圆面分别与外框对应端同心。1 px 选中描边内侧各留约 2 px。行位置和尺寸由 Grid 布局确定，状态和波浪随价格胶囊一起裁切。
- 价格区域为连续胶囊。Monitor Focus 覆盖 Symbol、Last、Chg%、ADR；非 Regular 的 Ext 也属于价格区域。Tags、量能与操作独立。Scan 保持自身数据列，使用相同模板，不为两种量能重排列。Holdings 的区域边界只在 [Schwab 持仓 UI](../domains/holdings.md#账户字段与持仓表) 维护。
- 底色及文字始终表达当前实时状态。Blue Soft / Blue 对应上行关注／增强，Yellow Soft / Red Strong 对应回撤预警／紧急。强蓝、深红价格区域使用白字。Candidate Chg% 使用 Positive / Negative，强底色时继承白字。其他字段保持本色。
- 最新未读用价格胶囊两侧横向流动的渐变波浪表达。浅底上的上行关注用 Blue 与 White 的 68% 混色，上行增强用 Blue，回撤预警用 Yellow，回撤紧急用 Red Strong。深底使用对应方向的浅色波浪以保留对比。同方向的紧急未读与强底色同时存在时，波浪用 White。
- 整条使用一份长边渐变遮罩。当前 Web 波浪每 2.8s 平移一个周期。持续流动时，白色波浪的遮罩峰值与波浪层自身的不透明度均为 100%。其余波浪的遮罩峰值为 48%，波浪层自身的不透明度为 85%。遮罩均向内 6px 淡至透明，中央保留实时底色。外层胶囊自然裁切。音频每声通过同一入口触发一次短亮度脉冲，播放结束后保留流动波浪。
- 仅 symbol 主行承载提醒，section、Holdings 标题、Buy/Sold 明细及 Total 不聚合提醒。已读、期限与声音行为只在 [Alert](../domains/alerts.md#统一未读提醒) 维护。
- Web 共用 `symbol-row.ts` 的 Grid 表头与主行，`board.listColumns` 等列配置指定字段、宽度和价格区边界。悬停、选中与提醒是独立绘制层，行及各字段坐标保持稳定。`attention.ts` 应用最新提醒及节拍。Chart 与行阴影分别由 `--panel-shadow` 和 `--row-shadow` 定义。原生端按平台适配绘制，保留上述语义。

## List UI

### 宽度与视觉

- List 默认宽度和可拖动下限取工具栏、当前名单及可见 Holdings 所需宽度的最大值，再留 **16px** 余量。列间距为 **12px**。余下空间由可见图表等分，每图至少 **320px**。Monitor 双图均至少 **540px**，以容纳 Intraday 交易票据。窗口窄于所需宽度时，工作区横向滚动。
- Monitor 的 Focus 和 Holdings 均按 Regular 与非 Regular 两套列所需宽度的较大值预留空间。开收盘由服务端交易日历切换列显隐。启用盘中状态时，从进入 Monitor 起就为状态列预留宽度。Holdings 长数值或展开明细可增宽，所需宽度保留至离开 Monitor。
- 图表之间保留 12px 间距，图表组与 List 之间共用一个 12px 分隔条。拖动时各图等宽。打开页面、切模式或双击分隔条回到按内容计算的默认宽度。
- 三种模式复用同一个 List 顶栏与分界线，分界高度与图表共用。Search 在模式区与右侧时钟区之间，左侧间距是右侧的两倍，右侧至少留 16 px。输入区宽 112–144 px，使用灰色放大镜和单条灰色底线，聚焦时保留同一外观及文字光标。Scan 和 Review 在顶栏与原有导航之间留白，Monitor 在顶栏下排列 Holdings 标题和列名。Scan 和 Monitor 的观察名单列头固定在各自滚动区顶部。见 [Chart UI](chart-engine.md#headers-and-information)。
- ET 时钟位于 List 右上角，与模式按钮同排居中。使用 12px、26px 行高和右侧 12px 内距。Scan 和 Monitor 使用 view.server_time，Review 使用本机时间。
- 名单按钮、组标题与 Holdings 的计数使用独立的 10 px 黑色常规字。Scan 结果数紧跟等宽模式按钮，Monitor Focus 结果数紧跟 Symbol 列头。Filter 条件数继承 Filter 按钮的字号和颜色。

## 模式布局

| 模式 | 名单 | 数据与控件 |
| --- | --- | --- |
| Scan | Discover / Research / Focus / Excluded | 本地 Massive Daily、Alpaca 日内、日期、Refresh、RFL 排序、名单操作、Tag/Filter |
| Monitor | 上卡为模式工具栏和 Holdings，下卡为 Focus | 实时 Daily/Intraday、Search、名单行操作 |
| Review | Trades / Focus | 独立就绪的历史双图、Search、Refresh。见 [Review](../domains/review.md) |

- [Research](../domains/watchlist.md#research) 用目标日、来源发布时间（ET）、覆盖和屏蔽数量替换筛选区。From GPT、From Gemini 分组，角标统计可见来源行数。沿用 Symbol 行宽，Setup 与 List 占用 RFL 与 Tag 列，显示形态、归属或冲突原因。折角展开依据、反证、开盘撤销、确认、失效、到期和批次。控件为英文，研究内容保留原文。

- 三个模式共用 Section 和 Holdings 的标题样式。悬停底色左端以直角贴齐名单面板左缘，右端以半圆收尾。标题和明细折角共用左侧列，明细折角略靠右。标题文字、Symbol 文字及没有明细的行保持同一起点。Section 以标题行和间距区分。

### 行与格式

| 模式 | 列 |
| --- | --- |
| Scan | Symbol / Price / ADR20 / MDV20 / RFL 排序 / Tags / 行操作 |
| Monitor | Symbol / Last / Chg% / Ext（仅非 regular）/ Tags / 行操作 |
| Review | Symbol |

- 常规名单同 ticker 只有一行，固定行高 **28px**，主体数据列保持同一水平行；Scan Growth、Tags 与行操作不换行、不增加副标题。
- **仅 Scan** 的 Growth 数据列以排序下拉作为列头，显示当前 **RFL 1M / RFL 3M / RFL 6M / Default order**。控件沿用列名的字体与颜色，无背景或边框，右侧使用黑色向下折号。没有独立排序工具行。
- 该列始终依次显示 **1m / 3m / 6m** 三个值，不随所选排序改变顺序，不显示周期 key。三个等宽子列右对齐，以浅色竖线分隔，所有数据行的竖线位置一致。原始 `rfl=(close/low-1)×100`：小于 100 显示最多一位小数的百分比、去掉 `.0`；大于等于 100 显示 `(1+rfl/100)`，保留一位小数和小写 `x`。例如 `65%`、`12.3%`、100% 显示 `2.0x`、130% 显示 `2.3x`。空值和非有限值显示 `—`；只改变显示，不改变原始数据、排序和筛选。
- Scan 与 Monitor 共用 Tags 弹性列宽，最小 **80px**，伸展权重 **0.45fr**。列头留空。按规则结果顺序靠左平铺前四个只读图标，图标间隔 **3px**，距列左缘 **4px**。每行首个图标对齐，Ext 与首个图标之间留 **16px**。无 Tag 时留空。图标提供可访问名称，行内仅显示图标。图案、尺寸与配色见 [Logo / Icon](#logo--icon)。
- NEW 使用 Symbol 旁的小标记，颜色与 EMA10 一致为蓝色。ticker 不显示 `.US`。不显示成员勾选框。
- Scan Price 是完成日收盘价，ADR20/MDV20 用共用日线定义。Monitor Last 是 Regular 价格，Chg% 使用前一完成交易日 Regular 收盘价。Focus 和 Holdings 的 Ext 使用更新的扩展时段报价相对 Regular 收盘价，保留两位小数。缺数据或显示精度下为 0.00% 时留空。Regular 时段隐藏整列，时段由服务端交易日历决定。
- 选中、hover 与价格区域外观共用 [Symbol row template](#symbol-row-template)。行操作在选中、悬停或获得焦点时可见，已置顶和已暂停自动报警的按钮持续显示。报价更新保留行结构，仅刷新值。

## Color palette

代码的唯一默认色值来源为 `ui/src/palette.ts`，Chart、Tag 默认值与 Symbol 模板直接复用，`installPalette()` 将同一份值安装为 `--color-*` CSS 变量。颜色对应的业务条件仍由各模块唯一需求文档维护。

| 名称 | 当前用途 |
| --- | --- |
| Blue / 主蓝 | EMA10、Schwab Live 状态点、5D Avg 超均值强调、MA10 Tag、NEW、上行增强底色 |
| Blue Soft / 浅蓝 | 上行关注底色 |
| Yellow / 主黄 | EMA20、MA20 Tag、Pre 价格标签 |
| Yellow Text / 黄文字 | Chart EMA20 图例文字；比主黄深 |
| Yellow Soft / 浅黄 | 回撤预警底色 |
| Red / 主红 | SMA50 / SMA65、MA50 Tag、近期待发布财报 |
| Red Strong / 深红 | 回撤紧急底色、Alert 错误文字 |
| Positive / 上涨文字 | Holdings 正向涨跌及盈亏数字 |
| Negative / 下跌文字 | Holdings 负向涨跌及盈亏数字 |
| Candle Up / 上涨柱 | 上涨 K 线与成交量柱；现有 CSS 变量 `--up` |
| Candle Down / 下跌柱 | 下跌 K 线与成交量柱；现有 CSS 变量 `--down` |
| Tag Neutral / 中性线条 | 无 MA 关联的默认 Tag 线条、近期已发布财报、纯 Entry 的常态 ticker |
| Volume Base / 量能普通 | 普通量能 Badge 底色 |
| Volume Low / 量能一级 | 一级量能底色，也用于默认 Tag 毛玻璃底色 |
| Volume Medium / 量能二级 | 二级量能底色 |
| Volume High / 量能三级 | 三级量能底色、普通至二级量能文字 |
| Ink / 黑 | 选中轮廓、Active Alert 线、Overnight 价格标签 |
| White / 白 | 卡片底色、强状态底色上的文字 |
| Muted / 已触发灰 | Triggered Alert 线与操作控件 |
| Pane Divider / 分隔线灰 | Chart pane 分界线和 Holdings Total 上沿 |

“亮蓝”目前就是 Blue，没有独立的第二个高饱和蓝。主红、回撤深红、下跌文字红和下跌柱红是不同用途；讨论改色时使用上表的完整名字。涨跌文字在强蓝/深红状态底色上沿用白字，不能强行保留红绿而降低可读性。用户保存的 Tag 自定义颜色优先于默认值。

## Logo / Icon

共用图标在本页维护。业务图形见 [Tag](../domains/filters.md#tag-图案与配色)、[持仓](../domains/holdings.md#持仓图标)、[交易](../domains/orders.md#交易控件)、[Alert](../domains/alerts.md#alert-图形)。

### 通用原则

- 区分度优先，图案应让人迅速联想到形态或操作；使用有代表性的轮廓，避免装饰细节。Tag 是辅助信息，不能用大面积亮色背景干扰 Symbol、价格和 Growth。
- Tag、操作图标、品牌 Logo 属于不同用途，不强制共用尺寸或背景。小图形的可视尺寸与按钮的可操作区域分开管理。
- 每种图案保留明确含义；完整名称、操作说明和状态不能只靠图形或颜色表达。Web 为图标提供可访问名称，原生端按平台提供可触摸的查看方式。

### 操作与状态图标

以下为当前图形及对应含义；更换绘制方式不能改变行为。名单生命周期见 [watchlist.md](../domains/watchlist.md)，图表错误含义见 [Chart status](chart-engine.md#chart-status)。

| 场景 | 当前图形 | 含义 |
| --- | --- | --- |
| 各 List 置顶 | 向上箭头推至顶线，置顶后蓝色、改为向下取消箭头 | Pin / Unpin：仅改变当日显示位置，保留 section |
| Discover 行操作 | 轮廓垃圾桶 | Hide：人工屏蔽七个自然日 |
| Focus / Hidden 行操作 | 列表轮廓和向外箭头 | Release：移出 Focus 或结束人工屏蔽 |
| Focus / Holdings 自动报警 | 圆形按钮，启用时为铃铛，暂停时为红色斜杠铃铛，铃身轮廓在斜杠两侧留出细缝 | 仅在行选中、悬停或获得焦点时显示启用图案。暂停图案持续显示。两种状态共用一个位置 |
| Section 新增股票 / 新建 Tag | `+` | 按所在控件明确新增目标 |
| Section / Holdings / 交易明细 | 细线折角 `>`，展开时朝下。标题折角用 Ink，Symbol 明细折角小一档并向右移 3 px | 点击切换折叠状态 |
| Daily / Intraday | `↦` | Reset view & go to latest，重置本图；R 重置全部可见图，见 [Chart 交互](chart-engine.md#mouse-zoom-and-periods) |
| 局部 Warning | 轮廓圆圈内的 `!`，暖黄色 | 就地查看原因，交互见 [Warning](#warning) |

- 垃圾桶保持简单线性轮廓；当前 Web 行按钮为 **24×24px**，图形 **16×16px**，默认灰色，hover 时使用浅红背景与红色线条。键盘 focus 也可显示行操作。原生端需单独适配触摸操作区域与可见性。
- Warning 感叹号复用同一极简轮廓：Web 图形 16×16px、1px 边框，边框 #b58722、文字 #a47614，圆角 50%。
- 置顶箭头位于原有行操作左侧，按钮之间留 **10px** 空隙；Web 置顶/垃圾桶按钮为 **24×24px**，图形 **16×16px**。未置顶时 hover/键盘 focus 可见，置顶后持续显示蓝色，并提供 Unpin 名称和 pressed 状态。
- 操作使用完整的英文说明和可访问名称，不能仅靠垃圾桶或 `+` 猜测结果。Tag 定义的 Delete 当前是文字按钮，与名单行的垃圾桶操作不同。

### 品牌与平台实现

- 品牌为 Torque（扭矩）。网页标签和 Safari 网页 App 使用 `Torque` 作为名称，图标用于浏览器标签和 Dock。工作区使用图表自身的表头。
- `ui/public/brand/torque.svg` 是透明矢量原稿，也是浏览器标签图标。`torque-transparent.png` 保留透明位图原稿。`torque-dock.png` 是 1024×1024 的纯白底 Dock 图标。蓝金主体保留原比例并水平居中，左右各留 32px，整体较垂直居中位置下移 48px。manifest 将此文件声明为 `maskable`，Safari 的触控图标声明共用此文件。
- 从本机 HTTP 服务在 Safari 里使用「添加到程序坞」。在现有 App 的「设置 → 通用」点击图标，选择 `torque-dock.png` 可手动更新 Dock 图标。通过「显示导航控制」控制窗口工具栏。独立窗口的名称也显示在该 App 激活时的 macOS 菜单栏中。
- 关闭图表供应商的画布 Logo；第三方 LICENSE/NOTICE 和 attribution 保留在独立静态 `/licenses.html` 页面。
- 当前 Web 的 Tag 图案与默认外观集中在 `ui/src/tag-appearance.ts`，列表和编辑 preview 共用；样式在 `ui/public/style.css`，行操作在 `ui/src/list.ts`，持仓图标在 `ui/src/schwab-holdings.ts`，图表按钮在 `ui/public/index.html`。保存字段契约见[筛选与保存](../domains/filters.md#保存契约)。
- SVG path、viewBox、CSS、blur 和 `title` 属于当前 Web 实现。Android 为后续目标，iOS 可选。迁移到原生端时复用图案含义、轮廓和已保存外观，按平台适配密度与触摸交互；不把 Web px、DOM 或 hover 当成原生端实现契约。
