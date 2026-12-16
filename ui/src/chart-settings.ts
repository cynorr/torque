// 所有周期共用蜡烛几何（CSS px）。默认中心距也是缩小下限。
export const DEFAULT_BAR_SPACING = 4.5;
export const CANDLE_GAP = 1;
export const CANDLE_WICK_WIDTH = 1.5;
export const DAILY_OVERFLOW_OPACITY = .30;
export const LATEST_BAR_OFFSET = 1;
// Intraday 原生缩放和 Daily 的 F 预览共用价格边距。
export const NATIVE_PRICE_MARGINS = { top: .07, bottom: .05 };
export const CHART_WINDOW_BARS = 256;

// Daily 锚点取最近已完成日 K 的收盘中位数，高度比例从价格区底部算起。
export const DAILY_ANCHOR_BARS = 5;
export const DAILY_ANCHOR_POSITION = .75;
// 常规 Daily 中，相对锚点每变化 1% 所占的纵向 CSS 像素数。
export const DAILY_PERCENT_PX = 8;
// 给常规和 F 预览的价格刻度预留相同空间，避免改变绘图区宽度。
export const DAILY_PRICE_SCALE_MIN_WIDTH = 96;

// 成交额分区占总绘图区的比例，价格区使用余量。
export const VOLUME_PANE_RATIO = 0.28;

// 修改本文件后，在项目根运行 npm run build --prefix ui。
