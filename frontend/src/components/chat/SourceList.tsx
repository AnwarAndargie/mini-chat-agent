import { useState } from "react"
import { useCitation } from "@/components/chat/citation-context"
import { SourceMeta } from "@/components/chat/SourceMeta"
import type { NumberedSource } from "@/lib/citations"
import { cn } from "@/lib/utils"

const COLLAPSED_COUNT = 5

/** Everything the agent read for a reply. Cited sources carry the highlighter. */
export function SourceList({ sources }: { sources: NumberedSource[] }) {
    const [expanded, setExpanded] = useState(false)
    if (sources.length === 0) return null
    const shown = expanded ? sources : sources.slice(0, COLLAPSED_COUNT)

    return (
        <section aria-label="Sources">
            <h3 className="mb-1.5 text-sm font-semibold">
                Sources <span className="ml-0.5 font-normal text-muted-foreground">{sources.length}</span>
            </h3>
            <ol className="-mx-2">
                {shown.map((source) => (
                    <SourceItem key={source.url} source={source} />
                ))}
            </ol>
            {sources.length > COLLAPSED_COUNT && (
                <button
                    type="button"
                    onClick={() => setExpanded((v) => !v)}
                    aria-expanded={expanded}
                    className="mt-1 rounded-md py-1 text-sm font-medium text-muted-foreground hover:text-foreground"
                >
                    {expanded ? "Show fewer" : `Show ${sources.length - COLLAPSED_COUNT} more`}
                </button>
            )}
        </section>
    )
}

function SourceItem({ source }: { source: NumberedSource }) {
    const { isActive, highlightProps } = useCitation(source.url)
    return (
        <li className="animate-rise">
            <a
                href={source.url}
                target="_blank"
                rel="noopener noreferrer"
                {...highlightProps}
                className={cn(
                    "flex items-start gap-2.5 rounded-lg px-2 py-2 transition-colors",
                    isActive && "bg-accent",
                )}
            >
                <span
                    className={cn(
                        "mt-px flex size-5 shrink-0 items-center justify-center rounded-[6px] text-xs font-semibold",
                        source.cited ? "bg-highlight text-highlight-foreground" : "bg-secondary text-muted-foreground",
                    )}
                >
                    {source.number}
                </span>
                <span className="min-w-0 flex-1">
                    <span className="line-clamp-2 text-sm leading-snug font-medium">{source.title}</span>
                    <SourceMeta source={source} className="mt-0.5" />
                </span>
            </a>
        </li>
    )
}
