# 名单操作与选择

- **Backend** `data_service/workbench.py` · `data_service/workspace.py`
- **Frontend** `ui/src/list-controls.ts` · `ui/src/list.ts` · `ui/src/main.ts`
- **Verify** `tests/test_workspace.py` · `tests/test_scan_integration.py` · `ui/tests/list-interactions.test.mjs`
- **Shared** [ui-primitives](../shared/ui-primitives.md) · [transport](../shared/transport.md)

## 背景与设计哲学

Scan 的核心工作是逐只查看候选，决定是否纳入 Focus；Monitor 用于持续看盘。交互直接围绕当前 active symbol，减少“勾选 → 选择目标 → 提交”的操作路径。按键尽量符合直觉，短组合留给高频操作，低频操作使用较长组合；只保留少量常用快捷键，不增加需要记忆的模式或隐式按键优先级。

操作完成后的反馈应一致，但只覆盖明确需要的场景，不为所有刷新、筛选和拖动建立新的全局选择机制。名单归属和刷新分类规则只在 [List 设计](watchlist.md) 维护；外观和图标见 [UI](../shared/ui-primitives.md#list-ui)，独立持仓见 [Schwab 持仓 UI](holdings.md)。

## Index

[参考区](watchlist.md#index) 即使清空也保留组头。用组头 `+` 搜索，Enter 确认加入队首。使用行内减号或名单聚焦时的 Delete / Backspace 删除。拖动和 Shift + 上下键只在组内调序。使用相同 `POST /v1/list`，指定 `list_name=index`、`ticker`，动作限 `lookup / add / remove / move`，移动的位置按移除后从零计。普通名单的操作不改变 Index。

## Research

- 入口仅在当前 Scan 会话有效，保留原名单与排序偏好。方向键、Page 翻组和折叠沿用原导航。Search 只定位当前推荐，Enter 不新增或置顶。Research 不提供拖动、置顶、删除或重排。
- 折角展开或收起依据，同股跨来源独立选中和展开。冲突组默认折叠，点击 Excluded 返回原组和代码。
- 仅对[允许加入的推荐](watchlist.md#research)显示 Add to Focus。成功后保留研究行，所有来源同步显示 In Focus。失败在名单区提示。

## 导航与快捷键

active symbol 指当前黑色实线边框选中、图表正在展示的观察名单行。Holdings 使用独立选择来源，不参与这些名单修改。

| 范围 | 按键 | 动作 |
| --- | --- | --- |
| Monitor 选中可编辑交易线 | ↑ / ↓ | 优先执行[交易线微调](orders.md#交易线编辑)，取消选中后恢复名单导航 |
| Scan / Monitor（含 Holdings） / Review | ↑ / ↓ | 按当前名单可见的 Symbol 主行选上一只／下一只，跳过折叠组和订单明细，不循环 |
| Daily（Scan / Monitor / Review） | 按住 F / 松开 | 纵向适配可见日 K，支持横向平移／在当前位置恢复常规价格比例，完整规则见 [Daily setup scale](../shared/chart-engine.md#daily-setup-scale) |
| Scan / Monitor / Review | R | Reset view & go to latest，同时重置全部可见图表；输入/IME及修饰键除外，不按指针位置分流 |
| Scan / Monitor Focus / Review | Page Up / Page Down | 展开前／后一个非空 section 并定位第一只，不循环 |
| Scan / Monitor | End / Command + G | 查看完整Focus中按当前排列最上方的未读Alert symbol |
| Monitor | Home / Command + U | 查看Holdings中按当前排列最上方的未读Alert symbol |
| Scan / Monitor | Shift + ↑ / ↓ | 同 section 内向上／下移动一位，保留选中；边界不动 |
| Scan / Monitor | Shift + Command + ↑ / ↓ | 置顶／取消置顶，明确设置，不是 toggle |
| Scan · Discover | Delete / Backspace | 移入 Hidden |
| Scan / Monitor · Focus | Delete / Backspace | 名单获焦时执行 Release，按当前规则重新分类 |
| Scan / Monitor · 当前 Focus / Holdings symbol | M | 当天暂停／恢复自动报警 |
| Scan · Hidden | Delete / Backspace | 解除屏蔽，按当前规则重新分类 |
| Scan · 机器 Excluded | Delete / Backspace | 无操作，不允许人工释放机器排除 |
| Scan · Discover | Shift + → | 加入 Focus |
| Scan · Research | Shift + → | 见 [Research](#research) |
| Scan · Excluded（含 Hidden） | Shift + ← | 加入 Focus |
| Scan · Focus | Shift + ← / → | 无操作 |

- Page 导航只在当前 List 内进行，不切换其他入口。Pinned、临时复核组、In Play 参与 section 导航，空组跳过，目标折叠时展开。
- 点击主行、↑ / ↓ 和 Page 导航让目标 Symbol 行获得键盘焦点，选中外观走整行轮廓。键盘切股后隐藏名单内的鼠标指针和悬停高亮，指针实际移动或鼠标按下时恢复。行内按钮可以单独用 Tab 聚焦。
- Shift 移动复用原人工排序范围：Default order 的普通 setup section、Pinned；Scan RFL 排序时普通组不重排，机器 Excluded 普通组与 In Play 保持自动顺序。拖动及其原选择行为不变。
- 已置顶再按置顶、未置顶再按取消，均无操作、不跳下一只。来源组优先于置顶，置顶优先于临时复核组，取消置顶后按当前分组展示；若当前满足 In Play，仍按现有聚集规则显示。
- 输入框、搜索及可编辑内容保留文本编辑行为；历史 Scan 与受限会话不可修改名单，导航仍可用。
- Focus 获得名单焦点时，Delete / Backspace 执行 Release。Monitor 在图表选中手动提醒线后，Backspace 只删除该线。Scan 手动线使用其图表垃圾桶。
- M 与圆形按钮共用同一暂停动作。长按不重复切换，输入和编辑时保留按键行为。暂停范围与期限见 [Alert](alerts.md#暂停自动报警)。

## 未读 Alert 导航

- 每次按键从当前排列找第一只未读symbol；选图即按 [Alert统一已读](alerts.md#统一未读提醒) 清除未读，再按就找到下一只。没有未读时保持原选择，不弹提示；不保存遍历游标、队列或另一套排序。
- 已撤回的候选 ADR 报警立即退出未读导航。
- End与Command+G共用完整Focus导航，不含被Holdings接管显示的symbols；顺序与列表共用Pinned、临时复核组、In Play、原分组及组内顺序。包含折叠组，命中时展开；Scan当前在Discover/Excluded时切到Focus，滚动到目标行。
- Home与Command+U按当前Holdings主行顺序查找活动 Entry 和真实余仓，同symbol多批次选第一条主行，共享symbol已读；整体折叠时展开。Scan不跳Holdings、不切模式。这两组快捷键均不受当前选择来源限制；输入框、搜索与可编辑内容保留原键盘行为。
- Home/End仅单键生效，在Scan/Monitor均取消原生页面翻页／滚动，即使没有未读目标也不滚动。带修饰键的Home/End不映射；文本编辑中的行首／行尾行为保留。

## 单只名单操作

鼠标按钮和快捷键共用同一名单动作。Scan Discover 提供 Add to Focus 与 Hide，机器 Excluded 提供 Add to Focus，Hidden 提供 Add to Focus 与 Release。Scan 和 Monitor 的 Focus 均提供同一个 Release 和自动报警按钮。两模式均保留 Pin/Unpin。

释放不保证返回 Discover：非当天 candidate 退出名单；候选无负面条件进入 Discover，仍有负面条件进入机器 Excluded。入选 Focus 复用后端统一重新匹配及 section 队首规则，不复制来源 Tag。详见 [List 明确操作](watchlist.md#明确操作)。

没有行勾选框、Space 勾选、批量 Move to 工具栏、选中集合或批量移动接口。操作即时提交，成功后使用后端结果；失败保留原选择并显示错误。

## 自动下一只：限定白名单

| 对 active symbol 的操作 | 成功后的反馈 |
| --- | --- |
| Scan 隐藏 Discover 或释放 Hidden | 留在来源 List，下一只 |
| 从 Index 移除 | 当前视图下一只 |
| Scan / Monitor 释放 Focus | 留在 Focus，下一只 |
| Scan 从 Discover / Excluded 加入 Focus | 留在来源 List，下一只 |
| Scan / Monitor 置顶、取消置顶 | 当前 List 下一只 |

- 以操作前的可见顺序找后项，允许跨 section，不跨 List；跳过已不可见的成员。
- 无后项时选操作后当前可见名单的最后一只，不绕回开头；只剩一只则选该只，全空则清图。
- 黑框、图表和滚动位置一起更新。保存期间不先跳首行再跳候补；期间主动选择其他 symbol 或切换 List/模式后，不抢回选择。
- 操作未选中的行、失败和无实际变化不自动跳转。自动候补选图与其他选图方式一样，标记该symbol的Alert已读。
- 组内移动、拖动、折叠、Refresh、外部更新和搜索新增各自处理选择。Search 选中搜索目标。

## Refresh

复用已有数据准备流程；Ready 数据跳过下载与特征构建，但每次用户点击 Refresh 都执行与新交易日首次分类共用的人工状态清理，再按保存的规则重新分类并打开最新可用日。

保留范围、Focus 自动淘汰与 Hidden 到期规则只在 [List 每日规则](watchlist.md#每日规则) 维护。普通报价更新、切页、浏览器刷新和服务重启不等同于点击 Refresh。Refresh 引起的选择变化保持原实现，不接入自动下一只。

## Search 与 Add

Review 复用同一输入与确认流程。精确匹配已有股票时跳转到对应名单，新候选确认后加入 Unclassified。详见 [Review](review.md#名单与图表)。

- Section 加号为 26×26 px，字号 21 px，圆形 hover 背景，距面板右边 8 px。
- 共用顶栏的 Search 与可编辑 Focus setup 组的 `+` 使用同一个输入框。`/` 随时清空并开始搜索；Scan 常规名单全局新股加入当日Discover置顶，Monitor仍加入Focus；Focus 组内 `+` 指定该 section 为新增目标。Esc 退出并恢复全名单。
- 即时筛选本地 ticker，仅显示匹配组，无空组或 No matches；没有本地结果时隐藏报价列头。搜索临时展示折叠组，选中结果只展开当前模式的对应组。
- 没有精确本地 ticker 时，停输一秒发起精确查询：Scan 读本地 Daily，Monitor 经后端官方 static_info。查询不保存、不订阅；输入变化或退出后丢弃旧响应。
- 有效新候选位于本地匹配前，显示蓝色 ticker、公司名和 Add。Enter 优先选择精确已有 ticker；已展示的新候选优先于局部匹配，否则选择首个本地匹配或发起/等待查询。确认新候选后沿用add保存、选图并退出；Scan全局Search新股进入Discover置顶并切到Discover，section的+仍按显式目标加入。已有Discover可置顶并选中，已有Focus/Excluded只选择、不移动。
- 未找到 ticker 保持空结果，查询/保存失败保留行内错误。只支持美股正股，不新增模糊查询和其他市场入口。
- 上述指定 section 新增针对全新 symbol。已有 Discover/Excluded symbol 明确加入 Focus 时，分类以 [统一入选](watchlist.md#统一移入-focus) 为准，不由 Search/section `+` 保留来源结果或强制目标组。

Trade 复用 Monitor 的 Focus 操作与快捷键；Holdings 未读导航切入独立 Schwab 表，查找活动 Entry 和真实余仓的未读。同 symbol 的图表和手动 Alert 身份不随账户显示来源复制。

## 名单行操作

- 行操作直接针对该行。Focus 在 Scan 和 Monitor 都预留 Pin/Unpin、Release 及暂停自动报警三个圆形按钮。Discover 与 Excluded 按归属提供 Add to Focus、Hide 或 Release。图形见 [Logo / Icon](../shared/ui-primitives.md#logo--icon)，语义见 [单只名单操作](#单只名单操作)。
- 保存失败显示简短行内错误；未列入自动下一只白名单的外部更新、拖动等保持既有选择规则。

## Bot 批量操作

用户明确要求后，在仓库根通过 `.venv/bin/python -m data_service.bot apply list` 从标准输入传单个 JSON。仅连接本机 Workbench，默认端口 8888，可在 apply 后加 `--port`。用[读取结果](data-access.md#bot-读取)中的 date 和 expected_hash，ticker 不带市场后缀。示意如下。

```json
{"date":"2026-10-05","expected_hash":"替换为读取结果","release":["AAA","BBB"],"pins":{"operation":"add","tickers":["CCC","DDD"]}}
```

- 明确要求分批看图时先 `read --list-only`，再用 date、expected_hash 和 `"sections":[{"name":"Review 1","tickers":["AAA","BBB"]},{"name":"Review 2","tickers":["CCC"]}]` 一次提交。无需传 pins、release 或 move。结束复核只解散目标组，保留人工决定。展示见 [Focus 临时复核](watchlist.md#focus-临时复核)。
- 英文组名限 1–24 个可打印 ASCII 字符，忽略大小写，避开 Index、From GPT、From Gemini、Pinned、In Play、Unclassified 和 Setup 名称。新组按顺序追加，同名替换，空 tickers 解散。成员限操作后的 Focus，跨组自动移出旧组，批内重复或越界整批拒绝。回执、read 和界面共用 `focus_sections`。带 source 的组只读，解散时仅传目标临时组。显示另受置顶、筛选和持仓屏蔽影响。离开 Focus 自动出组，空组消失，显式 Refresh 或新工作区日清空临时组。
- `add` 和 `release` 为 Focus 代码数组。Release 不等于 Hide。按研究加入时另传 `research_by_ticker`，按代码填写原发布的 source 和 run_id，同时列入 add。CLI 在当前 Scan 获取版本，逐股按原规则复查。禁止将被拒绝的研究入选改走普通 add。手动组内移动用 `"move":{"section":"已有 Setup ID","tickers":["CCC"]}`，按给定顺序放组首。
- pins.operation 为 add（给定顺序置顶并保留其他项）、remove（只取消指定项）、replace（按目标重排并去掉其他）、clear（显式清空，tickers 传空数组）。只处理 Focus 的置顶。替换时目标外旧项即使无报价也取消。Regular 复核点差，超限剔除，未知只保留目标内已置顶者并注明。全部未知或替换会因超限意外清空时拒绝，用户明确清空不依赖行情。
- [batch](../../data_service/list_batch.py) 复用 POST /v1/list。写前核对模式、工作区、资格与磁盘摘要，名单一次原子提交后回读。检查 added、released、moved、pinned 和 skipped。变更 Focus 会同步监控及报警范围。冲突或超时先重读，不盲目重发。
- 另行授权设置报警时调用 `.venv/bin/python -m data_service.bot apply alert CCC=12.50 DDD=43 --single --reactivate`，见[人工线合并](alerts.md#bot-人工线)。两种写入分别核对。

## 名单动作

workspace.json 的根字段 `pinned:[ticker,...]` 为当日有序软状态；按 ticker 当前归属投影到各 List，保留原 statuses/section/orders。reset_daily_workspace 统一清理当日人工层，inherit_workspace 新日调用并设置 carried，Workspace.reclassify(reset=True) 在显式 Refresh 调用但保留当日 carried；apply_rules 去掉消失或跨 List 的成员。pin_ticker/move_pin 使用原同步保存与错误回滚，置顶动作不重跑分类或获取数据。Workbench board 返回 pinned:boolean、pin_index:number|null；独立 MarketService 仅在自身附带 Workspace 时提供置顶字段，不覆盖 Workbench 持有的名单状态；list_state 增加 holding_symbols（两模式均提供、含当日清仓）与 current_regular_session（calendar.is_open，不依赖个股Quote）。两字段只提供显示信息，不改变后端名单。

List 动作接口：`POST /v1/list`，Content-Type 为 application/json，接受只读候选查询 `{action:"lookup",ticker}`（返回 `{ticker,name}`，不修改 workspace/白名单/订阅/调度）及 `{action:"add",ticker,list_name,section}`、`{action:"hide",ticker}`、`{action:"move",ticker,list_name,section,index}`（section为潜力Tag ID或unclassified），以及`{action:"move",ticker,target}`（target 为 discover/focus，来源取当前 workspace；机器 Excluded 不能手动释放，Hidden 可释放，任一 Excluded 可入 Focus）、`{action:"keep",ticker}`、`{action:"pin",ticker,pinned:boolean}`、`{action:"pin_move",ticker,index}`。pin_move的index为移除主动ticker后、同List完整置顶区的零基位置（含当前筛选不可见成员）。index 为移除主动ticker后目标section的零基位置。修改动作返回 `{board,editable,mode,workspace_error,notice?}`，成功响应前已同步落盘；WS `{type:"list",...}` 复用同一结构。校验同源 Origin；诊断 GET 继续只读。`--symbols` 仅跟踪指定子集，禁用 mutation 以保持验收范围。

## 键盘与异步搜索

Watchlist.handleKey 维护观察名单键盘入口，ScanControls 管理日期与显示偏好。选股导航使用 Symbol 行的键盘焦点，选中行共用已有整行轮廓。行按钮和快捷键通过 actOnTicker/togglePin 共用单只动作。Focus Release 按名单归属路由，Scan/Monitor 复用 move。Delete/Backspace 通过名单焦点与已选图表提醒线分流。mutate 的 advance 参数按 [List 交互](#自动下一只限定白名单) 调用。提交前保存可见顺序，等待期间阻止本次删除引起的首行候补，成功后 advanceSelection 选后项或末行。用户换股、切 List 或切模式后保留其选择。Page 导航使用已渲染非空 section 的首个 symbol，展开目标。

Watchlist 和 Review 在 `list-controls.ts` 共用方向键、Page 导航及预读目标。Holdings 共用相邻 Symbol 查找、行聚焦和滚动定位。各名单提供自己的有序主行与图表选择来源。共同的键盘切股入口隐藏名单指针和悬停层，`main.ts` 在鼠标位置变化或鼠标按下后恢复。

前端只有一套 Search 状态（目标 Section、候选、提示与在途 lookup）。/ 和 + 共用入口；Scan 常规名单全局Search目标为Discover置顶，显式Focus section的+保留目标。Scan查询本地只读SQLite并截断到所选日，Monitor使用static_info。输入后 1 秒延迟只用于 lookup，写文件仍同步立即执行。输入变化/退出会取消等待及 fetch，并以 Search 对象身份忽略迟到结果；Enter 复用正在执行的 lookup。最终 add 仍由后端验证，不能信任前端传来的证券名称。Shift 换序复用 move，目标 index 为移除主动 ticker 后的位置，不新增 swap 接口。
