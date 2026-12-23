# 看盘服务运行逻辑

更新于 2026-12-23。见 [实现维护](development.md)、[UI](ui.md)、[图表交互](chart-ui.md) 与 [持仓显示](schwab.md)。

[运行快照](runtime-data.md#运行快照) 供本地只读分析使用。正式服务在三个模式下都独立更新行情与持仓。行情带可用的盘中量比和 [Monitor 参考指标](runtime-data.md#指标索引)。导出不改变指标的计算时机，名单、监控和交易不依赖快照文件。

## Alert 与入选规则

Scan 画线与名单操作各自保存。价格线的触发范围、持久化、图表操作与后台声音见 [Alert](alert.md)。移入 Focus 的分类与顺序见 [List 设计](list-design.md#统一移入-focus)。

Alert 悬停价格胶囊、双图改价及其删除操作见 [Alert 图表交互](alert.md#图表交互)。Alert 与十字线线型、横纵独立的自由十字线和 Vol 显示见 [Chart UI](chart-ui.md)。

三种模式共用蜡烛绘制和横轴手势，详见 [Chart UI](chart-ui.md#layout-and-shared-defaults)。Daily 的常规比例、F 纵向预览与越界显示见 [Daily setup scale](chart-ui.md#daily-setup-scale)。

当天自动报警可以盘前暂停或恢复，界面按后端保存的状态显示图标。行为见 [暂停自动报警](alert.md#暂停自动报警)。

## Intraday State

盘中状态是现有后台中的独立监控，Focus、活动 Entry 与真实余仓共享 symbol 计算，手动Alert生命周期保持独立。Regular底色始终表达当前状态，边缘波浪表达最新未读；新报警覆盖旧记录，不保存通知历史。声音随规则进入或升级发出。候选上行 ADR 未读在触发档位失效时撤回。当天暂停自动报警按 symbol 生效，手动线独立。中性状态的 ADR 显示上下行较大值，状态配色和提醒沿各自触发规则。In Play自动聚集只改变展示顺序，不改workspace、section或Tag；全部报警共享仅显示于symbol row的未读提醒，section与Holdings标题不参与闪烁或驻留，任何方式选图或更新当前chart都标记该symbol已读，不区分主动/自动或等待加载，灰线不变。未读仅在所属Regular内有效，实际收盘即失效，睡眠跨收盘在唤醒后清理；不依赖Massive或Refresh。Focus/Holdings未读导航见[List交互](list-interactions.md#未读-alert-导航)。当前Scan Focus共用同一份Longbridge状态，历史Scan不显示当前状态。完整公式、参数、范围、量比与排序规则只在 [intraday-state.md](intraday-state.md) 维护。

## 启动与接收

正式服务启动选择 `runtime/days/` 下目录名为 YYYY-MM-DD 且含 workspace.json 的最新日期，读取 focus，开始接收当前名单的 Quote 与 SDK 实时 candle，同时初始化近期行情缓存；同时接收Schwab当前展示范围的行情。显式 `--workspace` 则固定使用该文件。Longbridge 的定位、官方前复权、Regular 范围、缓存替换与刷新时机只在 [longbridge-data.md](longbridge-data.md) 维护；多账号归属与本地访问统计只在 [longbridge-accounts.md](longbridge-accounts.md) 维护，不增加看盘UI。

Quote 统一接收和校验，regular 与 extended 按时段保存最新值，quote.latest按timestamp统一提供最后报价，不写入 K 线库。最新价格、ADR盘中状态、持仓估值与手动Alert直接使用Quote。同日重启复用各周期已确认历史；下一交易日准备由现有后台持续调度，不依赖解锁操作。当天各周期SDK序列先用于图表和盘中计算，官方历史随后覆盖已闭合同timestamp，所有下游消费同一份最新值。价格状态与分钟量比独立显示，开盘不重建行情，刷新期间保留有效显示；页面选择只调整待加载数据优先级，不扩大订阅或触发下载。切模式复用三名单Quote订阅与缓存，Focus/Holdings后台持续运行。关闭网页不停止后端。

## Additional Info

公司名、行业大类/小类、市值和财报日期独立于行情和账户，允许缺失，不等待或影响系统Ready。下一次财报日期同时用于当前名单的In 14 Days排除，规则只在[List设计](list-design.md#财报排除)维护。后台单独刷新并保留成功缓存；页面选择只读本地内存。Scan 历史日期也显示当前参考信息。数据源、处理、刷新及财报文字的唯一需求见 [additional-info.md](additional-info.md)，位置见 [Chart UI](chart-ui.md#headers-and-information)。

## Holdings

Monitor 只显示 Schwab 原生账户，一个 symbol 一行。持仓、活动 Entry/Stop 和 Sold Today 与 Focus 共享底层行情，归属和选择独立。持仓及活动单屏蔽普通名单中的同一股票。[清仓回归 Focus](list-design.md#清仓回归-focus)后，灰色记录与候选行并存。主行以单一标记表示活动买单或当日买入。展开明细按券商订单区分 Entry 和保护 Stop。账户字段、标记、历史链、布局及账户刷新只在 [Schwab 账户与交易](schwab.md) 维护。

Monitor 按 Long、Short、Reduce、Stop 选择意图。开仓默认启用 Stop，关闭后金额旁显示 Market，收起保护价预设与风险估算。开仓初始股数对齐滑轨档位。开关、预设和滑轨只更新本地草稿，Send 统一提交。双图可分别改未成交多空母子单的触发价和保护价，也可单独修改已激活的保护 Stop。双图按提交确认状态区分挂单和草稿，线型见 [Trade 图形](ui.md#trade-图形)，提交规则见 [Schwab 交易区](schwab.md#交易区与图上操作)。

## Scan 与后台数据任务

正式服务默认 Monitor，也可用 --mode scan 或 --mode review。所有浏览器共享模式选择。Longbridge、Schwab 和 Alert 后台持续运行，Monitor 复用原有连接与缓存。Scan Mock 只开放 Scan，独立模拟器提供 SIM 标识的双图。

Scan 读取上游 runtime/massive/daily.sqlite3，截至选择日期最近最多1000根日 K，只有closed日图，没有实时active或分钟线。Focus 在Scan中也使用该上游来源；切回Monitor才使用runtime/longbridge/bars.sqlite3与SDK实时candle。两者复用同一Daily图表和计算，不拼接两个供应商的历史。

Massive 数据要求、拆股/整数成交量、来源时段与筛选配置统一见 [massive-data.md](massive-data.md)。Longbridge 数据要求统一见 [longbridge-data.md](longbridge-data.md)。读取、指标和图表不再做复权；两源共享格式与计算，数据互不干涉。Daily Symbol右侧可以显示本地Nasdaq目录名称，缺失正常留空，两模式共用。

全市场完成日期由上游提交 metadata.completed_date 发布；不从 MAX(ts) 猜测完成状态。页面 Refresh 补齐并打开最新可用日，完成的步骤跳过，也不重算日期下拉框当前选中的旧日。指定日重算只由 CLI 的 scan --date D 执行；不带 --date 的 scan 命令重算本地库最新完成日。GET和图表选择不生成。内置Massive准备成功后自动生成截面；显式外部SQLite入口仍只读，普通 Refresh 仅生成缺失的最新日截面，但即使准备跳过仍清理人工状态并重新分类。日期下拉框仅显示已生成的日期。

正式服务启动、新成熟交易日和手动 Refresh 共用 Massive 准备入口。Scan 优先，Review 在页间让位并保存续传进度。GET、切图和切模式仅读取。调度与失败语义见 [Massive 数据要求](massive-data.md#成熟日与调度)。

自动完成只更新正在跟随最新日的 Scan 页面，保留历史日期选择。手动 Refresh 打开最新可用日。准备中仍可看现有行情和切换模式。候选配置和目录修改由 CLI 主动重算。详见 [Massive 操作](../README.md#massive-操作)。

## Review

历史成交和 Focus 使用独立复盘名单。Daily 复用 Massive 已发布数据，与下载的盘中周期独立就绪。复盘名单独立于实时订阅、提醒和交易操作。需求、数据范围、搜索与图表见 [Review](review.md)。

三个模式预读当前名单的短窗，并为其他模式保留入口。切股先显示已缓存的行情，回看按视口连续读取本地历史。图表显示规则见 [Chart UI](chart-ui.md#chart-preloading-and-historical-windows)。

## List、Tag 与 Filter

需求背景与归属设计见 [list-design.md](list-design.md)，显示见 [List UI](ui.md#list-ui)，交互的唯一规范见 [List 交互](list-interactions.md)。

Scan 使用 Discover、Focus、Excluded 三个列表；Focus 跨日保留、两模式共享。Monitor 展示 Focus 与独立 Holdings；Discover 与全部 Excluded 的日 K 和分类使用本地 Massive Daily，Scan/Monitor均为完整三名单保留Quote；最新Scan日显示最新报价，Monitor双图也显示扩展报价价格轴标签（规则见Longbridge数据要求），不启动其完整行情或Alert。自动Excluded仅显示当天候选的规则结果、不保存成员身份；跨日只继承Focus和有效Hidden，Focus每日自动淘汰保留，非候选淘汰后退出当前名单。盘中明确入选Focus才开始完整实时监控。Scan 全局搜索确认后进入当日 Discover 置顶，不建立临时预览或跨日保存；新增与继承细则见 [List 设计](list-design.md#三个列表)。

候选按 [Massive 数据要求](massive-data.md#独立配置与处理顺序) 完成初筛和RFL排名。候选、当日人工Discover、Focus和有效Hidden计算完整特征与Growth所用RFL数值，继承成员不另行排名；详细范围见 [名单完整特征范围](massive-data.md#名单完整特征范围)。历史机器Excluded不扩大计算范围；Focus不因候选门槛、短历史或缺数据直接淘汰。启动在后台从本地Daily补齐旧截面缺少的有效成员特征，随后按名单规则分类，不触发下载。新日和重算发布后更新规则结果。

Tag 保存条件与用途：Setup用于Discover/Focus分组，Earnings、Extended、Broken和Under-50用于机器排除，Label仅辅助观察；名称不决定用途。数值条件AND、分类选项OR，缺失值不匹配，Any不排除缺失。逐股 Tag 由保存的条件计算，一只股票可匹配多个。按 Setup 定义顺序选主 section，未匹配归入 Unclassified。

Tag 选择和条件草稿只改变当前 Scan 的显示，切出 Scan 即清空。已保存的 Tag 定义参与自动分类并提供行内标记。

Tag 图案与颜色独立保存，只影响展示；改名保留已有图案绑定。编辑外观草稿继续使用已计算的匹配结果，只有修改条件才进入条件预览，不因调颜色改变名单归属或订阅。

完成日Daily和feature准备后，按 [每日规则](list-design.md#每日规则) 统一计算候选归属和Focus淘汰；机器分类不落盘。有效Hidden继续屏蔽，到期仅当天候选重新分类。分类复用已有算子和Tag匹配，不增加定时扫描。

规则 Tag 每日重算；人工调整在普通更新/重启时保留，显式 Refresh 与新日首次分类共用清理逻辑，再执行 Focus 淘汰和候选分类。清理范围、Hidden 期限及入选规则只在 [List 设计](list-design.md#每日规则) 维护。Filter 仅影响显示，不改变归属或订阅。

名单操作直接作用于单只 symbol；机器 Excluded 禁止人工释放，Hidden/Focus 释放后重新分类。快捷键、行按钮和限定自动下一只见 [List 交互](list-interactions.md)。Scan 和 Monitor 的 Focus 共用 Release，Discover 的 Hide 进入 Hidden 七天。

Scan 名单、Monitor Focus 和 Holdings 共用 Symbol 主行、方向键导航及鼠标悬停反馈。方向键选中一行后，悬停高亮等到鼠标输入恢复。详见 [名单导航](list-interactions.md#导航与快捷键)。

搜索使用三种模式共用顶栏的 Search 与 `/` 入口。Monitor 通过主账号 Longbridge context 的 static_info 验证新股票，Scan 只读本地 Daily。查询不写名单、不订阅。Add 的目标和排序见 [List 交互](list-interactions.md#search-与-add)。盘中可以调整主 section，逐股 Tag 仍由保存的条件计算。保存失败回退内存并显示错误。

一个watchdog原生事件监听days，新日期workspace出现自动跟随；Monitor始终使用最新名单，历史Scan只读。外部修改自动重读，Focus变更立即同步行情范围；已有行情状态复用，排序/主section移动不重下载。只有同时不在Focus和Holdings才退订；已有行情缓存保留；重新加入按 Longbridge 数据要求初始化。两类实时列表都为空时清空图表并保留搜索入口。`--symbols`会话始终限制指定Focus子集并禁用编辑；模拟器只写临时名单。

## 行情同步与数据质量

Longbridge 调度、重试、恢复与窗口状态统一见 [longbridge-data.md](longbridge-data.md)。各来源的共用 Bar 字段、结构校验与 OHLC 原值规则见 [upstream-daily-data.md](upstream-daily-data.md)。

## 图表周期与指标

官方 Daily、5m、15m、30m 的 closed 数据存 SQLite，SDK open candle 和指标保留在内存。Intraday 的整点 1h 从统一的 30m 序列生成。数据口径、初始化和恢复见 [Longbridge 数据说明](longbridge-data.md)。

Intraday 默认显示 1h，手选周期在当前页面按 symbol 保留，详见 [周期控件](chart-ui.md#mouse-zoom-and-periods)。所有 chart 使用统一、可人工调整的初始 bar spacing。常规可见历史长度随间距与面板宽度变化。Daily 使用近期已完成收盘中位数锚点和跨股票统一的固定线性百分比比例，横向独立缩放。远端历史、报价和价格线不扩大常规视图。Daily 的 Reset 和 F 使用已可用的图表数据，历史 Scan 保持选中日期。F 期间横向平移按常规规则读取历史窗口。Intraday 保留原生缩放。Monitor 的 Intraday 表头以当前股票的 Schwab 双边报价优先，缺任一侧时显示图表现价。图表参数和布局见 [Chart UI](chart-ui.md)。

所有图表下方面板显示成交额及后端计算的五交易日成交额比较，tooltip保留原始股数；显示与缺失规则只在 [Turnover comparison](chart-ui.md#turnover-comparison) 维护。Intraday State 的量比、等级、排序和现有报警继续使用原始 volume，本轮不迁移报警。

两模式共用 EMA10/20，Daily SMA50、Intraday SMA65，以及 Daily ADR20/MDV20。ADR20 是最近最多20根已收盘记录的 `(H-L)/L × 100` 均值，MDV20是同窗口turnover中位数；停牌/稀疏记录按实际根数取窗口，缺少成交额则 MDV20 缺失，不用 close×volume 补值。均线样本不足时不显示该线；上下界矛盾保留官方原值，也可能体现在派生指标中。

跨 closed 边界保留刚结束的根，新开放根到达后立即显示。回补期间保留有效图表，报价与账户后台持续运行。

## Monitor 页面状态

刷新与 Ready 的数据含义见 [Longbridge 数据要求](longbridge-data.md#闭合刷新失败与状态)；Loading、Refreshing、Ready 与错误的显示只在 [Chart status](chart-ui.md#chart-status) 维护。

全站故障按 [Warning](ui.md#warning) 在全局或受影响的位置显示。全局断线期间保留当前有效行情，局部提示按来源的成功结果解除。Schwab 的价差高亮见 [交易区](schwab.md#交易区与图上操作)，提交失败提示见 [风控](schwab.md#风控与写入契约)。Alert 未读状态沿用模块生命周期。

## Schwab 账户与交易

Schwab 授权失效时，Monitor 的 Holdings 提供 [Re-authorize](schwab.md#重新授权)，重新授权后自动恢复账户和 Streaming。

Monitor 的 Intraday Reset 同时刷新所选股票的 Bid/Ask。报价恢复规则见 [Schwab Streaming](schwab.md#实现入口与接口)。

Monitor 整合 Longbridge 看盘与 Schwab 账户、订单、成交历史和显式交易。[交易线编辑](schwab.md#交易线编辑)支持拖动、键盘和 K 线吸附，仅修改草稿。Torque 操作先显示回执，再根据券商状态更新。整单成交有声音，错过提醒可从 Holdings 打开当天 Fills。账户连接状态独立于行情。见 [Trade Feedback](schwab.md#trade-feedback)。Scan与Monitor使用同一份Schwab持仓风险身份，切换不改变账户口径或停止任务。字段、FIFO Days/整轮Sold/NEW、买卖数量档位与比例预设、共用Send及金融写入契约只在 [Schwab账户与交易](schwab.md) 维护。
