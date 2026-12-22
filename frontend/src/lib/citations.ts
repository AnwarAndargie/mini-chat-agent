/**
 * Inline citations: the model cites with markdown links to URLs its tools
 * returned. These helpers tidy those links for display and tie them to the
 * numbered source list.
 */

import type { Source } from "@/types/chat";

/** A source as listed beside an answer. Its number never changes, so a citation always matches its entry. */
export interface NumberedSource extends Source {
    number: number;
    cited: boolean;
}

const LINK = String.raw`\[[^\]\n]+\]\([^)\s]+\)`;
/**
 * Parentheses that hold nothing but links, with any punctuation after them. The last one may still be
 * open while the text streams in.
 */
const PARENTHESIZED_LINKS = new RegExp(
    String.raw`[ \t]*\((${LINK}(?:\s*[,;]?\s*${LINK})*)\s*(?:\)|$)([.,;:!?]?)`,
    "g",
);
/** A link, or the parenthesis before one, that has not fully arrived yet. */
const UNFINISHED_LINK = /\s?(?:\(|\(?\[[^\]\n]*(?:\](?:\([^)\n]*)?)?)$/;

/** "snow ([A](u), [B](v))." -> "snow. [A](u) [B](v)": citations render as chips that follow the sentence. */
export function unwrapCitations(markdown: string): string {
    return markdown.replace(PARENTHESIZED_LINKS, (_match, links: string, punctuation: string) =>
        [punctuation, ...(links.match(new RegExp(LINK, "g")) ?? [])].join(" "),
    );
}

/** Hide a citation until it is complete, so raw markdown never flashes by while a reply streams. */
export function hideUnfinishedLink(markdown: string): string {
    return markdown.replace(UNFINISHED_LINK, "");
}

/** URLs compare equal with or without a trailing slash. */
export function normalizeUrl(url: string): string {
    return url.replace(/\/$/, "");
}

/** Number the sources in the order the tools returned them and note which ones the answer cites. */
export function numberSources(sources: Source[], answer: string): NumberedSource[] {
    const cited = new Set([...answer.matchAll(/\]\(([^)\s]+)\)/g)].map((match) => normalizeUrl(match[1])));
    return sources.map((source, i) => ({ ...source, number: i + 1, cited: cited.has(normalizeUrl(source.url)) }));
}

/** Sources the answer cites come first; each group keeps its order. */
export function citedFirst(sources: NumberedSource[]): NumberedSource[] {
    return [...sources.filter((s) => s.cited), ...sources.filter((s) => !s.cited)];
}
