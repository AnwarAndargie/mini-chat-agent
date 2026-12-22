/**
 * Chat state: the conversation list, the active conversation's messages, and
 * the reply being streamed (its text and live tool activity).
 *
 * Stopping a reply keeps what was written so far, as the server does: the
 * partial answer stays in the thread, marked as stopped.
 */

import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import { useNavigate, useParams } from "react-router-dom";
import {
    getMessages as apiGetMessages,
    listConversations as apiListConversations,
    streamMessage,
} from "@/api/chat";
import type { Conversation, Message, ToolActivity, ToolCall } from "@/types/chat";
import { useAuth } from "@/state/auth-context";
import { ChatContext, type ChatContextValue } from "@/state/chat-context";

function finishedCalls(activity: ToolActivity[]): ToolCall[] {
    return activity.flatMap((a) => (a.call ? [a.call] : []));
}

export function ChatProvider({ children }: { children: ReactNode }) {
    const { isAuthenticated } = useAuth();
    const navigate = useNavigate();
    const { conversationId: urlConversationId } = useParams();

    /* Conversation list */
    const [conversations, setConversations] = useState<Conversation[]>([]);
    const [conversationsLoading, setConversationsLoading] = useState(false);

    /* Active conversation */
    const [activeConversationId, setActiveConversationId] = useState<string | null>(null);
    const [messages, setMessages] = useState<Message[]>([]);
    const [messagesLoading, setMessagesLoading] = useState(false);

    /* The reply being streamed. Refs mirror the state so stop() reads the latest values. */
    const [isStreaming, setIsStreaming] = useState(false);
    const [streamingContent, setStreamingContent] = useState("");
    const [toolActivity, setToolActivity] = useState<ToolActivity[]>([]);
    const streamTextRef = useRef("");
    const toolActivityRef = useRef<ToolActivity[]>([]);
    const streamConversationRef = useRef<string | null>(null);
    const abortRef = useRef<AbortController | null>(null);
    /* A conversation whose messages are already in state (a stopped new chat): don't refetch it. */
    const skipLoadRef = useRef<string | null>(null);

    /* Errors */
    const [error, setError] = useState<string | null>(null);
    const clearError = useCallback(() => setError(null), []);

    const updateToolActivity = useCallback((update: (prev: ToolActivity[]) => ToolActivity[]) => {
        toolActivityRef.current = update(toolActivityRef.current);
        setToolActivity(toolActivityRef.current);
    }, []);

    const resetStream = useCallback(() => {
        streamTextRef.current = "";
        toolActivityRef.current = [];
        streamConversationRef.current = null;
        setStreamingContent("");
        setToolActivity([]);
        setIsStreaming(false);
    }, []);

    /* ── Sync the URL and the active conversation ──────────── */

    useEffect(() => {
        if (urlConversationId && urlConversationId !== activeConversationId) {
            setActiveConversationId(urlConversationId);
        } else if (!urlConversationId && activeConversationId) {
            setActiveConversationId(null);
            setMessages([]);
        }
    }, [urlConversationId, activeConversationId]);

    /* ── Conversation list ─────────────────────────────────── */

    const refreshConversations = useCallback(async () => {
        setConversationsLoading(true);
        try {
            const data = await apiListConversations({ limit: 50 });
            setConversations(data.conversations);
        } catch (err) {
            setError((err as Error).message || "Failed to load conversations");
        } finally {
            setConversationsLoading(false);
        }
    }, []);

    useEffect(() => {
        if (isAuthenticated) {
            refreshConversations();
        } else {
            setConversations([]);
            setActiveConversationId(null);
            setMessages([]);
        }
    }, [isAuthenticated, refreshConversations]);

    /* ── Messages of the active conversation ───────────────── */

    useEffect(() => {
        if (!activeConversationId) {
            setMessages([]);
            setMessagesLoading(false);
            return;
        }
        if (skipLoadRef.current === activeConversationId) {
            skipLoadRef.current = null;
            return;
        }

        let cancelled = false;
        setMessagesLoading(true);
        apiGetMessages(activeConversationId)
            .then((data) => {
                if (!cancelled) setMessages(data.messages);
            })
            .catch((err: Error) => {
                if (!cancelled) setError(err.message || "Failed to load messages");
            })
            .finally(() => {
                if (!cancelled) setMessagesLoading(false);
            });
        return () => {
            cancelled = true;
        };
    }, [activeConversationId]);

    /* ── Navigation ────────────────────────────────────────── */

    const startNewChat = useCallback(() => {
        abortRef.current?.abort();
        resetStream();
        setActiveConversationId(null);
        setMessages([]);
        setError(null);
        navigate("/chat");
    }, [navigate, resetStream]);

    const selectConversation = useCallback(
        (id: string) => {
            if (id === activeConversationId) return;
            abortRef.current?.abort();
            resetStream();
            setError(null);
            navigate(`/chat/${id}`);
        },
        [activeConversationId, navigate, resetStream],
    );

    /* ── Stop: keep the partial answer ─────────────────────── */

    const stopStreaming = useCallback(() => {
        if (!abortRef.current) return;
        abortRef.current.abort();
        abortRef.current = null;

        const conversationId = streamConversationRef.current;
        const partial: Message = {
            id: `stopped-${Date.now()}`,
            conversation_id: conversationId ?? "",
            role: "assistant",
            content: streamTextRef.current,
            timestamp: new Date().toISOString(),
            tool_calls: finishedCalls(toolActivityRef.current),
            interrupted: true,
        };
        setMessages((prev) => [...prev, partial]);
        resetStream();

        // A new conversation was created server-side: show it in the URL and sidebar
        // without refetching (the server may still be saving the partial answer).
        // (The URL effect makes it the active conversation.)
        if (conversationId && conversationId !== activeConversationId) {
            skipLoadRef.current = conversationId;
            navigate(`/chat/${conversationId}`, { replace: true });
        }
        refreshConversations();
    }, [activeConversationId, navigate, refreshConversations, resetStream]);

    /* ── Send a message and stream the reply ───────────────── */

    const sendMsg = useCallback(
        async (text: string) => {
            const trimmed = text.trim();
            if (!trimmed) return;
            setError(null);

            const optimisticUserMsg: Message = {
                id: `pending-${Date.now()}`,
                conversation_id: activeConversationId ?? "",
                role: "user",
                content: trimmed,
                timestamp: new Date().toISOString(),
            };
            setMessages((prev) => [...prev, optimisticUserMsg]);
            resetStream();
            setIsStreaming(true);

            const controller = new AbortController();
            abortRef.current = controller;
            let started = false;

            await streamMessage(
                { message: trimmed, conversation_id: activeConversationId },
                {
                    onStart: (event) => {
                        started = true;
                        streamConversationRef.current = event.conversation_id;
                    },
                    onChunk: (content) => {
                        streamTextRef.current += content;
                        setStreamingContent(streamTextRef.current);
                    },
                    onToolStart: (event) => {
                        updateToolActivity((prev) => [...prev, { id: event.id, tool: event.tool, status: "running" }]);
                    },
                    onToolEnd: (event) => {
                        const { type: _type, ...call } = event;
                        const status = call.is_error ? "error" : "done";
                        updateToolActivity((prev) =>
                            prev.some((a) => a.id === call.id)
                                ? prev.map((a) => (a.id === call.id ? { ...a, status, call } : a))
                                : [...prev, { id: call.id, tool: call.tool, status, call }],
                        );
                    },
                    onDone: (event) => {
                        abortRef.current = null;
                        if (event.message) {
                            const reply: Message = { ...event.message, metrics: event.metrics };
                            setMessages((prev) => [
                                ...prev.map((m) =>
                                    m.id === optimisticUserMsg.id ? { ...m, conversation_id: event.conversation_id } : m,
                                ),
                                reply,
                            ]);
                        }
                        resetStream();
                        if (!activeConversationId) {
                            // The thread is already in state; don't refetch it when the URL changes.
                            skipLoadRef.current = event.conversation_id;
                            navigate(`/chat/${event.conversation_id}`, { replace: true });
                        }
                        refreshConversations();
                    },
                    onError: (detail) => {
                        abortRef.current = null;
                        // Nothing was saved if the stream never started (e.g. rate limited): drop the message.
                        if (!started) setMessages((prev) => prev.filter((m) => m.id !== optimisticUserMsg.id));
                        setError(detail);
                        resetStream();
                    },
                },
                controller.signal,
            );
        },
        [activeConversationId, navigate, refreshConversations, resetStream, updateToolActivity],
    );

    const value = useMemo<ChatContextValue>(
        () => ({
            conversations,
            conversationsLoading,
            activeConversationId,
            messages,
            messagesLoading,
            isStreaming,
            streamingContent,
            toolActivity,
            error,
            startNewChat,
            selectConversation,
            sendMessage: sendMsg,
            stopStreaming,
            clearError,
            refreshConversations,
        }),
        [
            conversations,
            conversationsLoading,
            activeConversationId,
            messages,
            messagesLoading,
            isStreaming,
            streamingContent,
            toolActivity,
            error,
            startNewChat,
            selectConversation,
            sendMsg,
            stopStreaming,
            clearError,
            refreshConversations,
        ],
    );

    return <ChatContext.Provider value={value}>{children}</ChatContext.Provider>;
}
