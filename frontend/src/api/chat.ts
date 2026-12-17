/**
 * Chat API module.
 *
 * Provides functions for all chat endpoints:
 *  - sendMessage        (non-streaming)
 *  - streamMessage      (SSE streaming)
 *  - listConversations  (sidebar list)
 *  - getMessages        (conversation thread)
 */

import { apiRequest, getApiUrl, getAuthToken } from "@/api/client";
import type {
    GetMessagesResponse,
    ListConversationsResponse,
    PaginationParams,
    SendMessageRequest,
    SendMessageResponse,
    StreamDoneEvent,
    StreamEvent,
    StreamStartEvent,
    StreamToolEndEvent,
    StreamToolStartEvent,
} from "@/types/chat";

/* ─── Non-streaming send ─────────────────────────────────── */

export async function sendMessage(
    payload: SendMessageRequest,
): Promise<SendMessageResponse> {
    return apiRequest<SendMessageResponse>("/chat/message", {
        method: "POST",
        body: JSON.stringify(payload),
    });
}

/* ─── Streaming send (SSE) ───────────────────────────────── */

/** Callbacks for one streamed reply. Every one is optional except onError. */
export interface StreamHandlers {
    onStart?: (event: StreamStartEvent) => void;
    onChunk?: (content: string) => void;
    onToolStart?: (event: StreamToolStartEvent) => void;
    onToolEnd?: (event: StreamToolEndEvent) => void;
    onDone?: (event: StreamDoneEvent) => void;
    onError: (detail: string) => void;
}

/** Parse a Server-Sent Events body into JSON events (one `data:` line per event). */
export async function* readSseEvents(body: ReadableStream<Uint8Array>): AsyncGenerator<StreamEvent> {
    const reader = body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (let chunk = await reader.read(); !chunk.done; chunk = await reader.read()) {
        buffer += decoder.decode(chunk.value, { stream: true });
        const blocks = buffer.split("\n\n");
        buffer = blocks.pop() ?? "";
        for (const block of blocks) {
            if (!block.startsWith("data: ")) continue;
            try {
                yield JSON.parse(block.slice(6)) as StreamEvent;
            } catch {
                // A malformed event is skipped rather than ending the stream.
            }
        }
    }
}

async function errorDetail(res: Response): Promise<string> {
    const body = await res.text();
    try {
        const json = JSON.parse(body);
        if (json.detail) return typeof json.detail === "string" ? json.detail : JSON.stringify(json.detail);
    } catch {
        /* not JSON: use the raw body */
    }
    return body || `Request failed: ${res.status}`;
}

/**
 * Send a message and stream the reply. Aborting `signal` closes the stream; the
 * server then stops the agent and saves the partial answer.
 */
export async function streamMessage(
    payload: SendMessageRequest,
    handlers: StreamHandlers,
    signal?: AbortSignal,
): Promise<void> {
    const headers: Record<string, string> = { "Content-Type": "application/json" };
    const token = getAuthToken();
    if (token) headers["Authorization"] = `Bearer ${token}`;

    try {
        const res = await fetch(getApiUrl("/chat/message/stream"), {
            method: "POST",
            headers,
            body: JSON.stringify(payload),
            signal,
        });
        if (!res.ok) {
            if (res.status === 401) window.dispatchEvent(new Event("auth:unauthorized"));
            handlers.onError(await errorDetail(res));
            return;
        }
        if (!res.body) {
            handlers.onError("No response body to read");
            return;
        }

        for await (const event of readSseEvents(res.body)) {
            switch (event.type) {
                case "start":
                    handlers.onStart?.(event);
                    break;
                case "chunk":
                    handlers.onChunk?.(event.content);
                    break;
                case "tool_start":
                    handlers.onToolStart?.(event);
                    break;
                case "tool_end":
                    handlers.onToolEnd?.(event);
                    break;
                case "done":
                    handlers.onDone?.(event);
                    break;
                case "error":
                    handlers.onError(event.request_id ? `${event.detail} (ref ${event.request_id})` : event.detail);
                    return;
            }
        }
    } catch (err) {
        if ((err as Error).name === "AbortError") return;
        handlers.onError((err as Error).message || "Network error");
    }
}

/* ─── List conversations ─────────────────────────────────── */

export async function listConversations(
    params?: PaginationParams,
): Promise<ListConversationsResponse> {
    const query = new URLSearchParams();
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));

    const qs = query.toString();
    const path = `/chat/conversations${qs ? `?${qs}` : ""}`;

    return apiRequest<ListConversationsResponse>(path);
}

/* ─── Get messages for a conversation ────────────────────── */

export async function getMessages(
    conversationId: string,
    params?: PaginationParams,
): Promise<GetMessagesResponse> {
    const query = new URLSearchParams();
    if (params?.limit != null) query.set("limit", String(params.limit));
    if (params?.offset != null) query.set("offset", String(params.offset));

    const qs = query.toString();
    const path = `/chat/conversations/${conversationId}/messages${qs ? `?${qs}` : ""}`;

    return apiRequest<GetMessagesResponse>(path);
}
