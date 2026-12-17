import { Bot, CircleStop, User } from "lucide-react"
import ReactMarkdown, { type Components } from "react-markdown"
import { MetricsFooter } from "@/components/chat/MetricsFooter"
import { SourceList } from "@/components/chat/SourceList"
import { ToolTimeline } from "@/components/chat/ToolTimeline"
import { cn } from "@/lib/utils"
import type { Message, Source, ToolActivity, TurnMetrics } from "@/types/chat"

/* Markdown styling for assistant messages. Links (the model's inline citations) open in a new tab. */
const markdownComponents: Components = {
    p: ({ node: _node, children, ...props }) => <p className="mb-2 last:mb-0 wrap-break-word" {...props}>{children}</p>,
    strong: ({ node: _node, children, ...props }) => <strong className="font-semibold" {...props}>{children}</strong>,
    ul: ({ node: _node, children, ...props }) => <ul className="my-2 list-disc pl-5 space-y-0.5 wrap-break-word" {...props}>{children}</ul>,
    ol: ({ node: _node, children, ...props }) => <ol className="my-2 list-decimal pl-5 space-y-0.5 wrap-break-word" {...props}>{children}</ol>,
    li: ({ node: _node, children, ...props }) => <li className="leading-relaxed wrap-break-word" {...props}>{children}</li>,
    code: ({ node: _node, className, children, ...props }) => {
        const isBlock = className?.includes("language-")
        return isBlock ? (
            <code className={cn("block rounded bg-muted-foreground/15 px-3 py-2 text-[0.9em] font-mono whitespace-pre-wrap break-all", className)} {...props}>
                {children}
            </code>
        ) : (
            <code className="rounded bg-muted-foreground/15 px-1.5 py-0.5 text-[0.9em] font-mono break-all" {...props}>
                {children}
            </code>
        )
    },
    pre: ({ node: _node, children, ...props }) => (
        <pre className="my-2 max-w-full overflow-x-auto rounded bg-muted-foreground/15 px-3 py-2 text-[0.9em] font-mono whitespace-pre" {...props}>
            {children}
        </pre>
    ),
    a: ({ node: _node, children, ...props }) => (
        <a className="text-primary underline underline-offset-2 wrap-break-word" target="_blank" rel="noopener noreferrer" {...props}>
            {children}
        </a>
    ),
}

interface MessageBubbleProps {
    role: Message["role"]
    content: string
    isStreaming?: boolean
    interrupted?: boolean
    toolActivity?: ToolActivity[]
    sources?: Source[]
    metrics?: TurnMetrics | null
}

export function MessageBubble({
    role,
    content,
    isStreaming = false,
    interrupted = false,
    toolActivity = [],
    sources = [],
    metrics,
}: MessageBubbleProps) {
    const isUser = role === "user"

    if (isUser) {
        return (
            <div className="flex justify-end gap-3 py-4">
                <div className="min-w-0 max-w-[75%] rounded-2xl rounded-br-md bg-primary px-4 py-2.5 text-sm leading-relaxed text-primary-foreground whitespace-pre-wrap wrap-break-word">
                    {content}
                </div>
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary text-primary-foreground">
                    <User className="h-4 w-4" />
                </div>
            </div>
        )
    }

    const hasText = content.length > 0
    return (
        <div className="flex justify-start gap-3 py-4">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
                <Bot className="h-4 w-4" />
            </div>

            <div className="flex min-w-0 max-w-[85%] flex-col items-start gap-2">
                <ToolTimeline items={toolActivity} className="pt-1.5" />

                {(hasText || isStreaming) && (
                    <div className="min-w-0 max-w-full overflow-hidden rounded-2xl rounded-bl-md bg-muted px-4 py-2.5 text-sm leading-relaxed text-foreground wrap-break-word [&_pre]:max-w-full">
                        {hasText && <ReactMarkdown components={markdownComponents}>{content}</ReactMarkdown>}
                        {isStreaming && (
                            <span className="ml-0.5 inline-block h-4 w-1 animate-pulse rounded-full bg-current align-text-bottom" />
                        )}
                    </div>
                )}

                {interrupted && (
                    <p className="flex items-center gap-1 text-xs text-muted-foreground">
                        <CircleStop className="h-3.5 w-3.5" aria-hidden />
                        Stopped
                    </p>
                )}
                {!isStreaming && <SourceList sources={sources} />}
                {metrics && <MetricsFooter metrics={metrics} />}
            </div>
        </div>
    )
}
