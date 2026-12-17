import { formatCount, formatDuration } from "@/lib/format"
import type { TurnMetrics } from "@/types/chat"

/** One quiet line on how a reply ran: model, latency, time to first token and tokens. */
export function MetricsFooter({ metrics }: { metrics: TurnMetrics }) {
    const parts = [
        metrics.model,
        formatDuration(metrics.latency_ms),
        metrics.time_to_first_token_ms != null && `first token ${formatDuration(metrics.time_to_first_token_ms)}`,
        metrics.input_tokens + metrics.output_tokens > 0 &&
            `${formatCount(metrics.input_tokens)} in / ${formatCount(metrics.output_tokens)} out tokens`,
    ].filter(Boolean)

    return <p className="text-[11px] tabular-nums text-muted-foreground/80">{parts.join(" · ")}</p>
}
