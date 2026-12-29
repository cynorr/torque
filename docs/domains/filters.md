# Tag 与原子特征

- **Backend** `data_service/preferences.py` · `data_service/list_rules.py` · `data_service/features/atomic.py` · `data_service/features/events.py`
- **Frontend** `ui/src/board.ts` · `ui/src/tags.ts` · `ui/src/list.ts` · `ui/src/tag-appearance.ts`
- **Verify** `tests/test_atomic_features.py` · `tests/test_list_rules.py` · `tests/test_earnings_rules_real.py` · `ui/tests/scan.test.mjs`
- **Shared** [ui-primitives](../shared/ui-primitives.md)

## Tag 与 Section

逐股 Tag 由保存的 atomic feature 和财报倒计时条件计算，可同时匹配多个。每日从当前截面重新计算。

潜力 section 来自保存的潜力 Tag，例如 Surf-10、Surf-20、Bounce-10、Bounce-20。多标签按保存顺序选主 section。拖拽可调整主 section 和顺序，逐股 Tag 仍按条件匹配。同一 symbol 只显示一行。

Tag 的用途固定为 Setup、Earnings、Extended、Broken、Under-50 或 Label；Earnings对应In 14 Days机器section。Setup 用于 Discover/Focus 的潜力 section；Label 仅辅助观察，适合后续 prior-run 等局部特征。显示名称可修改，用途不随改名变化。缺少用途的旧定义按名字识别 Extended / Broken / Under-50，其余已有形态 Tag 转为 Setup；已保存的用途优先。当前 Under-50 Tag 使用 `ma_arrangement = under50` 条件，均线排列含义见 [Atomic Feature 参考](#3-ma-arrangement)。分类使用保存的条件，不按名称硬编码条件。

Section 支持折叠、内部排序和跨 section 拖拽。新进入 section 的股票放到队首，同 section 内保留人工顺序。允许盘中操作改变 section；本次不新增基于实时 Quote 的形态规则。

### 维护规则

从 `data_service/features/atomic.py` 和 `features/events.py` 查事实，从 `list_rules.py` 查匹配和归属。新增条件先定义单位、可见时刻、边界与缺值，补正反例，再按用途决定是否参与分组或淘汰。改变事实时同步本页，改变归属时同步[名单规则](watchlist.md#每日规则)。

服务启动读取 `runtime/preferences.json` 的 `tags`。以 ID 关联行与 Section，保留人工定义、顺序及外观。后端独立计算，界面只显示分组与行内图标。显示偏好写入范围见[接口](../shared/transport.md)。缺少外观时使用默认图案，不写回。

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

- MA10、MA20、MA50 和无 MA 关联分别取 palette.blue、yellow、red、tagNeutral。例如 Surf-10 / Bounce-10 同为蓝线，Surf-20 为黄线；已存颜色优先。颜色只用于展示。
- 背景可选全透明或极浅毛玻璃；默认极浅灰 **#e5e7eb** 毛玻璃胶囊，无 border。保持低 opacity，主景线条承担识别作用；平台不支持模糊时可呈现极浅灰。
- List 中图形容器高度为行字体的 **0.9 倍**，宽高比 **1.5**。当前 Web 字体 12px，对应高 **10.8px**、宽 **16.2px**。行内数量与列宽见 [List UI / 行与格式](../shared/ui-primitives.md#行与格式)。
- 每个新 Tag 都绑定图案与外观；可先用 `label`，以后更换。外观独立于名称、用途和条件，改名不重新推断已保存图案。新增专用图案时更新本表与实现，保持已有 Icon ID 的含义。

## 财报排除

`days_to_earnings`为下一次尚未发布财报的日期减当前美东日期，按自然日计算，允许为空。`In 14 Days`使用Earnings用途（role=earnings）及`0 ≤ days_to_earnings ≤ 14`条件，包含今天和第14天；缺失不匹配，不用999代替。阈值保存在该Tag的普通filters中，不增加独立配置或专用匹配函数。

当前有效名单使用这项特征，扫描日K即使截至昨日，财报倒计时仍从今天计算；历史Scan不回算财报，不把当前结论写入历史截面。日K和财报原始缓存各自保存，倒计时只在内存名单特征中补入，不修改日K表或scan.json。没有当日行情记录的保留成员也可使用财报日期。

Additional Info成功加载缓存后即可计算；财报日程成功提交并更新内存后通知Workbench自动重分类。美东自然日变化也重新计算，不要求当天网络请求成功。失败沿用上次成功缓存，完全无日期则为空；不等待公司资料、历史或远期财报下载，不影响Scan Ready。更新不重跑候选/排名/行情特征，也不执行Refresh的人工状态清理。

此项为最高优先级的机器section；Hidden七天屏蔽、当天人工Discover/Focus保留、Focus自动淘汰以及非候选淘汰后退出仍按上述名单规则执行。机器财报Excluded同样不保存跨日成员身份。财报日程仍为第三方预估，不增加其他来源或额外告警。

## 1. 共同口径

- 单位为 `ticker + date`，每行只使用截至目标日期的行情。
- 默认窗口为最近 5 个交易记录，包含当天；按 ticker 的交易序列计数，不按日历日计数。
- `O/H/L/C` 分别为开盘、最高、最低、收盘。`body_low = min(O,C)`，`body_high = max(O,C)`。
- EMA10、EMA20：以首个收盘价初始化，`EMA_t = α C_t + (1−α) EMA_(t−1)`，`α = 2/(周期+1)`。
- SMA50：最近 50 个收盘价的算术平均，未满 50 条时为空。
- `TR = max(H−L, |H−前收|, |L−前收|)`；首日使用 H−L。
- ATR20：首 20 个 TR 平均值作为起点，此后 `ATR_t = (19 ATR_(t−1) + TR_t)/20`。
- EMA、ATR、连续天数、最近事件均使用全部可用历史；可用历史之前的事件不可推断。
- `k` 表示以 ATR 为单位的距离或跨度。除特别注明外，当前价格距离使用当前 ATR。
- 数值缺失保留为空，不当作 0。已启用的条件不匹配空值。
- 窗口统计要求完整窗口及所需指标；已有ADR / MDV / RFL 允许使用不足窗口的现有记录。

## 2. 基础筛选与连续指标

Price、ADR20、MDV20 属于[候选基础条件](massive.md#独立配置与处理顺序)，不进入 Tag。RFL 只提供数据和排序。Scan 与 Daily 共用[指标口径](../shared/data-contracts.md#唯一指标口径)。

## 3. MA arrangement

统一字段为 `ma_arrangement`，每个 ticker 只有一个类别：

| 界面 / 存储值 | 定义 |
|---|---|
| EMA10 lead / `ema10_lead` | EMA10 > EMA20 > SMA50 |
| EMA20 lead / `ema20_lead` | EMA20 > EMA10 > SMA50 |
| Under 50 / `under50` | SMA50 > EMA10 > EMA20，或 SMA50 > EMA20 > EMA10 |
| Straddle / `straddle` | EMA10 > SMA50 > EMA20，或 EMA20 > SMA50 > EMA10 |
| Others / `others` | 均线均有值，但至少两条严格相等 |
| Missing / `missing` | 必要均线尚未形成 |

上述四种主类别只覆盖严格排列。相等不自动归入 lead、Under 50 或 Straddle。分类按钮可多选，同字段所选类别之间 OR，与其他字段之间 AND。

该字段用于描述均线相对位置，斜率另由 Geometry 描述；均线排列本身不等同于上涨或下跌速度。

## 4. Invalidation：EMA 带的距离与持续时间

令 `band_high = max(EMA10, EMA20)`，`band_low = min(EMA10, EMA20)`。

| 字段 / 界面 | 定义 | 用途 |
|---|---|---|
| `extended_k` / Above EMA band | `(C−band_high)/ATR20` | 衡量收盘向上偏离 EMA 带的程度；正数为高于上沿，负数为低于上沿 |
| `broken_k` / Below EMA band | `(band_low−C)/ATR20` | 衡量收盘向下偏离 EMA 带的程度；正数为低于下沿，负数为高于下沿 |
| `below_days` / Consecutive closes below band | 截至当天连续满足 `C < band_low` 的交易日数 | 区分首次跌破与持续跌破 |

连续比较使用各日自己的 EMA 带；不受五日窗口限制。当天 `C ≥ band_low` 即重置为 0，包括刚好相等。

不再计算或存储 `EXTENDED` / `BROKEN` flag。例如，后端把 `broken_k ≤ 1`、`below_days ≥ 2`、`ema20_slope_5d ≤ 0` 定义为 Broken Tag，表示连续跌破至少两日、跌破深度不超过 1 ATR、EMA20 斜率非正。名称不改变公式；这个示例包含斜率等于 0 的情况。

## 5. Geometry：方向与速度

对最近五日某个价格序列 `x_0…x_4`，计算所有 `i < j` 的 `(x_j−x_i)/(j−i)`，取中位数，即 Theil–Sen 原始斜率。再除以当前 C 并乘以 100：

`normalized_slope = median(pairwise slopes) / 当前 C × 100`

单位为 `%/交易日`。正数为向上、负数为向下、0 为水平。使用交易记录下标，不按跨周末的日历时间扩大分母。中位数减少单点异常对斜率的影响。

| 字段 | 价格序列 | 用途 |
|---|---|---|
| `low_slope_5d` | L | 低点抬高或降低的方向 |
| `high_slope_5d` | H | 高点扩张或回落的方向 |
| `body_low_slope_5d` | min(O,C) | 实体下沿的方向，减弱下影线影响 |
| `body_high_slope_5d` | max(O,C) | 实体上沿的方向，减弱上影线影响 |
| `close_slope_5d` | C | 收盘价格路径的方向 |
| `ema10_slope_5d` | EMA10 | 短期均线方向 |
| `ema20_slope_5d` | EMA20 | 较慢的短期均线方向 |
| `sma50_slope_5d` | SMA50 | 中期均线方向 |

所有斜率都用当前 C 归一化，不是五日收益率，也不各自除以该序列起点。

## 6. Tightness：近期跨度

| 字段 / 界面 | 定义 | 用途 |
|---|---|---|
| `body_range_k_5d` / Body range · 5d | `(max(body_high)−min(body_low))/当前 ATR20` | 五日全部实体覆盖的跨度；不是实体长度的均值 |
| `close_range_k_5d` / Close range · 5d | `(max(C)−min(C))/当前 ATR20` | 收盘聚集程度 |
| `median_true_range_k_5d` / Typical daily range · 5d | `median(TR_t/ATR20_t)`，取最近五日 | 典型单日波幅；每一天使用自己的 ATR |

数值越小通常表示相应维度更紧。实体跨度、收盘跨度和单日波幅描述不同现象，可在 Tag 中独立组合。

## 7. Support：价格与目标 EMA 的关系

以下每项分别计算 EMA10、EMA20 两套，字段前缀为 `ema10_` 或 `ema20_`。下表 `M` 表示目标 EMA。

| 字段后缀 / 界面 | 定义 | 用途 |
|---|---|---|
| `close_distance_k` / Close distance | `(当前 C−当前 M)/当前 ATR20` | 收盘在均线哪一侧、离均线多远 |
| `low_distance_k` / Low distance | `(当前 L−当前 M)/当前 ATR20` | 当日最低价在均线哪一侧 |
| `low_abs_distance_median_k_5d` / Typical low distance · 5d | `median(abs(L_t−M_t)/ATR20_t)` | 五日低点通常离均线多近；取绝对值，不区分上下 |
| `touch_days_5d` / Low touches · 5d | 五日满足 `abs(L_t−M_t) ≤ 0.5 ATR20_t` 的天数 | 低点进入均线附近带的频率 |
| `close_below_days_5d` / Closes below · 5d | 五日满足 `C_t < M_t` 的天数 | 五日内收盘低于均线的累计频率 |

前两个距离带符号，正数在上方、负数在下方。Touch 的带宽仍固定为 0.5 ATR，Tag 调整的是触碰天数阈值，不会重新定义算子的触碰带宽。Close below 是窗口累计数，允许不连续，与 `below_days` 不同。

## 8. Interaction：穿越、收回与穿透

同样分别计算 EMA10 / EMA20。定义：

- 下穿：前一日 `C ≥ M`，当天 `C < M`。
- 上穿：前一日 `C < M`，当天 `C ≥ M`。
- Reclaim：当天 `L < M` 且 `C ≥ M`。只看当日低点与收盘，不要求前一日收盘在均线下方。

| 字段后缀 / 界面 | 定义 | 用途 |
|---|---|---|
| `days_since_close_downcross` / Since close down-cross | 最近一次下穿距今的交易记录数 | 下穿事件的新近程度 |
| `reclaim_count_5d` / Reclaims · 5d | 最近五日满足 reclaim 的天数 | 日内跌破后收回的频率 |
| `days_since_reclaim` / Since reclaim | 最近一次 reclaim 距今的交易记录数 | 最近收回发生在何时 |
| `close_cross_count_5d` / Close crosses · 5d | 五日窗口内部四对相邻收盘的上下穿次数 | 收盘在均线两侧往返的频率 |
| `max_penetration_k_5d` / Deepest penetration · 5d | `max(max((M_t−L_t)/ATR20_t, 0))` | 五日最深的日内向下穿透，未穿透时为 0 |

事件当天 `days_since = 0`，昨天为 1；无事件为空。最近事件搜索不限五日。五日 cross 最大为 4，不计窗口第一天从窗口外带入的穿越。Reclaim 最多为 5，同一天可以同时是 close cross 和 reclaim。

## 9. 字段与匹配契约

不同条件同时成立，分类字段内任选一项。数值上下限包含等号，maxExclusive 指定开上界。无有效条件的 Tag 不参与匹配。财报日期仅在内存补入，见[财报排除](#财报排除)。
