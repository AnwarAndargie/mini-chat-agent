import { formatPublished, hostOf } from "@/lib/format"
import { cn } from "@/lib/utils"
import type { Source } from "@/types/chat"

/** Who published a source, and when. */
export function SourceMeta({ source, className }: { source: Source; className?: string }) {
    return (
        <p className={cn("truncate text-xs text-muted-foreground", className)}>
            {source.publisher || hostOf(source.url)}
            {source.published && ` · ${formatPublished(source.published)}`}
        </p>
    )
}
