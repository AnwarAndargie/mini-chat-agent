import { describe, expect, it } from "vitest";
import { groupTurns } from "@/lib/turns";
import type { Message } from "@/types/chat";

const message = (id: string, role: Message["role"]): Message => ({
    id,
    role,
    conversation_id: "c",
    content: id,
    timestamp: "2026-01-01T00:00:00Z",
});

describe("groupTurns", () => {
    it("pairs each question with the replies that follow it", () => {
        const turns = groupTurns([
            message("q1", "user"),
            message("a1", "assistant"),
            message("q2", "user"),
        ]);

        expect(turns.map((t) => [t.question?.id, t.replies.map((r) => r.id)])).toEqual([
            ["q1", ["a1"]],
            ["q2", []],
        ]);
    });

    it("keeps a reply that has no question", () => {
        expect(groupTurns([message("a1", "assistant")])).toMatchObject([{ question: null, replies: [{ id: "a1" }] }]);
    });
});
