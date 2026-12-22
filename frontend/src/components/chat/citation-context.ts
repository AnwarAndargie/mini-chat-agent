import { createContext, useContext } from "react"
import type { NumberedSource } from "@/lib/citations"

interface CitationContextValue {
    /** The source a link points to, or undefined if no tool returned it. */
    sourceFor: (url: string | undefined) => NumberedSource | undefined
    /** The source under the pointer or focus, in the answer or in the list. */
    activeUrl: string | null
    setActiveUrl: (url: string | null) => void
}

/** Links the citations in one answer with the entries of its source list. */
export const CitationContext = createContext<CitationContextValue>({
    sourceFor: () => undefined,
    activeUrl: null,
    setActiveUrl: () => {},
})

/** Handlers and state that light up a source wherever it appears in the reply. */
export function useCitation(url: string | undefined) {
    const { sourceFor, activeUrl, setActiveUrl } = useContext(CitationContext)
    const source = sourceFor(url)
    return {
        source,
        isActive: source !== undefined && source.url === activeUrl,
        highlightProps: {
            onPointerEnter: () => setActiveUrl(source?.url ?? null),
            onPointerLeave: () => setActiveUrl(null),
            onFocus: () => setActiveUrl(source?.url ?? null),
            onBlur: () => setActiveUrl(null),
        },
    }
}
