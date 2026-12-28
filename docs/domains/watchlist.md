# 名单归属、分类与生命周期

- **Backend** `data_service/research_list.py` · `data_service/workspace.py` · `data_service/list_rules.py` · `data_service/workbench.py`
- **Frontend** `ui/src/research.ts` · `ui/src/list.ts` · `ui/src/board.ts` · `ui/src/scan.ts`
- **Verify** `tests/test_workspace.py` · `tests/test_list_rules.py` · `tests/test_scan_integration.py` · `ui/tests/scan.test.mjs`
- **Shared** [ui-primitives](../shared/ui-primitives.md)

Scan 和 Monitor 共用一份名单。Tag 条件、用途及财报门槛见[筛选](filters.md)，快捷键、拖动与搜索见[操作](list-interactions.md)。

## 三个列表

| List | 用途 | Section |
| --- | --- | --- |
| Discover | 合并[股票 RFL 三榜和独立 ETF 候选](massive.md#独立配置与处理顺序)，等待选入 Focus | 按潜力 Tag 分组，未匹配为 Unclassified |
| Focus | 正式关注、实时看盘；成员跨日保留 | 按潜力 Tag 分组，未匹配为 Unclassified |
| Excluded | 当日机器排除与人工屏蔽 | In 14 Days、Broken、Extended、Under-50、Hidden |

同一 symbol 在三个列表中只有一个归属。Holdings 独立，同 ticker 底层行情去重。持仓和活动订单只屏蔽常规名单显示，清仓例外见[清仓回归 Focus](#清仓回归-focus)。

Scan 全局搜索使用本地 Massive bars，确认新股后复用 add 保存为当日人工 Discover，并加入已有 Pinned 区首位、选中日 K。人工 Discover 在普通重新分类和同日重启后保留，点击 Refresh 后清除人工保留资格，Setup/负面 Tag 如实计算，在显式 Refresh 前不因候选门槛或负面规则被移走；不伪造 candidate 或市场排名。新完成日或显式 Refresh 清理时删除人工 Discover 与全部 Pin，无跨日保留要求；需要长期关注时使用现有移入 Focus 操作。已有 Discover 搜索结果可置顶并选中，已有 Focus/Excluded 只选中、不改归属；Focus section 的显式新增保留原用途。

## Index

正式 Scan 的 Focus 与 Monitor 共用顶部 Index，默认 IXIC、QQQ。首次修改后按显示顺序原子保存至 `runtime/index.json`，空数组表示已清空。跨日、Refresh、持仓屏蔽和 RFL 排序均不改变参考行。历史 Scan 使用当前参考目录，行情截止所选日，禁止编辑。

Index 独立于三名单及 Focus 计数。相同品种可同时出现在参考区、普通名单或持仓，只复用行情。参考身份不参与 Tag、来源组、Pin、In Play、提醒、自动回归、研究推荐或交易。参见[操作](list-interactions.md#index)、[行情来源](longbridge.md#定位与范围)和 [Q 预览](../shared/chart-engine.md#hold-q)。

## Research

Scan 的独立视图。按选中完成日 T 查下一交易日 D 的 [发布结果](research.md#留存与成本)。Research 不增加名单归属。当前日期优先各来源最近一次盘前发布，历史日期优先首次盘前发布。没有盘前版时取最早的历史研究。历史研究、历史日期和未就绪的 Scan 只读。模拟器、Scan Mock 和限定会话不加载正式研究。

- GPT 和 Gemini 分开保留。同源同股多项假设合为一行。未发布、部分发布、正式空结果和读取错误分别标明。RFL 排序与置顶不参与投影。
- 有效 Hidden 和持仓屏蔽的行分别计数，机器 Excluded 保留原原因，回原名单操作。已在 Focus 不重复加入。Discover 和名单外推荐须人工确认才按[统一入选规则](#统一移入-focus)进入 Focus。
- 浏览不创建人工 Discover、不取得提醒或交易权限。研究计划不自动改名单、订阅或提醒，过期不删除 Focus。见[操作](list-interactions.md#research)、[显示](../shared/ui-primitives.md#模式布局)和[请求校验](../shared/transport.md#状态与写入)。

## 清仓回归 Focus

账户更新时 Workbench 判断资格，`Workspace.restore_focus` 批量保存新增成员。`holding_symbols` 只控制显示屏蔽。

- 仅处理纽约当天完全平仓、无活动订单的股票。使用当前工作区已完成日的 candidate 和已匹配 Tag。须为当天候选，未命中 In 14 Days、Broken、Extended、Under-50，且不属于 Hidden。无需 Setup。人工 Focus 豁免与人工 Discover 均不改变该资格。
- 合格时保留既有 Focus 的分组、Pin 和顺序。原属 Discover 的股票按正常 Setup 规则进入 Focus 组首，清除原名单置顶，不授予人工保留豁免。后续按正常每日规则继承和淘汰。不合格时继续屏蔽，不因清仓移除既有 Focus 归属。
- 同一进程按最近一次平仓识别回归，重复刷新不撤销用户之后的 Release。再次平仓重新判断。Holdings 灰色记录与重新挂单见 [Schwab](holdings.md#当天清仓与-focus)。
## 每日规则

[杠杆 ETF](massive.md#人工-scan-etf-白名单) 只对自动 Discover 去重。当天完成分类后，若底层已在 Discover、Focus 或任一 Excluded（含 Hidden），隐藏杠杆候选。底层 ADR 不足或 RFL 榜外均可补位，不补算底层 Tag。持仓和活动订单沿用 Holdings 的实时屏蔽范围，解除后重新显示。保留人工 Discover、Focus 和 Hidden，Index 参考行不占位。

新完成交易日只继承 Focus 与未满七个自然日的 Hidden。 用户点击 Refresh 使用同一清理与分类逻辑：只保留这些成员作为输入，清除人工 Discover、人工 Focus 当日豁免、人工主 section、全部 Pin 与人工排序，随后重新匹配；Focus 仍接受下表自动淘汰。Hidden 保留原 excluded_at，不重新计时。已有数据准备状态继续复用，不重复下载或构建；保存的 Tag 定义 不清除。同日 Refresh 不更改交易日期或将当天新成员伪装成跨日 carried。Discover 与自动 Excluded 每日按当天 candidate 和保存的 Tag 规则生成，不维护跨日机器排除成员名单。完整 feature 和 Growth 范围只在 [Massive 完整特征范围](massive.md#名单完整特征范围) 维护。

| 输入 | 完成日判断 | 最终归属 |
| --- | --- | --- |
| 当天 candidate | 匹配负面条件，且不属于保留的 Focus/Hidden | Excluded 对应机器 section |
| 当天 candidate | 不匹配负面条件，且不属于 Focus/Hidden | Discover，按 Setup 分组，否则 Unclassified |
| Focus | 匹配负面条件 | 淘汰出 Focus；仍是当天 candidate 则显示机器 Excluded，否则退出当前名单 |
| Focus | 不匹配负面条件 | 继续 Focus，失去 Setup 或候选资格不影响归属 |
| Hidden | 未满七个自然日 | 保留 Hidden，跳过名单规则判断 |
| Hidden | 满七个自然日 | 解除屏蔽；仅当天 candidate 重新参与普通分类，否则退出当前名单 |

机器 section 优先级为 In 14 Days → Broken → Extended → Under-50，保留全部实际匹配 Tag。机器结果只属于当天候选，可从行情截面、当前财报缓存和保存的Tag规则重建；不保存其成员身份、section 或机器 Tag 结论。增加负面规则不增加持久名单。Setup 只负责分组，不会自动进入 Focus。

缺失特征不视为已确认的负面匹配，也不推断为 Broken；已有 Focus 不因特征或 Setup 缺失自动淘汰。无历史机器 section 需要保留或恢复。

Hidden 保留七个自然日，期间即使不在 candidate 中也保留并计算完整特征，可以提前 Release 或加入 Focus。到期的非候选无需继续计算特征或追踪。

人工加入 / 保留 Focus 当天优先，显式 Refresh 或次日首次分类重新接受规则；机器标签仍如实显示。当日人工 Discover 沿用搜索新增约定。人工主 section、Pin 与顺序在显式 Refresh 或新日清理前按当日规则保存。

## 当日置顶

置顶是独立的当日软状态，不是保存的规则 Tag，也不改变 List、主 section 或原有 section 顺序。每个 List 可置顶多个 ticker，置顶区顺序独立，Scan/Monitor 共用；取消置顶回到自己的 section。同一交易日普通保存、重分类与服务重启保留置顶；显式 Refresh 清空；同 List 内换 section 保留，跨 List 移动（含规则导致的移动）取消。新完成交易日继承名单时清空全部置顶，和当天重新计算 Tag/section 的发布流程一致。持仓屏蔽只影响可见结果，不取消置顶。

## Scan 与 Monitor

Scan 三列表日 K、指标与日分类均使用本地 Massive Daily，最新报价（含盘前/盘后/夜盘）按 [Longbridge 范围](longbridge.md#定位与范围) 共用连接。Monitor 展示 Focus 和独立 Holdings，两者使用完整 Monitor 行情。价格线操作及触发范围见 [Alert](alerts.md#创建与有效范围)。

因此 Excluded 的盘中恢复不被实时发现；每日完成日扫描发现恢复。仍希望当天实时关注的股票，应明确留在 Focus。切换模式不停止后台 Focus 行情或 Holdings 刷新。

## 明确操作

- Add to Focus：清除排除状态、加入队首、开始实时监控；重新匹配与 section 首位规则见下节。
- Hide：在 Discover 人工屏蔽七个自然日，进入 Hidden。
- Release：在 Scan 或 Monitor 结束 Focus 归属，或从 Hidden 提前结束屏蔽。当天候选按当前规则进入 Discover 或机器 Excluded，其他 symbol 退出名单。Monitor 的截面尚未就绪时可以先移出 Focus，候选由截面就绪后的日分类生成。机器 Excluded 由分类规则释放。

## 统一移入 Focus

显式加入 Focus 时，`workspace._focus` 清理来源结果，`Workbench.focus_classifications` 通过 `list_rules.focus_classification` 重新匹配并一次保存。

- 从 Discover 或任一 Excluded section 移入 Focus，使用同一流程，包括 Add to Focus 与单只 Move to Focus。
- 丢弃来源保存的 `tags`、原主 section 与 `manual_section_date`，解除排除状态；不复制 Discover/Excluded 的分类结果。只清该 symbol 的成员结果，不删除或修改 Tag 定义。
- 使用当前有效 workspace 对应的本地特征和当前已保存的 Tag 定义，复用 Focus 现有匹配逻辑重新计算全部匹配 Tag；不使用来源已保存的 Tag 列表或历史 Scan 的分类结果。
- 主 section 仅从重新匹配的 Setup Tag 中选取，多个匹配按当前保存的 Setup 顺序选择第一个，例如 Surf、Bounce；没有匹配则为 Unclassified。缺失特征沿用现有 Missing 匹配语义，不猜测、不为入选触发网络下载。
- 显式入选沿用当日人工 Focus 优先。当天保留 Focus，并显示重新计算的负面 Tag。显式 Refresh 或次日首次分类恢复自动名单规则。
- 分类完成后，将新成员放到对应 Focus section 的第一个，原有成员的相对顺序不变。
- 清理、重新匹配、section 与顺序在同一次名单操作中完成并同步保存，不先发布保留旧 Tag 或临时 section 的中间状态。
- Focus 内手动跨 section、Shift 换序或组内拖动按人工调整规则处理。
- Search/section `+` 将已有 Discover/Excluded symbol 明确加入 Focus 时，也按上述规则重新分类，不用入口预设 section 覆盖自动入选结果；全新 symbol 的 Search/section `+` 入口仍按现有新增契约处理。
- 历史 Scan 名单只读。

## 实现边界

`Workbench.start_background` 先异步补本地成员特征与分类，再启动 Focus 行情。失败保留名单、报告错误并继续行情和 Massive 准备。`_list_context` 按日期及 Focus 成员变化更新 run_id 并清理 WS 版本。显式 Refresh 准备成功（含 Ready 跳过）后重读 workspace 并调用 `reclassify(reset=True)`。普通发布与 GET 不执行该清理。

继续使用 workspace.json、现有截面和 preferences.json。旧 Focus / Wait 合并为 Focus；旧 Hidden 转为 Excluded / Hidden 并保留剩余期限。共享后台规则计算结果，不新增服务、通用规则框架或每日提醒；Quote 范围统一见 Longbridge 数据要求。

更新规则时重评已有本地截面；GET 和切页不触发下载。新 Daily / feature 成功后后台发布分类；失败保留完整旧结果并显示其日期。

## Focus 临时复核

从 Research 入选才记录 `research_source`，双来源优先 GPT。来源随 Focus 成员保留，离开时清除。普通加入或再次推荐不改来源。Research 保留各自结果。

当前工作区的 Scan 和 Monitor 按 Index → From GPT → From Gemini → Pinned → 临时复核组 → In Play → 常规组显示。对剩余未置顶行按 [Bot 指定顺序](list-interactions.md#bot-批量操作) 提取复核成员，每股只显示一次。保留持仓屏蔽、真实分类、置顶状态和监控范围。行情排名不打散批次。解散后按当前状态恢复展示。

沿用折叠、计数、方向键、翻组、删除和置顶快捷键。复核组不接受新增、拖动或 Shift 换序。Delete 在名单获焦时仍直接释放 Focus，跳过用 ↓。

## 盘中 In Play 展示

[Intraday State](intraday.md#展示与-in-play)提供当前Focus的In Play section，位于 Pinned 和临时复核组之后；原分组和Tags继续保留，价格和量能仅改变展示状态/顺序，不改真实三名单、每日Tag、主section、人工顺序或Pin。折叠不缩减后台监控，空section整个隐藏。完整聚集、稳定排序和编辑边界只在独立需求维护。

## 持久化与重读

watchdog 6 使用平台 Observer（macOS 为 FSEvents），只建一个递归 watcher；线程仅把事件派发回 asyncio loop。默认跟随 days 最新文件；显式 --workspace 监听该文件父目录并固定文件。创建、修改、移动、删除事件触发重读，无定时扫描。自身写入产生的事件在 JSON 相同情况下不重复更新。

`persistent_workspace` 是 Workspace.save、publish_day 与 reload 的同一投影。仅内存保留机器 Excluded、其分组及计算 Tag，Pin 独立持久化。excluded_at 只属于 Hidden。V2 wait/hidden 只在内存转换。外部变化由 Workbench.workspace_changed 重分类并同步行情范围。

`apply_rules` 负责 Tag 与归属，`derive_day_view` 只投影结果及 NEW。manual_section_date 和 manual_focus_date 仅当日有效。Tag 删除或改用途后人工分组回到有效 Setup 或 unclassified。缺数据不淘汰 Focus。仅跟踪指定 `--symbols` 的会话不开放名单写入。

## 分组与显示

- Scan 顶部分界线上方的末行左侧为 Discover / Research / Focus / Excluded，右侧为透明背景的日期下拉与 Refresh。日期文本用与 Tag 一致的小号中性灰，日期和 RFL 下拉共用小 V 指示。准备阶段在中部显示。分界线下方直接显示列头，Research 或错误信息按需显示。
- Discover 与全部 Excluded 仅 Scan 展示本地 Massive Daily；明确加入 Focus 后开始实时监控。
- Scan 与 Monitor 按账户屏蔽名单统一处理可见计数、搜索、导航和单只操作。符合[清仓回归 Focus](#清仓回归-focus)规则的股票可与 Holdings 灰行同时显示。
- Discover/Focus 按保存的 **Setup** Tag 顺序分组，最后是 Unclassified；Excluded 固定 **In 14 Days / Broken / Extended / Under-50 / Hidden**；前四类为当天候选的计算结果，仅 Hidden 保存人工屏蔽。一只股票可有多个 Tag、一个主 section。
- 置顶是独立显示状态，不是 Tag 定义或 section：Pinned 位于来源组之后、其余分组之前，支持多个 ticker；原 section 内不重复显示。取消置顶回到仍属的 section 与其原有顺序。置顶遵循持仓屏蔽。Scan/Monitor 共用保存顺序，置顶区可拖动及 Shift+上下重排，不受 RFL 排序影响。Monitor 只展示 Focus 的置顶区。
- Scan 与 Monitor 的折叠状态独立。非搜索状态 setup 空组也显示；搜索只显示有结果的组。
- 新进入 section 的成员放**队首**，留在同组的成员保留人工顺序。人工主 section 仅当天有效，名单归属和保存顺序按 List 设计执行。
- Default order 下，允许在 Discover/Focus setup 组内及组间拖动。落点显示行前/行后线；落在组头或空组插入队首。搜索可见行作为完整组顺序的锚点，松手立即保存。
- RFL1M/3M/6M 排序仅改变显示，禁用 Scan 普通 section 人工重排；Excluded 普通分组由规则决定，不提供人工排序。置顶区顺序独立。

## Scan 日期与准备状态

- Scan 使用截至所选日的完成 Daily，Focus 也用同一来源，无活跃 candle 或 Intraday，最新日仅叠加Longbridge最新报价的一个价格轴标签（含Overnight），历史日隐藏。图表显示所选日期；正常时隐藏独立准备状态，不重复显示 Ready 日期或完成时间。
- 日期下拉仅列已生成日。Refresh 补齐并打开最新可用日。自动完成保留历史选择和展示模式，手动 Refresh 按 [List 每日规则](#每日规则) 清理人工状态并重新分类。配置变更和指定日重算由 CLI 处理。
- 未就绪或处理中，在名单切换与日期之间显示目标日期和阶段，例如 Downloading daily / Updating splits / Building daily bars / Building features。进行中使用无底色的不定进度线，结束后恢复实线。失败原因胶囊位于日期与 Refresh 左侧的同一行。准备中可看旧日期和切换模式，Refresh 禁用重复操作。
- 实时报价故障按 [Warning](../shared/ui-primitives.md#warning) 展示；本地日 K 和 Scan 准备状态独立。有效价格轴标签的外观见 [Chart UI](../shared/chart-engine.md#colors-margins-and-reference-lines)。
