/**
 * Scripted agent turns for the mock API: what Stringer "does" for a given prompt.
 *
 * Each scenario is a list of steps the mock API turns into SSE events with
 * realistic pacing: tool calls take time, answer text streams word by word.
 * Sources and URLs are illustrative examples, not real articles.
 */

/** @typedef {{ title: string, url: string, publisher?: string, published?: string }} Source */
/** @typedef {{ tool: string, input: Record<string, unknown>, sources: Source[], ms: number }} ToolStep */
/** @typedef {{ match: RegExp, tools: ToolStep[], answer: string }} Scenario */

const today = new Date().toISOString().slice(0, 10)

/** @type {Scenario[]} */
export const SCENARIOS = [
    {
        match: /trending in the US/i,
        tools: [
            {
                tool: "get_trending_terms",
                input: { geo: "US" },
                ms: 900,
                sources: [
                    { title: "Winter storm warning for the Northeast", url: "https://example.com/weather/storm", publisher: "Example Weather", published: today },
                ],
            },
            {
                tool: "get_news_by_keyword",
                input: { keyword: "winter storm Northeast", period_days: 1 },
                ms: 1600,
                sources: [
                    { title: "Northeast braces for first major snowstorm of the season", url: "https://example.com/news/snowstorm", publisher: "Example News", published: today },
                    { title: "Airlines cancel flights ahead of storm", url: "https://example.com/travel/flights", publisher: "Example Travel", published: today },
                ],
            },
        ],
        answer:
            "The top US search right now is **winter storm warning**. A major snowstorm is forecast for the Northeast " +
            "tonight, with up to a foot of snow expected in some cities ([Example News](https://example.com/news/snowstorm)). " +
            "Searches spiked as airlines started cancelling flights ahead of it ([Example Travel](https://example.com/travel/flights)).\n\n" +
            "Also trending: holiday shipping deadlines and the college football playoff schedule.",
    },
    {
        match: /UK|Britain|England/i,
        tools: [
            {
                tool: "get_trending_terms",
                input: { geo: "GB" },
                ms: 1000,
                sources: [
                    { title: "Premier League title race tightens", url: "https://example.com/sport/premier-league", publisher: "Example Sport", published: today },
                ],
            },
        ],
        answer:
            "In the UK the mood is different: the top search is the **Premier League** title race after last night's " +
            "results ([Example Sport](https://example.com/sport/premier-league)). Weather is trending there too, " +
            "but for heavy rain rather than snow.",
    },
]

/** @type {Scenario} */
export const FALLBACK = {
    match: /.*/,
    tools: [],
    answer:
        "This is the Stringer demo server, which only knows a few scripted questions. " +
        "Run the real backend to ask anything.",
}

export function scenarioFor(prompt) {
    return SCENARIOS.find((s) => s.match.test(prompt)) ?? FALLBACK
}
