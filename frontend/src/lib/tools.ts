/**
 * How each agent tool is shown in the UI: a label, an icon, and a one-line
 * summary of its input. Unknown tools fall back to their name.
 */

import { Globe, MapPin, Newspaper, Search, Shapes, TrendingUp, Wrench, type LucideIcon } from "lucide-react";
import type { Source, ToolActivity, ToolCall } from "@/types/chat";

interface ToolPresentation {
    label: string;
    icon: LucideIcon;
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
    tavily_web_search: { label: "Web search", icon: Search, describe: (i) => quoted(i.query) },
    get_trending_terms: { label: "Trending searches", icon: TrendingUp, describe: (i) => text(i.geo) },
    get_news_by_keyword: { label: "News search", icon: Newspaper, describe: (i) => quoted(i.keyword) },
    get_news_by_location: { label: "Local news", icon: MapPin, describe: (i) => text(i.location) },
    get_news_by_topic: { label: "Topic news", icon: Shapes, describe: (i) => text(i.topic)?.toLowerCase() },
    get_top_news: { label: "Top stories", icon: Globe },
};

export function toolPresentation(tool: string): ToolPresentation {
    return TOOLS[tool] ?? { label: tool.replace(/_/g, " "), icon: Wrench };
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

/** Finished tool calls as timeline entries. */
export function activityFromCalls(calls: ToolCall[] | null | undefined): ToolActivity[] {
    return (calls ?? []).map((call) => ({
        id: call.id,
        tool: call.tool,
        status: call.is_error ? "error" : "done",
        call,
    }));
}
