import { formatVolume } from "@/lib/format"
import type { TrendRanking } from "@/lib/tools"
import { cn } from "@/lib/utils"
import type { Trend } from "@/types/chat"

const ROWS_SHOWN = 6

/** Trending searches ranked by volume, one chart per country. All charts of a reply share one scale. */
export function TrendCharts({ rankings }: { rankings: TrendRanking[] }) {
    if (rankings.length === 0) return null
    const max = Math.max(...rankings.flatMap((r) => r.trends.map((t) => t.volume ?? 0)))
    return (
        <div className={cn("grid gap-x-8 gap-y-6", rankings.length > 1 && "sm:grid-cols-2")}>
            {rankings.map((ranking) => (
                <TrendChart key={ranking.id} ranking={ranking} max={max} />
            ))}
        </div>
    )
}

function TrendChart({ ranking, max }: { ranking: TrendRanking; max: number }) {
    return (
        <figure className="min-w-0 animate-rise">
            <figcaption className="mb-2.5 flex items-baseline justify-between gap-4 text-sm">
                <span className="truncate font-semibold">Top searches, {ranking.region}</span>
                <span className="shrink-0 text-muted-foreground">Searches</span>
            </figcaption>
            <ol className="space-y-1">
                {ranking.trends.slice(0, ROWS_SHOWN).map((trend) => (
                    <TrendRow key={trend.term} trend={trend} share={(trend.volume ?? 0) / max} />
                ))}
            </ol>
        </figure>
    )
}

/**
 * A term with a highlighter stroke as long as its share of the largest volume. The stroke is a second,
 * ink-on-yellow copy of the row clipped to that share, so the term stays readable where the stroke ends.
 */
function TrendRow({ trend: { term, volume }, share }: { trend: Trend; share: number }) {
    const label = <span className="block truncate px-2.5 font-medium">{term}</span>
    return (
        <li className="flex items-center gap-3 text-[15px] leading-8">
            <div className="relative min-w-0 flex-1">
                {label}
                <div
                    aria-hidden
                    className="absolute inset-0 animate-reveal-x bg-highlight text-highlight-foreground"
                    style={{ clipPath: `inset(0 ${100 - share * 100}% 0 0 round 3px 8px 8px 3px)` }}
                >
                    {label}
                </div>
            </div>
            <span className="w-14 shrink-0 text-right text-muted-foreground">
                {volume ? formatVolume(volume) : "n/a"}
            </span>
        </li>
    )
}
