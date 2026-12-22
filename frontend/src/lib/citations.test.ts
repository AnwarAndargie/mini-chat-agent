import { describe, expect, it } from "vitest";
import { citedFirst, hideUnfinishedLink, numberSources, unwrapCitations } from "@/lib/citations";

const source = (url: string) => ({ title: url, url });

describe("unwrapCitations", () => {
    it("drops parentheses that only hold links and puts the punctuation first", () => {
        expect(unwrapCitations("Snow ([A](https://a.test)).")).toBe("Snow. [A](https://a.test)");
        expect(unwrapCitations("Snow ([A](https://a.test), [B](https://b.test)).")).toBe(
            "Snow. [A](https://a.test) [B](https://b.test)",
        );
    });

    it("handles a closing parenthesis that has not streamed in yet", () => {
        expect(unwrapCitations("Snow ([A](https://a.test)")).toBe("Snow [A](https://a.test)");
    });

    it("keeps parentheses with other text", () => {
        const text = "Snow (see [A](https://a.test) for more) and (nothing linked).";
        expect(unwrapCitations(text)).toBe(text);
    });
});

describe("hideUnfinishedLink", () => {
    it.each(["Snow ([Exam", "Snow ([Example]", "Snow ([Example](https://exa", "Snow [Example](", "Snow ("])(
        "leaves no raw markdown for %j",
        (text) => {
            expect(hideUnfinishedLink(text)).toBe("Snow");
        },
    );

    it("keeps finished links and ordinary text", () => {
        expect(hideUnfinishedLink("Snow [A](https://a.test)")).toBe("Snow [A](https://a.test)");
        expect(hideUnfinishedLink("Snow (up to a foot)")).toBe("Snow (up to a foot)");
    });
});

describe("numberSources", () => {
    it("numbers in tool order, marks cited sources and lists them first", () => {
        const sources = [source("https://a.test"), source("https://b.test/story/"), source("https://c.test")];
        const numbered = numberSources(sources, "Per [B](https://b.test/story).");

        expect(numbered.map((s) => [s.number, s.cited])).toEqual([
            [1, false],
            [2, true],
            [3, false],
        ]);
        expect(citedFirst(numbered).map((s) => s.number)).toEqual([2, 1, 3]);
    });
});
