# C｜torque-chart · 实盘与离线共用

第一份交付只需能离线看 [CRCL](cases.md) 并逐根揭晓。先在仓库内证明两处真实调用共用，再决定是否发独立包。Codex 维护构建，Gemini 在 Antigravity 可只读打开已构建静态页，用 Python 按同一数据格式生成案例。无需运行 Torque、券商或行情服务。

## 显示和复用

- 先查 [前端要求](../../ui/AGENTS.md) 和 [图表契约](../../docs/shared/chart-engine.md)。保留 [chart-settings](../../ui/src/chart-settings.ts)、[蜡烛](../../ui/src/chart-candles.ts)、[Daily 视口](../../ui/src/daily-chart-view.ts)、palette 和 chart.ts 的共享绘制。输入为标的、来源与复权、周期、已可见 bars、指标热身、可见截止、视口及标记。实时 WS、交易、Alert、名单、账户、缓存请求与快捷键宿主不打进离线包。不要在课程项目复制另一套颜色与几何。
- 输出可固定版本的本地 JS、样式、必要资源和许可，附版本、最小输入和离线示例。外部项目只更新一个版本化产物，旧练习能重开原版。课程 Python 只产生裁切后的数据和标注，不仿画 candle。练习初始状态连坐标范围、量能缩放、右侧留白、均线、提示与预读都不得泄漏未来。练习与答案独立加载。导师 9/21 与默认 10/20 明确标出差异。
- 同数据、可见截止、尺寸、像素比、视口比对 Torque 与离线图的实体宽度、间距、影线、收盘锚点、固定百分比纵轴、成交额区、十字线、交易日边界、F 临时适配和 R 重置。半日、切周期、快速切股、缺根和缩放后再测。验收离线无网络，在线原交易与 Alert 手势不受影响。
- 仓库已含 Lightweight Charts 5.2.0 production、LICENSE、NOTICE。现有 [价格线](../../ui/src/price-lines.ts) 和 [交易线](../../ui/src/trade-lines.ts) 已示范公开 API。先用原版，不下载解压版、不改 vendor。只有确认公开 API 缺能力或有可复现缺陷时另评估升级。搜索限定 ui/src、ui/tests，main 已有 .rgignore。
- 文档按用途、视觉不变量、手势、例外和验收改写。比如盾牌要求“与相邻数字光学居中，保持命中区不变”，确需像素补偿时只在共享样式保留数值及缘由。查同类规则再删动作记录，不丢失明确的规格、许可和回归证据。不顺手重写全站文档。

**先看图，再叠加证据**　C 的首例无需等待整套标注或 AVWAP。[N](annotations.md) 和 [V](vwap.md) 可先约定输入，在相同截止时刻上独立核验。已安装 UI 依赖的工作树可直接查 `ui/node_modules/lightweight-charts/dist/typings.d.ts`，不将开发版复制进 public。
