// 所有日图与盘中图共用默认间距；单位为 px，可直接修改。
export const BAR_SPACING = 5;
export const CHART_WINDOW_BARS = 256;

// Daily：最近已完成日 K 收盘中位数，锚点距主图底部 72%。
export const DAILY_ANCHOR_BARS = 5;
export const DAILY_ANCHOR_POSITION = .72;
// 常规 Daily 中，相对锚点每变化 1% 所占的纵向 CSS 像素数。
export const DAILY_PERCENT_PX = 7;
// 给常规和 F 预览的价格刻度预留相同空间，避免改变绘图区宽度。
export const DAILY_PRICE_SCALE_MIN_WIDTH = 96;

// 成交量占总绘图区的比例；0.28 表示成交量 28%、主图 72%。
export const VOLUME_PANE_RATIO = 0.28;

// 修改本文件后，在项目根运行 npm run build --prefix ui。
