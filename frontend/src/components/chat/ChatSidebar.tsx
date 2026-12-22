import { useMemo } from "react"
import { SquarePen } from "lucide-react"
import { Brand } from "@/components/brand/Brand"
import { AccountMenu } from "@/components/chat/AccountMenu"
import { Button } from "@/components/ui/button"
import { groupByRecency } from "@/lib/format"
import { cn } from "@/lib/utils"
import { useChat } from "@/state/chat-context"

interface ChatSidebarProps {
    /** Called after the user picks a conversation or starts a new one. */
    onNavigate?: () => void
}

export function ChatSidebar({ onNavigate }: ChatSidebarProps) {
    const { startNewChat } = useChat()
    return (
        <div className="flex h-full min-h-0 flex-col">
            <div className="shrink-0 space-y-5 px-3 pt-4 pb-3">
                <Brand className="px-2" />
                <Button
                    variant="outline"
                    className="w-full justify-start gap-2.5 bg-card px-3 dark:bg-card"
                    onClick={() => {
                        startNewChat()
                        onNavigate?.()
                    }}
                >
                    <SquarePen aria-hidden />
                    New chat
                </Button>
            </div>
            <ConversationList onNavigate={onNavigate} />
            <div className="shrink-0 p-2">
                <AccountMenu />
            </div>
        </div>
    )
}

function ConversationList({ onNavigate }: ChatSidebarProps) {
    const { conversations, conversationsLoading, activeConversationId, selectConversation } = useChat()
    const groups = useMemo(() => groupByRecency(conversations, (c) => c.updated_at), [conversations])

    return (
        <nav aria-label="Conversations" className="min-h-0 flex-1 space-y-5 overflow-y-auto px-2 py-2">
            {conversations.length === 0 && (
                <p className="px-3 text-sm text-muted-foreground">
                    {conversationsLoading ? "Loading…" : "Your conversations will appear here."}
                </p>
            )}
            {groups.map(({ label, items }) => (
                <section key={label}>
                    <h2 className="px-3 pb-1 text-[13px] text-muted-foreground">{label}</h2>
                    <ul>
                        {items.map((conversation) => {
                            const isActive = conversation.id === activeConversationId
                            return (
                                <li key={conversation.id}>
                                    <button
                                        type="button"
                                        aria-current={isActive ? "page" : undefined}
                                        onClick={() => {
                                            selectConversation(conversation.id)
                                            onNavigate?.()
                                        }}
                                        className={cn(
                                            "block h-9 w-full truncate rounded-lg px-3 text-left text-sm transition-colors hover:bg-foreground/5",
                                            isActive && "bg-foreground/8 font-medium hover:bg-foreground/8",
                                        )}
                                    >
                                        {conversation.title ?? "Untitled"}
                                    </button>
                                </li>
                            )
                        })}
                    </ul>
                </section>
            ))}
        </nav>
    )
}
