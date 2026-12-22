import { ChatArea } from "@/components/chat/ChatArea"
import { ChatSidebar } from "@/components/chat/ChatSidebar"
import { MobileHeader } from "@/components/chat/MobileHeader"
import { ChatProvider } from "@/state/ChatContext"

/** App frame: the sidebar on the canvas, and the conversation on an inset panel (full screen on phones). */
export default function ChatPage() {
    return (
        <ChatProvider>
            <div className="flex h-dvh md:p-2 md:pl-0">
                <aside className="hidden w-64 shrink-0 md:block">
                    <ChatSidebar />
                </aside>
                <main className="flex min-w-0 flex-1 flex-col overflow-hidden bg-background md:rounded-2xl md:border">
                    <MobileHeader />
                    <ChatArea />
                </main>
            </div>
        </ChatProvider>
    )
}
