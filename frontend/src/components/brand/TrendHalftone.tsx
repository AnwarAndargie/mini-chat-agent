/**
 * The brand picture: a rising trend printed as newsprint halftone. Dots sit on a
 * grid and grow with their depth below the curve, like tone in a press photo.
 */

const COLUMNS = 72
const ROWS = 34
const GAP = 12
const MAX_RADIUS = 5.4
/** Rows of depth it takes for a dot to reach full size. */
const FADE_ROWS = 15

/** Height of the trend at x (0 to 1), as a share of the picture: an uneven climb with two spikes. */
function trendAt(x: number): number {
    const climb = 0.1 + 0.42 * x ** 1.6
    const spike = (center: number, width: number, height: number) =>
        height * Math.exp(-(((x - center) / width) ** 2))
    return climb + spike(0.36, 0.07, 0.17) + spike(0.8, 0.1, 0.4) + 0.025 * Math.sin(x * 22)
}

/** All dots as one path, so the picture is a single DOM element. */
function halftonePath(): string {
    const dots: string[] = []
    for (let column = 0; column < COLUMNS; column++) {
        const surface = ROWS * (1 - trendAt(column / (COLUMNS - 1)))
        for (let row = Math.max(0, Math.ceil(surface)); row < ROWS; row++) {
            const depth = Math.min(1, (row - surface + 1) / FADE_ROWS)
            const r = Number((MAX_RADIUS * (0.2 + 0.8 * depth)).toFixed(2))
            const x = column * GAP + GAP / 2
            const y = row * GAP + GAP / 2
            dots.push(`M${x - r} ${y}a${r} ${r} 0 1 0 ${2 * r} 0a${r} ${r} 0 1 0 ${-2 * r} 0`)
        }
    }
    return dots.join("")
}

const HALFTONE = halftonePath()

/** Decorative; fills its box from the bottom right in the current text color. */
export function TrendHalftone({ className }: { className?: string }) {
    return (
        <svg
            viewBox={`0 0 ${COLUMNS * GAP} ${ROWS * GAP}`}
            preserveAspectRatio="xMaxYMax slice"
            className={className}
            aria-hidden
        >
            <path d={HALFTONE} fill="currentColor" />
        </svg>
    )
}
