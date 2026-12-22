/* ── Chat Domain Types (mirror backend/app/schemas/chat.py) ── */

/** A document a tool returned, which the answer can cite. */
export interface Source {
    title: string;
    url: string;
    publisher?: string | null;
    published?: string | null;
}

/** A trending search. `volume` is the least number of searches Google reports for it. */
export interface Trend {
    term: string;
    volume: number | null;
}

/** A finished tool call behind an assistant reply. */
export interface ToolCall {
    id: string;
    tool: string;
    input: Record<string, unknown>;
    is_error: boolean;
    sources: Source[];
    /** Ranked trending searches; absent on calls stored before the API returned them. */
    trends?: Trend[];
    duration_ms?: number | null;
}

/** How one assistant turn ran. */
export interface TurnMetrics {
    provider: string;
    model: string | null;
    latency_ms: number;
    time_to_first_token_ms: number | null;
    model_calls: number;
    input_tokens: number;
    output_tokens: number;
    tool_calls: number;
    tool_errors: number;
}

/** A single message in a conversation. */
export interface Message {
    id: string;
    conversation_id: string;
    role: "user" | "assistant" | "system";
    content: string;
    timestamp: string;
    tools_used?: string[] | null;
    tool_calls?: ToolCall[] | null;
    metrics?: TurnMetrics | null;
    /** The user stopped this reply before it finished. */
    interrupted?: boolean;
}

/** Conversation summary returned by the list endpoint. */
export interface Conversation {
    id: string;
    title: string | null;
    created_at: string;
    updated_at: string;
}

/** A tool call as the UI shows it while a reply streams. */
export interface ToolActivity {
    id: string;
    tool: string;
    status: "running" | "done" | "error";
    /** Present once the tool has finished. */
    call?: ToolCall;
}

/* ── Request / Response shapes ───────────────────────────── */

export interface SendMessageRequest {
    message: string;
    conversation_id?: string | null;
}

export interface SendMessageResponse {
    conversation_id: string;
    conversation_created: boolean;
    message: Message;
}

export interface ListConversationsResponse {
    conversations: Conversation[];
}

export interface GetMessagesResponse {
    messages: Message[];
    conversation_id: string;
}

/* ── SSE stream event types ──────────────────────────────── */

export interface StreamStartEvent {
    type: "start";
    conversation_id: string;
    conversation_created: boolean;
}

export interface StreamChunkEvent {
    type: "chunk";
    content: string;
}

export interface StreamToolStartEvent {
    type: "tool_start";
    id: string;
    tool: string;
}

export interface StreamToolEndEvent extends ToolCall {
    type: "tool_end";
}

export interface StreamDoneEvent {
    type: "done";
    conversation_id: string;
    conversation_created: boolean;
    message_id: string | null;
    message: Message | null;
    metrics: TurnMetrics;
}

export interface StreamErrorEvent {
    type: "error";
    detail: string;
    request_id?: string;
}

export type StreamEvent =
    | StreamStartEvent
    | StreamChunkEvent
    | StreamToolStartEvent
    | StreamToolEndEvent
    | StreamDoneEvent
    | StreamErrorEvent;

/* ── Pagination params ───────────────────────────────────── */

export interface PaginationParams {
    limit?: number;
    offset?: number;
}
