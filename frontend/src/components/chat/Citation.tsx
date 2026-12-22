import type { ComponentProps } from "react"
import { useCitation } from "@/components/chat/citation-context"
import { SourceMeta } from "@/components/chat/SourceMeta"
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip"
import { cn } from "@/lib/utils"

/** A link in an answer. One that points to a source renders as a numbered chip with a preview. */
export function Citation({ href, children }: ComponentProps<"a">) {
    const { source, isActive, highlightProps } = useCitation(href)
    const linkProps = { href, target: "_blank", rel: "noopener noreferrer" }

    if (!source) {
        return (
            <a {...linkProps} className="underline decoration-input underline-offset-4 hover:decoration-foreground">
                {children}
            </a>
        )
    }

    return (
        <Tooltip>
            <TooltipTrigger asChild>
                <a
                    {...linkProps}
                    {...highlightProps}
                    className={cn(
                        "mx-0.5 inline-flex max-w-56 items-baseline gap-1 rounded-md bg-secondary px-1.5 align-baseline text-[0.8em] leading-normal font-medium transition-colors",
                        isActive && "bg-highlight text-highlight-foreground",
                    )}
                >
                    <span className="opacity-60">{source.number}</span>
                    <span className="truncate">{children}</span>
                </a>
            </TooltipTrigger>
            <TooltipContent className="max-w-72">
                <p className="text-sm leading-snug font-semibold">{source.title}</p>
                <SourceMeta source={source} className="mt-1" />
            </TooltipContent>
        </Tooltip>
    )
}
