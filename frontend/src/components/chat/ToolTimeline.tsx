import { AlertCircle, Check, Loader2 } from "lucide-react"
import { formatDuration } from "@/lib/format"
import { describeToolCall, toolPresentation } from "@/lib/tools"
import { cn } from "@/lib/utils"
import type { ToolActivity } from "@/types/chat"

/** The tool calls behind a reply: what ran, with which input, how long it took, and whether it worked. */
export function ToolTimeline({ items, className }: { items: ToolActivity[]; className?: string }) {
    if (items.length === 0) return null
    return (
        <ol className={cn("flex max-w-full flex-col gap-1 text-xs text-muted-foreground", className)} aria-label="Tool calls">
            {items.map((item) => {
                const Icon = toolPresentation(item.tool).icon
                const sources = item.call?.sources.length ?? 0
                return (
                    <li key={item.id} className="flex items-center gap-2">
                        <StatusIcon status={item.status} />
                        <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden />
                        <span className="truncate">{describeToolCall(item.tool, item.call?.input)}</span>
                        {item.status !== "running" && (
                            <span className="shrink-0 tabular-nums opacity-70">
                                {formatDuration(item.call?.duration_ms)}
                                {sources > 0 && ` · ${sources} source${sources === 1 ? "" : "s"}`}
                                {item.status === "error" && " · failed"}
                            </span>
                        )}
                    </li>
                )
            })}
        </ol>
    )
}

function StatusIcon({ status }: { status: ToolActivity["status"] }) {
    if (status === "running") return <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-label="Running" />
    if (status === "error") return <AlertCircle className="h-3.5 w-3.5 shrink-0 text-destructive" aria-label="Failed" />
    return <Check className="h-3.5 w-3.5 shrink-0 text-emerald-600" aria-label="Done" />
}
