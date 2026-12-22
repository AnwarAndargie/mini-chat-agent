import { AlertCircle, Loader2 } from "lucide-react"
import { formatDuration } from "@/lib/format"
import { describeToolCall, toolPresentation } from "@/lib/tools"
import type { ToolActivity } from "@/types/chat"

/** The tool calls behind a reply: what ran, with which input, how long it took, and whether it worked. */
export function ResearchSteps({ items }: { items: ToolActivity[] }) {
    if (items.length === 0) return null
    return (
        <ol className="flex flex-wrap gap-1.5" aria-label="Research steps">
            {items.map((item) => (
                <li
                    key={item.id}
                    className="flex h-7 max-w-full min-w-0 animate-rise items-center gap-1.5 rounded-full border px-2.5 text-[13px]"
                >
                    <StepIcon item={item} />
                    <span className="truncate">{describeToolCall(item.tool, item.call?.input)}</span>
                    {item.status !== "running" && (
                        <span className="shrink-0 text-muted-foreground">
                            {item.status === "error" ? "Failed" : formatDuration(item.call?.duration_ms)}
                        </span>
                    )}
                </li>
            ))}
        </ol>
    )
}

function StepIcon({ item }: { item: ToolActivity }) {
    if (item.status === "running") {
        return <Loader2 className="size-3.5 shrink-0 animate-spin text-muted-foreground" aria-label="Running" />
    }
    if (item.status === "error") return <AlertCircle className="size-3.5 shrink-0 text-destructive" aria-hidden />
    const { icon: Icon } = toolPresentation(item.tool)
    return <Icon className="size-3.5 shrink-0 text-muted-foreground" aria-hidden />
}
