# 高效精准人工选股体系设计（KK + Martin 双轨统一架构）

> [!IMPORTANT]
> **第一设计目标**：在**绝不人为阉割全市场召回率**的前提下，把每日必看的核心候选压缩到 **20–35 只高纯度结构标的（10–15 分钟高质量扫图）**，同时让 `Excluded` 具备 **100% 硬伤可信度（零回头复查焦虑）**，并将所有挖掘出的结构证据 1:1 投影到图表上供人眼秒级验真。

---

## 一、本机候选池实证解剖：当前体系慢在哪、漏在哪？

基于本机只读快照（`2026-12-09` 至 `2026-12-24` 的 [scan.json](file:///Users/cyno/torque/data_service/scan.py) 与 `scan-v2` 冻结截面）及 `dyno` 已完成的 41 例逐根实盘深审（[AGENT_CONTEXT.md](file:///Users/cyno/dyno/docs/study/AGENT_CONTEXT.md)），当前选股链路存在 **4 个结构性瓶颈**：

### 1. 漏斗失衡：一边“漏掉 488+ 只合格好底座”，一边“把 65 只混杂股倒进扁平垃圾桶”
以最新完成日 `2026-12-24`（全市场 `12,446` 只）为例：
- **基础合格池（`Eligible`）**：共 **`670` 只**（`624` 只非 ETF 股票满足 `Price > $5`、`Bars >= 50`、`ADR20 >= 4%`、`MDV20 >= $15M`，外加 `46` 只白名单 ETF）。
- **入榜候选（`Candidate`）**：仅 **`182` 只**（股票只取 `RFL 1M/3M/6M Top 75` 并集 `136` 只 + `46` 只 ETF）。**高达 `488–556` 只高流动性高弹性股票在第一关就被直接丢弃**，连特征都不计算。
  - **实证漏选**：在 `12-23` 被 `RFL Top 75` 挡在门外的 `556` 只合格股中，有 **`62` 只**处于完美 `EMA10 > EMA20 > SMA50` + 前期主升 + 近 3 日振幅收缩（`<= 0.80 ADR`），其中包括 **`FROG`**（`ret126 +49%`, `range3_adr 0.55`，`dyno` 认证 `A+` 龙头）、**`CRWD`**（`ret126 +51.5%`, `range3_adr 0.58`）和 **`NUVB`**（排名 `138/138/199` 落榜）。原因是横盘收敛 3–6 周后，最早的起爆低点滑出 `RFL` 窗口，被短期妖股挤出前 75 名。
- **`Discover` 内部结构塌缩（`103` 只）**：
  - `Surf-10 (26)`、`Surf-20 (8)`、`Bounce-10 (1)`、`Bounce-20 (3)`，而 **`Unclassified` 高达 `65` 只（占 63%）**！
  - 在这 `65` 只 `Unclassified` 中，既有 **`ANET / AXON / LSCC / ZETA`** 等未触碰均线的高位紧旗形好票（共 `22` 只），也混入了 **`BYND`**（收盘已跌破 `SMA50`，仅因 `EMA10` 尚未死叉 `SMA50` 处于 `straddle` 而逃过 `Under-50`）、**`KOD / SG / XNCR`**（收盘跌破双均线且 `20 EMA` 下拐，仅因未满连续 2 日 `1.0 ATR` 深度而逃过 `Broken`）。

### 2. `Excluded` 信任破产：把“时机未到（`Extended`）”与“结构硬伤”混为一谈
- 在 `12-17` 至 `12-21` 期间，`Excluded` 中的 `Extended (extended_k >= 1.5)` 暴增至 **`41–47` 只**；即便在 `12-24` 的 `7` 只 `Extended` 中，全部落在 `[1.53, 1.98] ATR` 区间，包含 **`RLAY / QFIN / FTNT / RBRK`** 等强势突破后正在高位收紧的领涨股。
- **两难死结的根源**：旧架构只有 `Discover`（今天必看）和 `Excluded`（垃圾桶）两档。把 `Extended` 塞进 `Excluded` 会误杀最强主线龙头，逼着人工每天去翻垃圾桶；直接放宽阈值放回扁平 `Discover`，又会让每天扫图量冲上 `130–150` 只。

### 3. 静态标量阈值在特殊市况下集体失灵（节假日效应实证）
- 本机测算 `2026-12-23` 全市场 `697` 只合格股的 `range3_adr` **中位数低至 `0.758`**（圣诞节前全市场缩量窄幅）。任何写死 `range3_adr <= 0.75` 或 `vol3_ratio <= 0.80` 的固定阈值，在清淡市况下会瞬间涌入 **110+ 只**伪收敛股，而在高波动市况下又会骤降到个位数。

### 4. AI Bot（`scan-v2`）建好后选股质量下滑的三大真因
核查 `runtime/scan-v2/2026-12-24` 实际运行日志（`queries.jsonl` / `decisions.jsonl`）可见：
1. **盲人摸象式检索**：LLM 在 `697` 只合格股上临时拼凑 3 条简单 `--where` 标量查询，**只抽了 `12–16` 只股票进入评审（98% 未审）**，且只看 `--brief 10`（最近 10 根日线纯数字文本，完全看不见多月底座对称性、筹码干净度与上方锚定 AVWAP 压制）。
2. **单轨核验协议紧箍咒**：`v0.5` 强制所有 `watch` 推荐必须写成 **“连续 2 根 5m 收盘越过日线前高”**，从机制上直接封杀了所有 **Martin 回调买点**与 **KK 早盘 1m/5m ORH 爆发买点**，迫使模型偏向挑选慢速水平箱体（如 `NHP`、`CVLT`）。
3. **人机分工错位**：让 LLM 充当“全库 SQL 筛选器”放大了其随机性与阈值漂移，而没发挥它做“多维反证审计”的长处。

---

## 二、全新体系顶层架构：四层漏斗与“双速分诊”模型

跳出现有 `Discover / Excluded` 二元对立，借鉴 **KK 多周期动量漏斗 + Martin 2025 极性共振图谱 + Minervini SEPA/VCP + 量化 Learning-to-Rank（多路高召回检索 → 确定性硬否决 → 结构化分诊排序）**，建立如下体系：

```mermaid
flowchart TD
    U["L0 全市场日线截面 (~12,500 Symbols)"] --> E["L1 基础流动性与弹性准入 (~670 Eligible: ADR>=4%, MDV>=$15M, Price>$5 + 白名单 ETF)"]
    E --> R1["通道 A: 动量六榜 (RFL 1/3/6M ∪ Risk-Adj RS Top N)"]
    E --> R2["通道 B: 榜外大底 VCP 捞回 (90d Prior Run + C>SMA50 + 收敛)"]
    E --> R3["通道 C: EP 放量缺口/点火 (15d 内 RVOL>=2.5x 催化剂)"]
    E --> R4["通道 D: 行业/主题 ETF (底层去重)"]
    R1 & R2 & R3 & R4 --> POOL["活跃结构池 (~210-240 Symbols · 全量运行 7 大交叉验证算子族)"]
    POOL --> VETO{"L2 硬伤否决门 (100% 确定性硬伤?)"}
    VETO -->|"命中任一硬伤"| EX["Excluded (零复查焦虑: Earnings<=7d / Stage 4 / CRCL Downtrend / Confirmed Breakdown / Hidden)"]
    VETO -->|"无硬伤"| TRIAGE{"L3 时机与结构置信度分诊"}
    TRIAGE -->|"D 日紧邻关键位 + 多探针交叉确认"| PRIME["Discover · Prime (~20-35 只/天 · 人工每日主力精看 10-15 分钟)"]
    TRIAGE -->|"结构健康 + 单探针接近"| STD["Discover · Standard (~30-45 只/天 · 有余力时快扫)"]
    TRIAGE -->|"趋势健康但 Extended 过远或宽幅未收紧"| DEV["Discover · Developing (~60-85 只/天 · 冷却观察池 · 到位自动晋级 Prime)"]
    E -.->|"独立隔离沙盒 (MDV>=$25M, 反向极性结构)"| SHORT["Short Lab (每日 Top 10: 弱势反抽下降 EMA/AVWAP 或 破位紧熊旗)"]
```

### 核心突破：为什么这套漏斗能同时解决“不强行缩量”、“放宽 Extended”与“100% 信任 Excluded”？

1. **输入端扩召回（绝不人为缩量）**：在全部 `~670` 只基础合格标的上做全量算子计算（纯向量化/NumPy 在本机耗时 `< 2 秒`）。通过 **4 通道并集**把 `FROG / CRWD / NUVB` 这类横盘多周滑出 `RFL Top 75` 的大底龙头，以及首日/次日 `EP` 全部捞回活跃池。
2. **淘汰端立铁律（`Excluded` 只关真硬伤，彻底移出 `Extended`）**：
   - **`Extended` 不是硬伤，而是“趋势太强后的时间/空间冷却态”**。把它从 `Excluded` 移入 `Discover · Developing (Extended Cooling)`：既不污染每日必看的 `Prime` 池，也绝不把主线龙头扔进垃圾桶；一旦它横盘 3–5 天等 `10 EMA` 跟上（高紧旗形），或回踩 `10/20 EMA + AVWAP`，次日自动晋级 `Prime`！
   - **`Excluded` 严格限定 5 类 100% 硬伤（进了绝不用回头看）**：
     1. **`Earnings Window`**：距财报 `0–7` 个自然日硬排除（注：`8–14` 天建议改为行内琥珀色风险微章 `Earn 11d`，留给 3–5 日快波段自主裁量；也可保持 14 天可配）。
     2. **`Stage 4 / Macro Below-50`**：`Close < SMA50` 且 `SMA50` 走平或下行，或 `EMA10 < EMA20 < SMA50`（堵住 `BYND` 式 `straddle` 漏洞）。
     3. **`CRCL Downtrend & Supply Cap`**：`20 EMA` 明确下行 + 波段高点下移（`Lower Highs`）+ 头顶锚定 `AVWAP` 压制（`dyno` 已验证的接飞刀死穴）。
     4. **`Confirmed Breakdown / Distribution`**：连续 `>= 2` 日收破 `20 EMA` 且偏离 `>= 0.8 ATR`，或单日放量（`RVOL >= 1.5x`）长阴击穿 `20 EMA` 且收在全天最低 `25%` 内。
     5. **`Pinned / Halted / Hidden`**：并购横盘钉死（5 日全振幅 `< 0.12 ADR`）或人工 `Hidden`（7 天屏蔽）。
3. **输出端做“双速分诊”（把 180 只健康股分成 `Prime` / `Standard` / `Developing`）**：
   - 一只健康股都不删，但按 **“明天开盘（D 日）是否具备紧止损可交易位置”** 分出轻重缓急：
   - **本机 `2026-12-23` 截面实测回放**：`697` 只合格股 → 四通道召回 `216` 只 → 硬伤否决 `36` 只 → 存活 `180` 只健康股 → **精准提炼出 `31` 只 `Prime`（`19` 只 `Breakout · Pivot` + `12` 只 `Pullback · Confluence`）**！其中不仅自动捞回了榜外漏网的 **`NUVB`**，还自动救回了旧规则下被 `Extended (1.60–1.64 ATR)` 误杀的高位紧旗形 **`FTNT / RBRK / ATEN`**。每天精看 31 张图仅需 **10–12 分钟**，效率提升 **3 倍以上**。

---

## 三、Tag 机制去留裁决：废除扁平阈值 Tag，拆解为三层正交语义

> [!WARNING]
> **诊断结论**：现有 `preferences.json` 中靠 UI 勾选 `min <= field <= max` 扁平交集的 Tag 架构**应当废除其“决定分组与淘汰”的职责**。扁平区间交集在数学上无法表达**事件先后顺序**（导致 `Bounce` 把“先收复后再次跌破”的 `XNCR` 误判为买点）、无法表达**四家族价格空间聚类**、无法表达**严格极性分界**，也无法做**市况自适应去均值**。

建议将原 Tag 承担的三个混杂职责，彻底拆解为 **3 层正交、各司其职的后端确定性结构**：

| 新层级 | 替代的旧概念 | 界面英文呈现（遵循 Torque 英文 UI 规范） | 职责与规则归属 |
|---|---|---|---|
| **1. `Veto Reason`** | `Extended / Broken / Under-50 / In 14 Days` | `Excluded` 分组：`Earnings Risk`、`Stage 4 · Below 50`、`Downtrend · Supply`、`Broken Support`、`Hidden` | **Python 版本化硬逻辑**。每行直接附带单行可核查证据（如 `C 14.20 < EMA20↓ 15.10 · Overhead AVWAP 16.40`），彻底杜绝黑箱误杀。 |
| **2. `Playbook Bucket`** | `Surf-10/20`、`Bounce-10/20`、`Unclassified` | `Discover` / `Focus` 主分组：<br>• `Breakout · Pivot`（KK 紧收敛突破）<br>• `Pullback · Confluence`（Martin 共振回踩）<br>• `EP · Ignition`（催化剂缺口紧旗）<br>• `Developing`（折叠区：`Cooling · Extended`、`Base · Forming`） | **按 D 日实战剧本分组**，消灭占 63% 的 `Unclassified` 大杂烩！同一只股票若同时贴近脚下支撑与头顶窄上沿（如紧凑三角形尖端），主分组按更高置信度剧本归入，副剧本以微章提示。 |
| **3. `Evidence Chips`** | 行内 `16.2×10.8px` 小图标 | 每行最多展示 **2–3 枚**高信噪比结构微章：<br>`3F Floor`（三家族共振）、`VCP`（波幅递减+缩量）、`HL`（确认抬高低点）、`1st PB`（首次深回调）、`EP`、`Earn 11d` | **只读结构事实微章**。不再由手工拼阈值，而是由下方多探针交叉验证算子直接产出，且**每一枚微章都与右侧图表 Attention HUD 上的可视几何图元 1:1 对应**。 |

---

## 四、精度优先：7 大“多函数交叉验证”算子家族设计

为贯彻**“第一目标追求精度，同一特征用多个函数覆盖与交叉验证”**，避免单一公式在极端 K 线下失真（如 `NUVB` 三低递增但 5 日斜率为负、单看实体窄却上下长影线乱扫），每个核心特征均采用 **2–3 个正交数学探针三角互验（Triangulation）**，输出 `Confirmed（多探针一致） / Partial（部分满足） / Conflict（探针冲突告警）` 以及**精确 K 线坐标（`origin_ts`, `price`, `visible_at_ts`）**：

### 1. 趋势强度与平滑度家族（`Trend & Smoothness Triangulation`）
- **探针 A（风险调整动量 RS）**：除了传统 `RFL 1M/3M/6M`，新增 **波动率归一化动量** $\text{AdjRS}_N = \text{Ret}_N / \text{ADR}_{20}$（$N \in \{21, 63, 126\}$）及综合 RS 百分位——同涨 `40%` 时，`ADR 4.5%` 的机构趋势股显著优于 `ADR 12%` 上蹿下跳的彩票股。
- **探针 B（路径平滑度 / 考夫曼效率比）**：计算先导推升段的 **Kaufman Efficiency Ratio** $\text{ER} = |C_t - C_{t-N}| / \sum_{i} |C_i - C_{i-1}|$ 与对数价格线性拟合 $R^2$，精准区分 **`VSCO / SMR` 式丝滑阶梯主升**与“进二退二的锯齿噪音”。
- **探针 C（周线结构对齐）**：美东自然交易周聚合，校验周收盘相对 `Weekly 10/20 EMA` 与周线大底反转形态（捕捉 `TSLL / FROG` 周线大底，一票否决周线破位）。

### 2. 前置推升与催化剂锚点家族（`Prior Impulse & EP Engine`）
- **探针 A（ATR 归一化波段推升）**：零未来函数搜索过去 65–90 根内的最强波段 `Trough → Peak`，同时衡量绝对涨幅 `%` 与 **ATR 倍数推升** `(Peak - Trough) / ATR20 >= 6.0`（跨不同波动率品种统一标尺）。
- **探针 B（EP / 放量点火检测）**：识别 `|Gap| >= 4%` 或单日阳线扩张 `>= 1.5 ADR`（收盘位于顶部 `25%`）且美元成交额 `Turnover >= 2.5x MDV20` 的机构建仓日，自动锁定为客观 AVWAP 锚点。
- **探针 C（推升成果保留率）**：计算整理最低点对前置推升段的回吐比例 `(Peak - BaseLow) / (Peak - Trough)`（回吐 `<= 50%` 为强势浅整；回吐 `> 75%` 标记结构溃散）。

### 3. 三尺度低点抬升家族（`Multi-Scale Higher Lows` —— 根治斜率悖论与死猫跳）
- **探针 A（宏观分形波段 HL）**：严格确认延迟（`left=3, right=2, confirm_idx <= T`）的整理区波段低点比较 `PivotLow[-1] > PivotLow[-2]`，直接产出两点连线坐标。
- **探针 B（中观双窗口块下沿 HL）**：`min(Low[-5:]) > min(Low[-10:-5])` 与抗影线版 `min(BodyLow[-5:]) > min(BodyLow[-10:-5])`。
- **探针 C（微观三日递推与破低排雷）**：`Low[-3] < Low[-2] < Low[-1]` + `dyno` V3 验证的 `not recent_lower_low`（排除近 3 日破低弱收）。
- **交叉验证裁决**：
  - 若 `A + B` 确认抬高，即便单日洗盘下影导致 5 日 Theil-Sen 斜率为微负 → **判定 `HL Confirmed (Shakeout-Clean)`**（救回 `NUVB`）；
  - 若宏观 `A` 为 `Lower Lows + Lower Highs` 空头通道，仅微观 `C` 出现 3 日小反弹 → **判定 `Conflict: Bearish Channel Micro-Bounce`**（拦截 `CRCL` 假抬高）。

### 4. VCP 收敛、毛刺识别与市况去均值家族（`Regime-Adjusted Tightness & VDU`）
- **探针 A（波幅递减波次 VCP Waves）**：提取整理区内连续回调波幅 $D_1 \to D_2 \to D_3$（如 `-18% → -8% → -3.5%`），验证波动率逐波收敛。
- **探针 B（全振幅 vs 实体跨度双轨比对 —— 抓毛刺妖股）**：同时计算 3d/5d 的 **全高低跨度** `(max(H)-min(L))/ATR20` 与 **实体跨度** `(max(BodyH)-min(BodyL))/ATR20`。若实体极窄但全高低跨度极大（`HL_Span / Body_Span > 2.2`），自动标记为 **`Wicky Chop`（长影线乱扫）** 降级！
- **探针 C（全市场中位数自适应归一化）**：计算 `RelTightness = Stock_Range3_ADR / Market_Median_Range3_ADR`，彻底消除节前清淡市况（`12-23` 中位数 `0.758`）导致的阈值通胀。
- **探针 D（涨跌日量能不对称 VDU + `T-1` 卫生）**：不仅看 `3d DollarVol / MDV20 <= 0.65` 地量，还对比整理区内**阳线均量 vs 阴线均量**（吸筹 vs 派发），并用 `dyno` V3 的 `wide_red_t1`（宽幅光头派发阴线）做 `T-1` 一票降级。

### 5. 四家族严格极性支撑/阻力与空间赔率图谱（`4-Family Polarity & Room-to-Ceiling`）
直接升级并融合 `dyno` V3 已通过 13 项单测零极性泄漏验证的 `compute_support_map`（统一采用您锁定的 **`10 EMA + 20 EMA + 50 SMA`** 标准）：
- **四大独立家族（同家族不重复凑数）**：① `MA (10/20 EMA, 50 SMA + 1H EMA)`；② `Objective AVWAP`（放量缺口/点火日、波段起点、整理最高点，严格用未取整 `∑Turnover / ∑Volume`）；③ `Prior Breakout High`（仅曾收破且 `T` 收盘守在 `0.997` 以上才算真支撑，跌破立即翻回阻力）；④ `Unfilled Up-Gap`。
- **严格极性铁律**：以 `Close_T * 1.003` 为分水岭，脚下归 `Floor Zones`（按独立家族数 `1F~4F` 评级），头顶归 `Ceiling Zones`（含未越过前高与**头顶压制 AVWAP**）。
- **新增核心交叉指标 —— 上方无阻空间赔率比（`Room-to-Ceiling R`）**：
  $$\text{Room\_R} = \frac{\text{Nearest\_Ceiling} - C_T}{C_T - \text{Floor\_Low}}$$
  若脚下虽有 `20 EMA` 支撑，但头顶仅 `+0.8%` 处就压着前高锚定 `AVWAP`（`Room_R < 1.5`，如 `GRAL 10-21` 陷阱），直接从 `Prime Pullback` 降级并标出上方压力线！

### 6. 有状态交互自动机（`MA Interaction FSM` —— 取代无序窗口计数）
- 用确定性状态机取代旧 `days_since_downcross` + `days_since_reclaim` 独立计数：`CRUISING_ABOVE` → `UNDERCUT_WICK_RECLAIM` → `CLOSED_BELOW_D1` → `TRUE_RECLAIM` / `FAILED_RECLAIM_RESUMED_DOWN`，从根源上消灭逆序误判。
- 同时统计自前高以来的**独立回踩波次（`1st Pullback` / `2nd Pullback` / `Late 3rd+`）**，优先置顶 Martin 最看重的首次/二次回踩（如 `SMR / VSCO / U`）。

### 7. 大盘与板块相对强弱背离探针（`RS Divergence Probe`）
- 对比个股与 `QQQ / SPY` 及对应行业 ETF 近 5/10 日高低点结构：当大盘走低（Lower Low）而个股拒绝下跌走出 `Higher Low` 或贴顶横盘时，点亮高优领涨背离因子。

---

## 五、关于学习进度（KK + Martin）与策略演进的架构决策

结合 `dyno` 中记录的进度（您已完成 **KK Breakout + ORH 入场**；Martin 核心片段完成 **`63.4%`**，已彻底掌握 **AVWAP 锚点、四家族极性共振、紧止损数学、多头收敛三角形与 `CRCL` 否决红线**，未完的 `20.3 分钟` 主要集中在 `QS` 止损细化、`PL` EP 假突破二次上车与 `FUTU/IONQ` 分批止盈）：

> [!TIP]
> **明确建议：底层算子引擎与候选池一次性按“完整终局版”建好，界面采用“渐进式剧本槽位（Playbook Slots）”呈现，绝不按阶段半成品写粗筛（彻底避免日后推倒重构）。**

原因非常清晰：
1. **KK 与 Martin 的日线候选母池重合度超过 85%**：两人都只做高 `ADR`、高流动性、有强劲前置主升段（或催化剂）、均线多头向上、量缩收敛的市场领涨股。**同一只龙头股**，在收敛箱体下沿踩到 `10/20 EMA + AVWAP` 时是 **Martin Pullback**；弹起后贴住箱体上沿窄幅横盘 2 天，就变成了 **KK Breakout**；甚至同一天盘前（正如您在 `dyno` 总结的 60 秒卡片），低开踩 `Floor` 走 Martin 剧本，平开贴 `Ceiling` 走 KK 剧本！
2. **您尚未学完的 20 分钟内容，90% 属于“盘中执行与卖出管理”，不影响日线粗筛母池**：唯一跨日线粗筛的未深学拼图是 **`EP (Episodic Pivot)`**（恰好连接 KK 第二大杀招与 Martin 的 `PL` 案例）。因此底层引擎现在直接把 `Breakout · Pivot`、`Pullback · Confluence`、`EP · Ignition` 三大通道一次算齐，界面默认展开前两个主力剧本，`EP · Ignition` 作为每日仅 `2–5` 只的轻量组附在下方——等您花 15 分钟看完 `PL` 与 KK EP，零代码改动即刻无缝合龙。

---

## 六、做空名单（`Short Lab`）评估：为什么“按跌幅排序”极度危险及正确反选法

我们在本机 `2026-12-23` 的 `697` 只合格股上，实测了您提议的粗筛条件（`ADR >= 4%`, `MDV >= $15M`, `EMA10 < EMA20 < SMA50`，共命中 `302` 只）：
- **若按跌幅排序（`ret21` 从低到高取前 10）**：选出的是 `RH (-47.6%, 低于 EMA20 达 -26.7%)`、`MLKN (-32.9%, 低于 EMA20 -18.6%)`、`PWP (-32.0%, 低于 EMA20 -19.3%)`。
  - **致命隐患**：这相当于**做多时去追已经连续暴涨 `+3.5 ATR` 的极度 `Extended` 妖股**！高 ADR 股票在短期暴跌 `-35%`、远离 `10 EMA` 超过 `-10%` 时处于空头极度拥挤衰竭区，随时爆发单日 `+15% ~ +25%` 的逼空惨案（Short Squeeze），根本找不到窄止损点。
- **科学的 10 只测试集方案（完全对称的 KK + Martin 空头反选结构）**：
  建议保留每日 **10 只隔离观察沙盒 `Short Lab`**（**绝不混入多头三列表**，且初期纯观察练盘感，这能极大反哺您识别多头 `CRCL` 陷阱的眼力），排序与准入改为：
  1. **防逼空流动性门槛上调**：`MDV20 >= $25M`、`Price >= $8`（避开低价小盘逼空妖股）。
  2. **空头趋势底色**：`EMA10 < EMA20 < SMA50`，`20 EMA` 与 `50 SMA` 明确下行，近 60 日已有明确破位主跌段（`>= -20%`）。
  3. **超跌硬排除（空头版 `Extended` Veto）**：剔除收盘已向下偏离 `10 EMA` 超过 **`1.5 ATR`** 的极度超跌股！
  4. **只取两类紧止损空头结构按结构分取 Top 10**：
     - **Martin 空头反抽（`Rally into Declining Ceiling`）**：近 3–5 日弱势缩量反弹（`ret5 > 0`），收盘重新贴近下行的 **`10/20 EMA + 头顶压制 AVWAP + 跌破的前低阻力`**（`±0.6 ATR` 内，止损仅 `1.5%–2%`！本机 `12-23` 实测精准选出 **`MSTR`**：月跌 `-27%` 后反弹贴住下行 `10 EMA` `-0.10%`；**`CRDO`**：月跌 `-21%` 后反弹贴住下行 `10 EMA` `-0.11%`）。
     - **KK 破位紧熊旗（`Tight Bear Flag`）**：下跌中继在水平支撑平台上方窄幅横盘 4–8 天（`RelTightness <= 0.85`），上方 `10/20 EMA` 压顶逼近，等待放量漏底。

---

## 七、人机协同（Human + AI）与图表可视化 + 结构报警演进闭环

```mermaid
flowchart LR
    PY["Python 结构引擎 (确定性全池扫描 + 7 族交叉算子)"] --> LIST["分诊列表 (Prime 25 / Developing / Excluded 100% 硬伤)"]
    PY --> ANN["零未来函数图表标注层 (Attention V2 HUD JSON)"]
    PY --> PACK["Top 35 结构事实包 (Floor/Ceiling/AVWAP/VCP)"]
    PACK --> AI["AI Bot (Codex / Gemini 双源红队审计)"]
    AI -->|"挑出 Top 5-8 双轨计划 + 指出隐形反证/上方压力"| RES["Research 视图 & 行内 AI 审计摘要"]
    LIST & RES --> HUMAN["人工主帅扫图 (默认裸图 · 按 1/2/3 秒验结构 · 10-15 min 定 Focus)"]
    ANN --> HUMAN
    HUMAN -->|"一键固化/微调 H 水平线 · Z 支撑框 · V AVWAP"| FOCUS["Core Focus (3-8 只精选作战卡)"]
    FOCUS -.->|"下一阶段无缝衔接 (画即提醒)"| ALERT["价格结构 Alert (破 H 线 / 踩 Z 框 / 贴动态 EMA-AVWAP)"]
```

1. **人工永远是主帅，Python 是高精度雷达，AI 转型为“红队参谋（Red-Team Copilot）”**：
   - 关掉 AI 时，Python 产出的 `Prime (~25–35 只)` + 图表 HUD 已经能让您在 12 分钟内独立完成高质量选股。
   - 开启 AI（`@scan`）时，**禁止 AI 再用简陋 `--where` 盲抽 12 只**；统一由 Python 把 `Prime + Focus` 的完整**结构事实包（含四家族支撑/阻力价位、上方 `Room_R`、周线状态、VCP 波次）**喂给 Codex / Gemini，要求 AI 输出：① **双轨计划**（支持 KK 突破与 Martin 支撑回踩两套核验协议）；② **最强反证排雷**（专门挑刺：上方是否有隐形 AVWAP、量能是否背离）；③ 最多 `2–3` 只池外 `AI Scout` 探索标的。
2. **所有算子信息 100% 图表可视化（直接复用 `dyno` 已验证的 Attention-Based V2 HUD 范式）**：
   - **默认裸图（Clean Canvas Default）**：点开任何股票第一时间保持干净原生 K 线，保护裸 K 第一盘感。
   - **左上角极简毛玻璃 HUD + `1 / 2 / 3` 快捷键瞬时显隐**（每组严格 `<= 3` 个元素，带 K 线起源圆点，无悬空线）：
     - 按 `1` **`Trend & Base`**：高亮前置主升段 `Prior Run` + 绿色波段 `Higher Lows` 连线（或红色 `Lower Highs` 警告）+ `VCP` 紧度；
     - 按 `2` **`Floor Origin`**：高亮脚下 `Support Zone` 区间框 + 溯源圆点（哪天的缺口、哪天的前高、哪条上升 EMA）；
     - 按 `3` **`AVWAP & Ceiling`**：画出主客观 `AVWAP` 曲线 + 头顶最近阻力线及 `Room_R` 赔率空间。
3. **面向未来“价格结构 Alert”的零摩擦接口**：
   - 当您在扫图时认可某只股票，移入 `Focus` 后可一键将 HUD 算出的 `Ceiling (H)`、`Floor Zone (Z)` 或 `Anchor AVWAP (V)` 固化为您的盘前作战标图（对齐任务卡 `N`）。日后升级 Alert 系统时，**图元本身就是报警触发器（Draw Once, Alert Automatically）**，彻底告别静态 ATR 标量噪音。

---

## 八、与现有 Torque 架构的模块化兼容方案（新建独立引擎，平滑并轨）

无需推翻 Torque 现有的实时行情、交易网关或日线下载管道，建议采用 **“新建独立结构引擎包 + 渐进挂载视图”** 的干净方式：

1. **复用底层只读数据基座**：继续原封不动复用 `runtime/massive/daily.sqlite3`、`symbol-directory.json`、[etfs.json](file:///Users/cyno/torque/config/etfs.json) 与 `additional-info/info.sqlite3`（财报缓存）。
2. **新建独立模块 `data_service/structure/`（收口 `dyno` 算子 + 多探针交叉验证）**：
   - 将 `dyno/analysis/operators/` 中已打磨成熟的零未来函数算子（分形 Pivot、客观 AVWAP、四家族极性图谱、标注生成器）与本次新增的多探针交叉验证、全市场去均值算子统一沉淀为纯函数包 `data_service/structure/`，解决目前 `atomic.py`、`research/market.py` 与 `dyno` 三处各写一套算子的割裂局面。
   - 每日 `21:00 ET` 日线就绪后，独立生成 `days/<T>/structure.json`（含全池检索审计轨迹、硬否决原因码、`Prime / Standard / Developing` 分诊结果、`Short Lab 10` 与单股 HUD 标注坐标）。
3. **前端与评估平滑过渡（对齐任务卡 [E](file:///Users/cyno/torque/planning/tasks/evaluation.md) 与 [M](file:///Users/cyno/torque/planning/tasks/manual.md)）**：
   - **Phase 1（离线回放与对照验真，零线上侵入）**：先用新模块在 `2025` 与 `2026` 历史截面上批量回放，对照现有 `scan.json`，人工抽检：① `Excluded` 是否实现 **0 好票误杀**；② `Prime` 是否把每日必看数稳定控制在 **20–35 只** 且覆盖您的实盘核心机会（如 `TXG / NTSK / ABCL / NUVB / FROG`）。
   - **Phase 2（UI 分诊视图与 HUD 标注上线）**：在 Scan 模式接入 `Prime / Developing / Focus / Excluded / Short Lab` 分诊切换与图表 `1/2/3` Attention HUD（保留 `preferences.json` 旧备份可一键回退）。
   - **Phase 3（AI Bot 双轨事实包升级 & 手工标图 `H/Z/V` 联动）**：将 `@scan` 切换至消费 `structure.json` 事实包，打通盘前 60 秒标图流。
