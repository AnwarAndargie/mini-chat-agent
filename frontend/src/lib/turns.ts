/** A thread is stored as a flat message list; the UI shows it as turns: a question and what answered it. */

import type { Message } from "@/types/chat";

export interface Turn {
    id: string;
    question: Message | null;
    replies: Message[];
}

export function groupTurns(messages: Message[]): Turn[] {
    const turns: Turn[] = [];
    for (const message of messages) {
        if (message.role === "user") {
            turns.push({ id: message.id, question: message, replies: [] });
        } else if (message.role === "assistant") {
            const current = turns[turns.length - 1];
            if (current) current.replies.push(message);
            else turns.push({ id: message.id, question: null, replies: [message] });
        }
    }
    return turns;
}
