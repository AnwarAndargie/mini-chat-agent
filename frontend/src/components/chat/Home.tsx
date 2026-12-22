import type { ReactNode } from "react"
import { ArrowLeftRight, MapPin, Newspaper, TrendingUp } from "lucide-react"
import { TrendHalftone } from "@/components/brand/TrendHalftone"

/* Starter questions that show the range: trends, comparing countries, topics and places. */
const SUGGESTIONS = [
    { question: "What's trending in the US right now, and why?", icon: TrendingUp },
    { question: "Compare what's trending in the US and the UK", icon: ArrowLeftRight },
    { question: "What are the top technology stories this week?", icon: Newspaper },
    { question: "What's in the news in Berlin today?", icon: MapPin },
] as const

interface HomeProps {
    /** The message box. */
    composer: ReactNode
    onAsk: (question: string) => void
}

/** A new chat: the message box and a few questions to start from. */
export function Home({ composer, onAsk }: HomeProps) {
    return (
        <div className="relative isolate flex min-h-0 flex-1 flex-col overflow-y-auto">
            <TrendHalftone className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-[52%] w-full text-highlight" />
            <div className="mx-auto flex w-full max-w-[45rem] flex-1 flex-col justify-center px-5 pt-10 pb-[24vh] sm:px-8">
                <h1 className="text-[2.75rem] leading-none font-extrabold tracking-[-0.04em] sm:text-[4rem]">
                    What's the story?
                </h1>
                <p className="mt-4 mb-7 text-lg leading-snug text-pretty text-muted-foreground">
                    Ask what's trending or in the news. Every answer links to its sources.
                </p>
                {composer}
                <ul className="mt-4 grid gap-2 sm:grid-cols-2">
                    {SUGGESTIONS.map(({ question, icon: Icon }) => (
                        <li key={question}>
                            <button
                                type="button"
                                onClick={() => onAsk(question)}
                                className="flex h-full w-full items-start gap-2.5 rounded-xl border bg-card px-3.5 py-3 text-left text-[15px] leading-snug transition-colors hover:border-foreground/45"
                            >
                                <Icon className="mt-0.5 size-4 shrink-0 text-muted-foreground" aria-hidden />
                                {question}
                            </button>
                        </li>
                    ))}
                </ul>
            </div>
        </div>
    )
}
