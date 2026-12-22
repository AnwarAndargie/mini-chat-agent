import { cn } from "@/lib/utils"

/** Longer than this, a question reads as a note rather than a headline. */
const HEADLINE_MAX_CHARS = 140

/** The user's message, set as the headline of its turn. */
export function Question({ text }: { text: string }) {
    const isHeadline = text.length <= HEADLINE_MAX_CHARS && !text.includes("\n")
    return (
        <h2
            className={cn(
                "max-w-[44rem] wrap-break-word whitespace-pre-wrap",
                isHeadline
                    ? "text-[1.625rem] leading-[1.15] font-bold tracking-[-0.02em] text-balance sm:text-[2rem]"
                    : "text-[17px] leading-relaxed font-medium",
            )}
        >
            {text}
        </h2>
    )
}
