import { useLayoutEffect, useMemo, useRef } from "react"
import { Question } from "@/components/chat/Question"
import { Reply, type ReplyProps } from "@/components/chat/Reply"
import { activityFromCalls } from "@/lib/tools"
import { groupTurns } from "@/lib/turns"
import { useChat } from "@/state/chat-context"
import type { Message } from "@/types/chat"

function storedReply({ content, tool_calls, metrics, interrupted }: Message): ReplyProps {
    return { content, activity: activityFromCalls(tool_calls), metrics, interrupted }
}

/** The conversation, as a series of questions and answers. */
export function Thread() {
    const { messages, messagesLoading, isStreaming, streamingContent, toolActivity } = useChat()
    const turns = useMemo(
        () => groupTurns(messages).map((turn) => ({ ...turn, replies: turn.replies.map(storedReply) })),
        [messages],
    )
    const latestTurnRef = useRef<HTMLElement>(null)
    const latestTurnId = turns[turns.length - 1]?.id

    const liveReply: ReplyProps | null = isStreaming
        ? { content: streamingContent, activity: toolActivity, isStreaming }
        : null

    // Bring a new question to the top and let its answer fill in below, so the text never moves while it is read.
    useLayoutEffect(() => {
        latestTurnRef.current?.scrollIntoView({ block: "start" })
    }, [latestTurnId])

    return (
        <div className="[container-type:size] min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto w-full max-w-[66rem] px-5 sm:px-8">
                <h1 className="sr-only">Conversation</h1>
                {messagesLoading && turns.length === 0 && <ThreadSkeleton />}
                {turns.map((turn, i) => {
                    const isLatest = i === turns.length - 1
                    return (
                        <article
                            key={turn.id}
                            ref={isLatest ? latestTurnRef : undefined}
                            /* The latest turn fills the view, which leaves room to scroll its question to the top. */
                            className="space-y-6 pt-8 pb-14 -scroll-mt-px not-first-of-type:border-t not-first-of-type:last:min-h-[calc(100cqh+1px)] md:pt-12"
                        >
                            {turn.question && <Question text={turn.question.content} />}
                            {/* Keyed by position: a finished reply takes over from the live one without remounting. */}
                            {(isLatest && liveReply ? [...turn.replies, liveReply] : turn.replies).map(
                                (reply, position) => (
                                    <Reply key={position} {...reply} />
                                ),
                            )}
                        </article>
                    )
                })}
            </div>
        </div>
    )
}

function ThreadSkeleton() {
    return (
        <div role="status" aria-label="Loading conversation" className="max-w-[44rem] animate-pulse space-y-4 pt-12">
            <div className="h-8 w-3/4 rounded-lg bg-secondary" />
            <div className="h-4 w-full rounded bg-secondary" />
            <div className="h-4 w-11/12 rounded bg-secondary" />
            <div className="h-4 w-2/3 rounded bg-secondary" />
        </div>
    )
}
