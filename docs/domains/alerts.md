# 手动画线、未读与后台声音

- **Backend** `data_service/alerts/engine.py` · `data_service/alerts/sound.py` · `data_service/workbench.py`
- **Frontend** `ui/src/alerts.ts` · `ui/src/attention.ts` · `ui/src/price-lines.ts`
- **Verify** `tests/test_alerts.py` · `tests/test_alert_sound.py`
- **Shared** [ui-primitives](../shared/ui-primitives.md) · [chart-engine](../shared/chart-engine.md)

实时symbol状态、自动规则提醒、量比与In Play是独立的 [Intraday State](intraday.md)。手动线的一次触发/灰线生命周期独立；全部报警共用本文件的symbol未读交互与后台声音。

## Bot 人工线

[明确授权的写入](list-interactions.md#bot-批量操作)按当前实际模式检查创建范围，不能依 Bot 名称切换模式。无则创建，已有一条则按 generation 改价，同价有效线不续期。明确要求设线、更新报警价格或保留一条有效线时加 `--reactivate`，允许重设灰线。仅检查或建议不写入。回读核对单线、ID、generation、价格和范围。同一版本若已 triggered，报告设置成功且已触发，不再重设。未知结果不重发。

只有明确每股一条才加 `--single`。多条通过 POST /v1/alerts 的 merge 动作逐股核对完整旧集合和模式。混合范围必须指定保留 `--focus-only` 或 `--include-holdings`，不改线的原始范围。优先同价有效线，其次其他有效线，再选允许重设的灰线。原始行先原子写入报警库旁的 `merge-backups/<id>.json` 并回读核对，事务内核对数据库、确保保留线有效、删除其余行。失败回滚，成功后返回保留线、删除行和备份文件名。若需恢复，停服后备份当前库，按受影响 symbol 在事务中恢复原始 alerts 行并核对全部字段，不覆盖后来无关的人工变动。未读、自动规则及交易线独立。

## 目标与范围

- 这是手动价格提醒的工程功能，不包含交易策略、Price Alert 之外的提醒类型、下单或自动交易。
- Alert Engine 独立于浏览器和图表，运行在现有 Python 后台进程中。Safari、Chrome 或其网页在后台或关闭时不停止检测和声音；Scan/Monitor 切换不停止检测。后台服务必须持续运行。
- 仅消费现有行情链路的有效 Regular last price。盘前、盘后、夜盘均不检测、不触发，也不更新 Alert 的比较起点。其余业务继续使用已有行情时段要求。
- 支持 macOS 26、macOS 27；这一版不适配其他操作系统版本，不建设 Android/iOS 原生客户端。
- UI 无价格输入框，创建、选择、删除与改价都直接在图表完成，不弹二次确认。
- 不允许按特征自动设线。

## 身份、价格与图表模式

- 每条 Alert 有独立 `alert_id`，按规范化的 `symbol`（例如 `AAPL.US`）归属和查询。同一 symbol 可以有多个 Alert，包括相同价格；symbol 不是唯一行主键。
- 不以 Scan/Monitor、图表来源、日期、周期或 Holdings 批次区分 Alert。模式或周期切换不创建副本，Daily 与 Intraday 共用同一组 Alert。
- Scan 与 Monitor 都允许设置、显示、选中、拖动和删除 Alert。Scan 使用 Daily，Monitor 使用 Daily/Intraday。Trade 横线的拖动独立处理，不触发 Alert 拖动；Command+Option 创建 Alert 保留优先权；Backspace 不撤交易订单。
- Monitor 创建的手动线可在 Sold Today 所属 Holdings 范围内触发。手动线按 symbol 共用，同 symbol 的同时持有和当天卖出沿用一份检测、声音与未读。自动余仓风险规则见 [Intraday State](intraday.md)。
- 创建价格就是按下鼠标左键时，鼠标纵坐标所对应水平线的价格；通过当前图表公开坐标 API 转换，不取 candle close、最高价、最低价或后台最新价，也不吸附 candle。
- 后端把设置价格用 Decimal `ROUND_HALF_UP` 归一到两位小数，持久化为整数 cents；显示始终两位小数。价格必须有限且归一后大于零。
- 直接保存点击得到的价格，不比较、不转换、不校正 Scan 与 Monitor 两种数据的价格口径。跨模式仍显示同一个数值。
- 创建与改价可以在 Regular 之外进行；先持久化，等可用的 Regular 报价建立比较起点。
- 历史 Scan 与当前 Scan 使用同一组价格线，触发资格取当前有效 workspace。

## 创建与有效范围

- Scan 的 Discover、Focus 和 Excluded 图表均可直接画线。保存成功后原位显示，保留当前 symbol、名单和 Tab。线条沿用相同样式和操作。
- Scan 创建的线仅在该 symbol 属于当前 Focus 时检测。移出 Focus 即清除该线的比较起点，保留线及原期限。再次加入后用第一份有效 Regular 报价取得新起点，之后穿越才报警。
- Monitor 创建的线适用于当前 Focus 与有效 Holdings 的并集。Holdings 包含当天清仓保留的 symbol，范围见 [orders.md](orders.md)。同时离开两个范围时撤下这类价格线。启动时等待首次 Holdings 确认，请求失败沿用上次已接受范围。
- 每条线的触发资格随名单归属变化。Filter、搜索、排序、折叠、选图和切换模式均为展示操作。画线只保存 Alert，名单变更使用 [List 操作](list-interactions.md)。
- 未读提示按 symbol 持久化，离开已确认的 Focus/Holdings 联合范围时清理。归属从 Focus 转入 Holdings 时保留。价格线到期与未读各自按生命周期清理。

## 触发语义

设阈值为 `P`，连续收到的有效 Regular 价格为 `previous`、`current`：

| 方向 | 条件 |
| --- | --- |
| 上穿 | `previous < P <= current` |
| 下穿 | `previous > P >= current` |

- 到达阈值算触发；跳价跨过阈值也触发。默认双向检测，第一次任一方向触发后停止。
- 行情保持原始精度参与比较，不先将 last price 四舍五入。两位小数用于 Alert 阈值和显示。
- 创建/重新设置时，若有本交易日可用的 Regular 最新价，取它作为起点，不因创建动作立即触发；否则等待第一份有效价建立起点。
- 起点恰等于阈值时不立即报警；之后离开再到达或穿过阈值时可触发。
- 使用现有交易日历判定当前 Regular 窗口及报价所属窗口，包含 DST、提前收盘。Regular 之外到达的旧 Regular 报价不触发；不能用昨日收盘快照在今日开市时报警。
- 每个新 Regular 交易日的第一份有效价重新建立起点，不与上一交易日或扩展时段价格比较。
- 应用重启、Mac 重启、已知断线重连与休眠恢复后，第一份有效 Regular 价仅建立起点。没有补报机制，不与停机前价格比较，不查询历史 K 线、历史高低点或图表数据推断遗漏穿越。
- 正常运行中的有效 Regular push 和现有周期 snapshot 共用检测入口。snapshot 只消费归一后的最终 Regular 最新值，不逐个回放快照字段；重复或倒序数据不构造新穿越。
- 现有时间戳精度为秒，同秒不同价格的有效 push 按接收顺序处理；同时间戳旧 snapshot 不能覆盖已接受的更新 push。不新增行情回放或通用事件框架。

## 生命周期与持久化

| 状态/操作 | 结果 |
| --- | --- |
| 创建成功 | Active，黑色横线 |
| Active 首次穿越 | Triggered，立即变灰，覆盖该symbol的最新未读提示 |
| Triggered 继续收到行情 | 不再次触发 |
| 成功拖动/重新设置 | 新 generation，Active，黑色横线 |
| 选图或更新当前图表 | 只标记该symbol已读，灰线保持，不区分操作来源或等待加载 |
| Monitor Backspace 删除 | 删除选中 Alert 及横线；Scan 只用横线垃圾桶 |
| 到期 | 删除 Alert 及横线，停止后续触发 |
| 服务/Mac 重启 | 恢复期限内的原状态，按所属线条的范围判断触发资格 |

- Scan 与 Monitor 共用创建或成功重新设置后 `7 × 24` 小时的期限，包含灰线。重启沿用原到期时间。未读按所属 Regular 清理。
- 在独立的 [Alert 库](data-access.md#按任务查文件)中保存 Alert 与最新未读提示，不使用可重建的 Longbridge/Massive 行情库，不把 Alert 写进每日 workspace。
- 创建、修改、删除、触发与已读都立即提交 SQLite。成功响应前持久化完成；写失败显示错误，不假装已保存或已触发。
- Triggered状态与symbol未读提示在同一事务提交，成功后才播放声音和发送WebSocket更新。每份报价只检查该symbol的Active Alert，不逐份报价写库。
- 同symbol允许多条独立价格线；未读记录只有一条，保存symbol、方向、等级及触发时间，新提醒直接覆盖旧值，不保存历史或逐版本确认。
- 重新设置增加generation，沿用改价请求的身份校验；已读只清理未读记录，不改变任何价格线或generation。
- 页面刷新、重连、后台重启恢复原期限内的灰线与所属Regular仍有效的未读提示；恢复选图仍按统一已读规则清除对应symbol，不重播声音。播放命令成功不等于用户实际听到，听辨证据另记。

## 图表交互

### Alert 图形

| 场景 / 稳定 Icon ID | 图形与颜色 | 含义 |
| --- | --- | --- |
| Chart Alert | Ink 细水平线段虚线，右端小箭头进入价格轴：三角形左侧竖边与价格刻度标签左边缘对齐，向右延伸 **6px**；Triggered 时线条/右箭头Muted；虚线统一见 [Chart UI](../shared/chart-engine.md#colors-margins-and-reference-lines) | Active / 已触发 |
| Alert 悬停控件 | 白底价格胶囊中心位于绘图区宽度约 **2/3** 处，**1px** 细边框、**11px / 400** 两位小数文字，圆角端部；Active 黑色、Triggered 灰色。鼠标为上下调整光标，不另画上下箭头；胶囊右端为黑色线性垃圾桶，不在价格轴绘制 Alert 数字标签 | 预览价格、拖动改价、删除该条 Alert |

水平线用公开 series primitive，悬停胶囊用 DOM，删除图标复用线性垃圾桶并提供英文可访问名称。

### 手势与同步

- [交易线编辑](orders.md#交易线编辑)期间，按住交易线暂时隐藏双图手动 Alert 横线、右箭头和价格胶囊，停止命中。松手或取消后恢复，不修改触发资格、检测或通知。
- 创建：按住 `Command + Option (Alt)`，左键按压主价格绘图区，直接创建；不弹确认，不新增价格输入框。图表标题、成交量区域、时间轴与价格轴不创建 Alert。
- 平时只显示虚线与右箭头。鼠标悬停横线时，显示价格胶囊；离开横线/胶囊即隐藏，单纯选中不常驻显示价格。胶囊右端的垃圾桶左键立即删除该条 Alert，无二次确认，不启动拖动或交易日联动。拖动期间胶囊跟随线条并显示当前预览价格。
- 普通点击横线选中；Monitor 选中后 Backspace 立即删除，无二次确认；Scan 停用 Alert 的键盘删除，保留横线垃圾桶，Delete/Backspace 用于 [List 单只操作](list-interactions.md)。macOS 键帽上的 Delete 退格键按浏览器 `Backspace` 处理。
- 点击空白或 Esc 取消选中；输入框、搜索和可编辑内容获得焦点时，Backspace 保持原来的文本编辑含义。
- 上下拖动时跟随鼠标预览两位小数价格，松手才提交一次。成功提交恢复 Active 并重新计算期限；明确拖动后提交相同的归一价格也可以重新激活灰线，普通点击不重设。
- 拖动取消或提交失败恢复服务端已保存状态，并显示简短错误；不把未保存的预览当成 Active。
- 创建、选中和拖动 Alert 的手势不同时触发交易日联动或图表平移；其余图表手势继续使用原生行为。
- 每张图显示当前 symbol 后即可显示和操作其 Alert。Scan 使用 Daily，Monitor 两张图独立就绪。横线按本图可见价格范围显示，超出时保留原缩放。任一就绪图的拖动预览与提交价格同步到同 symbol 的另一张就绪图。Daily 横向缩放、Intraday 原生价格轴缩放、pane resize 和周期切换后仍对准对应价格。Daily 的 F 价格预览只读，完整规则见 [Daily setup scale](../shared/chart-engine.md#daily-setup-scale)。重叠 Alert 必须可以逐条选中和删除。
- 使用 Lightweight Charts 的内置参数和公开 primitive/坐标/命中检测 API；保持 vendor 文件原样，不使用私有接口或内部 DOM。

## 统一未读提醒

未读波浪复用 [Symbol 行](../shared/ui-primitives.md#symbol-row-template)。

- 手动价格、ADR与EMA等全部报警使用同一symbol未读入口，不产生弹出卡片或通知历史。每个symbol只保留最后一条方向、等级及触发时间；直接覆盖，不叠加、不保存通知历史或做逐版本确认。
- 名单行与持仓主行用边缘波浪显示最新未读，价格底色和文字持续显示实时状态。声音每声触发一次短脉冲，播完后未读继续流动。多只 symbol 可同时显示。共用外观见 [Symbol 模板](../shared/ui-primitives.md#symbol-row-template)。
- chart选择或展示哪个symbol，就标记哪个symbol已读。鼠标、键盘、自动候补、页面恢复、切周期及当前图表更新使用同一入口；不判断主动/自动、停留时间、加载成功或是否实际渲染，不等待图表响应才处理选图已读。正在看的symbol再次报警，后续图表更新也会清除其未读。已读只清除该symbol未读，不做事件ID或版本确认，不修改灰线。
- 多持仓批次共享symbol未读状态；Focus转入Holdings后提示跟随。未读与播放提示仅作用于symbol row，不作用于任何section或Holdings标题；折叠后不在标题汇总提示，展开本身不标记已读。
- 未读状态立即持久化，仅在触发所属的Regular内有效，达到实际收盘时间即失效，包含提前收盘；不跨夜、周末或休市日保留。睡眠跨过收盘则唤醒后清理，后台关闭则下次启动清理；首次输出状态前清除已失效记录。同一Regular内刷新、重连、后台/Mac重启恢复未读，选中的symbol仍按上述统一已读规则处理。播放状态仅存在于内存，不补报或补播。
- 清理独立使用后台时钟、现有纽约交易日历与fired_at；复用Alert维护和状态输出入口，不绑定Massive、Refresh、workspace日期或Holdings准备完成，不新增定时服务、数据表或期限字段。收盘清理不改变手动价格线、generation、原七天期限或触发状态。
- Candidate 上行 ADR 的未读恢复与撤回规则见 [Intraday State](intraday.md#声音与恢复)。快捷键、顺序及折叠行为见 [List 未读导航](list-interactions.md#未读-alert-导航)。
- 灰线触发后立即保留，拖动成功重新激活为黑线；普通row点击、声音结束或未读处理均不自动删除价格线。有效期、出范围与主动删除仍按原规则执行。
- 错误提示沿用现有简短错误入口。

## 暂停自动报警

- 当前 Focus、活动 Entry 和真实余仓主行可按 symbol 暂停 ADR 与 EMA 自动报警，盘前也能设置。圆形按钮和 M 共用同一操作，图标见 [Logo / Icon](../shared/ui-primitives.md#操作与状态图标)。状态保存在后台，同一美东自然日重启可恢复，纽约时间午夜自动重置。
- 暂停时删除该 symbol 最新未读中的自动报警，并阻止之后的自动声音和未读波浪。已经开始的短声自然播完。恢复后等待下一次新触发。
- 手动价格线、其声音和未读单独生效。暂停期间继续接收行情并计算盘中状态、量比与排序。

## 后台声音与运行

- 不使用 macOS 系统通知，不构建原生通知应用。正式入口为现有 Python 后台服务，Safari/Chrome网页显示价格线、未读提醒并处理已读。
- 后台直接播放本地上行、下行、紧急三份短音频，不依赖网页音频、浏览器后台定时器、通知权限或 Focus 的通知允许名单。
- 每次新报警保存后独立播放两段短声：普通上行每段2声、普通下行每段3声、两种方向的紧急报警每段4声。每声140ms、起点相隔280ms，段间650ms；完整节奏预先写入本地WAV，运行时一次afplay播放。上行为合成短嘟声，下行与紧急来源和许可见[声音资源](../../data_service/alerts/sounds/SOURCES.md)。不同报警可同时播放；不使用声音队列、优先级、抢占或同symbol替换播放逻辑。播放不阻塞行情和已读处理。
- 触发记录保存失败和声音播放失败各自在 [Daily 表头状态区](../shared/chart-engine.md#chart-status) 显示 [Warning](../shared/ui-primitives.md#warning)。声音失败保留 Triggered 与当前未读，同时写日志；该次声音不自动重试，后续新事件仍尝试播放，成功后清除声音故障。
- 标记已读不播放或中断声音；已读后剩余播放不恢复该次未读提示。刷新、重连、后台重启与恢复未读均不重播。
- Mock/模拟器默认静音；只有明确的声音验收使用临时库和模拟报价启用实际播放，不读取凭证、不连接真实行情。
- 使用 README 的 Python 命令启动后台。关闭网页不停止服务；退出后台才停止检测。退出时停止所有正在播放的声音。
- 声音使用当前系统音量与输出设备。系统静音、输出接到其他设备时可能听不到；不修改用户音量或设备设置。
- Mac 真正休眠、关机或后台退出时无实时检测；恢复后仍按首价建立起点，无补报。macOS 26/27 均需实机听辨，不能用播放命令返回成功代替。

## 事件与传输

- [Alert 库](data-access.md#按任务查文件)的表由提醒模块维护。手动线共用 alerts 表与 expires_at。focus_only 表示只按 Focus 检测，其他线按 Focus/Holdings 并集检测。unread 以 symbol 为主键，保存最新 direction、level、fired_at 与 source。paused_auto 按现有服务时钟和美东日期清理。
- AlertEngine共用_clean_unread，用已有_regular_day同时校验当前时刻和fired_at是否属于同一Regular，并合并原scope清理。构造、maintain和state输出都经过此入口；跨收盘清理不等待scope_known，不改价格线，不增加期限字段、任务或Massive/Refresh依赖。
- Workbench 校验 Scan 所选 symbol 并向 AlertEngine 提交创建。AlertEngine 由既有报价入口和当前归属判断资格，退出 Focus 时清理对应 focus_only 线的比较起点。create/rearm/delete 管理同一份价格线。read(symbol) 只清未读。前端 `alerts.ts` 的显示与编辑使用发起手势的图表所显示的 symbol。
- AlertEngine.notify 是唯一报警入口。自动来源分为 Candidate ADR（Focus、Entry）、持仓 ADR 和 EMA，暂停 gate 在同一入口。手动触发将 Triggered 和未读在同一事务提交。提交成功后交给 sound.play。Intraday State 在 Candidate 首次有效状态及上行降级时调用 withdraw_focus_adr，按来源和触发档位删除失效记录。
- sound.py每次play建立独立任务，一次afplay播放完整两段WAV。beat_offsets是资源生成与播放节拍的共同来源；播放器启动后按实际本机时钟发布pulse_at，沿用现有Alert WS。playing每symbol仅输出最新任务的symbol/fired_at/pulse_at；旧任务仍可自然播放完，前端只响应当前未读fired_at的节拍。没有队列、抢占、历史或逐帧消息。退出取消任务并终止播放器；scripts/build_alert_sounds.py只用于离线准备资源。
- GET /v1/alerts 和 WS alerts 提供 revision、alerts、unread、eligible_symbols、paused_auto_symbols、scope_known、sound、error。unread 项包含 symbol、direction、level、fired_at。POST 接受 create、rearm、delete、read 和 pause_auto，pause_auto 携带 symbol 与布尔 paused。M 与共用圆形按钮调用同一操作。
- 每个WS连接把自己的asyncio.Event登记到AlertEngine.watchers；持久化或播放状态变化唤醒既有发送循环，退出移除登记。沿用同源校验与唯一stream，不建立消息总线或新服务。

## 验收边界

- Regular 两方向、到达、跳价、同秒不同价格、重复/旧 snapshot；扩展时段不触发、不更新起点，新 Regular 日和重启/恢复首价不补报。
- 鼠标水平线价格、两位小数、同 symbol 多 Alert、Scan/Monitor 共用、不同周期同步、选择/退格/拖动与原生图表手势。
- Discover/Excluded 原位画线，保存和改价独立于名单归属。入 Focus 后从新报价起算，离开后暂停检测并保留价格线。日图与盘中图各自就绪时可操作。
- 持久化、Triggered 不重复、拖动重新激活、已读不修改价格线/generation、到期及 Focus/Holdings 联合范围、当天清仓保留和次日移除。
- 未读提醒、选图即读、到期、Focus ADR 撤回、当天暂停与手动线独立；网页在后台或退出时仍有声音；声音只随新触发播放、失败提示和退出清理，以及两版 macOS 的实际听辨。

仅在明确启用时听辨三种声音。提醒模块不调用交易接口，不新增 Atomic feature 自动设线。
