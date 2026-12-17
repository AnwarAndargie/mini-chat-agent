import { useState } from "react"
import { ExternalLink } from "lucide-react"
import { hostOf } from "@/lib/format"
import type { Source } from "@/types/chat"

const COLLAPSED_COUNT = 4

/** Numbered, clickable sources the reply was based on. */
export function SourceList({ sources }: { sources: Source[] }) {
    const [expanded, setExpanded] = useState(false)
    if (sources.length === 0) return null
    const shown = expanded ? sources : sources.slice(0, COLLAPSED_COUNT)

    return (
        <section className="w-full" aria-label="Sources">
            <p className="mb-1.5 text-xs font-medium text-muted-foreground">Sources</p>
            <ol className="grid gap-1.5 sm:grid-cols-2">
                {shown.map((source, i) => (
                    <li key={source.url}>
                        <a
                            href={source.url}
                            target="_blank"
                            rel="noopener noreferrer"
                            className="group flex h-full items-start gap-2 rounded-lg border border-border bg-background px-2.5 py-2 text-xs transition-colors hover:bg-muted/60"
                        >
                            <span className="mt-px shrink-0 tabular-nums text-muted-foreground">{i + 1}</span>
                            <span className="min-w-0 flex-1">
                                <span className="line-clamp-2 font-medium text-foreground group-hover:underline">
                                    {source.title}
                                </span>
                                <span className="mt-0.5 block truncate text-muted-foreground">
                                    {source.publisher || hostOf(source.url)}
                                    {source.published && ` · ${source.published}`}
                                </span>
                            </span>
                            <ExternalLink className="mt-px h-3 w-3 shrink-0 text-muted-foreground" aria-hidden />
                        </a>
                    </li>
                ))}
            </ol>
            {sources.length > COLLAPSED_COUNT && (
                <button
                    type="button"
                    onClick={() => setExpanded((v) => !v)}
                    className="mt-1.5 text-xs font-medium text-muted-foreground underline-offset-2 hover:underline"
                >
                    {expanded ? "Show fewer" : `Show all ${sources.length}`}
                </button>
            )}
        </section>
    )
}
