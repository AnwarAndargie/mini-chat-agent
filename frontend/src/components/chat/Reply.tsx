import { memo, useMemo, useState } from "react"
import { CircleStop } from "lucide-react"
import { AnswerText } from "@/components/chat/AnswerText"
import { CitationContext } from "@/components/chat/citation-context"
import { CopyButton } from "@/components/chat/CopyButton"
import { ResearchSteps } from "@/components/chat/ResearchSteps"
import { RunDetails } from "@/components/chat/RunDetails"
import { SourceList } from "@/components/chat/SourceList"
import { TrendCharts } from "@/components/chat/TrendChart"
import { citedFirst, normalizeUrl, numberSources } from "@/lib/citations"
import { collectRankings, collectSources, describeProgress } from "@/lib/tools"
import type { ToolActivity, TurnMetrics } from "@/types/chat"

export interface ReplyProps {
    content: string
    activity: ToolActivity[]
    metrics?: TurnMetrics | null
    isStreaming?: boolean
    interrupted?: boolean
}

/**
 * One answer: its research steps, trend charts and text, with the sources in the margin on wide screens.
 * Memoized so that finished answers don't re-render for every word of the one being written.
 */
export const Reply = memo(function Reply({
    content,
    activity,
    metrics,
    isStreaming = false,
    interrupted = false,
}: ReplyProps) {
    const [activeUrl, setActiveUrl] = useState<string | null>(null)
    const calls = useMemo(() => activity.flatMap((a) => (a.call ? [a.call] : [])), [activity])
    const rankings = useMemo(() => collectRankings(calls), [calls])
    const sources = useMemo(() => numberSources(collectSources(calls), content), [calls, content])

    const citations = useMemo(() => {
        const byUrl = new Map(sources.map((source) => [normalizeUrl(source.url), source]))
        return {
            sourceFor: (url: string | undefined) => (url ? byUrl.get(normalizeUrl(url)) : undefined),
            activeUrl,
            setActiveUrl,
        }
    }, [sources, activeUrl])

    return (
        <CitationContext.Provider value={citations}>
            <div className="grid gap-x-12 gap-y-7 @4xl:grid-cols-[minmax(0,1fr)_17rem]">
                <div className="min-w-0 space-y-6">
                    <ResearchSteps items={activity} />
                    <TrendCharts rankings={rankings} />
                    {content && <AnswerText content={content} isStreaming={isStreaming} />}
                    {isStreaming && !content && (
                        <p role="status" className="w-fit text-[17px] text-shimmer">
                            {describeProgress(activity)}…
                        </p>
                    )}
                    {interrupted && (
                        <p className="flex items-center gap-1.5 text-sm text-muted-foreground">
                            <CircleStop className="size-4" aria-hidden />
                            You stopped this answer
                        </p>
                    )}
                    {content && !isStreaming && <CopyButton text={content} />}
                </div>
                <aside className="min-w-0">
                    <div className="space-y-5 @4xl:sticky @4xl:top-8">
                        {/* Reordering while the text streams would make entries jump, so wait until it is done. */}
                        <SourceList sources={isStreaming ? sources : citedFirst(sources)} />
                        {metrics && <RunDetails metrics={metrics} />}
                    </div>
                </aside>
            </div>
        </CitationContext.Provider>
    )
})
