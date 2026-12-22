import { useState } from "react"
import { X } from "lucide-react"
import { Composer } from "@/components/chat/Composer"
import { Home } from "@/components/chat/Home"
import { Thread } from "@/components/chat/Thread"
import { useChat } from "@/state/chat-context"

/** The main panel: the home screen for a new chat, otherwise the thread. */
export function ChatArea() {
    const { activeConversationId, messages, isStreaming, error, sendMessage, stopStreaming, clearError } = useChat()
    const [draft, setDraft] = useState("")
    const isNewChat = !activeConversationId && messages.length === 0 && !isStreaming

    const ask = (question: string) => {
        if (!question || isStreaming) return
        setDraft("")
        void sendMessage(question)
    }

    const composer = (
        <Composer
            value={draft}
            onChange={setDraft}
            onSend={() => ask(draft.trim())}
            onStop={stopStreaming}
            isStreaming={isStreaming}
            placeholder={isNewChat ? "Ask about a trend or a story" : "Ask a follow-up"}
        />
    )

    return (
        <div className="flex min-h-0 flex-1 flex-col">
            {error && <ErrorBanner message={error} onDismiss={clearError} />}
            {isNewChat ? (
                <Home composer={composer} onAsk={ask} />
            ) : (
                <>
                    <Thread />
                    <div className="relative shrink-0 px-5 pb-5 before:pointer-events-none before:absolute before:inset-x-0 before:bottom-full before:h-10 before:bg-linear-to-t before:from-background sm:px-8">
                        <div className="mx-auto w-full max-w-[62rem]">{composer}</div>
                    </div>
                </>
            )}
        </div>
    )
}

function ErrorBanner({ message, onDismiss }: { message: string; onDismiss: () => void }) {
    return (
        <div role="alert" className="flex items-center gap-3 border-b bg-destructive/8 py-2 pr-2 pl-5 text-sm sm:pl-8">
            <p className="min-w-0 flex-1 font-medium text-destructive">{message}</p>
            <button
                type="button"
                onClick={onDismiss}
                aria-label="Dismiss"
                className="flex size-8 items-center justify-center rounded-lg text-destructive hover:bg-destructive/10"
            >
                <X className="size-4" />
            </button>
        </div>
    )
}
