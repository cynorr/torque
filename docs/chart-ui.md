# Chart UI

Updated 2026-12-17. This is the current specification for general chart appearance and interaction. The product UI is English only. See [UI](ui.md), [List widths](ui.md#宽度与视觉), [Alerts](alert.md), [Longbridge data](longbridge-data.md) and [indicator behavior](behavior.md).

## Implementation principle

1. **图表优先使用 TradingView Lightweight Charts 的内置参数和公开 API。** 本地保留原版 vendor 文件。蜡烛设备像素几何使用公开自定义序列，应用层文字通过公开事件和数据更新。

当前蜡烛间距使用内置 [timeScale.barSpacing](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/HorzScaleOptions#barspacing)，主图/成交量比例使用公开 [pane.setStretchFactor](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IPaneApi#setstretchfactor)。无 grid、右侧空白、参考线、原生缩放和分界拖动均由库的选项/API 控制。右上角 Volume/OHLC 文字属于应用层显示，通过 [subscribeCrosshairMove](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IChartApi#subscribecrosshairmove) 的 seriesData 和公开 pane 尺寸更新、定位；双图联动使用公开 setCrosshairPosition / clearCrosshairPosition，缺少对应时间时使用公开 createPriceLine 显示独立水平线，不修改库内部实现。

## Layout and shared defaults

- Monitor has Daily and Intraday charts; Scan has Daily only. Use local Lightweight Charts 5.2.0, with a main candlestick pane above a smaller turnover pane. The native pane divider remains draggable.
- Daily shows the enlarged symbol and Intraday shows the headline price or Schwab quotes. Both charts show OHLC and use the shared card layout. The ET clock is in the [List toolbar](ui.md#宽度与视觉).
- Scan, Monitor and Review use the same Daily panel. Daily and every Intraday period share one candlestick renderer. Visible history depends on spacing and panel width. Short histories stay aligned right with blank space on the left.
- Opening a chart, changing its mode, symbol, period or historical date, and using Reset all load the shared default spacing. Panning, resizing, realtime updates and historical window changes preserve the current spacing.
- Chart geometry and scale defaults are in [ui/src/chart-settings.ts](../ui/src/chart-settings.ts). Wick edge opacity is `WICK_EDGE_OPACITY` in [ui/src/chart-candles.ts](../ui/src/chart-candles.ts). For either file, run `npm run build --prefix ui` and refresh the page after changing a value. These settings apply globally and live in source.

| Parameter | Current manual value | Effect |
| --- | --- | --- |
| `DEFAULT_BAR_SPACING` | 4.5 CSS px | Shared default and minimum center-to-center distance for Daily and all Intraday periods |
| `CANDLE_GAP` | 1 CSS px | Target clear space between bodies, rounded to device pixels |
| `CANDLE_WICK_WIDTH` | 1.5 CSS px | Target wick width, rounded to device pixels with ties rounded down |
| `DAILY_OVERFLOW_OPACITY` | 30% | Opacity multiplier for the parts of Daily candles outside the main price pane |
| `LATEST_BAR_OFFSET` | 1 bar | Right-side space at initialization, when returning to the current window, and on Reset |
| `NATIVE_PRICE_MARGINS` | 7% top, 5% bottom | Shared price margins for Intraday and the Daily F preview |
| `DAILY_ANCHOR_BARS` | 5 | Completed Daily closes used for the median anchor |
| `DAILY_ANCHOR_POSITION` | 75% | Anchor position measured upward from the bottom of the main price pane |
| `DAILY_PERCENT_PX` | 8 CSS px | Fixed vertical distance per percentage point relative to the Daily anchor |
| `DAILY_PRICE_SCALE_MIN_WIDTH` | 96px | Shared space for Daily price labels in the normal view and the F preview |
| `VOLUME_PANE_RATIO` | 0.28 | Share of the chart area for the volume pane in both chart types. The price pane gets the remainder. |

The volume pane divider is adjustable with the native drag handle.

The renderer uses one body width at each spacing and canvas pixel ratio. It reserves the gap from the shortest rounded center distance and aligns the body and wick to the same device-pixel center. At the default spacing, a 1× canvas uses a 3-pixel body, a 1-pixel wick and a 1–2-pixel gap. A 2× canvas uses a 7-pixel body, a 3-pixel wick and a 2-pixel gap. Panning preserves both widths. Explicit horizontal zoom may change the body width, while the wick width depends only on the canvas pixel ratio.

A three-pixel wick uses 35% of the current drawing opacity on each outer column and full drawing opacity on its center column. Other wick widths use uniform opacity. In the Daily overflow area, the same profile is multiplied by the overflow opacity, giving 10.5%, 30%, and 10.5% from left to right.

## Daily setup scale

### Background and purpose

Swing scanning prioritizes clear recent setups, especially the latest six months, and fast visual comparison across symbols. Fitting every visible high and low to the pane makes an old high or one extreme wick dominate the scale, as in JBDI's 2026-10-13 spike and the older highs in YMAT/BNC. It can also make BKYI's roughly 20% ADR and DXC's roughly 5% ADR appear similarly sized. The default Daily view puts recent setups at a stable height and gives every symbol the same vertical distance per percentage point. The full price range of visible candles is available on demand.

### Anchor and linear scale

- The anchor `A` is the median of the latest `DAILY_ANCHOR_BARS` **completed** Daily closes, using the available completed records for shorter histories. Even sample counts use the mean of the two middle closes. The active SDK candle and quotes never contribute. No completed records means there is no fixed anchor yet.
- Place `A` at `DAILY_ANCHOR_POSITION` of the price pane's height measured upward from its bottom, excluding the volume pane and axes. The anchor price updates on new completed bars and official corrections.
- Use one **linear** price scale. Vertical displacement from `A` is `DAILY_PERCENT_PX × 100 × (price / A − 1)`. Axis labels show actual prices. Pane height determines how much price range is visible. A tall pane can extend the scale below zero.
- Only this coordinate policy determines the normal Daily price range. Old highs/lows, wicks, moving averages, quotes, Alert and Trade lines do not enlarge it. Price and overlay coordinates stay shared; volume continues to autoscale independently. There are no per-symbol scale gears or automatic scale changes.
- Historical Scan uses completed data through its selected date. Viewing or moving the viewport does not download history, change the selected date or modify the dataset.

### Horizontal zoom and Reset

- Daily horizontal gestures follow [Mouse, zoom and periods](#mouse-zoom-and-periods). The regular Daily view locks its vertical scale and uses the explicit Reset controls.
- Restoring a position or revealing a trading day on the linked chart moves the time axis at its current spacing.
- Both `↦` buttons return to the newest available bar at the shared default spacing and `LATEST_BAR_OFFSET`. Daily ends the F preview and restores its fixed anchor and scale. Historical Scan stays on the selected date. Intraday restores native price autoscale. Reset uses the available chart data.

### Hold F to fit visible prices

- Hold unmodified **F** outside text editing/IME to fit the visible candles vertically using native price autoscale with `NATIVE_PRICE_MARGINS`. Pan with the usual horizontal gestures to browse history and fit each newly visible window. Candle spacing stays fixed. Release F to restore the normal Daily anchor and scale at the current horizontal position.
- The preview is read-only. Hover and OHLC inspection remain available. Reset, symbol/mode/date changes, window blur or page hiding end the preview. F takes effect when pressed outside an active pointer drag. Repeated keydown events are ignored.

### Daily candle overflow

- In the normal Daily view, draw candles using the shared body and wick opacity inside the price pane. Continue the out-of-pane portions using the same up/down color and multiply their opacity by the overflow opacity above. Real OHLC stays available on hover, including for candles fully outside the price pane. The F preview draws the fitted price pane only.
- Above the price pane, extend to the card's top edge across the header divider, behind the OHLC, titles, indicators and controls. Below the price pane, extend to the volume pane's lower edge, behind its histogram, labels and crosshair. Both layers align with the price plot's horizontal area.

## Colors, margins and reference lines

- No horizontal or vertical grid. Teal up candles/volume **#26a69a**, red down candles/volume **#ef5350**.
- EMA10 blue **#2962ff**, EMA20 yellow **#e4b400**, Daily SMA50 / Intraday SMA65 red **#e53935**. Indicator calculations remain in Python.
- Black chart boundaries and a gray main/volume divider. Hide price-scale vertical borders. Normal Daily uses the fixed anchor and scale with zero extra margins.
- `rightBarStaysOnScroll=true` keeps the hovered bar in place when scrolling.
- Hide the persistent last-price horizontal line on candles, moving averages and volume. The reference lines are the freely moving dashed horizontal/vertical crosshair and its native axis labels; do not add a fixed price reference line.
- Crosshair and Alert lines use flat-ended dashes with a **1px width, 6px segment and 6px gap**. The crosshair uses built-in `LineStyle.LargeDashed`. Trading lines use the pattern defined in [Trade graphics](ui.md#trade-图形).
- User-created Alert lines are defined separately in [alert.md](alert.md); saved thresholds do not enable the last-price reference line above.
- Latest-day Scan Daily shows the backend-selected `quote.latest` as a right-axis numeric price label. Monitor Daily and Intraday show the same label when the latest quote comes from an extended session; an Intraday/Regular latest quote keeps Monitor's native live-candle label. Color follows the quote's `trade_session`: Pre uses EMA20 yellow **#e4b400** with dark text, Post uses EMA10 blue **#2962ff**, and Overnight uses black **#000000**. Scan Regular uses teal **#26a69a** or red **#ef5350** against Longbridge's previous close (teal when unavailable). All except Pre use white text. Keep the last received quote when no newer quote exists, including across session boundaries, holidays and weekends; a retained Post quote stays blue during overnight hours. Do not infer source from the clock or add session/staleness text. Reuse one public createPriceLine with lineVisible=false and axisLabelVisible=true; hide the native candle-price label while present and restore it when absent. Clear on missing quotes, symbol/mode/date reset or historical Scan. Intraday autoscale includes this price using public autoscaleInfoProvider and retains native manual scaling. Normal Daily follows the fixed setup scale above, so this label does not enlarge its range. This price-only label never changes candles, volume or indicators. Quote selection belongs to [Longbridge data](longbridge-data.md#最新报价与-overnight).
- Use `CrosshairMode.Normal` in both Monitor charts and Scan; no magnet or price snap. The linked peer uses the mouse-driven price or volume value, never candle close or the histogram bar's value.
- Show a small crosshair pointer only during ordinary inspection in a plot with visible long crosshair guides. Leaving the plot, hiding guides or having no data removes it. Buttons, axes, pane dividers and editable Alert/Trade lines keep their own action cursors; a linked peer does not change the pointer in another surface. Use the application host's inherited cursor, so native/primitive cursor overrides retain priority; no vendor or internal DOM changes.
- Chart branding and attribution follow [Logo / Icon](ui.md#logo--icon).

## Headers and information

- Scan, Monitor and Review use **120px** chart headers with one bottom border. Daily shows the symbol at top-left, with no Daily tag. Optional company name sits immediately to its right, sharing the text baseline, in smaller **15px** muted text. The next **22px** row shows the concise classification at **11px**, matching the EMA/SMA legend size; ADR20/MDV20 move down one row. Optional Daily Sell/Bid and Buy/Ask pills share the metrics row to preserve the header height. Category wording and deduplication are maintained only in Additional Info.
- Earnings text sits immediately to the left of the Daily Reset view & go to latest circular button. The full phrase uses **12px** text and **26px** line height with a single color and weight. Upcoming earnings due today through 30 days use bold Red (**#e53935**). Reports published today through 29 days ago use regular Tag Neutral (**#64748b**). All other dates use regular Ink (**#000000**). Company name, classification and earnings stay on one line with ellipsis. Earnings truncate the report label first and preserve the day countdown. Tooltips provide full text, dates and source timestamps. Missing values and cleared selections hide the corresponding text.
- Scan, Monitor and Holdings share the independent current `.US` Additional Info lookup. Historical Scan does not display historical company metadata. Data sources, Python name cleanup, optionality, refresh and earnings wording/date selection are maintained only in [Additional Info](additional-info.md); selecting or reading a chart never fetches it.
- Intraday Price and the [Monitor Schwab quote block](#trade-ticket) share a slot centered on the Daily symbol's horizontal centerline. Price uses the symbol's **28px** style and displays `quote.latest` in Monitor and the Intraday close in Review. Market Cap uses black **11px** text and a compact amount. Its text bottom aligns with Daily ADR20 and MDV20. Period controls have equal gaps to the Price or quote block above and the Market Cap row below. Optional Longbridge Sell/Bid and Buy/Ask pills share the Market Cap row. Reset view & go to latest is at the far right. The ET clock is in the [List header](ui.md#宽度与视觉).
- Only Daily displays ADR20 and MDV20, using the same formulas in both modes: recent up to 20 completed records, mean `(H-L)/L×100` and median `turnover`. Missing turnover within that window leaves MDV20 unavailable; do not substitute close×volume or silently skip missing values. MDV20 follows the shared [amount formatting rules](ui.md#金额格式). Available Sell/Bid and Buy/Ask quotes remain optional.
- Chart legends, the List Tag/Filter labels and List column titles share a **4px** label-box-to-rule gap (`--label-rule-gap`). The Monitor Intraday legend uses 12px lines to fit below Market Cap at minimum chart width. The other legends and column titles use 16px lines.
- EMA/SMA legends pair colored line swatches with concise labels: EMA 10, EMA 20, and SMA 50 for Daily or SMA 65 for Intraday. They do not show current indicator values; unavailable indicator lines and legends remain absent.
- OHLC sits immediately below the aligned black horizontal border on each chart, at **15px**. ADR20 and MDV20 in the Daily header also use **15px**. The MDV20 unit shares the title's muted gray and is baseline aligned at **13px** with **2px** of space after the number. OHLC fields stay together and wrap on narrow panels. Native chart axes use **12px**. Other small labels use **11px**, list values use **12px** and body text uses **13px**.
- Range is `(H-L)/L × 100%`. H/L values and Range value are black; other labels and values retain their original color.
- The turnover readout, its five-day comparison and hover behavior follow [Turnover comparison](#turnover-comparison).
- Active OHLCV comes directly from the corresponding SDK candle; official closed bars replace provisional values. Data handling is maintained in [longbridge-data.md](longbridge-data.md).
- Lightweight Charts does not supply a TradingView-style instrument/OHLC header; the small DOM legends use subscribeCrosshairMove and seriesData.
- Headers omit market/currency, adjustment/session metadata, bar counts and branding/footer strips. Validation sample counts remain backend diagnostics.

## Turnover comparison

Purpose: compare the amount traded, rather than the number of shares, while preserving the existing candle and reference-window semantics. Price changes contribute to turnover ratios; they are not interchangeable with share-volume ratios.

- Scan Daily and both Monitor charts use candle `turnover` for the lower histogram. The transparent readout at the pane's top-right has two rows, `Dollar Vol` above `5D Avg`. Labels are right-aligned and values are left-aligned, with **8px** between columns. Both columns fit their contents. The readout ends **2px** before the right axis and has **2px** of right padding. The legend, axis/crosshair labels and tooltip follow the shared [amount formatting rules](ui.md#金额格式). Turnover uses the selected candle and its supplier. Longbridge supplies official historical and realtime candle turnover. Scan uses the stored same-bar VWAP×volume amount.
- Missing turnover is a gap and `—`, never zero or a close×volume fallback. Keep raw `volume`; tooltip shows `Shares` and distinguishes current Daily cumulative turnover, current Intraday turnover and historical turnover.
- Percentage = candle turnover / mean reference turnover × 100. Both numerator and denominator use money. Display the truncated integer percentage. A displayed value above 100% uses bold Blue, the same color as EMA10.
- Use the five exchange sessions strictly before the candle's New York date. Daily compares Daily amounts; Intraday compares the selected period and same Regular start-time slot. Historical hover uses its own date. Do not shift missing slots, backfill from earlier dates or combine periods.
- Open amounts compare with historical completed amounts for the whole corresponding candle, without elapsed-time normalization. Valid zero amounts count as samples; missing amounts and unavailable early-close slots do not. No samples or a zero mean yields `5D Avg —`.
- Hover, linked hover and live updates keep turnover, comparison and OHLC on the same candle; leaving restores the latest readout. The tooltip includes the reference dollar mean, sample count and `100% = average turnover`.
- Python sends `turnover_comparison: {average, samples, percent}` beside each row through the existing cache and API. No new download, subscription or persistence is required. Official corrections invalidate the same calculation cache.
- [Intraday State](intraday-state.md) CumVol/LocalVol, quantity levels, ranking and existing alerts continue to use share volume and their current same-progress interpolation. Chart/MDV20 changes do not migrate those rules.

## Mouse, zoom and periods

- Pan with a horizontal wheel gesture or by dragging the plot. Zoom horizontally by dragging the time axis or pinching, within the shared spacing limit above. Vertical wheel movement has no zoom action. The native pane divider controls pane height. Intraday retains native price-axis scaling. Realtime updates preserve a historical viewport.
- At a closed boundary, keep the elapsed SDK candle visible and append the next SDK candle when available; official history corrects closed values when it arrives. Refresh keeps existing data until replacement is ready. Routine tail replacement/append uses public series updates without clearing candles, rebuilding all history or resetting the viewport. Daily does not wait for a 5m refresh.
- Intraday defaults to **1h** for each symbol. A manual choice of **5m, 15m, 30m, or 1h** is remembered per symbol in the current page. It survives ticker and mode switches, trading-day changes, and removal from or return to Focus. Reloading the page returns every symbol to 1h. The 1h control uses New York clock hours within Regular, beginning with 09:30–10:00.
- Both `↦` buttons reset their own chart to its latest available data. Unmodified **R** resets every visible chart, regardless of pointer position: Daily only in Scan, both charts in Monitor and Review. Ignore repeats, text editing/IME and modified shortcuts. During F preview, R exits preview and resets; releasing F keeps the reset view. Reset uses the available candles and preserves the selected date. Period changes preserve the selected day when available.
- Reset preserves the peer chart's zoom and position and leaves trading-day selection alone. In Monitor, Intraday Reset also refreshes the selected symbol's Bid/Ask via [Schwab REST](schwab.md#实现入口与接口). The control stays clickable at the latest view and when the quote stream is disconnected.

## Linked trading day

- Monitor Intraday marks the first available candle of each New York trading day with `∧`. Both panes use the same full-opacity glyph, centered on the candle and sized to its body width at the current zoom. The most recent trading day in the loaded candles uses EMA10 blue, including after its session closes. Earlier days use the opening candle's up/down color.
- Hold unmodified **D** (Day) to reveal the price marks. Release D, switch modes, or leave the page or window to hide them. Ignore key repeats, text editing and IME composition. The tip follows the opening candle's lower edge at a 12 CSS px gap.
- The turnover marks are always visible where they fit. Their tips sit 3 CSS px below the turnover baseline, leaving visible space below the rendered bars. Both panes draw marks with public pane primitives and follow pan and zoom.
- Both charts share one selected New York trading day. Clicking a candle selects that day and reveals it in the peer chart while preserving each chart's zoom.
- Hover synchronizes time and the mouse-driven price or volume value. Convert the source pointer's pane-local y with the corresponding series' coordinateToPrice, then pass that value to the peer's main or volume series. Candle/volume data select the matching day and OHLC/Vol readout only; they never supply the crosshair's vertical value.
- Judge the horizontal price/volume line and vertical time line independently in each chart. A missing or offscreen peer time does not hide an in-range horizontal line; an offscreen price/volume value does not hide an available, visible time line. Show each component wherever its own coordinate is within that chart's visible range, with no snap, forced pan or scale change. When only price/volume can be located, show the horizontal line and axis label without a vertical line or invented time label; keep the latest OHLC/Vol readout when there is no matching bar.
- Daily-to-Intraday maps to that day's first available intraday candle, or the previously selected intraday time on the same day. Intraday-to-Daily maps to that day's Daily candle.
- Do not copy logical/time ranges directly between different periods. Use a reentrancy guard for programmatic crosshair updates.
- Hover uses loaded bars. When the peer lacks the hovered day, show any in-range horizontal line. Explicit selection can load the selected day from local history. Leaving or clearing hover removes both linked components.

## Data boundaries

- Chart history follows the mode and data context. Python computes indicators from the complete series before selecting any visible window.
- Monitor Daily, 5m, 15m and 30m use SDK candles and authoritative closed-history overlay. The backend derives 1h from the same 30m window using the [Longbridge data rules](longbridge-data.md#整点-1h).
- Insufficient SMA65 history leaves the line absent. Longbridge cache freshness and source boundaries follow [longbridge-data.md](longbridge-data.md).
- Scan and Review share completed Massive Daily bars. Review loads the same symbol history as Scan on the latest published day, plus its downloaded Regular Intraday history for the selected period. Coverage and event markers follow [Review](review.md).

## Chart preloading and historical windows

- The browser prepares a window of **256 candles** for every symbol in the active mode's lists. Scan prepares Daily. Monitor prepares Daily and the remembered Intraday period for Focus and Holdings. Review uses that rule for Trades, Focus and Unclassified. Adjacent rows and section jumps receive priority while the rest of each list warms.
- Each inactive mode retains one entry selection and its chart windows. A warm entry appears while the backend confirms the mode. Once a symbol is active, its other Intraday periods prepare the same short window. Leaving the symbol releases its extended history and retains Daily and the remembered Intraday window.
- A warm selection draws directly from the browser cache. A pending chart keeps its previous correctly labelled view until the selected data arrives. Daily and Intraday become ready independently. Monitor streams live prices and changed history for the current selection after the first frame.
- A viewport wider than the initial window fills its visible left edge from local history. The first pan toward older bars or user zoom out starts reading the rest of that chart's local history. A historical click prepares the window around its timestamp first. Background reads collect successive pages. During a held drag, the chart can prepend older bars while keeping the right edge of the data fixed. Changes to that edge wait until release. Indicators retain their original values.
- On a new closed-history revision, the live cache continues to update. A historical viewport keeps its rendered bars while loading the pages covering the visible times. The chart replaces them together after release and preserves their time anchor. The latest view uses the live window immediately.
- Returning to the latest bar uses the cached recent window. Selecting another stock or period cancels pending history reads for the old chart. Full history remains available through continuous panning and event navigation within the source's existing coverage.

## Alert interaction

Alert 在 Scan/Monitor 的创建、选择、改价、删除与跨图同步只在 [alert.md](alert.md#图表交互) 维护；图形定义见 [Logo / Icon](ui.md#alert-图形)。Alert 使用当前图表鼠标水平线对应价格，不改变两个来源的数据口径。实现为 ui/src/alerts.ts 中的公开 series primitive、pane 坐标与命中检测，保持 vendor 原样。

## Chart status

- Live Monitor shows a muted Refreshing label while any previously loaded official period awaits a full refresh and keeps charts and live prices visible. Loading lasts until Daily + 5m complete. Ready is yellow while the other official windows are preparing, then blue for three seconds once Daily, 5m, 15m and 30m are complete. Routine closed updates do not restart the timer.
- Show the app or Longbridge disconnection once at the top right of the Daily header, below the earnings date and reset button. Stack simultaneous Daily warnings in that space. If the fixed header cannot show every reason at once, scroll the warning area within the header. The header rule, OHLC and chart pane stay at their usual positions. Keep the disconnect reason visible through retries until recovery and retain valid charts and quotes. Exhausted history retries and live candle faults use the affected chart's [local warning](ui.md#warning). Clock-aligned 1h uses the 30m source status. Isolated rejected rows and finite positive OHLC range contradictions remain available through diagnostics.
- Each Review chart appears as soon as its data is ready and shows its own local warning. See [Review](review.md#名单与图表).
- Scan and Review show a local Daily warning if the shared database cannot be read during rebuild. The stream stays connected and the published revision clears the warning. The Scan date and preparation status are in the [List toolbar](ui.md#scan-日期与准备状态).

## Trade ticket

During [trade line editing](schwab.md#交易线编辑), a drag locks the Intraday price axis until release or cancellation. A candle click used for price selection takes precedence over linked day navigation.

The Monitor ticket fits within the shared [chart header](#headers-and-information) at the [Monitor minimum panel width](ui.md#宽度与视觉). See [UI / Trade 图形](ui.md#trade-图形) for line appearance and [Schwab 账户与交易](schwab.md) for strategy and Send semantics.

The top-left Price slot shows the Schwab spread percentage, Ask/Bid and absolute spread when both prices are available for the selected symbol. Price fills the slot while either side is missing. Spread percentage uses 24px text, followed by two 14px Ask/Bid rows in 12px text and the 11px absolute spread aligned with Bid near the bottom. Gaps are 8px. Spread warnings and estimate semantics belong to [Schwab 账户与交易](schwab.md#交易区与图上操作).

The **120px** header and its bottom rule stay fixed. The ticket uses a single column up to **350px** wide. The amount, slider and current quantity share the left edge. The slider and parameter group share the right edge. For optical alignment, Long and Send extend 6px beyond the left and right rail endpoints respectively. The top row leaves room for Chart Reset. Order warnings and manual checks share the OHLC row. Order receipts and fills appear over the list. See [Trade Feedback](schwab.md#trade-feedback).

- **Summary** — Align the bottom edges of the 16px semibold estimate and the 13px Risk, Market or exit details with the bottom of the circular Go to Latest button. Leave 12px between the values. Risk percentage and amount use a middle dot.
- **Quantity** — A native range with a 20px hit area uses a 3px gray track, dark gray fill and a 12px round white thumb. Slots are evenly spaced and frozen during `:active`. The rail has no ticks or scale labels. Place the 12px regular quantity immediately below the left endpoint. Center the 10px actual position percentage vertically beside the quantity. Keep the pair at the top of the parameter row. Only the accessible value includes the share unit. A locked entry pair shows a lock beside its quantity. Hide the rail for locked or single-slot quantities.
- **Parameters** — Use the same 22px row as the quantity. Use 10px preset labels in right-aligned 20px controls. For Long and Short, use 3px horizontal padding per side and 2px between presets. Place the transparent 26×22px switch immediately after E20, beneath Go to Latest. Raise the 12px shield by 1px inside the switch to align its center with the 20px presets. Keep the accessible name and tooltip when the presets are hidden. For Reduce, show percentage presets. For position Stop, keep the price and duration groups distinct.
- **Actions** — Long, Short, Reduce, Stop and Send are independent 23px capsules matching the period switch height, with 11px semibold labels. Leave 4px between adjacent actions, 20px between entry and position groups, 6px between Auto and Send, and 7px above the rule. Keep the position group's space when flat. Browse shows the main actions only and preserves the rest of the ticket's space.
