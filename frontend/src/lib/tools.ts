/**
 * How each agent tool is shown in the UI: a label, an icon, and a one-line
 * summary of its input. Unknown tools fall back to their name.
 */

import { Globe, MapPin, Newspaper, Search, Shapes, TrendingUp, Wrench, type LucideIcon } from "lucide-react";
import { pluralize } from "@/lib/format";
import type { Source, ToolActivity, ToolCall, Trend } from "@/types/chat";

interface ToolPresentation {
    label: string;
    icon: LucideIcon;
    /** What the agent is doing while the tool runs. */
    progress: string;
    /** Short description of the call's input, e.g. "GB" or "“solar power”". */
    describe?: (input: Record<string, unknown>) => string | undefined;
}

const text = (value: unknown): string | undefined =>
    typeof value === "string" && value.trim() ? value.trim() : undefined;
const quoted = (value: unknown): string | undefined => {
    const t = text(value);
    return t && `“${t}”`;
};

const TOOLS: Record<string, ToolPresentation> = {
    tavily_web_search: { label: "Web search", icon: Search, progress: "Searching the web", describe: (i) => quoted(i.query) },
    get_trending_terms: { label: "Trending searches", icon: TrendingUp, progress: "Checking trending searches", describe: (i) => text(i.geo) },
    get_news_by_keyword: { label: "News search", icon: Newspaper, progress: "Searching the news", describe: (i) => quoted(i.keyword) },
    get_news_by_location: { label: "Local news", icon: MapPin, progress: "Reading local news", describe: (i) => text(i.location) },
    get_news_by_topic: { label: "Topic news", icon: Shapes, progress: "Reading topic news", describe: (i) => text(i.topic)?.toLowerCase() },
    get_top_news: { label: "Top stories", icon: Globe, progress: "Reading the top stories" },
};

export function toolPresentation(tool: string): ToolPresentation {
    const name = tool.replace(/_/g, " ");
    return TOOLS[tool] ?? { label: name, icon: Wrench, progress: `Running ${name}` };
}

export function describeToolCall(tool: string, input: Record<string, unknown> | undefined): string {
    const { label, describe } = toolPresentation(tool);
    const detail = input ? describe?.(input) : undefined;
    return detail ? `${label} · ${detail}` : label;
}

/** Sources of a reply's tool calls, in call order, without duplicate URLs. */
export function collectSources(calls: ToolCall[] | null | undefined): Source[] {
    const seen = new Set<string>();
    const sources: Source[] = [];
    for (const call of calls ?? []) {
        for (const source of call.sources) {
            if (!seen.has(source.url)) {
                seen.add(source.url);
                sources.push(source);
            }
        }
    }
    return sources;
}

/** What the agent is doing right now, for a reply that has no text yet. */
export function describeProgress(activity: ToolActivity[]): string {
    const running = activity.filter((a) => a.status === "running");
    if (running.length > 0) return toolPresentation(running[running.length - 1].tool).progress;
    const sources = collectSources(activity.flatMap((a) => (a.call ? [a.call] : []))).length;
    return sources > 0 ? `Reading ${pluralize(sources, "source")}` : "Thinking";
}

export interface TrendRanking {
    id: string;
    /** Country name, e.g. "United States". */
    region: string;
    trends: Trend[];
}

const regionNames = new Intl.DisplayNames("en", { type: "region" });

function regionName(code: unknown): string {
    try {
        return regionNames.of(text(code) ?? "US") ?? "";
    } catch {
        return String(code);
    }
}

/** The trend rankings behind a reply, one per country it looked up. */
export function collectRankings(calls: ToolCall[]): TrendRanking[] {
    return calls
        .filter((call) => call.trends?.some((trend) => trend.volume))
        .map((call) => ({ id: call.id, region: regionName(call.input.geo), trends: call.trends ?? [] }));
}

/** Finished tool calls as timeline entries. */
export function activityFromCalls(calls: ToolCall[] | null | undefined): ToolActivity[] {
    return (calls ?? []).map((call) => ({
        id: call.id,
        tool: call.tool,
        status: call.is_error ? "error" : "done",
        call,
    }));
}
