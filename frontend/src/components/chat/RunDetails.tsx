import { formatCount, formatDuration } from "@/lib/format"
import type { TurnMetrics } from "@/types/chat"

/** How a reply ran: model, latency and tokens. */
export function RunDetails({ metrics }: { metrics: TurnMetrics }) {
    const rows = [
        ["Model", metrics.model],
        ["Answered in", formatDuration(metrics.latency_ms)],
        ["First word", formatDuration(metrics.time_to_first_token_ms)],
        [
            "Tokens",
            metrics.input_tokens + metrics.output_tokens > 0 &&
                `${formatCount(metrics.input_tokens)} in, ${formatCount(metrics.output_tokens)} out`,
        ],
    ].filter(([, value]) => value)

    return (
        <dl aria-label="Run details" className="space-y-1 border-t pt-3 text-[13px]">
            {rows.map(([label, value]) => (
                <div key={String(label)} className="flex justify-between gap-4">
                    <dt className="text-muted-foreground">{label}</dt>
                    <dd className="truncate">{value}</dd>
                </div>
            ))}
        </dl>
    )
}
