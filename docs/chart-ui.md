# Chart UI

Updated: 2026-12-12. This is the current specification for general chart appearance and interaction. The product UI is English only. See [UI](ui.md), [List widths](ui.md#宽度与视觉), [Alerts](alert.md), [Longbridge data](longbridge-data.md) and [indicator behavior](behavior.md).

## Implementation principle

1. **对 Chart 的调整优先使用 TradingView Lightweight Charts 的 built-in 参数和公开 API。为兼容后续图表库更新，切勿侵入式修改库源码。** 保持 vendor 文件原样，不修改库原型、不调用私有接口、不依赖内部 DOM 结构；库未提供的文字显示使用少量应用层 DOM，通过公开事件和数据更新，不改动库的渲染、坐标或交互实现。

当前蜡烛间距使用内置 [timeScale.barSpacing](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/HorzScaleOptions#barspacing)，主图/成交量比例使用公开 [pane.setStretchFactor](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IPaneApi#setstretchfactor)。无 grid、右侧空白、参考线、原生缩放和分界拖动均由库的选项/API 控制。右上角 Volume/OHLC 文字属于应用层显示，通过 [subscribeCrosshairMove](https://tradingview.github.io/lightweight-charts/docs/api/interfaces/IChartApi#subscribecrosshairmove) 的 seriesData 和公开 pane 尺寸更新、定位；双图联动使用公开 setCrosshairPosition / clearCrosshairPosition，缺少对应时间时使用公开 createPriceLine 显示独立水平线，不修改库内部实现。

## Layout and shared defaults

- Monitor has Daily and Intraday charts; Scan has Daily only. Use local Lightweight Charts 5.2.0, with a main candlestick pane above a smaller turnover pane. The native pane divider remains draggable.
- Daily owns the enlarged symbol; Intraday owns the equally styled headline price and ET clock. Both charts show OHLC. Chart cards follow the shared layout in [ui.md](ui.md#layout).
- All three modes share one default candle spacing for Daily and Intraday. Visible history depends on spacing and panel width.
- Keep spacing across ticker changes and panel resizing. Short histories stay aligned right with blank space on the left. Daily uses the coupled scale and reset below. Intraday retains its independent native zoom.
- Manual defaults are centralized in [ui/src/chart-settings.ts](../ui/src/chart-settings.ts). Change them there, run `npm run build --prefix ui`, then refresh the page. Do not add a settings screen or saved per-symbol defaults.

| Parameter | Current manual value | Effect |
| --- | --- | --- |
| `BAR_SPACING` | 5px | Passed directly to built-in timeScale.barSpacing; increasing it makes candles wider and shows fewer bars in the same width |
| `DAILY_ANCHOR_BARS` | 5 | Completed Daily closes used for the median anchor |
| `DAILY_ANCHOR_POSITION` | 2/3 | Anchor position measured upward from the bottom of the main price pane |
| `DAILY_PERCENT_BAR_SPACING` | 1 | One percentage point relative to the anchor occupies one candle-center spacing |
| `DAILY_PRICE_SCALE_MIN_WIDTH` | 96px | Shared space for Daily price labels in the normal view and the F preview |
| `VOLUME_PANE_RATIO` | 0.28 | Volume occupies 28% of the chart area by default (main 0.72 / volume 0.28); increasing it makes the volume pane taller and moves the divider upward |

The default volume divider is moderately higher than before; it remains adjustable with the native pane drag handle.

## Daily setup scale

### Background and purpose

Swing scanning prioritizes clear recent setups, especially the latest six months, and fast visual comparison across symbols. Fitting every visible high and low to the pane makes an old high or one extreme wick dominate the scale: JBDI's 2026-10-13 spike and the older highs in YMAT/BNC illustrate the problem. It can also make BKYI's roughly 20% ADR and DXC's roughly 5% ADR appear similarly sized. The default Daily view therefore gives recent setups a stable location and a shared percentage-to-candle-spacing ratio. The full price range of visible candles is available on demand.

### Anchor and linear scale

- Scan, Monitor and Review use the same fixed Daily percentage scale and default candle spacing.
- The anchor `A` is the median of the latest five **completed** Daily closes, using the available completed records for shorter histories. Even sample counts use the mean of the two middle closes. The active SDK candle and quotes never contribute. No completed records means there is no fixed anchor yet.
- Place `A` at two-thirds of the main price pane's height measured upward from its bottom, excluding the volume pane and axes. New completed bars or official corrections update the anchor; live active-candle/quote changes, hovering and horizontal panning do not.
- Use one **linear** price scale. With candle-center spacing `b`, vertical displacement from the anchor is `b × DAILY_PERCENT_BAR_SPACING × 100 × (price / A − 1)`. The first version uses `1% = 1 spacing`: 5px at default spacing. Percentages refer to `A`, not each individual candle's price. Axis labels remain actual prices. The resulting visible interval can extend below zero when zoomed far out; that coordinate space is blank and does not invent negative-price candles.
- Only this coordinate policy determines the normal Daily price range. Old highs/lows, wicks, moving averages, quotes, Alert and Trade lines do not enlarge it. Price and overlay coordinates stay shared; volume continues to autoscale independently. There are no per-symbol scale gears or automatic scale changes.
- Historical Scan uses completed data through its selected date. Viewing or moving the viewport does not download history, change the selected date or modify the dataset.

### Coupled zoom and Reset

- Retain native horizontal zoom and horizontal panning. A change in candle spacing changes vertical percentage distances by the same factor, preserving shape and angle. Disable independent Daily price-axis stretching, vertical panning and native axis double-click resets. Increasing pane height or window width changes coverage, not the percentage-to-spacing ratio.
- Opening or switching modes sets Daily spacing to `BAR_SPACING`. Manual zoom lasts within the mode. Restoring a position or revealing a trading day on the linked chart moves the time axis without rescaling it.
- Daily `↦` is **Reset view & go to latest**: end any F preview, restore default spacing and the matching vertical ratio, restore the anchor position, and immediately return to the newest available bar with one-bar right offset. Historical Scan stays on the selected date. This action does not fetch or refresh data. Intraday `↦` restores default spacing and native price autoscale, then returns to latest; ordinary Intraday zoom, price-axis scaling, panning and margins remain unchanged.

### Hold F to fit visible prices

- Hold unmodified **F** outside text editing/IME to fit the current visible candles vertically using native price autoscale with 7% top and 5% bottom margins. Keep the current candle spacing and horizontal scroll position. Release F to resume the normal Daily anchor and scale.
- The preview is read-only. Hover and OHLC inspection remain available. Reset, symbol/mode/date changes, window blur or page hiding end the preview. An active pointer drag and repeated keydown events are ignored.

### Edge clipping cues

- In the normal Daily view, draw a 2 CSS-pixel neutral `palette.tagNeutral` strip on the top/bottom edge at each clipped candle's X position. Use one candle spacing for its width, so adjacent strips merge without stacking. A fully offscreen candle still keeps its time slot. Hide cues while F is held.
- Cues indicate offscreen prices only, not validated resistance or supply. Keep official OHLC unchanged and available to hover. Draw with a public series primitive and public time/price coordinates; do not alter candle rendering or vendor internals.

## Colors, margins and reference lines

- No horizontal or vertical grid. Teal up candles/volume **#26a69a**, red down candles/volume **#ef5350**.
- EMA10 blue **#2962ff**, EMA20 yellow **#e4b400**, Daily SMA50 / Intraday SMA65 red **#e53935**. Indicator calculations remain in Python.
- Black chart boundaries and a gray main/volume divider. Hide price-scale vertical borders. Intraday and the Daily F preview use 7% top / 5% bottom margins; normal Daily uses the exact anchor and scale above without extra scale margins.
- `rightOffset=1` and `rightBarStaysOnScroll=true`: keep about one blank bar between the latest candle and the right price axis.
- Hide the persistent last-price horizontal line on candles, moving averages and volume. The reference lines are the freely moving dashed horizontal/vertical crosshair and its native axis labels; do not add a fixed price reference line.
- All dashed chart lines use the same thin segment pattern: **1px width, 6px segment / 6px gap**, with flat ends. Use built-in `LineStyle.LargeDashed` for horizontal/vertical crosshairs and the matching pattern for Alert primitives. Apply this to Scan, Monitor, all periods, main and volume panes; do not use dots or short dotted-looking dashes.
- User-created Alert lines are defined separately in [alert.md](alert.md); saved thresholds do not enable the last-price reference line above.
- Latest-day Scan Daily shows the backend-selected `quote.latest` as a right-axis numeric price label. Monitor Daily and Intraday show the same label when the latest quote comes from an extended session; an Intraday/Regular latest quote keeps Monitor's native live-candle label. Color follows the quote's `trade_session`: Pre uses EMA20 yellow **#e4b400** with dark text, Post uses EMA10 blue **#2962ff**, and Overnight uses black **#000000**. Scan Regular uses teal **#26a69a** or red **#ef5350** against Longbridge's previous close (teal when unavailable). All except Pre use white text. Keep the last received quote when no newer quote exists, including across session boundaries, holidays and weekends; a retained Post quote stays blue during overnight hours. Do not infer source from the clock or add session/staleness text. Reuse one public createPriceLine with lineVisible=false and axisLabelVisible=true; hide the native candle-price label while present and restore it when absent. Clear on missing quotes, symbol/mode/date reset or historical Scan. Intraday autoscale includes this price using public autoscaleInfoProvider and retains native manual scaling. Normal Daily follows the fixed setup scale above, so this label does not enlarge its range. This price-only label never changes candles, volume or indicators. Quote selection belongs to [Longbridge data](longbridge-data.md#最新报价与-overnight).
- Use `CrosshairMode.Normal` in both Monitor charts and Scan; no magnet or price snap. The linked peer uses the mouse-driven price or volume value, never candle close or the histogram bar's value.
- Show a small crosshair pointer only during ordinary inspection in a plot with visible long crosshair guides. Leaving the plot, hiding guides or having no data removes it. Buttons, axes, pane dividers and editable Alert/Trade lines keep their own action cursors; a linked peer does not change the pointer in another surface. Use the application host's inherited cursor, so native/primitive cursor overrides retain priority; no vendor or internal DOM changes.
- Chart branding and attribution follow [Logo / Icon](ui.md#logo--icon).

## Headers and information

- Chart headers are **120px** high with one bottom border. Daily shows the symbol at top-left, with no Daily tag. Optional company name sits immediately to its right, sharing the text baseline, in smaller **15px** muted text. The next **22px** row shows the concise classification at **11px**, matching the EMA/SMA legend size; ADR20/MDV20 move down one row. Optional Daily Sell/Bid and Buy/Ask pills share the metrics row to preserve the header height. Category wording and deduplication are maintained only in Additional Info.
- Earnings text sits immediately to the left of the Daily Reset view & go to latest circular button. The full phrase uses **12px** text and **26px** line height with a single color and weight. Upcoming earnings due today through 30 days use bold Red (**#e53935**). Reports published today through 29 days ago use regular Tag Neutral (**#64748b**). All other dates use regular Ink (**#000000**). Company name, classification and earnings stay on one line with ellipsis. Earnings truncate the report label first and preserve the day countdown. Tooltips provide full text, dates and source timestamps. Missing values and cleared selections hide the corresponding text.
- Scan, Monitor and Holdings share the independent current `.US` Additional Info lookup. Historical Scan does not display historical company metadata. Data sources, Python name cleanup, optionality, refresh and earnings wording/date selection are maintained only in [Additional Info](additional-info.md); selecting or reading a chart never fetches it.
- Intraday shows `quote.latest` at top-left with the same **28px** size, weight and color as the Daily symbol. Reset view & go to latest stays at the toolbar's far right; the ET clock is now in the shared [List header](ui.md#宽度与视觉). No session or Last Post pill is shown. Period controls sit on the next row. Optional `Market Cap` sits below these controls, at **11px** in black **#000**, matching the EMA/SMA legend size. Its compact value omits the dollar sign (for example `Market Cap 1.5B`). Intraday Sell/Bid and Buy/Ask pills share this row; there is no Daily market-cap label.
- Only Daily displays ADR20 and MDV20, using the same formulas in both modes: recent up to 20 completed records, mean `(H-L)/L×100` and median `turnover`. Missing turnover within that window leaves MDV20 unavailable; do not substitute close×volume or silently skip missing values. MDV20 follows the shared [amount formatting rules](ui.md#金额格式). Available Sell/Bid and Buy/Ask quotes remain optional.
- Chart legends, the List Tag/Filter labels and List column titles share a **4px** label-box-to-rule gap (`--label-rule-gap`); their small text uses a **16px** line height. Header boundaries keep their fixed height.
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

- Use native horizontal pan/zoom and pane resizing; Daily couples its vertical scale as specified above, while Intraday retains native price scaling. Realtime updates preserve a historical viewport.
- At a closed boundary, keep the elapsed SDK candle visible and append the next SDK candle when available; official history corrects closed values when it arrives. Refresh keeps existing data until replacement is ready. Routine tail replacement/append uses public series updates without clearing candles, rebuilding all history or resetting the viewport. Daily does not wait for a 5m refresh.
- Intraday defaults to **1h** for each symbol. A manual choice of **5m, 15m, 30m, or 1h** is remembered per symbol in the current page. It survives ticker and mode switches, trading-day changes, and removal from or return to Focus. Reloading the page returns every symbol to 1h. The 1h control uses New York clock hours within Regular, beginning with 09:30–10:00.
- Both `↦` buttons mean **Reset view & go to latest**, and each button resets its own chart. Unmodified **R** resets every visible chart, regardless of pointer position: Daily only in Scan, both charts in Monitor and Review. Ignore repeats, text editing/IME and modified shortcuts. During F preview, R exits preview and resets; releasing F must not restore the old view. No download or date change. Period changes preserve the selected day when available.
- Reset changes only its target chart's viewport; it does not select a candle or invoke trading-day linking. A button must leave the peer chart's zoom and position unchanged. In Monitor, the Intraday reset button sits above the ticket's transparent header area so it remains clickable without moving any controls.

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

Monitor uses Daily/Intraday and public chart APIs. Both chart headers are 192px high, with a 540px Intraday minimum. Scan's chart and List divider align at 120px. layout.ts owns panel sizing. See [UI / Trade 图形](ui.md#trade-图形) for line appearance and [Schwab 账户与交易](schwab.md) for strategy and Send semantics.

The ticket keeps its 12px right inset and uses max-content width determined only by the strategy row plus its reserved commit space. Quantity and preview use inline-size containment so changing numbers cannot affect ticket width. Quantity (34px), total/risk (34px) and actions (35px) form a bottom-aligned grid with row-gap:12px. Increasing the gap moves total up by d and quantity up by 2d; actions stay anchored above the header rule. Quotes/feedback are positioned independently. Quantity and total have an inset of half the strategy button height (15px) on both sides of the ticket. The rail therefore widens left to the Buy capsule's straight top-edge start, excluding its left semicircle; its right endpoint still aligns with Send's straight top-edge end. Auto and Send remain absolutely anchored at bottom right.

Two independent strategy capsules occupy the same actions row and extend left: Buy Market/Stop in blue and Sell Market/ATR/EMA in red. They have no shared heading or second text row. All labels remain visible and each full-height segment is clickable. Buttons are 30px high with 11px semibold (600) text and 20px total horizontal padding. First labels shift 3px toward the inner divider using 13px outer/7px inner padding; last labels mirror this, while the middle ATR retains 10px on both sides. Segment widths and full-height hit areas remain intact. Capsules have a 10px gap; the strategy row reserves 116px plus the 15px end radius on its right for the independently positioned commit controls. The button height, radius and optical label correction share the trade-ticket CSS variables. Auto/Send stay separated from the strategy area. Selecting a strategy never resizes the rail, moves quotes or raises the header.

Browse reserves the size/preview rows with visibility:hidden. Quantity is above the rail's left endpoint; actual sale percentage sits beside it. Market sale presets 25/30/40/50% occupy the rail's upper-right space; EMA uses that same space for its 10/20 selector. Full-position ATR/EMA lock the slider. Real Stop selection exposes its original quantity for editing. The native range spaces quantity slots evenly across the rail. It uses an ordinary cursor and freezes the scale during :active. The track is black and 1px thick (0.5 CSS px on Retina) with a 4×9px thumb and 3px major ticks with 9px labels. Label both endpoints of a multi-slot scale. A single slot has one label at the left edge.

Quotes remain 10px below header top, immediately left of the reset button with an 8px gap. Spread percentage is 24px/34px normal text, vertically centered with the bold Intraday price. Its right-hand Ask/Bid column uses two 14px rows of 12px normal text; absolute spread is 11px/14px gray text aligned with Bid's bottom. The three groups have 8px gaps. Feedback sits 42px below header top with at most two 12px lines. The clock is in the List header; period controls retain their position. Total remains 28px normal integer text; risk aligns on its baseline at the 15px OHLC size with two-decimal percentage, vertical separator and integer amount. Send retains its filled 30px capsule and fixed location, sharing the strategy buttons' 11px semibold (600) text and 30px line height through the same CSS rule. Intraday Ready is omitted in Monitor; real loading/errors remain available. Spread warning configuration belongs only to Schwab 账户与交易.
