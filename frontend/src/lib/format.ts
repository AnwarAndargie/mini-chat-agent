/** Display formatting for durations, token counts and URLs. */

export function formatDuration(ms: number | null | undefined): string {
    if (ms == null) return "";
    return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function formatCount(n: number): string {
    return n < 1000 ? String(n) : `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`;
}

/** "www.bbc.co.uk/news/…" -> "bbc.co.uk" */
export function hostOf(url: string): string {
    try {
        return new URL(url).hostname.replace(/^www\./, "");
    } catch {
        return url;
    }
}
