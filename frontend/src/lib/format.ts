/** Display formatting for durations, counts, dates and URLs. */

const DAY_MS = 24 * 60 * 60 * 1000;

export function formatDuration(ms: number | null | undefined): string {
    if (ms == null) return "";
    return ms < 1000 ? `${Math.round(ms)} ms` : `${(ms / 1000).toFixed(1)} s`;
}

export function formatCount(n: number): string {
    return n < 1000 ? String(n) : `${(n / 1000).toFixed(n < 10_000 ? 1 : 0)}k`;
}

/** Google reports search volume as "at least": 200000 -> "200K+". */
export function formatVolume(volume: number): string {
    const compact = new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(volume);
    return `${compact}+`;
}

export function pluralize(count: number, noun: string): string {
    return `${count} ${noun}${count === 1 ? "" : "s"}`;
}

/** "www.bbc.co.uk/news/…" -> "bbc.co.uk" */
export function hostOf(url: string): string {
    try {
        return new URL(url).hostname.replace(/^www\./, "");
    } catch {
        return url;
    }
}

/** Whole calendar days from `date` to `now`, in local time. */
function daysAgo(date: Date, now: Date): number {
    const midnight = (d: Date) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
    return Math.round((midnight(now) - midnight(date)) / DAY_MS);
}

/** When an article came out: "Today", "Yesterday" or "Dec 16". Text that is not a date is shown as it is. */
export function formatPublished(published: string, now = new Date()): string {
    // A bare date means that calendar day, but Date would read it as midnight UTC.
    const date = new Date(/^\d{4}-\d{2}-\d{2}$/.test(published) ? `${published}T00:00` : published);
    if (Number.isNaN(date.getTime())) return published;
    const days = daysAgo(date, now);
    if (days === 0) return "Today";
    if (days === 1) return "Yesterday";
    const sameYear = date.getFullYear() === now.getFullYear();
    return date.toLocaleDateString("en", { month: "short", day: "numeric", year: sameYear ? undefined : "numeric" });
}

/** Group items (newest first) under "Today", "Yesterday", "Last 7 days" and "Older", leaving out empty groups. */
export function groupByRecency<T>(items: T[], dateOf: (item: T) => string, now = new Date()) {
    const groups = new Map<string, T[]>();
    for (const item of items) {
        const days = daysAgo(new Date(dateOf(item)), now);
        const label = days <= 0 ? "Today" : days === 1 ? "Yesterday" : days < 7 ? "Last 7 days" : "Older";
        groups.set(label, [...(groups.get(label) ?? []), item]);
    }
    return [...groups].map(([label, grouped]) => ({ label, items: grouped }));
}
