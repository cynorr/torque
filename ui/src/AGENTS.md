# UI 维护入口

先读 UI 总入口 [docs/ui.md](../../docs/ui.md)，名单改动读 [List UI](../../docs/ui.md#list-ui) 与 [List 交互](../../docs/list-interactions.md)，图表改动读 [Chart UI](../../docs/chart-ui.md)，持仓表改动读 [Schwab 持仓 UI](../../docs/schwab.md)，Alert 交互读 [docs/alert.md](../../docs/alert.md)，Tag 图案、操作/状态图标及品牌 Logo 读 [Logo / Icon](../../docs/ui.md#logo--icon)；产品分类与生命周期读 [docs/list-design.md](../../docs/list-design.md)。不要在这里复制产品数值或建立第二份 UI 规范。当前用户要求优先。

- 盘中状态另读 [Intraday State](../../docs/intraday-state.md)，`intraday-state.ts`仅负责格式化、Badge及服务端离散rank比较；In Play复用section，不改真实归属，重排保留节点/选择/焦点/滚动。Focus、Entry 与真实余仓复用同一套盘中字段格式，清仓尾部保持灰色。
- `list.ts`：名单行、section、选择、拖拽及只读 Tag 图标。 `scan.ts`：Scan 的临时 Tag/Filter、日期与定义编辑。 `board.ts`：分组、列定义、角标及显示格式。 `tags.ts`：Tag 定义保存与草稿比较。 `tag-appearance.ts`：外观默认值、图案与共用 SVG。
- Review 需求见 [Review](../../docs/review.md)。`list-controls.ts` 维护共用分组导航、键盘选股、翻组、预读目标、Section 与搜索候选。`review.ts` 管名单和 tab 状态，`review-charts.ts` 管事件标记与视口。Review 列头与明细折角显隐见 [List UI](../../docs/ui.md#list-ui)，点击仍走共用明细按钮。`daily-chart-view.ts` 管理 Daily 百分比比例与 F 预览。预览横滑复用原生手势和 `chart-viewport.ts`，选日与价格线操作在各入口读取预览状态。
- `layout.ts` 读取 `style.css` 的工作区尺寸，负责图表等宽分配与图表组和 List 之间的唯一分隔条。`main.ts` 负责模式和图表选择来源、页面内按 symbol 记忆的 [Intraday 周期](../../docs/chart-ui.md#mouse-zoom-and-periods)、R 重置可见图、按住 D 的价格区标记和共用名单悬停开关。各名单 Section 和 Holdings 标题共用 `.section-toggle`。Search 和 List 分界线共用 `../public/index.html` 的各一个节点。Search 间距、Chart 与 List 的表头分界以及 Holdings 折叠时的线条显隐由 CSS 维护。见 [List UI](../../docs/ui.md#list-ui)。
- `additional-info.ts`：独立信息身份校验、分类显示精简、可空格式化及纽约自然日财报文案；原始分类保留在数据契约中，数据和文案见 [Additional Info](../../docs/additional-info.md)，财报配色见 [Chart UI](../../docs/chart-ui.md#headers-and-information)，不改变bar revision或Ready。
- 前端美元金额、MDV20 和 Dollar Vol 复用 `types.ts`。各模式保留 WebSocket 选择身份校验。`chart-history.ts` 维护预读、入口和版本缓存，`chart-viewport.ts` 按可见时间提交同版本历史页。需求见 [Chart UI](../../docs/chart-ui.md#chart-preloading-and-historical-windows)。
- `chart.ts` 维护共用图表、十字线、成交额及交易日联动。双图蜡烛尺寸由 `chart-settings.ts` 配置，`chart-candles.ts` 管绘制和影线边缘透明度，并向盘中交易日标记提供像素几何。`daily-chart-view.ts` 统一常规比例、F 和上下越界层。见 [Chart UI](../../docs/chart-ui.md)。
- 图表调整首先遵守 [Chart 首要开发准则](../../docs/chart-ui.md#implementation-principle)，优先内置参数和公开 API，保持 vendor 源码原样。
- 名单归属、自动标签、Hidden 期限由后端计算；财报Earnings与形态负面Tag共用分类和Filters，优先级见List设计；自动 Excluded 仅当天候选可见，成员新出现只显示 NEW 标记。Filter、格式化和拖拽显示不能扩大行情订阅，也不能改变底层增长数值或计算口径。
- Tags 使用纯 SVG 轮廓；图形与外观只维护在 Logo / Icon，行高、列宽与图标数量只维护在 List UI。新增图案保持已有 Icon ID 的含义，列表与编辑 preview 复用 `tag-appearance.ts`。使用单行图标和可访问名称，沿用共用网格与外观保存流程；前端初始化旧 Tag 缺失的外观，下次偏好保存才持久化。外观草稿不切换到纯条件预览，不改后端分类默认逻辑。
- 图标不能改变操作语义：Scan/Monitor Focus 共用 Release，名单与图表 Backspace 由焦点分流，名单方向键聚焦整行并复用选中轮廓。名单按钮与快捷键按 List 交互维护；不恢复成员勾选或批量 Move to，不把限定自动下一只扩成全局选择机制。Add to Focus 遵循统一入选规则。后续 Android/iOS 按 Logo / Icon 复用图形与外观契约，按平台实现触摸与可访问说明；Web 的 DOM、hover、CSS 与 px 不是原生实现要求。不提前建设移动端原生工程；Alert 声音由后台播放，前端显示持久未读提醒及实际错误。
- Monitor 的 Focus 与 Holdings 保留独立 selection source；Scan 日 K 统一使用本地 Massive Daily，最新报价仅作为一个独立价格轴标签。全局 Search 新股进入当日 Discover 置顶，复用 add/Pin，不建立临时预览系统。维持 request_id、mode、source 和 socket 身份检查。
- Scan Daily及Monitor双图统一使用后端`quote.latest`，颜色直接读取trade_session；无新报价保留最后值。扩展报价独立于volume和candle，Monitor的Regular标签使用图表candle价格。Monitor Intraday 的 Schwab 双边报价与 Price 共用表头位置，由 `trade.ts` 控制显隐。Trade 的金额、滑轨、数量预设和动作使用同一列，布局见 [Chart UI](../../docs/chart-ui.md#trade-ticket)。动作图标使用 `ui/public/icons/trade/` 下的本地 SVG，入场开关和持仓 Stop 共用盾牌路径，含义见 [Logo / Icon](../../docs/ui.md#logo--icon)。
- TS 源码是维护入口；在项目根目录用 `npm run build --prefix ui` 生成对应 public JS，不直接修改生成 JS。保留图表 vendor 文件与许可。Monitor 的 Intraday Reset 共用 `trade.ts` 的报价读取，入口见 [Chart UI](../../docs/chart-ui.md#mouse-zoom-and-periods)。
- Torque 的网页标题维护在 `ui/public/index.html`，Safari 网页 App 名称与图标由静态 manifest 提供。品牌文件归到 `ui/public/brand/`，图形规格只在 [Logo / Icon](../../docs/ui.md#品牌与平台实现) 维护。
- Warning 统一用 `warnings.ts` 与共用胶囊 CSS，个股图标由 `symbol-row.ts` 创建和更新。严重原因直显，细粒度按图标就地展开；使用现有表头空间，Chart 告警不占绘图区高度，Holdings 告警不增加标题行。位置与交互见 [Warning](../../docs/ui.md#warning)。
- Alert 创建价格取鼠标水平线。每张图使用自己已就绪的 symbol 绘制和编辑，保存成功后原位显示。规则见 [Alert](../../docs/alert.md)。
- `alerts.ts`：公开图表primitive、手势、mutation和错误；`attention.ts`：仅symbol row的统一最新未读/节拍外观，不聚合标题；`main.ts`：所有选图和当前chart更新统一read，不区分主动/自动、不等待渲染。未读快捷键统一调用各名单jumpUnread，具体映射只维护在List交互，复用当前分组/排序，不改Tag筛选或另存游标。API持久化结果才更新横线，已读不改变灰线或generation，不建倒计时删除；未读有效期只按Alert需求由后台维护。
- 只验证本次改动相关的离线场景；live 必须有明确范围与时限。同步唯一 UI 文档和必要产品文档，不新增交易入口、Atomic feature 自动 Alert 或通用框架。

- `symbol-row.ts` 维护共用 Grid 表头、Symbol 主行、盘中字段、自然测宽和基础选股导航。行壳统一悬停、选中、价格左端和末位按钮几何，命名列界控制价格区右端。最新提醒复用 `attention.ts`，规则见 [Symbol 模板](../../docs/ui.md#symbol-row-template)。共享色值由 `palette.ts` 提供。实时状态决定价格底色与文字，未读决定边缘波浪。Focus 与 Holdings 复用静音铃铛和 M 操作。

- [交易线编辑](../../docs/schwab.md#交易线编辑)由 `trade.ts` 共享双图选中与草稿。手势只修改草稿，保持 Alert 检测和名单导航边界。
- `trade-feedback.ts` 展示交易回执、确认浮层、账户连接状态和当天 Fills。使用现有连接和快照，前端不播放成交音。见 [Trade Feedback](../../docs/schwab.md#trade-feedback)。
- Schwab账户与交易规范见 [docs/schwab.md](../../docs/schwab.md)。`schwab-data.ts` 维护原生响应、后端 FIFO/Days/Sold 字段、单一主行标记和 Entry/Stop 明细投影，不在前端重算历史归属。`schwab-holdings.ts` 提供动态列、排序、展开树和 Total，使用同一个 Grid 的列轨道和自然宽度。`trade.ts` 管交易动作、整股档位和当前股数、减仓比例、入场 Stop 开关、保护价预设、时效及共用 Send。开仓档位、初始数量和预估总额复用同一参考价。Market 参考线复用预估总额的报价，真实挂单线独立保留。`trade-lines.ts` 用公开图表 API 绘制双图交易线，`price-lines.ts` 与 Alert 共用坐标、命中和绘制。交易区只在 Monitor 提供。金融写请求保留专用错误语义与单次发送，拒单提示取后端返回的原因及快照里的风控上限。

- Holdings 的 [Re-authorize](../../docs/schwab.md#重新授权) 由 `schwab-holdings.ts` 管理，回调 URL 仅用于本机同源提交，提交即清空输入。
- `trade.ts` 用当前活动订单和本地草稿驱动双图。母子单共用选择并独立保存变动，Send 只传改变的价格。虚实线仅表示草稿或已确认挂单，见 [Trade 图形](../../docs/ui.md#trade-图形)。提交规则见 [交易区与图上操作](../../docs/schwab.md#交易区与图上操作)。

- 全局Scan基础门槛只维护于`config/scan.json`，MDV20共用turnover中位数算子；Tag不含Market基础条件。后端凭证统一使用本机`config/credentials.json`，不进入Git或UI。小型展示阈值就近维护为前端常量；规则和职责见对应唯一文档。
