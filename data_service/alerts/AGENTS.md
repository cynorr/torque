# Alert 模块维护入口

先读项目 [README.md](../../README.md)、[开发准则](../../docs/development-principles.md)、[Alert 需求](../../docs/alert.md) 和 [开发维护 / Alert](../../docs/development.md#alert-实现)。engine.py 管业务 SQLite、状态和检测；sound.py 管后台本地音频播放，Workbench管理播放任务退出。验证事实以 docs/validation.md 为准。

- 自动盘中状态另读 [Intraday State](../../docs/intraday-state.md) 与 [模块AGENTS](../intraday_state/AGENTS.md)，不把自动状态转换成手动线条或卡片。全部报警走AlertEngine.notify统一持久化未读，再由sound.py独立播放；无队列或优先级，许可随音频资源保留。
- `docs/alert.md` 是 Manual Alert 的唯一需求入口，不在本文件复制价格精度、期限、快捷键或 UI 数值。当前用户要求优先。
- Engine 是现有 Python 进程中的独立模块，由 Workbench 管生命周期；不依赖 Chrome、图表选择、网页连接或 Scan/Monitor 展示模式，不新增服务、消息中间件或通用适配框架。
- 只消费共用行情校验入口接受的 Regular 最新价；不引入 SDK context 或直接请求券商。起点、跨日和恢复规则严格遵循 Alert 需求，不使用扩展时段或历史数据补报。
- Alert 按 symbol 归属，每条有独立 ID；不按模式、日期、周期、来源或持仓批次拆分。创建价来自鼠标水平线，不转换 Scan/Monitor 价格口径。
- 保存与触发资格独立。Scan 创建的线需要当前 Focus 才参与检测，其他线使用 Focus/Holdings 并集。期限共用。完整规则见 [Alert](../../docs/alert.md#创建与有效范围)。
- Workspace 归属与同步保存仍由 `workspace.py` 管理，Tag 匹配仍由 `list_rules.py` 管理；Alert 模块不直接改 workspace JSON，也不改变 Holdings 的归属/清仓语义。
- 独立 SQLite 保存 Alert 与每个 symbol 最新未读，成功写入后返回或播放。手动触发状态与未读同事务。read(symbol) 清未读。新报警直接覆盖方向、等级、来源和时间。自动暂停按美东日期持久化，自动来源在 notify 统一判定。候选 ADR 降级只能撤回同来源且档位失效的未读。
- 未读只在所属Regular内有效，复用时钟、交易日历与fired_at，在构造、既有维护和状态输出前统一清理；跨收盘清理不等scope_known，不依赖Massive、Refresh或workspace日期，不新增期限字段/调度。前端所有选图与当前chart更新均可read，不做主动/自动、停留或渲染完成区分；详细规则只维护在Alert和List交互需求。
- 声音直接由后台调用系统音频命令播放，不构建原生应用或请求通知权限。触发写入和声音故障分别显示在 [Warning](../../docs/ui.md#warning) 的 Daily 头部状态区。新事件才播放，刷新/重连/恢复未读不重播，退出时停止全部在播声音。Mock默认静音，实际听辨须明确启用。
- 图表使用公开 API，遵循 [Chart 首要准则](../../docs/chart-ui.md#implementation-principle)；图案只维护在 [Logo / Icon](../../docs/ui.md#logo--icon)。UI 全英文；TypeScript 在 `ui/src` 维护并按要求构建。
- 只提供后续函数入口，不新增 Atomic feature 自动设置、算子、下单或该未来功能的测试。
- 验证优先使用现有真实数据/服务，明确 symbols、时限与结束条件；定向用例只补本次必要边界。模拟器只写临时库、不读凭证、不自动回退真实 API。不建立故障注入、回放、压力或恢复框架。
- 变更需求同步 `docs/alert.md`，职责/接口同步 `docs/development.md`，名单入选同步 `docs/list-design.md`，相关总入口保留链接；验证事实写 `docs/validation.md` 的日期、环境、覆盖与未覆盖范围。

- `notify` 是手动与自动报警的唯一入口，保留上下行与等级；`sound.py`共用beat_offsets生成完整节奏并发布实际节拍，前端复用Symbol模板。只输出每symbol最新在播任务；旧播放不覆盖新未读。配色和波浪只在UI模板维护，不在报警模块复制。
