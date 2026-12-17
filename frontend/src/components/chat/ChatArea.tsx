import { useCallback, useEffect, useRef, useState } from "react"
import { Globe, Loader2, MapPin, Newspaper, TrendingUp } from "lucide-react"
import { Button } from "@/components/ui/button"
import { ScrollArea } from "@/components/ui/scroll-area"
import { ChatInput } from "@/components/chat/ChatInput"
import { MessageBubble } from "@/components/chat/MessageBubble"
import { activityFromCalls, collectSources } from "@/lib/tools"
import { useChat } from "@/state/chat-context"

/* Starter questions for an empty chat; each exercises a different tool. */
const SUGGESTED_PROMPTS = [
    { label: "What's trending in the US right now, and why?", icon: TrendingUp },
    { label: "Top technology stories this week", icon: Newspaper },
    { label: "What's in the news in Berlin today?", icon: MapPin },
    { label: "Top headlines right now", icon: Globe },
] as const

export function ChatArea() {
    const {
        activeConversationId,
        messages,
        messagesLoading,
        isStreaming,
        streamingContent,
        toolActivity,
        error,
        sendMessage,
        stopStreaming,
        clearError,
    } = useChat()

    const [input, setInput] = useState("")
    const endRef = useRef<HTMLDivElement>(null)
    const textareaRef = useRef<HTMLTextAreaElement>(null)

    const hasMessages = messages.length > 0 || isStreaming
    const isEmptyChat = !activeConversationId && !hasMessages

    /* Keep the newest content in view. */
    useEffect(() => {
        endRef.current?.scrollIntoView({ block: "end" })
    }, [messages, streamingContent, toolActivity])

    const handleSend = useCallback(async () => {
        const text = input.trim()
        if (!text || isStreaming) return
        setInput("")
        await sendMessage(text)
        textareaRef.current?.focus()
    }, [input, isStreaming, sendMessage])

    const handlePrompt = useCallback((prompt: string) => {
        setInput(prompt)
        textareaRef.current?.focus()
    }, [])

    const chatInput = (
        <ChatInput
            ref={textareaRef}
            value={input}
            onChange={setInput}
            onSend={handleSend}
            onStop={stopStreaming}
            isStreaming={isStreaming}
        />
    )

    return (
        <div className="relative flex h-full flex-col bg-background">
            <div className="shrink-0 flex justify-center py-3 px-4">
                <span className="inline-flex items-center gap-1.5 rounded-md bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
                    Live trends, news &amp; web search, with sources
                </span>
            </div>

            {error && (
                <div className="mx-auto w-full max-w-2xl px-4" role="alert">
                    <div className="flex items-center justify-between gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-4 py-2 text-sm text-destructive">
                        <span>{error}</span>
                        <button onClick={clearError} className="shrink-0 text-xs font-medium underline underline-offset-2">
                            Dismiss
                        </button>
                    </div>
                </div>
            )}

            {isEmptyChat && !messagesLoading && (
                <div className="flex flex-1 flex-col items-center justify-center p-4 md:p-8">
                    <div className="flex w-full max-w-2xl flex-col items-center space-y-8">
                        <h1 className="text-4xl font-semibold tracking-tighter text-center sm:text-5xl text-foreground">
                            What's happening right now?
                        </h1>
                        {chatInput}
                        <div className="grid w-full gap-2 sm:grid-cols-2">
                            {SUGGESTED_PROMPTS.map(({ label, icon: Icon }) => (
                                <Button
                                    key={label}
                                    variant="outline"
                                    onClick={() => handlePrompt(label)}
                                    className="h-auto justify-start gap-2 whitespace-normal rounded-lg px-3 py-2.5 text-left font-normal"
                                >
                                    <Icon className="h-4 w-4 shrink-0 text-muted-foreground" />
                                    {label}
                                </Button>
                            ))}
                        </div>
                    </div>
                </div>
            )}

            {(hasMessages || messagesLoading) && (
                <>
                    <ScrollArea className="flex-1 min-h-0">
                        <div className="mx-auto w-full max-w-2xl px-4 py-4">
                            {messagesLoading && messages.length === 0 && (
                                <div className="flex items-center justify-center py-12 text-muted-foreground">
                                    <Loader2 className="h-5 w-5 animate-spin" />
                                </div>
                            )}

                            {messages.map((msg) => (
                                <MessageBubble
                                    key={msg.id}
                                    role={msg.role}
                                    content={msg.content}
                                    interrupted={msg.interrupted}
                                    toolActivity={activityFromCalls(msg.tool_calls)}
                                    sources={collectSources(msg.tool_calls)}
                                    metrics={msg.metrics}
                                />
                            ))}

                            {isStreaming && (
                                <MessageBubble
                                    role="assistant"
                                    content={streamingContent}
                                    toolActivity={toolActivity}
                                    isStreaming
                                />
                            )}
                            <div ref={endRef} />
                        </div>
                    </ScrollArea>

                    <div className="shrink-0 border-t border-border bg-background/80 backdrop-blur-sm px-4 py-3">
                        <div className="mx-auto w-full max-w-2xl">{chatInput}</div>
                    </div>
                </>
            )}
        </div>
    )
}
