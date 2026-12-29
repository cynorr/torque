# 人工 Scan 的结构事实、分层与名单政策

- **Backend** `data_service/preferences.py` · `data_service/list_rules.py` · `data_service/features/facts.py` · `data_service/features/triage.py` · `data_service/features/events.py`
- **Frontend** `ui/src/board.ts` · `ui/src/tags.ts` · `ui/src/list.ts` · `ui/src/tag-appearance.ts`
- **Verify** `tests/test_atomic_features.py` · `tests/test_list_rules.py` · `tests/test_earnings_rules_real.py` · `ui/tests/scan.test.mjs`
- **Shared** [ui-primitives](../shared/ui-primitives.md)

## Tag 与 Section

股票从整个基础合格池计算。Discover 的股票视图为 Setups、Momentum 或两者混排的 All。ETF 单列。Other trends、Waiting、Unknown、No Setup 初始折叠，搜索可见。只有人工加入但没有自动结论的行或无分层的旧截面可能使用 Unclassified。Focus 的人工 Tag 分组独立。

### 维护规则

- [开发定稿](../../planning/manual-scan/development.md)维护逐项定义和验收。事实来自 [facts.py](../../data_service/features/facts.py)，窗口与横截面来自 [snapshot.py](../../data_service/features/snapshot.py)。组合、门槛和自动顺序只在 [triage.py](../../data_service/features/triage.py) 实现，发布变更时提升规则版本。
- 大趋势通过后，推动及回撤符合条件且靠近前高或回踩上升均线的股票进入 Setups。双路命中保留一行。过趋势且未到位的同池强股可进入 Momentum。按 [Base 净涨幅](../../planning/manual-scan/development.md#排序)降序看图。局部阻力、LL 和破谷只提示。RFL 供查阅。技术信号不进入 Excluded，不自动写入 Focus。
- `scan.json` 保留完整事实和判定。列表只传展示摘要。历史截面没有对应结论时不补写。显示偏好、手动分组和图标与自动判定独立。[名单](watchlist.md#每日规则)定义归属和生命周期。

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

下一次尚未发布财报的日期减当前美东自然日为 `days_to_earnings`。[earnings_window](../../data_service/list_rules.py) 唯一判定 0 至 14 天，含首尾。缺失不命中，历史 Scan 不使用今天的日程。有效名单从独立缓存补入，不修改日线或 scan.json。日程更新或美东换日后重分类，不重新筛市场，不清理人工状态。

## 1. 共同口径

沿用 [同源日线指标](../shared/data-contracts.md#唯一指标口径)。EMA10/20 从首收盘初始化，SMA50 满 50 根，Wilder ATR20 先取 20 根 TR 均值再递推。显示取整不参与条件判断。近 252 日高点和短历史可见高点分开。均价线只描述既有成交价格，候选支撑不保证未来买盘。
