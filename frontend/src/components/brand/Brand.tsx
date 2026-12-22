import { cn } from "@/lib/utils"

export const PRODUCT_NAME = "Stringer"
export const PRODUCT_TAGLINE = "What's trending, why, and where it came from."

/** Newsprint dots climbing like a trend: columns of one, two and three. Keep in step with public/favicon.svg. */
const MARK_DOTS = [
    { cx: 9, cy: 23, r: 2 },
    { cx: 16, cy: 23, r: 2.5 },
    { cx: 16, cy: 16, r: 2 },
    { cx: 23, cy: 23, r: 3 },
    { cx: 23, cy: 16, r: 2.5 },
    { cx: 23, cy: 9, r: 2 },
]

export function BrandMark({ className }: { className?: string }) {
    return (
        <svg viewBox="0 0 32 32" className={cn("size-8 shrink-0", className)} aria-hidden>
            <rect width="32" height="32" rx="9" className="fill-highlight" />
            <g className="fill-highlight-foreground">
                {MARK_DOTS.map(({ cx, cy, r }) => (
                    <circle key={`${cx}-${cy}`} cx={cx} cy={cy} r={r} />
                ))}
            </g>
        </svg>
    )
}

/** Product mark and name. */
export function Brand({ className }: { className?: string }) {
    return (
        <div className={cn("flex items-center gap-2.5", className)}>
            <BrandMark className="size-7" />
            <span className="text-[17px] font-bold tracking-tight">{PRODUCT_NAME}</span>
        </div>
    )
}
