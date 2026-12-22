/**
 * Scripted agent turns for the mock API: what Stringer "does" for a given prompt.
 *
 * Each scenario is a list of steps the mock API turns into SSE events with
 * realistic pacing: tool calls take time, answer text streams word by word.
 * Everything here is sample data: the outlets, headlines, volumes and URLs are invented.
 */

/** @typedef {{ title: string, url: string, publisher?: string, published?: string }} Source */
/** @typedef {{ term: string, volume: number }} Trend */
/** @typedef {{ tool: string, input: Record<string, unknown>, sources: Source[], trends?: Trend[], ms: number }} ToolStep */
/** @typedef {{ match: RegExp, tools: ToolStep[], answer: string }} Scenario */

const DAY_MS = 24 * 60 * 60 * 1000
const daysAgo = (days) => new Date(Date.now() - days * DAY_MS).toISOString()

/** @returns {Source} */
const source = (publisher, slug, title, days = 0) => ({
    title,
    url: `https://example.com/${slug}`,
    publisher,
    published: daysAgo(days),
})

const US_TRENDS = [
    { term: "winter storm warning", volume: 500_000 },
    { term: "college football playoff", volume: 200_000 },
    { term: "flight status", volume: 200_000 },
    { term: "last day to ship", volume: 100_000 },
    { term: "snow day calculator", volume: 50_000 },
    { term: "road conditions", volume: 20_000 },
]
const UK_TRENDS = [
    { term: "premier league table", volume: 200_000 },
    { term: "train strikes", volume: 100_000 },
    { term: "christmas tv guide", volume: 50_000 },
    { term: "panto tickets", volume: 50_000 },
    { term: "flood alerts", volume: 20_000 },
    { term: "bin collection days", volume: 20_000 },
]

/** @type {Scenario[]} */
export const SCENARIOS = [
    {
        match: /^compare/i,
        tools: [
            {
                tool: "get_trending_terms",
                input: { geo: "US" },
                ms: 900,
                trends: US_TRENDS,
                sources: [
                    source("Tri-State Weather", "weather/storm-warning", "Winter storm warning issued from Philadelphia to Boston"),
                    source("Departures Daily", "travel/flights", "Airlines cancel hundreds of flights ahead of the storm"),
                ],
            },
            {
                tool: "get_trending_terms",
                input: { geo: "GB" },
                ms: 700,
                trends: UK_TRENDS,
                sources: [
                    source("Touchline", "sport/title-race", "Three points separate the top four after a wild weekend"),
                    source("The Commuter", "uk/rail", "Rail unions confirm walkouts for the last week of December", 1),
                ],
            },
        ],
        answer:
            "Weather leads in the US and football leads in the UK, but both countries share one worry: " +
            "**getting home for the holidays**.\n\n" +
            "- **US:** A storm warning runs from Philadelphia to Boston ([Tri-State Weather](https://example.com/weather/storm-warning)), " +
            "and airlines have cancelled hundreds of flights ([Departures Daily](https://example.com/travel/flights)).\n" +
            "- **UK:** Rail walkouts are confirmed for the last week of December ([The Commuter](https://example.com/uk/rail)). " +
            "The top search is still the league table ([Touchline](https://example.com/sport/title-race)).",
    },
    {
        match: /trending in the US/i,
        tools: [
            {
                tool: "get_trending_terms",
                input: { geo: "US" },
                ms: 900,
                trends: US_TRENDS,
                sources: [
                    source("Tri-State Weather", "weather/storm-warning", "Winter storm warning issued from Philadelphia to Boston"),
                    source("Gridiron Weekly", "sport/playoff", "College football playoff: how the bracket works"),
                ],
            },
            {
                tool: "get_news_by_keyword",
                input: { keyword: "winter storm Northeast", period_days: 1 },
                ms: 1600,
                sources: [
                    source("The Harbor Post", "news/snowstorm", "Northeast braces for its first major snowstorm of the season"),
                    source("Departures Daily", "travel/flights", "Airlines cancel hundreds of flights ahead of the storm"),
                    source("Parcel Report", "business/shipping", "Holiday shipping deadlines move up as snow closes in", 1),
                ],
            },
        ],
        answer:
            "The top US search is **winter storm warning**. The Northeast expects its first major snowstorm of the season " +
            "tonight, with up to a foot of snow in some cities ([The Harbor Post](https://example.com/news/snowstorm)).\n\n" +
            "The storm explains most of the list. Airlines began cancelling flights this morning, which pushed up " +
            "searches for flight status ([Departures Daily](https://example.com/travel/flights)), and carriers moved " +
            "their holiday shipping deadlines forward ([Parcel Report](https://example.com/business/shipping)).\n\n" +
            "The exception is the college football playoff, which starts this weekend " +
            "([Gridiron Weekly](https://example.com/sport/playoff)).",
    },
    {
        match: /UK|Britain|England/i,
        tools: [
            {
                tool: "get_trending_terms",
                input: { geo: "GB" },
                ms: 1000,
                trends: UK_TRENDS,
                sources: [
                    source("Touchline", "sport/title-race", "Three points separate the top four after a wild weekend"),
                    source("The Commuter", "uk/rail", "Rail unions confirm walkouts for the last week of December", 1),
                    source("River Watch", "uk/floods", "Flood alerts in place across the west of England"),
                ],
            },
        ],
        answer:
            "Sport leads in the UK, not weather. The top search is **premier league table**, after results that left " +
            "three points between the top four clubs ([Touchline](https://example.com/sport/title-race)).\n\n" +
            "Travel is a worry in both countries, for different reasons: snow in the US, rail walkouts in the UK " +
            "([The Commuter](https://example.com/uk/rail)).",
    },
    {
        match: /technology/i,
        tools: [
            {
                tool: "get_news_by_topic",
                input: { topic: "TECHNOLOGY", period_days: 7 },
                ms: 1400,
                sources: [
                    source("Circuit Letter", "tech/battery", "Solid-state battery pilot line reaches its first production target", 2),
                    source("Open Source Digest", "tech/browser", "A volunteer-built browser engine passes a key web standards test", 3),
                    source("The Harbor Post", "tech/satellites", "Rural schools get satellite internet under a new state program", 4),
                ],
            },
        ],
        answer:
            "Three stories stand out this week:\n\n" +
            "- **Batteries.** A solid-state pilot line hit its first production target " +
            "([Circuit Letter](https://example.com/tech/battery)).\n" +
            "- **Browsers.** A volunteer-built engine passed a key web standards test " +
            "([Open Source Digest](https://example.com/tech/browser)).\n" +
            "- **Access.** Rural schools are getting satellite internet " +
            "([The Harbor Post](https://example.com/tech/satellites)).",
    },
    {
        match: /Berlin/i,
        tools: [
            {
                tool: "get_news_by_location",
                input: { location: "Berlin", period_days: 1 },
                ms: 1200,
                sources: [
                    source("Spree Courier", "berlin/transit", "Berlin extends night trains through the holidays"),
                    source("Spree Courier", "berlin/museum", "Museum Island reopens its north wing"),
                ],
            },
        ],
        answer:
            "Transport leads the local news: **night trains** will run every day through the holidays " +
            "([Spree Courier](https://example.com/berlin/transit)). Museum Island has also reopened its north wing " +
            "after two years of work ([Spree Courier](https://example.com/berlin/museum)).",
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

/** Conversations the demo account starts with, oldest first. */
export const HISTORY = [
    { question: "Which searches are up in the UK?", daysAgo: 12 },
    { question: "What's in the news in Berlin today?", daysAgo: 4 },
    { question: "What are the top technology stories this week?", daysAgo: 1 },
]
