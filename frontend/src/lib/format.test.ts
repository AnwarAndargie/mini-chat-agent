import { describe, expect, it } from "vitest";
import { formatPublished, formatVolume, groupByRecency } from "@/lib/format";

const NOW = new Date(2026, 11, 22, 9, 0);

describe("formatVolume", () => {
    it.each([
        [500, "500+"],
        [200_000, "200K+"],
        [2_500_000, "2.5M+"],
    ])("%i -> %s", (volume, label) => expect(formatVolume(volume)).toBe(label));
});

describe("formatPublished", () => {
    it.each([
        ["2026-12-22", "Today"],
        ["2026-12-21T23:30:00", "Yesterday"],
        ["2026-12-16", "Dec 16"],
        ["2025-12-16", "Dec 16, 2025"],
        ["last week", "last week"],
    ])("%s -> %s", (published, label) => expect(formatPublished(published, NOW)).toBe(label));
});

describe("groupByRecency", () => {
    it("groups by calendar day and leaves out empty groups", () => {
        const dates = ["2026-12-22T08:00:00", "2026-12-21T23:59:00", "2026-12-16T12:00:00", "2026-11-01T12:00:00"];
        expect(groupByRecency(dates, (d) => d, NOW)).toEqual([
            { label: "Today", items: [dates[0]] },
            { label: "Yesterday", items: [dates[1]] },
            { label: "Last 7 days", items: [dates[2]] },
            { label: "Older", items: [dates[3]] },
        ]);
    });
});
