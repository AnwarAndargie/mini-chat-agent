import { createContext, useContext } from "react";
import type { Conversation, Message } from "@/types/chat";

/* ── Context shape ───────────────────────────────────────── */

export interface ChatContextValue {
    /** Sidebar conversation list (newest first). */
    conversations: Conversation[];
    /** Whether the conversation list is loading. */
    conversationsLoading: boolean;
    /** The currently active conversation ID, or null for a new chat. */
    activeConversationId: string | null;
    /** Messages for the active conversation. */
    messages: Message[];
    /** Whether messages are loading for the active conversation. */
    messagesLoading: boolean;
    /** Whether the assistant is currently streaming a reply. */
    isStreaming: boolean;
    /** The in-progress assistant text while streaming. */
    streamingContent: string;
    /** Current tool activity status (e.g. "Searching web..."), or null. */
    toolStatus: string | null;
    /** Error from the last operation. */
    error: string | null;
    /** Start a brand-new conversation (clears active). */
    startNewChat: () => void;
    /** Select an existing conversation. */
    selectConversation: (id: string) => void;
    /** Send a user message (with streaming reply). */
    sendMessage: (text: string) => Promise<void>;
    /** Stop the current stream (if any). */
    stopStreaming: () => void;
    /** Clear the current error. */
    clearError: () => void;
    /** Refresh the conversation list. */
    refreshConversations: () => Promise<void>;
}

export const ChatContext = createContext<ChatContextValue | null>(null);

/* ── Hook ────────────────────────────────────────────────── */

export function useChat(): ChatContextValue {
    const ctx = useContext(ChatContext);
    if (!ctx) {
        throw new Error("useChat must be used within a ChatProvider");
    }
    return ctx;
}
