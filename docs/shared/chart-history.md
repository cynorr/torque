# 图表历史窗口

- **Backend** `data_service/chart_cache.py` · `data_service/chart_window.py` · `data_service/massive/history.py` · `data_service/scan_intraday.py` · `data_service/intraday_history.py`
- **Frontend** `ui/src/chart.ts` · `ui/src/chart-history.ts` · `ui/src/chart-viewport.ts` · `ui/src/main.ts`
- **Verify** `tests/test_charts.py` · `ui/tests/chart.test.mjs`
- **Shared** [transport](transport.md) · [data-contracts](data-contracts.md)

## Data boundaries

- Chart history follows the mode and data context. Python computes indicators from the complete series before selecting any visible window.
- Monitor Daily, 5m, 15m and 30m use SDK candles and authoritative closed-history overlay. The backend derives 1h from the same 30m window using the [Longbridge data rules](../domains/longbridge.md#整点-1h).
- Insufficient SMA65 history leaves the line absent. Longbridge cache freshness and source boundaries follow [longbridge.md](../domains/longbridge.md).
- Regular Scan rows and Review share completed Massive Daily bars. [Index](../domains/longbridge.md#定位与范围) has its own Longbridge revision and only shows Daily in Scan. Review loads the same symbol history as Scan on the latest published day, plus its published Alpaca SIP Regular Intraday history for the selected period. Coverage and event markers follow [Review](../domains/review.md).

- Scan reads the last 50 trading sessions through the selected date T from [Alpaca SIP](../domains/alpaca.md). Scan and Review share Regular 5m aggregation into 15m, 30m and clock-hour 1h. Scan applies split factors through T, shows the last available 5m close time and flags missing coverage. Gaps stay empty. Daily and Intraday have independent revisions.
- Visible [Research](../domains/watchlist.md#research) rows also qualify for Scan Daily selection and preloading through T. They do not expand the quote board or Monitor coverage.

## Chart preloading and historical windows

- The browser prepares a window of **256 candles** for every symbol in the active mode's lists. Scan prepares Daily for all symbols and Intraday only for symbols with that panel enabled. Mock and symbol-limited Scan prepare Daily only. Monitor prepares Daily and the remembered Intraday period for Focus, Index and Holdings. Review uses that rule for Trades, Focus and Unclassified. Adjacent rows and section jumps receive priority while the rest of each list warms.
- Each inactive mode retains one entry selection and its chart windows. A warm entry appears while the backend confirms the mode. When Intraday is visible, the active symbol’s other periods prepare the same short window. Leaving the symbol releases its extended history and retains Daily and the remembered Intraday window.
- A warm selection draws directly from the browser cache. A pending chart keeps its previous correctly labelled view until the selected data arrives. Daily and Intraday become ready independently. Monitor streams live prices and changed history for the current selection after the first frame.
- A viewport wider than the initial window fills its visible left edge from local history. The first pan toward older bars or user zoom out starts reading the rest of that chart's local history. A historical click prepares the window around its timestamp first. Background reads collect successive pages. During a held drag, the chart can prepend older bars while keeping the right edge of the data fixed. Changes to that edge wait until release. Indicators retain their original values.
- On a new closed-history revision, the live cache continues to update. A historical viewport keeps its rendered bars while loading the pages covering the visible times. The chart replaces them together after release and preserves their time anchor. The latest view uses the live window immediately.
- Returning to the latest bar uses the cached recent window. Selecting another stock or period cancels pending history reads for the old chart. Full history remains available through continuous panning and event navigation within the source's existing coverage.

## 版本与边界

按[传输契约](transport.md#选择与版本)核对模式、数据源、请求与连接身份。Monitor 的闭合修正与开放根见[Longbridge](../domains/longbridge.md#统一读取与下游计算)，Review 分页与独立就绪见[复盘](../domains/review.md#准备与存储)。

## 增量绘制

`chart.ts` 的 `syncSeries` 仅更新变化尾项。较早修订用 `update(row, true)`，换窗口、时间序列改变或删点时用 `setData`。普通闭合更新不滚动定位，开放根量未知只更新 histogram 的 whitespace，保留蜡烛和均线。
