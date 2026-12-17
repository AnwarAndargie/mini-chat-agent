import { useNavigate } from "react-router-dom"
import { Button } from "@/components/ui/button"
import {
    DropdownMenu,
    DropdownMenuContent,
    DropdownMenuItem,
    DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu"
import { ScrollArea } from "@/components/ui/scroll-area"
import { cn } from "@/lib/utils"
import { Loader2, LogOut, MessageSquare, Plus } from "lucide-react"
import { Brand } from "@/components/brand/Brand"
import { useAuth } from "@/state/auth-context"
import { useChat } from "@/state/chat-context"

interface ChatSidebarProps extends React.HTMLAttributes<HTMLDivElement> { }

export function ChatSidebar({ className }: ChatSidebarProps) {
    const { user, logout } = useAuth()
    const {
        conversations,
        conversationsLoading,
        activeConversationId,
        startNewChat,
        selectConversation,
    } = useChat()
    const navigate = useNavigate()

    async function handleLogout() {
        await logout()
        navigate("/auth", { replace: true })
    }

    return (
        <div
            className={cn(
                "flex h-full min-h-0 w-full flex-col",
                className
            )}
        >
            {/* Top: logo + new chat */}
            <div className="shrink-0 px-3 pt-4 pb-2">
                <Brand className="mb-3" />
                <Button
                    variant="default"
                    className="w-full h-10 rounded-lg gap-2 font-medium shadow-sm hover:shadow-md transition-shadow bg-secondary text-secondary-foreground hover:bg-secondary/90"
                    aria-label="New chat"
                    onClick={startNewChat}
                >
                    <Plus className="h-4 w-4 shrink-0" />
                    <span>New chat</span>
                </Button>
            </div>

            {/* Conversation history */}
            <div className="flex-1 min-h-0 flex flex-col py-2">
                <p className="px-5 pb-1 text-xs font-medium text-muted-foreground">Recent</p>
                <ScrollArea className="flex-1 px-2">
                    <div className="space-y-0.5 py-1">
                        {conversationsLoading && conversations.length === 0 && (
                            <div className="flex items-center justify-center py-6 text-muted-foreground">
                                <Loader2 className="h-4 w-4 animate-spin" />
                            </div>
                        )}

                        {!conversationsLoading && conversations.length === 0 && (
                            <p className="px-3 py-6 text-center text-xs text-muted-foreground">
                                No conversations yet
                            </p>
                        )}

                        {conversations.map((conv) => (
                            <Button
                                key={conv.id}
                                variant="ghost"
                                onClick={() => selectConversation(conv.id)}
                                className={cn(
                                    "w-full justify-start gap-3 rounded-md h-8 px-3 font-normal text-muted-foreground hover:text-foreground",
                                    activeConversationId === conv.id &&
                                    "bg-muted text-foreground"
                                )}
                            >
                                <MessageSquare className="h-3.5 w-3.5 shrink-0" />
                                <span className="truncate text-sm">
                                    {conv.title ?? "Untitled"}
                                </span>
                            </Button>
                        ))}
                    </div>
                </ScrollArea>
            </div>

            {/* Bottom: profile with logout */}
            <div className="shrink-0 flex flex-col items-start gap-1 py-3 px-2 border-t border-border">
                <DropdownMenu>
                    <DropdownMenuTrigger asChild>
                        <button
                            type="button"
                            className="h-9 w-9 rounded-full bg-primary flex items-center justify-center text-primary-foreground text-sm font-medium shrink-0 hover:opacity-90 transition-opacity"
                            aria-label="Profile"
                        >
                            {user?.email?.charAt(0).toUpperCase() ?? "A"}
                        </button>
                    </DropdownMenuTrigger>
                    <DropdownMenuContent align="end" side="top" className="w-56">
                        {user?.email && (
                            <div className="px-2 py-1.5 text-sm text-muted-foreground truncate">
                                {user.email}
                            </div>
                        )}
                        <DropdownMenuItem onClick={handleLogout} className="gap-2 cursor-pointer">
                            <LogOut className="h-4 w-4" />
                            Log out
                        </DropdownMenuItem>
                    </DropdownMenuContent>
                </DropdownMenu>
            </div>
        </div>
    )
}
