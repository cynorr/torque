import { CANDLE_GAP, CANDLE_WICK_WIDTH } from './chart-settings.js';
const WICK_EDGE_OPACITY = .35;
export function candleWidths(spacing, pixelRatio) {
    const gap = Math.max(1, Math.round(CANDLE_GAP * pixelRatio));
    // Nearest device pixel, with a half-pixel tie going to the thinner wick.
    const wick = Math.max(1, Math.ceil(CANDLE_WICK_WIDTH * pixelRatio - .5));
    // Rounded centers are at least floor(spacing × pixelRatio) pixels apart.
    // Use the same body width throughout the view, with the wick's pixel parity.
    const limit = Math.max(wick, Math.floor(spacing * pixelRatio) - gap);
    return { wick, body: limit - (limit - wick) % 2 };
}
export function candleCenter(bitmapX, wick) {
    return Math.round(bitmapX - wick / 2) + wick / 2;
}
export class CandleView {
    defaults;
    data;
    constructor(defaults) {
        this.defaults = defaults;
    }
    defaultOptions() { return this.defaults; }
    isWhitespace(data) {
        return !('close' in data);
    }
    priceValueBuilder({ high, low, close }) { return [high, low, close]; }
    update(data) { this.data = data; }
    renderer() { return this.painter; }
    paint(context, horizontalRatio, verticalRatio, coordinate, originY = 0) {
        const data = this.data;
        if (!data?.visibleRange)
            return;
        const { bars, visibleRange, barSpacing } = data;
        const { body, wick } = candleWidths(barSpacing, horizontalRatio);
        const bitmapY = (y) => Math.round(y * verticalRatio) + originY;
        const opacity = context.globalAlpha;
        const drawWick = (left, top, bottom) => {
            const height = bottom - top;
            if (height <= 0)
                return;
            if (wick !== 3) {
                context.fillRect(left, top, wick, height);
                return;
            }
            context.fillRect(left + 1, top, 1, height);
            context.globalAlpha = opacity * WICK_EDGE_OPACITY;
            context.fillRect(left, top, 1, height);
            context.fillRect(left + 2, top, 1, height);
            context.globalAlpha = opacity;
        };
        for (let i = visibleRange.from; i < visibleRange.to; i++) {
            const { x, barColor, originalData: { open, close, high, low } } = bars[i];
            const openY = coordinate(open), closeY = coordinate(close), highY = coordinate(high), lowY = coordinate(low);
            if (openY == null || closeY == null || highY == null || lowY == null)
                continue;
            const bodyTop = bitmapY(Math.min(openY, closeY)), bodyBottom = bitmapY(Math.max(openY, closeY)) + 1;
            const wickTop = bitmapY(highY), wickBottom = bitmapY(lowY) + 1;
            if (Math.min(bodyTop, wickTop) >= context.canvas.height || Math.max(bodyBottom, wickBottom) <= 0)
                continue;
            const center = candleCenter(x * horizontalRatio, wick);
            const wickLeft = center - wick / 2;
            context.fillStyle = barColor;
            // Disjoint rectangles keep the wick and body from blending twice at 30% opacity.
            const upperEnd = Math.min(wickBottom, bodyTop), lowerStart = Math.max(wickTop, bodyBottom);
            drawWick(wickLeft, wickTop, upperEnd);
            drawWick(wickLeft, lowerStart, wickBottom);
            context.fillRect(center - body / 2, bodyTop, body, bodyBottom - bodyTop);
        }
    }
    painter = { draw: (target, coordinate) => target.useBitmapCoordinateSpace(({ context, horizontalPixelRatio, verticalPixelRatio }) => {
            this.paint(context, horizontalPixelRatio, verticalPixelRatio, coordinate);
        }),
    };
}
